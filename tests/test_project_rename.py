"""Renommer un projet (project_rename) : dossier, dossiers et mémoire de Claude, références au
chemin, refus (nom, cible, projet occupé) et retour arrière si une étape échoue."""

import asyncio
import json
import os
import types
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import core, project_accounts, project_list, project_marks, project_rename, sessions, tasks
from tests.helpers import HomeTestCase


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


class ProjectRenameTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        os.environ.pop("XDG_DATA_HOME", None)
        p = mock.patch.object(sessions, "list_sessions", return_value=[])
        self.list_sessions = p.start()
        self.addCleanup(p.stop)
        self.proc = Path(self.tmp) / "proc"     # /proc factice : vide = personne dans le projet
        self.proc.mkdir()
        self.work = Path(self.home) / "Work"
        self.old = self.work / "ancien"
        (self.old / "sub").mkdir(parents=True)
        (self.old / "a.txt").write_text("contenu")
        self.new = self.work / "nouveau"
        self.pdir = sessions.projects_dir()

    def claude_dir(self, cwd, sid="s1"):
        d = self.pdir / sessions.project_slug(str(cwd))
        _write(d / f"{sid}.jsonl", json.dumps({"type": "user", "cwd": str(cwd)}) + "\n")
        return d

    def rename(self, name="nouveau", **kw):
        return project_rename.rename(str(self.old), name, proc=str(self.proc), **kw)

    # ---- cas nominal ------------------------------------------------------------------------

    def test_renomme_dossier_conversations_memoire_et_references(self):
        d = self.claude_dir(self.old)
        _write(d / "memory" / "MEMORY.md", "souvenir")
        sub = self.claude_dir(self.old / "sub", "s2")
        _write(project_list.path(), {"version": 1, "added": {str(self.old): 1}, "removed": {}})
        _write(project_accounts.path(), {str(self.old): "perso", "/ailleurs": "pro"})
        mark = {"pinned": 5, "color": "vert", "label": "x"}
        _write(project_marks.path(), {"version": 1, "marks": {str(self.old): mark}})
        _write(tasks.path(), {"items": [{"id": "t", "cwd": str(self.old / "sub"), "text": str(self.old)}]})
        g = core.paths().global_json
        data = json.loads(g.read_text())
        data["projects"] = {str(self.old): {"x": 1}, "/autre": {}}
        g.write_text(json.dumps(data))

        self.assertEqual(self.rename(), str(self.new))

        self.assertFalse(self.old.exists())
        self.assertEqual((self.new / "a.txt").read_text(), "contenu")
        nd = self.pdir / sessions.project_slug(str(self.new))
        self.assertFalse(d.exists())
        self.assertEqual((nd / "memory" / "MEMORY.md").read_text(), "souvenir")
        self.assertTrue((nd / "s1.jsonl").exists())
        nsub = self.pdir / sessions.project_slug(str(self.new / "sub"))
        self.assertFalse(sub.exists())
        self.assertTrue((nsub / "s2.jsonl").exists())
        # Les journaux gardent l'ancien cwd : la table des déplacements le corrige.
        moves = json.loads(sessions.moves_path().read_text())
        self.assertEqual(moves[str(nd / "s1.jsonl")], str(self.new))
        self.assertEqual(moves[str(nsub / "s2.jsonl")], str(self.new / "sub"))
        self.assertEqual(sessions._cwd_of(nd / "s1.jsonl"), str(self.new))
        self.assertEqual(json.loads(project_list.path().read_text())["added"], {str(self.new): 1})
        self.assertEqual(json.loads(project_accounts.path().read_text()),
                         {str(self.new): "perso", "/ailleurs": "pro"})
        self.assertEqual(json.loads(project_marks.path().read_text())["marks"], {str(self.new): mark})
        item = json.loads(tasks.path().read_text())["items"][0]
        self.assertEqual(item["cwd"], str(self.new / "sub"))
        self.assertEqual(item["text"], str(self.old))           # texte libre : pas touché
        self.assertEqual(json.loads(g.read_text())["projects"], {str(self.new): {"x": 1}, "/autre": {}})

    def test_dossier_voisin_au_prefixe_commun_pas_touche(self):
        voisin = self.work / "ancien-bis"
        voisin.mkdir()
        vd = self.claude_dir(voisin)
        self.claude_dir(self.old)
        self.rename()
        self.assertTrue(vd.exists())
        self.assertTrue(voisin.exists())

    def test_meme_nom_rien_a_faire(self):
        self.assertEqual(self.rename("ancien"), str(self.old))
        self.assertTrue(self.old.exists())

    # ---- refus --------------------------------------------------------------------------------

    def test_noms_invalides(self):
        for name in ("", "  ", "a/b", ".", ".."):
            with self.subTest(name=name), self.assertRaises(project_rename.RenameError):
                self.rename(name)
        self.assertTrue(self.old.exists())

    def test_cible_existante(self):
        self.new.mkdir()
        with self.assertRaises(project_rename.RenameError) as cm:
            self.rename()
        self.assertIn("existe déjà", str(cm.exception))
        self.assertTrue(self.old.exists())

    def test_dossier_claude_cible_existant(self):
        self.claude_dir(self.old)
        self.claude_dir(self.new)
        with self.assertRaises(project_rename.RenameError):
            self.rename()
        self.assertTrue(self.old.exists())        # retour arrière : le dossier reprend son nom
        self.assertFalse(self.new.exists() and (self.new / "a.txt").exists())

    def test_introuvable(self):
        with self.assertRaises(project_rename.RenameError) as cm:
            project_rename.rename(str(self.work / "absent"), "x", proc=str(self.proc))
        self.assertEqual(cm.exception.code, "introuvable")

    def test_occupe_par_le_pont(self):
        with self.assertRaises(project_rename.RenameError) as cm:
            self.rename(busy=["1 chat(s) ouvert(s)"])
        self.assertEqual(cm.exception.code, "occupe")
        self.assertIn("1 chat(s) ouvert(s)", str(cm.exception))
        self.assertTrue(self.old.exists())

    def test_occupe_par_un_processus(self):
        pid = self.proc / "4242"
        pid.mkdir()
        os.symlink(self.old / "sub", pid / "cwd")
        (pid / "comm").write_text("bash\n")
        with self.assertRaises(project_rename.RenameError) as cm:
            self.rename()
        self.assertIn("bash", str(cm.exception))
        self.assertTrue(self.old.exists())

    def test_occupe_par_une_session_claude(self):
        self.list_sessions.return_value = [sessions.Session.__new__(sessions.Session)]
        s = self.list_sessions.return_value[0]
        object.__setattr__(s, "pid", 7)
        object.__setattr__(s, "cwd", str(self.old))
        with self.assertRaises(project_rename.RenameError) as cm:
            self.rename()
        self.assertIn("session(s) Claude Code", str(cm.exception))

    # ---- retour arrière ------------------------------------------------------------------------

    def test_echec_tardif_tout_est_defait(self):
        d = self.claude_dir(self.old)
        _write(project_accounts.path(), {str(self.old): "perso"})
        before = project_accounts.path().read_bytes()
        with mock.patch.object(project_rename, "_move_archive", side_effect=OSError(28, "Plus de place")):
            with self.assertRaises(project_rename.RenameError) as cm:
                self.rename()
        self.assertIn("annulé", str(cm.exception))
        self.assertTrue((self.old / "a.txt").exists())
        self.assertFalse(self.new.exists())
        self.assertTrue((d / "s1.jsonl").exists())
        self.assertEqual(project_accounts.path().read_bytes(), before)
        self.assertFalse(sessions.moves_path().exists())


class BridgeRenameTest(HomeTestCase):
    """projects.rename côté pont : chats ouverts refusés, nom invalide refusé, sinon renommé."""

    def setUp(self):
        super().setUp()
        os.environ.pop("XDG_DATA_HOME", None)
        p = mock.patch.object(sessions, "list_sessions", return_value=[])
        p.start()
        self.addCleanup(p.stop)
        self.old = Path(self.home) / "Work" / "ancien"
        self.old.mkdir(parents=True)
        from ccs_app.server import bridge_data
        found = {}
        self.chats = {}
        hub = types.SimpleNamespace(chats=self.chats)
        bridge_data.DataApi(types.SimpleNamespace(add_handlers=found.update, hubs={"chat": hub}))
        self.handler = found["projects.rename"]

    def call(self, **params):
        return asyncio.run(self.handler(None, params))

    def test_refus_puis_renommage(self):
        from ccs_app.server import rpc
        engine = types.SimpleNamespace(state="running")
        self.chats["c"] = types.SimpleNamespace(cwd=str(self.old), engine=engine)
        with self.assertRaises(rpc.RpcError) as cm:
            self.call(path=str(self.old), name="nouveau")
        self.assertIn("1 chat(s) ouvert(s)", cm.exception.message)
        with self.assertRaises(rpc.RpcError):
            self.call(path=str(self.old), name="a/b")
        engine.state = "stopped"
        r = self.call(path="~/Work/ancien", name="nouveau")
        self.assertEqual(r, {"cwd": str(self.old.with_name("nouveau")), "old": str(self.old)})
        self.assertTrue(self.old.with_name("nouveau").is_dir())


if __name__ == "__main__":
    unittest.main()
