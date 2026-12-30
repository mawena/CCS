"""Mode direct (ccs_app/direct_engine, direct_history) : tours avec un faux Ollama, journal, reprise."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ccs_app import (chat_engine, chat_protocol as proto, codex_engine, conv_search, conversations, direct_engine as de,
                     direct_history as dh, limit_resume, preview, providers, sessions)
from ccs_app.chat_options import ChatOptions

from .helpers import HomeTestCase
from .test_codex_engine import Collector


class Ollama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, d, code=200):
        body = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._json({"/api/tags": {"models": [{"name": "petit:4b", "capabilities": ["completion", "vision"]},
                                             {"name": "texte:1b", "capabilities": ["completion"]},
                                             {"name": "vecteurs", "capabilities": ["embedding"]}]},
                    "/api/ps": {"models": [{"name": "petit:4b", "context_length": 1000}]}}[self.path])

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append(body)
        said = body["messages"][-1]["content"]
        if "inconnu" in body["model"]:
            return self._json({"error": "model 'inconnu' not found"}, 404)
        if not body["stream"]:
            return self._json({"message": {"content": "ok"}, "done": True})
        self.send_response(200)
        self.end_headers()                     # HTTP/1.0 : la fin de la connexion ferme la réponse

        def out(d):
            self.wfile.write(json.dumps(d).encode() + b"\n")
            self.wfile.flush()
        out({"message": {"role": "assistant", "content": "Bon"}, "done": False})
        if "attends" in said:
            self.server.free.wait(20)
        if "coupe" in said:
            return None
        out({"message": {"role": "assistant", "content": "jour"}, "done": False})
        return out({"message": {"content": ""}, "done": True, "prompt_eval_count": 90, "eval_count": 10})


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass                                   # réponse coupée exprès par le chat


class DirectTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.srv = Server(("127.0.0.1", 0), Ollama)
        self.srv.seen, self.srv.free = [], threading.Event()
        threading.Thread(target=self.srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.srv.free.set)
        self.configure(f"http://127.0.0.1:{self.srv.server_port}")
        self.cwd = str(Path.home())

    def configure(self, url):
        de._probes.clear()
        path = providers.config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"direct": {"base_url": url}}))

    def session(self, **kw):
        col = Collector()
        options = ChatOptions(provider="direct", model=kw.pop("model", None))
        s = codex_engine.make_session(self.cwd, options=options, on_event=col, **kw)
        self.assertIsInstance(s, de.DirectSession)
        self.addCleanup(s.stop)
        return s, col

    def turn(self, s, col, *args, **kw):
        n = len(col.of(proto.TurnResult))
        self.assertTrue(s.send(*args, **kw))
        col.wait(lambda evs: sum(isinstance(e, proto.TurnResult) for e in evs) > n and s.state == "idle")
        return col.of(proto.TurnResult)[-1]

    def test_turn_then_context_is_kept(self):
        s, col = self.session()
        r = self.turn(s, col, "Salut", uuid="11111111-1111-4111-8111-111111111111")
        self.assertTrue(r.ok)
        self.assertEqual((r.usage["input"], r.usage["output"], r.usage["cost_usd"], r.context_window), (90, 10, 0.0, 1000))
        self.assertEqual([e.text for e in col.of(proto.TextDelta)], ["Bon", "jour"])
        self.assertEqual(col.of(proto.AssistantText)[0].text, "Bonjour")
        self.assertEqual(col.of(proto.AssistantText)[0].msg_id, col.of(proto.TextDelta)[0].msg_id)
        self.assertEqual(col.of(proto.Init)[0].model, "petit:4b")
        self.assertEqual(col.of(chat_engine.ContextUsage)[0].percentage, 10)
        self.turn(s, col, "Et toi ?")
        body = self.srv.seen[-1]
        self.assertEqual([m["content"] for m in body["messages"]][1:], ["Salut", "Bonjour", "Et toi ?"])
        self.assertIs(body["think"], False)
        self.assertNotIn("tools", body)
        lines = [json.loads(x) for x in dh.journal(s.session_id).read_text().splitlines()]
        self.assertEqual((lines[0]["type"], lines[1]["uuid"]), (dh.MARK, "11111111-1111-4111-8111-111111111111"))

    def test_listed_read_searched_renamed(self):
        s, col = self.session()
        self.turn(s, col, "Quelle heure ?")
        sid = s.session_id
        c = next(c for c in conversations.scan() if c.session_id == sid)
        self.assertEqual((c.origin, c.origin_label, c.title, c.cwd), ("direct", "IA locale", "Quelle heure ?", self.cwd))
        self.assertNotIn("claude", conversations.resume_command(c))
        self.assertNotIn("--resume", sessions.resume_argv(sid))
        self.assertEqual([(m.role, m.text) for m in preview.read_messages(dh.journal(sid))],
                         [("user", "Quelle heure ?"), ("assistant", "Bonjour")])
        self.assertEqual(conv_search.search_all("quelle heure")["results"][0]["session_id"], sid)
        conversations.rename(sid, "Ma discussion")
        self.turn(s, col, "Encore")            # le titre ne gêne pas la suite
        self.assertEqual(len(self.srv.seen[-1]["messages"]), 4)
        self.assertEqual(next(c for c in conversations.scan() if c.session_id == sid).title, "Ma discussion")

    def test_reopened_session_keeps_memory(self):
        s, col = self.session()
        self.turn(s, col, "Je m'appelle Ada")
        s2, col2 = self.session(session_id=s.session_id)
        self.turn(s2, col2, "Mon nom ?")
        self.assertEqual(self.srv.seen[-1]["messages"][1]["content"], "Je m'appelle Ada")

    def test_message_sent_during_answer_waits(self):
        s, col = self.session()
        s.send("attends")
        col.wait(col.count(proto.TextDelta))
        s.send("suite")
        self.srv.free.set()
        col.wait(lambda evs: sum(isinstance(e, proto.TurnResult) for e in evs) == 2 and s.state == "idle")
        self.assertEqual(self.srv.seen[-1]["messages"][-1]["content"], "suite")
        self.assertEqual(self.srv.seen[-1]["messages"][-2]["content"], "Bonjour")

    def test_interrupt_keeps_partial_answer(self):
        s, col = self.session()
        s.send("attends")
        col.wait(col.count(proto.TextDelta))
        self.assertTrue(s.interrupt())
        col.wait(lambda evs: any(isinstance(e, proto.TurnResult) for e in evs) and s.state == "idle")
        r = col.of(proto.TurnResult)[0]
        self.assertEqual((r.ok, r.interrupted, r.text), (False, True, ""))
        self.assertEqual(dh.messages(s.session_id)[-1], {"role": "assistant", "content": "Bon"})

    def test_errors_are_told(self):
        s, col = self.session(model="inconnu:7b")
        self.assertIn("not found", self.turn(s, col, "Salut").text)
        s, col = self.session()
        self.assertIn("avant la fin", self.turn(s, col, "coupe").text)
        s, col = self.session(model="texte:1b")
        self.assertIn("images", self.turn(s, col, "Regarde", images=[("image/png", b"x")]).text)
        self.configure("http://127.0.0.1:9")
        self.assertIn("ne répond pas", providers.key_problem(providers.get("direct")))
        s, col = self.session()
        self.assertIn("ne répond pas", self.turn(s, col, "Salut").text)
        self.assertEqual(dh.messages(s.session_id), [{"role": "user", "content": "Salut"}])

    def test_images_reach_the_model(self):
        s, col = self.session()
        self.assertTrue(self.turn(s, col, "Regarde", images=[("image/png", b"abc")]).ok)
        self.assertEqual(self.srv.seen[-1]["messages"][-1]["images"], ["YWJj"])

    def test_commands(self):
        s, col = self.session()
        self.assertFalse(s.send_if_idle("/compact"))
        self.assertTrue(s.send("/compact"))
        self.assertEqual(self.srv.seen, [])
        self.turn(s, col, "Un")
        old = s.session_id
        self.assertTrue(s.send("/clear"))
        self.turn(s, col, "Deux")
        self.assertNotEqual(s.session_id, old)
        self.assertEqual(len(self.srv.seen[-1]["messages"]), 2)

    def test_provider_listed_never_in_fallback(self):
        self.assertIsNone(providers.key_problem(providers.get("direct")))
        listed = {n: m for n, _l, m in providers.choices()}
        self.assertEqual([m for _l, m in listed["direct"]], ["petit:4b", "texte:1b"])
        self.assertNotIn("direct", limit_resume.default_chain())
        with self.assertRaises(ValueError):
            providers.claude_args("direct")
        self.assertEqual(de.ask(providers.get("direct")), (True, "ok"))

    def test_bridge_reopens_as_direct(self):
        from ccs_app.server import bridge_chat
        s, col = self.session()
        self.turn(s, col, "Salut")
        path = dh.journal(s.session_id)
        self.assertEqual(bridge_chat.transcript_of(self.cwd, s.session_id), str(path))
        self.assertEqual((dh.provider_of(path), providers.last_model(path)), ("direct", "petit:4b"))
        self.configure("http://127.0.0.1:9")         # Ollama arrêté : la conversation s'ouvre quand même
        self.assertEqual(bridge_chat._options({"provider": "direct"}).provider, "direct")
