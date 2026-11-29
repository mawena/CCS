"""Tableau de bord du quota (quota.js), dans node avec le faux DOM."""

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
const M = await import("./quota.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webquota-"))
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
class QuotaWebTest(unittest.TestCase):
    def test_levels_alert_and_threshold(self):
        out = run(r"""
const brief = { session: { percent: 82, label: "Session" }, week: { percent: 40, label: "Opus" } };
const t0 = M.threshold();
localStorage.setItem("ccs.quota.seuil", "60");
const t1 = M.threshold();
localStorage.setItem("ccs.quota.seuil", "55");
out = { levels: [M.level(50), M.level(70), M.level(85), M.level(65, 70), M.level(95, 95)],
  alert: M.alertText(brief, 80), none: M.alertText(brief, 90), empty: M.alertText(null), t0, t1, bad: M.threshold() };
""")
        self.assertEqual(out["levels"], ["ok", "warn", "danger", "warn", "danger"])
        self.assertEqual(out["alert"], "Limite proche : session à 82 %.")
        self.assertEqual((out["none"], out["empty"]), ("", ""))
        self.assertEqual((out["t0"], out["t1"], out["bad"]), (80, 60, 80))

    def test_daily_series_fills_missing_days_and_chart(self):
        out = run(r"""
const s = M.dailySeries({ "2026-11-27": 50, "2026-11-29": 100, "2026-10-01": 9 }, 4, new Date(2026, 10, 29, 15));
const fig = M.dayChart(s);
const rects = [...fig.querySelectorAll("rect")];
out = { s, n: rects.length, peak: rects.map((r) => r.getAttribute("class")), h: rects.map((r) => r.getAttribute("height")),
  axis: fig.querySelector("figcaption").textContent };
""")
        self.assertEqual(out["s"], [["2026-11-26", 0], ["2026-11-27", 50], ["2026-11-28", 0], ["2026-11-29", 100]])
        self.assertEqual(out["n"], 4)
        self.assertEqual(out["peak"], ["qbar", "qbar", "qbar", "qbar peak"])
        self.assertEqual(out["h"], ["0.0", "50.0", "0.0", "100.0"])
        self.assertEqual(out["axis"], "11-2611-29")

    def test_page_shows_gauges_alert_chart_and_projects(self):
        out = run(r"""
const calls = [];
const api = { call: async (m, p) => { calls.push(m);
  if (m === "quota.brief") return { account: "perso", session: { percent: 91, label: "Session (5 h)", reset: "réinitialisation dans 1 h" },
    week: { percent: 30, label: "Semaine" }, status: { kind: "warning", text: "Limite atteinte vers 14 h" }, jobs: 0 };
  return { responses: 3, total: 3000, by_day: {}, by_project: { a: 2000, b: 1000 } }; } };
const root = document.createElement("div");
M.mountQuota(root, api);
await settle();
out = { calls, text: root.textContent, alert: !!root.querySelector(".quota-alert"), svg: root.querySelectorAll("rect").length,
  danger: root.querySelectorAll(".gauge-fill.danger").length };
""")
        self.assertEqual(sorted(out["calls"]), ["analysis.report", "quota.brief"])
        for t in ("Compte actif : perso", "91 %", "réinitialisation dans 1 h", "Limite atteinte vers 14 h",
                  "Par projet", "Alerte à 80 %"):
            self.assertIn(t, out["text"])
        self.assertTrue(out["alert"])
        self.assertEqual((out["svg"], out["danger"]), (7, 1))


if __name__ == "__main__":
    unittest.main()
