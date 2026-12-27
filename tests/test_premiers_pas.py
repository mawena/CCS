"""Première configuration : étapes relues sur la machine, reprise, étapes passées, commandes du pont."""

import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import core, doctor, mesh_join, premiers_pas as pas
from ccs_app.server import bridge_admin, bridge_term, rpc, web
from tests.helpers import HomeTestCase, write

WEB = Path(web.WEB_DIR)
NODE = shutil.which("node")
RELIE = {"state": mesh_join.ON, "ip": "100.64.0.9", "name": "pc"}
COUPE = {"state": mesh_join.OFF}


def sondes(**over):
    profil = core.Profile(name="perso", email="p@x.com", org="", plan="pro", active=True)
    v = dict(systemctl=lambda *a: (0, "active\n"), daemon_pid=lambda: 42, in_service=lambda pid: True,
             profiles=lambda: [profil], token_info=lambda p: doctor.TokenInfo(True, None, None),
             claude_bin=lambda: "/usr/bin/claude", claude_version=lambda p: "3.0", which=lambda n: f"/usr/bin/{n}")
    return doctor.Probes(**{**v, **over})


class EtapesTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        core.paths().creds.unlink(missing_ok=True)      # machine neuve : aucune connexion Claude

    def etat(self, reseau=RELIE, sessions=True, bureau=None, **over):
        return pas.etat(sondes(**over), lambda: reseau, lambda: sessions, lambda: bureau)

    def etats(self, d):
        return {e["id"]: e["etat"] for e in d["etapes"]}

    def test_machine_reglee_ne_voit_pas_l_assistant(self):
        d = self.etat()
        self.assertEqual(set(self.etats(d).values()), {pas.FAIT})
        self.assertEqual((d["courante"], d["reste"], d["montrer"]), ("", 0, False))
        self.assertFalse(pas.chemin().exists())
        self.assertIn("Tout est prêt.", pas.texte(d))

    def test_facultatif_seul_ne_s_impose_pas(self):
        d = self.etat(reseau=COUPE, sessions=False)
        self.assertEqual((d["courante"], d["reste"], d["montrer"]), ("reseau", 2, False))

    def test_machine_neuve(self):
        d = self.etat(COUPE, False, claude_bin=lambda: None, profiles=lambda: [],
                      which=lambda n: None if n == "git" else n)
        self.assertEqual((d["courante"], d["reste"], d["montrer"]), ("outils", 4, True))
        self.assertEqual([c["commande"] for c in d["etapes"][0]["commandes"]],
                         [doctor.CLAUDE_INSTALL, "sudo apt install git"])
        self.assertEqual(d["etapes"][2]["commandes"][0]["commande"], "ccs network join")
        self.assertIn(doctor.CLAUDE_INSTALL, pas.texte(d))

    def test_reprise_puis_fin(self):
        self.assertTrue(self.etat(profiles=lambda: [])["montrer"])
        pas.commencer()
        d = self.etat(COUPE, False)            # compte connecté entre-temps
        self.assertEqual((d["courante"], d["montrer"]), ("reseau", True))
        pas.passer("reseau")
        d = self.etat(COUPE, False)
        self.assertEqual((self.etats(d)["reseau"], d["courante"]), (pas.PASSEE, "session"))
        self.assertEqual(self.etats(self.etat())["reseau"], pas.FAIT)     # réglée malgré tout : prête
        pas.passer("reseau", False)
        self.assertEqual(self.etat(COUPE, False)["courante"], "reseau")
        pas.terminer()
        self.assertFalse(self.etat(COUPE, False, profiles=lambda: [])["montrer"])

    def test_etape_necessaire_jamais_passee(self):
        for e in ("outils", "compte", "autre", None):
            with self.assertRaises(ValueError):
                pas.passer(e)

    def test_reseau_en_attente_montre_le_code_pas_la_cle(self):
        d = self.etat({"state": mesh_join.PENDING, "key": "nodekey:abcdefghijkl7f3k92qd"})
        e = d["etapes"][2]
        self.assertEqual((e["etat"], e["code"]), (pas.ATTENTE, "7F3K-92QD"))
        self.assertNotIn("abcdefgh", json.dumps(d))

    def test_reseau_absent(self):
        e = self.etat({"state": mesh_join.ABSENT})["etapes"][2]
        self.assertEqual(e["commandes"][0]["commande"], "sudo apt install ccs-desktop")
        self.assertEqual(self.etat({"state": mesh_join.FOREIGN})["etapes"][2]["commandes"], [])

    def test_bureau_propose_sur_un_pc_seulement(self):
        def dpkg(*paquets):
            return lambda *a, **k: subprocess.CompletedProcess(a, 1, "".join(f"{p} installed\n" for p in paquets), "")
        self.assertIsNone(pas._bureau(dpkg("ccs")))                       # serveur : rien à proposer
        self.assertEqual(pas._bureau(dpkg("ccs-desktop", pas.PAQUET_BUREAU))[0], pas.FAIT)
        propose = pas._bureau(dpkg("ccs-desktop"))
        self.assertIn("administrateur", propose[1])                        # ce qu'on accepte est dit
        d = self.etat(bureau=propose)
        self.assertEqual((d["courante"], d["montrer"]), ("bureau", False))
        self.assertIn("sudo apt install gnome-web-desktop", pas.texte(d))
        pas.passer("bureau")
        self.assertEqual(self.etat(bureau=propose)["reste"], 0)

    def test_installation_du_bureau(self):
        vus = []

        def run(code):
            return lambda argv, *a, **k: vus.append(argv) or subprocess.CompletedProcess(argv, code, "", "E: verrou")
        pas.installer_bureau(run(0))
        self.assertEqual(vus[0], ["pkexec", "apt-get", "install", "-y", "--no-remove", "gnome-web-desktop"])
        for code, dit in ((126, "refusé"), (100, "E: verrou")):
            with self.assertRaisesRegex(Exception, dit):
                pas.installer_bureau(run(code))

    def test_codex_suffit(self):
        self.assertFalse(pas.codex_connecte())
        write(Path(core.paths().home) / ".codex/auth.json", json.dumps({"tokens": {"access_token": "x"}}))
        e = self.etat(profiles=lambda: [])["etapes"][1]
        self.assertEqual(e["etat"], pas.FAIT)
        self.assertIn("Codex", e["detail"])

    def test_fichier_abime(self):
        write(pas.chemin(), '{"passees": "reseau", "termine": "oui"}')
        self.assertEqual(pas.lire(), {"commence": False, "termine": False, "passees": []})


class PontTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.h = {}
        faux = mock.Mock()
        faux.add_handlers = self.h.update
        bridge_admin.AdminApi(faux)
        p = mock.patch.object(pas, "etat", lambda: {"garde": pas.lire()})
        p.start()
        self.addCleanup(p.stop)

    def call(self, nom, **params):
        return asyncio.run(self.h[nom](None, params))

    def test_etat_passer_finir(self):
        self.assertFalse(self.call("setup.state")["garde"]["commence"])
        self.assertTrue(self.call("setup.state", opened=True)["garde"]["commence"])
        self.assertEqual(self.call("setup.skip", step="reseau")["garde"]["passees"], ["reseau"])
        self.assertEqual(self.call("setup.skip", step="reseau", skipped=False)["garde"]["passees"], [])
        with self.assertRaises(rpc.RpcError):
            self.call("setup.skip", step="compte")
        self.call("setup.done")
        self.assertTrue(pas.lire()["termine"])

    def test_connexion_codex(self):
        with mock.patch.object(bridge_term.shutil, "which", lambda n: "/usr/bin/codex"):
            self.assertEqual(bridge_term.command_argv("codex login", None), ["/usr/bin/codex", "login", "--device-auth"])
        with mock.patch.object(bridge_term.shutil, "which", lambda n: None), self.assertRaises(rpc.RpcError):
            bridge_term.command_argv("codex login", None)
        with self.assertRaises(rpc.RpcError):
            bridge_term.command_argv("codex login; id", None)


PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
installDom();
globalThis.location = { protocol: "https:", host: "ccs.exemple", hash: "" };
const print = process.stdout.write.bind(process.stdout);
const pas = await import("./premiers-pas.js");
const etape = (id, etat, plus = {}) => ({ id, titre: id, etat, detail: "d", commandes: [], code: "", facultative: false, ...plus });
const appels = [];
let etat = { etapes: [etape("outils", "a_faire", { commandes: [{ nom: "Git", detail: "absent", commande: "sudo apt install git" }] }),
  etape("compte", "a_faire"), etape("reseau", "attente", { code: "7F3K-92QD", facultative: true }), etape("session", "a_faire", { facultative: true })],
  courante: "outils", reste: 4, montrer: true };
const api = { on: () => () => {}, call: async (m, p) => { appels.push([m, p]); return etat; } };
let out = null;
"""


@unittest.skipUnless(NODE, "node absent")
class PageWebTest(unittest.TestCase):
    def run_js(self, body):
        with tempfile.TemporaryDirectory(prefix="ccs-pas-") as d:
            tmp = Path(d)
            for p in WEB.glob("*.js"):
                shutil.copy(p, tmp / p.name)
            shutil.copy(Path(__file__).with_name("web_dom.mjs"), tmp / "web_dom.mjs")
            (tmp / "package.json").write_text('{"type": "module"}')
            (tmp / "s.mjs").write_text(PRELUDE + body + "\nprint(JSON.stringify(out) + '\\n'); process.exit(0);\n")
            r = subprocess.run([NODE, str(tmp / "s.mjs")], capture_output=True, text=True, timeout=60, cwd=tmp)
            self.assertEqual(r.returncode, 0, r.stderr[-1500:])
            return json.loads(r.stdout.strip().splitlines()[-1])

    def test_ouverture_seule_et_page(self):
        out = self.run_js(r"""
await pas.proposerPremiersPas(api); const ouvert = location.hash;
location.hash = "#/sessions/abc"; await pas.proposerPremiersPas(api); const ailleurs = location.hash;
const root = document.createElement("div");
const fin = pas.mountPremiersPas(root, api);
await settle();
const texte = root.textContent;
fin();
out = { ouvert, ailleurs, texte, appels, phrase: pas.avancement(etat),
  pret: pas.avancement({ etapes: [etape("outils", "fait")], reste: 0 }) };
""")
        self.assertEqual(out["ouvert"], "#/configuration")
        self.assertEqual(out["ailleurs"], "#/sessions/abc")          # jamais d'interruption d'une page demandée
        self.assertIn("sudo apt install git", out["texte"])
        self.assertNotIn("7F3K-92QD", out["texte"])                  # une seule étape ouverte
        self.assertIn("Finir plus tard", out["texte"])
        self.assertIn(["setup.state", {"opened": True}], out["appels"])
        self.assertEqual(out["pret"], "Tout est prêt.")


if __name__ == "__main__":
    unittest.main()
