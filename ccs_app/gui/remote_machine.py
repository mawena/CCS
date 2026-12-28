"""Page Sessions, vue d'un serveur CCS appairé (VPS…) : chats en cours (rejoindre en direct),
projets (chat, terminal, retirer, ajouter) et conversations récentes (reprendre, supprimer),
corbeille. Remplace l'ancien dialogue « Projets des serveurs ». Un serveur injoignable n'empêche
rien d'autre : la vue le dit et réessaie."""

import os

from gi.repository import Adw, GLib, Gtk

from .. import session_hub as hub
from ..remote import engine as remote_engine
from ..remote.manage import RemoteOps, message
from . import manage_dialogs
from .common import mark_labels, mark_signs

REFRESH_S = 8                 # relecture des chats en cours tant que la vue est affichée
STATES = {"busy": "Claude travaille", "starting": "démarre", "permission": "attend une autorisation",
          "idle": "au repos", "stopped": "arrêté"}
STATE_LABELS = {"online": "Connecté", "reconnected": "Connecté", "offline": "Injoignable : reconnexion…",
                "auth": "Ce PC n'est plus autorisé : appaire-le de nouveau (Réglages → Serveurs CCS)"}


def chat_title(chat, convs):
    """Titre d'un chat en cours : celui de sa conversation si on la connaît, sinon le projet."""
    sid = chat.get("session_id")
    for c in convs:
        if sid and c.get("session_id") == sid:
            return c.get("title") or c.get("first_prompt") or os.path.basename(chat["cwd"])
    return os.path.basename((chat.get("cwd") or "").rstrip("/")) or chat.get("cwd") or "chat"



def progress_parts(p):
    """Avancement d'un chat (`progress` de chat.list) → [(nom, %), …] et libellé ; None sans
    avancement (réglage coupé, serveur ancien, rien annoncé)."""
    if not isinstance(p, dict) or not isinstance(p.get("task"), int) or isinstance(p.get("task"), bool):
        return None
    bars = [("Tâche", max(0, min(100, p["task"])))]
    if isinstance(p.get("overall"), int) and not isinstance(p.get("overall"), bool):
        bars.append(("Global", max(0, min(100, p["overall"]))))
    return bars, (p.get("label") or "").strip()


def progress_key(p):
    parts = progress_parts(p)
    return None if parts is None else (tuple(parts[0]), parts[1])


def progress_box(p):
    """Barres « Tâche » et « Global » + libellé, comme la liste « En cours » du web."""
    parts = progress_parts(p)
    if parts is None:
        return None
    bars, label = parts
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
    for name, value in bars:
        line = Gtk.Box(spacing=6)
        text = Gtk.Label(label=f"{name} {value} %", xalign=0, width_chars=11)
        text.add_css_class("caption")
        bar = Gtk.ProgressBar(fraction=value / 100, valign=Gtk.Align.CENTER, width_request=90)
        bar.add_css_class("ccs-gauge")
        line.append(text)
        line.append(bar)
        box.append(line)
    if label:
        sub = Gtk.Label(label=label, xalign=0, ellipsize=3, max_width_chars=28)  # 3 = fin
        sub.add_css_class("caption")
        sub.add_css_class("dim-label")
        box.append(sub)
    box.set_tooltip_text(" · ".join(f"{n} : {v} %" for n, v in bars) + (f"\n{label}" if label else ""))
    return box

class RemoteMachineView(Gtk.Box):
    def __init__(self, window, server, dispatch):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window, self.server = window, server
        self.conn = remote_engine.connection(server, dispatch)
        self.ops = RemoteOps(self.conn)
        self.convs, self.chats, self.projects = [], [], []
        self._timer = None
        self.only = None          # projet choisi dans l'arbre des machines (None : tous)
        self.on_loaded = None     # rappel de la page après chaque lecture (arbre, états)

        head = Gtk.Box(spacing=8, margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        titles.append(Gtk.Label(label=server.name, xalign=0, css_classes=["title-2"]))
        self.status = Gtk.Label(xalign=0, css_classes=["caption", "dim-label"])
        titles.append(self.status)
        head.append(titles)
        for icon, tip, fn in (("view-refresh-symbolic", "Actualiser", self.refresh),
                              ("user-trash-symbolic", "Corbeille du serveur", self.open_trash),
                              ("list-add-symbolic", "Ajouter un projet sur le serveur", self.add_project)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER, css_classes=["flat"])
            b.connect("clicked", lambda _b, f=fn: f())
            head.append(b)
        self.append(head)
        self.page = Adw.PreferencesPage(vexpand=True)
        self.append(self.page)
        self.groups = []
        self.conn.listeners.add(self.on_state)
        self.on_state(self.conn.state)
        self.connect("map", lambda *_: self.start())
        self.connect("unmap", lambda *_: self.stop())

    # ---- relectures ----------------------------------------------------------------------

    def start(self):
        self.refresh()
        if self._timer is None:
            self._timer = GLib.timeout_add_seconds(REFRESH_S, self._tick)

    def stop(self):
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _tick(self):
        self.conn.call("chat.list", callback=self.chats_loaded)
        return True

    def on_state(self, state):
        self.status.set_label(f"{self.server.url} · {STATE_LABELS.get(state, state)}")
        if state == "reconnected" and self.get_mapped():
            self.refresh()

    def refresh(self):
        self.conn.call("projects.list", callback=self.projects_loaded)

    def loaded(self):
        if self.on_loaded is not None:
            self.on_loaded(self)

    def focus(self, cwd):
        """Ne montre que le projet `cwd` (None ou hub.ALL : tous), choisi dans l'arbre."""
        cwd = None if cwd is None or cwd is hub.ALL else cwd
        if cwd != self.only:
            self.only = cwd
            self.render()

    def mine(self, items):
        """Éléments du projet choisi (tous sans projet choisi)."""
        return list(items) if self.only is None else [x for x in items if x.get("cwd") == self.only]

    def live(self):
        return [c for c in self.chats if c.get("state") != "stopped"]

    def projects_loaded(self, result, error):
        if error is not None:
            self.render(error)
            self.loaded()
            return
        self.projects = [p for p in result.get("entries") or [] if p.get("cwd") and p.get("exists", True)]
        self.convs = [c for c in result.get("conversations") or [] if c.get("folder_exists", True)]
        self.conn.call("chat.list", callback=self.chats_loaded)

    def chats_loaded(self, result, error):
        chats = [] if error is not None else (result.get("chats") or [])
        signature = [(c["chat_id"], c.get("state"), c.get("session_id"), progress_key(c.get("progress")),
                      bool(c.get("pinned")), bool(c.get("important"))) for c in chats]
        signature += [(x.get("cwd"), x.get("session_id"), bool(x.get("pinned")), bool(x.get("important")))
                      for x in self.projects + self.convs]
        if error is None and signature == getattr(self, "_sig", None) and self.groups:
            self.loaded()
            return
        self._sig = signature
        self.chats = sorted(chats, key=lambda c: (not c.get("pinned"), c.get("pinned") or 0))
        self.render(error)
        self.loaded()

    # ---- affichage -------------------------------------------------------------------------

    def notify(self, text, undo=None):
        self.window.toast(text, undo=undo)

    def group(self, title, description=None):
        g = Adw.PreferencesGroup(title=GLib.markup_escape_text(title),
                                 description=GLib.markup_escape_text(description) if description else None)
        self.page.add(g)
        self.groups.append(g)
        return g

    def button(self, label, fn, tip=None, css="flat"):
        b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, css_classes=[css], tooltip_text=tip)
        b.connect("clicked", lambda _b: fn())
        return b

    def add_marks(self, row, item, method, **target):
        """Punaise et étoile devant la ligne, et leur menu ; rien si le serveur est trop ancien."""
        if "important" not in item:
            return
        pinned, important = bool(item.get("pinned")), bool(item.get("important"))
        signs = Gtk.Box(spacing=4)
        for sign in mark_signs(pinned, important):
            signs.append(sign)
        if pinned or important:
            row.add_prefix(signs)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=box, css_classes=["menu"])

        def done(_result, error):
            if error is not None:
                self.notify(message(error))
            self.refresh()

        def change(what, value):
            popover.popdown()
            self.conn.call(method, {**target, what: value}, callback=done)
        labels = mark_labels(pinned, important, feminine=method == "conversations.mark")
        for label, what, on in zip(labels, ("pinned", "important"), (pinned, important)):
            b = Gtk.Button(label=label, css_classes=["flat"])
            b.connect("clicked", lambda _b, w=what, v=not on: change(w, v))
            box.append(b)
        row.add_suffix(Gtk.MenuButton(icon_name="view-more-symbolic", popover=popover, valign=Gtk.Align.CENTER,
                                      css_classes=["flat"], tooltip_text="Épingler, marquer important"))

    def render(self, error=None):
        for g in self.groups:
            self.page.remove(g)
        self.groups = []
        if error is not None:
            g = self.group("Serveur injoignable", message(error))
            g.add(Adw.ActionRow(use_markup=False, title="Nouvel essai à la reconnexion, ou avec « Actualiser »."))
            return
        live = self.mine(self.live())
        if live:
            g = self.group("En cours", "Chats ouverts sur le serveur (téléphone, web, autre PC)")
            for c in live:
                title = chat_title(c, self.convs)
                row = Adw.ActionRow(use_markup=False, title=title, subtitle=f"{os.path.basename(c['cwd'].rstrip('/'))} · "
                                    f"{STATES.get(c.get('state'), c.get('state') or '')}")
                row.set_title_lines(1)
                bars = progress_box(c.get("progress"))
                if bars is not None:
                    row.add_suffix(bars)
                if c.get("session_id"):
                    self.add_marks(row, c, "conversations.mark", session_id=c["session_id"])
                row.add_suffix(self.button("Rejoindre", lambda c=c, t=title: self.join(c, t),
                                           "Suivre et piloter ce chat en direct", "suggested-action"))
                g.add(row)
        projects = self.mine(self.projects)
        g = self.group("Projets" if self.only is None else "Projet")
        if not projects:
            g.add(Adw.ActionRow(use_markup=False, title="Aucun projet : « + » pour en ajouter un."))
        for p in projects[:40]:
            name = p.get("name") or os.path.basename(p["cwd"].rstrip("/"))
            row = Adw.ActionRow(use_markup=False, title=name, subtitle=p["cwd"])
            self.add_marks(row, p, "projects.mark", cwd=p["cwd"])
            row.add_suffix(self.button("Chat", lambda c=p["cwd"]: self.terms.open_remote_chat(self.server, c)))
            row.add_suffix(self.button("Terminal", lambda c=p["cwd"]: self.terms.open_remote_shell(self.server, c)))
            rm = Gtk.Button(icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                            tooltip_text="Retirer de la liste (rien n'est effacé)")
            rm.connect("clicked", lambda _b, c=p["cwd"], n=name: manage_dialogs.remove_project(
                self, self.ops, self.notify, c, n, self.refresh))
            row.add_suffix(rm)
            g.add(row)
        convs = self.mine(self.convs)[:25]
        if convs:
            g = self.group("Conversations récentes")
            for c in convs:
                title = c.get("title") or c.get("first_prompt") or "(sans titre)"
                row = Adw.ActionRow(use_markup=False, title=title, subtitle=os.path.basename(c["cwd"].rstrip("/")))
                row.set_title_lines(1)
                self.add_marks(row, c, "conversations.mark", session_id=c["session_id"])
                row.add_suffix(self.button("Reprendre", lambda c=c, t=title: self.terms.open_remote_chat(
                    self.server, c["cwd"], c["session_id"], t, c.get("path"))))
                rm = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                tooltip_text="Supprimer (corbeille, 30 jours)")
                rm.connect("clicked", lambda _b, c=c, t=title: manage_dialogs.trash_conversation(
                    self, self.ops, self.notify, {**c, "title": t}, self.refresh))
                row.add_suffix(rm)
                g.add(row)

    # ---- actions ---------------------------------------------------------------------------

    @property
    def terms(self):
        return self.window.terminals

    def joined_tab(self, chat_id):
        for tab in self.terms.tabs():
            eng = getattr(tab, "engine", None)
            if getattr(tab, "remote", None) == self.server.name and getattr(eng, "chat_id", None) == chat_id:
                return tab
        return None

    def join(self, chat, title):
        """Rejoindre un chat en cours : son onglet s'il est déjà ouvert, sinon un nouvel onglet
        branché sur ce chat (fil rejoué puis suivi en direct)."""
        tab = self.joined_tab(chat["chat_id"])
        if tab is not None:
            self.terms.present(tab)
            return
        self.terms.open_remote_chat(self.server, chat["cwd"], chat.get("session_id"), title,
                                    chat.get("path") if chat.get("history_before") else None,
                                    chat_id=chat["chat_id"])

    def add_project(self):
        manage_dialogs.add_project(self, self.ops, self.notify, lambda _cwd: self.refresh(),
                                   where=f"« {self.server.name} »")

    def open_trash(self):
        manage_dialogs.TrashDialog(self.ops, self.notify, self.refresh).present(self)
