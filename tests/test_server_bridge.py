"""Pont par utilisateur : ticket obligatoire, comptes Claude, réglages, arrêt au repos."""

import asyncio
import json
import hashlib
import hmac
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import settings
from ccs_app.server import bridge, bridge_share, rpc, shares
from ccs_app.server.tokens import session_hash
from tests.helpers import make_home

KEY = b"k" * 32


def ticket(token="jeton-de-session"):
    h = session_hash(token)
    return hmac.new(KEY, h.encode(), hashlib.sha256).hexdigest(), h


class Clock:
    def __init__(self):
        self.t = 1_700_000_000.0

    def __call__(self):
        return self.t


class BridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-bridge-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME"):
            os.environ.pop(var, None)
        self.clock = Clock()
        self.sock = Path(self.tmp) / "b.sock"

    async def start(self, local=False):
        self.bridge = bridge.Bridge("alice", None if local else KEY, local=local, clock=self.clock,
                                    start_daemon=False, install_claude=False)
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)

    async def client(self, hello=True, **hello_params):
        c = rpc.RpcClient()
        await c.connect_unix(self.sock)
        self.addAsyncCleanup(c.close)
        if hello:
            t, h = ticket()
            await c.call("hello", **(hello_params or {"ticket": t, "session_hash": h}))
        return c

    async def test_hello_required(self):
        await self.start()
        c = await self.client(hello=False)
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("accounts.state")
        self.assertEqual(cm.exception.code, "refuse")

    async def test_bad_ticket_refused(self):
        await self.start()
        c = await self.client(hello=False)
        _t, h = ticket()
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("hello", ticket="0" * 64, session_hash=h)
        self.assertEqual(cm.exception.code, "refuse")
        with self.assertRaises(rpc.RpcError):
            await c.call("accounts.state")

    async def test_good_ticket(self):
        await self.start()
        c = await self.client()
        self.assertIn("profiles", await c.call("accounts.state"))

    async def test_local_mode_no_ticket(self):
        await self.start(local=True)
        self.assertEqual(oct(self.sock.stat().st_mode & 0o777), "0o600")
        c = await self.client(hello=False)
        await c.call("hello")
        self.assertIn("profiles", await c.call("accounts.state"))

    async def test_accounts_state_shape(self):
        await self.start()
        c = await self.client()
        st = await c.call("accounts.state")
        self.assertEqual(sorted(p["name"] for p in st["profiles"]), ["perso", "pro"])
        self.assertEqual(st["active"], "perso")
        self.assertIn("state", st)
        self.assertIsNone(st["pause"])
        self.assertEqual(st["user"], "alice")
        self.assertEqual(set(st["colors"]), {"perso", "pro"})
        self.assertEqual(st["home"], os.environ["HOME"])
        self.assertTrue(all(c.startswith("#") and len(c) == 7 for c in st["colors"].values()))

    async def test_switch_unknown_profile_refused(self):
        await self.start()
        c = await self.client()
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("accounts.switch", name="inconnu")
        self.assertEqual(cm.exception.code, "invalide")

    async def test_remove_account(self):
        from unittest import mock
        from types import SimpleNamespace
        await self.start()
        c = await self.client()
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("accounts.remove", name="inconnu")
        self.assertEqual(cm.exception.code, "invalide")
        refused = SimpleNamespace(returncode=1, stderr="ccs: 'perso' est le compte actif\n")
        with mock.patch("ccs_app.core.run_ccs", return_value=refused):
            with self.assertRaises(rpc.RpcError) as cm:
                await c.call("accounts.remove", name="perso")
        self.assertIn("compte actif", cm.exception.message)
        ok = SimpleNamespace(returncode=0, stderr="")
        with mock.patch("ccs_app.core.run_ccs", return_value=ok) as run, \
                mock.patch("subprocess.Popen") as popen:
            self.assertTrue((await c.call("accounts.remove", name="pro"))["ok"])
        run.assert_called_once_with(["remove", "pro"])
        self.assertIn("sync", popen.call_args[0][0])

    async def test_settings_set_validates(self):
        await self.start()
        c = await self.client()
        await c.call("settings.set", path="chat.idle_suspend_min", value=10)
        self.assertEqual(settings.load_settings()["chat"]["idle_suspend_min"], 10)
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("settings.set", path="chat.idle_suspend_min", value="beaucoup")
        self.assertEqual(cm.exception.code, "invalide")
        with self.assertRaises(rpc.RpcError):
            await c.call("settings.set", path="inexistant.cle", value=1)
        got = await c.call("settings.get")
        self.assertEqual(got["settings"]["chat"]["idle_suspend_min"], 10)

    async def test_pause_set(self):
        await self.start()
        c = await self.client()
        r = await c.call("pause.set", choice="1h")
        self.assertTrue(r["paused"])
        st = await c.call("accounts.state")
        self.assertIsNotNone(st["pause"])
        r = await c.call("pause.set", choice="off")
        self.assertFalse(r["paused"])

    async def test_idle_stop(self):
        await self.start()
        self.assertFalse(self.bridge.should_stop())
        self.clock.t += bridge.IDLE_STOP + 1
        self.assertTrue(self.bridge.should_stop())
        c = await self.client()
        self.assertFalse(self.bridge.should_stop())       # un client connecté
        await c.close()
        self.bridge.busy_checks.append(lambda: True)       # un chat en cours
        self.clock.t += bridge.IDLE_STOP + 1
        self.assertFalse(self.bridge.should_stop())



class EntryPointTest(unittest.TestCase):
    """`ccs bridge` (service ccs-bridge@ du VPS, ou --local) lance le pont complet : le 15/11, il
    n'avait que les comptes et les réglages (chat, fichiers et terminal : « Méthode inconnue »)."""

    METHODS = ("accounts.state", "settings.get", "chat.open", "chat.send", "projects.list", "files.list",
               "roadmap.read", "tasks.list", "analysis.report", "term.open", "term.input")

    def test_cmd_bridge_serves_every_module(self):
        from ccs_app import cli
        served = []

        async def fake_serve(self_, sock):
            served.append(self_)

        tmp = tempfile.mkdtemp(prefix="ccs-bridge-cli-")
        self.addCleanup(shutil.rmtree, tmp, True)
        args = mock.Mock(local=True, socket=os.path.join(tmp, "run", "bridge.sock"))
        with mock.patch.object(bridge.Bridge, "serve", fake_serve), \
                mock.patch.dict(os.environ, {"HOME": tmp}):
            self.assertEqual(cli.cmd_bridge(args), 0)
        names = set(served[0].handlers())
        for m in self.METHODS:
            self.assertIn(m, names)

    def test_build_attaches_every_hub(self):
        b = bridge.build("alice", KEY, start_daemon=False, install_claude=False)
        self.assertEqual(set(b.hubs), {"chat", "data", "term", "work", "admin", "git", "files", "machines",
                                  "root", "network", "jarvis", "pilot", "audio", "input", "market", "office", "export", "fallback", "share", "templates", "voice", "coffre", "search"})

    def test_build_passes_chat_options(self):
        b = bridge.build("alice", KEY, start_daemon=False, install_claude=False,
                         chat={"claude": "/faux/claude"})
        self.assertIn("term.open", b.handlers())
        hub = b._handlers["chat.open"].__self__
        self.assertEqual(hub.claude, "/faux/claude")


class Proc:
    def __init__(self):
        self.terminated = False

    def poll(self):
        return None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0


class PrepareTest(unittest.IsolatedAsyncioTestCase):
    def make(self, pid, installed=True):
        self.started = []
        self.installs = []

        def popen(argv, **kw):
            self.started.append(argv)
            self.proc = Proc()
            return self.proc
        installer = mock.Mock()
        installer.installed.return_value = installed
        installer.install.side_effect = lambda: (self.installs.append(1), (True, "ok"))[1]
        return bridge.Bridge("alice", KEY, popen=popen, daemon_pid=lambda: pid, installer=installer,
                             start_unit=lambda: False)

    async def test_bridge_starts_daemon_when_absent(self):
        b = self.make(None)
        await b.prepare()
        self.assertEqual(self.started[0][-1], "daemon")
        await b.stop()
        self.assertTrue(self.proc.terminated)

    async def test_bridge_leaves_running_daemon(self):
        b = self.make(4242)
        await b.prepare()
        self.assertEqual(self.started, [])
        await b.stop()

    async def test_installs_claude_when_missing_and_notifies(self):
        b = self.make(4242, installed=False)
        notices = []

        async def broadcast(event, data):
            notices.append((event, data["text"]))
        b.broadcast = broadcast
        await b.prepare()
        for _ in range(100):
            if len(notices) >= 2:
                break
            await asyncio.sleep(0.01)
        self.assertEqual(self.installs, [1])
        self.assertEqual([e for e, _ in notices], ["notice", "notice"])
        self.assertIn("Claude Code", notices[0][1])
        await b.stop()

    async def test_nothing_when_disabled(self):
        b = bridge.Bridge("alice", KEY, start_daemon=False, install_claude=False,
                          popen=lambda *a, **k: self.fail("lancé"), daemon_pid=lambda: None)
        await b.prepare()
        await b.stop()


class BroadcastTest(unittest.IsolatedAsyncioTestCase):
    """Une connexion relayée vers une autre machine ne reçoit pas les avis `root.*` de celle-ci
    (sinon le web montrait deux fois « a lancé en root »)."""

    class Conn:
        def __init__(self, **peer):
            self.peer = {"ok": True, **peer}
            self.got = []

        async def push(self, event, data):
            self.got.append(event)

    async def test_relayed_connection_skips_local_events(self):
        b = bridge.Bridge("alice", KEY, start_daemon=False, install_claude=False)
        here, relayed = self.Conn(), self.Conn(forward=object(), machine="pc")
        b.clients.update({here, relayed})
        for event in ("root.used", "notice", "audio"):
            await b.broadcast(event, {})
        self.assertEqual(here.got, ["root.used", "notice", "audio"])
        self.assertEqual(relayed.got, ["notice", "audio"])


def journal_line(kind, uuid, ts, content):
    return json.dumps({"type": kind, "timestamp": ts, "uuid": uuid, "sessionId": "sess-secrete-42",
                       "cwd": "/home/alice/projet-secret", "gitBranch": "branche-secrete",
                       "message": {"role": kind, "content": content}}) + "\n"


class ShareBridgeTest(BridgeTest):
    """Connexion de partage (phase 78) : ticket restreint à une conversation, seul
    `share.render` est ouvert."""
    for _name in [n for n in dir(BridgeTest) if n.startswith("test")]:
        locals()[_name] = None  # ne pas rejouer les tests hérités
    del _name

    async def asyncSetUp(self):
        await super().asyncSetUp()
        d = Path(os.environ["HOME"]) / ".claude" / "projects" / "-home-alice-projet-secret"
        d.mkdir(parents=True, exist_ok=True)
        self.journal = d / "abc.jsonl"
        self.journal.write_text(
            journal_line("user", "u1", "2026-12-01T10:00:00Z", [{"type": "text", "text": "Bonjour, aide-moi"}])
            + journal_line("assistant", "a1", "2026-12-01T10:01:00Z", [
                {"type": "text", "text": "Je regarde le dossier."},
                {"type": "tool_use", "id": "t1", "name": "Bash",
                 "input": {"command": "cat /etc/motdepasse-outil"}}])
            + journal_line("user", "u2", "2026-12-01T10:01:30Z", [
                {"type": "tool_result", "tool_use_id": "t1", "content": "resultat-outil-secret"}])
            + journal_line("assistant", "a2", "2026-12-01T10:02:00Z", [{"type": "text", "text": "Voilà la réponse."}]))

    async def start(self, local=False):
        self.bridge = bridge.Bridge("alice", KEY, clock=self.clock, start_daemon=False, install_claude=False)
        bridge_share.ShareApi(self.bridge, clock=self.clock)
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)

    def share_params(self, conversation=None, expires=None, h="empreinte-du-partage", key=KEY):
        conversation = str(self.journal) if conversation is None else conversation
        expires = int(self.clock.t) + 3600 if expires is None else expires
        t = hmac.new(key, shares.ticket_message(h, conversation, expires), hashlib.sha256).hexdigest()
        return {"share": {"hash": h, "conversation": conversation, "expires": expires}, "ticket": t}

    async def share_client(self, **kw):
        c = await self.client(hello=False)
        r = await c.call("hello", **self.share_params(**kw))
        self.assertEqual(r, {"user": "alice", "share": True})
        return c

    async def test_render_markdown_without_tools_or_cwd(self):
        await self.start()
        c = await self.share_client()
        r = await c.call("share.render")
        md = r["markdown"]
        self.assertIn("Bonjour, aide-moi", md)
        self.assertIn("Voilà la réponse.", md)
        for secret in ("motdepasse-outil", "resultat-outil-secret", "projet-secret", "branche-secrete",
                       "sess-secrete-42", "Bash"):
            self.assertNotIn(secret, md)
            self.assertNotIn(secret, r["title"])

    async def test_bad_tickets_refused(self):
        await self.start()
        good = self.share_params()
        other = str(self.journal.with_name("autre.jsonl"))
        cases = [
            dict(good, ticket="0" * 64),
            dict(good, share=dict(good["share"], conversation=other)),          # autre conversation
            dict(good, share=dict(good["share"], expires=good["share"]["expires"] + 3600)),  # prolongé
            self.share_params(key=b"z" * 32),                                     # autre clé
            self.share_params(expires=int(self.clock.t)),                         # déjà expiré
            dict(good, share=dict(good["share"], expires=True)),
            dict(good, share="pas un dict"),
            {"share": good["share"]},                                             # sans ticket
        ]
        for params in cases:
            c = await self.client(hello=False)
            with self.assertRaises(rpc.RpcError) as cm:
                await c.call("hello", **params)
            self.assertEqual(cm.exception.code, "refuse", params)
            with self.assertRaises(rpc.RpcError):
                await c.call("share.render")

    async def test_ticket_expires_during_connection(self):
        await self.start()
        c = await self.share_client()
        await c.call("share.render")
        self.clock.t += 3600
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("share.render")
        self.assertEqual(cm.exception.code, "refuse")

    async def test_render_refuses_path_outside_home(self):
        await self.start()
        c = await self.share_client(conversation="/etc/passwd")
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("share.render")
        self.assertEqual(cm.exception.code, "refuse")

    async def test_share_connection_cannot_call_guarded_over_socket(self):
        self.bridge = bridge.build("alice", KEY, clock=self.clock, start_daemon=False, install_claude=False)
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)
        for method, params in (("accounts.state", {}), ("projects.list", {}), ("files.read", {"path": str(self.journal)}),
                               ("share.check", {"conversation": str(self.journal)})):
            c = await self.share_client()
            with self.assertRaises(rpc.RpcError) as cm:
                await c.call(method, **params)
            self.assertEqual(cm.exception.code, "refuse", method)

    async def test_share_connection_cannot_call_any_guarded_method(self):
        """Toutes les méthodes du pont complet (build), sauf hello et share.render, refusent une
        connexion de partage avant d'appeler le moindre hub."""
        b = bridge.build("alice", KEY, clock=self.clock, start_daemon=False, install_claude=False)
        handlers = b.handlers()
        for m in ("projects.list", "conversations.messages", "conversations.export", "share.check", "files.read"):
            self.assertIn(m, handlers)
        self.assertTrue(any(n.startswith("files.") for n in handlers))
        self.assertEqual(set(b._share_handlers), {"share.render"})
        for name, fn in handlers.items():
            if name in ("hello", "share.render"):
                continue
            conn = mock.Mock()
            conn.peer = {"share": {"conversation": str(self.journal), "expires": int(self.clock.t) + 3600}}
            with self.assertRaises(rpc.RpcError, msg=name) as cm:
                await fn(conn, {})
            self.assertEqual(cm.exception.code, "refuse", name)
        await asyncio.sleep(0.06)            # laisse partir les fermetures programmées

    async def test_normal_connection_cannot_render(self):
        await self.start()
        c = await self.client()                          # hello normal (session)
        self.assertIn("profiles", await c.call("accounts.state"))
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("share.render")
        self.assertEqual(cm.exception.code, "refuse")
        c2 = await self.client(hello=False)              # sans hello du tout
        with self.assertRaises(rpc.RpcError) as cm:
            await c2.call("share.render")
        self.assertEqual(cm.exception.code, "refuse")

    async def test_share_check_on_normal_connection(self):
        await self.start()
        c = await self.client()
        r = await c.call("share.check", conversation=str(self.journal))
        self.assertEqual(r["conversation"], str(self.journal))
        with self.assertRaises(rpc.RpcError):
            await c.call("share.check", conversation="/etc/passwd")

    async def test_local_bridge_refuses_share_hello(self):
        self.bridge = bridge.Bridge("alice", None, local=True, clock=self.clock, start_daemon=False,
                                    install_claude=False)
        bridge_share.ShareApi(self.bridge, clock=self.clock)
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)
        c = await self.client(hello=False)
        with self.assertRaises(rpc.RpcError) as cm:
            await c.call("hello", **self.share_params())
        self.assertEqual(cm.exception.code, "refuse")


if __name__ == "__main__":
    unittest.main()
