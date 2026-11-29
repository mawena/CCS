"""Aperçu des documents bureautiques (files.office) : conversion par un faux LibreOffice, cache,
délai maximal, chemin refusé, LibreOffice absent."""
import base64
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app.server import bridge, bridge_office, rpc
from tests.helpers import make_home

# Faux soffice : écrit « PDF de <nom> » dans --outdir/<nom>.pdf ; compte ses appels ; dort si demandé.
FAKE = """#!{python}
import pathlib, sys, time
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--outdir") + 1])
src = pathlib.Path(args[-1])
log = pathlib.Path({log!r})
log.write_text(log.read_text() + "x" if log.exists() else "x")
if "lent" in src.name:
    time.sleep(30)
if "casse" in src.name:
    sys.exit(1)
out.mkdir(parents=True, exist_ok=True)
(out / (src.stem + ".pdf")).write_bytes(b"%PDF-1.4 " + src.name.encode() * 2000)
"""


class OfficeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-office-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        self.project = self.home / "projet"
        self.project.mkdir(parents=True)
        self.log = Path(self.tmp) / "appels"
        self.fake = Path(self.tmp) / "soffice"
        self.fake.write_text(FAKE.format(python=sys.executable, log=str(self.log)))
        self.fake.chmod(0o755)
        for p in (mock.patch.object(bridge_office.tempfile, "gettempdir", return_value=self.tmp),
                  mock.patch.object(bridge_office, "_office", return_value=str(self.fake)),
                  mock.patch.object(bridge_office, "CHUNK", 5000)):
            p.start()
            self.addCleanup(p.stop)
        sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        bridge_office.OfficeApi(self.bridge)
        await self.bridge.start(sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.c = rpc.RpcClient()
        await self.c.connect_unix(sock)
        self.addAsyncCleanup(self.c.close)
        await self.c.call("hello")

    async def code(self, method, **params):
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call(method, **params)
        return cm.exception.code

    async def fetch(self, path):
        got, offset = b"", 0
        while True:
            r = await self.c.call("files.office", path=str(path), offset=offset)
            got += base64.b64decode(r["data"])
            offset = len(got)
            if r["done"]:
                return got, r["size"]

    async def test_converts_in_chunks_then_uses_cache(self):
        doc = self.project / "rapport.docx"
        doc.write_bytes(b"PK fake docx")
        data, size = await self.fetch(doc)
        self.assertTrue(data.startswith(b"%PDF-1.4 rapport.docx"))
        self.assertEqual(size, len(data))
        self.assertGreater(size, 5000)                     # plusieurs morceaux
        await self.fetch(doc)
        self.assertEqual(self.log.read_text(), "x")        # une seule conversion : le reste vient du cache
        cache = Path(self.tmp) / f"ccs-office-{os.getuid()}"
        self.assertEqual(cache.stat().st_mode & 0o777, 0o700)
        doc.write_bytes(b"PK autre contenu, plus long")     # document changé : nouvelle conversion
        await self.fetch(doc)
        self.assertEqual(self.log.read_text(), "xx")

    async def test_refused_and_invalid(self):
        (self.project / "notes.txt").write_text("x")
        self.assertEqual(await self.code("files.office", path="/etc/passwd"), "refuse")
        self.assertEqual(await self.code("files.office", path=str(self.project / "notes.txt")), "invalide")
        self.assertEqual(await self.code("files.office", path=str(self.project / "absent.xlsx")), "introuvable")
        (self.project / "a.odt").write_bytes(b"x")
        self.assertEqual(await self.code("files.office", path=str(self.project / "a.odt"), offset=-1), "invalide")
        with mock.patch.object(bridge_office, "MAX_INPUT", 0):
            self.assertEqual(await self.code("files.office", path=str(self.project / "a.odt")), "trop_gros")

    async def test_without_libreoffice(self):
        (self.project / "t.xlsx").write_bytes(b"x")
        with mock.patch.object(bridge_office, "_office", return_value=None):
            self.assertEqual(await self.code("files.office", path=str(self.project / "t.xlsx")), "indisponible")

    async def test_timeout_and_failure(self):
        (self.project / "lent.pptx").write_bytes(b"x")
        (self.project / "casse.pptx").write_bytes(b"x")
        with mock.patch.object(bridge_office, "TIMEOUT", 0.5):
            self.assertEqual(await self.code("files.office", path=str(self.project / "lent.pptx")), "delai")
        self.assertEqual(await self.code("files.office", path=str(self.project / "casse.pptx")), "echec")


if __name__ == "__main__":
    unittest.main()
