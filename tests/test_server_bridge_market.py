"""Market dans le pont (`bridge_market`) : `market.workspace` prépare le dossier du chat Market et
renvoie son chemin, où la feuille « Nouvelle session » ouvre un chat."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app.server import bridge, bridge_chat, bridge_market, rpc
from tests.helpers import make_home

FAKE = str(Path(__file__).resolve().parent / "fake_claude.py")


class MarketBridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-bmarket-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(home), "XDG_DATA_HOME": str(home / ".local" / "share"),
                                           "XDG_CONFIG_HOME": str(home / ".config")})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME"):
            os.environ.pop(var, None)
        self.home = home
        self.sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        self.hub = bridge_chat.ChatHub(self.bridge, claude=FAKE, environ={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        self.api = bridge_market.MarketApi(self.bridge)
        await self.bridge.start(self.sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.addAsyncCleanup(self.hub.close_all)

    async def client(self):
        c = rpc.RpcClient()
        c.on_event = lambda name, data: None
        await c.connect_unix(self.sock)
        self.addAsyncCleanup(c.close)
        await c.call("hello")
        return c

    async def test_workspace(self):
        c = await self.client()
        r = await c.call("market.workspace")
        ws = self.home / ".local" / "share" / "ccs" / "market"
        self.assertEqual(r["cwd"], str(ws))
        self.assertTrue((ws / "CLAUDE.md").is_file())
        self.assertTrue((ws / ".claude" / "settings.json").is_file())

    async def test_new_session_in_workspace(self):
        c = await self.client()
        cwd = (await c.call("market.workspace"))["cwd"]
        r = await c.call("chat.open", cwd=cwd)          # la feuille « Nouvelle session » ouvre un chat ordinaire
        self.assertEqual(r["cwd"], cwd)

    async def test_alerts_and_search(self):
        from ccs_app import market, market_watch
        c = await self.client()
        cards = [market.Card(id="1", url="https://a.test/1", price=250000, title="MacBook M1", site="Assivito")]
        with mock.patch.object(market_watch.sites, "search_all", lambda keys, *_a: (list(cards), {})):
            a = await c.call("market.alert_add", query="macbook", any=["m1"], sites=["assivito"], max=300000)
            self.assertEqual((len(a["hits"]), a["known"]), (1, 1))
            r = await c.call("market.search", query="macbook", sites=["assivito"])
            self.assertEqual([i["price"] for i in r["items"]], [250000])
        a = await c.call("market.alert_set", id=a["id"], active=False)
        self.assertFalse(a["active"])
        await c.call("market.alert_remove", id=a["id"])
        self.assertEqual((await c.call("market.alerts"))["alerts"], [])
        for method, params in (("market.alert_remove", {"id": "x"}), ("market.search", {"query": ""}),
                               ("market.alert_add", {"query": "x", "sites": ["coinafrique"]})):
            with self.assertRaises(rpc.RpcError):
                await c.call(method, **params)

    async def test_watch_runs_once_at_a_time_and_survives_errors(self):
        import threading
        gate, calls = threading.Event(), []

        def tick():
            calls.append(1)
            gate.wait(5)
            raise ValueError("panne")
        self.api._tick = tick
        await self.api.watch_pass()
        await self.api.watch_pass()
        self.assertTrue(self.api.watching())
        gate.set()
        await self.api._watch
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.api.watching())


if __name__ == "__main__":
    unittest.main()
