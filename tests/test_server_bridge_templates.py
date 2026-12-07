"""Pont : modèles de chat (`templates.*`, phase 75) : stockage, validation, lancement avec le
message de départ, id inconnu, machine distante et bascule de compte."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import core
from ccs_app.server import bridge, bridge_chat, bridge_pilot, bridge_templates, rpc
from tests.helpers import make_home


class FakeConn:
    def __init__(self):
        self.peer = {"ok": True}
        self.closed = False

    async def push(self, name, data):
        pass


class FakePilot:
    """À la place de `PilotApi` : machines connues, ouverture et appels distants notés."""

    def __init__(self, active="perso"):
        self.started, self.calls, self.active = [], [], active

    async def _machine_list(self):
        return [{"id": "vps", "name": "Serveur", "online": True, "local": True},
                {"id": "pc", "name": "lp-work", "online": True, "local": False},
                {"id": "lp-home", "name": "lp-home", "online": False, "local": False}]

    async def _start_on(self, conn, m, cwd, message, options):
        self.started.append((m["id"], cwd, message, options))
        return {"done": True, "chat_id": "c-1", "cwd": cwd, "project": "CCS",
                "sent": bool(message), "machine": m["id"], "machine_name": m["name"]}

    async def _call(self, machine_id, method, **params):
        self.calls.append((machine_id, method, params))
        if method == "accounts.state":
            return {"active": self.active}
        return {"ok": True}


SAMPLE = {"name": "Point du matin", "message": "Fais le point", "cwd": "~/Work/CCS",
          "machine": "", "account": "", "options": {"model": "opus", "rights": "modifications"}}


class TemplatesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-btemplates-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME", "XDG_STATE_HOME"):
            os.environ.pop(var, None)
        (self.home / "Work" / "CCS").mkdir(parents=True)
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        self.api = bridge_templates.TemplatesApi(self.bridge)
        self.pilot = FakePilot()
        self.bridge.hubs = {"pilot": self.pilot}

    async def call(self, method, **params):
        return await self.bridge.handlers()[method](FakeConn(), params)

    # ---- stockage et validation ----------------------------------------------------------

    async def test_save_list_update_delete(self):
        self.assertEqual(await self.call("templates.list"), {"templates": []})
        res = await self.call("templates.save", template=SAMPLE)
        t = res["template"]
        self.assertEqual(len(t["id"]), 8)
        self.assertEqual(set(t), {"id", "name", "message", "cwd", "machine", "account", "options"})
        self.assertEqual(t["options"], {"model": "opus", "effort": "", "rights": "modifications",
                                        "provider": ""})
        self.assertEqual(res["templates"], [t])
        # fichier d'état, réservé à l'utilisateur
        p = core.ccs_dir("state") / "modeles-chat.json"
        self.assertEqual(json.loads(p.read_text())["version"], 1)
        self.assertEqual(oct(p.stat().st_mode & 0o777), "0o600")
        # mise à jour par id, puis un second modèle (trié par nom)
        await self.call("templates.save", template=dict(t, name="Revue"))
        res = await self.call("templates.save", template=dict(SAMPLE, name="Analyse"))
        self.assertEqual([x["name"] for x in res["templates"]], ["Analyse", "Revue"])
        self.assertEqual((await self.call("templates.list"))["templates"], res["templates"])
        left = await self.call("templates.delete", id=t["id"])
        self.assertEqual([x["name"] for x in left["templates"]], ["Analyse"])
        with self.assertRaises(rpc.RpcError) as e:
            await self.call("templates.delete", id=t["id"])
        self.assertEqual(e.exception.code, "introuvable")

    async def test_unknown_id_on_save_creates(self):
        res = await self.call("templates.save", template=dict(SAMPLE, id="inexistant"))
        self.assertNotEqual(res["template"]["id"], "inexistant")
        self.assertEqual(res["template"]["options"]["effort"], "")

    async def test_validation(self):
        bad = [None, "texte", dict(SAMPLE, name="  "), dict(SAMPLE, cwd=""),
               dict(SAMPLE, cwd="relatif/dossier"), dict(SAMPLE, name="x" * 81),
               dict(SAMPLE, options="opus"), dict(SAMPLE, options={"model": 3}),
               dict(SAMPLE, machine=["pc"])]
        for template in bad:
            with self.subTest(template=template), self.assertRaises(rpc.RpcError) as e:
                await self.call("templates.save", template=template)
            self.assertEqual(e.exception.code, "invalide")
        self.assertEqual((await self.call("templates.list"))["templates"], [])

    async def test_damaged_file_is_ignored(self):
        p = core.ccs_dir("state") / "modeles-chat.json"
        core.atomic_write_json(p, {"templates": [{"name": "sans id", "cwd": "/tmp"}, "x",
                                                 dict(SAMPLE, id="ok1")]})
        self.assertEqual([t["id"] for t in (await self.call("templates.list"))["templates"]], ["ok1"])

    # ---- lancement -----------------------------------------------------------------------

    async def test_start_unknown_id(self):
        for tid in ("inconnu", ""):
            with self.subTest(tid=tid), self.assertRaises(rpc.RpcError) as e:
                await self.call("templates.start", id=tid)
            self.assertEqual(e.exception.code, "introuvable" if tid else "invalide")
        self.assertEqual(self.pilot.started, [])

    async def test_start_here_with_message_and_overrides(self):
        t = (await self.call("templates.save", template=SAMPLE))["template"]
        res = await self.call("templates.start", id=t["id"])
        self.assertEqual(res, {"chat_id": "c-1", "cwd": "~/Work/CCS", "project": "CCS",
                               "machine": "", "local": True, "sent": True})
        self.assertEqual(self.pilot.started[0],
                         ("vps", "~/Work/CCS", "Fais le point", {"model": "opus", "rights": "modifications"}))
        # changements pour ce lancement seulement ; message vide : rien n'est envoyé
        res = await self.call("templates.start", id=t["id"],
                              overrides={"message": "", "options": {"effort": "high"}})
        self.assertFalse(res["sent"])
        self.assertEqual(self.pilot.started[1][2:], (None, {"model": "opus", "effort": "high",
                                                            "rights": "modifications"}))
        self.assertEqual((await self.call("templates.list"))["templates"][0]["message"], "Fais le point")

    async def test_start_on_remote_machine_switches_account(self):
        t = (await self.call("templates.save", template=dict(SAMPLE, machine="pc", account="pro")))["template"]
        res = await self.call("templates.start", id=t["id"])
        self.assertEqual((res["machine"], res["local"]), ("pc", False))
        self.assertEqual([c[1] for c in self.pilot.calls], ["accounts.state", "accounts.switch"])
        self.assertEqual(self.pilot.calls[1][2], {"name": "pro"})
        # déjà sur le bon compte : pas de bascule
        self.pilot.calls.clear()
        self.pilot.active = "pro"
        await self.call("templates.start", id=t["id"])
        self.assertEqual([c[1] for c in self.pilot.calls], ["accounts.state"])

    async def test_start_on_unknown_or_offline_machine(self):
        for machine in ("lp-home", "fantome"):
            t = (await self.call("templates.save", template=dict(SAMPLE, machine=machine)))["template"]
            with self.subTest(machine=machine), self.assertRaises(rpc.RpcError) as e:
                await self.call("templates.start", id=t["id"])
            self.assertEqual(e.exception.code, "introuvable")
        self.assertEqual(self.pilot.started, [])

    async def test_start_local_account_unknown(self):
        t = (await self.call("templates.save", template=dict(SAMPLE, account="fantome")))["template"]
        with self.assertRaises(rpc.RpcError) as e:
            await self.call("templates.start", id=t["id"])
        self.assertEqual(e.exception.code, "invalide")
        self.assertEqual(self.pilot.started, [])

    def test_kept_on_the_server(self):
        self.assertTrue(bridge.Bridge.keeps_local("templates.start"))


class RealChatTest(unittest.IsolatedAsyncioTestCase):
    """Avec le vrai `PilotApi` et le vrai `ChatHub` : le chat s'ouvre ici et reçoit le message."""

    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-btemplates-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME", "XDG_STATE_HOME"):
            os.environ.pop(var, None)
        self.project = self.home / "Work" / "CCS"
        self.project.mkdir(parents=True)
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        self.hub = bridge_chat.ChatHub(self.bridge)
        self.addAsyncCleanup(self.hub.close_all)
        self.bridge.hubs = {"chat": self.hub,
                            "pilot": bridge_pilot.PilotApi(self.bridge, None, self.hub)}
        bridge_templates.TemplatesApi(self.bridge)

    async def test_start_opens_and_sends(self):
        sent = []

        async def fake_send(_conn, params):
            sent.append(params)
            return {"ok": True, "uuid": "u"}
        conn = FakeConn()
        h = self.bridge.handlers()
        t = (await h["templates.save"](conn, {"template": dict(SAMPLE, options={})}))["template"]
        with mock.patch.object(self.hub, "send", fake_send):
            res = await h["templates.start"](conn, {"id": t["id"]})
        self.assertTrue(res["local"] and res["sent"])
        self.assertEqual(res["cwd"], str(Path(self.project)))
        self.assertIn(res["chat_id"], self.hub.chats)
        self.assertEqual(sent, [{"chat_id": res["chat_id"], "text": "Fais le point"}])


if __name__ == "__main__":
    unittest.main()
