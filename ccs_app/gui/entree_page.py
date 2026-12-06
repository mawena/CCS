"""Sous-onglets « Clavier » et « Souris » de l'onglet Réseau : piloter un PC Linux à distance.

Comme la version web (`web/clavier.js`, `web/souris.js`) : la machine pilotée est choisie dans
la liste du pont (`input.list`), commune aux deux sous-onglets et retenue dans les réglages
(clé « entree ») ; les événements partent par `input.send` (cf. `entree_ui`). Les appels au pont
partent dans un fil, les envois dans une file ordonnée (une frappe ne double jamais la précédente).
"""

from gi.repository import Adw, GLib, Gdk, Gtk

from .. import audio, entree_ui as ui
from ..settings import load_settings, save_settings
from .servers_group import _threaded


class Cible:
    """Machines pilotables et machine choisie, partagées par les pages Clavier et Souris."""

    def __init__(self, toast=None, runner=None, call=None, load=None, save=None):
        self.toast = toast or (lambda _t: None)
        self.runner = runner or _threaded
        self.call = call or audio.call
        self.load, self.save = load or load_settings, save or save_settings
        self.devices, self.erreur = [], None
        self.cible = ui.reglages_entree(self._settings())["cible"]
        self.ecouteurs = []
        self._loading = False
        self.limiteur = ui.Limiteur()
        self.file = ui.FileEnvoi(lambda cible, events: self.call("input.send", target=cible, events=events),
                                 lambda e: GLib.idle_add(lambda: (self._echec(e), False)[1]))

    def _settings(self):
        try:
            return self.load()
        except Exception:  # noqa: BLE001 — réglages illisibles : valeurs par défaut
            return {}

    def retenir(self, **valeurs):
        """Enregistre une valeur de la clé « entree » des réglages."""
        try:
            self.save(ui.avec_reglage(self._settings(), **valeurs))
        except OSError as e:
            self.toast(f"Réglage non enregistré : {e}")

    def machines(self, kind):
        return ui.machines_pour(self.devices, kind)

    def refresh(self):
        if self._loading:
            return
        self._loading = True
        self.runner(lambda: self.call("input.list"), self._loaded)

    def _loaded(self, res, error):
        self._loading = False
        if error is not None:
            self.devices, self.erreur = [], f"Machines indisponibles : {error}"
        else:
            self.devices, self.erreur = list((res or {}).get("devices") or []), None
        self._notifier()

    def choisir(self, device):
        if device and device != self.cible:
            self.cible = device
            self.retenir(cible=device)
            self._notifier()

    def _notifier(self):
        for f in list(self.ecouteurs):
            f()

    def send(self, events):
        """Envoie sans attendre ; False s'il n'y a pas de machine."""
        return self.file.ajouter(self.cible, [e for e in events if e])

    def _echec(self, error):
        if self.limiteur.autorise():
            self.toast(f"Envoi impossible : {error}")


class CibleGroup(Adw.PreferencesGroup):
    """Choix de la machine pilotée (menu inactif s'il n'y en a qu'une) ou message d'absence."""

    def __init__(self, cible, kind, description=None):
        super().__init__(title="Machine", description=description)
        self.cible, self.kind = cible, kind
        self.liste = []
        self.row = Adw.ComboRow(title="Machine pilotée", model=Gtk.StringList.new([]))
        self._drawing = False
        self.row.connect("notify::selected", self._selected)
        self.add(self.row)
        self.etat = Gtk.Label(wrap=True, xalign=0, css_classes=["dim-label"], visible=False)
        self.add(self.etat)
        self._timer = None
        cible.ecouteurs.append(self.dessiner)
        self.connect("map", lambda _w: self.start_refresh())
        self.connect("unmap", lambda _w: self.stop_refresh())
        self.dessiner()

    def start_refresh(self):
        self.cible.refresh()
        if self._timer is None:
            self._timer = GLib.timeout_add_seconds(ui.REFRESH_S, lambda: (self.cible.refresh(), True)[1])

    def stop_refresh(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def dessiner(self):
        self.liste = self.cible.machines(self.kind)
        choisie = ui.cible_valide(self.liste, self.cible.cible)
        if choisie != self.cible.cible and choisie:
            self.cible.cible = choisie          # la première machine, sans l'enregistrer
        self._drawing = True
        libelles = [ui.libelle_machine(m) for m in self.liste]
        if libelles != getattr(self, "_libelles", None):
            # Modèle remplacé seulement s'il change : le remplacer pendant sa propre
            # notification « selected » (choix dans le menu) fait râler GObject.
            self._libelles = libelles
            self.row.set_model(Gtk.StringList.new(libelles))
        noms = [m["device"] for m in self.liste]
        if choisie in noms and self.row.get_selected() != noms.index(choisie):
            self.row.set_selected(noms.index(choisie))
        self._drawing = False
        self.row.set_visible(bool(self.liste))
        self.row.set_sensitive(len(self.liste) >= 2)
        message = "" if self.liste else (self.cible.erreur or ui.VIDE)
        self.etat.set_label(message)
        self.etat.set_visible(bool(message))

    def _selected(self, row, _pspec):
        i = row.get_selected()
        if not self._drawing and 0 <= i < len(self.liste):
            self.cible.choisir(self.liste[i]["device"])

    def pret(self):
        return bool(self.liste)


def _flow():
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12,
                       min_children_per_line=3, column_spacing=6, row_spacing=6, homogeneous=False)


class ClavierPage(Adw.PreferencesPage):
    """Saisie directe (chaque frappe part au fil de l'eau), touches spéciales, modificateurs à
    bascule, raccourcis, et envoi d'un texte d'un bloc."""

    def __init__(self, cible):
        super().__init__(title="Clavier", icon_name="input-keyboard-symbolic")
        self.cible = cible
        self.cible_group = CibleGroup(cible, "keyboard")
        self.add(self.cible_group)

        saisie = Adw.PreferencesGroup(
            title="Saisie directe",
            description="Cliquez dans le champ puis tapez : chaque touche part vers la machine.")
        self.champ = Gtk.Entry(placeholder_text="Tapez ici…", hexpand=True)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._touche)
        self.champ.add_controller(keys)
        saisie.add(self.champ)
        self.add(saisie)

        # Modificateurs à bascule : s'appliquent à la prochaine touche, puis se relâchent.
        mods = Adw.PreferencesGroup(title="Modificateurs",
                                    description="Restent enfoncés jusqu'à la prochaine touche")
        box = Gtk.Box(spacing=6)
        self.bascules = {}
        for m in ("ctrl", "alt", "shift", "meta"):
            b = Gtk.ToggleButton(label=ui.MOD_LABELS[m])
            self.bascules[m] = b
            box.append(b)
        mods.add(box)
        self.add(mods)

        touches = Adw.PreferencesGroup(title="Touches")
        for rangee in (ui.SPECIALES, ui.FLECHES, [(f, f, f) for f in ui.FONCTIONS]):
            flow = _flow()
            for key, label, title in rangee:
                b = Gtk.Button(label=label, tooltip_text=title)
                b.connect("clicked", lambda _b, k=key: self.envoyer(ui.evenement_touche(k)))
                flow.append(b)
            touches.add(flow)
        self.add(touches)

        raccourcis = Adw.PreferencesGroup(title="Raccourcis")
        flow = _flow()
        for r in ui.RACCOURCIS:
            b = Gtk.Button(label=r["label"], tooltip_text=r["title"])
            b.connect("clicked", lambda _b, r=r: self.envoyer(ui.evenement_touche(r["key"], r["mods"]),
                                                              bascules=False))
            flow.append(b)
        raccourcis.add(flow)
        self.add(raccourcis)

        bloc = Adw.PreferencesGroup(title="Texte d'un bloc",
                                    description="Pour coller un long texte en une fois")
        self.texte = Adw.EntryRow(title="Texte")
        envoyer = Gtk.Button(label="Envoyer le texte", valign=Gtk.Align.CENTER,
                             css_classes=["suggested-action"])
        envoyer.connect("clicked", lambda _b: self.envoyer_bloc())
        self.texte.add_suffix(envoyer)
        bloc.add(self.texte)
        self.add(bloc)

    def mods_actifs(self):
        return [m for m, b in self.bascules.items() if b.get_active()]

    def envoyer(self, ev, bascules=True):
        """Envoie un événement, avec les modificateurs à bascule (relâchés ensuite)."""
        if ev is None:
            return False
        if bascules:
            ev = ui.avec_mods(ev, self.mods_actifs())
            for b in self.bascules.values():
                b.set_active(False)
        return self.cible.send([ev])

    def envoyer_bloc(self):
        text = self.texte.get_text()
        if text and self.cible.send([{"t": "text", "text": text}]):
            self.texte.set_text("")

    def _touche(self, _ctl, keyval, _code, state):
        ev = ui.depuis_touche(
            Gdk.keyval_name(keyval) or "", chr(Gdk.keyval_to_unicode(keyval) or 0).strip("\0"),
            ctrl=bool(state & Gdk.ModifierType.CONTROL_MASK), shift=bool(state & Gdk.ModifierType.SHIFT_MASK),
            alt=bool(state & Gdk.ModifierType.ALT_MASK), meta=bool(state & Gdk.ModifierType.SUPER_MASK))
        if ev is None:
            return False
        self.envoyer(ev)
        return True        # la frappe ne s'écrit pas dans le champ : elle est partie


class SourisPage(Adw.PreferencesPage):
    """Pavé tactile (glisser = déplacer, clic = clic gauche, clic droit = clic droit, molette =
    défilement), boutons G, M, D, double-clic, et sensibilité retenue dans les réglages."""

    def __init__(self, cible):
        super().__init__(title="Souris", icon_name="input-mouse-symbolic")
        self.cible = cible
        self.cible_group = CibleGroup(cible, "mouse")
        self.add(self.cible_group)
        self.sensibilite = ui.reglages_entree(cible._settings())["sensibilite"]
        self.regroupeur = ui.Regroupeur(lambda ev: self.cible.send([ev]),
                                        minuteur=GLib.timeout_add, annuler=GLib.source_remove)
        self._dernier = (0.0, 0.0)
        self._defil = [0.0, 0.0]

        pave_group = Adw.PreferencesGroup(title="Pavé tactile",
                                          description="Glisser pour déplacer, cliquer pour cliquer")
        self.pave = Gtk.Frame(height_request=240, hexpand=True, css_classes=["view", "card"])
        self.pave.set_child(Gtk.Label(label="Glissez ici", css_classes=["dim-label"]))
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._debut)
        drag.connect("drag-update", self._glisse)
        drag.connect("drag-end", lambda *_: self.regroupeur.vider())
        self.pave.add_controller(drag)
        click = Gtk.GestureClick(button=0)
        click.connect("released", self._clic)
        self.pave.add_controller(click)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", self._molette)
        self.pave.add_controller(scroll)
        pave_group.add(self.pave)

        boutons = Gtk.Box(spacing=6, homogeneous=True, margin_top=8)
        for b, label, title in ui.BOUTONS:
            btn = Gtk.Button(label=label, tooltip_text=title)
            btn.connect("clicked", lambda _b, b=b: self.clic(b))
            boutons.append(btn)
        double = Gtk.Button(label="Double-clic")
        double.connect("clicked", lambda _b: self.clic("left", 2))
        boutons.append(double)
        pave_group.add(boutons)
        self.add(pave_group)

        reglage = Adw.PreferencesGroup(title="Réglage")
        s = ui.SENSIBILITE
        self.spin = Adw.SpinRow.new_with_range(s["min"], s["max"], s["pas"])
        self.spin.set_title("Sensibilité")
        self.spin.set_digits(1)
        self.spin.set_value(self.sensibilite)
        self.spin.connect("notify::value", self._sensibilite)
        reglage.add(self.spin)
        self.add(reglage)

    def clic(self, button, count=1):
        self.regroupeur.vider()
        return self.cible.send([{"t": "click", "button": button, "count": count}])

    def deplacer(self, ddx, ddy):
        """Déplacement brut du doigt (pixels) → accéléré, regroupé, envoyé."""
        self.regroupeur.ajouter(ui.accelerer(ddx, self.sensibilite), ui.accelerer(ddy, self.sensibilite))

    def _debut(self, _g, _x, _y):
        self._dernier = (0.0, 0.0)

    def _glisse(self, _g, ox, oy):
        lx, ly = self._dernier
        self._dernier = (ox, oy)
        self.deplacer(ox - lx, oy - ly)

    def _clic(self, gesture, n_press, _x, _y):
        button = ui.BOUTON_GTK.get(gesture.get_current_button())
        if button:
            self.clic(button)

    def _molette(self, ctl, dx, dy):
        if ctl.get_unit() == Gdk.ScrollUnit.SURFACE:
            # Pavé tactile : pixels cumulés → crans entiers, le reste est gardé.
            self._defil[0] += dx
            self._defil[1] += dy
            (cx, self._defil[0]), (cy, self._defil[1]) = ui.crans(self._defil[0]), ui.crans(self._defil[1])
        else:
            cx, cy = ui.crans_molette(dx, dy)
        if cx or cy:
            self.cible.send([{"t": "scroll", "dx": cx, "dy": cy}])
        return True

    def _sensibilite(self, spin, _pspec):
        self.sensibilite = ui.lire_sensibilite(spin.get_value())
        self.cible.retenir(sensibilite=self.sensibilite)
