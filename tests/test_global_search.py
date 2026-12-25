"""Recherche globale sur une machine : fichiers des projets, tâches, et ce qu'elle refuse de lire."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ccs_app import distant_jobs, global_search as gs, tasks


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="ccs-gs-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        env = {"HOME": str(self.home), "XDG_STATE_HOME": str(self.home / "state"),
               "XDG_DATA_HOME": str(self.home / "data"), "XDG_CONFIG_HOME": str(self.home / "config")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def put(self, rel, text):
        p = self.home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if isinstance(text, bytes) else text.encode())
        return p


class FilesTest(Base):
    def project(self, git):
        self.put("app/.gitignore", "ignore.txt\nsortie/\n")
        self.put("app/src/zorglub.py", "# rien\nvaleur = 'Zörglub ici'\n")
        self.put("app/ignore.txt", "zorglub")
        self.put("app/sortie/a.txt", "zorglub")
        self.put("app/node_modules/x/zorglub.js", "zorglub")
        self.put("app/.env", "zorglub=1")
        self.put("app/cle.pem", "zorglub")
        self.put("app/client_secrets.json", "zorglub")
        self.put("app/secrets/a.txt", "zorglub")
        self.put("app/image.dat", b"zorglub\0binaire")
        self.put("app/gros.txt", "zorglub " * 100000)
        self.put("app/conf.yml", "zorglub_token: ABCDEF123456\n")
        self.put("dehors.txt", "zorglub")
        (self.home / "app" / "lien.txt").symlink_to(self.home / "dehors.txt")
        if git:
            subprocess.run(["git", "init", "-q", str(self.home / "app")], check=True)
        return str(self.home / "app")

    def check(self, git):
        r = gs.search_files(["zorglub"], [self.project(git)])
        content = {h["path"]: h for h in r["results"] if h["match"] == "content"}
        self.assertEqual(sorted(content), ["conf.yml", "src/zorglub.py"])
        self.assertEqual(content["src/zorglub.py"]["line"], 2)
        self.assertNotIn("ABCDEF123456", content["conf.yml"]["excerpt"])
        self.assertEqual([h["path"] for h in r["results"] if h["match"] == "name"], ["src/zorglub.py"])
        # le secret ne se devine pas en le cherchant
        self.assertEqual(gs.search_files(["abcdef123456"], [str(self.home / "app")])["results"], [])

    def test_git_project(self):
        self.check(True)

    def test_plain_folder(self):
        self.check(False)

    def test_bounds(self):
        for i in range(60):
            self.put(f"p/mot{i:02}.txt", "mot\nmot\nmot\nmot\n")
        r = gs.search_files(["mot"], [str(self.home / "p")])
        self.assertTrue(r["partial"])
        self.assertEqual(sum(h["match"] == "name" for h in r["results"]), gs.MAX_NAMES)
        self.assertEqual(sum(h["match"] == "content" for h in r["results"]), gs.MAX_CONTENT)
        ticks = iter(range(0, 1000, 10))
        self.assertTrue(gs.search_files(["mot"], [str(self.home / "p")], clock=lambda: next(ticks))["partial"])

    def test_sensitive_names(self):
        for path in ("/a/.env", "/a/.env.prod", "/a/prod.env", "/h/.ssh/config", "/a/id_ed25519",
                     "/h/.config/ccs/coffre.key", "/a/jeton", "/h/.config/hostinger/jeton", "/a/auth.json",
                     "/a/db_password.txt", "/a/release.keystore"):
            self.assertTrue(gs.sensitive(path), path)
        for path in ("/a/token_use.py", "/a/coffre.js", "/a/README.md", "/a/src/main.go"):
            self.assertFalse(gs.sensitive(path), path)

    def test_projects_never_home_and_no_duplicates(self):
        for d in ("w/a/b", "w/c", ".ssh"):
            (self.home / d).mkdir(parents=True)
        convs = [SimpleNamespace(cwd=str(self.home / d)) for d in ("w/a/b", "w/a", "w/c", ".", ".ssh")]
        convs.append(SimpleNamespace(cwd="/"))
        self.assertEqual(gs.projects(convs, str(self.home)), [str(self.home / "w/a"), str(self.home / "w/c")])


class TasksTest(Base):
    def test_tasks_and_jobs(self):
        (self.home / "app").mkdir()
        task = tasks.add("Vérifie le site", cwd=str(self.home / "app"))
        tasks.journal_path(task.id).parent.mkdir(parents=True, exist_ok=True)
        tasks.journal_path(task.id).write_text('{"type": "result", "result": "Tout est zorglub"}\n')
        jid = distant_jobs.create(["make", "zorglub"], str(self.home / "app"), machine="pc")
        distant_jobs.log_path(jid).write_text("ok zorglub PASSWORD=hunter22\n")
        r = gs.search_tasks(["zorglub"])["results"]
        self.assertEqual({(h["kind"], h["id"]) for h in r}, {("task", task.id), ("job", jid)})
        self.assertNotIn("hunter22", str(r))
        detail = gs.task_detail("job", jid)
        self.assertNotIn("hunter22", str(detail))
        self.assertIn("ok zorglub PASSWORD=***", detail["lines"])
        self.assertIsNone(gs.task_detail("job", "absent"))


if __name__ == "__main__":
    unittest.main()
