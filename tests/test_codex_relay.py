"""Secours Claude → Codex (phase 103) : textes de passage et bascule dans le pont."""
import asyncio
import time
from types import SimpleNamespace
from unittest import mock

from ccs_app import codex_relay, limit_events, limit_resume
from tests.helpers import HomeTestCase

SID = "11111111-2222-3333-4444-555555555555"


class RelayTextTest(HomeTestCase):
    def test_handover_keeps_recent_and_roles(self):
        msgs = [{"role": "user", "text": "corrige le bug"},
                {"role": "assistant", "text": "Je regarde."},
                {"role": "tool", "tool": {"name": "Edit", "target": "a.py"}},
                {"role": "note", "text": "ignoré"}]
        text = codex_relay.handover(msgs, "/p")
        self.assertIn("dans /p", text)
        self.assertIn("Charles : corrige le bug", text)
        self.assertIn("Claude : Je regarde.", text)
        self.assertIn("(outil Edit a.py)", text)
        self.assertNotIn("ignoré", text)

    def test_handover_cuts_old_and_long(self):
        msgs = [{"role": "user", "text": f"message {i} " + "x" * 3000} for i in range(20)]
        text = codex_relay.handover(msgs)
        self.assertIn("début de la conversation omis", text)
        self.assertIn("message 19", text)
        self.assertNotIn("message 0 ", text)
        self.assertLess(len(text), codex_relay.HANDOVER_CHARS + 3000)

    def test_handover_empty(self):
        self.assertIn("(conversation vide)", codex_relay.handover([]))

    def test_digest_since_handover(self):
        items = [{"seq": 1, "event": {"type": "UserSent", "text": "avant"}},
                 {"seq": 2, "event": {"type": "UserSent", "text": codex_relay.SHOWN_HANDOVER}},
                 {"seq": 3, "event": {"type": "AssistantText", "text": "Fait.", "parent_id": None}},
                 {"seq": 4, "event": {"type": "AssistantText", "text": "sous", "parent_id": "t"}},
                 {"seq": 5, "event": {"type": "ToolUse", "name": "Bash", "parent_id": None}},
                 {"seq": 6, "event": {"type": "UserSent", "text": "merci"}}]
        text = codex_relay.digest(items, 1)
        self.assertEqual(text, "Codex : Fait.\n\n(outil Bash)\n\nCharles : merci")
        self.assertIn("Fait.", codex_relay.back(text))
        self.assertIn("rien d'autre", codex_relay.back(""))


class CodexFallbackTest(HomeTestCase):
    def _hub(self):
        from ccs_app.chat_options import ChatOptions
        from ccs_app.server import bridge_chat
        made = []

        class Engine:
            def __init__(self, cwd, session_id=None, options=None, **kw):
                self.session_id, self.options = session_id, options or ChatOptions()
                self.state, self.sent, self.stopped, self.pid = "idle", [], False, None
                made.append(self)

            def switch_provider(self, provider):
                return False

            def send(self, text, images=(), uuid=None):
                self.sent.append(text)
                return True

            def stop(self, grace_s=5):
                self.stopped = True

        bridge = SimpleNamespace(busy_checks=[], close_hooks=[], tick_hooks=[], add_handlers=lambda h: None)
        hub = bridge_chat.ChatHub(bridge)
        chat = bridge_chat._Chat("c1", self.tmp)
        chat.engine = Engine(self.tmp, SID, ChatOptions(model="opus"))
        hub.chats["c1"] = chat
        return hub, chat, bridge_chat, Engine, made

    def _pass(self, hub, bridge_chat, Engine, free=False, now=None):
        cfg = {"limit_resume": {"enabled": True, "fallback_chain": ["codex", "api"]}}
        with mock.patch.object(limit_resume, "advance"), \
                mock.patch.object(hub, "_settings", return_value=cfg), \
                mock.patch.object(limit_resume, "fallback_ready", return_value=True), \
                mock.patch.object(limit_resume, "any_usable", return_value=free), \
                mock.patch.object(bridge_chat, "ChatSession", Engine), \
                mock.patch.object(bridge_chat, "transcript_of", return_value=None):
            asyncio.run(hub.limits_pass(now))

    def test_to_codex_then_back_with_digest(self):
        hub, chat, bridge_chat, Engine, made = self._hub()
        claude = chat.engine
        now = time.time()
        limit_events.record(SID, now, "perso", None, False, "planned", resume_at=now + 3600)
        self._pass(hub, bridge_chat, Engine, now=now)
        codex = chat.engine
        self.assertIsNot(codex, claude)
        self.assertTrue(claude.stopped)
        self.assertEqual(codex.options.provider, "codex")
        self.assertIsNone(codex.session_id)
        self.assertIn("Claude a atteint sa limite", codex.sent[0])
        self.assertEqual(chat.claude_sid, SID)
        self.assertEqual(chat.claude_model, "opus")
        self.assertIn("continue sur Codex", chat.buf[-1]["event"]["text"])
        self.assertEqual(hub._snapshot()[0]["claude_sid"], SID)
        hub._record(chat, bridge_chat.chat_engine.UserSent("et ensuite ?", 0, "", "u"))
        # trop tôt : on reste sur Codex
        self._pass(hub, bridge_chat, Engine, free=True, now=now + bridge_chat.FALLBACK_MIN_S / 2)
        self.assertIs(chat.engine, codex)
        # compte libre : la conversation Claude d'origine est rouverte
        self._pass(hub, bridge_chat, Engine, free=True, now=now + bridge_chat.FALLBACK_MIN_S)
        back = chat.engine
        self.assertTrue(codex.stopped)
        self.assertEqual(back.session_id, SID)
        self.assertIsNone(back.options.provider)
        self.assertEqual(back.options.model, "opus")
        self.assertIsNone(chat.fallback)
        self.assertIsNone(chat.claude_sid)
        self.assertIn("Charles : et ensuite ?", chat.pending_prefix)
        asyncio.run(hub.send(None, {"chat_id": "c1", "text": "salut"}))
        self.assertTrue(back.sent[0].startswith("[Pendant ta limite"))
        self.assertTrue(back.sent[0].endswith("salut"))
        self.assertIsNone(chat.pending_prefix)
        self.assertEqual(chat.buf[-1]["event"]["text"], "salut")

    def test_billing_and_default_chain(self):
        from ccs_app.server import bridge_chat
        self.assertEqual(bridge_chat._billing("codex"), "abonnement ChatGPT")
        self.assertEqual(limit_resume.default_chain()[0], "codex")
