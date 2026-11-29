"""Écran Recherche de la version web (search-all.js), dans node avec le faux DOM de tests/web_dom.mjs."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import web

WEB = Path(web.WEB_DIR)
NODE = shutil.which("node")

PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
installDom();
globalThis.location = { hash: "" };
globalThis.history = { state: null, replaceState(_s, _t, url) { location.hash = url; } };
const S = await import("./search-all.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-websearch-"))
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
class SearchAllWebTest(unittest.TestCase):
    def test_highlight_builds_text_and_marks_only(self):
        out = run(r"""
const parts = S.highlight("Le Déploiement <b>ok</b>", [[3, 14], [2, 5], [20, 99], ["x", 2]]);
out = parts.map((p) => typeof p === "string" ? ["t", p] : [p.tagName.toLowerCase(), p.textContent]);
""")
        self.assertEqual(out, [["t", "Le "], ["mark", "Déploiement"], ["t", " <b>ok</b>"]])

    def test_page_shows_results_and_hands_off_the_message(self):
        out = run(r"""
const calls = [];
const api = { call: async (m, p) => { calls.push([m, p]); return { count: 1, scanned: 3, partial: true,
  results: [{ session_id: "abc", cwd: "/home/x/projet", title: "Mon chat", path: "/j.jsonl", updated_at: 1,
    hits: [{ role: "assistant", excerpt: "le mot ici", marks: [[3, 6]], msg_id: "msg_1" }] }] }; } };
const root = document.createElement("div");
const view = S.mountSearchAll(root, api, { sub: encodeURIComponent("mot clé") });
await settle();
const hit = root.querySelector(".search-hit");
const mark = root.querySelector(".search-excerpt mark");
hit.click();
out = { calls, mark: mark?.textContent, note: root.querySelector(".search-note").textContent,
  hash: location.hash, handoff: JSON.parse(sessionStorage.getItem(S.HANDOFF)) };
view.cleanup();
""")
        self.assertEqual(out["calls"], [["conversations.search_all", {"query": "mot clé"}]])
        self.assertEqual(out["mark"], "mot")
        self.assertIn("arrêtée avant la fin", out["note"])
        self.assertEqual(out["hash"], "#/sessions/reprendre")
        self.assertEqual(out["handoff"], {"session_id": "abc", "cwd": "/home/x/projet", "title": "Mon chat",
                                          "path": "/j.jsonl", "msg_id": "msg_1", "query": "mot clé"})

    def test_short_query_does_not_call_the_server(self):
        out = run(r"""
const calls = [];
const root = document.createElement("div");
S.mountSearchAll(root, { call: async (m) => { calls.push(m); return {}; } }, { sub: "a" });
await settle();
out = { calls, text: root.textContent };
""")
        self.assertEqual(out["calls"], [])
        self.assertIn("au moins deux lettres", out["text"])


if __name__ == "__main__":
    unittest.main()
