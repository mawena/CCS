"""Onglet Réseau de la version web : sous-onglets (reseau-onglets.js), Clavier (clavier.js),
Souris (souris.js) et choix de la machine pilotée (entree.js), dans node avec le faux DOM."""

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
const K = await import("./clavier.js");
const M = await import("./souris.js");
const O = await import("./reseau-onglets.js");
const E = await import("./entree.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webentree-"))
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
class SourisTest(unittest.TestCase):
    def test_regroupeur(self):
        # Horloge et minuteur factices : un seul « move » par intervalle, dx/dy cumulés,
        # le reste fractionnaire gardé pour l'envoi suivant.
        out = run(r"""
let t = 1000;
const minuteries = [];
const envois = [];
const g = M.creerRegroupeur((ev) => envois.push(ev), {
  intervalle: 24, horloge: () => t,
  minuteur: (fn, ms) => { minuteries.push({ fn, ms }); return minuteries.length; },
  annuler: () => {},
});
g.ajouter(3.4, -1.2);              // premier : envoyé tout de suite
g.ajouter(2, 1);                   // dans l'intervalle : mis en attente
g.ajouter(1.5, 0.5);               // cumulé, pas de nouvelle minuterie
const attente = minuteries.map((m) => m.ms);
t += 24;
minuteries[0].fn();
const cumul = g.cumul();
out = { envois, attente, cumul, borneBas: M.creerRegroupeur(() => {}, { intervalle: 2 }).intervalle,
  borneHaut: M.creerRegroupeur(() => {}, { intervalle: 99 }).intervalle };
""")
        self.assertEqual(out["envois"][0], {"t": "move", "dx": 3, "dy": -1})
        self.assertEqual(out["attente"], [24])
        # 0,4 + 2 + 1,5 = 3,9 → 3 ; -0,2 + 1 + 0,5 = 1,3 → 1
        self.assertEqual(out["envois"][1], {"t": "move", "dx": 3, "dy": 1})
        self.assertEqual(len(out["envois"]), 2)
        self.assertAlmostEqual(out["cumul"]["dx"], 0.9, places=6)
        self.assertAlmostEqual(out["cumul"]["dy"], 0.3, places=6)
        self.assertEqual(out["borneBas"], 16)
        self.assertEqual(out["borneHaut"], 30)

    def test_crans_et_acceleration(self):
        out = run(r"""
out = { c1: M.crans(50), c2: M.crans(-30), c3: M.crans(10),
  lent: M.accelerer(1, 1), rapide: M.accelerer(40, 1), sens: M.accelerer(-2, 2),
  s: [M.lireSensibilite("2"), M.lireSensibilite("9"), M.lireSensibilite("abc")] };
""")
        self.assertEqual(out["c1"], [2, 2])
        self.assertEqual(out["c2"], [-1, -6])
        self.assertEqual(out["c3"], [0, 10])
        self.assertAlmostEqual(out["lent"], 1 + 1 / 16)
        self.assertAlmostEqual(out["rapide"], 40 * 2.5)
        self.assertAlmostEqual(out["sens"], -2 * 2 * (1 + 2 / 16))
        self.assertEqual(out["s"], [2, 3, 1.2])


@unittest.skipUnless(NODE, "node absent")
class ClavierTest(unittest.TestCase):
    def test_touches_et_modificateurs(self):
        out = run(r"""
const kd = (key, o = {}) => K.depuisKeydown({ key, ...o });
out = {
  lettre: kd("a"), maj: kd("A", { shiftKey: true }), ctrl: kd("c", { ctrlKey: true }),
  tous: kd("x", { metaKey: true, altKey: true, shiftKey: true, ctrlKey: true }),
  entree: kd("Enter"), fleche: kd("ArrowLeft", { shiftKey: true }),
  compo: kd("a", { isComposing: true }), inconnue: kd("Unidentified"), mod: kd("Control", { ctrlKey: true }),
  k229: K.depuisKeydown({ key: "a", keyCode: 229 }),
  ordre: K.normaliserMods(["meta", "alt", "ctrl", "ctrl", "bidon"]),
  bascule: K.avecMods({ t: "text", text: "c" }, ["ctrl"]),
  long: K.avecMods({ t: "text", text: "bonjour" }, ["ctrl"]),
  cumul: K.avecMods({ t: "key", key: "Tab", mods: ["alt"] }, ["shift"]),
  sans: K.avecMods({ t: "text", text: "é" }, []),
  saisie: [K.depuisSaisie({ inputType: "insertText", data: "é" }), K.depuisSaisie({ inputType: "insertLineBreak" }),
    K.depuisSaisie({ inputType: "deleteContentBackward" }), K.depuisSaisie({ inputType: "insertCompositionText", data: "x" })],
};
""")
        self.assertEqual(out["lettre"], {"t": "text", "text": "a"})
        self.assertEqual(out["maj"], {"t": "text", "text": "A"})
        self.assertEqual(out["ctrl"], {"t": "key", "key": "c", "mods": ["ctrl"]})
        self.assertEqual(out["tous"]["mods"], ["ctrl", "shift", "alt", "meta"])
        self.assertEqual(out["entree"], {"t": "key", "key": "Enter", "mods": []})
        self.assertEqual(out["fleche"], {"t": "key", "key": "ArrowLeft", "mods": ["shift"]})
        for k in ("compo", "inconnue", "mod", "k229"):
            self.assertIsNone(out[k], k)
        self.assertEqual(out["ordre"], ["ctrl", "alt", "meta"])
        self.assertEqual(out["bascule"], {"t": "key", "key": "c", "mods": ["ctrl"]})
        self.assertEqual(out["long"], {"t": "text", "text": "bonjour"})
        self.assertEqual(out["cumul"], {"t": "key", "key": "Tab", "mods": ["shift", "alt"]})
        self.assertEqual(out["sans"], {"t": "text", "text": "é"})
        self.assertEqual(out["saisie"], [{"t": "text", "text": "é"}, {"t": "key", "key": "Enter", "mods": []},
                                         {"t": "key", "key": "Backspace", "mods": []}, None])


@unittest.skipUnless(NODE, "node absent")
class CibleTest(unittest.TestCase):
    def test_machines(self):
        out = run(r"""
const devs = [{ device: "b", label: "Zèbre", keyboard: true, mouse: false }, { device: "a", label: "Atelier" },
  { device: "c", label: "Bureau", keyboard: false, mouse: true }, { label: "sans id" }];
const kb = E.machinesPour(devs, "keyboard");
out = { kb: kb.map((d) => d.device), mouse: E.machinesPour(devs, "mouse").map((d) => d.device),
  garde: E.cibleValide(kb, "b"), perdue: E.cibleValide(kb, "zzz"), vide: E.cibleValide([], "a") };
""")
        self.assertEqual(out["kb"], ["a", "b"])
        self.assertEqual(out["mouse"], ["a", "c"])
        self.assertEqual(out["garde"], "b")
        self.assertEqual(out["perdue"], "a")
        self.assertEqual(out["vide"], "")

    def test_liste_vide_et_envoi(self):
        out = run(r"""
const calls = [];
let devices = [];
const api = { call: async (m, p) => { calls.push([m, p]); return m === "input.list" ? { devices } : { ok: true }; } };
const r1 = document.createElement("div");
const stop1 = K.mountClavier(r1, api);
await settle();
const vide = { text: r1.textContent, noTarget: r1.querySelector(".entree-page").classList.contains("no-target") };
stop1();
devices = [{ device: "lp-work", label: "lp-work", system: "linux", keyboard: true, mouse: true, age: 3 }];
const r2 = document.createElement("div");
const stop2 = M.mountSouris(r2, api);
await settle();
const page = r2.querySelector(".entree-page");
r2.querySelector(".mouse-btn").click();
await settle();
out = { vide, noTarget2: page.classList.contains("no-target"), sends: calls.filter((c) => c[0] === "input.send") };
stop2();
""")
        self.assertIn("Aucune machine pilotable : sur le PC, installez ccs-desktop et ajoutez ce serveur dans les paramètres de CCS",
                      out["vide"]["text"])
        self.assertTrue(out["vide"]["noTarget"])
        self.assertFalse(out["noTarget2"])
        self.assertEqual(len(out["sends"]), 1)
        self.assertEqual(out["sends"][0][1]["target"], "lp-work")
        self.assertEqual(out["sends"][0][1]["events"][0]["t"], "click")


@unittest.skipUnless(NODE, "node absent")
class PilotageTest(unittest.TestCase):
    def test_sortie(self):
        out = run(r"""
const P = await import("./pilotage.js");
const s = (key, code, o = { ctrlKey: true, altKey: true }) => P.estSortie({ key, code, ...o });
out = { azerty: s("q", "KeyA"), qwerty: s("Q", "KeyQ"), aAzerty: s("a", "KeyQ"), altGr: s("@", "KeyQ"),
  sansAlt: s("q", "KeyA", { ctrlKey: true, altKey: false }), autre: s("Delete", "Delete") };
""")
        self.assertEqual(out, {"azerty": True, "qwerty": True, "aAzerty": False, "altGr": True,
                               "sansAlt": False, "autre": False})

    def test_molette_et_tenus(self):
        out = run(r"""
const P = await import("./pilotage.js");
const t = P.creerTenus();
out = { cran: P.cransMolette(120), linux: P.cransMolette(-53), lignes: P.cransMolette(3, 1), petit: P.cransMolette(15),
  cumul: P.cransMolette(30, 0, 15),
  ev: [t.touche("MetaLeft", true), t.touche("MetaLeft", true), t.touche("KeyA", true), t.touche("KeyB", false),
    t.touche("KeyA", false), t.touche("Unidentified", true), t.bouton("left", true)],
  fin: t.relacher(), vide: t.relacher() };
""")
        self.assertEqual([out[k] for k in ("cran", "linux", "lignes", "petit", "cumul")],
                         [[1, 0], [-1, 0], [1, 0], [0, 15], [1, 5]])
        meta, a = {"t": "code", "code": "MetaLeft"}, {"t": "code", "code": "KeyA"}
        self.assertEqual(out["ev"], [meta | {"down": True}, None, a | {"down": True}, None, a | {"down": False}, None,
                                     {"t": "button", "button": "left", "down": True}])
        self.assertEqual(out["fin"], [meta | {"down": False}, {"t": "button", "button": "left", "down": False}])
        self.assertEqual(out["vide"], [])


@unittest.skipUnless(NODE, "node absent")
class SousOngletsTest(unittest.TestCase):
    def test_routes(self):
        out = run(r"""
out = { nomme: O.sousOnglet("clavier", "son"), retenu: O.sousOnglet("", "souris"), rien: O.sousOnglet("", ""),
  inconnu: O.sousOnglet("bidon", "son"), profond: O.sousOnglet("son/x"), mauvaisRetenu: O.sousOnglet("", "zzz"),
  adresses: O.SOUS_ONGLETS.map((o) => O.adresseSousOnglet(o.key)), cles: O.SOUS_ONGLETS.map((o) => o.key) };
""")
        self.assertEqual(out["cles"], ["reseau", "bureaux", "sante", "son", "pilotage", "clavier", "souris", "temporaire"])
        self.assertEqual(out["nomme"], "clavier")
        self.assertEqual(out["retenu"], "souris")
        self.assertEqual(out["rien"], "reseau")
        self.assertEqual(out["inconnu"], "reseau")
        self.assertEqual(out["profond"], "son")
        self.assertEqual(out["mauvaisRetenu"], "reseau")
        self.assertEqual(out["adresses"], ["#/reseau", "#/reseau/bureaux", "#/reseau/sante", "#/reseau/son", "#/reseau/pilotage",
                                           "#/reseau/clavier", "#/reseau/souris", "#/reseau/temporaire"])

    def test_montage(self):
        # Montage, changement de sous-onglet (un seul monté à la fois), mémoire et nettoyage.
        out = run(r"""
const api = { call: async (m) => (m === "input.list" ? { devices: [] } : m === "audio.list" ? { devices: [], streams: [] } : {}) };
const root = document.createElement("div");
const v = O.mountReseauOnglets(root, api, { sub: "son" });
await settle();
const sel = () => [...root.querySelectorAll(".net-subtabs .net-tab")].filter((b) => b.getAttribute("aria-selected") === "true").length;
const etape1 = { son: Boolean(root.querySelector(".son-page")), selected: sel(),
  tabs: root.querySelectorAll(".net-subtabs .net-tab").length };
v.route("clavier");
await settle();
const etape2 = { son: Boolean(root.querySelector(".son-page")), clavier: Boolean(root.querySelector(".kbd-live")),
  memoire: localStorage.getItem(O.ONGLET_CLE) };
root.querySelectorAll(".net-subtabs .net-tab")[6].click();
await settle();
const etape3 = { souris: Boolean(root.querySelector(".mouse-pad")), clavier: Boolean(root.querySelector(".kbd-live")),
  memoire: localStorage.getItem(O.ONGLET_CLE) };
v.cleanup();
out = { etape1, etape2, etape3 };
""")
        self.assertEqual(out["etape1"], {"son": True, "selected": 1, "tabs": 8})
        self.assertEqual(out["etape2"], {"son": False, "clavier": True, "memoire": "clavier"})
        self.assertEqual(out["etape3"], {"souris": True, "clavier": False, "memoire": "souris"})


class StatiqueTest(unittest.TestCase):
    def test_onglet_son_devenu_sous_onglet(self):
        app = (WEB / "app.js").read_text(encoding="utf-8")
        views = (WEB / "views.js").read_text(encoding="utf-8")
        sw = (WEB / "sw.js").read_text(encoding="utf-8")
        self.assertIn('if (name === "son") { name = "reseau"; rest = ["son"]; }', app)
        self.assertNotIn("son:", views)
        self.assertIn("mountReseauOnglets", views)
        for f in ("/reseau-onglets.js", "/entree.js", "/clavier.js", "/souris.js", "/pilotage.js", "/son.js"):
            self.assertIn(f'"{f}"', sw)


if __name__ == "__main__":
    unittest.main()
