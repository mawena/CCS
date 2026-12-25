"""Fils Codex relus depuis ~/.codex/sessions (`codex_history`) : traduction, copie tenue à jour,
liste des conversations, aperçu, recherche, titre."""

import json
import os
from pathlib import Path

from ccs_app import codex_history as h, codex_relay, conv_search, conversations, preview

from .helpers import HomeTestCase

T1, T2 = "01a28d73-72f2-7570-b91e-c296a58720c1", "01a28b93-0c02-75d2-8a6c-4e9e46bcb822"


def item(at, **p):
    return {"timestamp": f"2026-12-19T08:38:{at:02d}Z", "type": "response_item", "payload": p}


def said(at, text, role="user"):
    return item(at, type="message", id=f"m{at}", role=role, content=[{"type": "input_text", "text": text}])


class CodexHistoryTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        h._listing = (0.0, None, {})
        self.cwd = str(Path.home())
        self.lines = [
            {"timestamp": "2026-12-19T08:38:04Z", "type": "session_meta",
             "payload": {"id": T1, "cwd": self.cwd, "source": "exec"}},
            {"type": "turn_context", "payload": {"model": "gpt-6"}},
            said(5, "<environment_context>\n<cwd>/x</cwd>"), said(6, "consigne", "developer"),
            said(7, "Combien de fichiers ?"),
            item(8, type="function_call", id="f8", call_id="c1", name="shell", arguments='{"command":["ls","-a"]}'),
            item(9, type="function_call_output", id="o9", call_id="c1", output="a.txt"),
            item(10, type="custom_tool_call", id="f10", call_id="c2", name="apply_patch",
                 input="*** Begin Patch\n*** Update File: src/a.py\n*** End Patch"),
            item(11, type="reasoning", id="r", summary=[]),
            said(12, "Un seul fichier.", "assistant")]

    def write(self, thread=T1, lines=None):
        d = Path.home() / ".codex" / "sessions" / "2026" / "12" / "19"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"rollout-2026-12-19T09-38-04-{thread}.jsonl"
        path.write_text("".join(json.dumps(x) + "\n" for x in (lines or self.lines)))
        h._listing = (0.0, None, {})
        return path

    def test_preview_like_claude(self):
        self.write()
        msgs = preview.read_messages(h.journal(T1))
        self.assertEqual([m.role for m in msgs], ["user", "tool", "tool", "assistant"])
        self.assertEqual(msgs[0].text, "Combien de fichiers ?")
        self.assertEqual((msgs[1].tool.name, msgs[1].tool.target, msgs[1].tool.result), ("Bash", "ls -a", "a.txt"))
        self.assertIn("a.py", msgs[2].tool.target)
        self.assertEqual(msgs[3].text, "Un seul fichier.")

    def test_listed_searched_and_resumed(self):
        self.write()
        c = next(c for c in conversations.scan() if c.session_id == T1)
        self.assertEqual((c.origin, c.origin_label, c.title, c.prompts, c.cwd),
                         ("codex", "Codex", "Combien de fichiers ?", 1, self.cwd))
        self.assertIn(f"codex resume {T1}", conversations.resume_command(c))
        self.assertEqual(conv_search.search_all("seul fichier")["results"][0]["session_id"], T1)
        self.assertTrue(h.is_mirror(conversations.journal_of(T1)))

    def test_follows_growth_and_keeps_title(self):
        src = self.write()
        first = h.journal(T1)
        before = first.stat().st_ino
        self.assertEqual(h.journal(T1).stat().st_ino, before)            # rien de neuf : pas réécrite
        conversations.rename(T1, "Mon fil")
        with open(src, "a") as f:
            f.write(json.dumps(said(20, "Et maintenant ?")) + "\n" + '{"coup')
        os.utime(src, (2_000_000_000, 2_000_000_000))
        c = next(c for c in conversations.scan() if c.session_id == T1)
        self.assertEqual((c.title, c.prompts, c.updated_at), ("Mon fil", 2, 2_000_000_000))

    def test_ignored_threads(self):
        meta = dict(self.lines[0], payload={"id": T2, "cwd": "/x", "source": {"subagent": "review"}})
        self.write(T2, [meta, *self.lines[1:]])
        self.assertIsNone(h.journal(T2))
        self.write(T1, self.lines[:3])                                   # rien de tapé
        self.assertEqual(h.journals(), [])
        self.assertIsNone(h.journal("inconnu"))
        self.assertIsNone(h.journal(None))

    def test_handover_is_short(self):
        self.write(T1, [self.lines[0], said(5, codex_relay.handover([{"role": "user", "text": "secret"}], "/x"))])
        self.assertEqual(preview.read_messages(h.journal(T1))[0].text, codex_relay.SHOWN_HANDOVER)

    def test_bridge_path_and_provider(self):
        from ccs_app.server import bridge_chat
        self.write()
        self.assertEqual(bridge_chat.transcript_of(self.cwd, T1), str(h.mirror_dir() / f"{T1}.jsonl"))

    def test_terminal_resumes_with_codex(self):
        self.write()
        from ccs_app import sessions
        self.assertEqual(sessions.resume_argv(T1)[1:], ["resume", T1])
        self.assertEqual(sessions.resume_argv(T2)[1:], ["--resume", T2])

    def test_no_codex_no_folder(self):
        conversations.scan()
        self.assertFalse(h.mirror_dir().exists())
