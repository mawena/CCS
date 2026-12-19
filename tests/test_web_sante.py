"""Version web : onglet « Santé » (sante.js), exécuté dans node avec le faux DOM de tests/web_dom.mjs."""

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
const win = installDom();
globalThis.location = { protocol: "https:", host: "ccs.exemple", hash: "" };
const print = process.stdout.write.bind(process.stdout);
const sante = await import("./sante.js");
const tabs = await import("./reseau-onglets.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-websante-"))
    try:
        for p in WEB.glob("*.js"):
            shutil.copy(p, tmp / p.name)
        shutil.copy(Path(__file__).with_name("web_dom.mjs"), tmp / "web_dom.mjs")
        (tmp / "package.json").write_text('{"type": "module"}')
        script = tmp / "scenario.mjs"
        script.write_text(PRELUDE + body + "\nprint(JSON.stringify(out) + '\\n'); process.exit(0);\n", encoding="utf-8")
        r = subprocess.run([NODE, str(script)], capture_output=True, text=True, timeout=60, cwd=tmp)
        if r.returncode:
            raise AssertionError(r.stderr[-1500:])
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(NODE, "node absent")
class SanteWebTest(unittest.TestCase):
    def test_bilan_et_page(self):
        out = run(r"""
out = { ok: sante.bilan([{ statut: "ok" }]), un: sante.bilan([{ statut: "erreur" }]),
        deux: sante.bilan([{ statut: "erreur" }, { statut: "avertissement" }]) };
const root = document.createElement("div");
let calls = 0;
const api = { call: async (m) => { if (m.startsWith("moteur_local.") || m === "settings.get") throw new Error("inconnu"); calls++; out.method = m; return { checks: [
  { nom: "Disque", statut: "erreur", detail: "96 % plein", commande: "docker system prune" },
  { nom: "RAM", statut: "ok", detail: "40 % disponible", commande: null }] }; } };
const stop = sante.mountSante(root, api);
await settle();
out.rows = root.querySelectorAll("li.sante-row").length;
out.bilanPage = root.querySelector(".sante-bilan").textContent;
out.cmd = root.querySelector(".sante-cmd").textContent;
out.cmds = root.querySelectorAll(".sante-cmd").length;
stop();
out.calls = calls;
""")
        self.assertEqual((out["ok"], out["un"], out["deux"]), ("Tout va bien.", "1 point à regarder.", "2 points à regarder."))
        self.assertEqual(out["method"], "sante.run")
        self.assertEqual(out["rows"], 2)
        self.assertEqual(out["bilanPage"], "1 point à regarder.")
        self.assertEqual((out["cmd"], out["cmds"]), ("docker system prune", 1))

    def test_erreur_et_sous_onglet(self):
        out = run(r"""
const root = document.createElement("div");
sante.mountSante(root, { call: async () => { throw new Error("pont injoignable"); } });
await settle();
out = { err: root.querySelector(".state.error").textContent.includes("pont injoignable"),
        cle: tabs.SOUS_ONGLETS.map((o) => o.key), sub: tabs.sousOnglet("sante"), adr: tabs.adresseSousOnglet("sante") };
""")
        self.assertTrue(out["err"])
        self.assertIn("sante", out["cle"])
        self.assertEqual((out["sub"], out["adr"]), ("sante", "#/reseau/sante"))


if __name__ == "__main__":
    unittest.main()
