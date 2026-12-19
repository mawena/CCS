"""Voix ElevenLabs du pont (`voice.status`, `voice.speak`) : HTTP simulé, sans réseau."""
import base64
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from ccs_app.server import bridge, bridge_voice, rpc
from tests.helpers import make_home

MP3 = b"ID3" + bytes(range(256)) * 2


class VoiceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-voix-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "CCS_EDGE": "0"})
        env.start()
        self.addCleanup(env.stop)
        for k in ("CCS_ELEVENLABS_KEY", "CCS_ELEVENLABS_VOICE", "XDG_CONFIG_HOME"):
            os.environ.pop(k, None)
        self.calls = []
        self.left = 40000
        self.fail = None
        for p in (mock.patch.object(bridge_voice.tempfile, "gettempdir", return_value=self.tmp),
                  mock.patch.object(bridge_voice, "_http", side_effect=self.http),
                  mock.patch.object(bridge_voice, "CHUNK", 100)):
            p.start()
            self.addCleanup(p.stop)
        sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        self.api = bridge_voice.VoiceApi(self.bridge)
        await self.bridge.start(sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.c = rpc.RpcClient()
        await self.c.connect_unix(sock)
        self.addAsyncCleanup(self.c.close)
        await self.c.call("hello")

    def http(self, method, url, key, body=None):
        self.calls.append((method, url, key, body))
        if self.fail:
            raise self.fail
        if method == "GET":
            return json.dumps({"character_limit": 40000, "character_count": 40000 - self.left}).encode()
        return MP3

    def set_key(self, key="sk-secret"):
        d = self.home / ".config" / "elevenlabs"
        d.mkdir(parents=True, exist_ok=True)
        (d / "cle").write_text(key + "\n")

    async def code(self, **params):
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("voice.speak", **params)
        return cm.exception.code

    async def fetch(self, text):
        got = b""
        while True:
            r = await self.c.call("voice.speak", text=text, offset=len(got))
            self.assertEqual(r["mime"], "audio/mpeg")
            got += base64.b64decode(r["data"])
            if r["done"]:
                self.assertEqual(r["size"], len(got))
                return got

    async def test_sans_cle(self):
        self.assertEqual(await self.c.call("voice.status"), {"available": False, "remaining": None, "enough": False})
        self.assertEqual(await self.code(text="Bonjour"), "indisponible")
        self.assertEqual(self.calls, [])

    async def test_status(self):
        self.set_key()
        self.assertEqual(await self.c.call("voice.status"), {"available": True, "remaining": 40000, "enough": True})
        self.left = 4000
        self.api._remaining = None
        self.assertEqual(await self.c.call("voice.status"), {"available": True, "remaining": 4000, "enough": False})

    async def test_lecture_par_morceaux_et_cache(self):
        self.set_key()
        self.assertEqual(await self.fetch("Bonjour Charles"), MP3)
        posts = [c for c in self.calls if c[0] == "POST"]
        self.assertEqual(len(posts), 1)
        _, url, key, body = posts[0]
        self.assertIn(f"/text-to-speech/{bridge_voice.DEFAULT_VOICE}", url)
        self.assertEqual(key, "sk-secret")
        self.assertEqual(body["model_id"], "eleven_flash_v2_5")
        self.assertEqual(body["text"], "Bonjour Charles")
        # relu depuis le cache : pas de nouvel appel payant
        self.assertEqual(await self.fetch("Bonjour Charles"), MP3)
        self.assertEqual(len([c for c in self.calls if c[0] == "POST"]), 1)
        cache = Path(self.tmp) / f"ccs-voix-{os.getuid()}"
        self.assertEqual(cache.stat().st_mode & 0o777, 0o700)
        self.assertFalse(list(cache.glob("*.part")))

    async def test_quota_bas(self):
        self.set_key()
        self.left = 5100
        self.assertEqual(await self.code(text="x" * 400), "quota")   # 5100 - 200 < 5000
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    async def test_hors_ligne(self):
        self.set_key()
        self.fail = urllib.error.URLError("pas de réseau")
        self.assertEqual(await self.code(text="Bonjour"), "echec")
        st = await self.c.call("voice.status")
        self.assertFalse(st["available"])
        self.assertFalse(st["enough"])

    async def test_erreur_http_quota(self):
        self.set_key()
        await self.c.call("voice.status")
        self.fail = urllib.error.HTTPError("u", 429, "trop", {}, io.BytesIO())
        self.assertEqual(await self.code(text="Bonjour"), "quota")

    async def test_variables_d_environnement(self):
        with mock.patch.dict(os.environ, {"CCS_ELEVENLABS_KEY": "sk-env", "CCS_ELEVENLABS_VOICE": "voixX"}):
            await self.fetch("Salut")
        post = [c for c in self.calls if c[0] == "POST"][0]
        self.assertEqual(post[2], "sk-env")
        self.assertIn("/text-to-speech/voixX", post[1])

    async def test_parametres_invalides(self):
        self.set_key()
        self.assertEqual(await self.code(text="  "), "bad_request")
        self.assertEqual(await self.code(text="a", offset=-1), "bad_request")

    async def test_texte_tronque(self):
        self.set_key()
        await self.fetch("y" * 6000)
        post = [c for c in self.calls if c[0] == "POST"][0]
        self.assertEqual(len(post[3]["text"]), bridge_voice.MAX_TEXT)


class PontCompletTest(unittest.TestCase):
    def test_hub_enregistre(self):
        src = (Path(bridge.__file__)).read_text()
        self.assertIn('b.hubs["voice"] = bridge_voice.VoiceApi(b)', src)


if __name__ == "__main__":
    unittest.main()


class EdgeVoiceTest(unittest.IsolatedAsyncioTestCase):
    """Voix neuronale gratuite : edge-tts simulé."""

    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-edge-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"HOME": self.tmp, "XDG_CONFIG_HOME": self.tmp + "/c", "CCS_EDGE": "1"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CCS_ELEVENLABS_KEY", None)
        self.api = bridge_voice.VoiceApi(mock.Mock())

    def fake_edge(self, ok=True):
        class Comm:
            def __init__(self, text, voice):
                self.text = text

            async def save(self, path):
                if not ok:
                    raise OSError("hors ligne")
                Path(path).write_bytes(MP3)
        return mock.patch.object(bridge_voice, "_edge", return_value=mock.Mock(Communicate=Comm))

    async def test_edge_sans_cle(self):
        with self.fake_edge():
            st = await self.api.status(None, {})
            r = await self.api.speak(None, {"text": "Essai edge unique"})
        self.assertTrue(st["enough"])
        self.assertEqual(base64.b64decode(r["data"]), MP3)

    async def test_edge_en_panne_sans_cle(self):
        with self.fake_edge(ok=False), self.assertRaises(rpc.RpcError) as cm:
            await self.api.speak(None, {"text": "Panne de voix neuronale"})
        self.assertEqual(cm.exception.code, "echec")
