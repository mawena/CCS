"""Projets épinglés, couleur et étiquette dans la version web (project-marks.js), dans node avec le faux DOM."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app import project_marks
from ccs_app.server import web

WEB = Path(web.WEB_DIR)
NODE = shutil.which("node")

PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
installDom();
const M = await import("./project-marks.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webmarks-"))
    try:
        for p in WEB.glob("*.js"):
            shutil.copy(p, tmp / p.name)
        shutil.copy(Path(__file__).with_name("web_dom.mjs"), tmp / "web_dom.mjs")
        (tmp / "package.json").write_text('{"type": "module"}')
        script = tmp / "scenario.mjs"
        script.write_text(PRELUDE + body + "\nconsole.log(JSON.stringify(out));\n", encoding="utf-8")
        r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60, cwd=tmp)
        if r.returncode:
            raise AssertionError(r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(NODE, "node absent")
class ProjectMarksWebTest(unittest.TestCase):
    def test_pinned_first_in_pin_order_rest_unchanged(self):
        out = run(r"""
const ps = ["a", "b", "c", "d"].map((n) => ({ cwd: `/${n}`, name: n }));
const marks = { "/c": { pinned: 5 }, "/d": { pinned: 2 }, "/a": { pinned: 0, color: "vert" } };
out = M.sortPinned(ps, marks).map((p) => p.name);
""")
        self.assertEqual(out, ["d", "c", "a", "b"])

    def test_signs_and_menu_send_the_change(self):
        out = run(r"""
const signs = M.markSigns({ pinned: 3, color: "rouge", label: "client" }).map((n) => [n.className, n.textContent]);
const calls = [];
let reloaded = 0;
const api = { call: async (m, p) => { calls.push([m, p]); return {}; } };
const items = M.markItems(api, { cwd: "/p", name: "p" }, { pinned: 3 }, () => { reloaded++; });
items[0].run();
await settle();
out = { signs, labels: items.map((i) => i.label), calls, reloaded, none: M.markSigns(undefined).length,
  colors: Object.keys(M.COLORS), max: M.LABEL_MAX };
""")
        self.assertEqual(out["signs"], [["project-pin", ""], ["project-dot dot-rouge", ""], ["project-label", "client"]])
        self.assertEqual(out["labels"], ["Désépingler", "Marquer important", "Couleur…", "Étiquette…"])
        self.assertEqual(out["calls"], [["projects.mark", {"cwd": "/p", "pinned": False}]])
        self.assertEqual((out["reloaded"], out["none"]), (1, 0))
        # même palette et même longueur que le serveur
        self.assertEqual(out["colors"], list(project_marks.COLORS))
        self.assertEqual(out["max"], project_marks.LABEL_MAX)

    def test_session_marks_menu_and_order(self):
        out = run(r"""
globalThis.CustomEvent ??= class extends Event { constructor(t, o) { super(t); this.detail = o?.detail; } };
const calls = [], heard = [];
document.addEventListener("ccs:conv-marked", (e) => heard.push(e.detail));
const api = { call: async (m, p) => { calls.push([m, p]); return { mark: { pinned: 0, important: true } }; } };
const items = M.sessionMarkItems(api, "s1", { pinned: 4, important: false });
items[1].run();
await settle();
const O = await import("./sessions-order.js");
const tabs = [["a", { title: "a" }], ["b", { title: "b" }], ["d", { title: "d", pinned: 9 }], ["c", { title: "c", pinned: 2 }]];
out = { labels: items.map((i) => i.label), calls, heard, off: M.sessionMarkItems(api, null, {}).every((i) => i.disabled),
  star: M.markSigns({ important: true }).map((n) => n.className),
  nom: O.sortEntries(tabs, "nom").map(([id]) => id), manuel: O.sortEntries(tabs, "manuel").map(([id]) => id) };
""")
        self.assertEqual(out["labels"], ["Désépingler", "Marquer importante"])
        self.assertEqual(out["calls"], [["conversations.mark", {"session_id": "s1", "important": True}]])
        self.assertEqual(out["heard"], [{"session_id": "s1", "mark": {"pinned": 0, "important": True}}])
        self.assertTrue(out["off"])
        self.assertEqual(out["star"], ["mark-star"])
        self.assertEqual((out["nom"], out["manuel"]), (["c", "d", "a", "b"], ["d", "c", "a", "b"]))


if __name__ == "__main__":
    unittest.main()
