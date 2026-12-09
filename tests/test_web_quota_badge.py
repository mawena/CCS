"""Indicateur du quota dans la barre du haut (quota-badge.js), dans node avec le faux DOM."""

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
const M = await import("./quota-badge.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webqbadge-"))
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
class QuotaBadgeWebTest(unittest.TestCase):
    def test_parts_level_and_narrow_text(self):
        out = run(r"""
const b = { account: "perso", session: { percent: 72.4, label: "Session" }, week: { percent: 91, label: "Opus", reset: "réinitialisation lun. 14 déc. à 10:00" }, jobs: 2 };
out = { p: M.badgeParts(b), none: M.badgeParts({ session: null, week: null, jobs: 0 }), err: M.badgeParts(null),
  jobsOnly: M.badgeParts({ jobs: 1 }), low: M.badgeParts({ session: { percent: 10 } }).level };
""")
        p = out["p"]
        self.assertEqual((p["full"], p["short"], p["jobs"], p["level"]), ("5 h 72 % · sem. 91 %", "91 %", 2, "danger"))
        self.assertIn("Semaine (Opus) : 91 %", p["tip"])
        self.assertIn("2 travail(s) distant(s)", p["tip"])
        self.assertIn("Semaine (Opus) : 91 % · réinitialisation lun. 14 déc. à 10:00", p["tip"])
        self.assertEqual([r["reset"] for r in p["rings"]], ["", "lun. 14 déc. à 10:00"])
        self.assertEqual((out["none"], out["err"]), (None, None))
        self.assertEqual((out["jobsOnly"]["short"], out["jobsOnly"]["level"]), ("", "ok"))
        self.assertEqual(out["low"], "ok")
        self.assertEqual([(r["label"], r["percent"], r["level"], r["top"]) for r in p["rings"]],
                         [("5 h", 72, "warn", False), ("Sem.", 91, "danger", True)])

    def test_badge_goes_after_logout_refreshes_only_when_visible_and_stops(self):
        out = run(r"""
const bar = document.createElement("header");
const logout = document.createElement("button"); logout.id = "logout";
const after = document.createElement("span"); after.id = "after";
bar.append(logout, after); document.body.append(bar);
let calls = 0, pct = 50;
const api = { call: async (m) => { calls++; return { session: { percent: pct, label: "S" }, week: null, jobs: 0 }; } };
const q = new M.QuotaBadge(api).start();
await settle();
const a = document.getElementById("quota-badge");
const first = { order: bar.childNodes.map((n) => n.id), cls: a.className, href: a.getAttribute("href"), text: a.textContent, hidden: a.hidden };
document.hidden = true; q.onVisible(); await settle();
const hiddenCalls = calls;
pct = 95; document.hidden = false; q.onVisible(); await settle();
const second = { cls: a.className, text: a.textContent };
q.stop();
await q.refresh(); await settle();
out = { first, hiddenCalls, second, calls, stopped: a.hidden };
""")
        self.assertEqual(out["first"]["order"], ["logout", "quota-badge", "after"])
        self.assertEqual(out["first"]["cls"], "quota-badge ok")
        self.assertEqual(out["first"]["href"], "#/quota")
        self.assertEqual(out["first"]["text"], "5 h 50 %")
        self.assertFalse(out["first"]["hidden"])
        self.assertEqual(out["hiddenCalls"], 1)
        self.assertEqual(out["second"]["cls"], "quota-badge danger")
        self.assertTrue(out["stopped"])


if __name__ == "__main__":
    unittest.main()
