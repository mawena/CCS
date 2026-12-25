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
        script.write_text(PRELUDE + body + "\nconsole.log(JSON.stringify(out));\nprocess.exit(0);   // minuteries des délais\n", encoding="utf-8")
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
const api = { call: async (m, p) => { calls.push([m, p]);
  if (m === "machines.list") return { machines: [] };
  return { partial: { conversations: true }, files: [], tasks: [],
    conversations: [{ session_id: "abc", cwd: "/home/x/projet", title: "Mon chat", path: "/j.jsonl", updated_at: 1,
      hits: [{ role: "assistant", excerpt: "le mot ici", marks: [[3, 6]], msg_id: "msg_1" }] }] }; } };
const root = document.createElement("div");
const view = S.mountSearchAll(root, api, { sub: encodeURIComponent("mot clé") });
await settle(); await settle();
const hit = root.querySelector(".search-hit");
const mark = root.querySelector(".search-excerpt mark");
hit.click();
out = { calls: calls.filter(([m]) => m === "machines.search"), mark: mark?.textContent,
  note: root.querySelector(".search-note").textContent,
  hash: location.hash, handoff: JSON.parse(sessionStorage.getItem(S.HANDOFF)) };
view.cleanup();
""")
        self.assertEqual(out["calls"], [["machines.search", {"query": "mot clé", "machine": ""}]])
        self.assertEqual(out["mark"], "mot")
        self.assertIn("Résultats partiels", out["note"])
        self.assertEqual(out["hash"], "#/sessions/reprendre")
        self.assertEqual(out["handoff"], {"session_id": "abc", "cwd": "/home/x/projet", "title": "Mon chat",
                                          "path": "/j.jsonl", "msg_id": "msg_1", "query": "mot clé", "machine": ""})

    def test_each_machine_answers_on_its_own(self):
        out = run(r"""
const api = { call: (m, p) => {
  if (m === "machines.list") return Promise.resolve({ machines: [
    { id: "lent", name: "lent", online: true, tunnel: true }, { id: "pc", name: "pc", online: true, tunnel: true },
    { id: "eteint", name: "eteint", online: false }] });
  if (p.machine === "lent") return new Promise(() => {});          // ne répond jamais
  if (p.machine === "pc") return Promise.resolve({ conversations: [], partial: {},
    files: [{ root: "/home/x/app", path: "src/a.py", name: "a.py", line: 3, excerpt: "mot", marks: [[0, 3]] }],
    tasks: [{ kind: "job", id: "ab12", title: "make mot", state: "done", cwd: "/home/x/app" }] });
  return Promise.reject(new Error("panne"));
} };
const root = document.createElement("div");
const view = S.mountSearchAll(root, api, { sub: "mot" });
await settle(); await settle();
const chips = [...root.querySelectorAll(".fan-chip")].map((c) => c.textContent);
const titles = [...root.querySelectorAll(".search-title")].map((c) => c.textContent);
root.querySelector(".search-hit").click();
out = { chips, titles, hash: location.hash, file: JSON.parse(sessionStorage.getItem(S.FILE_HANDOFF)) };
view.cleanup();
""")
        chips = " | ".join(out["chips"])
        for part in ("lentrecherche…", "pc2 résultats", "eteinthors ligne", "Ce serveurpanne"):
            self.assertIn(part, chips)
        self.assertEqual(len(out["titles"]), 2)
        self.assertEqual(out["file"], {"root": "/home/x/app", "rel": "src/a.py", "line": 3})
        self.assertTrue(out["hash"].startswith("#/fichiers/@pc/"), out["hash"])

    def test_journal_merges_machines_and_filters(self):
        out = run(r"""
const J = await import("./journal.js");
const calls = [];
const api = { call: async (m, p = {}) => { calls.push([m, p.machine]);
  if (m === "machines.list") return { machines: [{ id: "pc", name: "pc", online: true, tunnel: true }] };
  return { entries: p.machine ? [{ at: 200, type: "root", action: "demande", result: "refusée", machine: "pc", command: "<b>x</b>" }]
    : [{ at: 100, type: "coffre", action: "utilise", result: "fait", name: "github", machine: "vps" }] }; } };
const root = document.createElement("div");
const stop = J.mountJournal(root, api);
await settle(); await settle();
out = { rows: [...root.querySelectorAll(".journal-row")].map((r) => r.textContent),
  bad: root.querySelector(".journal-state.bad")?.textContent, code: root.querySelector(".journal-row code")?.textContent,
  tones: ["échec (code 2)", "en attente", "faite"].map((r) => J.tone(r)), day: J.dayStart("x") };
stop();
""")
        self.assertIn("demande", out["rows"][0])       # la plus récente d'abord
        self.assertIn("github", out["rows"][1])
        self.assertEqual(out["bad"], "refusée")
        self.assertEqual(out["code"], "<b>x</b>")      # du texte, jamais du HTML
        self.assertEqual(out["tones"], ["bad", "wait", ""])
        self.assertIsNone(out["day"])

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
