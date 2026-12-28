"""Onglet Sessions : les sessions Claude Code ouvertes et l'historique des conversations,
réunis.

    ┌ [☰] [Rechercher…………………………] [Toutes les origines ▾] [Nouvelle session…] ┐
    │ ▾ Ce poste      [+] │ GiGit                         [Nouvelle session ▾] │
    │   Tous les projets  │ ~/Work/GiGit · compte du projet  [Compte de ce…]   │
    │   ● GiGit        4  │ Ouvertes maintenant : cartes des sessions          │
    │ ▸ vps           [+] │ Conversations : aujourd'hui, hier, 7 derniers jours│
    └─────────────────────┴────────────────────────────────────────────────────┘

À gauche l'arbre des machines (`MachineTree`) : ce poste avec ses projets (`ProjectList`),
puis chaque serveur CCS appairé avec les siens (connexion à la demande, état hors ligne,
nœuds dépliés et machines rattachées gardés). À droite, pour ce poste, le projet choisi ou
tous : en-tête, « Ouvertes maintenant » (`SessionCards`) puis « Conversations »
(`ConversationList`) ; pour un serveur, sa vue (`RemoteMachineView`) filtrée sur le projet.
La recherche et le filtre d'origine s'appliquent à ce poste. En fenêtre étroite, l'arbre
se replie (bouton ☰) ; plus étroite encore, les boutons des lignes passent en icônes.
Tri, recherche et filtres : `session_hub` ; arbre : `machine_tree` (purs, testés).

Deux lectures, chacune dans un fil :
- sessions ouvertes, consommation, titres, comptes par projet, mémoire (RAM et inactivité,
  `session_memory`) et contexte (`context_alert`) : toutes les 15 s quand
  l'onglet est affiché (sinon les seules fiches de session, pour le badge) ;
- historique (`conversations.scan`, index incrémental) : toutes les 30 s.
"""

import os
import time

from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from .. import attention, context_alert, conversations, core, project_accounts, project_marks, session_marks, session_memory, sessions, \
    terminal
from .. import session_hub as hub
from .common import caption, clear, in_thread, mark_labels, short_path, string_factory
from .conversation_list import ConversationList
from .project_account_dialog import MENU_LABEL, account_action, account_label, confirm_switch, \
    load_associations, paused_now
from ..settings import load_settings
from .project_list import ProjectList
from .machine_tree import MachineTree
from .. import machine_tree as mt
from . import manage_dialogs
from ..remote import servers
from ..remote.manage import LocalOps
from .share_dialog import share_conversation
from .session_cards import SessionCards, pair, stamp

REFRESH_S = 15
HISTORY_S = 30
HIGHLIGHT_S = 12      # mise en évidence de la session désignée par une notification
COLLAPSE_SP = 800     # en dessous, la liste des projets se replie
COMPACT_SP = 560      # en dessous, boutons en icônes et boutons des cartes sous le texte
ORIGIN_CHOICES = (("Toutes les origines", None), ("VS Code", "vscode"), ("Terminal", "terminal"))
# Bouton du filtre en mode compact (la liste garde les libellés complets).
ORIGIN_SHORT = {"Toutes les origines": "Toutes"}


def bridge_sessions():
    """Conversations des chats du pont local (déjà joint par l'application), hors du fil de
    l'interface : elles se rejoignent dans un onglet au lieu d'être « ouvertes ailleurs »."""
    from ..remote import engine as remote_engine
    return {c.get("session_id") for c in remote_engine.local_chats() if c.get("session_id")}


class SessionsPage(Adw.BreakpointBin):
    def __init__(self, window):
        super().__init__(width_request=360, height_request=300)
        self.window = window
        self.visible_page = False
        self.selected = hub.ALL       # dossier du projet choisi
        self.compact = False
        self.view = None
        self.filter_state = ("", None)
        self.header_signature = None
        # Sessions ouvertes (None tant que la première lecture n'est pas finie).
        self.found = None
        self.project_marked, self.session_marked = {}, {}      # épinglés, importants
        self.usage, self.titles, self.stamps, self.assocs = {}, {}, {}, []
        self.memory, self.contexts, self.heavy_tokens = {}, {}, None
        self.loading_sessions = False
        self.sessions_again = False
        self.counting = False
        # Historique (None tant que la première lecture n'est pas finie).
        self.convs = None
        self.opened = set()
        self.in_bridge = set()          # conversations des chats du pont local (web, autres appareils)
        self.suggestions = {}         # identifiant -> dossier probable (dossier d'origine disparu)
        self.by_id = {}
        self.loading = False
        self.again = None             # relecture demandée pendant une lecture (valeur de `quiet`)
        # Session désignée par une notification : (pid, identifiant, jusqu'à).
        self.highlighted = None
        self.highlight_new = False    # premier relevé après la demande : choisir son projet

        self.build()
        self.install_actions()
        GLib.timeout_add_seconds(REFRESH_S, self._tick_sessions)
        GLib.timeout_add_seconds(HISTORY_S, self._tick_history)

    # ---- construction ------------------------------------------------------------

    def build(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer = Gtk.Box(spacing=8, margin_top=12, margin_bottom=8, margin_start=12, margin_end=12)
        # Machine affichée : None pour ce poste, sinon le nom d'un serveur CCS appairé (choisi
        # dans l'arbre des machines, à gauche).
        self.machine = None
        self.machine_names = []
        self.tab_counts = {}
        self.sidebar_btn = Gtk.ToggleButton(icon_name="sidebar-show-symbolic", valign=Gtk.Align.CENTER,
                                            tooltip_text="Afficher ou masquer l'arbre des machines")
        outer.append(self.sidebar_btn)
        bar = Gtk.Box(spacing=8, hexpand=True)
        self.local_bar = bar          # recherche, filtres et boutons de ce poste
        outer.append(bar)
        self.search = Gtk.SearchEntry(placeholder_text="Rechercher (titre, demandes, projet)…", hexpand=True,
                                      valign=Gtk.Align.CENTER)
        self.search.connect("search-changed", self.on_filter)
        self.search.set_key_capture_widget(self)  # taper n'importe où sur la page lance la recherche
        bar.append(self.search)
        self.origin_drop = Gtk.DropDown(model=Gtk.StringList.new([label for label, _ in ORIGIN_CHOICES]),
                                        tooltip_text="Filtrer par origine", valign=Gtk.Align.CENTER,
                                        factory=string_factory(True), list_factory=string_factory(False))
        self.origin_drop.connect("notify::selected", self.on_filter)
        bar.append(self.origin_drop)
        self.star_btn = Gtk.ToggleButton(icon_name="starred-symbolic", valign=Gtk.Align.CENTER,
                                         tooltip_text="Ne montrer que les projets et les sessions importants")
        self.star_btn.connect("toggled", lambda *_: self.view is not None and (self.conv_list.reset(),
                                                                               self.update(force=True)))
        bar.append(self.star_btn)
        tip = "Nouvelle session : dossier, compte, modèle et permissions au choix"
        self.new_btn = Gtk.Button(label="Nouvelle session…", css_classes=["suggested-action"],
                                  valign=Gtk.Align.CENTER, tooltip_text=tip)
        self.new_icon = Gtk.Button(icon_name="list-add-symbolic", css_classes=["suggested-action"],
                                   valign=Gtk.Align.CENTER, tooltip_text=tip, visible=False)
        for b in (self.new_btn, self.new_icon):
            b.connect("clicked", lambda *_: self.window.new_session())
            bar.append(b)
        for icon, tip, fn in (("folder-new-symbolic", "Ajouter un projet sur ce poste", self.add_project),
                              ("user-trash-symbolic", "Corbeille : conversations supprimées", self.open_trash)):
            b = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tip)
            b.connect("clicked", lambda _b, f=fn: f())
            bar.append(b)
        root.append(outer)
        self.vte_hint = caption(terminal.VTE_HINT)
        self.vte_hint.set_margin_start(12)
        self.vte_hint.set_margin_end(12)
        self.vte_hint.set_margin_bottom(6)
        self.vte_hint.set_visible(False)
        root.append(self.vte_hint)

        self.split = Adw.OverlaySplitView(vexpand=True, min_sidebar_width=210, max_sidebar_width=300,
                                          sidebar_width_fraction=0.27)
        self.split.bind_property("show-sidebar", self.sidebar_btn, "active",
                                 GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        # Barre latérale : l'arbre des machines ; les projets de ce poste sont sous « Ce poste ».
        self.projects = ProjectList(self.select)
        self.tree = MachineTree(self.projects, self.on_tree_select, self.on_tree_add, self.on_tree_open)
        self.split.set_sidebar(self.tree)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=10, margin_bottom=18,
                          margin_start=12, margin_end=12)
        self.header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        content.append(self.header)
        self.cards = SessionCards(self.window, self.load_sessions)
        content.append(self.cards)
        self.conv_list = ConversationList(self)
        content.append(self.conv_list)
        self.clamp = Adw.Clamp(maximum_size=900, tightening_threshold=600, child=content)
        self.scroller.set_child(self.clamp)
        # Contenu : ce poste (« local ») ou la vue d'un serveur (« srv:<nom> »).
        self.machines = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.machines.add_named(self.scroller, "local")
        self.remote_views = {}
        self.split.set_content(self.machines)
        root.append(self.split)
        self.set_child(root)

        # Fenêtre étroite : liste des projets repliée (en surimpression, bouton ☰) ; plus
        # étroite : boutons en icônes. Un seul point de rupture s'applique à la fois.
        collapse = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {COLLAPSE_SP}sp"))
        compact = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {COMPACT_SP}sp"))
        for bp in (collapse, compact):
            bp.add_setter(self.split, "collapsed", True)
            bp.add_setter(self.split, "show-sidebar", False)
        compact.add_setter(self.new_btn, "visible", False)
        compact.add_setter(self.new_icon, "visible", True)
        # Filtre d'origine : « Toutes » au lieu de « Toutes les orig… » ; même sélection.
        compact.add_setter(self.origin_drop, "factory", string_factory(True, ORIGIN_SHORT))
        compact.connect("apply", lambda *_: self.set_compact(True))
        compact.connect("unapply", lambda *_: self.set_compact(False))
        self.add_breakpoint(collapse)
        self.add_breakpoint(compact)

    def install_actions(self):
        # Menus et boutons : sess.external((dossier, conversation)), sess.shell('dossier')
        # (terminal externe), sess.terminal('dossier'), sess.folder('dossier'),
        # sess.rename((dossier, conversation)), sess.preview((dossier, conversation)),
        # sess.new('dossier') (avec des options), sess.account('dossier') (compte du projet).
        actions = Gio.SimpleActionGroup()
        for name, kind, handler in (
                ("external", "(ss)", lambda v: self.start(v.unpack()[0], v.unpack()[1] or None, external=True)),
                ("shell", "s", lambda v: self.window.open_shell(v.get_string(), external=True)),
                ("terminal", "s", lambda v: self.window.open_shell(v.get_string())),
                ("folder", "s", lambda v: sessions.open_folder(v.get_string())),
                ("rename", "(ss)", lambda v: self.rename(*v.unpack())),
                ("preview", "(ss)", lambda v: self.preview(*v.unpack())),
                ("pin", "s", lambda v: self.mark_session(v.get_string(), "pinned")),
                ("important", "s", lambda v: self.mark_session(v.get_string(), "important")),
                ("new", "s", lambda v: self.window.new_session(v.get_string())),
                ("remove", "s", lambda v: self.remove_project(v.get_string())),
                ("rename-project", "s", lambda v: self.rename_project(v.get_string()))):
            a = Gio.SimpleAction.new(name, GLib.VariantType.new(kind))
            a.connect("activate", lambda _a, v, h=handler: h(v))
            actions.add_action(a)
        actions.add_action(account_action(self.window, self.load_sessions))
        self.insert_action_group("sess", actions)

        # Menus « ⋮ » des conversations : conv.preview('<id>'), conv.copy, conv.folder,
        # conv.relocate, conv.rename, conv.external, conv.share.
        cl = self.conv_list
        conv_actions = Gio.SimpleActionGroup()
        for name, handler in (("preview", self.window.preview), ("copy", cl.copy_command),
                              ("folder", cl.open_folder), ("relocate", cl.choose_folder),
                              ("rename", cl.rename), ("external", lambda c: cl.resume(c, "external")),
                              ("trash", self.trash_conversation),
                              ("pin", lambda c: self.mark_session(c.session_id, "pinned")),
                              ("important", lambda c: self.mark_session(c.session_id, "important")),
                              ("share", lambda c: share_conversation(self.window, c))):
            a = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            a.connect("activate", lambda _a, v, h=handler: self.with_conv(v.get_string(), h))
            conv_actions.add_action(a)
        self.insert_action_group("conv", conv_actions)

    # ---- lectures ------------------------------------------------------------------

    def _tick_sessions(self):
        if self.visible_page:
            self.load_sessions()
        else:
            self.count_waiting()  # badge de l'onglet : fiches de session seules, sans journaux
        return True

    def _tick_history(self):
        if self.visible_page:
            self.load_history(quiet=True)
        return True

    def load(self):
        """Relit les sessions ouvertes et l'historique (onglet affiché, renommage…)."""
        self.load_machines()
        self.load_sessions()
        self.load_history()

    def load_sessions(self):
        if self.loading_sessions:
            self.sessions_again = True
            return
        self.loading_sessions = True

        def work():
            try:
                found = sessions.list_sessions()
                usage = {s.pid: sessions.conversation_usage(s) for s in found}
                titles = {s.session_id: sessions.conversation_title(s.cwd, s.session_id) for s in found}
                journals = [sessions.transcript_path(s.cwd, s.session_id) for s in found if s.session_id]
                stamps = {str(p): stamp(p) for p in journals}
                # Lectures de /proc et des journaux : ici, jamais dans le fil principal.
                settings = load_settings()
                memory = session_memory.snapshot(found, settings=settings)
                cfg = context_alert.config(settings)
                contexts = context_alert.contexts_for(found) if cfg["enabled"] else {}
                heavy = cfg["threshold_tokens"] if cfg["enabled"] else None
                bridged = bridge_sessions()
                return found, usage, titles, stamps, load_associations(), (memory, contexts, heavy, bridged)
            except Exception:  # noqa: BLE001 — relevé raté : on garde le précédent
                return None
        in_thread(work, self.sessions_loaded)

    def sessions_loaded(self, result):
        self.loading_sessions = False
        if result is not None:
            self.found, self.usage, titles, self.stamps, self.assocs, extra = result
            self.memory, self.contexts, self.heavy_tokens, self.in_bridge = extra
            self.titles = {sid: t for sid, t in titles.items() if t}   # titre seul, sans repli
            self.opened = {s.session_id for s in self.found if s.session_id}
            self.set_badge(self.found)
            self.apply_highlight()
            self.update(quiet=True)
        if self.sessions_again:
            self.sessions_again = False
            self.load_sessions()

    def load_history(self, quiet=False):
        """Relit l'historique dans un fil. `quiet` (relecture périodique) : pas de re-rendu
        pendant que l'utilisateur a un menu ouvert ou le focus dans la liste."""
        if self.loading:
            self.again = quiet if self.again is None else (self.again and quiet)
            return
        self.loading = True
        if self.convs is None:
            self.conv_list.show_waiting()

        def work():
            try:
                convs = conversations.scan()
                return convs, conversations.open_ids(), conversations.suggest_folders(convs), bridge_sessions()
            except Exception as e:  # noqa: BLE001 — affiché plutôt qu'un sablier sans fin
                return e
        in_thread(work, lambda result: self.history_loaded(result, quiet))

    def history_loaded(self, result, quiet):
        self.loading = False
        if isinstance(result, Exception):
            if self.convs is None:   # relecture ratée : on garde la liste déjà affichée
                self.convs = []
                self.conv_list.show_error(str(result))
                self.update(convs=False)
        else:
            self.convs, self.opened, self.suggestions, self.in_bridge = result
            self.by_id = {c.session_id: c for c in self.convs}
            self.update(cards=False, quiet=quiet)
        if self.again is not None:
            quiet, self.again = self.again, None
            self.load_history(quiet)

    # ---- badge et mise en évidence ------------------------------------------------

    def count_waiting(self):
        if self.counting:
            return
        self.counting = True

        def done(found):
            self.counting = False
            self.set_badge(found)
        in_thread(sessions.list_sessions, done)

    def set_badge(self, found):
        """Nombre de sessions qui attendent une réponse sur l'onglet (point d'attention s'il
        n'est pas affiché)."""
        page = self.window.stack.get_page(self.window.stack.get_child_by_name("sessions"))
        if page is None:
            return
        n = attention.waiting_count(found)
        page.set_badge_number(n)
        page.set_needs_attention(n > 0 and not self.visible_page)

    def highlight(self, pid, session_id):
        """Met en évidence la carte de cette session (clic sur une notification) : son projet
        est choisi au prochain relevé."""
        self.highlighted = (pid, session_id, time.time() + HIGHLIGHT_S)
        self.highlight_new = True
        self.load_sessions()

    def apply_highlight(self):
        """Premier relevé après la demande : choisit le projet de la session (et retire les
        filtres qui la cacheraient), ou prévient qu'elle est fermée et montre son projet."""
        if not self.highlight_new or self.highlighted is None:
            return
        self.highlight_new = False
        pid, sid, _until = self.highlighted
        target = attention.match_session(self.found, pid, sid)
        if target is None:
            self.highlighted = None
            self.window.toast("Cette session n'est plus ouverte")
            ref = f"{pid}:{sid}" if pid and sid else str(pid or sid or "")
            cwd = hub.project_for_ref(ref, [], self.convs or [])
            if cwd is not None:
                self.choose(cwd)
            return
        query, origin = self.filter_state
        if not hub.filter_sessions([target], query, origin, titles=self.titles):
            self.clear_filters()
        self.choose(target.cwd)

    def highlight_target(self):
        if self.highlighted is None or self.found is None:
            return None
        pid, sid, until = self.highlighted
        if time.time() > until:
            self.highlighted = None
            return None
        return attention.match_session(self.found, pid, sid)

    def scroll_to(self, widget):
        ok, rect = widget.compute_bounds(self.clamp)
        if ok:
            self.scroller.get_vadjustment().set_value(max(0.0, rect.get_y() - 12))
        return False

    def default_folder(self):
        """Dossier proposé pour une nouvelle session : projet choisi, sinon le plus récent."""
        if self.selected and os.path.isdir(self.selected):
            return self.selected
        for e in (self.view.entries[1:] if self.view is not None else ()):
            if e.cwd and e.exists:
                return e.cwd
        return str(core.paths().home)

    # ---- choix du projet, filtres ----------------------------------------------------

    def origin(self):
        i = self.origin_drop.get_selected()
        return ORIGIN_CHOICES[i][1] if i < len(ORIGIN_CHOICES) else None

    def on_filter(self, *_):
        state = (self.search.get_text(), self.origin())
        if state == self.filter_state:
            return
        self.filter_state = state
        self.conv_list.reset()
        self.update(force=True)
        self.scroller.get_vadjustment().set_value(0)

    def clear_filters(self):
        self.filter_state = ("", None)
        self.search.set_text("")
        self.origin_drop.set_selected(0)
        self.star_btn.set_active(False)

    def choose(self, cwd):
        """Choisit un projet sans redessiner (le rendu suit)."""
        if cwd != self.selected:
            self.selected = cwd
            self.conv_list.reset()

    def select(self, cwd):
        """Projet choisi dans la liste (hub.ALL : tous)."""
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)
        if cwd == self.selected:
            return
        self.choose(cwd)
        self.update(force=True)
        self.scroller.get_vadjustment().set_value(0)

    def set_compact(self, compact):
        if compact != self.compact:
            self.compact = compact
            # Appelé pendant l'allocation de la fenêtre : rendu au tour suivant.
            GLib.idle_add(lambda: (self.view is not None and self.update(force=True), False)[1])

    def rerender(self):
        """Re-rendu après un changement des onglets du terminal intégré (boutons « Afficher »)."""
        if self.view is not None:
            self.update(force=True, quiet=True)

    # ---- rendu ---------------------------------------------------------------

    def update(self, cards=True, convs=True, force=False, quiet=False):
        """Recalcule ce qui est affiché et redessine les parties demandées. `quiet` : pas de
        re-rendu d'une partie dont un menu est ouvert."""
        if self.found is None and self.convs is None:
            return
        query, origin = self.filter_state
        self.project_marked, self.session_marked = project_marks.load(), session_marks.load()
        self.view = hub.build(self.convs or [], self.found or [], self.selected, query, origin, self.titles,
                              self.suggestions, self.assocs, marks=self.project_marked,
                              session_marked=self.session_marked, important=self.star_btn.get_active())
        self.selected = self.view.selected.cwd
        self.vte_hint.set_visible(not self.window.terminals.available)
        self.projects.show(self.view.entries, self.selected)
        self.update_status(mt.LOCAL)
        self.render_header()
        if cards and self.found is not None and not (quiet and self.cards.busy()):
            self.cards.in_bridge = self.in_bridge
            self.cards.session_marked = self.session_marked
            card = self.cards.render(self.view.sessions, self.usage, self.titles, self.stamps,
                                     self.view.selected.cwd is hub.ALL, self.highlight_target(), self.compact,
                                     memory=self.memory, contexts=self.contexts, on_close=self.close_session,
                                     heavy_tokens=self.heavy_tokens)
            if card is not None:
                GLib.timeout_add(80, self.scroll_to, card)
        if convs and self.convs is not None and not (quiet and self.conv_list.busy()):
            self.render_conversations(force)

    def render_conversations(self, force=False):
        v = self.view
        empty_all = not self.convs and not self.found and not v.filtering
        self.conv_list.render(v.conversations, v.total, v.filtering, v.selected.cwd is hub.ALL, self.compact,
                              empty_all, force)

    # ---- machines : ce poste et les serveurs CCS -------------------------------------

    def load_machines(self):
        """Arbre à jour (serveur appairé ou retiré dans les Réglages) ; reconnecte les machines
        rattachées (onglets ouverts) ou dépliées."""
        try:
            names = [srv.name for srv in servers.load()]
        except Exception:  # noqa: BLE001 — fichier des serveurs illisible : ce poste seulement
            names = []
        if not self.tree.show_machines(names):
            return
        self.machine_names = names
        for name in [n for n in self.remote_views if n not in names]:      # serveur retiré
            view = self.remote_views.pop(name)
            view.stop()
            self.machines.remove(view)
        if self.machine is not None and self.machine not in names:
            self.show_machine(None)
        for name in self.tree.to_restore():
            view = self.ensure_view(name)
            if view is not None:
                view.refresh()
        self.update_status()

    def current_machine(self):
        """Machine affichée : None pour ce poste, sinon le nom du serveur."""
        return self.machine

    def ensure_view(self, name):
        """Vue (et connexion) d'un serveur appairé, créée au premier besoin ; None s'il ne l'est plus."""
        view = self.remote_views.get(name)
        if view is None:
            server = servers.get(name)
            if server is None:
                return None
            from .remote_machine import RemoteMachineView
            from .terminals import gui_dispatch
            view = RemoteMachineView(self.window, server, gui_dispatch)
            view.on_loaded = lambda v, n=name: self.remote_loaded(n, v)
            view.conn.listeners.add(lambda _state, n=name: self.update_status(n))
            self.remote_views[name] = view
            self.machines.add_named(view, f"srv:{name}")
        return view

    def show_machine(self, name):
        """Affiche un serveur (ou ce poste avec None) ; faux s'il n'est pas appairé."""
        self.load_machines()
        if name is not None and name not in self.machine_names:
            return False
        view = None if name is None else self.ensure_view(name)
        if name is not None and view is None:
            return False
        self.machine = name
        self.local_bar.set_visible(name is None)
        if view is None:
            self.machines.set_visible_child_name("local")
        else:
            self.machines.set_visible_child(view)
        mid = mt.LOCAL if name is None else name
        if self.tree.current[0] != mid:              # choisi hors de l'arbre (adresse, test)
            self.tree.open(mid)
            self.tree.mark(mid, self.selected if view is None else view.only)
            if view is None and self.view is not None:
                self.projects.show(self.view.entries, self.selected)
        return True

    def on_tree_select(self, machine, cwd):
        """Projet choisi dans l'arbre : ce poste (liste de projets) ou un serveur (sa vue, filtrée)."""
        if machine == mt.LOCAL:
            self.show_machine(None)
            self.select(cwd)
            return
        if not self.show_machine(machine):
            return
        self.remote_views[machine].focus(cwd)
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    def on_tree_add(self, machine):
        """« + » d'un nœud : nouvelle session sur ce poste, nouveau projet sur un serveur."""
        if machine == mt.LOCAL:
            self.window.new_session()
            return
        view = self.ensure_view(machine)
        if view is not None:
            view.add_project()

    def on_tree_open(self, machine):
        """Nœud déplié : la machine se connecte et ses projets sont lus."""
        if machine != mt.LOCAL:
            view = self.ensure_view(machine)
            if view is not None:
                view.refresh()

    def address(self):
        """Adresse du projet affiché : « projet/<chemin> » ici, « projet~<machine>/<chemin> » ailleurs."""
        if self.machine is None:
            return mt.project_sub(mt.LOCAL, self.selected) if self.selected else None
        view = self.remote_views.get(self.machine)
        return mt.project_sub(self.machine, view.only) if view is not None and view.only else None

    def go_to(self, sub):
        """Ouvre l'adresse d'un projet (voir `address`) ; faux si elle n'est pas reconnue."""
        target = mt.parse_project(sub)
        if target is None:
            return False
        machine, cwd = target
        self.tree.open(machine)
        self.tree.mark(machine, cwd)
        self.on_tree_select(machine, cwd)
        return machine == mt.LOCAL or machine in self.remote_views

    def remote_loaded(self, name, view):
        """Lecture d'un serveur finie : ses projets dans l'arbre, son état à jour."""
        self.tree.set_projects(name, view.projects)
        self.update_status(name)

    def update_status(self, only=None):
        """Texte d'état des nœuds (tous, ou la machine `only`) : connexion, en cours, onglets."""
        for m in mt.roots(self.machine_names):
            if only is not None and m.id != only:
                continue
            tabs = self.tab_counts.get(m.id, 0)
            if m.id == mt.LOCAL:
                text, offline = mt.status(m, live=len(self.found or []), tabs=tabs)
            else:
                view = self.remote_views.get(m.id)
                text, offline = mt.status(m, view.conn.state if view else None,
                                          live=len(view.live()) if view else 0, tabs=tabs)
            self.tree.set_status(m.id, text, offline)

    def tabs_changed(self):
        """Onglets ouverts ou fermés : machines rattachées (gardées) et compteurs des nœuds."""
        tabs = self.window.terminals.tabs() if getattr(self.window, "terminals", None) else []
        self.tab_counts = mt.tabs_by_machine(getattr(getattr(t, "state", None), "remote", None)
                                             or getattr(t, "remote", None) for t in tabs)
        self.tree.sync_tabs(self.tab_counts)
        self.update_status()

    # ---- gestion sur ce poste : ajouter, retirer, corbeille --------------------------

    @property
    def local_ops(self):
        if getattr(self, "_local_ops", None) is None:
            from .terminals import gui_dispatch
            self._local_ops = LocalOps(gui_dispatch)
        return self._local_ops

    def add_project(self):
        manage_dialogs.add_project(self, self.local_ops, self.window.toast,
                                   lambda cwd: (self.load_history(), self.select(cwd)))

    def remove_project(self, cwd):
        name = os.path.basename(cwd.rstrip("/")) or cwd
        manage_dialogs.remove_project(self, self.local_ops, self.window.toast, cwd, name,
                                      lambda: (self.choose(hub.ALL) if self.selected == cwd else None,
                                               self.load_history()))

    def rename_project(self, cwd):
        """« Renommer… » : le dossier du projet ; on suit le projet sous son nouveau chemin."""
        name = os.path.basename(cwd.rstrip("/")) or cwd

        def done(new):
            if self.selected == cwd:
                self.choose(new)
            self.load_history()
        manage_dialogs.rename_project(self, self.local_ops, self.window.toast, cwd, name, done)

    def mark_session(self, session_id, what):
        """Épingle (`pinned`) ou marque importante (`important`) une session, ou l'inverse."""
        mark = session_marks.load().get(session_id) or session_marks.NONE
        self.save_mark(lambda: session_marks.set_mark(session_id, **{what: not mark[what]}))

    def mark_project(self, cwd, what):
        mark = project_marks.load().get(cwd) or {}
        self.save_mark(lambda: project_marks.set_mark(cwd, **{what: not mark.get(what)}))

    def save_mark(self, write):
        try:
            write()
        except (OSError, ValueError) as e:
            self.window.toast(f"Modification impossible : {getattr(e, 'strerror', None) or e}")
            return
        self.update(force=True)

    def trash_conversation(self, conv):
        title = self.titles.get(conv.session_id) or conv.title or conv.first_prompt or ""
        manage_dialogs.trash_conversation(self, self.local_ops, self.window.toast,
                                          {"path": conv.path, "session_id": conv.session_id, "cwd": conv.cwd,
                                           "title": title}, self.load_history)

    def open_trash(self):
        manage_dialogs.TrashDialog(self.local_ops, self.window.toast, self.load_history).present(self)

    def render_header(self):
        e = self.view.selected
        active = core.active_profile_name()
        embedded = self.window.terminals.available
        # « Nouvelle session… » de la barre : action principale tant qu'aucun projet n'est choisi.
        for b in (self.new_btn, self.new_icon):
            (b.add_css_class if e.cwd is hub.ALL else b.remove_css_class)("suggested-action")
        if e.cwd is hub.ALL:
            sub = f"{hub.plural(self.view.projects, 'projet')} · {hub.plural(len(self.convs or []), 'conversation')}"
            signature = ("tous", sub)
            paused = account = None
        else:
            paused = paused_now() if self.assocs else False
            account = project_accounts.card_text(e.cwd, active, paused, self.assocs) if e.cwd else None
            signature = ("projet", e.cwd, e.name, e.exists, e.moved_to, account, active, embedded, e.pinned, e.important)
        if signature == self.header_signature:
            return
        self.header_signature = signature
        clear(self.header)
        top = Gtk.Box(spacing=12)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        titles.append(Gtk.Label(label=e.name, xalign=0, css_classes=["title-2"], ellipsize=Pango.EllipsizeMode.END,
                                tooltip_text=e.cwd or None))
        top.append(titles)
        self.header.append(top)
        if e.cwd is hub.ALL:
            titles.append(caption(sub))
            return
        where = short_path(e.cwd) if e.cwd else "dossier inconnu"
        titles.append(Gtk.Label(label=where, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                css_classes=["caption", "dim-label"], tooltip_text=e.cwd or None))
        if e.cwd:
            for icon, tip, what, on in zip(("view-pin-symbolic", "starred-symbolic"),
                                           mark_labels(e.pinned, e.important, feminine=False),
                                           ("pinned", "important"), (e.pinned, e.important)):
                b = Gtk.ToggleButton(icon_name=icon, tooltip_text=tip, active=bool(on), valign=Gtk.Align.CENTER,
                                     css_classes=["flat"])
                b.connect("clicked", lambda _b, w=what: self.mark_project(e.cwd, w))
                top.append(b)
            top.append(self.new_session_button(e, embedded))
        if not e.exists:
            text = "Dossier introuvable"
            if e.moved_to:
                text += f" : déplacé vers {short_path(e.moved_to)} ? Reprends une conversation pour l'y copier."
            self.header.append(caption(text, error=True))
        if e.cwd:
            line = Gtk.Box(spacing=8)
            label = account_label(e.cwd, active, self.assocs, paused)
            if label is None:
                label = caption("Aucun compte associé : les sessions utilisent le compte actif"
                                + (f" ({active})." if active else "."))
            label.set_hexpand(True)
            label.set_valign(Gtk.Align.CENTER)
            line.append(label)
            choose = Gtk.Button(label=MENU_LABEL, css_classes=["flat"], valign=Gtk.Align.CENTER,
                                action_name="sess.account", tooltip_text="Compte proposé à l'ouverture d'une "
                                                                         "session de ce projet")
            choose.set_action_target_value(GLib.Variant.new_string(e.cwd))
            line.append(choose)
            self.header.append(line)

    def new_session_button(self, e, embedded):
        menu = Gio.Menu()
        cwd = GLib.Variant.new_string(e.cwd)
        entries = []
        if embedded:
            entries.append(("Dans un terminal externe", "sess.external", pair(e.cwd)))
        entries += [("Terminal ici", "sess.terminal", cwd), ("Ouvrir le dossier", "sess.folder", cwd),
                    ("Renommer…", "sess.rename-project", cwd), ("Retirer de la liste…", "sess.remove", cwd)]
        for label, action, target in entries:
            item = Gio.MenuItem.new(label, None)
            item.set_action_and_target_value(action, target)
            menu.append_item(item)
        new = Adw.SplitButton(label="Nouvelle session", menu_model=menu, valign=Gtk.Align.CENTER,
                              sensitive=e.exists, css_classes=["suggested-action"],
                              tooltip_text="Nouvelle session : compte, modèle, effort et droits au choix")
        # Comme « Nouveau chat » du web : toujours par le dialogue des paramètres
        new.connect("clicked", lambda *_: self.window.new_session(e.cwd))
        return new

    # ---- actions -------------------------------------------------------------

    def close_session(self, s):
        """« Fermer » d'une session inactive (après la confirmation de la carte) : arrêt propre
        du processus, puis relecture ; la conversation reste reprenable."""
        ok = sessions.terminate(s.pid, s.proc_start)
        self.window.toast("Session fermée" if ok else "Session déjà fermée")
        GLib.timeout_add(800, lambda: (self.load_sessions(), False)[1])

    def with_conv(self, session_id, handler):
        conv = self.by_id.get(session_id)
        if conv is not None:
            handler(conv)

    def start(self, cwd, resume=None, title=None, external=False):
        """Ouvre (ou reprend) une session ; si le projet utilise un autre compte que l'actif,
        la bascule est d'abord proposée."""
        confirm_switch(self.window, cwd, lambda: self.open_now(cwd, resume, title, external))

    def open_now(self, cwd, resume=None, title=None, external=False):
        where = self.window.open_claude(cwd, resume or None, title, external)
        if where == "externe":
            self.window.toast("Conversation reprise dans un nouveau terminal" if resume
                              else "Nouvelle session lancée dans un terminal")
        for delay in (2000, 8000):  # le temps que la session apparaisse
            GLib.timeout_add(delay, lambda: (self.visible_page and self.load_sessions(), False)[1])

    def rename(self, cwd, session_id):
        conv = self.by_id.get(session_id)
        current = (self.titles.get(session_id) or (conv.title if conv else None)
                   or sessions.conversation_title(cwd, session_id) or "")
        self.window.rename_conversation(session_id, cwd=cwd, current=current)

    def preview(self, cwd, session_id):
        path = sessions.transcript_path(cwd, session_id)

        def work():
            try:
                return conversations.from_journal(path, cwd)
            except OSError as e:
                return e

        def done(conv):
            if isinstance(conv, OSError):
                self.window.toast(f"Aperçu impossible : {conv.strerror or conv}")
            else:
                self.window.preview(conv)
        in_thread(work, done)
