"""Dialogue « Première configuration » : les étapes de `premiers_pas`, relues tant qu'il est ouvert."""

from gi.repository import Adw, GLib, Gtk

from .. import premiers_pas as pas
from .common import in_thread
from .doctor_dialog import plain_row

RELIRE_S = 5
ICONES = {pas.FAIT: ("emblem-ok-symbolic", "success", "Prêt"),
          pas.A_FAIRE: ("content-loading-symbolic", "dim-label", "À faire"),
          pas.ATTENTE: ("dialog-warning-symbolic", "warning", "En attente de ton accord"),
          pas.PASSEE: ("content-loading-symbolic", "dim-label", "Passée")}


class PremiersPasDialog(Adw.Dialog):
    """`actions` : {étape: (libellé, fonction)}, ce que la fenêtre sait faire pour chacune."""

    def __init__(self, actions, runner=in_thread):
        super().__init__(title="Première configuration", content_width=620, content_height=620)
        self.actions, self.runner = actions, runner
        self.etat = None
        self.groups = []
        self._busy = False
        self.page = Adw.PreferencesPage()
        self.toasts = Adw.ToastOverlay(child=self.page)
        self.fin = Gtk.Button(label="Finir plus tard", halign=Gtk.Align.CENTER, css_classes=["pill"],
                              margin_top=12, margin_bottom=12)
        self.fin.connect("clicked", self.terminer)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(self.fin)
        self.set_child(view)
        self._timer = GLib.timeout_add_seconds(RELIRE_S, self.tick)
        self.connect("closed", self.stop)
        self.relire()

    def stop(self, *_):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def tick(self):
        self.relire()
        return True

    def relire(self):
        if self._busy:
            return
        self._busy = True

        def work():
            try:
                pas.commencer()
                return pas.etat()
            except Exception as e:  # noqa: BLE001 — affiché plutôt qu'un dialogue vide
                return e
        self.runner(work, self.lu)

    def lu(self, etat):
        self._busy = False
        if isinstance(etat, Exception):
            self.toasts.add_toast(Adw.Toast(title=f"Vérification impossible : {etat}"))
        elif etat != self.etat:
            self.etat = etat
            self.render()

    def render(self):
        for g in self.groups:
            self.page.remove(g)
        self.groups = []
        for n, e in enumerate(self.etat["etapes"], 1):
            group = Adw.PreferencesGroup()
            group.add(self.ligne(n, e))
            if e["etat"] != pas.PASSEE:
                for c in e["commandes"]:
                    group.add(self.commande(c))
            self.page.add(group)
            self.groups.append(group)
        fini = not self.etat["reste"]
        self.fin.set_label("Terminer" if fini else "Finir plus tard")
        self.fin.set_css_classes(["pill", "suggested-action"] if fini else ["pill"])

    def ligne(self, n, e):
        icon, css, label = ICONES[e["etat"]]
        row = plain_row(f"{n}. {e['titre']}", e["detail"] + (f"\nCode : {e['code']}" if e["code"] else ""))
        image = Gtk.Image(icon_name=icon, css_classes=[css], tooltip_text=label)
        image.update_property([Gtk.AccessibleProperty.LABEL], [label])
        row.add_prefix(image)
        if e["facultative"] and e["etat"] != pas.FAIT:
            passee = e["etat"] == pas.PASSEE
            skip = Gtk.Button(label="Reprendre" if passee else "Passer", valign=Gtk.Align.CENTER, css_classes=["flat"])
            skip.connect("clicked", lambda *_: self.passer(e["id"], not passee))
            row.add_suffix(skip)
        action = self.actions.get(e["id"])
        if action and e["etat"] in (pas.A_FAIRE, pas.ATTENTE):
            btn = Gtk.Button(label=action[0], valign=Gtk.Align.CENTER,
                             css_classes=["suggested-action"] if e["id"] == self.etat["courante"] else [])
            btn.connect("clicked", lambda *_: action[1]())
            row.add_suffix(btn)
        return row

    def commande(self, c):
        row = plain_row(c["nom"] or "À lancer dans un terminal",
                        "\n".join(t for t in (c["detail"], c["commande"] and f"→ {c['commande']}") if t))
        row.set_subtitle_selectable(True)
        if c["commande"]:
            btn = Gtk.Button(label="Copier", valign=Gtk.Align.CENTER, css_classes=["flat"], tooltip_text=c["commande"])
            btn.connect("clicked", lambda *_: self.copier(c["commande"]))
            row.add_suffix(btn)
        return row

    def copier(self, texte):
        self.get_clipboard().set(texte)
        self.toasts.add_toast(Adw.Toast(title="Commande copiée", timeout=2))

    def passer(self, etape, oui):
        pas.passer(etape, oui)
        self.relire()

    def terminer(self, *_):
        pas.terminer()
        self.close()
