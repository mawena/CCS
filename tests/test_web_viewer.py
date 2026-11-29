"""Version web, visionneuse (viewer.js) : fenêtre commune aux images, vidéos, sons, PDF, textes et
fichiers ; galerie, ligne visée, erreur avec « Réessayer », « Ouvrir dans Fichiers »."""
import unittest

from tests.test_web_sessions import NODE, run_dom

PRELUDE = """
import { openViewer, viewKind } from "./viewer.js";
const calls = [], opened = [];
let fail = false, office = "ok";
const api = { call: async (m, p) => { calls.push(m);
  if (fail) throw new Error("pont injoignable");
  if (m === "files.read") return { kind: "text", text: "un\\ndeux\\ntrois\\n" };
  if (m === "files.download") return { size: 3, data: "YWJj", done: true };
  if (m === "files.office") { if (office === "ok") return { size: 3, data: "YWJj", done: true };
    throw Object.assign(new Error("Aperçu indisponible : LibreOffice absent."), { code: office }); }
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


    def test_office_converted_or_fallback(self):
        out = self.run_js("""
out = { kinds: ["a.docx", "b.xlsx", "c.odp", "d.pptx"].map(viewKind) };
openViewer([{ name: "a.docx", path: "/ws/a.docx" }], 0, opts);
await settle(10);
out.pdf = !!dlg().querySelector("iframe.viewer-pdf");
out.method = calls.includes("files.office");
dlg().close(); await settle(2);
office = "indisponible";
openViewer([{ name: "b.odt", path: "/ws/b.odt" }], 0, opts);
await settle(10);
out.fallback = !dlg().querySelector("iframe.viewer-pdf");
out.labels = [...dlg().querySelectorAll(".viewer-body button")].map((b) => b.textContent);
out.msg = dlg().querySelector(".viewer-body").textContent.includes("LibreOffice absent");
""")
        self.assertEqual(out["kinds"], ["office"] * 4)
        self.assertTrue(out["pdf"])
        self.assertTrue(out["method"])
        self.assertTrue(out["fallback"])
        self.assertTrue(any("Télécharger" in t for t in out["labels"]))
        self.assertTrue(out["msg"])

    def test_diff_colours_and_numbers(self):
        out = self.run_js("""
openViewer([{ kind: "diff", name: "a.py", lines: [{ t: "@", s: "@@ -3,2 +3,2 @@" },
  { t: "-", s: "x" }, { t: "+", s: "y" }, { t: " ", s: "z" }] }], 0, opts);
await settle(5);
const row = (sel) => { const r = dlg().querySelector(sel);
  return [...r.querySelectorAll(".viewer-no")].map((n) => n.textContent).concat(r.querySelector(".viewer-src").textContent); };
out = { hunk: dlg().querySelectorAll(".viewer-line.hunk").length, del: row(".viewer-line.del"),
  add: row(".viewer-line.add"), ctx: row(".viewer-line.ctx") };
""")
        self.assertEqual(out, {"hunk": 1, "del": ["3", "", "x"], "add": ["", "3", "y"], "ctx": ["4", "4", "z"]})

    def test_find_in_text(self):
        out = self.run_js("""
api.call = async (m) => (m === "files.read" ? { kind: "text", text: "Alpha\\nbeta alpha\\ngamma\\n" } : {});
openViewer([{ name: "a.txt", path: "/ws/a.txt" }], 0, opts);
await settle(10);
const bar = () => dlg().querySelector(".viewer-find");
out = { hidden: bar().hidden };
dlg().dispatchEvent(new Event("keydown", { key: "f", ctrlKey: true }));
out.shown = !bar().hidden;
const input = dlg().querySelector(".viewer-find-input");
input.value = "alpha";
input.dispatchEvent(new Event("input"));
const count = () => dlg().querySelector(".viewer-find-count").textContent;
out.first = count();
out.marks = dlg().querySelectorAll("mark.viewer-mark").length;
dlg().querySelector(".viewer-btn.find-next").click();
out.second = count();
out.on = dlg().querySelector("mark.viewer-mark.on").textContent;
dlg().querySelector(".viewer-btn.find-next").click();
out.wrap = count();
input.value = "zzz"; input.dispatchEvent(new Event("input"));
out.none = count();
dlg().querySelector(".viewer-find-input").dispatchEvent(new Event("keydown", { key: "Escape" }));
out.closed = bar().hidden && !dlg().querySelector("mark.viewer-mark");
out.text = dlg().querySelectorAll(".viewer-line .viewer-src").map((n) => n.textContent);
""")
        self.assertEqual(out["hidden"], True)
        self.assertEqual(out["shown"], True)
        self.assertEqual(out["first"], "1 / 2")
        self.assertEqual(out["marks"], 2)
        self.assertEqual(out["second"], "2 / 2")
        self.assertEqual(out["on"], "alpha")
        self.assertEqual(out["wrap"], "1 / 2")
        self.assertEqual(out["none"], "0 / 0")
        self.assertTrue(out["closed"])
        self.assertEqual(out["text"], ["Alpha", "beta alpha", "gamma"])

    def test_conversation_gallery(self):
        out = self.run_js("""
const { openGallery, collectMedia } = await import("./chat-gallery.js");
const thread = document.createElement("div");
const add = (tag, attrs) => { const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); thread.append(n); return n; };
add("img", { class: "rich-img", src: "https://ex.com/a.png" });
add("img", { class: "bubble-image", src: "data:image/png;base64,AAAA", alt: "capture" });
add("img", { class: "rich-img", src: "https://ex.com/a.png" });             // doublon
const link = add("a", { class: "file-link", "data-path": "src/main.py" });   // le navigateur relie dataset et data-*
link.dataset.path = "src/main.py"; link.dataset.line = "4";
document.body.append(thread);
const { dlg: g, items } = openGallery(thread, { cwd: "/ws", api });
const count = () => g.querySelector(".gallery-count").textContent;
out = { n: items.length, kinds: items.map((i) => i.kind), count: count(), cells: g.querySelectorAll(".gallery-cell").length };
const tab = (f) => [...g.querySelectorAll(".gallery-tabs button")].find((b) => b.dataset.f === f);
tab("media").click(); out.media = count();
tab("file").click(); out.files = count();
out.on = tab("file").classList.contains("on");
g.querySelector(".gallery-cell").click(); await settle(10);
out.viewer = !!dlg() && dlg().open;
out.name = dlg().querySelector(".viewer-name").textContent;
""")
        self.assertEqual(out["n"], 3)
        self.assertEqual(out["kinds"], ["image", "image", "text"])
        self.assertEqual(out["count"], "3 éléments")
        self.assertEqual(out["cells"], 3)
        self.assertEqual(out["media"], "2 éléments")
        self.assertEqual(out["files"], "1 élément")
        self.assertTrue(out["on"])
        self.assertTrue(out["viewer"])
        self.assertEqual(out["name"], "main.py")


if __name__ == "__main__":
    unittest.main()
