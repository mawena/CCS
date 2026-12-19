"""Moteur Codex (ccs_app/codex_engine) : traduction de `codex exec --json` et tours avec un faux codex."""

import json
import os
import stat
import tempfile
import threading
import unittest
from unittest import mock

from ccs_app import chat_engine, chat_protocol as proto, codex_engine as ce, providers
from ccs_app.chat_options import ChatOptions

TIMEOUT = 20

FAKE = r'''#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
log = os.environ["FAKE_CODEX_LOG"]
prompt = sys.stdin.read()
with open(log, "a") as f:
    f.write(json.dumps({"argv": argv, "prompt": prompt}) + "\n")
def out(o):
    print(json.dumps(o), flush=True)
if "echec" in prompt:
    print("erreur : You've hit your usage limit", file=sys.stderr)
    sys.exit(1)
tid = argv[argv.index("-") - 1] if "resume" in argv else "fil-1"
out({"type": "thread.started", "thread_id": tid})
out({"type": "turn.started"})
out({"type": "item.started", "item": {"id": "i0", "type": "command_execution", "command": "ls", "status": "in_progress"}})
out({"type": "item.completed", "item": {"id": "i0", "type": "command_execution", "command": "ls",
     "aggregated_output": "a.txt\n", "exit_code": 0, "status": "completed"}})
out({"type": "item.updated", "item": {"id": "i1", "type": "agent_message", "text": "Bon"}})
out({"type": "item.completed", "item": {"id": "i1", "type": "agent_message", "text": "Bonjour : " + prompt}})
out({"type": "turn.completed", "usage": {"input_tokens": 1200, "cached_input_tokens": 1000, "output_tokens": 30}})
'''


class Collector:
    def __init__(self):
        self.events = []
        self.cond = threading.Condition()

    def __call__(self, ev):
        with self.cond:
            self.events.append(ev)
            self.cond.notify_all()

    def wait(self, pred):
        with self.cond:
            if not self.cond.wait_for(lambda: pred(self.events), TIMEOUT):
                raise AssertionError([type(e).__name__ for e in self.events])

    def of(self, cls):
        with self.cond:
            return [e for e in self.events if isinstance(e, cls)]

    def count(self, cls):
        return lambda evs: sum(isinstance(e, cls) for e in evs)


class TranslatorTest(unittest.TestCase):
    def test_tour_complet(self):
        tr = ce.Translator("gpt-6-codex", "manual")
        evs = []
        for obj in ({"type": "thread.started", "thread_id": "t1"},
                    {"type": "item.started", "item": {"id": "r", "type": "reasoning", "text": ""}},
                    {"type": "item.completed", "item": {"id": "f", "type": "file_change", "status": "completed",
                                                        "changes": [{"path": "/p/a.py", "kind": "update"}]}},
                    {"type": "item.updated", "item": {"id": "m", "type": "agent_message", "text": "Sa"}},
                    {"type": "item.updated", "item": {"id": "m", "type": "agent_message", "text": "Salut"}},
                    {"type": "item.completed", "item": {"id": "m", "type": "agent_message", "text": "Salut !"}},
                    {"type": "item.updated", "item": {"id": "td", "type": "todo_list",
                                                      "items": [{"text": "A", "completed": True}, {"text": "B"}]}},
                    {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60,
                                                         "output_tokens": 5}}):
            evs += tr.line(json.dumps(obj))
        kinds = [type(e).__name__ for e in evs]
        self.assertEqual(kinds, ["Init", "Thinking", "ToolUse", "ToolResult", "TextDelta", "TextDelta",
                                 "AssistantText", "Todos", "TurnResult"])
        self.assertEqual(evs[0].session_id, "t1")
        self.assertEqual(evs[2].name, "Edit")
        self.assertEqual(evs[2].input["file_path"], "/p/a.py")
        self.assertEqual([e.text for e in evs if isinstance(e, proto.TextDelta)], ["Sa", "lut"])
        self.assertEqual(evs[7].items, (("A", "completed"), ("B", "pending")))
        usage = evs[-1].usage
        self.assertEqual((usage["input"], usage["cache_read"], usage["output"], usage["cost_usd"]), (40, 60, 5, 0.0))
        self.assertTrue(tr.finished)

    def test_echec_limite(self):
        tr = ce.Translator()
        (ev,) = tr.line(json.dumps({"type": "turn.failed", "error": {"message": "You've hit your usage limit."}}))
        self.assertFalse(ev.ok)
        self.assertTrue(ev.is_limit)

    def test_connexion_perimee(self):
        tr = ce.Translator()
        self.assertEqual(tr.line(json.dumps({"type": "item.completed", "item": {
            "id": "item_0", "type": "error", "message": "Code Mode is unavailable because ..."}})), [])
        (ev,) = tr.line(json.dumps({"type": "turn.failed", "error": {
            "message": "Your access token could not be refreshed. Please log out and sign in again."}}))
        self.assertIn("codex login", ev.text)
        self.assertFalse(ev.is_limit)

    def test_ligne_illisible(self):
        self.assertEqual(ce.Translator().line("pas du json"), [])
        self.assertEqual(ce.Translator().line('{"type":"inconnu"}'), [])

    def test_outil_mcp_en_erreur(self):
        evs = ce.Translator().line(json.dumps({"type": "item.completed", "item": {
            "id": "x", "type": "mcp_tool_call", "server": "s", "tool": "t", "arguments": {"a": 1},
            "error": {"message": "non"}, "status": "failed"}}))
        self.assertEqual(evs[0].name, "mcp__s__t")
        self.assertTrue(evs[1].is_error)


class ProviderTest(unittest.TestCase):
    def test_preset_codex(self):
        p = providers.load()["codex"]
        self.assertEqual(p.engine, "codex")
        with self.assertRaises(ValueError):
            providers.claude_args("codex")

    def test_connexion_absente(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            self.assertIn("codex login", providers.key_problem(providers.load()["codex"]))
            os.makedirs(os.path.join(home, ".codex"))
            open(os.path.join(home, ".codex", "auth.json"), "w").close()
            self.assertIsNone(providers.key_problem(providers.load()["codex"]))

    def test_modeles_du_compte(self):
        """La liste et le défaut viennent du cache de la CLI ; un modèle refusé retombe sur le défaut."""
        cache = {"models": [
            {"slug": "gpt-cache", "display_name": "GPT-Cache", "visibility": "hide", "priority": 1},
            {"slug": "gpt-6-luna", "display_name": "GPT-6-Luna", "visibility": "list", "priority": 2},
            {"slug": "gpt-5.6-luna", "display_name": "GPT-5.6-Luna", "visibility": "list", "priority": 4}]}
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            self.assertEqual(providers.load()["codex"].default_model, "gpt-6.3-astra")   # pas de cache
            os.makedirs(os.path.join(home, ".codex"))
            with open(os.path.join(home, ".codex", "models_cache.json"), "w") as f:
                json.dump(cache, f)
            p = providers.load()["codex"]
            self.assertEqual(p.default_model, "gpt-6-luna")
            self.assertEqual([m for _, m in p.models], ["gpt-6-luna", "gpt-5.6-luna"])
            self.assertTrue(providers.codex_model_ok("gpt-cache"))
            self.assertFalse(providers.codex_model_ok("gpt-6.3-astra"))
            s = ce.CodexSession("/tmp", options=ChatOptions(provider="codex", model="gpt-6.3-astra"))
            self.assertEqual(s._model(), "gpt-6-luna")
            s = ce.CodexSession("/tmp", options=ChatOptions(provider="codex", model="gpt-5.6-luna"))
            self.assertEqual(s._model(), "gpt-5.6-luna")

    def test_fabrique(self):
        s = ce.make_session("/tmp", options=ChatOptions(provider="codex"))
        self.assertIsInstance(s, ce.CodexSession)
        self.assertIsInstance(ce.make_session("/tmp"), chat_engine.ChatSession)


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.fake = os.path.join(self.dir.name, "codex")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        os.chmod(self.fake, os.stat(self.fake).st_mode | stat.S_IXUSR)
        self.log = os.path.join(self.dir.name, "log.jsonl")
        self.ev = Collector()

    def session(self, rights="manual"):
        env = {**os.environ, "FAKE_CODEX_LOG": self.log}
        return ce.CodexSession(self.dir.name, options=ChatOptions(provider="codex", rights=rights),
                               on_event=self.ev, codex=self.fake, environ=env)

    def calls(self):
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def test_deux_tours_puis_reprise(self):
        s = self.session("acceptEdits")
        self.assertTrue(s.send("salut"))
        self.ev.wait(lambda evs: self.ev.count(proto.TurnResult)(evs) >= 1
                     and any(isinstance(e, chat_engine.StateChanged) and e.state == "idle" for e in evs))
        self.assertEqual(s.session_id, "fil-1")
        self.assertEqual(s.state, "idle")
        texts = [e.text for e in self.ev.of(proto.AssistantText)]
        self.assertEqual(texts, ["Bonjour : salut"])
        self.assertTrue(self.ev.of(chat_engine.ContextUsage))
        s.send("encore")
        self.ev.wait(lambda evs: self.ev.count(proto.TurnResult)(evs) >= 2)
        first, second = self.calls()
        self.assertIn("workspace-write", first["argv"])
        self.assertIn("-C", first["argv"])
        self.assertEqual(second["argv"][:2], ["exec", "resume"])
        self.assertIn("fil-1", second["argv"])
        self.assertIn('sandbox_mode="workspace-write"', second["argv"])

    def test_message_pendant_un_tour_attend(self):
        s = self.session()
        s.send("un")
        s.send("deux")
        self.ev.wait(lambda evs: self.ev.count(proto.TurnResult)(evs) >= 2)
        self.assertEqual([c["prompt"] for c in self.calls()], ["un", "deux"])
        self.assertIn("read-only", self.calls()[0]["argv"])

    def test_echec_sans_fin_de_tour(self):
        s = self.session("bypassPermissions")
        s.send("echec")
        self.ev.wait(self.ev.count(chat_engine.ProcessExited))
        (res,) = self.ev.of(proto.TurnResult)
        self.assertFalse(res.ok)
        self.assertTrue(res.is_limit)
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", self.calls()[0]["argv"])

    def test_clear_ouvre_un_nouveau_fil(self):
        s = self.session()
        s.session_id = "ancien"
        self.assertTrue(s.send("/clear"))
        self.assertIsNone(s.session_id)
        self.assertTrue(self.ev.of(proto.ConversationReset))


if __name__ == "__main__":
    unittest.main()


def test_ids_de_reponse_uniques_d_un_tour_a_l_autre():
    """Codex rend « item_0 » à chaque tour : les clients ne doivent pas fusionner les bulles."""
    ligne = '{"type":"item.completed","item":{"id":"item_0","type":"agent_message","text":"ok"}}'
    a = ce.Translator().line(ligne)[0]
    b = ce.Translator().line(ligne)[0]
    assert a.msg_id != b.msg_id
