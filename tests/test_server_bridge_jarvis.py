"""Pont ↔ service de Jarvis : relais par la socket Unix, annonces aux appareils."""

import base64
import os
import shutil
import tempfile
import unittest
from unittest import mock

from aiohttp import web

from ccs_app import settings
from ccs_app.server import bridge, rpc


class Conn:
    def __init__(self, ok=True):
        self.peer, self.closed, self.pushed = {"ok": ok}, False, []

    async def push(self, name, data):
        self.pushed.append((name, data))


class JarvisTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-jarvis-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "j.sock")
        self.recus = []

        async def outil(request):
            self.recus.append((request.headers.get("X-Jarvis"), await request.json()))
            return web.json_response({"reponse": {"ok": True}})

        async def session(_request):
            return web.json_response({"erreur": "Gemini injoignable."}, status=502)

        async def messages(request):
            self.recus.append((request.headers.get("X-Jarvis"), await request.json()))
            return web.json_response({})
        app = web.Application()
        app.router.add_post("/api/outil", outil)
        for chemin in ("messages", "contexte", "echange"):
            app.router.add_post(f"/api/{chemin}", messages)
        app.router.add_post("/api/session", session)

        async def voix(request):
            if request.match_info["nom"] != "charon":
                raise web.HTTPNotFound()
            return web.Response(body=b"ID3extrait", content_type="audio/mpeg")
        app.router.add_get("/voix/{nom}.mp3", voix)
        for chemin in ("sessions", "comptes/ajouter", "messages/etat"):
            app.router.add_post(f"/api/{chemin}", messages)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.addAsyncCleanup(self.runner.cleanup)
        await web.UnixSite(self.runner, self.path).start()
        cfg = {"jarvis": {"url": "https://jarvis.example", "socket": self.path}}
        p = mock.patch.object(settings, "load_settings", return_value=cfg)
        p.start()
        self.addCleanup(p.stop)
        self.bridge = bridge.Bridge("bob", None, local=True, start_daemon=False, install_claude=False)
        from ccs_app.server.bridge_jarvis import JarvisApi
        JarvisApi(self.bridge)

    async def call(self, method, **params):
        return await self.bridge.handlers()[method](Conn(), params)

    async def test_live_relays_to_the_service(self):
        r = await self.call("jarvis.live", chemin="outil", corps={"nom": "etat_du_reseau"})
        self.assertEqual(r, {"reponse": {"ok": True}})
        self.assertEqual(self.recus, [("1", {"nom": "etat_du_reseau"})])

    async def test_conversation_memory_is_relayed(self):
        for chemin in ("contexte", "echange"):
            await self.call("jarvis.live", chemin=chemin, corps={})
        self.assertEqual(len(self.recus), 2)

    async def test_phone_messages_are_relayed(self):
        self.assertEqual(await self.call("jarvis.live", chemin="messages", corps={"lus": ["a"]}), {})
        self.assertEqual(self.recus, [("1", {"lus": ["a"]})])

    async def test_native_panels_are_relayed(self):
        for chemin in ("sessions", "comptes/ajouter", "messages/etat"):
            self.assertEqual(await self.call("jarvis.live", chemin=chemin, corps={"v": -1}), {})
        self.assertEqual(len(self.recus), 3)

    async def test_voice_sample(self):
        r = await self.call("jarvis.extrait", nom="Charon")
        self.assertEqual((base64.b64decode(r["data"]), r["mime"]), (b"ID3extrait", "audio/mpeg"))
        for nom, code in (("Inconnue", "introuvable"), ("../secret", "invalide"), ("a\r\nb", "invalide"),
                          ("", "invalide"), (None, "invalide")):
            with self.assertRaises(rpc.RpcError) as e:
                await self.call("jarvis.extrait", nom=nom)
            self.assertEqual(e.exception.code, code)
        await self.runner.cleanup()
        with self.assertRaises(rpc.RpcError) as e:
            await self.call("jarvis.extrait", nom="Charon")
        self.assertEqual(e.exception.code, "indisponible")

    async def test_errors_are_readable(self):
        for params in ({"chemin": "../secret"}, {"chemin": "outil", "corps": "x"}, {}):
            with self.assertRaises(rpc.RpcError) as e:
                await self.call("jarvis.live", **params)
            self.assertEqual(e.exception.code, "invalide")
        with self.assertRaises(rpc.RpcError) as e:
            await self.call("jarvis.live", chemin="session")
        self.assertEqual(e.exception.message, "Gemini injoignable.")
        await self.runner.cleanup()
        with self.assertRaises(rpc.RpcError) as e:
            await self.call("jarvis.live", chemin="outil")
        self.assertIn("injoignable", e.exception.message)

    async def test_announce_reaches_identified_devices_only(self):
        bon, inconnu = Conn(), Conn(ok=False)
        self.bridge.clients.update((bon, inconnu))
        await self.call("jarvis.announce", id="a-1", titre="Rappel", texte="x" * 5000)
        self.assertEqual(bon.pushed[0][0], "jarvis.annonce")
        self.assertEqual(len(bon.pushed[0][1]["texte"]), 2000)
        self.assertEqual(inconnu.pushed, [])
        with self.assertRaises(rpc.RpcError):
            await self.call("jarvis.announce", id=1)
        self.assertTrue(self.bridge.reaches_relayed("jarvis.annonce"))

    async def test_page_address(self):
        self.assertEqual((await self.call("jarvis.page"))["url"], "https://jarvis.example")


class SettingsTest(unittest.TestCase):
    def test_validation(self):
        for path, good, bad in (("jarvis.url", "https://j.example/x", "http://j.example"),
                                ("jarvis.socket", "/run/jarvis/jarvis.sock", "jarvis.sock")):
            self.assertTrue(settings._valid(path, good, good))
            self.assertFalse(settings._valid(path, bad, good))


if __name__ == "__main__":
    unittest.main()
