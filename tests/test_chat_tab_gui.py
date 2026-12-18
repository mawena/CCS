"""Onglet de chat de bout en bout, avec le faux `claude` (jamais le vrai)."""

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from tests.helpers import HomeTestCase, gui_ready

GTK = gui_ready()
FAKE = str(Path(__file__).parent / "fake_claude.py")
FIXTURES = Path(__file__).parent / "fixtures" / "chat"

if GTK:
    from gi.repository import GLib, Gtk
    from ccs_app import chat_engine, terminal
    from ccs_app import chat_protocol as proto
    from ccs_app.gui.chat_tab import ChatTab


def pump_until(cond, timeout=15.0):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        while ctx.iteration(False):
            pass
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def descendants(widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


def texts(tab):
    return [w.get_label() or "" for w in descendants(tab.messages.box) if isinstance(w, Gtk.Label)]



def labels_in(widget):
    """Texte de tous les Gtk.Label sous `widget` (même dans une page de pile cachée)."""
    out, stack = [], [widget]
    while stack:
        w = stack.pop()
        if isinstance(w, Gtk.Label):
            out.append(w.get_text())
        child = w.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    return " ".join(out)


class FakeOwner:
    """Ce que la page Terminaux fournit à un onglet."""

    def __init__(self):
        self.events, self.dark, self.font = [], False, None

    def changed(self, tab=None):
        self.events.append("changed")

    def emit(self, name, *args):
        self.events.append(name)

    def queue_changed(self, tab):
        self.events.append("queue")

    def schedule_save(self):
        self.events.append("save")

    def shown(self, tab):
        return False

    def on_screen(self):
        return False

    def update_badge(self):
        pass

    def is_split(self):
        return False

    def close(self, tab):
        self.events.append("close")


@unittest.skipUnless(GTK, "tests graphiques : CCS_GUI_TESTS=1 avec xvfb-run")
class ChatTabTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        from ccs_app import settings   # seuil des tests : 150 000 (le défaut aussi)
        s = settings.load_settings()
        s["context_alert"]["threshold_tokens"] = 150_000
        s["context_alert"]["auto_compact"] = False      # activé par défaut ; voir auto_on()
        settings.save_settings(s)
        self.cwd = Path(self.tmp) / "projet"
        self.cwd.mkdir()
        self.tabs = []

    def tearDown(self):
        for tab in self.tabs:
            tab._closed = True
            tab.engine.stop(grace_s=1)
        super().tearDown()

    def make(self, scenario="reprise-resume.jsonl", session_id=None, env=None, history_path=None, spawn=True):
        environ = {"PATH": os.environ["PATH"], "HOME": str(self.home),
                   "FAKE_CLAUDE_SCENARIO": str(FIXTURES / scenario), **(env or {})}
        launch = terminal.claude_launch(str(self.cwd), session_id, "Essai")
        owner = FakeOwner()
        tab = ChatTab(owner, launch, claude=FAKE, environ=environ, history_path=history_path)
        if spawn:   # la page Sessions, elle, ouvre ses chats sans spawn() : processus au premier envoi
            tab.spawn()
        self.tabs.append(tab)
        return tab, owner

    def test_remote_tab_title_has_server(self):
        made = []

        class FakeRemote:
            def __init__(self, cwd, session_id, options, on_event):
                made.append(cwd)
                self.cwd, self.session_id, self.state, self.pid, self.started_at = cwd, session_id, "stopped", None, None
                self.effort = None

            def __getattr__(self, name):
                return lambda *a, **k: None
        launch = terminal.claude_launch("/srv/projet-distant", None, "Projet")
        tab = ChatTab(FakeOwner(), launch, engine_factory=FakeRemote, remote="vps")
        self.assertEqual(made, ["/srv/projet-distant"])
        self.assertEqual(tab.display_title(), "Projet · vps")
        tab.remote_state("offline")
        self.assertTrue(tab.offline_banner.get_revealed())
        tab.remote_state("reconnected")
        self.assertFalse(tab.offline_banner.get_revealed())
        tab._closed = True

    def say(self, tab, text):
        tab.composer.set_text(text)
        tab.composer.submit()

    def test_progress_bars_above_composer(self):
        from ccs_app.gui.remote_machine import progress_box
        tab, _ = self.make(spawn=False)
        self.assertFalse(tab.progress_bar.get_visible())
        tab._show_progress(progress_box({"task": 40, "overall": 10, "label": "Essai"}))
        self.assertTrue(tab.progress_bar.get_visible())
        tab._show_progress(progress_box({"task": 70}))        # remplace, n'empile pas
        box = tab.progress_bar.get_first_child()
        self.assertIsNone(box.get_next_sibling())
        tab._show_progress(None)
        self.assertFalse(tab.progress_bar.get_visible())

    def test_send_shows_bubble_and_streams_answer(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.assertIsNone(tab.engine.pid)                          # pas de processus avant l'envoi
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertIn("Lance la commande `touch essai1.txt` puis dis juste OK.", texts(tab))
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        next(iter(tab.messages._perms.values())).allow.emit("clicked")
        self.assertTrue(pump_until(lambda: tab.state.waiting_for == "input"))
        self.assertTrue(any(t.strip() == "OK" for t in texts(tab)))   # la réponse de Claude
        self.assertEqual(tab.state.state, "waiting")

    def test_state_busy_then_waiting(self):
        tab, owner = self.make("permissions-allow-toujours.jsonl")
        self.assertEqual((tab.state.running, tab.state.state), (True, "idle"))
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertEqual(tab.state.state, "busy")
        self.assertTrue(pump_until(lambda: tab.state.waiting_for == "permission"))
        self.assertEqual(tab.state.state, "waiting")
        self.assertFalse(terminal.free_for_input(tab.state))      # jamais d'envoi pendant une demande
        card = tab.messages._perms[next(iter(tab.messages._perms))]
        card.allow.emit("clicked")
        self.assertTrue(pump_until(lambda: tab.state.waiting_for == "input"))
        self.assertTrue(terminal.free_for_input(tab.state))
        self.assertIn("tab-state-changed", owner.events)
        self.assertIsNotNone(tab.state.busy_since)

    def test_permission_card_allow(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        card = next(iter(tab.messages._perms.values()))
        self.assertTrue(any("touch essai1.txt" in (w.get_label() or "")
                            for w in descendants(card) if isinstance(w, Gtk.Label)))
        card.allow.emit("clicked")
        t0 = time.monotonic()
        self.assertTrue(pump_until(lambda: tab.engine.state == "idle"),
                        f"état={tab.engine.state} après {time.monotonic() - t0:.1f} s")
        self.assertTrue(card.answered)

    def test_message_while_busy_is_sent_now(self):
        tab, owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.engine.state == "permission"))
        self.say(tab, "et ensuite ceci")
        self.assertEqual(tab.state.queue, [])                      # plus de mise en file
        self.assertIn("et ensuite ceci", texts(tab))               # la bulle part tout de suite
        self.assertTrue(any("pendant que Claude travaille" in t for t in texts(tab)))
        self.assertEqual(tab.composer.text, "")

    def test_queued_compact_and_question_leave_no_busy_indicator(self):
        """17/11/2026 : `/compact` puis une question envoyés pendant un long tour ; après la
        réponse, « Claude réfléchit… » et le bouton ■ restaient affichés."""
        from tests.test_chat_engine import _Proc, queued_compact_lines
        tab, _owner = self.make(spawn=False)
        proc = tab.engine._proc = _Proc()
        tab.engine._expected = 1
        tab.engine._set_state("busy")
        self.assertTrue(pump_until(lambda: tab.composer.stop_button.get_visible()))
        self.say(tab, "/compact")
        self.say(tab, "tu fais quoi actuellement ?")
        feed = lambda lines: [tab.engine._handle_line(proc, line + "\n") for line in lines]
        tour1, debut, fin, question = queued_compact_lines()
        with unittest.mock.patch.object(chat_engine, "SETTLE_S", 0.1):
            feed(tour1 + debut)
            pump_until(lambda: False, timeout=0.4)
            feed(fin)
            pump_until(lambda: False, timeout=0.4)
            feed(question[:2])
            self.assertTrue(pump_until(lambda: tab.messages.busy_row.get_visible()))
            feed(question[2:])
            self.assertTrue(pump_until(lambda: not tab.messages.busy_row.get_visible()))
        self.assertFalse(tab.composer.stop_button.get_visible())
        self.assertEqual(tab.engine.state, "idle")

    def test_image_while_busy_is_sent_now(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.engine.state == "permission"))
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00"
               b"\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7"
               b"5\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82")
        tab._on_send(tab.composer, "regarde", [("image/png", png)])
        self.assertIn("regarde", texts(tab))
        self.assertFalse(any("ne peuvent pas attendre" in t for t in texts(tab)))

    def test_send_now_during_a_turn(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.engine.state == "permission"))
        tab.state.queue[:] = ["déjà en file"]
        tab.send_message_now(0)
        self.assertEqual(tab.state.queue, [])
        self.assertIn("déjà en file", texts(tab))

    def test_send_now_from_a_chat_opened_without_spawn(self):
        # Comme un chat ouvert ou rouvert par la page Sessions : pas de spawn(), pas de processus.
        tab, _owner = self.make(spawn=False)
        self.assertFalse(tab.state.running)
        tab.state.queue[:] = ["Réponds juste OK."]
        tab.send_message_now(0)                                    # « Envoyer maintenant »
        self.assertEqual(tab.state.queue, [])
        self.assertIn("Réponds juste OK.", texts(tab))
        self.assertEqual(tab.state.state, "busy")
        self.assertTrue(pump_until(lambda: tab.engine.state == "idle"))

    def test_send_auto_starts_a_chat_without_process(self):
        tab, _owner = self.make(spawn=False)
        self.assertTrue(tab.send_auto("Réponds juste OK."))       # file de messages, reprise, « créer une feuille de route »
        self.assertIsNotNone(tab.state.sent_at)
        self.assertTrue(pump_until(lambda: tab.engine.state == "idle"))

    def test_composer_text_readable_in_dark_mode(self):
        tab, _owner = self.make()
        tab.apply_colors(True)
        self.assertIn("dark", tab.composer.buffer.get_style_scheme().get_id())
        tab.apply_colors(False)
        self.assertNotIn("dark", tab.composer.buffer.get_style_scheme().get_id())

    def test_bar_follows_the_mode_confirmed_by_claude(self):
        tab, _owner = self.make()
        tab._dispatch(proto.Status("bypassPermissions"))
        self.assertEqual(tab.options.rights, "bypassPermissions")
        self.assertEqual(tab.bar.options.rights, "bypassPermissions")
        tab._dispatch(proto.Status("default"))                    # « default » = Demander
        self.assertEqual(tab.options.rights, "manual")

    def test_refused_option_is_shown(self):
        tab, _owner = self.make()
        tab._dispatch(chat_engine.OptionRefused("set_permission_mode", "Cannot set permission mode"))
        self.assertTrue(any("refusé" in t for t in texts(tab)))

    def test_cache_expired_note_and_confirmation(self):
        tab, _owner = self.make()
        opened = []
        tab.owner.open_chat = lambda cwd: opened.append(cwd)
        tab._dispatch(chat_engine.CacheExpired(120_000, 3600, 1.6, "Cache expiré : rien depuis 1 h"))
        self.assertTrue(any("Cache expiré" in t for t in texts(tab)))
        buttons = [w for w in descendants(tab.messages) if isinstance(w, Gtk.Button)
                   and w.get_label() in ("Compacter", "Nouvelle session")]
        self.assertEqual([b.get_label() for b in buttons], ["Compacter", "Nouvelle session"])
        buttons[1].emit("clicked")
        self.assertEqual(opened, [str(self.cwd)])
        # dans l'application : par le dialogue « Nouvelle session », comme au web
        tab.owner.window = type("W", (), {"new_session": lambda _s, cwd: opened.append(("dialogue", cwd))})()
        buttons[1].emit("clicked")
        self.assertEqual(opened[-1], ("dialogue", str(self.cwd)))
        asked = []
        tab._confirm_expired = lambda text, images, quoted: asked.append(text)
        tab._on_send(None, "suite", [])
        self.assertEqual(asked, ["suite"])                # confirmation avant d'envoyer
        tab._on_send(None, "/compact", [])
        self.assertEqual(asked, ["suite"])                # une commande part sans question
        tab._dispatch(proto.TurnResult(True, "success", usage={"context": 5000}))
        self.assertIsNone(tab._cache_expired)

    def test_unknown_question_is_shown(self):
        tab, _owner = self.make()
        tab._dispatch(chat_engine.UnhandledRequest("question_mystere", "question : Activer ?"))
        self.assertTrue(any("question_mystere" in t and "Activer" in t for t in texts(tab)))

    def test_subagent_permission_says_so(self):
        tab, _owner = self.make()
        tab._dispatch(proto.PermissionRequest("r1", "Bash", "Bash", {"command": "ls"}, agent_id="agent-1"))
        self.assertTrue(any("sous-agent" in t for t in texts(tab)))

    def test_permission_settled_elsewhere_freezes_card(self):
        """Chat distant : autorisation donnée depuis le web ou le téléphone → la carte du bureau
        se fige au lieu de rester en attente."""
        from ccs_app.server import events as bridge_events
        tab, _owner = self.make()
        tab._dispatch(proto.PermissionRequest("r9", "Bash", "Bash", {"command": "ls"}))
        card = tab.messages._perms["r9"]
        self.assertFalse(card.answered)
        tab._dispatch(bridge_events.PermissionSettled("r9", "allow"))
        self.assertTrue(card.answered)
        self.assertIsNone(tab.messages.pending_permission())

    def test_subagent_has_its_own_view_and_pill(self):
        tab, _owner = self.make()
        self.assertFalse(tab.agent_bar.get_visible())
        tab._dispatch(proto.ToolUse("toolu_A", "Task", {"description": "Explorer le code", "prompt": "…"}, None))
        self.assertIn("toolu_A", tab.agents)
        self.assertTrue(tab.agent_bar.get_visible())
        self.assertIn("Explorer le code", labels_in(tab.agent_bar))
        tab._dispatch(proto.ToolUse("toolu_x", "Bash", {"command": "ls"}, "toolu_A"))
        tab._dispatch(proto.AssistantText("m-sub", "trouvé trois fichiers", "toolu_A"))
        self.assertNotIn("trouvé trois fichiers", labels_in(tab.messages))   # pas dans le fil principal
        agent = tab.agents["toolu_A"]
        tab.show_agent("toolu_A")
        self.assertIs(tab.view_stack.get_visible_child(), agent.view)
        self.assertTrue(pump_until(lambda: "trouvé trois fichiers" in labels_in(agent.messages)))
        self.assertFalse(agent.done)
        tab._dispatch(proto.ToolResult("toolu_A", "fini", False, None))
        self.assertTrue(agent.done)
        tab.show_agent(None)                                       # « ← Principale »
        self.assertIs(tab.view_stack.get_visible_child(), tab.messages_overlay)
        self.say(tab, "message")                                   # la saisie reste pour la principale
        self.assertIn("message", labels_in(tab.messages))

    def test_finished_subagent_leaves_the_bar(self):
        """Comme VS Code : un sous-agent fini quitte la barre ; sa carte le rouvre."""
        tab, _owner = self.make()
        tab._dispatch(proto.ToolUse("toolu_A", "Task", {"description": "Explorer", "prompt": "…"}, None))
        tab._dispatch(proto.ToolUse("toolu_B", "Task", {"description": "Relire", "prompt": "…"}, None))
        a, b = tab.agents["toolu_A"], tab.agents["toolu_B"]
        tab._dispatch(proto.ToolResult("toolu_A", "fini", False, None))
        self.assertFalse(a.pill.get_visible())                     # fini : plus dans la barre
        self.assertTrue(b.pill.get_visible())
        self.assertTrue(tab.agent_bar.get_visible())
        tab._dispatch(proto.ToolResult("toolu_B", "fini", False, None))
        self.assertFalse(b.pill.get_visible())                     # plus personne au travail :
        self.assertEqual(tab.works_btn.get_label(), "Travaux (2)")  # la barre ne garde que « Travaux »
        tab.show_agent("toolu_A")                                  # « Voir le sous-agent » sur sa carte
        self.assertTrue(a.pill.get_visible())
        self.assertTrue(tab.agent_bar.get_visible())
        self.assertIs(tab.view_stack.get_visible_child(), a.view)
        tab.show_agent(None)
        self.assertFalse(a.pill.get_visible())

    def test_volet_travaux_en_arbre(self):
        tab, _owner = self.make()
        tab._dispatch(proto.ToolUse("toolu_A", "Task", {"description": "Explorer", "prompt": "…"}, None))
        tab._dispatch(proto.ToolUse("toolu_x", "Bash", {"command": "ls -la"}, "toolu_A"))
        tab._dispatch(proto.ToolUse("toolu_B", "Task", {"description": "Fouiller", "prompt": "…"}, "toolu_A"))
        tab._works_refresh()
        shown = labels_in(tab.works_list)
        for text in ("Conversation · Claude", "Explorer", "Fouiller", "Task · Fouiller", "2 étapes"):
            self.assertIn(text, shown)

    def test_background_subagent_ends_with_its_notice(self):
        tab, _owner = self.make()
        tab._dispatch(proto.ToolUse("toolu_F", "Agent", {"description": "De fond", "prompt": "…",
                                                         "run_in_background": True}, None))
        agent = tab.agents["toolu_F"]
        tab._dispatch(proto.ToolResult("toolu_F", "Async agent launched", False, None))
        self.assertFalse(agent.done)                               # lancé, pas fini
        self.assertTrue(agent.pill.get_visible())
        line = json.dumps({"type": "user", "message": {"role": "user", "content":
                           "<task-notification>\n<task-id>abc</task-id>\n<tool-use-id>toolu_F</tool-use-id>\n"
                           "<status>completed</status>\n<summary>Agent fini</summary>\n</task-notification>"}})
        for ev in proto.parse_line(line):
            tab._dispatch(ev)
        self.assertTrue(agent.done)
        self.assertFalse(agent.pill.get_visible())

    def test_todos_pinned_above_the_composer(self):
        """Comme VS Code : la liste de tâches reste visible au-dessus de la saisie."""
        tab, _owner = self.make(spawn=False)
        self.assertFalse(tab.todos_bar.get_visible())
        tab._dispatch(proto.Todos((("Lire", "completed"), ("Écrire les tests", "in_progress"),
                                   ("Publier", "pending"))))
        self.assertTrue(tab.todos_bar.get_visible())
        self.assertEqual(tab.todos_bar.summary.get_label(), "Tâches 1/3 · Écrire les tests")
        self.assertIsNone(tab.messages._todos)                   # pas dans le fil
        tab._dispatch(proto.Todos((("Lire", "completed"), ("Écrire les tests", "completed"),
                                   ("Publier", "completed"))))
        self.assertIn("terminées", tab.todos_bar.summary.get_label())
        self.assertTrue(tab.todos_bar.get_visible())
        tab.todos_bar.new_turn()                                 # message suivant : liste finie effacée
        self.assertFalse(tab.todos_bar.get_visible())

    def test_shift_tab_cycles_rights(self):
        tab, _owner = self.make(spawn=False)
        tab.bar._change(rights="manual")
        seen = []
        for _ in range(3):
            tab.composer.emit("cycle-rights")
            seen.append(tab.bar.options.rights)
        self.assertEqual(seen, ["acceptEdits", "plan", "manual"])

    def test_permission_answered_with_number_keys(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        self.assertIsNotNone(tab.composer.permission_keys)
        self.assertIn("1 Autoriser", tab.composer.placeholder.get_label())
        card = tab.messages.pending_permission()
        self.assertFalse(tab._permission_key("9"))               # touche sans rôle : rien
        self.assertTrue(tab._permission_key("1"))
        self.assertTrue(card.answered)
        self.assertTrue(pump_until(lambda: tab.composer.permission_keys is None
                                   or tab.messages.pending_permission() is not None))

    def test_question_card_sends_answers(self):
        """Outil AskUserQuestion : une vraie carte de questions, et les réponses rendues à Claude
        (avant : « The user did not answer the questions »)."""
        tab, _owner = self.make(spawn=False)
        sent = []
        tab.engine.answer_questions = lambda rid, answers: sent.append((rid, answers)) or True
        qs = {"questions": [
            {"question": "Quel nom ?", "header": "Nom", "multiSelect": False,
             "options": [{"label": "Diapason", "description": "se mettre au diapason"}, {"label": "Timbre"}]},
            {"question": "Quelles sorties ?", "header": "Sorties", "multiSelect": True,
             "options": [{"label": "Casque"}, {"label": "Bluetooth"}, {"label": "HDMI"}]}]}
        tab._dispatch(proto.PermissionRequest("q1", "AskUserQuestion", "AskUserQuestion", qs))
        from ccs_app.gui.chat_messages import QuestionCard
        card = tab.messages.pending_permission()
        self.assertIsInstance(card, QuestionCard)
        self.assertIn("1. Diapason", texts(tab))
        self.assertIn("question", tab.composer.placeholder.get_label())
        self.assertFalse(card.send.get_sensitive())
        self.assertTrue(tab._permission_key("1"))                  # 1 : Diapason
        card.choices[1][1][0][0].set_active(True)                  # Casque
        card.choices[1][3].set_text("Dock Dell")                   # Autre : texte libre
        self.assertEqual(card.answers(), {"Quel nom ?": "Diapason",
                                          "Quelles sorties ?": ["Casque", "Dock Dell"]})
        card.send.emit("clicked")
        self.assertEqual(sent, [("q1", {"Quel nom ?": "Diapason", "Quelles sorties ?": ["Casque", "Dock Dell"]})])
        self.assertTrue(card.answered)

    def test_answers_reach_the_cli_in_updated_input(self):
        line = proto.answer_questions("q1", {"questions": [{"question": "Q ?"}]}, {"Q ?": "Oui"})
        data = json.loads(line)
        resp = data["response"]["response"]
        self.assertEqual(resp["behavior"], "allow")
        self.assertEqual(resp["updatedInput"]["answers"], {"Q ?": "Oui"})
        self.assertEqual(resp["updatedInput"]["questions"], [{"question": "Q ?"}])

    def test_journal_notices_ignore_quoted_tags(self):
        """Avis de fin lus dans le journal : entrée de file ou pièce jointe ; une balise citée
        dans un message de Claude ne compte pas."""
        notice = "<task-notification>\n<tool-use-id>toolu_BON</tool-use-id>\n<status>completed</status>\n</task-notification>"
        lines = [json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "input":
                    {"content": "<task-notification><tool-use-id>toolu_FAUX</tool-use-id>"}}]}}),
                 json.dumps({"type": "queue-operation", "operation": "enqueue", "content": notice})]
        found = proto.journal_notices(("\n".join(lines)).encode())
        self.assertEqual([n.tool_id for n in found], ["toolu_BON"])

    def test_composer_has_no_hint_line(self):
        # Pas de ligne d'indications sous la saisie : les boutons sont à droite du texte, les
        # indications dans le texte gris de la zone vide et dans l'info-bulle d'Envoyer.
        tab, _owner = self.make()
        c = tab.composer
        self.assertFalse(hasattr(c, "hint"))
        self.assertIs(c.send_button.get_parent(), c.stop_button.get_parent())
        self.assertIs(c.send_button.get_parent().get_parent(), c.input_row)
        self.assertIn("@", c.placeholder.get_label())
        c.set_busy(True)
        self.assertIn("Échap", c.placeholder.get_label())
        self.assertIn("Maj+Entrée", c.send_button.get_tooltip_text())

    def test_attach_files_button_and_chips(self):
        from ccs_app.gui.chat_composer import Composer
        doc = Path(self.tmp) / "rapport.pdf"
        doc.write_bytes(b"%PDF-1.4 faux")
        note = self.cwd / "notes.txt"
        note.write_text("x")
        c = Composer(base_dir=str(self.cwd))
        sent = []
        c.connect("send", lambda _c, text, images: sent.append((text, images)))
        self.assertIn("Joindre", c.attach_button.get_tooltip_text())
        c.add_path(str(doc))
        c.add_path(str(note))
        self.assertEqual(c.files, [str(doc), str(note)])
        self.assertTrue(c.thumbs.get_visible())
        self.assertEqual(c.text, "")                       # pas de texte inséré : une étiquette
        c._remove_file(0)
        self.assertEqual(c.files, [str(note)])
        c.add_path(str(doc))
        self.assertTrue(c.submit())                        # sans texte, les fichiers suffisent
        text = sent[0][0]
        self.assertIn(f"@{doc}", text)
        self.assertIn("@notes.txt", text)                  # relatif au projet
        self.assertEqual(c.files, [])

    def test_turn_footer_after_an_answer(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        next(iter(tab.messages._perms.values())).allow.emit("clicked")
        self.assertTrue(pump_until(lambda: tab.messages._last_footer is not None))
        self.assertIn("Terminé en", tab.messages._last_footer.get_label())

    def test_start_failure_shows_notice(self):
        tab, owner = self.make(env={"FAKE_CLAUDE_EXIT": "1"})
        self.say(tab, "Bonjour")
        self.assertTrue(pump_until(lambda: tab._error_notice is not None))
        self.assertTrue(any("Not logged in" in t for t in texts(tab)))
        self.assertFalse(tab.state.running)
        self.assertNotEqual(tab.state.state, "busy")
        self.assertEqual(tab.composer.text, "Bonjour")             # le message n'est pas perdu
        self.assertIn("tab-exited", owner.events)
        button = next(w for w in descendants(tab._error_notice) if isinstance(w, Gtk.Button))
        button.emit("clicked")                                    # « Relancer »
        self.assertTrue(tab.state.running)
        self.assertIsNone(tab._error_notice)

    def test_reopened_chat_shows_history_without_process(self):
        journal = Path(self.tmp) / "conv.jsonl"
        lines = [{"type": "user", "message": {"role": "user", "content": "ancienne question"}},
                 {"type": "assistant", "message": {"id": "m1", "role": "assistant",
                                                   "content": [{"type": "text", "text": "ancienne réponse"}]}}]
        journal.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        tab, _owner = self.make(session_id="sess-123", history_path=str(journal))
        self.assertTrue(pump_until(lambda: "ancienne réponse" in " ".join(texts(tab))))
        self.assertIn("ancienne question", texts(tab))
        self.assertIsNone(tab.engine.pid)
        self.assertIsNone(tab.state.pid)
        self.assertEqual(tab.state.session_id, "sess-123")
        # Haut dans la saisie rappelle les messages de la session reprise
        self.assertEqual(tab.composer.history.entries, ["ancienne question"])

    def test_show_older_rereads_the_journal(self):
        # après un élagage (longue session), « Afficher » relit le fil depuis le journal
        journal = Path(self.tmp) / "conv.jsonl"
        lines = [{"type": "user", "message": {"role": "user", "content": "question retirée"}},
                 {"type": "assistant", "message": {"id": "m1", "role": "assistant",
                                                   "content": [{"type": "text", "text": "réponse retirée"}]}}]
        journal.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        tab, _owner = self.make(session_id="sess-9", history_path=str(journal), spawn=False)
        self.assertTrue(pump_until(lambda: "réponse retirée" in texts(tab)))
        tab.messages.reset()
        tab.messages.add_user("récente", ())
        tab.engine.state = "busy"
        tab._show_older()                                         # pendant un tour : rien
        self.assertIn("récente", texts(tab))
        tab.engine.state = "idle"
        tab.messages.older_button.emit("clicked")
        self.assertTrue(pump_until(lambda: "réponse retirée" in texts(tab)))
        self.assertNotIn("récente", texts(tab))                   # pas dans ce faux journal

    def test_stop_button_interrupts(self):
        tab, _owner = self.make("refus-et-interruption.jsonl")
        self.say(tab, "Lance la commande `touch essai4.txt`. Si elle est refusée, écris alors les nombres.")
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        next(iter(tab.messages._perms.values())).deny.emit("clicked")
        self.assertTrue(pump_until(lambda: tab.state.waiting_for == "input"))
        self.say(tab, "Réponds juste OK.")
        self.assertEqual(tab.state.state, "busy")
        self.assertTrue(tab.composer.stop_button.get_visible())
        tab.composer.stop_button.emit("clicked")
        self.assertTrue(pump_until(lambda: any(t == "Arrêté." for t in texts(tab))))
        self.assertTrue(pump_until(lambda: tab.engine.state == "stopped"))
        self.assertFalse(tab.composer.stop_button.get_visible())
        self.assertTrue(tab.state.running)                          # arrêt voulu : pas d'erreur
        self.assertIsNone(tab._error_notice)

    def test_options_change_is_kept_and_announced(self):
        tab, owner = self.make()
        tab.bar.model_picker.rows["haiku"].emit("clicked")
        self.assertEqual(tab.options.model, "haiku")
        self.assertEqual(tab.engine.options.model, "haiku")
        self.assertTrue(any("Modèle changé" in t for t in texts(tab)))
        self.assertIn("save", owner.events)

    def test_page_interface(self):
        tab, _owner = self.make()
        for name in ("state", "panel", "page", "focus", "hang_up", "update_page", "attention", "refresh_queue",
                     "toggle_queue", "send_auto", "show_notice", "apply_colors", "set_title", "spawn",
                     "foreground_busy", "queue_reason", "limits_done"):
            self.assertTrue(hasattr(tab, name), name)
        self.assertFalse(tab.foreground_busy())
        tab.apply_colors(True)
        tab.show_notice("Limite atteinte")
        self.assertIn("Limite atteinte", texts(tab))
        tab.set_title("Autre titre")
        self.assertEqual(tab.state.title, "Autre titre")
        tab.hang_up()

    ROADMAP = "# P\n\n## Phase 1 — A\n- [ ] ma tâche\n- [ ] autre\n"

    def roadmap_file(self, checked=False):
        path = self.cwd / "ROADMAP.md"
        path.write_text(self.ROADMAP.replace("- [ ] ma", "- [x] ma") if checked else self.ROADMAP)
        return path

    def let_claude_finish(self, tab):
        """Le scénario demande une autorisation : on l'accorde, le tour se termine."""
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        next(iter(tab.messages._perms.values())).allow.emit("clicked")
        self.assertTrue(pump_until(lambda: tab._turn_done and tab.engine.state == "idle"),
                        f"_turn_done={tab._turn_done} état={tab.engine.state} perms={len(tab.messages._perms)}")

    def test_do_task_banner_when_unchecked(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        path = self.roadmap_file()
        self.assertTrue(tab.do_roadmap_task(str(path), "ma tâche", "Phase 1 — A"))
        self.assertTrue(any("Fais la tâche « ma tâche » (phase « Phase 1 — A »)" in t for t in texts(tab)))
        self.let_claude_finish(tab)
        self.assertTrue(pump_until(lambda: tab.task_banner.get_visible()))
        tab.task_check.emit("clicked")
        self.assertTrue(pump_until(lambda: "- [x] ma tâche" in path.read_text()))
        self.assertIn("- [ ] autre", path.read_text())          # la bonne case seulement
        self.assertFalse(tab.task_banner.get_visible())

    def test_do_task_not_yet_hides_banner(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        path = self.roadmap_file()
        tab.do_roadmap_task(str(path), "ma tâche", "Phase 1 — A")
        self.let_claude_finish(tab)
        self.assertTrue(pump_until(lambda: tab.task_banner.get_visible()))
        tab.task_later.emit("clicked")
        self.assertFalse(tab.task_banner.get_visible())
        self.assertIn("- [ ] ma tâche", path.read_text())

    def test_no_banner_when_claude_checked(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        path = self.roadmap_file()
        self.assertTrue(tab.do_roadmap_task(str(path), "ma tâche", "Phase 1 — A"))
        self.roadmap_file(checked=True)                          # Claude a coché pendant le tour
        self.let_claude_finish(tab)
        pump_until(lambda: False, 0.6)
        self.assertFalse(tab.task_banner.get_visible())

    def test_do_task_unknown_task_refused(self):
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        path = self.roadmap_file()
        self.assertFalse(tab.do_roadmap_task(str(path), "inconnue", "Phase 1 — A"))

    def test_rewind_from_bubble_menu(self):
        from unittest import mock
        from ccs_app import sessions
        from ccs_app.gui.chat_messages import open_rewind_menu
        tab, _owner = self.make(session_id="sess-rw", spawn=False)
        win = Gtk.Window()
        win.set_child(tab)
        win.present()
        self.addCleanup(win.destroy)
        target = self.cwd / "a.txt"
        target.write_text("après\n")
        copies = Path(self.home) / ".claude" / "file-history" / "sess-rw"
        copies.mkdir(parents=True)
        (copies / "h@v1").write_bytes(b"avant\n")
        journal = sessions.transcript_path(str(self.cwd), "sess-rw")
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("\n".join([
            json.dumps({"type": "user", "uuid": "u1", "message": {"role": "user", "content": "premier"}}),
            json.dumps({"type": "user", "uuid": "u2", "message": {"role": "user", "content": "second"}}),
            json.dumps({"type": "file-history-snapshot", "messageId": "u2", "isSnapshotUpdate": False,
                        "snapshot": {"messageId": "u2", "timestamp": "t", "trackedFileBackups": {
                            str(target): {"backupFileName": "h@v1", "version": 1, "backupTime": "t"}}}}),
        ]) + "\n")
        tab.messages.add_user("premier")
        row = tab.messages.add_user("second")
        self.assertEqual(tab.messages.user_index_from_end(row), 0)
        asked = []
        with mock.patch.object(tab, "_confirm_rewind", lambda plan, yes: asked.append((plan, yes))):
            open_rewind_menu(row, tab.rewind_from_bubble)
            row.rewind_button.emit("clicked")
            self.assertTrue(pump_until(lambda: asked))
        plan, yes = asked[0]
        self.assertEqual([(s.path, s.content) for s in plan], [(str(target), b"avant\n")])
        self.assertEqual(target.read_text(), "après\n")        # rien avant l'accord
        yes()
        self.assertTrue(pump_until(lambda: target.read_text() == "avant\n"))

    def test_rewind_to_message_without_snapshot_explains(self):
        from unittest import mock
        from ccs_app import sessions
        tab, _owner = self.make(session_id="sess-rw0", spawn=False)
        journal = sessions.transcript_path(str(self.cwd), "sess-rw0")
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text(json.dumps({"type": "file-history-snapshot", "messageId": "u2",
                                       "isSnapshotUpdate": False, "snapshot": {
                                           "messageId": "u2", "timestamp": "t",
                                           "trackedFileBackups": {}}}) + "\n")
        notices = []
        with mock.patch.object(tab, "show_notice", notices.append):
            tab.rewind_to("u1")                                  # u1 : aucun instantané
            self.assertTrue(pump_until(lambda: notices))
        self.assertIn("instantané", notices[0])

    def test_ctrl_f_opens_search_bar_and_finds(self):
        tab, _owner = self.make(spawn=False)
        tab.messages.add_user("Salut Éléphant", ())
        tab.messages.add_user("un autre éléphant", ())
        self.assertFalse(tab.search_bar.get_search_mode())
        tab.open_find()
        self.assertTrue(tab.search_bar.get_search_mode())
        tab.search_entry.set_text("elephant")
        self.assertTrue(pump_until(lambda: tab.messages.find_count() == 2))
        self.assertEqual(tab.find_label.get_label(), "1 / 2")
        tab.find_step(1)
        self.assertEqual(tab.find_label.get_label(), "2 / 2")
        tab.search_bar.set_search_mode(False)
        self.assertEqual(tab.messages.find_count(), 0)

    def test_find_after_trim_reloads(self):
        journal = Path(self.tmp) / "conv.jsonl"
        lines = [{"type": "user", "message": {"role": "user", "content": "question retirée"}},
                 {"type": "assistant", "message": {"id": "m1", "role": "assistant",
                                                   "content": [{"type": "text", "text": "réponse retirée"}]}}]
        journal.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        tab, _owner = self.make(session_id="sess-9", history_path=str(journal), spawn=False)
        self.assertTrue(pump_until(lambda: "réponse retirée" in texts(tab)))
        tab.messages.reset()
        tab.messages.add_user("récente", ())
        tab.messages._dropped = 4                                 # comme après un élagage
        tab.open_find()
        tab.search_entry.set_text("REPONSE retiree")
        self.assertTrue(pump_until(lambda: tab.messages.find_count() == 1))
        self.assertEqual(tab.find_label.get_label(), "1 / 1")

    def test_find_while_busy_keeps_live_thread(self):
        tab, _owner = self.make(spawn=False)
        tab.messages.add_user("récente", ())
        tab.messages._dropped = 4
        tab.engine.state = "busy"
        tab.open_find()
        tab.search_entry.set_text("recente")
        self.assertTrue(pump_until(lambda: tab.messages.find_count() == 1))
        self.assertIn("Disponible quand Claude aura fini", tab.find_label.get_label())

    def test_saved_messages_load_and_persist(self):
        from ccs_app import saved_messages
        saved_messages.save("global", [saved_messages.Saved("merci", "Merci !", "global")])
        tab, _owner = self.make(spawn=False)
        self.assertTrue(pump_until(lambda: [s.name for s in tab.composer.saved] == ["merci"]))
        tab.composer.add_saved("ici", "Texte du projet", "projet")
        self.assertTrue(pump_until(lambda: (self.cwd / ".ccs" / "messages.json").exists()))
        got = {s.name: s.scope for s in saved_messages.load(str(self.cwd))}
        self.assertEqual(got, {"merci": "global", "ici": "projet"})

    def test_notice_once_per_crossing(self):
        tab, _owner = self.make(spawn=False)
        heavy = lambda: [t for t in texts(tab) if t.startswith("Contexte lourd")]   # noqa: E731
        tab._on_context(chat_engine.ContextUsage(30, 60_000, 200_000))
        self.assertEqual(heavy(), [])
        tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
        tab._on_context(chat_engine.ContextUsage(82, 164_000, 200_000))
        self.assertEqual(len(heavy()), 1)                          # une seule fois
        self.assertIn("160\u202f000 jetons", heavy()[0])
        self.assertIn("128\u202f000 jetons", heavy()[0])
        tab._on_context(chat_engine.ContextUsage(20, 40_000, 200_000))   # après /compact
        tab._on_context(chat_engine.ContextUsage(81, 162_000, 200_000))
        self.assertEqual(len(heavy()), 2)                          # nouveau franchissement

    def test_compact_button_sends_command(self):
        from unittest import mock
        tab, _owner = self.make(spawn=False)
        tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
        button = next(w for w in descendants(tab.messages.box)
                      if isinstance(w, Gtk.Button) and w.get_label() == "Compacter")
        with mock.patch.object(tab, "send_auto") as send:
            button.emit("clicked")
        send.assert_called_once_with("/compact")

    # ---- compactage automatique ----------------------------------------------------------

    def auto_on(self, **cfg):
        from ccs_app import settings
        s = settings.load_settings()
        s["context_alert"].update({"auto_compact": True, **cfg})
        settings.save_settings(s)

    def test_auto_compact_local_chat_end_to_end(self):
        """Chat local, faux `claude` : le tour finit au-dessus du seuil, `/compact` part tout seul."""
        self.auto_on()
        tab, _owner = self.make(env={"FAKE_CLAUDE_SCENARIO": "", "FAKE_CLAUDE_CONTEXT": "160000"})
        self.say(tab, "bonjour")
        self.assertTrue(pump_until(lambda: tab.bar.context_label.get_label().startswith("Contexte 15 %")), texts(tab))
        got = texts(tab)
        self.assertIn("Compactage automatique : contexte de 160\u202f000 jetons.", got)
        self.assertIn("Conversation compactée (160\u202f000 jetons avant).", got)
        self.assertLess(got.index("Compactage automatique : contexte de 160\u202f000 jetons."),
                        got.index("Conversation compactée (160\u202f000 jetons avant)."))
        self.assertNotIn("/compact", got)                           # pas une bulle de l'utilisateur
        self.assertFalse([t for t in got if t.startswith("Contexte lourd")])
        self.assertFalse([w for w in descendants(tab.messages.box)
                          if isinstance(w, Gtk.Button) and w.get_label() == "Compacter"])
        self.assertTrue(pump_until(lambda: tab.engine.state == "idle"))
        self.assertEqual(tab._auto_compact.state, "armed")          # prêt pour le prochain dépassement
        self.assertFalse(tab._context_heavy)

    def test_auto_compact_waits_for_idle(self):
        """Claude n'est pas au repos (ou la conversation est ouverte ailleurs) : rien ne part, rien
        n'est écrit ; la décision est reprise à la mesure suivante."""
        from unittest import mock
        self.auto_on()
        tab, _owner = self.make(spawn=False)
        auto = lambda: [t for t in texts(tab) if t.startswith("Compactage automatique")]   # noqa: E731
        with mock.patch.object(tab.engine, "send_if_idle", return_value=False) as send:
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            send.assert_called_once_with("/compact")
            self.assertEqual((auto(), tab._auto_compact.state), ([], "armed"))
            tab.elsewhere_pid = 4242
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            send.assert_called_once()                               # ouverte ailleurs : même pas tenté
            tab.elsewhere_pid = None
        with mock.patch.object(tab.engine, "send_if_idle", return_value=True) as send:
            tab._on_context(chat_engine.ContextUsage(81, 162_000, 200_000))
            tab._on_context(chat_engine.ContextUsage(81, 162_000, 200_000))   # mesure en double : ignorée
            send.assert_called_once_with("/compact")
        self.assertEqual(auto(), ["Compactage automatique : contexte de 162\u202f000 jetons."])
        self.assertFalse([t for t in texts(tab) if t.startswith("Contexte lourd")])

    def test_auto_compact_never_twice_in_a_row(self):
        from unittest import mock
        self.auto_on()
        tab, _owner = self.make(spawn=False)
        with mock.patch.object(tab.engine, "send_if_idle", return_value=True) as send:
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            tab._dispatch(proto.Compacted(160_000, "manual"))
            tab._on_state(chat_engine.StateChanged("idle"))
            tab._on_context(chat_engine.ContextUsage(78, 156_000, 200_000))   # resté au-dessus du seuil
            tab._dispatch(proto.TurnResult(True, "success"))
            tab._on_context(chat_engine.ContextUsage(79, 158_000, 200_000))
            send.assert_called_once()
            stuck = [t for t in texts(tab) if t.startswith("Contexte encore lourd")]
            self.assertEqual(len(stuck), 1)
            self.assertIn("156\u202f000 jetons", stuck[0])
            tab._on_context(chat_engine.ContextUsage(20, 40_000, 200_000))    # repassé sous le seuil
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            self.assertEqual(send.call_count, 2)

    def test_auto_compact_failure_retried_after_next_good_turn(self):
        from unittest import mock
        self.auto_on()
        tab, _owner = self.make(spawn=False)
        failed = lambda: [t for t in texts(tab) if "non abouti" in t]   # noqa: E731
        with mock.patch.object(tab.engine, "send_if_idle", return_value=True) as send, \
                mock.patch.object(tab.engine, "request_context"):
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            tab._dispatch(proto.LocalCommand("Error: Compaction failed."))    # pas de Compacted
            tab._on_state(chat_engine.StateChanged("idle"))
            self.assertEqual(len(failed()), 1)
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            tab._dispatch(proto.TurnResult(False, "error_during_execution", is_limit=True))
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            send.assert_called_once()                                         # pas de boucle
            tab._dispatch(proto.TurnResult(True, "success"))
            tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))
            self.assertEqual(send.call_count, 2)
        self.assertEqual(len(failed()), 1)

    def test_remote_chat_follows_its_server(self):
        """Chat d'un serveur CCS : c'est son pont qui compacte (réglage du serveur, pas celui d'ici) ;
        l'onglet n'envoie rien et montre la note reçue."""
        from ccs_app.server import events as bridge_events
        sent = []

        class FakeRemote:
            def __init__(self, cwd, session_id, options, on_event):
                self.cwd, self.session_id, self.state, self.pid, self.started_at = cwd, session_id, "idle", None, None
                self.effort = None

            def send_if_idle(self, text):
                sent.append(text)
                return True

            def __getattr__(self, name):
                return lambda *a, **k: None
        self.auto_on()                                              # réglage local : sans effet ici
        launch = terminal.claude_launch("/srv/projet-distant", None, "Projet")
        tab = ChatTab(FakeOwner(), launch, engine_factory=FakeRemote, remote="vps")
        self.tabs.append(tab)
        heavy = lambda: [t for t in texts(tab) if t.startswith("Contexte lourd")]   # noqa: E731
        tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000, auto_compact=True))
        tab._dispatch(bridge_events.Notice("Compactage automatique : contexte de 160\u202f000 jetons.", "info"))
        self.assertEqual((sent, heavy()), ([], []))
        self.assertIn("Compactage automatique : contexte de 160\u202f000 jetons.", texts(tab))
        tab._on_context(chat_engine.ContextUsage(80, 160_000, 200_000))   # serveur sans compactage automatique
        self.assertEqual((sent, len(heavy())), ([], 1))                  # l'alerte et son bouton, comme avant

    def test_clear_adds_a_separator_and_greys_old_messages(self):
        tab, _owner = self.make(spawn=False)
        tab.messages.add_notice("Message d'avant")
        before = tab.messages._last
        tab._dispatch(proto.ConversationReset("c2", "clear"))
        self.assertIn("Nouvelle conversation — Claude ne voit plus les messages au-dessus", texts(tab))
        self.assertLess(before.get_opacity(), 1)
        self.assertEqual(tab.messages._last.get_opacity(), 1)

    def test_auto_clear_separator(self):
        tab, _owner = self.make(spawn=False)
        tab._dispatch(proto.ConversationReset("c2", "ccs_auto"))
        self.assertTrue(any(t.startswith("Sujet terminé : Claude a effacé") for t in texts(tab)))

    def test_compacted_without_token_count(self):
        tab, _owner = self.make(spawn=False)
        tab._dispatch(proto.Compacted(None, "auto"))
        self.assertIn("Conversation compactée.", texts(tab))


    def test_bang_not_sent_to_claude(self):
        from unittest import mock
        tab, _owner = self.make()
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "!echo salut-du-shell")
            self.assertTrue(pump_until(lambda: any("salut-du-shell" in t and "$" not in t for t in texts(tab))))
            send.assert_not_called()
        self.assertNotIn("!echo salut-du-shell", texts(tab))        # pas de bulle d'utilisateur
        self.assertTrue(any(t == "$ echo salut-du-shell" for t in texts(tab)))
        self.assertTrue(any(t.startswith("code 0") for t in texts(tab)))

    def test_next_message_carries_output(self):
        from unittest import mock
        tab, _owner = self.make()
        self.say(tab, "!echo résultat-42")
        self.assertTrue(pump_until(lambda: tab._shell_notes))
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "que penses-tu de ça ?")
        sent = send.call_args.args[0]
        self.assertTrue(sent.startswith("J'ai lancé `echo résultat-42` dans le dossier du projet (code 0) :\n```\n"))
        self.assertIn("résultat-42", sent)
        self.assertTrue(sent.endswith("```\n\nque penses-tu de ça ?"))
        self.assertIn("que penses-tu de ça ?", texts(tab))          # la bulle ne montre que le texte saisi
        self.assertEqual(tab._shell_notes, [])                       # joint une seule fois

    def test_slash_command_goes_alone(self):
        from unittest import mock
        tab, _owner = self.make()
        self.say(tab, "!echo note-7")
        self.assertTrue(pump_until(lambda: tab._shell_notes))
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "/clear")
        self.assertEqual(send.call_args.args[0], "/clear")
        self.assertEqual(len(tab._shell_notes), 1)                   # pour le message suivant

    def test_shell_card_stop_button(self):
        tab, _owner = self.make()
        self.say(tab, "!sleep 60")
        card = next(w for w in descendants(tab.messages.box) if hasattr(w, "stop_button"))
        self.assertTrue(card.stop_button.get_visible())
        start = time.monotonic()
        card.stop_button.emit("clicked")
        self.assertTrue(pump_until(lambda: not card.stop_button.get_visible(), 5))
        self.assertLess(time.monotonic() - start, 4)


    # ---- autoriser depuis le téléphone ---------------------------------------------------

    def phone_setup(self):
        from ccs_app import settings
        from ccs_app.gui import phone_hub
        s = settings.load_settings()
        s["phone"].update(enabled=True, server="https://ntfy.example.org", topic="ccs-test-canal-123")
        settings.save_settings(s)
        sent, listeners = [], []

        class FakeListener:
            def __init__(self, cfg, topic, on_body):
                self.on_body, self.started, self.stopped = on_body, False, False
                listeners.append(self)

            def start(self):
                self.started = True

            def stop(self):
                self.stopped = True

        class Resp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        def urlopen(req, timeout=None):
            sent.append(req)
            return Resp()
        hub = phone_hub.PhoneHub(urlopen=urlopen, run=lambda f: f(), dispatch=lambda f: f(),
                                 listener_factory=FakeListener)
        phone_hub.set_hub(hub)
        self.addCleanup(phone_hub.set_hub, None)
        return hub, sent, listeners

    @staticmethod
    def action_body(req, which="allow"):
        """Corps (« allow <id> <jeton> ») du bouton demandé, lu dans l'en-tête Actions."""
        for part in req.get_header("Actions").split("; "):
            for field in part.split(", "):
                if field.startswith(f"body={which} "):
                    return field[len("body="):]
        raise AssertionError("bouton introuvable")

    def ask_permission(self, tab):
        self.say(tab, "Lance la commande `touch essai1.txt` puis dis juste OK.")
        self.assertTrue(pump_until(lambda: tab.messages._perms))
        return next(iter(tab.messages._perms.values()))

    def test_permission_sends_actions(self):
        hub, sent, listeners = self.phone_setup()
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.ask_permission(tab)
        self.assertEqual(len(sent), 1)
        req = sent[0]
        self.assertEqual(req.full_url, "https://ntfy.example.org/ccs-test-canal-123")
        self.assertIn("Autoriser", req.get_header("Actions"))
        self.assertIn("Refuser", req.get_header("Actions"))
        self.assertTrue(req.get_header("Title").startswith("Commande dans "))
        self.assertNotIn("touch", req.data.decode())              # contenu masqué par défaut
        self.assertTrue(listeners and listeners[0].started)

    def test_phone_reply_answers_card(self):
        hub, sent, listeners = self.phone_setup()
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        card = self.ask_permission(tab)
        hub._on_body(self.action_body(sent[0], "allow"))
        self.assertTrue(card.answered)
        self.assertIn("depuis le téléphone", card.verdict.get_label())
        self.assertIn("Autorisé", card.verdict.get_label())
        self.assertTrue(pump_until(lambda: tab.state.waiting_for == "input"))   # Claude a continué
        self.assertTrue(any(t.strip() == "OK" for t in texts(tab)))

    def test_phone_reply_replayed_or_after_pc_is_ignored(self):
        hub, sent, _l = self.phone_setup()
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        card = self.ask_permission(tab)
        body = self.action_body(sent[0], "deny")
        hub._on_body(body)
        self.assertIn("Refusé", card.verdict.get_label())
        hub._on_body(self.action_body(sent[0], "allow"))           # rejouée : sans effet
        self.assertIn("Refusé", card.verdict.get_label())

    def test_pc_answer_settles_token(self):
        hub, sent, listeners = self.phone_setup()
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        card = self.ask_permission(tab)
        self.assertTrue(hub.replies.pending())
        card.allow.emit("clicked")                                 # réglée sur le PC
        self.assertFalse(hub.replies.pending())
        hub._on_body(self.action_body(sent[0], "deny"))            # arrive trop tard
        self.assertEqual(card.verdict.get_label(), "Autorisé")

    def test_listener_stops_when_nothing_pending(self):
        hub, sent, listeners = self.phone_setup()
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        card = self.ask_permission(tab)
        self.assertFalse(listeners[0].stopped)
        card.allow.emit("clicked")
        self.assertTrue(listeners[0].stopped)
        self.assertIsNone(hub.listener)

    def test_no_phone_request_when_disabled(self):
        from ccs_app.gui import phone_hub
        hub = phone_hub.PhoneHub(urlopen=lambda *a, **k: self.fail("réseau"), run=lambda f: f())
        phone_hub.set_hub(hub)
        self.addCleanup(phone_hub.set_hub, None)
        tab, _owner = self.make("permissions-allow-toujours.jsonl")
        self.ask_permission(tab)
        self.assertFalse(hub.replies.pending())
        self.assertIsNone(hub.listener)

    # ---- répondre en citant un message ---------------------------------------------------

    def test_reply_quotes_the_message_in_what_is_sent(self):
        from unittest import mock
        from ccs_app import chat_quote as quote
        tab, _owner = self.make()
        tab.messages.finish_assistant("m1", "Deux options :\n\n- A\n- B")
        tab.messages._segs["m1"].bubble.reply_button.emit("clicked")       # « Répondre »
        self.assertEqual(tab.composer.quote, ("claude", "Deux options :\n\n- A\n- B"))
        self.assertTrue(tab.composer.quote_bar.get_visible())
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "Prends la B")
        self.assertEqual(send.call_args.args[0], quote.compose("claude", "Deux options :\n\n- A\n- B", "Prends la B"))
        self.assertIsNone(tab.composer.quote)
        shown = texts(tab)
        self.assertIn("Prends la B", shown)                                # la bulle : citation à part
        self.assertIn("Claude", shown)
        self.assertFalse(any(t.startswith("> **Claude :**") for t in shown))

    def test_reply_keeps_the_quote_first_then_the_shell_output(self):
        from unittest import mock
        from ccs_app import chat_quote as quote
        tab, _owner = self.make()
        row = tab.messages.add_user("Ajoute un bouton")
        self.say(tab, "!echo résultat-42")
        self.assertTrue(pump_until(lambda: tab._shell_notes))
        row.reply_hover.emit("clicked")
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "!echo autre")                                    # une commande `!` garde la citation
            send.assert_not_called()
            self.assertEqual(tab.composer.quote, ("moi", "Ajoute un bouton"))
            self.assertTrue(pump_until(lambda: len(tab._shell_notes) == 2))
            self.say(tab, "Finalement non")
        sent = send.call_args.args[0]
        got = quote.split(sent)
        self.assertEqual((got.author, got.text), ("moi", "Ajoute un bouton"))
        self.assertTrue(got.body.startswith("J'ai lancé `echo résultat-42`"))
        self.assertTrue(got.body.endswith("```\n\nFinalement non"))
        self.assertIsNone(tab.composer.quote)

    def test_reply_is_given_back_when_claude_does_not_start(self):
        tab, _owner = self.make(env={"FAKE_CLAUDE_EXIT": "1"})
        tab.messages.finish_assistant("m1", "A ou B ?")
        tab.messages._segs["m1"].bubble.reply_button.emit("clicked")
        self.say(tab, "La B")
        self.assertTrue(pump_until(lambda: tab._error_notice is not None))
        self.assertEqual(tab.composer.text, "La B")                        # ni le message ni sa citation ne sont perdus
        self.assertEqual(tab.composer.quote, ("claude", "A ou B ?"))

    def test_reply_sent_from_another_device_shows_its_quote(self):
        from ccs_app import chat_quote as quote
        tab, _owner = self.make(spawn=False)
        tab._dispatch(chat_engine.UserSent(quote.compose("claude", "A ou B ?", "La B"), 0, "autre"))
        shown = texts(tab)
        self.assertEqual([t for t in shown if t in ("Claude", "A ou B ?", "La B")], ["Claude", "A ou B ?", "La B"])

    # ---- étiquettes sur les messages -----------------------------------------------------

    def shown(self, tab):
        """L'onglet dans une fenêtre : la fenêtre « Étiqueter » (popover) en a besoin."""
        win = Gtk.Window()
        win.set_child(tab)
        win.present()
        self.addCleanup(win.destroy)
        return tab

    def test_sent_message_has_an_identifier_and_can_be_tagged(self):
        from unittest import mock
        from ccs_app import message_tags
        tab, _owner = self.make(session_id="sess-1")
        self.shown(tab)
        with mock.patch.object(tab.engine, "send", return_value=True) as send:
            self.say(tab, "Ajoute un bouton")
        uid = send.call_args.kwargs["uuid"]
        self.assertTrue(uid)
        row = tab.messages._tagged_rows(uid)[0]                             # la bulle connaît son identifiant
        tab.messages.known_tags = ["important"]
        pop = tab.messages.edit_tags(row)
        pop.tag_suggestions[0].emit("clicked")
        pop.tag_ok.emit("clicked")
        self.assertTrue(pump_until(lambda: tab.messages.tags_of(uid) == ["important"]))
        entry = message_tags.load("sess-1")[uid]
        self.assertEqual((entry["tags"], entry["role"], entry["excerpt"]), (["important"], "user",
                                                                            "Ajoute un bouton"))
        self.assertIn("important", [w.get_label() for w in descendants(row.tags_box)])

    def test_tags_are_loaded_and_the_panel_goes_to_the_message(self):
        from ccs_app import message_tags
        message_tags.set_tags("sess-2", "m-1", ["à revoir"], "Deux options", "assistant")
        tab, _owner = self.make(session_id="sess-2", spawn=False)
        tab.messages.finish_assistant("m-1", "Deux options")
        self.assertTrue(pump_until(lambda: tab.messages.tags_of("m-1") == ["à revoir"]))
        bubble = tab.messages._tagged_rows("m-1")[0]
        self.assertIn("à revoir", [w.get_label() for w in descendants(bubble.tags_box)])
        tab.toggle_tags(True)
        self.assertTrue(tab.tags_panel.get_reveal_child())
        self.assertIn("à revoir (1)", labels_in(tab.tags_list))
        self.assertIn("Claude : Deux options", labels_in(tab.tags_list))
        button = next(w for w in descendants(tab.tags_list) if getattr(w, "msg_id", None) == "m-1")
        button.emit("clicked")
        self.assertTrue(bubble.has_css_class("ccs-tag-flash"))
        tab.go_to_message("absent")
        self.assertTrue(tab.tags_note.get_visible())                        # dit qu'il n'est pas dans le fil
        tab.toggle_tags()
        self.assertFalse(tab.tags_panel.get_reveal_child())

    def test_tags_reload_when_the_session_becomes_known(self):
        from types import SimpleNamespace
        from ccs_app import message_tags
        message_tags.set_tags("sess-3", "u-1", ["idée"], "Une idée", "user")
        tab, _owner = self.make(spawn=False)
        tab.messages.add_user("Une idée", (), msg_id="u-1")
        tab.engine.session_id = "sess-3"
        tab._on_init(SimpleNamespace(session_id="sess-3"))
        self.assertTrue(pump_until(lambda: tab.messages.tags_of("u-1") == ["idée"]))

    def test_tagging_before_the_session_is_known_says_so(self):
        tab, _owner = self.make(spawn=False)
        self.shown(tab)
        row = tab.messages.add_user("tôt", (), msg_id="u-1")
        tab.messages.edit_tags(row).tag_ok.emit("clicked")
        self.assertIn("Étiquettes possibles une fois la conversation enregistrée (après la première réponse "
                      "de Claude).", texts(tab))

    def test_message_from_another_device_keeps_its_identifier(self):
        tab, _owner = self.make(spawn=False)
        tab._dispatch(chat_engine.UserSent("De mon téléphone", 0, "autre", "u-42"))
        self.assertEqual(len(tab.messages._tagged_rows("u-42")), 1)

    def test_remote_chat_tags_go_through_the_server(self):
        calls = []

        class FakeRemote:
            def __init__(self, cwd, session_id, options, on_event):
                self.cwd, self.session_id, self.state, self.pid, self.started_at = cwd, session_id, "stopped", None, None
                self.effort = None

            def load_tags(self, callback):
                calls.append("load")
                callback({"m-1": {"tags": ["serveur"], "role": "assistant", "excerpt": "x", "ts": 1.0}}, ["serveur"])

            def set_tags(self, msg_id, tags, text="", role="", callback=None):
                calls.append(("set", msg_id, tags, text, role))
                callback({"tags": tags, "role": role, "excerpt": text, "ts": 2.0}, None)

            def __getattr__(self, name):
                return lambda *a, **k: None
        launch = terminal.claude_launch("/srv/projet", "sess-r", "Projet")
        tab = self.shown(ChatTab(FakeOwner(), launch, engine_factory=FakeRemote, remote="vps"))
        self.assertEqual(calls, ["load"])
        tab.messages.finish_assistant("m-1", "x")
        bubble = tab.messages._tagged_rows("m-1")[0]
        self.assertEqual(tab.messages.tags_of("m-1"), ["serveur"])
        self.assertEqual(tab.messages.known_tags, ["serveur"])
        pop = tab.messages.edit_tags(bubble)
        pop.tag_entry.set_text("serveur, publié")
        pop.tag_ok.emit("clicked")
        self.assertEqual(calls[-1], ("set", "m-1", ["serveur", "publié"], "x", "assistant"))
        self.assertEqual(tab.messages.tags_of("m-1"), ["serveur", "publié"])
        # changement poussé par le pont (autre appareil) : le fil suit, sans recharger
        tab._dispatch(chat_engine.TagsChanged("sess-r", "m-1", None))
        self.assertEqual(tab.messages.tags_of("m-1"), [])
        self.assertFalse(bubble.tags_box.get_visible())
        tab._dispatch(chat_engine.TagsChanged("autre-session", "m-1", {"tags": ["non"]}))
        self.assertEqual(tab.messages.tags_of("m-1"), [])


if __name__ == "__main__":
    unittest.main()
