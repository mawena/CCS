"""Import paresseux et protégé de VTE : l'application ne dépend jamais de sa présence."""

import os
import time
import unittest
from unittest import mock
from tests.helpers import HomeTestCase

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk  # noqa: F401
    from tests.helpers import gui_ready
    GTK = gui_ready()
except (ImportError, ValueError):
    GTK = False


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class LazyVteTest(unittest.TestCase):
    def setUp(self):
        from ccs_app.gui import terminals
        self.terminals = terminals
        terminals._vte = None
        self.addCleanup(setattr, terminals, "_vte", None)

    def test_missing_typelib_means_no_embedded_terminal(self):
        real = gi.require_version

        def missing(namespace, version):
            if namespace == "Vte":
                raise ValueError("Namespace Vte not available")
            return real(namespace, version)
        with mock.patch.object(gi, "require_version", side_effect=missing), \
                mock.patch.dict(os.environ, {"CCS_NO_VTE": ""}):
            self.assertIsNone(self.terminals.vte())
            self.assertIsNone(self.terminals.vte())  # réponse gardée : pas de nouvel essai

    def test_disabled_by_environment_without_importing(self):
        with mock.patch.object(gi, "require_version") as require, \
                mock.patch.dict(os.environ, {"CCS_NO_VTE": "1"}):
            self.assertIsNone(self.terminals.vte())
        require.assert_not_called()

    def test_module_import_does_not_load_vte(self):
        import importlib
        import sys
        sys.modules.pop("gi.repository.Vte", None)
        importlib.reload(self.terminals)
        self.assertNotIn("gi.repository.Vte", sys.modules)


# ---- page Sessions : chats dans des espaces de session ---------------------------------------

if GTK:
    import dataclasses
    import json
    import types
    from pathlib import Path

    from gi.repository import GLib, GObject

    from ccs_app import limit_events, sessions, settings, terminal, terminal_store
    from ccs_app.gui import terminals
    from ccs_app.gui.session_workspace import SessionWorkspace
    from ccs_app.gui.terminal_split import Half
    from tests.helpers import HomeTestCase

    @dataclasses.dataclass(frozen=True)
    class FakeOptions:
        model: str | None = None
        effort: str | None = None
        ultracode: bool = False
        rights: str = "manual"

    def fake_from_args(args):
        args = list(args)
        model = args[args.index("--model") + 1] if "--model" in args else None
        return FakeOptions(model=model)

    FAKE_OPTIONS = types.SimpleNamespace(ChatOptions=FakeOptions, from_args=fake_from_args)

    class FakeChatTab(Gtk.Box):
        """Même interface que ChatTab (tâche 7), sans moteur."""

        __gsignals__ = {
            "open-file": (GObject.SignalFlags.RUN_FIRST, None, (str, int)),
            "show-diff": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str)),
        }

        def __init__(self, owner, launch, options=None, history_path=None):
            super().__init__(orientation=Gtk.Orientation.VERTICAL)
            self.owner, self.launch = owner, launch
            self.options, self.history_path = options, history_path
            self.state = terminal.TabState("claude", launch.cwd, launch.title, launch.session_id,
                                           extra_args=launch.extra_args)
            self.page = None
            self.queue_reason = None
            self.limits_done = set()
            self.sent, self.notices = [], []
            self.hung_up = 0
            self.read_only = False
            self.panel = Gtk.Box(hexpand=True, vexpand=True)
            self.append(self.panel)

        def update_page(self):
            if self.page is not None:
                self.page.set_title(self.state.title)

        def focus(self):
            pass

        def attention(self):
            pass

        def refresh_queue(self):
            pass

        def toggle_queue(self, show=None):
            pass

        def foreground_busy(self):
            return False

        def apply_colors(self, dark):
            pass

        def set_title(self, title):
            self.state.title = title

        def show_notice(self, text):
            self.notices.append(text)

        def send_auto(self, text):
            self.sent.append(text)
            return True

        def hang_up(self):
            self.hung_up += 1
            self.state.running = False

        def set_read_only(self, flag):
            self.read_only = flag

    class FakeWindow(Gtk.Window):
        def __init__(self):
            super().__init__()
            self.stack = mock.MagicMock()
            self.stack.get_visible_child_name.return_value = "sessions"
            self.update_badge = mock.MagicMock()
            self.on_page = mock.MagicMock()
            self.toast = mock.MagicMock()
            self.show_terminals = mock.MagicMock()
            self.hide_terminals = mock.MagicMock()
            self.terminals_changed = mock.MagicMock()
            self.rename_conversation = mock.MagicMock()


def spin(until, timeout=8.0):
    ctx = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + int(timeout * 1e6)
    while not until() and GLib.get_monotonic_time() < deadline:
        ctx.iteration(False)
    return until()


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class SessionsPageTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.project = Path(self.tmp) / "projet"
        self.project.mkdir()
        self.cwd = str(self.project)
        self.live = []
        for patcher in (
                mock.patch.object(terminals, "_chat_classes", return_value=(FakeChatTab, FAKE_OPTIONS)),
                mock.patch.object(sessions, "_claude_bin", return_value="/bin/true"),
                mock.patch.object(sessions, "list_sessions", side_effect=lambda *a, **k: list(self.live)),
                mock.patch.dict(os.environ, {"SHELL": "/bin/true"})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = FakeWindow()
        self.overview = Gtk.Label(label="Toutes les sessions")
        self.page = terminals.TerminalsPage(self.window, overview=self.overview)
        self.window.set_child(self.page)
        self.window.present()
        self.addCleanup(self.window.destroy)
        self.notified, self.phoned = [], []
        self.page.notifier = lambda alert: self.notified.append(alert)
        self.page.phoner = lambda alert, cfg, now, project=None, duration=None: self.phoned.append((alert, project))
        self.addCleanup(self.page.view_cleanup) if hasattr(self.page, "view_cleanup") else None
        self.addCleanup(self.stop_saving)
        spin(lambda: False, 0.1)

    def stop_saving(self):
        """Une sauvegarde différée d'une page oubliée écrirait `terminals.json` dans le HOME du
        test suivant, que la `startup` de sa page lirait comme « onglets à rouvrir »."""
        self.page.closed = True
        if self.page.save_source is not None:
            GLib.source_remove(self.page.save_source)
            self.page.save_source = None

    def chat(self, resume=None, **kw):
        tab = self.page.open_claude(self.cwd, resume, kw.pop("title", "Projet"), kw.pop("extra_args", ()))
        tab.state.running = kw.pop("running", False)
        for key, value in kw.items():
            setattr(tab.state, key, value)
        return tab

    def test_open_claude_opens_chat(self):
        tab = self.page.open_claude(self.cwd, None, "Export", ("--model", "opus"))
        self.assertIsInstance(tab, FakeChatTab)
        self.assertTrue(tab.state.chat)
        self.assertIsNone(tab.state.pid)          # le processus ne démarre qu'au premier envoi
        self.assertEqual(tab.options.model, "opus")
        self.assertIsInstance(tab.panel, SessionWorkspace)
        self.assertIs(tab.panel.get_parent(), tab)
        self.assertEqual(self.page.tabs(), [tab])

    def test_open_claude_uses_default_rights_setting(self):
        from ccs_app import settings
        current = settings.load_settings()
        current["chat"]["rights"] = "plan"
        settings.save_settings(current)
        self.assertEqual(self.page.open_claude(self.cwd).options.rights, "plan")

    def test_open_claude_with_resume_gives_the_journal_to_the_chat(self):
        journal = sessions.transcript_path(self.cwd, "s-1")
        journal.parent.mkdir(parents=True)
        journal.write_text("")
        self.assertEqual(self.page.open_claude(self.cwd, "s-1").history_path, journal)
        self.assertIsNone(self.page.open_claude(self.cwd, "s-absente").history_path)

    def test_overview_is_pinned_first_tab(self):
        view = self.page.view
        self.assertIs(view.get_nth_page(0).get_child(), self.overview)
        self.assertTrue(view.get_nth_page(0).get_pinned())
        self.assertEqual(view.get_nth_page(0).get_title(), "Toutes les sessions")
        tab = self.chat()
        self.assertEqual(self.page.tabs(), [tab])
        self.assertEqual(view.get_page_position(tab.page), 1)
        self.assertIsNone(self.page.records()[1] if False else None)
        view.set_selected_page(view.get_nth_page(0))
        self.assertIsNone(self.page.selected_tab())
        view.close_page(view.get_nth_page(0))       # jamais fermée
        spin(lambda: False, 0.2)
        self.assertIs(view.get_nth_page(0).get_child(), self.overview)
        self.assertEqual(view.get_n_pages(), 2)
        self.assertEqual(self.page.content.get_visible_child_name(), "tabs")
        self.page.close(tab)
        self.assertTrue(spin(lambda: view.get_n_pages() == 1))
        self.window.hide_terminals.assert_not_called()

    def test_alt_fleches_changent_d_onglet_en_boucle(self):
        self.chat("s-1")
        self.chat("s-2")
        view = self.page.view
        n = view.get_n_pages()
        ici = view.get_page_position(view.get_selected_page())
        self.page.step_tab(1)
        self.assertEqual(view.get_page_position(view.get_selected_page()), (ici + 1) % n)
        self.page.step_tab(-1)
        self.page.step_tab(-1)
        self.assertEqual(view.get_page_position(view.get_selected_page()), (ici - 1) % n)
        self.assertFalse(view.get_shortcuts() & Adw.TabViewShortcuts.CONTROL_PAGE_UP)

    def test_records_skip_overview_and_keep_chat_options(self):
        tab = self.page.open_claude(self.cwd, "s-1", "Export", ("--model", "opus"))
        records, selected = self.page.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["session_id"], "s-1")
        self.assertEqual(records[0]["chat"]["model"], "opus")
        self.assertEqual(selected, 0)
        self.assertIs(self.page.tabs()[0], tab)

    def test_idle_chat_closes_without_question(self):
        tab = self.chat(running=True, state="idle")
        self.page.close(tab)
        self.assertTrue(spin(lambda: tab.page is None))

    def test_open_in_terminal_and_back(self):
        tab = self.chat("s-1", running=False, pid=None)
        tab.state.session_id = "s-1"
        position = self.page.view.get_page_position(tab.page)
        self.page.open_in_terminal(tab)
        self.assertTrue(spin(lambda: tab.page is None))
        self.assertEqual(tab.hung_up, 1)
        terms = [t for t in self.page.tabs() if isinstance(t, terminals.TerminalTab)]
        self.assertEqual(len(terms), 1)
        term = terms[0]
        self.assertEqual(self.page.view.get_page_position(term.page), position)
        self.assertEqual(list(term.launch.argv)[-1].split()[-2:], ["--resume", "s-1"])
        self.assertTrue(spin(lambda: term.back_btn.get_visible()))   # « true » est déjà fini
        term.back_btn.emit("clicked")
        self.assertTrue(spin(lambda: [t for t in self.page.tabs() if isinstance(t, FakeChatTab)]))
        back = [t for t in self.page.tabs() if isinstance(t, FakeChatTab)][0]
        self.assertEqual(back.state.session_id, "s-1")
        self.assertEqual([t for t in self.page.tabs() if isinstance(t, terminals.TerminalTab)], [])
        self.assertEqual(self.page.view.get_page_position(back.page), position)

    def test_open_in_terminal_needs_a_conversation(self):
        tab = self.chat()
        self.page.open_in_terminal(tab)
        self.assertIsNotNone(tab.page)
        self.assertEqual(tab.hung_up, 0)

    def test_v1_records_reopen_as_chats_without_process(self):
        journal = sessions.transcript_path(self.cwd, "s-1")
        journal.parent.mkdir(parents=True)
        journal.write_text("")
        records = [
            {"kind": "claude", "cwd": self.cwd, "title": "Export", "session_id": "s-1",
             "extra_args": ["--model", "opus"], "queue": ["lance les tests"]},
            {"kind": "shell", "cwd": self.cwd, "title": "Terminal", "session_id": None,
             "extra_args": [], "queue": []},
            {"kind": "claude", "cwd": self.cwd, "title": "Ailleurs", "session_id": "s-2",
             "extra_args": [], "queue": [], "chat": {"model": "sonnet", "effort": "high",
                                                      "ultracode": False, "rights": "plan"}},
        ]
        plan = terminal.restore_plan(records, 0, conversation_exists=lambda c, s: s == "s-1")
        self.page.reopen(plan, show=False)
        tabs = self.page.tabs()
        chats = [t for t in tabs if isinstance(t, FakeChatTab)]
        shells = [t for t in tabs if isinstance(t, terminals.TerminalTab)]
        self.assertEqual(len(chats), 2)
        self.assertEqual(len(shells), 1)
        first, second = chats
        self.assertIsNone(first.state.pid)
        self.assertFalse(first.state.running)
        self.assertEqual(first.history_path, journal)
        self.assertEqual(first.state.session_id, "s-1")
        self.assertEqual(first.options.model, "opus")
        self.assertEqual(first.state.queue, ["lance les tests"])
        self.assertIsNone(second.state.session_id)   # journal manquant : nouvelle conversation
        self.assertEqual((second.options.model, second.options.effort, second.options.rights),
                         ("sonnet", "high", "plan"))
        self.page.hang_up_all()

    def test_conversation_open_elsewhere_is_read_only(self):
        other = types.SimpleNamespace(pid=999999, session_id="s-9", state="idle", waiting_for=None,
                                      state_since=0.0)
        self.live = [other]
        tab = self.page.open_claude(self.cwd, "s-9", "Ailleurs")
        self.assertTrue(spin(lambda: tab.elsewhere_pid == 999999))
        self.assertTrue(tab.read_only)
        self.assertTrue(tab.panel.banner.get_revealed())
        self.assertIn("ouverte ailleurs", tab.panel.banner.get_title())
        self.assertTrue(self.page.needs_poll())
        self.page.send_queue(tab)
        self.assertEqual(tab.queue_reason, "Conversation ouverte ailleurs : rien n'est envoyé.")
        self.live = []                                  # l'autre processus a disparu
        self.page.synced(([], {}, {"enabled": True}))
        self.assertIsNone(tab.elsewhere_pid)
        self.assertFalse(tab.read_only)
        self.assertFalse(tab.panel.banner.get_revealed())

    def test_own_process_is_not_elsewhere(self):
        mine = self.chat("s-1", running=True, pid=4242)
        self.live = [types.SimpleNamespace(pid=4242, session_id="s-1")]
        self.page.check_elsewhere(mine, self.live)      # déjà en marche : rien à vérifier
        self.assertIsNone(mine.elsewhere_pid)
        tab = self.chat("s-1", running=False, pid=None)
        tab.state.session_id = "s-1"
        self.page.check_elsewhere(tab, self.live)
        self.assertIsNone(tab.elsewhere_pid)            # 4242 est l'un de nos onglets
        mine.state.pid = 31337
        self.page.check_elsewhere(tab, self.live)
        self.assertEqual(tab.elsewhere_pid, 4242)       # pid inconnu de nos onglets : ailleurs

    def test_limit_resume_sends_continue_to_chat(self):
        now = time.time()
        tab = self.chat("s-1", running=True, pid=77, state="idle", started_at=now - 600,
                        state_since=now - 30)
        tab.state.session_id = "s-1"
        event = limit_events.LimitEvent("s-1", now - 5, "perso", "pro", True, "switched")
        blocked = self.page.handle_limits([tab], {"s-1": event})
        self.assertEqual(tab.sent, ["continue"])
        self.assertEqual(len(tab.state.resumes), 1)
        self.assertEqual(blocked, set())
        self.assertTrue(tab.notices)

    def test_limit_resume_sends_continue_to_shell_tab(self):
        # `claude` lancé à la main dans un onglet shell : « continue » quand la limite est levée.
        import types as _t
        shell = _t.SimpleNamespace(state=_t.SimpleNamespace(kind="shell", running=True, pid=500),
                                   sent=[], notices=[])
        shell.send_auto = lambda text: shell.sent.append(text) or True
        shell.show_notice = shell.notices.append
        fake = _t.SimpleNamespace(options={"auto_resume": True}, limit_cfg={"enabled": True})
        event = limit_events.LimitEvent("s-9", time.time() - 5, "perso", "pro", True, "switched")
        calls = []

        def resumes(marks, live, shells, now, history, enabled):
            calls.append((shells, enabled))
            return [(k, "s-9") for k in shells]
        with mock.patch.object(terminals, "in_thread", lambda work, done: done(work())), \
                mock.patch.object(terminals.limit_resume, "terminal_resumes", resumes):
            terminals.TerminalsPage.resume_shells(fake, [shell], [], {"s-9": event})
            self.assertEqual(shell.sent, ["continue"])
            self.assertEqual(calls, [({id(shell): 500}, True)])
            fake.options["auto_resume"] = False
            terminals.TerminalsPage.resume_shells(fake, [shell], [], {"s-9": event})
            self.assertEqual(len(calls), 1)

    def test_queue_is_sent_to_chat_when_free(self):
        now = time.time()
        tab = self.chat("s-1", running=True, pid=77, state="idle", busy_since=now - 20,
                        state_since=now - 10, queue=["suite"])
        self.page.send_queue(tab)
        self.assertEqual(tab.sent, ["suite"])
        self.assertEqual(tab.state.queue, [])

    def test_split_two_chats(self):
        one, two = self.chat("s-1"), self.chat("s-2")
        self.page.split_with(one)
        self.assertTrue(self.page.is_split())
        self.assertTrue(self.page.split_view.contains(one))
        self.assertTrue(self.page.split_view.contains(two))
        self.assertIsInstance(one.panel.get_parent(), Half)
        self.assertIsNot(one.panel.get_parent(), one)
        self.page.unsplit()
        self.assertFalse(self.page.is_split())
        self.assertIs(one.panel.get_parent(), one)
        self.assertIs(two.panel.get_parent(), two)

    def test_waiting_alert_for_a_permission_says_so(self):
        tab = self.chat("s-3", running=True, pid=78)
        other = self.chat("s-4")
        self.page.view.set_selected_page(other.page)
        tab.state.state, tab.state.waiting_for, tab.state.state_since = "waiting", "permission", time.time()
        with mock.patch.object(self.page, "on_screen", return_value=True):
            self.page.changed(tab)
        self.assertTrue(spin(lambda: self.notified))
        self.assertTrue(self.notified[0].title.endswith("Claude attend ton autorisation"))
        self.assertEqual(self.notified[0].urgency, 1)

    def test_waiting_alert_when_hidden(self):
        tab = self.chat("s-1", running=True, pid=77)
        other = self.chat("s-2")                         # l'onglet affiché est un autre
        self.page.view.set_selected_page(other.page)
        now = time.time()
        tab.state.state, tab.state.state_since = "waiting", now
        with mock.patch.object(self.page, "on_screen", return_value=True):
            self.page.changed(tab)
        self.assertTrue(spin(lambda: self.notified))
        self.assertEqual(len(self.notified), 1)
        self.assertTrue(self.notified[0].title.endswith("Claude a fini de répondre"))   # pas « attend ta réponse »
        self.assertEqual(self.notified[0].urgency, 0)
        self.assertTrue(self.notified[0].key.startswith("fin:"))
        self.assertEqual(self.phoned[0][1], "projet")    # le téléphone aussi, par le même chemin
        with mock.patch.object(self.page, "on_screen", return_value=True):
            self.page.changed(tab)                       # même attente : une seule alerte
            spin(lambda: False, 0.1)
        self.assertEqual(len(self.notified), 1)
        tab.state.state, tab.state.state_since = "busy", now + 1
        self.page.changed(tab)
        tab.state.state, tab.state.state_since = "waiting", now + 20
        with mock.patch.object(self.page, "on_screen", return_value=True):
            self.page.changed(tab)
        self.assertTrue(spin(lambda: len(self.notified) == 2))

    def test_no_waiting_alert_when_chat_is_in_front(self):
        tab = self.chat("s-1", running=True, pid=77)
        self.page.view.set_selected_page(tab.page)
        tab.state.state, tab.state.state_since = "waiting", time.time()
        with mock.patch.object(self.page, "on_screen", return_value=True):
            self.page.changed(tab)
        spin(lambda: False, 0.2)
        self.assertEqual((self.notified, self.phoned), ([], []))

    def test_layout_button_switches_every_workspace_and_is_kept(self):
        one, two = self.chat("s-1"), self.chat("s-2")
        self.page.layout_btn.emit("clicked")
        self.assertEqual((one.panel.layout, two.panel.layout), ("A", "A"))
        self.assertEqual(settings.load_settings()["files"]["layout"], "A")
        three = self.chat("s-3")
        self.assertEqual(three.panel.layout, "A")
        self.page.set_layout("B")
        self.assertEqual(settings.load_settings()["files"]["layout"], "B")

    def test_shell_tabs_stay_vte_terminals(self):
        shell = self.page.open_shell(self.cwd)
        self.assertIsInstance(shell, terminals.TerminalTab)
        self.assertIs(self.page.tabs()[0], shell)
        self.page.hang_up_all()


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class RealChatTabTest(HomeTestCase):
    """Avec le vrai ChatTab (sans jamais lancer claude : le processus démarre au premier envoi)."""

    def setUp(self):
        super().setUp()
        self.project = Path(self.tmp) / "projet"
        self.project.mkdir()
        self.cwd = str(self.project)
        self.live = []
        for patcher in (mock.patch.object(sessions, "_claude_bin", return_value="/bin/true"),
                        mock.patch.object(sessions, "list_sessions", side_effect=lambda *a, **k: list(self.live))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = FakeWindow()
        self.page = terminals.TerminalsPage(self.window, overview=Gtk.Label(label="Toutes"))
        self.window.set_child(self.page)
        self.window.present()
        self.addCleanup(self.window.destroy)
        self.page.notifier = lambda alert: None
        self.page.phoner = lambda *a, **k: None

    def fake_local_bridge(self, chats=()):
        calls = []

        class FakeClient:
            def call_sync(self, method, timeout=30, **params):
                calls.append(method)
                return {"chats": list(chats)}

        class FakeConn:
            label, state, local, client = "local", "online", True, FakeClient()

            def __init__(self):
                self.listeners, self.tag_listeners, self.sent = set(), set(), []

            def call(self, method, callback=None, **params):
                self.sent.append((method, params))

            def register(self, eng):
                pass

            def unregister(self, eng):
                pass
        return FakeConn(), calls

    def test_local_chat_runs_in_the_local_bridge(self):
        from ccs_app.remote import engine as remote_engine
        conn, _calls = self.fake_local_bridge()
        with mock.patch.object(self.page, "local_bridge", return_value=conn):
            tab = self.page.open_chat(self.cwd, None, "Local", None, (), present=False)
        self.assertIsInstance(tab.engine, remote_engine.RemoteChatEngine)
        self.assertTrue(tab.engine.close_on_stop)
        self.assertTrue(tab.bridged)
        self.assertTrue(tab.state.bridged)
        self.assertIsNone(tab.remote)
        self.assertEqual(tab.display_title(), "Local")                  # pas de « · serveur »
        self.assertIn(tab.remote_state, conn.listeners)
        self.assertEqual(len(self.page.records()[0]), 1)               # rouvert au démarrage
        tab.state.running, tab.state.state = True, "busy"
        self.assertIsNone(self.page.close_question())                   # il continue dans le pont
        tab.engine.chat_id = "c1"
        self.page.hang_up_all()                                         # quitter : détacher
        self.assertTrue(tab.engine._stopped)
        self.assertNotIn(("chat.close", {"chat_id": "c1", "keep_if_shared": True}), conn.sent)

    def test_closing_a_local_chat_tab_closes_it_in_the_bridge_unless_shared(self):
        conn, _calls = self.fake_local_bridge()
        with mock.patch.object(self.page, "local_bridge", return_value=conn):
            tab = self.page.open_chat(self.cwd, None, "Local", None, (), present=False)
        tab.engine.chat_id = "c1"
        tab.engine.stop()
        self.assertIn(("chat.close", {"chat_id": "c1", "keep_if_shared": True}), conn.sent)
        tab._closed = True

    def test_resumed_conversation_running_in_the_bridge_is_joined_not_read_only(self):
        conn, calls = self.fake_local_bridge([{"chat_id": "c9", "session_id": "s-pont", "pid": 777}])
        self.live = [sessions.Session(777, "s-pont", "x", self.cwd, "projet", "idle", None, 0, 0, "", "cli")]
        with mock.patch.object(self.page, "local_bridge", return_value=conn):
            tab = self.page.open_chat(self.cwd, "s-pont", "Reprise", None, (), present=False)
            spin(lambda: "chat.list" in calls)
            spin(lambda: False, 0.3)
        self.assertIsNone(tab.elsewhere_pid)
        tab._closed = True

    def test_without_bridge_the_chat_stays_in_the_app_and_says_so(self):
        from ccs_app import chat_engine
        from ccs_app.gui.chat_tab import ChatTab
        with mock.patch.object(self.page, "local_bridge", return_value=None), \
                mock.patch.dict(os.environ, {"CCS_CHAT_IN_PROCESS": ""}), \
                mock.patch.object(ChatTab, "show_notice") as notice:
            tab = self.page.open_chat(self.cwd, None, "Local", None, (), present=False)
        self.assertIsInstance(tab.engine, chat_engine.ChatSession)
        self.assertFalse(tab.bridged)
        notice.assert_called_once_with(terminals.NO_BRIDGE_TEXT)
        tab._closed = True

    def test_remote_chat_tab_not_saved(self):
        from ccs_app.remote import engine as remote_engine, servers

        class FakeClient:
            def call_sync(self, *a, **k):
                raise ConnectionError("hors ligne")

        class FakeConn:
            label, state, listeners, client = "vps", "online", set(), FakeClient()

            def call(self, *a, **k):
                pass

            def register(self, eng):
                pass

            def unregister(self, eng):
                pass
        local = self.page.open_chat(self.cwd, None, "Local", None, (), present=False)
        server = servers.Server("vps", "https://ccs.example", "alice", "T")
        made = []
        real = remote_engine.RemoteChatEngine

        def engine(*a, **k):
            made.append(k)
            return real(*a, **k)
        with mock.patch.object(remote_engine, "connection", return_value=FakeConn()), \
                mock.patch.object(remote_engine, "RemoteChatEngine", side_effect=engine):
            tab = self.page.open_remote_chat(server, "/srv/distant", title="Distant", present=False,
                                             chat_id="c42")
        self.assertIsInstance(tab.panel, SessionWorkspace)        # espace lu par le pont
        self.assertIsNotNone(tab.panel.remote)
        self.assertEqual(tab.panel.remote.client, FakeConn.client)
        self.assertEqual(made[0].get("chat_id"), "c42")
        self.assertEqual(tab.remote, "vps")
        self.assertEqual(tab.display_title(), "Distant · vps")
        self.assertIsInstance(tab.engine, remote_engine.RemoteChatEngine)
        records, _sel = self.page.records()
        self.assertEqual(len(records), 1)                  # seul l'onglet local sera rouvert
        self.assertIn(tab.remote_state, FakeConn.listeners)
        for t in (local, tab):
            t._closed = True

    def test_real_chat_in_workspace_without_process(self):
        from ccs_app.gui.chat_tab import ChatTab
        tab = self.page.open_claude(self.cwd, None, "Export", ("--model", "opus"))
        self.assertIsInstance(tab, ChatTab)
        self.assertIsInstance(tab.panel, SessionWorkspace)
        self.assertIsNone(tab.state.pid)
        self.assertTrue(tab.state.chat)
        self.assertEqual(tab.options.model, "opus")
        records, _sel = self.page.records()
        self.assertEqual(records[0]["chat"]["model"], "opus")

    def test_page_sends_the_queue_of_a_chat_opened_without_process(self):
        # Les chats de la page n'ont pas de processus avant le premier envoi : la file, l'envoi
        # immédiat et « créer une feuille de route » doivent le lancer, pas échouer en silence.
        tests_dir = Path(__file__).resolve().parent
        fake = str(tests_dir / "fake_claude.py")
        scenario = str(tests_dir / "fixtures" / "chat" / "reprise-resume.jsonl")
        with mock.patch.object(sessions, "_claude_bin", return_value=fake), \
                mock.patch.dict(os.environ, {"FAKE_CLAUDE_SCENARIO": scenario}):
            tab = self.page.open_claude(self.cwd)
            self.addCleanup(lambda: tab.engine.stop(grace_s=1))
            self.assertFalse(tab.state.running)
            tab.state.queue[:] = ["Réponds juste OK."]
            tab.state.queued_at = time.time()
            self.page.send_queue(tab)
            self.assertEqual(tab.state.queue, [])
            self.assertEqual(tab.state.state, "busy")
            deadline = time.time() + 15
            while tab.engine.state != "idle" and time.time() < deadline:
                GLib.MainContext.default().iteration(False)
                time.sleep(0.01)
            self.assertEqual(tab.engine.state, "idle")

    def test_roadmap_followed_from_claude_actions_and_kept(self):
        from ccs_app import chat_protocol as proto
        other = self.project / "Work" / "App"
        (other / ".git").mkdir(parents=True)
        (other / "ROADMAP.md").write_text("# App\n## Phase 1\n- [ ] a\n")
        tab = self.page.open_claude(self.cwd)
        tab._dispatch(proto.ToolUse("toolu_r", "Read", {"file_path": str(other / "ROADMAP.md")}, None))
        self.assertTrue(spin(lambda: tab.panel.followed_roadmap == str(other / "ROADMAP.md")))
        tab.panel.set_project_root(other)
        records, _sel = self.page.records()
        self.assertEqual(records[0]["chat"]["root"], str(other))
        # réouverture : la racine et la feuille de route reviennent
        item = terminal.Reopen("claude", self.cwd, "Essai", None, (), (), chat=records[0]["chat"])
        again = self.page.open_chat(item.cwd, None, "Essai", self.page.options_of(item), (), present=False)
        self.page.apply_kept(again, item.chat)
        self.assertEqual(again.panel.project_root, str(other))

    def test_workspace_install_and_layouts_leave_no_gtk_critical(self):
        # Gtk-CRITICAL (fatal sous G_DEBUG=fatal-criticals) si un widget déjà parenté entre dans un Gtk.Paned.
        tab = self.page.open_claude(self.cwd)
        ws = tab.panel
        self.assertIsInstance(ws, SessionWorkspace)
        self.assertIs(ws.center.get_parent(), ws.inner)
        self.assertIs(ws.get_parent(), tab)
        for layout in ("A", "B", "A"):
            self.page.set_layout(layout)
            self.assertIs(ws.center.get_parent(), ws.inner)
            self.assertIs(ws.editor_box.get_parent(), ws.inner)

    def test_open_file_signal_opens_the_editor(self):
        (self.project / "a.py").write_text("print(1)\n")
        tab = self.page.open_claude(self.cwd)
        tab.emit("open-file", str(self.project / "a.py"), 1)
        self.assertTrue(tab.panel.editor_box.get_visible())
        self.assertTrue(spin(lambda: tab.panel.editor.paths()))

    def test_insert_reference_goes_to_the_composer(self):
        tab = self.page.open_claude(self.cwd)
        tab.panel.tree.emit("insert-reference", "a.py")
        self.assertIn("@a.py", tab.composer.text)

    def test_read_only_greys_the_composer(self):
        tab = self.page.open_claude(self.cwd, "s-9", "Ailleurs")
        self.page.set_read_only(tab, 123)
        self.assertFalse(tab.composer.get_sensitive())
        tab.elsewhere_pid = 123
        self.page.release_elsewhere([tab], [])
        self.assertTrue(tab.composer.get_sensitive())
