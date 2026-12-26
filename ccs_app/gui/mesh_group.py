"""Liaison de CE PC au réseau maillé : interrupteur des Paramètres, bandeau de la fenêtre et
dialogue d'accord (QR code à scanner avec un téléphone déjà connecté à CCS). Voir `mesh_join`.

Un seul `MeshLink` par application : il suit l'état et prévient ses abonnés ; tout appel à
`tailscale` part dans un fil."""

import atexit
import os

from gi.repository import Adw, GLib, Gtk

from .. import mesh_accounts, mesh_join, mesh_pilot, network
from .phone_group import qr_texture
from .servers_group import _threaded

POLL_WAITING_S = 3
POLL_IDLE_S = 60


class MeshLink:
    def __init__(self, joiner=None, runner=None, wanted=None, set_wanted=None, disconnect=None, timer=None):
        self.joiner = joiner or mesh_join.Joiner()
        self.runner = runner or _threaded
        self.wanted = wanted or mesh_join.wanted
        self._set_wanted = set_wanted or mesh_join.set_wanted
        self._disconnect = disconnect or mesh_join.disconnect
        self._timer_add = timer or GLib.timeout_add_seconds
        self.st = None
        self.error = ""
        self.listeners = []
        self._timer = None
        self._busy = self._again = False
        self._ask = False          # mot de passe administrateur : seulement après un geste
        atexit.register(self.joiner.stop)

    def listen(self, fn):
        self.listeners.append(fn)
        fn(self)

    def unlisten(self, fn):
        if fn in self.listeners:
            self.listeners.remove(fn)

    def _tell(self):
        for fn in list(self.listeners):
            fn(self)

    def start(self):
        """Au lancement : relie ce PC si l'interrupteur est actif, sinon lit seulement l'état."""
        if not os.environ.get("CCS_NO_MESH"):          # tests : jamais le vrai réseau
            self.tick()

    def tick(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None
        if self._busy:
            self._again = True
            return
        self._busy = True
        # après une erreur (droit refusé…), on ne redemande rien tant que l'utilisateur n'agit pas
        act = self.wanted() and not self.error
        ask, self._ask = self._ask, False
        self.runner((lambda: self.joiner.step(ask=ask)) if act else mesh_join.read, self._done)

    def _done(self, st, error):
        self._busy = False
        if error is not None:
            self.error = str(error)
        else:
            self.st = st
        self._tell()
        if self._again:
            self._again = False
            self.tick()
            return
        waiting = self.wanted() and not self.error and (self.st or {}).get("state") in (
            mesh_join.PENDING, mesh_join.OFF)
        self._timer = self._timer_add(POLL_WAITING_S if waiting else POLL_IDLE_S, self._fire)

    def _fire(self):
        self._timer = None
        self.tick()
        return False

    def retry(self):
        self.error, self._ask = "", True
        self.tick()

    def set_active(self, value):
        """Interrupteur : relier, ou couper (sans désinscrire)."""
        self._set_wanted(value)
        self.error, self._ask = "", value
        if value:
            self.tick()
            return

        def cut():
            self.joiner.stop()
            self._disconnect()
            return mesh_join.read()
        self._busy = True
        self.runner(cut, self._done)

    def stop(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None
        self.joiner.stop()

    # ---- textes ----------------------------------------------------------------------------

    @property
    def pending(self):
        return bool(self.wanted() and self.st and self.st["state"] == mesh_join.PENDING and self.st["key"])

    def text(self):
        if self.error:
            return self.error
        if self.st is None:
            return "Lecture de l'état…"
        state = self.st["state"]
        if state == mesh_join.ON:
            return f"Relié : {self.st['name']} ({self.st['ip']})"
        if state == mesh_join.OFF and self.wanted():
            return "Connexion au réseau…"
        return mesh_join.LABELS[state]


class ApproveDialog(Adw.Dialog):
    """« Autoriser ce PC » : QR code, code à comparer, lien à copier. Se ferme une fois relié."""

    def __init__(self, link, toast=None):
        super().__init__(title="Relier ce PC au réseau", content_width=440)
        self.link, self.toast = link, toast or (lambda _t: None)
        self.key = ""
        self.done = False
        text = Gtk.Label(wrap=True, xalign=0, label=(
            "Scanne ce code avec un téléphone déjà connecté à CCS (ou ouvre le lien), "
            "vérifie que le même code s'affiche, puis touche « Ajouter »."))
        self.qr = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=False)
        self.code = Gtk.Label(css_classes=["title-1", "numeric"])
        self.copy = Gtk.Button(label="Copier le lien", css_classes=["pill"], halign=Gtk.Align.CENTER)
        self.copy.connect("clicked", self.on_copy)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=12, margin_bottom=24,
                      margin_start=24, margin_end=24)
        for w in (text, self.qr, self.code, self.copy):
            box.append(w)
        view = Adw.ToolbarView(content=box)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.connect("closed", lambda *_: link.unlisten(self.update))
        link.listen(self.update)

    def on_copy(self, _b):
        self.get_clipboard().set(mesh_join.approve_url(self.key))
        self.toast("Lien copié")

    def update(self, link):
        st = link.st or {}
        if st.get("state") == mesh_join.ON and not self.done:
            self.done = True
            self.toast(f"Ce PC est relié au réseau : {st['name']}")
            self.close()
            return
        key = st.get("key") or ""
        if key and key != self.key:          # demande renouvelée : nouveau code
            self.key = key
            texture = qr_texture(mesh_join.approve_url(key))
            self.qr.set_paintable(texture)
            self.qr.set_visible(texture is not None)
            self.code.set_label(mesh_join.short_code(key))


class MeshSettingsGroup(Adw.PreferencesGroup):
    """Paramètres → « Réseau maillé » : interrupteur, état, accord à donner."""

    def __init__(self, link, toast=None):
        super().__init__(title="Réseau maillé", description=(
            f"Relie ce PC à tes autres appareils par {network.SERVER_URL.split('//')[-1]}, "
            "où qu'ils soient : sessions, fichiers, son, clavier et travaux partagés."))
        self.link, self.toast = link, toast
        self._updating = False
        self.switch = Adw.SwitchRow(title="Relier ce PC au réseau",
                                    subtitle="Couper garde l'inscription : aucun nouvel accord au retour.")
        self.switch.connect("notify::active", self.on_switch)
        self.state = Adw.ActionRow(title="État", use_markup=False, subtitle_selectable=True)
        self.approve = Gtk.Button(label="Autoriser ce PC", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        self.approve.connect("clicked", lambda *_: self.present_dialog())
        self.retry = Gtk.Button(label="Réessayer", valign=Gtk.Align.CENTER)
        self.retry.connect("clicked", lambda *_: link.retry())
        self.state.add_suffix(self.approve)
        self.state.add_suffix(self.retry)
        self.accounts = Adw.SwitchRow(title="Recevoir mes comptes sur ce PC", use_markup=False,
                                      active=mesh_accounts.wanted())
        self.accounts.connect("notify::active", self.on_accounts)
        self.add(self.switch)
        self.add(self.state)
        self.add(self.accounts)
        self.control = Adw.SwitchRow(title="Piloter ce PC depuis mes appareils", use_markup=False,
                                     subtitle="Sessions, clavier, souris, musique et vidéo de ce PC, depuis CCS web et le téléphone.",
                                     active=mesh_pilot.wanted())
        self.control.connect("notify::active", self.on_control)
        self.add(self.control)
        # abonné tant que le groupe est à l'écran (les Paramètres recréent leurs groupes)
        self.connect("map", lambda *_: link.listen(self.update))
        self.connect("unmap", lambda *_: link.unlisten(self.update))
        self.update(link)

    def present_dialog(self):
        ApproveDialog(self.link, self.toast).present(self)

    def on_switch(self, row, _p):
        if not self._updating:
            self.link.set_active(row.get_active())
            self.update(self.link)

    def on_accounts(self, row, _p):
        if not self._updating:
            mesh_accounts.set_wanted(row.get_active())
            row.set_subtitle(mesh_accounts.text())

    def on_control(self, row, _p):
        if not self._updating:
            try:
                mesh_pilot.set_wanted(row.get_active())
            except OSError as e:
                self.toast(f"Réglage impossible : {e.strerror or e}")

    def update(self, link):
        self._updating = True
        self.control.set_active(mesh_pilot.wanted())
        self.accounts.set_active(mesh_accounts.wanted())
        self.accounts.set_subtitle(mesh_accounts.text())
        state = (link.st or {}).get("state")
        self.switch.set_active(link.wanted())
        self.switch.set_sensitive(state != mesh_join.FOREIGN)
        self._updating = False
        self.state.set_subtitle(link.text())
        self.approve.set_visible(link.pending and not link.error)
        self.retry.set_visible(bool(link.error) or state in (mesh_join.ABSENT, mesh_join.STOPPED))
