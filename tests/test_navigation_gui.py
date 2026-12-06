"""Navigation en trois onglets (Accueil, Sessions, Analyse) : fenêtre réelle dans un
HOME temporaire, sans écran réel (Xvfb), sans service ni vraie session."""

import os
import unittest
from unittest import mock

from tests.helpers import HomeTestCase

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gio, GLib, Gtk  # noqa: F401
    from tests.helpers import gui_ready
    GTK = gui_ready()
except (ImportError, ValueError):
    GTK = False


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class NavigationTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.dict(os.environ, {"CCS_APP_ID": "io.ccs.ClaudeAccounts.TestNav", "CCS_NO_VTE": "1"}),
                  mock.patch("ccs_app.gui.app.refresh_data"),
                  mock.patch("ccs_app.daemon.running_pid", return_value=None),
                  mock.patch("ccs_app.sessions.list_sessions", return_value=[]),
                  mock.patch("ccs_app.updates.available", return_value=None)):
            p.start()
            self.addCleanup(p.stop)
        from ccs_app.gui import app
        self.appmod = app
        self.app = app.App()
        self.win = app.Window(self.app)
        self.addCleanup(self.win.destroy)

    def tab(self):
        return self.win.stack.get_visible_child_name()

    def test_sessions_page_switches_between_this_pc_and_servers(self):
        """Page Sessions : arbre des machines, « Ce poste » puis chaque serveur appairé ;
        choisir un projet d'un serveur affiche sa vue, filtrée, et l'adresse le dit."""
        from types import SimpleNamespace
        from ccs_app import machine_tree as mt
        from ccs_app.gui import remote_machine, sessions_page
        page = self.win.sessions
        page.load_machines()
        self.assertEqual(list(page.tree.nodes), [mt.LOCAL])
        self.assertTrue(page.tree.nodes[mt.LOCAL].is_open())
        srv = SimpleNamespace(name="vps", url="https://ccs.example", user="c", token="t")
        conn = SimpleNamespace(listeners=set(), state="online", call=lambda *a, **k: None)
        with mock.patch.object(sessions_page.servers, "load", return_value=[srv]), \
                mock.patch.object(sessions_page.servers, "get", return_value=srv), \
                mock.patch.object(remote_machine.remote_engine, "connection", return_value=conn):
            page.load_machines()
            self.assertEqual(list(page.tree.nodes), [mt.LOCAL, "vps"])
            self.assertFalse(page.tree.nodes["vps"].is_open())        # replié par défaut
            self.assertTrue(page.show_machine("vps"))
            self.assertIsInstance(page.machines.get_visible_child(), remote_machine.RemoteMachineView)
            self.assertFalse(page.local_bar.get_visible())
            self.assertTrue(page.tree.nodes["vps"].is_open())
            # Projets du serveur dans l'arbre, puis un projet choisi : vue filtrée.
            view = page.remote_views["vps"]
            view.projects = [{"cwd": "/srv/A", "name": "A"}, {"cwd": "/srv/B", "name": "B"}]
            page.remote_loaded("vps", view)
            self.assertIn("connecté", page.tree.nodes["vps"].status.get_label())
            page.on_tree_select("vps", "/srv/B")
            self.assertEqual(view.only, "/srv/B")
            self.assertEqual(page.address(), "projet~vps//srv/B")
            # Serveur injoignable : nœud grisé.
            conn.state = "offline"
            page.update_status("vps")
            self.assertTrue(page.tree.nodes["vps"].offline)
            self.assertIn("injoignable", page.tree.nodes["vps"].status.get_label())
            self.assertTrue(page.show_machine(None))
            self.assertIs(page.machines.get_visible_child(), page.scroller)
            self.assertTrue(page.local_bar.get_visible())
            self.assertTrue(page.go_to("projet~vps//srv/A"))
            self.assertEqual(page.current_machine(), "vps")
            self.assertEqual(view.only, "/srv/A")
            self.assertFalse(page.go_to("conversation/x"))
            self.assertTrue(page.go_to(mt.project_sub(mt.LOCAL, "/tmp")))
            self.assertIsNone(page.current_machine())

    def test_restart_banner_when_a_new_version_is_installed(self):
        from ccs_app.gui import app
        self.assertFalse(self.win.restart_banner.get_revealed())
        with mock.patch.object(app.installer, "code_stamp", return_value=self.win._code_stamp):
            self.win.check_fresh()
        self.assertFalse(self.win.restart_banner.get_revealed())    # même code : rien
        with mock.patch.object(app.installer, "code_stamp", return_value=(self.win._code_stamp or 0) + 60):
            self.win.check_fresh()
        self.assertTrue(self.win.restart_banner.get_revealed())
        with mock.patch.object(app.subprocess, "Popen") as popen, \
                mock.patch.object(self.win, "close") as close:
            self.win.relaunch_app()
        cmd = " ".join(popen.call_args[0][0])
        self.assertIn("claude-accounts", cmd)
        self.assertIn("gui", cmd)
        close.assert_called_once()

    def test_home_rebuilt_only_when_shown(self):
        """Le rechargement de chaque minute ne reconstruit pas l'Accueil caché."""
        calls = []
        real = self.win.home.render
        self.win.home.render = lambda *a: calls.append(a)
        try:
            self.win.stack.set_visible_child_name("analysis")
            self.win.reload()
            self.assertEqual(calls, [])
            self.win.stack.set_visible_child_name("home")    # en y revenant : à jour
            self.assertEqual(len(calls), 1)
            self.win.reload()
            self.assertEqual(len(calls), 2)
        finally:
            self.win.home.render = real

    def test_home_sections_in_order(self):
        titles = [label.get_label() for label in self.win.home.section_titles]
        self.assertEqual(titles, ["Comptes", "Derniers événements", "Planning"])

    def test_color_scheme_applied_at_startup(self):
        from ccs_app.gui import app
        with mock.patch.object(app.style, "apply_color_scheme") as applied, \
                mock.patch("ccs_app.gui.app.load_settings",
                           return_value={"appearance": {"color_scheme": "sombre"},
                                         "auto_switch": {"enabled": False}}):
            win = app.Window(self.app)
            self.addCleanup(win.destroy)
        applied.assert_called_once_with("sombre")

    def test_six_tabs_in_order(self):
        pages = self.win.stack.get_pages()
        titles = [(pages.get_item(i).get_name(), pages.get_item(i).get_title())
                  for i in range(pages.get_n_items())]
        self.assertEqual(titles, [("home", "Accueil"), ("sessions", "Sessions"), ("network", "Réseau"),
                                  ("files", "Fichiers"), ("jarvis", "Jarvis"), ("analysis", "Analyse")])

    def test_network_sub_tabs(self):
        hub = self.win.network_hub
        pages = hub.stack.get_pages()
        self.assertEqual([(pages.get_item(i).get_name(), pages.get_item(i).get_title())
                          for i in range(pages.get_n_items())],
                         [("reseau", "Réseau"), ("son", "Son"), ("clavier", "Clavier"), ("souris", "Souris")])
        self.assertIs(self.win.network, hub.network)
        self.assertIs(self.win.son, hub.son)
        # L'ancien onglet Son (et « gui --page clavier ») mène au sous-onglet de Réseau.
        self.assertEqual(self.win.show_page("son"), "network")
        self.assertEqual((self.tab(), hub.stack.get_visible_child_name()), ("network", "son"))
        self.win.show_page("clavier")
        self.assertEqual(hub.stack.get_visible_child_name(), "clavier")
        self.win.show_page("reseau")          # sans sous-partie : le sous-onglet reste
        self.assertEqual(hub.stack.get_visible_child_name(), "clavier")

    def _cible(self, devices=(), error=None):
        from ccs_app.gui.entree_page import Cible
        calls, store = [], {}

        def call(method, **params):
            calls.append((method, params))
            return {"devices": list(devices)} if method == "input.list" else {"ok": True}

        def runner(work, done):
            if error:
                done(None, error)
            else:
                done(work(), None)
        cible = Cible(runner=runner, call=call, load=lambda: dict(store), save=store.update)
        return cible, calls, store

    def test_keyboard_and_mouse_without_machine(self):
        from ccs_app import entree_ui
        from ccs_app.gui.entree_page import ClavierPage, SourisPage
        cible, calls, _store = self._cible()
        clavier, souris = ClavierPage(cible), SourisPage(cible)
        cible.refresh()
        for page in (clavier, souris):
            self.assertEqual(page.cible_group.etat.get_label(), entree_ui.VIDE)
            self.assertFalse(page.cible_group.row.get_visible())
        self.assertFalse(clavier.envoyer({"t": "key", "key": "Enter"}))
        self.assertEqual(calls, [("input.list", {})])
        cible, _calls, _store = self._cible(error="pont absent")
        page = ClavierPage(cible)
        cible.refresh()
        self.assertEqual(page.cible_group.etat.get_label(), "Machines indisponibles : pont absent")

    def test_keyboard_sends_keys_with_toggled_modifiers(self):
        from ccs_app.gui.entree_page import ClavierPage
        devices = [{"device": "pc", "label": "PC", "kinds": ["keyboard", "mouse"]},
                   {"device": "lp", "label": "Lp", "kinds": ["keyboard", "mouse"]}]
        cible, calls, store = self._cible(devices)
        page = ClavierPage(cible)
        cible.refresh()
        self.assertTrue(page.cible_group.row.get_sensitive())       # deux machines : menu actif
        self.assertEqual(cible.cible, "lp")                         # tri par nom : Lp, puis PC
        page.cible_group.row.set_selected(1)
        self.assertEqual((cible.cible, store["entree"]["cible"]), ("pc", "pc"))
        page.bascules["ctrl"].set_active(True)
        page.envoyer({"t": "key", "key": "c"})
        self.assertFalse(page.bascules["ctrl"].get_active())        # relâché après la touche
        page.texte.set_text("bonjour")
        page.envoyer_bloc()
        cible.file.attendre()
        sent = [ev for m, p in calls if m == "input.send" for ev in p["events"]]
        self.assertEqual(sent, [{"t": "key", "key": "c", "mods": ["ctrl"]}, {"t": "text", "text": "bonjour"}])
        self.assertTrue(all(p["target"] == "pc" for m, p in calls if m == "input.send"))

    def test_mouse_buttons_and_sensitivity(self):
        from ccs_app.gui.entree_page import SourisPage
        cible, calls, store = self._cible([{"device": "pc", "label": "PC", "kinds": ["mouse"]}])
        page = SourisPage(cible)
        cible.refresh()
        self.assertFalse(page.cible_group.row.get_sensitive())      # une seule machine
        page.clic("right")
        page.clic("left", 2)
        page.spin.set_value(2.0)
        self.assertEqual(store["entree"]["sensibilite"], 2.0)
        cible.file.attendre()
        sent = [ev for m, p in calls if m == "input.send" for ev in p["events"]]
        self.assertEqual(sent, [{"t": "click", "button": "right", "count": 1},
                                {"t": "click", "button": "left", "count": 2}])

    def test_network_tab_lists_mesh_devices(self):
        from ccs_app.gui.network_page import MeshApi, MeshGroup
        dev = {"name": "pixel", "ips": ["100.64.0.3"], "os": "android", "online": True,
               "path": "direct", "endpoint": "1.2.3.4:41641", "relay": ""}
        st = {"state": "Running", "installed": True, "server": False, "self": None, "peers": [dev]}
        group = MeshGroup(runner=lambda work, done: done(work(), None),
                          api=MeshApi(call=lambda m, **p: st))
        group.refresh()
        self.assertEqual([r.get_title() for r in group._rows], ["pixel"])
        self.assertIn("Direct par internet", group._rows[0].get_subtitle())
        st.update(state="Stopped", peers=[])
        group.refresh()
        self.assertIn("Stopped", group.get_description())

    def test_network_tab_lists_sound_devices(self):
        from ccs_app.gui.son_page import SoundGroup
        calls = []
        listing = {"devices": [
            {"device": "iphone", "label": "iPhone", "ip": "100.64.0.4", "play": True, "capture": True, "system": "ios"},
            {"device": "pc", "label": "PC", "ip": "100.64.0.2", "play": True, "capture": False, "system": "linux"}],
            "streams": [{"stream": "a1", "source": "iphone", "target": "pc"}]}

        def call(method, **params):
            calls.append((method, params))
            return listing
        group = SoundGroup(runner=lambda work, done: done(work(), None), call=call,
                           config=lambda: {"active": False, "port": 4010, "label": ""})
        group.refresh()
        titles = [r.get_title() for r in group._rows]
        self.assertEqual(titles, ["iPhone", "PC", "iPhone → PC", "Envoyer le son"])
        group._act("audio.send", source="iphone", target="pc")
        self.assertIn(("audio.send", {"source": "iphone", "target": "pc"}), calls)
        group.call = lambda m, **p: (_ for _ in ()).throw(RuntimeError("hors ligne"))

        def runner(work, done):
            try:
                done(work(), None)
            except RuntimeError as e:
                done(None, e)
        group.runner = runner
        group.refresh()
        self.assertEqual(group._rows[0].get_title(), "Son partagé indisponible")

    def test_sound_players_group(self):
        from ccs_app.gui.son_page import PlayersGroup, SonPage
        calls = []
        listing = {"devices": [{"device": "pc", "label": "PC", "players": [
            {"id": "vlc", "name": "VLC", "status": "Playing", "title": "Nuit", "artist": "A",
             "volume": 40, "can_prev": False, "can_next": True, "can_play": True, "can_pause": True,
             "can_seek": True}]}, {"device": "pixel", "label": "Pixel"}]}

        def call(method, **params):
            calls.append((method, params))
            return listing
        group = PlayersGroup(runner=lambda work, done: done(work(), None), call=call)
        group.refresh()
        self.assertEqual([r.get_title() for r in group._rows], ["▶ VLC · PC"])
        self.assertEqual(group._rows[0].get_subtitle(), "Nuit — A")
        group.control("pc", {"id": "vlc"}, "seek", 10)
        self.assertIn(("audio.control", {"device": "pc", "player": "vlc", "command": "seek", "value": 10}), calls)
        page = SonPage(sound=Adw.PreferencesGroup(), players=group)
        self.assertEqual(page.get_title(), "Son")

    def test_files_tab_opens_a_file(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.txt").write_text("bonjour\n")
            self.win.files.set_root(d)
            self.win.files.open_file("a.txt")
            self.assertEqual(self.win.files.right.get_visible_child_name(), "fichiers")
            self.assertEqual(self.win.files.editor.paths(), [os.path.join(d, "a.txt")])

    def test_jarvis_tab_without_server_leads_to_settings(self):
        from ccs_app.gui.jarvis_page import JarvisPage
        page = JarvisPage(self.win, jarvis_url=lambda: None)
        page.update()
        self.assertEqual(page.talk.get_label(), "Ouvrir les Réglages")
        page.jarvis_url = lambda: "https://ccs.example/#/jarvis"
        page.update()
        self.assertEqual(page.talk.get_label(), "Parler à Jarvis")

    def test_sessions_tab_always_visible(self):
        page = self.win.stack.get_page(self.win.stack.get_child_by_name("sessions"))
        self.assertTrue(page.get_visible())

    def test_prefs_in_menu_opens_dialog(self):
        shown = []
        with mock.patch.object(Adw.PreferencesDialog, "present", lambda d, parent=None: shown.append(d)):
            self.win.activate_action("win.prefs", None)
            self.assertEqual(self.win.show_page("reglages"), "prefs")
        self.assertEqual(len(shown), 2)
        self.assertIsInstance(shown[0], Adw.PreferencesDialog)
        self.assertEqual(self.tab(), "home")   # les réglages ne sont pas un onglet

    def test_prefs_entry_is_in_the_main_menu(self):
        labels = []

        def walk(widget):
            if isinstance(widget, Gtk.MenuButton) and widget.get_menu_model() is not None:
                model = widget.get_menu_model()
                labels.extend(model.get_item_attribute_value(i, "label", None).get_string()
                              for i in range(model.get_n_items()))
            child = widget.get_first_child()
            while child is not None:
                walk(child)
                child = child.get_next_sibling()
        walk(self.win.header)
        self.assertIn("Réglages", labels)

    def test_task_link_lands_on_home_planning(self):
        self.win.stack.set_visible_child_name("analysis")
        with mock.patch.object(self.win.planning.tasks_view, "show_task", return_value=True) as show:
            self.assertEqual(self.win.show_task("7"), "planning")
        show.assert_called_once_with("7")
        self.assertEqual(self.tab(), "home")

    def test_old_page_names_land_on_the_right_tab(self):
        for name, tab in (("comptes", "home"), ("planning", "home"), ("terminaux", "sessions"),
                          ("sessions", "sessions"), ("historique", "analysis"), ("analyse", "analysis"),
                          ("accueil", "home"), ("accounts", "home")):
            self.win.stack.set_visible_child_name("sessions" if tab != "sessions" else "home")
            self.assertEqual(self.win.show_page(name), tab, name)
            self.assertEqual(self.tab(), tab, name)
        self.assertIsNone(self.win.show_page("inconnu"))

    def test_history_page_opens_the_history_part(self):
        self.win.show_page("historique")
        self.assertEqual(self.win.analysis_hub.current(), "history")
        self.win.show_page("analyse")
        self.assertEqual(self.win.analysis_hub.current(), "analysis")

    def test_ctrl_numbers_switch_tabs(self):
        # Les accélérateurs sont posés à la création de la fenêtre par App.window().
        app2 = self.appmod.App()
        with mock.patch.object(self.appmod, "Window", return_value=self.win):
            app2.window()
        for key, tab in enumerate(("home", "sessions", "network", "files", "jarvis", "analysis"), 1):
            self.assertEqual(app2.get_actions_for_accel(f"<Control>{key}"), [f"win.show-tab::{tab}"])
        self.assertEqual(app2.get_actions_for_accel("<Control>comma"), ["win.prefs"])
        for tab in ("analysis", "sessions", "home"):
            self.win.activate_action("win.show-tab", GLib.Variant("s", tab))
            self.assertEqual(self.tab(), tab)

    def test_badge_counts_waiting_sessions(self):
        from types import SimpleNamespace
        waiting = [SimpleNamespace(state="waiting"), SimpleNamespace(state="busy"),
                   SimpleNamespace(state="waiting")]
        with mock.patch("ccs_app.sessions.list_sessions", return_value=waiting), \
                mock.patch("ccs_app.gui.app.in_thread", side_effect=lambda work, done: done(work())):
            self.win.update_badge()
        page = self.win.stack.get_page(self.win.stack.get_child_by_name("sessions"))
        self.assertEqual(page.get_badge_number(), 2)
        self.assertTrue(page.get_needs_attention())

    def test_open_session_opens_claude_in_the_folder(self):
        with mock.patch.object(self.win, "open_claude", return_value="integre") as opened:
            self.win.open_session("/tmp/projet")
        opened.assert_called_once_with("/tmp/projet")

    def test_overview_pinned_in_sessions(self):
        tab = self.win.stack.get_child_by_name("sessions")
        self.assertIs(tab, self.win.terminals)
        if not self.win.terminals.available:   # sans VTE : la vue d'ensemble seule
            self.assertIs(self.win.sessions.get_parent(), self.win.terminals)
            return
        first = self.win.terminals.view.get_nth_page(0)
        self.assertIs(first.get_child(), self.win.sessions)
        self.assertTrue(first.get_pinned())
        self.assertEqual(first.get_title(), "Toutes les sessions")


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class HomeEventsTest(HomeTestCase):
    def test_recent_events_newest_first_and_limited(self):
        from ccs_app.gui import home_page
        from ccs_app.tasks import Task
        done = [Task(id=str(i), message=f"tâche {i}", cwd="/x", state="done", finished=1000.0 + i)
                for i in range(12)]
        with mock.patch("ccs_app.tasks.all", return_value=done), \
                mock.patch("ccs_app.switch_log.load", return_value=[]):
            events = home_page.recent_events(None, now=2000.0)
        self.assertEqual(len(events), home_page.EVENTS_SHOWN)
        self.assertEqual([e[0] for e in events], sorted((e[0] for e in events), reverse=True))
        self.assertEqual(events[0][0], 1011.0)


if __name__ == "__main__":
    unittest.main()
