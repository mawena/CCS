"""Pont : chaîne de secours quand Claude est plein (`fallback.*`, phase 73)."""

import os
import shutil
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import free_quota, limit_resume, providers, settings
from ccs_app.server import bridge, bridge_fallback, rpc
from tests.helpers import make_home


class FallbackBridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-bfallback-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME"):
            os.environ.pop(var, None)
        sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        bridge_fallback.FallbackApi(self.bridge)
        await self.bridge.start(sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.c = rpc.RpcClient()
        await self.c.connect_unix(sock)
        self.addAsyncCleanup(self.c.close)
        await self.c.call("hello")

    async def test_state_default_chain_without_keys(self):
        st = await self.c.call("fallback.state")
        self.assertTrue(st["enabled"])
        self.assertEqual([x["link"] for x in st["chain"]], list(limit_resume.default_chain()))
        self.assertEqual(st["recommended"], list(limit_resume.default_chain()))
        self.assertEqual({x["state"] for x in st["chain"]}, {"sans_cle"})
        first = st["chain"][0]
        self.assertEqual(set(first), {"link", "name", "label", "free", "state", "until", "key_url"})
        self.assertEqual(first["name"], "codex")            # abonnement ChatGPT d'abord
        self.assertFalse(first["free"])
        self.assertTrue(st["chain"][1]["free"])
        self.assertFalse(st["chain"][-1]["free"])
        names = [c["name"] for c in st["choices"]]
        self.assertIn("api", names)
        self.assertIn("deepseek", names)
        self.assertTrue(st["choices"][0]["free"])          # gratuits d'abord
        self.assertEqual(set(st["choices"][0]), {"name", "label", "free", "key_url"})

    async def test_set_saves_and_validates(self):
        st = await self.c.call("fallback.set", chain=[" Groq ", "api"])
        self.assertEqual([x["link"] for x in st["chain"]], ["groq", "api"])
        self.assertEqual(settings.load_settings()["limit_resume"]["fallback_chain"], ["groq", "api"])
        self.assertTrue(settings.load_settings()["limit_resume"]["enabled"])   # le reste est gardé
        for bad in (["groq", "groq"], ["inconnu"], [3], "groq"):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.c.call("fallback.set", chain=bad)
            self.assertEqual(cm.exception.code, "invalide")
        st = await self.c.call("fallback.set", chain=[])
        self.assertEqual((st["enabled"], st["chain"]), (False, []))
        self.assertEqual(settings.load_settings()["limit_resume"]["fallback_chain"], [])
        st = await self.c.call("fallback.reset")
        self.assertEqual([x["link"] for x in st["chain"]], list(limit_resume.default_chain()))
        self.assertNotIn("fallback_chain", settings.load_settings()["limit_resume"])

    async def test_key_then_exhausted_then_clear(self):
        st = await self.c.call("fallback.key", name="groq", key="gsk-essai")
        groq = next(x for x in st["chain"] if x["link"] == "groq")
        self.assertEqual(groq["state"], "pret")
        key = Path(providers.load()["groq"].key_path())
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
        until = time.time() + 3600
        free_quota.mark("groq", until)
        st = await self.c.call("fallback.state")
        groq = next(x for x in st["chain"] if x["link"] == "groq")
        self.assertEqual(groq["state"], "epuise")
        self.assertAlmostEqual(groq["until"], until, delta=1)
        st = await self.c.call("fallback.clear", name="groq")
        groq = next(x for x in st["chain"] if x["link"] == "groq")
        self.assertEqual((groq["state"], groq["until"]), ("pret", None))

    async def test_key_refuses_paid_or_empty(self):
        for params in ({"name": "deepseek", "key": "x"}, {"name": "groq", "key": "  "},
                       {"name": "inconnu", "key": "x"}, {"key": "x"}):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.c.call("fallback.key", **params)
            self.assertEqual(cm.exception.code, "invalide")
        with self.assertRaises(rpc.RpcError):
            await self.c.call("fallback.clear", name="inconnu")


if __name__ == "__main__":
    unittest.main()
