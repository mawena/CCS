"""Dialogue « Partager… » d'une conversation (phase 78.2) : lien signé en lecture seule, durée
au choix, copié dans le presse-papiers ; liste des liens encore valides, révocables.
Les appels passent par ccs-web (voir ccs_app/remote/share.py), toujours hors de l'interface."""

from gi.repository import Adw, Gdk, Gtk

from ..remote import servers, share
from .common import caption, clear, in_thread


def _copy(text):
    Gdk.Display.get_default().get_clipboard().set(text)


def share_conversation(window, conv):
    server = share.pick_server(servers.load())
    if server is None:
        window.toast("Aucun serveur CCS appairé : appaire celui de cette machine dans les Réglages")
        return
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    row = Gtk.Box(spacing=8)
    row.append(Gtk.Label(label="Valable", xalign=0, hexpand=True))
    hours = [h for h, _l in share.DURATIONS]
    pick = Gtk.DropDown(model=Gtk.StringList.new([label for _h, label in share.DURATIONS]),
                        selected=hours.index(share.DEFAULT_HOURS))
    row.append(pick)
    box.append(row)
    box.append(caption(f"Lecture seule, sans compte. Serveur : {server.name}."))
    box.append(Gtk.Label(label="Liens actifs", xalign=0, css_classes=["heading"], margin_top=6))
    links = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.append(links)

    def show_links(result):
        clear(links)
        if isinstance(result, Exception):
            links.append(caption(str(result)))
            return
        if not result:
            links.append(caption("Aucun lien actif pour cette conversation."))
            return
        for entry in result:
            line = Gtk.Box(spacing=6)
            line.append(Gtk.Label(label=share.expires_text(entry.get("expires")), xalign=0,
                                  hexpand=True, css_classes=["dim-label"]))
            copy = Gtk.Button(icon_name="edit-copy-symbolic", css_classes=["flat"],
                              tooltip_text="Copier le lien")
            copy.connect("clicked", lambda *_, u=entry.get("url", ""): (_copy(u), window.toast("Lien copié")))
            line.append(copy)
            stop = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"],
                              tooltip_text="Révoquer ce lien")
            stop.connect("clicked", lambda *_, t=entry.get("token"): revoke(t))
            line.append(stop)
            links.append(line)

    def load_links():
        links.append(Gtk.Spinner(spinning=True, halign=Gtk.Align.START))

        def work():
            try:
                return share.active(server, conv.path)
            except share.ShareError as e:
                return e
        in_thread(work, show_links)

    def revoke(token):
        def work():
            try:
                return share.revoke(server, token)
            except share.ShareError as e:
                return e

        def done(r):
            window.toast(str(r) if isinstance(r, Exception) else
                         "Lien révoqué" if r else "Lien déjà expiré ou révoqué")
            clear(links)
            load_links()
        in_thread(work, done)

    dialog = Adw.AlertDialog(heading="Partager la conversation", body=conv.title or "", extra_child=box)
    dialog.add_response("close", "Fermer")
    dialog.add_response("share", "Créer et copier le lien")
    dialog.set_response_appearance("share", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("share")
    dialog.set_close_response("close")

    def on_response(_d, response):
        if response != "share":
            return
        chosen = hours[pick.get_selected()]

        def work():
            try:
                return share.create(server, conv.path, chosen)
            except share.ShareError as e:
                return e

        def done(r):
            if isinstance(r, Exception):
                window.toast(f"Partage impossible : {r}")
                return
            _copy(r["url"])
            window.toast(f"Lien copié ({share.duration_label(chosen)})")
        in_thread(work, done)
    dialog.connect("response", on_response)
    load_links()
    dialog.present(window)
