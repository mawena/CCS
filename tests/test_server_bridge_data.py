"""Pont : projets, fichiers, feuille de route, analyse et tâches ; chemins limités."""

import json
import asyncio
import datetime
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app.server import bridge, bridge_data, rpc
from tests.helpers import make_home

ROADMAP = "# Projet\n\n## Phase 1 — Base (0.1.0)\n\n- [ ] écrire\n- [x] lire\n"


class DataBridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-bdata-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = make_home(self.tmp)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CLAUDE_CONFIG_DIR", "CCS_HOME"):
            os.environ.pop(var, None)
        self.project = self.home / "projet"
        (self.project / "src").mkdir(parents=True)
        (self.project / "a.txt").write_text("un\n")
        (self.project / "img.bin").write_bytes(b"\0\1\2")
        (self.project / "ROADMAP.md").write_text(ROADMAP)
        sock = Path(self.tmp) / "b.sock"
        self.bridge = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        bridge_data.DataApi(self.bridge)
        await self.bridge.start(sock)
        self.addAsyncCleanup(self.bridge.stop)
        self.c = rpc.RpcClient()
        await self.c.connect_unix(sock)
        self.addAsyncCleanup(self.c.close)
        await self.c.call("hello")

    async def refused(self, method, **params):
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call(method, **params)
        self.assertEqual(cm.exception.code, "refuse", params)

    async def test_paths_outside_home_refused(self):
        os.symlink("/", self.home / "racine")
        await self.refused("files.read", path="/etc/passwd")
        await self.refused("files.read", path=str(self.home / ".." / ".." / "etc" / "passwd"))
        await self.refused("files.read", path=str(self.home / "racine" / "etc" / "passwd"))
        await self.refused("files.read", path="relatif.txt")
        await self.refused("files.list", root="/etc")
        await self.refused("files.write", path="/tmp/x.txt", text="x", stamp=None)
        await self.refused("roadmap.read", cwd="/etc")

    async def test_own_tmp_files_readable(self):
        fd, name = tempfile.mkstemp(prefix="ccs-lecture-", suffix=".png", dir="/tmp")
        os.write(fd, b"\x89PNG")
        os.close(fd)
        self.addCleanup(os.unlink, name)
        r = await self.c.call("files.image", path=name)
        self.assertEqual(r["mime"], "image/png")
        await self.c.call("files.read", path=name)
        await self.refused("files.write", path=name, text="x", stamp=None)
        await self.refused("files.list", root="/tmp")
        await self.refused("files.read", path="/tmp")
        with mock.patch.object(bridge_data.os, "getuid", return_value=os.getuid() + 1):
            await self.refused("files.read", path=name)

    async def test_own_var_tmp_and_shm_files_readable(self):
        for root in ("/var/tmp", "/dev/shm"):
            if not os.access(root, os.W_OK):
                continue
            fd, name = tempfile.mkstemp(prefix="ccs-lecture-", suffix=".txt", dir=root)
            os.write(fd, b"bonjour\n")
            os.close(fd)
            self.addCleanup(os.unlink, name)
            r = await self.c.call("files.read", path=name)
            self.assertEqual(r["text"], "bonjour\n")
            await self.refused("files.write", path=name, text="x", stamp=None)
            await self.refused("files.read", path=root)

    def test_refused_read_message_is_clear(self):
        with self.assertRaises(bridge_data.rpc.RpcError) as cm:
            bridge_data.safe_read_path("/etc/passwd")
        self.assertIn("/var/tmp", str(cm.exception))

    def test_extra_roots(self):
        self.assertTrue(bridge_data.allowed_path("/var/www/html/site/index.php", home="/home/a"))
        self.assertTrue(bridge_data.allowed_path("/home/a/p", home="/home/a"))
        self.assertFalse(bridge_data.allowed_path("/home/ab/p", home="/home/a"))
        self.assertFalse(bridge_data.allowed_path("/var/wwwx", home="/home/a"))

    async def test_files_list_and_read(self):
        r = await self.c.call("files.list", root=str(self.project))
        names = [(e["name"], e["dir"]) for e in r["entries"]]
        self.assertEqual(names[0], ("src", True))                 # dossiers d'abord
        self.assertIn(("a.txt", False), names)
        r = await self.c.call("files.read", path=str(self.project / "a.txt"))
        self.assertEqual((r["kind"], r["text"]), ("text", "un\n"))
        self.assertEqual(len(r["stamp"]), 2)
        r = await self.c.call("files.read", path=str(self.project / "img.bin"))
        self.assertEqual(r["kind"], "binary")
        self.assertNotIn("text", r)
        r = await self.c.call("files.list", root=str(self.project), rel="src")
        self.assertEqual(r["entries"], [])
        await self.refused("files.list", root=str(self.project), rel="../..")

    async def test_files_list_can_hide_git_ignored(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        (self.project / ".gitignore").write_text("build/\n*.log\n")
        (self.project / "build").mkdir()
        (self.project / "x.log").write_text("x\n")
        names = {e["name"] for e in (await self.c.call("files.list", root=str(self.project)))["entries"]}
        self.assertTrue({"build", "x.log"} <= names)
        r = await self.c.call("files.list", root=str(self.project), hide_ignored=True)
        names = {e["name"] for e in r["entries"]}
        self.assertFalse({"build", "x.log"} & names)
        self.assertIn("a.txt", names)

    async def test_write_conflict(self):
        p = self.project / "a.txt"
        r = await self.c.call("files.read", path=str(p))
        p.write_text("changé ailleurs, plus long\n")
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("files.write", path=str(p), text="moi\n", stamp=r["stamp"])
        self.assertEqual(cm.exception.code, "conflit")
        r = await self.c.call("files.read", path=str(p))
        w = await self.c.call("files.write", path=str(p), text="moi\n", stamp=r["stamp"])
        self.assertEqual(p.read_text(), "moi\n")
        self.assertEqual(len(w["stamp"]), 2)
        await self.c.call("files.write", path=str(self.project / "nouveau.txt"), text="n\n", stamp=None)
        self.assertEqual((self.project / "nouveau.txt").read_text(), "n\n")

    async def test_roadmap_toggle(self):
        r = await self.c.call("roadmap.read", cwd=str(self.project))
        task = r["phases"][0]["tasks"][0]
        self.assertEqual((task["text"], task["done"]), ("écrire", False))
        await self.c.call("roadmap.toggle", path=r["path"], line=task["line"], text=task["text"])
        self.assertIn("- [x] écrire", (self.project / "ROADMAP.md").read_text())
        empty = await self.c.call("roadmap.read", cwd=str(self.project / "src"))
        self.assertIsNone(empty["path"])

    async def test_roadmap_toggle_to_wanted_state(self):
        """C3 : `done` est l'état voulu ; déjà dans cet état (autre appareil, double envoi) :
        rien ne change et pas d'erreur."""
        r = await self.c.call("roadmap.read", cwd=str(self.project))
        task = r["phases"][0]["tasks"][0]                      # « écrire », pas cochée
        args = dict(path=r["path"], line=task["line"], text=task["text"])
        read = lambda: (self.project / "ROADMAP.md").read_text()
        self.assertEqual(await self.c.call("roadmap.toggle", done=False, **args), {"changed": False})
        self.assertIn("- [ ] écrire", read())
        self.assertEqual(await self.c.call("roadmap.toggle", done=True, **args), {"changed": True})
        self.assertEqual(await self.c.call("roadmap.toggle", done=True, **args), {"changed": False})
        self.assertIn("- [x] écrire", read())
        self.assertEqual(await self.c.call("roadmap.toggle", **args), {"changed": True})   # sans done : bascule
        self.assertIn("- [ ] écrire", read())
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("roadmap.toggle", done="oui", **args)
        self.assertEqual(cm.exception.code, "invalide")
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("roadmap.toggle", done=True, path=r["path"], line=task["line"], text="autre")
        self.assertEqual(cm.exception.code, "conflit")
        self.assertIn("- [ ] écrire", read())

    async def test_projects_list_shape(self):
        r = await self.c.call("projects.list")
        self.assertIn("entries", r)
        self.assertIn("conversations", r)
        self.assertIn("sessions", r)
        self.assertEqual(r["entries"][0]["cwd"], None)             # « Tous les projets »

    async def test_tasks_add_and_cancel(self):
        t = await self.c.call("tasks.add", message="fais ceci", cwd=str(self.project), when="nuit")
        ids = [x["id"] for x in (await self.c.call("tasks.list"))["tasks"]]
        self.assertIn(t["task"]["id"], ids)
        await self.c.call("tasks.cancel", id=t["task"]["id"])
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("tasks.add", message="", cwd=str(self.project))
        self.assertEqual(cm.exception.code, "invalide")

    async def test_tasks_add_repeat(self):
        t = await self.c.call("tasks.add", message="revue", cwd=str(self.project), when="08:00",
                              repeat=["lun", "mer"])
        self.assertEqual(t["task"]["repeat"], [0, 2])
        t = await self.c.call("tasks.add", message="revue", cwd=str(self.project), when="08:00", repeat="daily")
        self.assertEqual(t["task"]["repeat"], "daily")
        for bad in ({"when": "nuit", "repeat": "daily"}, {"when": "08:00", "repeat": ["xyz"]},
                    {"when": "08:00", "repeat": {"a": 1}}, {"when": "08:00", "repeat": []}):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.c.call("tasks.add", message="x", cwd=str(self.project), **bad)
            self.assertEqual(cm.exception.code, "invalide")

    async def test_analysis_report(self):
        r = await self.c.call("analysis.report", days=7)
        self.assertEqual(r["days"], 7)
        self.assertIn("by_project", r)
        self.assertEqual(len(r["by_hour"]), 24)

    async def test_costs_by_project_day(self):
        r = await self.c.call("costs.by_project_day", days=3)
        self.assertEqual(r["days"], 3)
        self.assertEqual(len(r["dates"]), 3)
        self.assertEqual(r["projects"], [])
        for side in ("subscription", "api"):
            self.assertEqual(set(r[side]), {"total", "by_project", "by_day", "responses", "unknown"})
            self.assertEqual(sorted(r[side]["by_day"]), r["dates"])

    async def test_costs_by_project_day_bounds_days(self):
        self.assertEqual((await self.c.call("costs.by_project_day"))["days"], 7)
        for bad in ("30", True, None, 2.5):
            self.assertEqual((await self.c.call("costs.by_project_day", days=bad))["days"], 7, bad)
        self.assertEqual((await self.c.call("costs.by_project_day", days=0))["days"], 1)
        self.assertEqual((await self.c.call("costs.by_project_day", days=9999))["days"], 365)

    # ---- lot « sessions » : dossiers, compte, images, recherche, renommage, coût ----------

    async def test_projects_folders(self):
        (self.home / "Repo" / "a" / ".git").mkdir(parents=True)
        (self.home / "Repo" / "node_modules" / "x" / ".git").mkdir(parents=True)
        (self.home / ".cache" / "z" / ".git").mkdir(parents=True)
        (self.home / "a" / "b" / "c" / "d" / ".git").mkdir(parents=True)        # 4 niveaux : trop profond
        with mock.patch.object(bridge_data, "SCAN_SECONDS", 60.0):     # machine chargée : pas de coupure
            r = await self.c.call("projects.folders")
        paths = [f["path"] for f in r["folders"]]
        self.assertIn(str(self.home / "Repo" / "a"), paths)
        self.assertFalse([p for p in paths if "node_modules" in p or "/.cache" in p])
        self.assertNotIn(str(self.home / "a" / "b" / "c" / "d"), paths)
        self.assertFalse(r["truncated"])

    async def test_projects_folders_capped(self):
        for i in range(5):
            (self.home / "R" / f"p{i}" / ".git").mkdir(parents=True)
        with mock.patch.object(bridge_data, "MAX_FOLDERS", 3):
            r = await self.c.call("projects.folders")
        self.assertEqual(len(r["folders"]), 3)
        self.assertTrue(r["truncated"])

    async def test_projects_account(self):
        r = await self.c.call("projects.account", cwd=str(self.project))
        self.assertEqual(r["active"], "perso")
        self.assertEqual(sorted(p["name"] for p in r["profiles"]), ["perso", "pro"])
        self.assertIsNone(r["preferred"])
        assoc = bridge_data.project_accounts.Association(str(self.project), "pro", True)
        with mock.patch.object(bridge_data.project_accounts, "all", return_value=[assoc]):
            r = await self.c.call("projects.account", cwd=str(self.project))
        self.assertEqual(r["preferred"], "pro")
        self.assertIn("pro", r["hint"])
        await self.refused("projects.account", cwd="/etc")

    async def test_files_image(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        (self.project / "p.png").write_bytes(png)
        r = await self.c.call("files.image", path=str(self.project / "p.png"))
        self.assertEqual(r["mime"], "image/png")
        import base64
        self.assertEqual(base64.b64decode(r["data"]), png)
        (self.project / "big.png").write_bytes(b"0" * (5 * 1024 * 1024 + 1))
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("files.image", path=str(self.project / "big.png"))
        self.assertEqual(cm.exception.code, "trop_gros")
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("files.image", path=str(self.project / "a.txt"))
        self.assertEqual(cm.exception.code, "invalide")
        await self.refused("files.image", path="/etc/passwd")

    async def test_files_search(self):
        (self.project / "src" / "Lisez.md").write_text("x")
        (self.project / "node_modules" / "lisez").mkdir(parents=True)
        (self.project / ".git").mkdir()
        (self.project / ".git" / "lisez").write_text("x")
        r = await self.c.call("files.search", root=str(self.project), query="LISEZ")
        self.assertEqual([e["path"] for e in r["entries"]], ["src/Lisez.md"])
        r = await self.c.call("files.search", root=str(self.project), query="  ")
        self.assertEqual(r["entries"], [])
        with mock.patch.object(bridge_data, "MAX_SEARCH", 1):
            (self.project / "src" / "lisez2.md").write_text("x")
            r = await self.c.call("files.search", root=str(self.project), query="lisez")
        self.assertEqual(len(r["entries"]), 1)
        self.assertTrue(r["truncated"])
        await self.refused("files.search", root="/etc", query="a")

    async def test_conversation_messages_before(self):
        """`before` (epoch) : seulement les messages d'avant (le reste est dans le tampon du chat)."""
        import json
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        journal = d / "abc.jsonl"
        journal.write_text("".join(json.dumps({"type": "user", "timestamp": ts, "uuid": u,
                                               "message": {"role": "user", "content": text}}) + "\n"
                                   for u, ts, text in (("u1", "2026-11-15T10:00:00Z", "avant"),
                                                       ("u2", "2026-11-15T10:05:00Z", "après"))))
        cut = datetime.datetime(2026, 11, 15, 10, 2, tzinfo=datetime.timezone.utc).timestamp()
        r = await self.c.call("conversations.messages", path=str(journal), limit=50, before=cut)
        self.assertEqual([m["text"] for m in r["messages"]], ["avant"])
        r = await self.c.call("conversations.messages", path=str(journal), limit=50)
        self.assertEqual([m["text"] for m in r["messages"]], ["avant", "après"])

    async def test_conversations_search_all(self):
        """Recherche dans le texte de toutes les conversations : extrait, marques, msg_id ; requête bornée."""
        import json
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        (d / "abc.jsonl").write_text(json.dumps({"type": "user", "timestamp": "2026-11-15T10:00:00Z", "uuid": "u1",
                                                 "cwd": str(self.project), "sessionId": "abc",
                                                 "message": {"role": "user", "content": "Où est le Déploiement ?"}}) + "\n")
        r = await self.c.call("conversations.search_all", query="deploiement")
        self.assertEqual(r["count"], 1)
        hit = r["results"][0]["hits"][0]
        self.assertEqual((hit["msg_id"], hit["excerpt"][slice(*hit["marks"][0])]), ("u1", "Déploiement"))
        r = await self.c.call("conversations.search_all", query="deploiement", cwd="/ailleurs")
        self.assertEqual(r["count"], 0)
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("conversations.search_all", query="x" * 201)
        self.assertEqual(cm.exception.code, "invalide")
        r = await self.c.call("conversations.search_all", query=3)
        self.assertEqual(r["results"], [])

    async def test_conversation_images(self):
        """Les images jointes à un message se relisent du journal par son uuid."""
        import json
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        journal = d / "abc.jsonl"
        img = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}}
        journal.write_text(json.dumps({"type": "user", "timestamp": "2026-11-15T10:00:00Z", "uuid": "u1",
                                       "message": {"role": "user", "content": [img, {"type": "text", "text": "vois"}]}}) + "\n")
        r = await self.c.call("conversations.messages", path=str(journal), limit=50)
        self.assertEqual((r["messages"][0]["text"], r["messages"][0]["images"]), ("vois", 1))
        r = await self.c.call("conversations.images", path=str(journal), uuid="u1")
        self.assertEqual(r["images"], [{"media_type": "image/jpeg", "data": "QUJD"}])
        r = await self.c.call("conversations.images", path=str(journal), uuid="u9")
        self.assertEqual(r["images"], [])            # pas encore écrit : le client réessaie
        await self.refused("conversations.images", path="/etc/passwd", uuid="u1")

    async def test_conversation_rename_and_cost(self):
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        journal = d / "abc.jsonl"
        journal.write_text('{"type":"user","message":{"content":"salut"}}\n')
        r = await self.c.call("conversations.rename", session_id="abc", title="  Mon  titre ", path=str(journal))
        self.assertEqual(r["title"], "Mon titre")
        self.assertIn("custom-title", journal.read_text())
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("conversations.rename", session_id="abc", title=" ", path=str(journal))
        self.assertEqual(cm.exception.code, "invalide")
        await self.refused("conversations.rename", session_id="abc", title="x", path="/etc/passwd")
        r = await self.c.call("conversations.cost", path=str(journal))
        self.assertIn("short", r)
        self.assertIn("text", r)
        await self.refused("conversations.cost", path="/etc/passwd")

    async def test_conversation_rename_only_claude_journals(self):
        """Constat 12 : seulement un `<session_id>.jsonl` sous le dossier des projets de Claude Code."""
        bashrc = self.home / ".bashrc"
        bashrc.write_text("export A=1\n")
        await self.refused("conversations.rename", session_id="abc", title="x", path=str(bashrc))
        other = self.home / "notes" / "abc.jsonl"
        other.parent.mkdir()
        other.write_text("{}\n")
        await self.refused("conversations.rename", session_id="abc", title="x", path=str(other))
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        journal = d / "abc.jsonl"
        journal.write_text('{"type":"user","message":{"content":"salut"}}\n')
        await self.refused("conversations.rename", session_id="autre", title="x", path=str(journal))
        os.symlink(bashrc, d / "lien.jsonl")
        await self.refused("conversations.rename", session_id="lien", title="x", path=str(d / "lien.jsonl"))
        (d / "notes.txt").write_text("x\n")
        await self.refused("conversations.rename", session_id="notes.txt", title="x", path=str(d / "notes.txt"))
        self.assertEqual(bashrc.read_text(), "export A=1\n")
        self.assertNotIn("custom-title", other.read_text())
        self.assertNotIn("custom-title", journal.read_text())

    async def test_roadmap_task_prompt(self):
        r = await self.c.call("roadmap.read", cwd=str(self.project))
        t = r["phases"][0]["tasks"][0]
        r = await self.c.call("roadmap.prompt", path=r["path"], text=t["text"], phase=r["phases"][0]["title"])
        self.assertIn("écrire", r["prompt"])
        with self.assertRaises(rpc.RpcError) as cm:
            await self.c.call("roadmap.prompt", path=str(self.project / "ROADMAP.md"), text="inconnue", phase="x")
        self.assertEqual(cm.exception.code, "introuvable")

    async def test_tasks_add_from_roadmap(self):
        info = {"path": str(self.project / "ROADMAP.md"), "text": "écrire", "phase": "Phase 1 — Base (0.1.0)"}
        t = await self.c.call("tasks.add", message="fais", cwd=str(self.project), when="nuit", roadmap=info)
        self.assertEqual(t["task"]["extra"]["roadmap"], info)
        await self.c.call("tasks.cancel", id=t["task"]["id"])


if __name__ == "__main__":
    unittest.main()


class ProjectsAndTrashBridgeTest(DataBridgeTest):
    """Phase 15 : ajouter / retirer un projet, corbeille des conversations."""

    async def test_add_project_creates_missing_parent(self):
        # Compte neuf sans ~/Work (cas de brunot) : le parent proposé par défaut est créé.
        await self.c.call("projects.add", parent="~/Work", name="Location", git=False)
        self.assertTrue((self.home / "Work" / "Location").is_dir())

    async def test_add_existing_and_new_project(self):
        r = await self.c.call("projects.add", cwd=str(self.project))
        self.assertEqual(r["cwd"], str(self.project))
        r = await self.c.call("projects.add", parent=str(self.home), name="neuf", git=True)
        self.assertTrue((self.home / "neuf" / ".git").is_dir())
        listed = await self.c.call("projects.list")
        cwds = [e["cwd"] for e in listed["entries"]]
        self.assertIn(str(self.home / "neuf"), cwds)
        await self.c.call("projects.remove", cwd=str(self.home / "neuf"))
        listed = await self.c.call("projects.list")
        self.assertNotIn(str(self.home / "neuf"), [e["cwd"] for e in listed["entries"]])
        self.assertTrue((self.home / "neuf").is_dir())          # rien n'est effacé

    async def test_session_marks_and_important_project(self):
        cwd = str(self.project)
        d = self.home / ".claude" / "projects" / "-p"
        d.mkdir(parents=True)
        for i, sid in enumerate(("vieille", "recente")):
            (d / f"{sid}.jsonl").write_text(json.dumps({"type": "user", "cwd": cwd, "sessionId": sid, "uuid": sid,
                "timestamp": "2026-11-15T10:00:00Z", "message": {"role": "user", "content": sid}}) + "\n")
            os.utime(d / f"{sid}.jsonl", (1.8e9 + i, 1.8e9 + i))
        r = await self.c.call("projects.mark", cwd=cwd, important=True)
        self.assertTrue(r["mark"]["important"])
        listed = await self.c.call("projects.list")
        self.assertTrue(next(e for e in listed["entries"] if e["cwd"] == cwd)["important"])
        sid = listed["conversations"][-1]["session_id"]
        self.assertFalse(listed["conversations"][-1]["important"])
        r = await self.c.call("conversations.mark", session_id=sid, pinned=True, important=True)
        self.assertTrue(r["mark"]["pinned"])
        first = (await self.c.call("projects.list"))["conversations"][0]
        self.assertEqual((first["session_id"], first["important"]), (sid, True))
        r = await self.c.call("conversations.mark", session_id=sid, pinned=False, important=False)
        self.assertEqual(r["mark"], {"pinned": 0, "important": False})
        for bad in ({"session_id": "../x", "pinned": True}, {"session_id": sid, "pinned": 1}, {"pinned": True},
                    {"session_id": sid, "important": "oui"}):
            with self.assertRaises(rpc.RpcError):
                await self.c.call("conversations.mark", **bad)
        with self.assertRaises(rpc.RpcError):
            await self.c.call("projects.mark", cwd=cwd, important="oui")

    async def test_project_marks_are_shared_in_the_list(self):
        cwd = str(self.project)
        r = await self.c.call("projects.mark", cwd=cwd, pinned=True, color="rouge")
        self.assertEqual((r["cwd"], r["mark"]["color"]), (cwd, "rouge"))
        await self.c.call("projects.mark", cwd=cwd, label="client")
        listed = await self.c.call("projects.list")
        self.assertEqual(listed["marks"][cwd]["label"], "client")
        self.assertTrue(listed["marks"][cwd]["pinned"])
        self.assertIn("violet", listed["colors"])
        r = await self.c.call("projects.mark", cwd=cwd, pinned=False, color="", label="")
        self.assertEqual(r["mark"], {})
        for bad in ({"cwd": "relatif", "pinned": True}, {"cwd": cwd, "pinned": "oui"},
                    {"cwd": cwd, "color": "fuchsia"}, {"cwd": cwd, "label": 5}):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.c.call("projects.mark", **bad)
            self.assertEqual(cm.exception.code, "invalide")

    async def test_add_accepts_tilde(self):
        """Le web tape « ~/projet » comme ailleurs dans CCS : ~ est le dossier personnel."""
        r = await self.c.call("projects.add", cwd="~/projet")
        self.assertEqual(r["cwd"], str(self.project))
        r = await self.c.call("projects.add", parent="~", name="autre")
        self.assertEqual(r["cwd"], str(self.home / "autre"))

    async def test_add_refused(self):
        await self.refused("projects.add", cwd="/etc")
        await self.refused("projects.add", parent="/tmp", name="x")
        for bad in ("../x", "a/b", "", ".."):
            with self.assertRaises(rpc.RpcError):
                await self.c.call("projects.add", parent=str(self.home), name=bad)
        with self.assertRaises(rpc.RpcError):
            await self.c.call("projects.add", parent=str(self.home), name="projet")   # existe

    async def test_trash_and_restore(self):
        from ccs_app import sessions
        sid = "0f0e0d0c-aaaa-bbbb-cccc-000000000002"
        j = sessions.transcript_path(str(self.project), sid)
        j.parent.mkdir(parents=True)
        j.write_text('{"type":"user"}\n')
        await self.refused("conversations.trash", path=str(self.project / "a.txt"), session_id="a")
        r = await self.c.call("conversations.trash", path=str(j), session_id=sid, title="T",
                              cwd=str(self.project))
        self.assertFalse(j.exists())
        items = (await self.c.call("trash.list"))["items"]
        self.assertEqual([(i["trash_id"], i["title"]) for i in items], [(r["trash_id"], "T")])
        await self.c.call("trash.restore", trash_id=r["trash_id"])
        self.assertTrue(j.is_file())

    async def test_trash_refused_while_running(self):
        from ccs_app import sessions
        sid = "0f0e0d0c-aaaa-bbbb-cccc-000000000003"
        j = sessions.transcript_path(str(self.project), sid)
        j.parent.mkdir(parents=True)
        j.write_text("{}\n")
        with mock.patch.object(bridge_data.sessions, "list_sessions",
                               return_value=[mock.Mock(session_id=sid)]):
            with self.assertRaises(rpc.RpcError) as cm:
                await self.c.call("conversations.trash", path=str(j), session_id=sid)
        self.assertEqual(cm.exception.code, "occupe")
        self.assertTrue(j.exists())
