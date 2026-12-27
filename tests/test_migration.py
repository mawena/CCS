"""Chemins de CCS, et données d'avant la 1.0.0 encore lues (clés de `machines.toml` et de
`web.json`, réglages, sauvegardes au format 1). Tout se passe dans un HOME temporaire."""

import io
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import (backup, chat_engine, core, distant, distant_jobs, settings)
from ccs_app.server import portier


class HomeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)
        for var in ("CCS_HOME", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                    "XDG_DATA_HOME"):
            os.environ.pop(var, None)
        self.addCleanup(self.tmp.cleanup)
        self.store = self.home / ".claude-accounts"

    def put(self, path, text="{}"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class XdgTest(HomeCase):
    def test_defaults_under_home(self):
        self.assertEqual(core.ccs_dir("config"), self.home / ".config" / "ccs")
        self.assertEqual(core.ccs_dir("cache"), self.home / ".cache" / "ccs")
        self.assertEqual(core.ccs_dir("data"), self.home / ".local" / "share" / "ccs")

    def test_variables_are_respected_when_absolute(self):
        env = {"XDG_CONFIG_HOME": str(self.home / "cfg"), "XDG_CACHE_HOME": str(self.home / "c"),
               "XDG_DATA_HOME": "relatif"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(distant.client_path(), self.home / "cfg" / "ricochet" / "client.toml")
            self.assertEqual(distant.overrides_path(), self.home / "cfg" / "ccs" / "machines.toml")
            self.assertEqual(distant_jobs.jobs_dir(), self.home / "c" / "ccs" / "machines" / "jobs")
            self.assertEqual(chat_engine.clear_requests_dir(), self.home / "c" / "ccs" / "clear")
            self.assertEqual(core.ccs_dir("data"), self.home / ".local" / "share" / "ccs")


class MachinesTest(HomeCase):
    def test_old_toml_keys_are_read(self):
        self.put(self.home / ".config" / "ccs" / "machines.toml",
                 '[machines.pc]\nutilisateur = "charles"\nlimite = 3\n')
        over = distant.load_overrides()
        self.assertEqual(over["pc"], {"user": "charles", "limit": 3})
        self.assertEqual(distant.limit_for("pc", over), 3)
        distant.set_limit("pc", 2)
        text = distant.overrides_path().read_text()
        self.assertIn("limit = 2", text)
        self.assertNotIn("limite", text)

    def test_tool_lines_old_and_new(self):
        path, tools = distant.parse_inventory(
            "CCS_PATH=/usr/bin\nCCS_TOOL=flutter=/f/flutter\nCCS_OUTIL=cargo=/c/cargo\n")
        self.assertEqual((path, tools), ("/usr/bin", {"flutter": "/f/flutter", "cargo": "/c/cargo"}))


class KeysTest(HomeCase):
    def test_portier_old_keys(self):
        old = portier.parse({"portier": {"actif": True, "utilisateurs": ["a"], "url": "https://p",
                                         "deconnexion": "https://p/sortie"}})
        new = portier.parse({"portier": {"enabled": True, "users": ["a"], "url": "https://p",
                                         "logout": "https://p/sortie"}})
        self.assertEqual(old, new)
        self.assertTrue(new["enabled"])
        # la nouvelle clé l'emporte
        both = portier.parse({"portier": {"enabled": False, "actif": True, "users": ["a"]}})
        self.assertFalse(both["enabled"])

    def test_color_scheme_old_values(self):
        self.put(self.store / "settings.json", '{"appearance": {"color_scheme": "sombre"}}')
        self.assertEqual(settings.load_settings()["appearance"]["color_scheme"], "dark")
        self.assertEqual(settings.problems(), [])


class BackupFormat1Test(unittest.TestCase):
    def test_old_member_names_are_read(self):
        members = {backup.MANIFEST: json.dumps({"format": 1, "cree": "2026-11-01T10:00:00"}),
                   "profils/perso/oauth.json": "{}", "profils/perso/account.json": "{}",
                   "reglages/projects.json": "{}", "reglages/settings.json": "{}",
                   "raccourcis.json": json.dumps({"actions": {"pause": "<Super>p"}})}
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for name, text in members.items():
                data = text.encode()
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        manifest, entries = backup._parse(buf.getvalue())
        self.assertEqual(sorted(entries), [
            "profiles/perso/account.json", "profiles/perso/oauth.json",
            "settings/project-accounts.json", "settings/settings.json", "shortcuts.json"])
        c = backup._contents(entries, manifest)
        self.assertEqual((c.created, c.profiles, c.files, c.shortcuts),
                         ("2026-11-01T10:00:00", ["perso"], ["project-accounts.json", "settings.json"],
                          {"pause": "<Super>p"}))


if __name__ == "__main__":
    unittest.main()
