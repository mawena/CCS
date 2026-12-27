"""Version du protocole du pont ; noms d'avant la 1.0.0 refusés."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import __version__
from ccs_app.server import bridge, protocol, rpc
from tests.helpers import make_home
from tests.test_server_bridge import KEY, ticket


class VersionTest(unittest.TestCase):
    def test_client_protocol(self):
        for value, n in ((None, 0), ("", 0), ("x", 0), ("-1", 0), ("1", 1), (2, 2)):
            self.assertEqual(protocol.client_protocol(value), n)


class SocketTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-proto-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME"):
            os.environ.pop(var, None)
        self.bridge = bridge.Bridge("alice", KEY, start_daemon=False, install_claude=False)
        self.bridge.add_handlers({"trash.restore": self._restore, "conversations.messages": self._messages})
        self.sock = Path(self.tmp) / "b.sock"
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)

    async def _restore(self, _conn, params):
        return {"got": params}

    async def client(self, **extra):
        c = rpc.RpcClient()
        await c.connect_unix(self.sock)
        self.addAsyncCleanup(c.close)
        t, h = ticket()
        return c, await c.call("hello", ticket=t, session_hash=h, **extra)

    async def test_hello_gives_the_protocol(self):
        _c, r = await self.client(protocol=1)
        self.assertEqual(r, {"user": "alice", "protocol": protocol.PROTOCOL, "version": __version__})

    async def test_names_from_before_1_0_are_refused(self):
        """Retirés en 3.0.0 : une erreur claire, avec ou sans version déclarée."""
        for extra in ({}, {"protocol": 1}):
            c, _r = await self.client(**extra)
            for old in ("conversation.restore", "machine.attach", "work.shell.run"):
                with self.assertRaises(rpc.RpcError) as e:
                    await c.call(old, tid="t1")
                self.assertEqual(e.exception.code, "introuvable")
            self.assertEqual(await c.call("trash.restore", trash_id="t2"), {"got": {"trash_id": "t2"}})
            self.assertEqual((await c.call("conversations.messages"))["messages"][0]["role"], "user")

    async def _messages(self, _conn, _params):
        return {"messages": [{"role": "user", "text": "a"}]}

    async def test_old_cache_is_removed(self):
        old = self.home / ".cache" / "ccs" / "distant-en-cours"
        (old / "x").mkdir(parents=True)
        bridge.remove_old_cache()
        self.assertFalse(old.exists())
        self.assertTrue(old.parent.is_dir())
        bridge.remove_old_cache()   # rien à faire la deuxième fois


if __name__ == "__main__":
    unittest.main()
