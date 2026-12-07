"""Export d'une conversation (conversations.export) : Markdown, PDF par un faux LibreOffice,
PDF texte minimal sans LibreOffice, morceaux, cache, erreurs ; conversion Markdown → HTML."""
import base64
import json
import os
import shutil
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from ccs_app import conv_export
from ccs_app.server import bridge, bridge_export, rpc
from tests.helpers import make_home

# Faux soffice : écrit un PDF qui reprend le HTML reçu ; compte ses appels ; échoue si demandé.
FAKE = """#!{python}
import pathlib, sys
args = sys.argv[1:]
out = pathlib.Path(args[args.index("--outdir") + 1])
src = pathlib.Path(args[-1])
log = pathlib.Path({log!r})
log.write_text(log.read_text() + "x" if log.exists() else "x")
if log.with_name("casse").exists():
    sys.exit(1)
out.mkdir(parents=True, exist_ok=True)
(out / (src.stem + ".pdf")).write_bytes(b"%PDF-1.4 " + src.read_bytes())
"""


def entry(kind, uuid, ts, text):
    return json.dumps({"type": kind, "timestamp": ts, "uuid": uuid, "sessionId": "abc", "cwd": "/p",
                       "message": {"role": kind, "content": [{"type": "text", "text": text}]}},
                      separators=(",", ":")) + "\n"


def pdf_text(data):
    """Texte des flux compressés d'un PDF produit par `minimal_pdf`."""
    out = b""
    for part in data.split(b">>\nstream\n")[1:]:
        out += zlib.decompress(part.split(b"\nendstream")[0])
    return out.decode("cp1252")


class ExportTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-export-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        self.journal = d / "abc.jsonl"
        self.journal.write_text(entry("user", "u1", "2026-12-01T10:00:00Z", "Bonjour, écris **un** test")
                                + entry("assistant", "a1", "2026-12-01T10:01:00Z",
                                        "Voici :\n\n```python\nprint('<b>')\n```\n\n- un\n- deux"))
        self.log = Path(self.tmp) / "appels"
        self.fake = Path(self.tmp) / "soffice"
        self.fake.write_text(FAKE.format(python=sys.executable, log=str(self.log)))
        self.fake.chmod(0o755)
        for p in (mock.patch.object(bridge_export.tempfile, "gettempdir", return_value=self.tmp),
                  mock.patch.object(bridge_export, "_office", return_value=str(self.fake)),
                  mock.patch.object(bridge_export, "CHUNK", 100)):
            p.start()
            self.addCleanup(p.stop)
        sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        bridge_export.ExportApi(self.bridge)
        await self.bridge.start(sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.c = rpc.RpcClient()
        await self.c.connect_unix(sock)
        self.addAsyncCleanup(self.c.close)
        await self.c.call("hello")

    async def code(self, **params):
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("conversations.export", **params)
        return cm.exception.code

    async def fetch(self, fmt):
        got, offset = b"", 0
        while True:
            r = await self.c.call("conversations.export", path=str(self.journal), format=fmt, offset=offset)
            got += base64.b64decode(r["data"])
            offset = len(got)
            if r["done"]:
                self.assertEqual(r["size"], len(got))
                return got, r

    async def test_markdown(self):
        data, r = await self.fetch("md")
        self.assertEqual(r["mime"], "text/markdown")
        self.assertTrue(r["name"].endswith(".md"))
        text = data.decode("utf-8")
        self.assertIn("Bonjour, écris **un** test", text)
        self.assertIn("print('<b>')", text)
        self.assertGreater(len(data), 100)                  # plusieurs morceaux
        self.assertFalse(self.log.exists())                 # pas de LibreOffice pour le Markdown

    async def test_pdf_by_libreoffice_then_cache(self):
        data, r = await self.fetch("pdf")
        self.assertEqual(r["mime"], "application/pdf")
        self.assertTrue(r["name"].endswith(".pdf"))
        self.assertTrue(data.startswith(b"%PDF-1.4 <!DOCTYPE html>"))
        self.assertIn("<b>un</b>".encode(), data)
        self.assertIn("&lt;b&gt;".encode(), data)          # le code du journal est échappé
        await self.fetch("pdf")
        self.assertEqual(self.log.read_text(), "x")         # une seule conversion
        cache = Path(self.tmp) / f"ccs-export-{os.getuid()}"
        self.assertEqual(cache.stat().st_mode & 0o777, 0o700)
        with open(self.journal, "a") as f:                  # conversation qui avance : nouvel export
            f.write(entry("user", "u2", "2026-12-01T10:02:00Z", "Merci"))
        data, _ = await self.fetch("pdf")
        self.assertEqual(self.log.read_text(), "xx")
        self.assertIn(b"Merci", data)

    async def test_pdf_without_libreoffice_or_when_it_fails(self):
        with mock.patch.object(bridge_export, "_office", return_value=None):
            data, _ = await self.fetch("pdf")
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        self.assertIn("Bonjour, écris **un** test", pdf_text(data))
        Path(self.tmp, "casse").touch()                      # LibreOffice en échec : PDF texte aussi
        with open(self.journal, "a") as f:
            f.write(entry("user", "u2", "2026-12-01T10:02:00Z", "Encore"))
        data, _ = await self.fetch("pdf")
        self.assertIn("Encore", pdf_text(data))

    async def test_errors(self):
        self.assertEqual(await self.code(path="/etc/passwd"), "refuse")
        self.assertEqual(await self.code(path=str(self.journal), format="docx"), "invalide")
        self.assertEqual(await self.code(path=str(self.journal), offset=-1), "invalide")
        notes = self.home / "notes.txt"
        notes.write_text("x")
        self.assertEqual(await self.code(path=str(notes)), "invalide")
        self.assertEqual(await self.code(path=str(self.journal.with_name("absent.jsonl"))), "introuvable")
        with mock.patch.object(bridge_export, "MAX_PDF_SOURCE", 10):
            self.assertEqual(await self.code(path=str(self.journal), format="pdf"), "trop_gros")
        with mock.patch.object(bridge_export, "MAX_MARKDOWN", 10):
            self.assertEqual(await self.code(path=str(self.journal), format="md"), "trop_gros")


class ConvertTest(unittest.TestCase):
    def test_markdown_to_html(self):
        page = conv_export.markdown_to_html(
            "# Titre <x>\n\nUn **gras**, un *it*, du `<code>` et [lien](https://a.b/c).\n\n"
            "> *note*\n\n---\n\n1. a\n2. b\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```\n<script>\n```\n")
        for bit in ("<h1>Titre &lt;x&gt;</h1>", "<b>gras</b>", "<i>it</i>", "<code>&lt;code&gt;</code>",
                    '<a href="https://a.b/c">lien</a>', "<blockquote><p><i>note</i></p></blockquote>",
                    "<hr>", "<ol><li>a</li><li>b</li></ol>", "<th>A</th>", "<td>2</td>",
                    "<pre>&lt;script&gt;</pre>"):
            self.assertIn(bit, page)
        self.assertNotIn("<script>", page)

    def test_minimal_pdf_pages_and_wrap(self):
        data = conv_export.minimal_pdf("\n".join(f"ligne {k} " + "mot " * 40 for k in range(150)), "T (x)")
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertGreater(data.count(b"/Type /Page "), 2)
        text = pdf_text(data)
        self.assertIn("ligne 149", text)
        self.assertIn(b"/Title (T \\(x\\))", data)


if __name__ == "__main__":
    unittest.main()
