"""Version web, visionneuse (viewer.js) : fenêtre commune aux images, vidéos, sons, PDF, textes et
fichiers ; galerie, ligne visée, erreur avec « Réessayer », « Ouvrir dans Fichiers »."""
import unittest

from tests.test_web_sessions import NODE, run_dom

PRELUDE = """
import { openViewer, viewKind } from "./viewer.js";
const calls = [], opened = [];
let fail = false;
const api = { call: async (m, p) => { calls.push(m);
  if (fail) throw new Error("pont injoignable");
  if (m === "files.read") return { kind: "text", text: "un\\ndeux\\ntrois\\n" };
  if (m === "files.download") return { size: 3, data: "YWJj", done: true };
  return {}; } };
const opts = { api, onOpenFile: (it) => opened.push([it.path, it.line]) };
const dlg = () => document.body.querySelector("dialog.viewer");
"""


@unittest.skipUnless(NODE, "node absent")
class ViewerWebTest(unittest.TestCase):
    def run_js(self, body):
        return run_dom(PRELUDE + body)

    def test_view_kind(self):
        out = self.run_js("""
out = ["a.PNG", "film.mp4", "voix.ogg", "doc.pdf", "main.py", "notes.md", "archive.zip"].map(viewKind);
""")
        self.assertEqual(out, ["image", "video", "audio", "pdf", "text", "text", "file"])

    def test_nothing_to_show(self):
        out = self.run_js("out = [openViewer([]), openViewer([{ name: 'x' }])];")
        self.assertEqual(out, [None, None])

    def test_text_with_line_and_open_in_files(self):
        out = self.run_js("""
const v = openViewer([{ name: "a.py", path: "/ws/a.py", line: 2 }], 0, opts);
await settle(10);
const lines = dlg().querySelectorAll(".viewer-line");
out = { open: dlg().open, n: lines.length, hit: dlg().querySelector(".viewer-line.hit .viewer-src").textContent,
  read: calls.includes("files.read") };
v.openInFiles();
out.closed = !v.dlg.open;
out.opened = opened;
""")
        self.assertEqual(out, {"open": True, "n": 3, "hit": "deux", "read": True, "closed": True,
                               "opened": [["/ws/a.py", 2]]})

    def test_gallery_navigation(self):
        out = self.run_js("""
const v = openViewer([{ name: "a.png", src: "https://ex.com/a.png" }, { name: "b.png", src: "https://ex.com/b.png" }], 0, opts);
await settle(5);
const name = () => dlg().querySelector(".viewer-name").textContent;
out = [name()];
dlg().querySelector(".viewer-nav.next").click(); await settle(5); out.push(name());
dlg().querySelector(".viewer-nav.next").click(); await settle(5); out.push(name());
out.push(dlg().querySelector("img.viewer-img").getAttribute("src"));
""")
        self.assertEqual(out, ["a.png", "b.png", "a.png", "https://ex.com/a.png"])

    def test_error_then_retry(self):
        out = self.run_js("""
fail = true;
openViewer([{ name: "a.txt", path: "/ws/a.txt" }], 0, opts);
await settle(10);
const retry = [...dlg().querySelectorAll("button")].find((b) => b.textContent === "Réessayer");
out = { error: !!retry };
fail = false;
retry.click();
await settle(10);
out.lines = dlg().querySelectorAll(".viewer-line").length;
""")
        self.assertEqual(out, {"error": True, "lines": 3})

    def test_other_file_offers_download(self):
        out = self.run_js("""
openViewer([{ name: "archive.zip", path: "/ws/archive.zip" }], 0, opts);
await settle(10);
const labels = [...dlg().querySelectorAll(".viewer-body button")].map((b) => b.textContent);
out = { download: labels.some((t) => t.includes("Télécharger")), read: calls.length };
""")
        self.assertEqual(out, {"download": True, "read": 0})


if __name__ == "__main__":
    unittest.main()
