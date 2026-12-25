"""Pont : recherche globale et journal, ici et relayés vers une autre machine (faux liens)."""

import asyncio
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import action_log
from ccs_app.server import bridge_machines, bridge_search, rpc


class FakeBridge:
    def __init__(self):
        self._handlers, self.close_hooks, self.busy_checks = {}, [], []

    def add_handlers(self, handlers):
        self._handlers.update(handlers)


class Link:
    def __init__(self, call):
        self.client = type("C", (), {"call": staticmethod(call)})()
        self.closed = False

    async def close(self):
        self.closed = True


class SearchBridgeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="ccs-bsearch-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home), "XDG_STATE_HOME": str(self.home / "s"),
                                             "XDG_DATA_HOME": str(self.home / "d"),
                                             "XDG_CACHE_HOME": str(self.home / "c"),
                                             "CLAUDE_CONFIG_DIR": str(self.home / ".claude")})
        patch.start()
        self.addCleanup(patch.stop)
        self.bridge = FakeBridge()
        bridge_search.SearchApi(self.bridge)
        self.api = bridge_machines.MachinesApi(self.bridge)

    def remote(self, call):
        link = Link(call)

        async def connect(mid, timeout=None):
            return None, link, {"protocol": 1}
        self.api.connect = connect
        return link

    async def test_local_and_bounds(self):
        r = await self.api.search(None, {"query": "a", "machine": ""})
        self.assertEqual((r["conversations"], r["files"], r["tasks"]), ([], [], []))
        r = await self.api.search(None, {"query": "zorglub"})
        self.assertEqual(sorted(r["partial"]), ["conversations", "files", "tasks"])
        with self.assertRaises(rpc.RpcError):
            await self.api.search(None, {"query": "x" * 201})
        with self.assertRaises(rpc.RpcError):
            await self.api.search(None, {"query": "ok", "machine": "-oProxyCommand=x"})

    async def test_journal(self):
        action_log.record("root", "résultat", "réussie", command="ls")
        r = await self.api.journal(None, {"type": "root"})
        self.assertEqual(r["entries"][0]["command"], "ls")
        self.assertIn("coffre", r["types"])
        with self.assertRaises(rpc.RpcError):
            await self.api.journal(None, {"type": "autre"})

    async def test_relay_and_old_remote(self):
        async def call(method, **p):
            if method.startswith("search."):
                raise rpc.RpcError("introuvable", "Méthode inconnue : search.local")
            return {"results": [{"session_id": "a"}], "partial": True}
        link = self.remote(call)
        r = await self.api.search(None, {"query": "mot", "machine": "pc"})
        self.assertEqual((r["old"], r["conversations"]), (True, [{"session_id": "a"}]))
        self.assertTrue(link.closed)
        with self.assertRaises(rpc.RpcError) as e:
            await self.api.search_task(None, {"machine": "pc", "kind": "job", "id": "x"})
        self.assertIn("mettre à jour", e.exception.message)

    async def test_slow_machine_is_cut_and_closed(self):
        async def call(method, **p):
            await asyncio.sleep(30)
        link = self.remote(call)
        with mock.patch.object(bridge_machines, "ASK_TIMEOUT", 0.05):
            with self.assertRaises(rpc.RpcError) as e:
                await self.api.search(None, {"query": "mot", "machine": "pc"})
        self.assertEqual(e.exception.code, "delai")
        self.assertTrue(link.closed)


if __name__ == "__main__":
    unittest.main()
