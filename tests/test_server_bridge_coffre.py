"""Pont : coffre-fort (`coffre.*`), demande d'ouverture d'une commande, expiration, avis ntfy avec
« Révoquer », réponse automatique à `ccs root`, relais d'un second pont. Scrypt réduit ; aucun
vrai sudo, service ni réseau."""

import asyncio
import logging
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import coffre
from ccs_app import root_keeper as rk
from ccs_app.server import bridge, bridge_coffre, bridge_root, rpc

from tests.test_server_bridge_root import GOOD, SETTINGS, FakeListener, decode, verify

N = 16
MAITRE = "Maitre-Du-Coffre-77"
SECRET = "jeton-tres-secret-31415"


class CoffreBridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-coffre-bridge-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp})
        env.start()
        self.addCleanup(env.stop)
        self.sent = []
        FakeListener.made = []

    def gardien(self, **kw):
        return bridge_coffre.Gardien(n=N, path=Path(self.tmp) / "coffre.vault",
                                     journal=Path(self.tmp) / "coffre.journal", **kw)

    async def make_bridge(self, name, show_content=True, with_root=False, distant=None,
                          fetch_distant=None, **gkw):
        b = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        s = {"phone": dict(SETTINGS["phone"], show_content=show_content),
             "coffre": {"distant": distant or ""}}
        common = dict(run=lambda work: work(), urlopen=self.urlopen, listener_factory=FakeListener,
                      load_settings=lambda: s)
        root = None
        if with_root:
            root = bridge_root.RootApi(b, keeper=rk.Keeper(machine="vps", verify=verify), **common)
        api = bridge_coffre.CoffreApi(b, gardien=self.gardien(**gkw), root=root,
                                      fetch_distant=fetch_distant, **common)
        sock = Path(self.tmp) / f"{name}.sock"
        await b.start(sock)
        if root is not None:
            await root.start()
        await api.start()
        self.addAsyncCleanup(b.stop)
        c = rpc.RpcClient()
        await c.connect_unix(sock)
        self.addAsyncCleanup(c.close)
        await c.call("hello")
        c.got = []
        c.on_event = lambda ev, data: c.got.append((ev, data))
        return b, api, c

    def urlopen(self, req, timeout=None):
        self.sent.append(req)

        class Resp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        return Resp()

    async def wait_for(self, c, name, n=1):
        for _ in range(300):
            if len([e for e, _ in c.got if e == name]) >= n:
                return [d for e, d in c.got if e == name]
            await asyncio.sleep(0.01)
        self.fail(f"événement {name} absent : {c.got}")

    def fetch(self, noms, commande, timeout=10):
        return asyncio.ensure_future(asyncio.to_thread(coffre.fetch, noms, commande, "cli", timeout))

    async def test_rpc_flow(self):
        _b, api, c = await self.make_bridge("a")
        self.assertTrue(api.owner)
        with self.assertLogs("ccs", level=logging.DEBUG) as logs:
            st = await c.call("coffre.status")
            self.assertEqual((st["initialise"], st["ouvert"]), (False, False))
            self.assertEqual(await c.call("coffre.creer", maitre="court"),
                             {"ok": False, "error": "court"})
            self.assertEqual(await c.call("coffre.creer", maitre=MAITRE), {"ok": True})
            await self.wait_for(c, "coffre.unlocked")
            self.assertEqual(await c.call("coffre.ajouter", nom="api", type="jeton", valeur=SECRET,
                                          identifiant="moi"), {"ok": True})
            await self.wait_for(c, "coffre.changed", 2)
            lst = await c.call("coffre.lister")
            self.assertEqual([e["nom"] for e in lst["entrees"]], ["api"])
            self.assertNotIn(SECRET, repr(lst))
            self.assertEqual(await c.call("coffre.reveler", nom="api"), {"valeur": SECRET})
            self.assertEqual(await c.call("coffre.reveler", nom="zz"),
                             {"ok": False, "error": "inconnu"})
            self.assertEqual(await c.call("coffre.fermer"), {"had": True})
            self.assertEqual((await self.wait_for(c, "coffre.locked"))[0], {"reason": "fermer"})
            self.assertEqual(await c.call("coffre.lister"), {"error": "ferme", "entrees": []})
            self.assertEqual(await c.call("coffre.ouvrir", maitre="Mauvais-maitre-1"),
                             {"ok": False, "error": "maitre"})
            self.assertEqual(await c.call("coffre.ouvrir", maitre=MAITRE), {"ok": True})
            st = await c.call("coffre.status")
            self.assertTrue(st["ouvert"])
            self.assertEqual(st["nb"], 1)
            self.assertGreater(st["restant"], 3500)
            self.assertEqual(await c.call("coffre.changer", ancien="Faux-maitre-00",
                                          nouveau="Autre-Maitre-88"), {"ok": False, "error": "maitre"})
            self.assertEqual(await c.call("coffre.changer", ancien=MAITRE, nouveau="Autre-Maitre-88"),
                             {"ok": True})
            self.assertEqual(await c.call("coffre.supprimer", nom="api"), {"ok": True})
            self.assertEqual(await c.call("coffre.supprimer", nom="api"),
                             {"ok": False, "error": "inconnu"})
            api.gardien.fermer()
            self.assertEqual(await c.call("coffre.ouvrir", maitre="Autre-Maitre-88"), {"ok": True})
            j = (await c.call("coffre.journal", limite=50))["journal"]
            actions = [r["action"] for r in j]
            for a in ("ouvert", "ferme", "ajoute", "supprime", "revele", "echec"):
                self.assertIn(a, actions)
            with self.assertRaises(rpc.RpcError):
                await api.dispatch("inexistante", {})
        text = "\n".join(logs.output) + repr(c.got) + repr(j)
        for secret in (SECRET, MAITRE, "Autre-Maitre-88", "Mauvais-maitre-1"):
            self.assertNotIn(secret, text)
        self.assertEqual(self.sent, [])              # aucune commande : aucun avis

    async def test_command_waits_for_unlock(self):
        _b, api, c = await self.make_bridge("a")
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.ajouter", nom="api", type="jeton", valeur=SECRET)
        await c.call("coffre.fermer")
        with self.assertLogs("ccs", level=logging.DEBUG) as logs:
            task = self.fetch(["api"], "curl -H token")
            ask = (await self.wait_for(c, "coffre.ask"))[0]
            self.assertEqual(set(ask), {"id", "noms", "commande", "expires_at"})
            self.assertEqual((ask["noms"], ask["commande"]), (["api"], "curl -H token"))
            self.assertTrue(api.gardien.busy())
            self.assertEqual(self.sent[0].data.decode(), "Ouvrir le coffre pour curl -H token (api)")
            self.assertEqual(self.sent[0].headers["Click"], "ccs://coffre")
            self.assertEqual(await c.call("coffre.ouvrir", maitre=MAITRE, id=ask["id"]), {"ok": True})
            vals, code = await task
            self.assertIsNone(code)
            self.assertEqual(bytes(vals["api"]), SECRET.encode())
            coffre.wipe(vals["api"])
            self.assertEqual((await self.wait_for(c, "coffre.resolved"))[0],
                             {"id": ask["id"], "ok": True})
            used = (await self.wait_for(c, "coffre.used"))[0]
            self.assertEqual(set(used), {"nom", "commande", "source", "at"})
            self.assertEqual((used["nom"], used["source"]), ("api", "cli"))
            # avis d'usage avec « Révoquer »
            req = self.sent[-1]
            self.assertEqual(req.data.decode(), "« api » utilisé par : curl -H token")
            actions = decode(req.headers["Actions"])
            self.assertIn("Révoquer", actions)
            m = re.search(r"body=revoke (\S+) (\S+),", actions)
            listener = FakeListener.made[0]
            # coffre ouvert : réponse immédiate ; entrée absente : refusée
            vals, _ = await asyncio.to_thread(coffre.fetch, ["api"], "env", "cli", 5)
            coffre.wipe(vals["api"])
            self.assertEqual(await asyncio.to_thread(coffre.fetch, ["zz"], "x", "cli", 5),
                             (None, "inconnu"))
            self.assertEqual(await asyncio.to_thread(coffre.fetch, ["a b"], "x", "cli", 5),
                             (None, "nom"))
            listener.on_body(f"revoke {m.group(1)} mauvais")
            await asyncio.sleep(0.02)
            self.assertTrue(api.gardien.ouvert())
            listener.on_body(f"revoke {m.group(1)} {m.group(2)}")
            self.assertEqual((await self.wait_for(c, "coffre.locked", 2))[-1], {"reason": "revoke"})
            self.assertTrue(listener.stopped)
            # socket : statut, liste et fermeture par `ccs coffre`
            st = await asyncio.to_thread(coffre.request, "status")
            self.assertFalse(st["ouvert"])
        text = "\n".join(logs.output) + repr(c.got)
        self.assertNotIn(SECRET, text)
        for r in self.sent:
            self.assertNotIn(SECRET, r.data.decode())
            self.assertNotIn(SECRET, repr(r.headers))

    async def test_refus_et_contenu_cache(self):
        _b, api, c = await self.make_bridge("a", show_content=False)
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.fermer")
        task = self.fetch(["api"], "curl x")
        ask = (await self.wait_for(c, "coffre.ask"))[0]
        self.assertEqual(self.sent[0].data.decode(), "Une commande attend l'ouverture du coffre")
        self.assertEqual(await c.call("coffre.refuser", id="autre"),
                         {"ok": False, "error": "introuvable"})
        self.assertEqual(await c.call("coffre.refuser", id=ask["id"]), {"ok": True})
        self.assertEqual(await task, (None, "refuse"))
        self.assertEqual((await self.wait_for(c, "coffre.resolved"))[0], {"id": ask["id"], "ok": False})
        self.assertFalse(api.gardien.busy())

    async def test_sans_coffre_et_delai(self):
        _b, _api, c = await self.make_bridge("a", ask_timeout=0.1)
        self.assertEqual(await asyncio.to_thread(coffre.fetch, ["api"], "x", "cli", 5), (None, "absent"))
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.fermer")
        self.assertEqual(await self.fetch(["api"], "x"), (None, "refuse"))

    async def test_expiration(self):
        now = [1000.0]
        _b, api, c = await self.make_bridge("a", clock=lambda: now[0], keep_s=0.05)
        await c.call("coffre.creer", maitre=MAITRE)
        self.assertEqual((await self.wait_for(c, "coffre.locked"))[0], {"reason": "expired"})
        self.assertIsNone(api.gardien.coffre)
        # horloge passée sans minuterie
        await c.call("coffre.ouvrir", maitre=MAITRE)
        if api.gardien._expiry is not None:    # la minuterie de 50 ms peut déjà avoir sonné
            api.gardien._expiry.cancel()
        now[0] += 10
        self.assertFalse((await c.call("coffre.status"))["ouvert"])

    async def test_root_donne_par_appareil_est_range_dans_le_coffre(self):
        _b, api, c = await self.make_bridge("a", with_root=True)
        await c.call("coffre.creer", maitre=MAITRE)
        task = asyncio.ensure_future(asyncio.to_thread(rk.fetch_password, "apt update", 10))
        asks = await self.wait_for(c, "root.ask")
        self.assertEqual(await c.call("root.answer", id=asks[-1]["id"], password=GOOD), {"ok": True})
        (await task).wipe()
        for _ in range(100):
            if "root@vps" in api.gardien.coffre:
                break
            await asyncio.sleep(0.01)
        self.assertIn("root@vps", api.gardien.coffre)
        self.assertEqual(bytes(api.gardien.coffre.valeur("root@vps")), GOOD.encode())

    async def test_mode_permanent_s_ouvre_seul_et_ne_expire_pas(self):
        cle = Path(self.tmp) / "coffre.key"
        with mock.patch.object(coffre, "cle_appareil_path", return_value=cle):
            _b, api, c = await self.make_bridge("a")
            await c.call("coffre.creer", maitre=MAITRE)
            self.assertEqual(await c.call("coffre.permanent", actif=True), {"ok": True})
            st = await c.call("coffre.status")
            self.assertTrue(st["permanent"])
            self.assertIsNone(st["restant"])
            api.gardien.fermer()
            self.assertFalse((await c.call("coffre.status"))["ouvert"])
            self.assertTrue(await api.gardien.ouvrir_auto())
            self.assertTrue((await c.call("coffre.status"))["ouvert"])
            self.assertEqual(await c.call("coffre.permanent", actif=False), {"ok": True})
            api.gardien.fermer()
            self.assertFalse(await api.gardien.ouvrir_auto())

    async def test_valeur_absente_demandee_puis_rangee(self):
        _b, api, c = await self.make_bridge("a")
        await c.call("coffre.creer", maitre=MAITRE)
        with self.assertLogs("ccs", level=logging.DEBUG) as logs:
            task = asyncio.ensure_future(asyncio.to_thread(
                coffre.fetch, ["site"], "curl ex.org", "cli", 10, demander=True, type_="jeton"))
            ask = (await self.wait_for(c, "coffre.ask"))[0]
            self.assertEqual((ask["type"], ask["nom"], ask["noms"], ask["commande"], ask["source"],
                              ask["entree"]), ("valeur", "site", ["site"], "curl ex.org", "cli", "jeton"))
            self.assertEqual((await c.call("coffre.status"))["demande"], ask)
            self.assertEqual(self.sent[-1].data.decode(), "Valeur de « site » demandée par : curl ex.org")
            self.assertEqual(await c.call("coffre.fournir", id="autre", valeur=SECRET),
                             {"ok": False, "error": "introuvable"})
            self.assertEqual(await c.call("coffre.fournir", id=ask["id"], valeur=""),
                             {"ok": False, "error": "valeur"})
            self.assertEqual(await c.call("coffre.fournir", id=ask["id"], valeur=SECRET,
                                          identifiant="moi"), {"ok": True})
            vals, code = await task
            self.assertEqual((bytes(vals["site"]), code), (SECRET.encode(), None))
            self.assertEqual((await self.wait_for(c, "coffre.resolved"))[-1], {"id": ask["id"], "ok": True})
            entree = (await c.call("coffre.lister"))["entrees"][0]
            self.assertEqual((entree["type"], entree["identifiant"]), ("jeton", "moi"))
            # rangée : plus jamais redemandée
            vals, _ = await self.fetch(["site"], "curl ex.org")
            self.assertEqual(bytes(vals["site"]), SECRET.encode())
            self.assertEqual(len([1 for e, _d in c.got if e == "coffre.ask"]), 1)
            j = (await c.call("coffre.journal", limite=50))["journal"]
        text = "\n".join(logs.output) + repr(c.got) + repr(j) + repr([r.data for r in self.sent])
        text += repr([r.headers for r in self.sent])
        self.assertNotIn(SECRET, text)
        self.assertFalse(api.gardien.busy())

    async def test_valeur_refusee_delai_et_fermeture(self):
        _b, api, c = await self.make_bridge("a", show_content=False)
        await c.call("coffre.creer", maitre=MAITRE)
        ask_fetch = lambda nom: asyncio.ensure_future(asyncio.to_thread(
            coffre.fetch, [nom], "x", "cli", 10, demander=True))
        task = ask_fetch("a1")
        ask = (await self.wait_for(c, "coffre.ask"))[-1]
        self.assertEqual(self.sent[-1].data.decode(), "Une commande demande un secret")
        self.assertEqual(await c.call("coffre.refuser", id=ask["id"]), {"ok": True})
        self.assertEqual(await task, (None, "refuse"))
        task = ask_fetch("a2")
        await self.wait_for(c, "coffre.ask", 2)
        await c.call("coffre.fermer")                       # fermé pendant la demande
        self.assertEqual(await task, (None, "refuse"))
        self.assertFalse(api.gardien.busy())
        api.gardien.ask_timeout = 0.1
        await c.call("coffre.ouvrir", maitre=MAITRE)
        self.assertEqual(await ask_fetch("a3"), (None, "refuse"))
        self.assertFalse(api.gardien.busy())
        self.assertNotIn("a3", api.gardien.coffre)
        # sans `demander`, et pour un mot de passe root : rien n'est demandé
        avant = len([1 for e, _d in c.got if e == "coffre.ask"])
        self.assertEqual(await self.fetch(["a4"], "x"), (None, "inconnu"))
        self.assertEqual(await ask_fetch("root@vps"), (None, "inconnu"))
        self.assertEqual(len([1 for e, _d in c.got if e == "coffre.ask"]), avant)

    async def test_demander_range_sans_rendre_la_valeur(self):
        _b, _api, c = await self.make_bridge("a")
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.fermer")
        op = lambda: asyncio.ensure_future(asyncio.to_thread(
            coffre.request, "demander", 10, nom="wifi", type="motdepasse",
            commande="ccs coffre demander wifi", source="cli", note="box du salon"))
        task = op()
        ask = (await self.wait_for(c, "coffre.ask"))[-1]        # d'abord l'ouverture
        self.assertNotIn("type", ask)
        await c.call("coffre.ouvrir", maitre=MAITRE, id=ask["id"])
        ask = (await self.wait_for(c, "coffre.ask", 2))[-1]     # puis la valeur
        self.assertEqual((ask["type"], ask["note"]), ("valeur", "box du salon"))
        await c.call("coffre.fournir", id=ask["id"], valeur=SECRET)
        res = await task
        self.assertEqual(res, {"ok": True, "existe": False})
        self.assertEqual(await op(), {"ok": True, "existe": True})

    async def test_root_answered_from_coffre(self):
        _b, api, c = await self.make_bridge("a", with_root=True)
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.ajouter", nom="root@vps", type="root", valeur=GOOD)
        with self.assertLogs("ccs", level=logging.DEBUG) as logs:
            secret = await asyncio.to_thread(rk.fetch_password, "apt update", 10)
            self.assertIsNotNone(secret)
            secret.wipe()
            used = (await self.wait_for(c, "coffre.used"))[0]
            self.assertEqual((used["nom"], used["commande"], used["source"]),
                             ("root@vps", "apt update", "root"))
            self.assertTrue(api.root.keeper.kept())
        self.assertNotIn(GOOD, "\n".join(logs.output) + repr(c.got))
        # mauvais mot de passe dans le coffre : sudo le refuse, la demande reste ouverte
        api.root.keeper.forget()
        await c.call("coffre.supprimer", nom="root@vps")
        await c.call("coffre.ajouter", nom="root", type="root", valeur="faux-mot-de-passe")
        task = asyncio.ensure_future(asyncio.to_thread(rk.fetch_password, "reboot", 10))
        asks = await self.wait_for(c, "root.ask", 2)
        rid = asks[-1]["id"]
        for _ in range(100):
            if any(r["action"] == "echec" and r["nom"] == "root"
                   for r in coffre.lire_journal(20, api.gardien.journal_path)):
                break
            await asyncio.sleep(0.01)
        else:
            self.fail("échec non journalisé")
        self.assertEqual(await c.call("root.answer", id=rid, password=GOOD), {"ok": True})
        (await task).wipe()

    async def test_root_not_answered_when_closed(self):
        _b, api, c = await self.make_bridge("a", with_root=True)
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.ajouter", nom="root", type="root", valeur=GOOD)
        await c.call("coffre.fermer")
        task = asyncio.ensure_future(asyncio.to_thread(rk.fetch_password, "apt update", 10))
        ask = (await self.wait_for(c, "root.ask"))[0]
        await asyncio.sleep(0.05)
        self.assertFalse(api.root.keeper.kept())
        self.assertEqual(await c.call("root.answer", id=ask["id"], password=GOOD), {"ok": True})
        (await task).wipe()

    async def test_root_answered_from_remote_coffre(self):
        calls = []

        def fake(machine, noms, commande, source):
            calls.append((machine, list(noms), commande, source))
            if noms == ["root@vps"]:
                return {"root@vps": bytearray(GOOD.encode())}, None
            return None, "inconnu"

        with mock.patch.object(rk, "machine_name", return_value="lp-work"):
            _b, api, c = await self.make_bridge("a", with_root=True, distant="vps-mesh",
                                                fetch_distant=fake)
            with self.assertLogs("ccs", level=logging.DEBUG) as logs:
                secret = await asyncio.to_thread(rk.fetch_password, "apt update", 10)
                self.assertIsNotNone(secret)
                secret.wipe()
            self.assertTrue(api.root.keeper.kept())
        self.assertEqual(calls[0], ("vps-mesh", ["root@lp-work"], "apt update", "root:lp-work"))
        self.assertEqual(calls[1][1], ["root@vps"])
        self.assertNotIn(GOOD, "\n".join(logs.output) + repr(c.got))

    async def test_root_remote_coffre_ignored_when_same_machine(self):
        called = []
        _b, api, c = await self.make_bridge(
            "a", with_root=True, distant="vps",
            fetch_distant=lambda *a: called.append(a) or (None, "inconnu"))
        task = asyncio.ensure_future(asyncio.to_thread(rk.fetch_password, "apt update", 10))
        ask = (await self.wait_for(c, "root.ask"))[0]
        await asyncio.sleep(0.05)
        self.assertEqual(called, [])
        self.assertEqual(await c.call("root.answer", id=ask["id"], password=GOOD), {"ok": True})
        (await task).wipe()

    async def test_root_remote_coffre_lp_work_counts_as_empty(self):
        for name in ("lp-work", "pc-bureau"):
            _b, api, _c = await self.make_bridge(name, distant=name)
            self.assertIsNone(api._coffre_distant(), name)

    async def test_second_bridge_relays(self):
        _b1, api1, c1 = await self.make_bridge("a")
        _b2, api2, c2 = await self.make_bridge("b")
        self.assertTrue(api1.owner)
        self.assertFalse(api2.owner)
        await asyncio.sleep(0.05)                           # le relais s'abonne
        self.assertEqual(await c2.call("coffre.creer", maitre=MAITRE), {"ok": True})
        await self.wait_for(c2, "coffre.unlocked")
        self.assertEqual(await c2.call("coffre.ajouter", nom="api", type="jeton", valeur=SECRET),
                         {"ok": True})
        self.assertEqual(await c2.call("coffre.reveler", nom="api"), {"valeur": SECRET})
        self.assertTrue(api1.gardien.ouvert())
        self.assertEqual(await c2.call("coffre.fermer"), {"had": True})
        await self.wait_for(c1, "coffre.locked")
        await self.wait_for(c2, "coffre.locked")
        self.assertFalse((await c2.call("coffre.status"))["ouvert"])

    async def test_stop_wipes(self):
        b, api, c = await self.make_bridge("a")
        await c.call("coffre.creer", maitre=MAITRE)
        await c.call("coffre.fermer")
        task = self.fetch(["api"], "x")
        await self.wait_for(c, "coffre.ask")
        self.assertTrue(api.gardien.busy())
        await b.stop()
        self.assertEqual(await task, (None, "refuse"))
        self.assertIsNone(api.gardien.coffre)
        self.assertFalse(os.path.exists(api.server.path))

    def test_build_registers_methods(self):
        b = bridge.build("alice", None, local=True, start_daemon=False, install_claude=False)
        for m in bridge_coffre.METHODS:
            self.assertIn(f"coffre.{m}", b.handlers())
        self.assertIs(b.hubs["coffre"].root, b.hubs["root"])


if __name__ == "__main__":
    unittest.main()
