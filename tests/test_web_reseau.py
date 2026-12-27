"""Onglet Réseau de la version web (reseau.js), dans node avec le faux DOM de tests/web_dom.mjs."""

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
const R = await import("./reseau.js");
let out = null;
"""


def run(body):
    tmp = Path(tempfile.mkdtemp(prefix="ccs-webnet-"))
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
class ReseauWebTest(unittest.TestCase):
    def test_formats(self):
        out = run(r"""
out = {
  lan: R.addrKind("192.168.0.12:41641"), pub: R.addrKind("84.46.246.202:41641"),
  mesh: R.addrKind("100.64.0.2:41641"), v6: R.addrKind("[2a02:c207::1]:41641"),
  b: R.bytes(1536), kind: [R.deviceKind({os: "iOS", name: "iphone"}), R.deviceKind({os: "android", name: "x"}),
    R.deviceKind({os: "linux", name: "srv-mawena-cloud"}), R.deviceKind({os: "linux", name: "lp-work"})],
  sum: R.summary({ self: {name: "a"}, peers: [{path: "lan", online: true}, {path: "relay", online: true}, {path: "offline", online: false}] }),
};
""")
        self.assertEqual(out["lan"]["kind"], "lan")
        self.assertEqual(out["pub"]["kind"], "public")
        self.assertEqual(out["mesh"]["kind"], "mesh")
        self.assertEqual(out["v6"], {"ip": "2a02:c207::1", "kind": "v6"})
        self.assertEqual(out["b"], "1,5 Ko")
        self.assertEqual(out["kind"], ["apple", "phone", "server", "laptop"])
        self.assertEqual(out["sum"], {"total": 4, "online": 3, "lan": 1, "direct": 0, "relay": 1})

    def test_page(self):
        out = run(r"""
const calls = [];
const status = { url: "https://network.mawena.cloud", domain: "mesh.mawena.cloud", installed: true, server: true,
  state: "Running", self: { name: "srv-mawena-cloud", os: "linux", ips: ["100.64.0.1"], online: true, path: "self", addrs: [] },
  peers: [{ name: "lp-work", os: "linux", ips: ["100.64.0.2"], online: true, path: "lan",
            endpoint: "192.168.0.10:41641", addrs: ["192.168.0.10:41641", "41.1.2.3:41641"], rx: 2048, tx: 10 }],
  nodes: [{ name: "pixel", host: "pixel", ips: ["100.64.0.3"], online: false }] };
const api = { call: async (m, p) => { calls.push(m); if (m === "network.ping") return { ok: true, path: "lan", via: "192.168.0.10:41641", ms: 3 }; return status; } };
const root = document.createElement("div");
const stop = R.mountReseau(root, api);
await settle();
const cards = [...root.querySelectorAll(".net-card")];
const ping = cards[1].querySelector(".net-actions button");
ping.click();
await settle();
out = { calls, cards: cards.length, names: [...root.querySelectorAll(".net-card h3")].map((n) => n.textContent),
  text: root.textContent, tabs: root.querySelectorAll(".net-tab").length };
stop();
""")
        self.assertEqual(out["cards"], 3)
        self.assertEqual(out["names"], ["srv-mawena-cloud", "lp-work", "pixel"])
        self.assertIn("network.ping", out["calls"])
        self.assertIn("3 ms", out["text"])
        self.assertIn("Réseau local", out["text"])
        self.assertEqual(out["tabs"], 3)

    def test_refresh_keeps_add_tab(self):
        # Le rafraîchissement ne doit ni ramener l'onglet sur « PC Linux » ni effacer la ligne générée.
        out = run(r"""
const status = { url: "https://network.mawena.cloud", installed: true, server: true, state: "Running",
  self: { name: "srv-mawena-cloud", os: "linux", ips: ["100.64.0.1"], online: true, path: "self", addrs: [] }, peers: [], nodes: [] };
const api = { call: async (m) => m === "network.key" ? { linux: ["echo inscrire"] } : status };
const root = document.createElement("div");
const stop = R.mountReseau(root, api);
await settle();
root.querySelector(".net-tab-body .primary").click();
await settle();
const line = root.querySelector(".net-code") !== null;
root.querySelectorAll(".net-tab")[1].click();
document.dispatchEvent(new Event("visibilitychange"));
await settle();
out = { line, selected: [...root.querySelectorAll(".net-tab")].map((b) => b.getAttribute("aria-selected")) };
stop();
""")
        self.assertTrue(out["line"])
        self.assertEqual(out["selected"], ["false", "true", "false"])

    def test_accounts_consent(self):
        out = run(r"""
const calls = [];
const status = { url: "https://network.mawena.cloud", domain: "mesh.mawena.cloud", installed: true, server: true,
  state: "Running", self: { name: "vps", ips: ["100.64.0.1"], online: true, path: "self" }, nodes: [],
  peers: ["neuf", "ok", "tel"].map((name) => ({ name, ips: ["100.64.0.8"], online: true, path: "direct", os: "linux" })),
  loads: { ok: { cores: 4, load: 1, mem_used: 2 ** 30, mem_total: 4 * 2 ** 30 } },
  accounts: { neuf: { state: "pending" }, ok: { state: "approved", synced_at: 1766660000 } } };
const api = { call: async (m, p) => { calls.push([m, p]); return m === "network.status" ? status : {}; } };
const root = document.createElement("div");
const stop = R.mountReseau(root, api);
await settle();
const text = [...root.querySelectorAll(".net-accounts")].map((n) => n.textContent);
root.querySelector(".net-accounts.pending button").click();
await settle();
const before = calls.filter(([m]) => m === "network.accounts").length;
[...document.querySelectorAll("button")].find((b) => b.textContent === "Partager").click();
await settle();
out = { loads: [...root.querySelectorAll(".net-compute")].map((n) => n.textContent), text, before, sent: calls.filter(([m]) => m === "network.accounts").map(([, p]) => p) };
stop();
""")
        self.assertEqual(len(out["text"]), 2)                    # rien sur le téléphone
        self.assertEqual(len(out["loads"]), 1)
        self.assertIn("0,25/cœur", out["loads"][0])
        self.assertIn("Demande tes comptes", out["text"][0])
        self.assertIn("Comptes à jour", out["text"][1])
        self.assertEqual((out["before"], out["sent"]), (0, [{"name": "neuf", "active": True}]))

    def test_approve_link(self):
        out = run(r"""
const I = await import("./reseau-inscrire.js");
const calls = [];
const api = { call: async (m, p) => { calls.push([m, p.key]); return { name: "lp-neuf" }; } };
const cle = "hskey-authreq-abcDEF1234";
const refus = I.proposerInscription(api, cle);
await settle();
const text = document.body.textContent;
[...document.querySelectorAll("button")].find((b) => b.textContent === "Annuler").click();
const non = await refus;
const accord = I.proposerInscription(api, cle);
await settle();
[...document.querySelectorAll("button")].find((b) => b.textContent === "Ajouter").click();
const oui = await accord;
const mauvais = await I.proposerInscription(api, "<b>x</b>");
out = { code: I.codeCourt(cle), shown: text.includes("CDEF-1234"), non, oui, mauvais, calls };
""")
        self.assertEqual(out["code"], "CDEF-1234")          # même règle que mesh_join.short_code
        self.assertTrue(out["shown"])
        self.assertEqual((out["non"], out["oui"], out["mauvais"]), (False, True, False))
        self.assertEqual(out["calls"], [["network.register", "hskey-authreq-abcDEF1234"]])


if __name__ == "__main__":
    unittest.main()


SON_PRELUDE = r"""
import { installDom, settle } from "./web_dom.mjs";
installDom();
const S = await import("./son.js");
const R = await import("./reseau.js");
let out = null;
"""


@unittest.skipUnless(NODE, "node absent")
class SonTest(unittest.TestCase):
    def run_son(self, body):
        global PRELUDE
        old, PRELUDE = PRELUDE, SON_PRELUDE
        try:
            return run(body)
        finally:
            PRELUDE = old

    def test_choix_et_envoi(self):
        out = self.run_son(r"""
const devices = [
  { device: "iphone", label: "iPhone de Charles", ip: "100.64.0.4", play: true, capture: true, system: "ios" },
  { device: "lp-work", label: "PC du bureau", ip: "100.64.0.2", play: true, capture: true, system: "linux" },
  { device: "web", label: "Web", ip: "100.64.0.9", play: false, capture: false, system: "web" },
];
const calls = [];
const api = { call: async (m, p) => { calls.push([m, p]); return m === "audio.list"
  ? { devices, streams: [{ stream: "a1", source: "iphone", target: "lp-work" }] } : { stream: "a2" }; } };
const son = S.createSon(api, R.icon);
document.body.append(son.box);
const stop = son.start();
await settle();
const text = son.box.textContent;
const send = [...son.box.querySelectorAll("button")].find((b) => b.textContent.includes("Envoyer"));
send.click();
await settle();
stop();
out = { text, abilities: S.abilities(devices[2]), outs: S.choices(devices).outputs.length,
        sent: calls.find((c) => c[0] === "audio.send") };
""")
        self.assertIn("iPhone de Charles → PC du bureau", out["text"])
        self.assertIn("joue · capte", out["text"])
        self.assertEqual(out["abilities"], "—")
        self.assertEqual(out["outs"], 2)
        self.assertEqual(out["sent"][1], {"source": "iphone", "target": "lp-work"})

    def test_lecteurs(self):
        out = self.run_son(r"""
const vlc = { id: "vlc", name: "VLC", status: "Playing", title: "Titre", artist: "Artiste",
              volume: 40, can_seek: true, can_next: true, can_prev: false, can_play: true, can_pause: true };
const devices = [
  { device: "lp-work", label: "PC du bureau", ip: "100.64.0.2", play: true, capture: true, system: "linux", players: [vlc] },
  { device: "iphone", label: "iPhone", ip: "100.64.0.4", play: true, capture: false, system: "ios" },
];
const calls = [];
const api = { call: async (m, p) => { calls.push([m, p]); return m === "audio.list" ? { devices, streams: [] } : { ok: true }; } };
const root = document.createElement("div");
document.body.append(root);
// Comme app.js : le 3e argument est le contexte de la vue, pas une fonction pour les icônes.
const stop = S.mountSon(root, api, { user: "charles", banner: null, sub: null });
await settle();
const text = root.textContent;
const buttons = [...root.querySelectorAll("button")];
const by = (t) => buttons.find((b) => b.getAttribute("title") === t);
by("Pause").click();
by("Avancer de 10 s").click();
await settle();
const vol = root.querySelector("input");
vol.value = "70";
vol.dispatchEvent(new Event("change"));
await settle();
stop();
out = { text, prevDisabled: !!by("Précédent").disabled, ctl: calls.filter((c) => c[0] === "audio.control").map((c) => c[1]),
        sections: [...root.querySelectorAll("h2")].map((h) => h.textContent) };
""")
        self.assertIn("Artiste — Titre", out["text"])
        self.assertIn("PC du bureau", out["text"])
        self.assertEqual(out["sections"], ["Son partagé", "Lecteurs"])
        self.assertTrue(out["prevDisabled"])
        self.assertEqual(out["ctl"], [
            {"device": "lp-work", "player": "vlc", "command": "toggle"},
            {"device": "lp-work", "player": "vlc", "command": "seek", "value": 10},
            {"device": "lp-work", "player": "vlc", "command": "volume", "value": 70}])


@unittest.skipUnless(NODE, "node absent")
class BureauxWebTest(unittest.TestCase):
    def test_classement_et_adresse(self):
        out = run(r"""
const B = await import("./bureaux.js");
const d = (name, o = {}) => ({ name, os: "linux", online: true, ...o });
const c = B.classer({ self: d("vps"), peers: [d("pc"), d("sans"), d("loin", { online: false }), d("pixel", { os: "android" }), d("../x")] },
  { pc: { systeme: "Ubuntu" }, vps: { systeme: "Ubuntu" }, pixel: {} });
out = { prets: c.prets.map((x) => x.name), sans: c.sans.map((x) => x.name), eteints: c.eteints.map((x) => x.name),
  noms: ["bureaux/pc", "bureaux", "bureaux/..", "bureaux/PC", ""].map(B.nomDansAdresse) };
""")
        self.assertEqual(out, {"prets": ["vps", "pc"], "sans": ["sans"], "eteints": ["loin"], "noms": ["pc", "", "", "", ""]})

    def test_ouvrir_et_revenir(self):
        out = run(r"""
globalThis.location = { hash: "", replace(h) { this.hash = h; } };
globalThis.window ||= globalThis; window.scrollY = 0;
globalThis.fetch = async () => ({ ok: true, json: async () => ({ bureaux: { pc: { systeme: "Ubuntu <b>", ecran_reel: true } } }) });
const B = await import("./bureaux.js");
const root = document.createElement("div");
const api = { call: async () => ({ self: null, peers: [{ name: "pc", os: "linux", online: true }] }) };
const v = B.mountBureaux(root, api, { sub: "bureaux" });
await settle();
const carte = root.querySelector(".bureau-carte");
const texte = carte.textContent;
carte.click();
const src = root.querySelector("iframe").getAttribute("src");
const adresse = location.hash;
v.route("bureaux");
await settle();
out = { texte, src, adresse, retour: Boolean(root.querySelector(".bureau-carte")), cadre: Boolean(root.querySelector("iframe")) };
v.cleanup();
""")
        self.assertIn("Ubuntu <b>", out["texte"])
        self.assertEqual((out["src"], out["adresse"]), ("/bureau/pc/", "#/reseau/bureaux/pc"))
        self.assertEqual((out["retour"], out["cadre"]), (True, False))
