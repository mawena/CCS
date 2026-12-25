"""Journal commun des actions : écriture privée, bornée, sans secret, et ses points de collecte."""

import asyncio
import json
import os
import shutil
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import account_sync, action_log, coffre, distant_jobs, root_keeper, tasks
from ccs_app.store import Store


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ccs-actions-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        env = {"HOME": str(self.dir), "XDG_STATE_HOME": str(self.dir / "state"),
               "XDG_CONFIG_HOME": str(self.dir / "config"), "XDG_DATA_HOME": str(self.dir / "data"),
               "CCS_HOME": str(self.dir / "store")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def entries(self, **kw):
        return action_log.read(**kw)


class FileTest(Base):
    def test_private_file_and_filters(self):
        action_log.record("root", "demande", "accordée", command="ls", machine="vps", at=100)
        action_log.record("coffre", "utilise", "fait", name="gh", machine="pc", at=200)
        self.assertEqual(stat.S_IMODE(action_log.path().stat().st_mode), 0o600)
        self.assertEqual([e["type"] for e in self.entries()], ["coffre", "root"])
        self.assertEqual(len(self.entries(types={"root"})), 1)
        self.assertEqual(self.entries(machine="PC")[0]["name"], "gh")
        self.assertEqual([e["at"] for e in self.entries(since=150)], [200])
        self.assertEqual([e["at"] for e in self.entries(until=150)], [100])

    def test_rotation_keeps_two_files(self):
        with mock.patch.object(action_log, "MAX_BYTES", 600):
            for i in range(40):
                action_log.record("tache", f"n{i}", at=i + 1)
            found = self.entries(limit=1000)
        self.assertEqual(found[0]["action"], "n39")
        files = sorted(p.name for p in action_log.path().parent.glob("actions.jsonl*") if not p.name.endswith(".lock"))
        self.assertEqual(files, ["actions.jsonl", "actions.jsonl.1"])
        for name in files:
            self.assertLessEqual((action_log.path().parent / name).stat().st_size, 600)

    def test_every_field_is_masked(self):
        action_log.record("root", "résultat", "échec --token=AAA111", name="password=BBB222",
                          command="x --password CCC333", detail="https://u:DDD444@h/")
        raw = action_log.path().read_text()
        for secret in ("AAA111", "BBB222", "CCC333", "DDD444"):
            self.assertNotIn(secret, raw)

    def test_never_raises(self):
        blocked = self.dir / "plein"
        blocked.write_text("")
        with self.assertLogs("ccs.actions", "WARNING"):
            self.assertIsNone(action_log.record("root", "x", path_=blocked / "a.jsonl"))
        action_log.path().parent.mkdir(parents=True)
        action_log.path().write_text('pas du json\n{"at": "x"}\n')
        self.assertEqual(self.entries(), [])

    def test_parse_since(self):
        self.assertEqual(action_log.parse_since("2h", now=10000), 2800)
        self.assertEqual(action_log.parse_since("1j", now=100000), 13600)
        with self.assertRaises(ValueError):
            action_log.parse_since("hier")


class HooksTest(Base):
    def test_switches_from_history(self):
        store = Store()
        self.addCleanup(store.close)
        store.add_event(1, "switch", "pro", {"mode": "initial"})
        store.add_event(2, "switch", "pro", {"mode": "auto", "from": "perso", "reason": "seuil 90 %"})
        store.add_event(3, "error", "pro", {"op": "fetch", "message": "réseau"})
        store.add_event(4, "error", "pro", {"op": "manual", "message": "refusé"})
        found = self.entries()
        self.assertEqual([(e["result"], e["name"]) for e in found], [("échec", "pro"), ("faite", "perso → pro")])

    def test_history_elsewhere_keeps_its_own_log(self):
        store = Store(self.dir / "autre" / "history.db")
        self.addCleanup(store.close)
        store.add_event(2, "switch", "pro", {"mode": "manual", "from": "perso"})
        self.assertEqual(self.entries(), [])
        self.assertTrue((self.dir / "autre" / "actions.jsonl").exists())

    def test_coffre_names_only(self):
        coffre.journaliser("github", "utilise", "deploy --token SECRET123", "cli")
        coffre.journaliser("github", "echec", None, "ouverture")
        found = self.entries(types={"coffre"})
        self.assertEqual({e["result"] for e in found}, {"fait", "échec"})
        self.assertEqual(found[0]["name"], "github")
        self.assertNotIn("SECRET123", action_log.path().read_text())

    def test_sync_only_changes_or_manual(self):
        res = {"machines": ["a", "b"], "recu": {"a": []}, "absentes": [("b", "injoignable")]}
        account_sync._log(res, False)
        self.assertEqual(self.entries(), [])
        account_sync._log(res, True)
        self.assertEqual({(e["machine"], e["result"]) for e in self.entries() if e["machine"] == "b"},
                         {("b", "échec")})
        action_log.path().unlink()
        account_sync._log({"machines": ["a"], "recu": {"a": ["pro", "~x/auth.json"]}, "absentes": []}, False)
        entry = self.entries()[0]
        self.assertEqual((entry["machine"], entry["detail"]), ("a", "pro, 1 fichier(s) de connexion"))

    def test_delegated_work(self):
        jid = distant_jobs.create(["deploy", "--password", "SECRET123"], str(self.dir), machine="lp-home")
        distant_jobs.finish(jid, "failed", 2, "sortie 2")
        found = self.entries(types={"tache"})
        self.assertEqual({e["result"] for e in found}, {"lancé", "échec (code 2)"})
        self.assertEqual(found[0]["machine"], "lp-home")
        self.assertNotIn("SECRET123", action_log.path().read_text())

    def test_night_task_never_logs_the_message(self):
        task = tasks.add("contenu confidentiel", cwd=str(self.dir))
        tasks.cancel(task.id)
        self.assertEqual({e["result"] for e in self.entries()}, {"ajoutée", "annulée"})
        self.assertNotIn("confidentiel", action_log.path().read_text())


class RootTest(unittest.IsolatedAsyncioTestCase):
    async def test_asked_refused_granted(self):
        seen = []

        keeper = root_keeper.Keeper(machine="vps", verify=lambda s: True,
                                    journal=lambda *a, **k: seen.append((a, k)))
        waiting = asyncio.ensure_future(keeper.ask("apt update"))
        await asyncio.sleep(0)
        await keeper.answer(keeper.status()["pending"]["id"], cancel=True)
        self.assertIsNone(await waiting)
        waiting = asyncio.ensure_future(keeper.ask("apt upgrade"))
        await asyncio.sleep(0)
        await keeper.answer(keeper.status()["pending"]["id"], "MOTDEPASSE123")
        (await waiting).wipe()
        (await keeper.ask("ls")).wipe()
        keeper.close()
        self.assertEqual([(a[1], a[2], k["command"]) for a, k in seen], [
            ("demande", "en attente", "apt update"), ("demande", "refusée", "apt update"),
            ("demande", "en attente", "apt upgrade"), ("demande", "accordée", "apt upgrade"),
            ("mot de passe gardé", "accordée", "ls")])
        self.assertNotIn("MOTDEPASSE123", json.dumps(seen, default=str))


if __name__ == "__main__":
    unittest.main()
