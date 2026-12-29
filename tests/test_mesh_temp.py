"""Accès temporaire au réseau maillé (mesh_temp.py) et son script (web/temporaire.sh)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ccs_app import mesh_temp, network
from ccs_app.server import web


class FauxHeadscale:
    def __init__(self):
        self.nodes, self.calls, self.panne = [], [], False

    def entre(self, key_id="5", online=True):
        self.nodes.append({"id": 9, "name": "pc-x", "given_name": "pc-x", "ip_addresses": ["100.64.0.20"],
                           "online": online, "pre_auth_key": {"id": int(key_id)}})

    def __call__(self, argv, **_kw):
        self.calls.append(argv[1:3])
        if self.panne:
            return subprocess.CompletedProcess(argv, 1, "", "muet")
        out = {}
        if argv[1:3] == ["users", "list"]:
            out = [{"id": 1, "name": "charles"}]
        elif argv[1:3] == ["preauthkeys", "create"]:
            assert "--ephemeral" in argv and "--reusable" not in argv
            out = {"id": 5, "key": "hskey-auth-secret"}
        elif argv[1:3] == ["nodes", "list"]:
            out = self.nodes
        elif argv[1:3] == ["nodes", "delete"]:
            self.nodes = [n for n in self.nodes if str(n["id"]) != argv[4]]
        return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")


class Page:
    closed = False


class TempAccessTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "etat" / "temp.json"
        self.hs, self.t = FauxHeadscale(), 1000.0
        self.a = self.acces()
        self.page = Page()

    def acces(self):
        a = mesh_temp.TempAccess(run=self.hs, path=self.path, clock=lambda: self.t, now=lambda: self.t)
        a.watch = lambda: None          # les tours sont faits à la main
        return a

    async def test_entree_puis_page_fermee(self):
        r = await self.a.start(self.page, "pc-x")
        self.assertEqual((await self.a.state(self.page, r["id"]))["state"], "waiting")
        self.hs.nodes.append({"id": 1, "name": "autre", "pre_auth_key": {"id": 4}})
        self.hs.entre()
        e = await self.a.state(self.page, r["id"])
        self.assertEqual((e["state"], e["ip"]), ("online", "100.64.0.20"))
        self.a.forget(self.page)
        self.t += mesh_temp.GRACE_S - 1
        await self.a.sweep()
        self.assertEqual(len(self.hs.nodes), 2)
        self.t += 2
        await self.a.sweep()
        self.assertEqual([n["name"] for n in self.hs.nodes], ["autre"])
        self.assertEqual(json.loads(self.path.read_text()), {})
        self.assertEqual((await self.a.state(self.page, r["id"]))["state"], "ended")

    async def test_rechargement_reprend_l_acces(self):
        r = await self.a.start(self.page)
        self.hs.entre()
        self.a.forget(self.page)
        self.t += 10
        autre = Page()
        await self.a.state(autre, r["id"])
        self.t += 500
        await self.a.sweep()
        self.assertEqual(len(self.hs.nodes), 1)

    async def test_cle_annulee_avant_le_retrait(self):
        r = await self.a.start(self.page)
        self.hs.entre()
        self.hs.calls.clear()
        await self.a.stop(r["id"])
        self.assertEqual(self.hs.calls, [["preauthkeys", "expire"], ["nodes", "list"], ["nodes", "delete"]])

    async def test_headscale_muet_nouvel_essai(self):
        await self.a.start(self.page)
        self.hs.entre()
        self.a.forget(self.page)
        self.t += 60
        self.hs.panne = True
        with self.assertLogs("ccs_app.mesh_temp", "WARNING"):
            await self.a.sweep()
        self.assertEqual(len(self.a.items), 1)
        self.hs.panne = False
        self.t += 60
        await self.a.sweep()
        self.assertEqual((self.hs.nodes, self.a.items), ([], {}))

    async def test_redemarrage_du_pont(self):
        await self.a.start(self.page)
        self.hs.entre()
        self.assertNotIn("secret", self.path.read_text())      # la clé n'est jamais écrite
        neuf = self.acces()
        await neuf.sweep()
        self.assertEqual(len(self.hs.nodes), 1)
        self.t += mesh_temp.RESTART_GRACE_S + 1
        await neuf.sweep()
        self.assertEqual(self.hs.nodes, [])

    async def test_cle_expiree_et_depart_de_la_machine(self):
        r = await self.a.start(self.page)
        self.t += mesh_temp.KEY_TTL_S + 1
        self.assertEqual((await self.a.state(self.page, r["id"]))["state"], "expired")
        r = await self.a.start(self.page)
        self.hs.entre()
        await self.a.state(self.page, r["id"])
        self.hs.nodes.clear()
        self.assertEqual((await self.a.state(self.page, r["id"]))["state"], "ended")
        self.assertEqual(self.a.items, {})

    async def test_nombre_limite(self):
        for _ in range(mesh_temp.MAX_OPEN):
            await self.a.start(self.page)
        with self.assertRaises(network.NetworkError):
            await self.a.start(self.page)


class ScriptTest(unittest.TestCase):
    SCRIPT = Path(web.WEB_DIR) / "temporaire.sh"

    def test_syntaxe_et_refus(self):
        self.assertEqual(subprocess.run(["sh", "-n", self.SCRIPT]).returncode, 0)
        for args in ([], ["cle", "Pas Bon"], ["cle", "-x"], ["cle", "a;b"]):
            r = subprocess.run(["sh", self.SCRIPT, *args], capture_output=True, text=True, timeout=10)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("Erreur", r.stderr)


NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node absent")
class PageTest(unittest.TestCase):
    def test_page(self):
        from tests import test_web_reseau
        out = test_web_reseau.run(r"""
const T = await import("./temporaire.js");
globalThis.location ??= {}; location.origin = "https://ccs.exemple";
const appels = [];
let etat = { state: "waiting", name: "temp-1" };
const api = { on: () => () => {}, call: async (m, p) => { appels.push(m); return m === "network.temp_start" ? { id: "i1", key: "K", name: "temp-1" } : m === "network.temp_state" ? etat : {}; } };
const root = document.createElement("div");
const fin = T.mountTemporaire(root, api);
await settle();
const avant = appels.length;
root.querySelector("button.primary").click();
await settle();
const ligne = root.querySelector("code").textContent;
fin();
await settle();
out = { avant, ligne, appels };
""")
        self.assertEqual(out["avant"], 0)           # ouvrir la page ne crée aucune clé
        self.assertEqual(out["ligne"], "curl -fsSL https://ccs.exemple/temporaire.sh | sudo sh -s -- K temp-1")
        self.assertEqual(out["appels"], ["network.temp_start", "network.temp_stop"])


if __name__ == "__main__":
    unittest.main()
