"""Avancement des sessions : annonce `ccs chat avancement`, liste de tâches, réglage."""

import json
import os
import tempfile
import unittest
from unittest import mock

from ccs_app import avancement


def _line(name, inp, ts="2026-12-01T10:00:00Z"):
    use = {"type": "tool_use", "name": name, "input": inp}
    return json.dumps({"type": "assistant", "timestamp": ts, "message": {"content": [use]}})


class ParseTest(unittest.TestCase):
    def test_args(self):
        self.assertEqual(avancement.parse_args(["30", "70%", "Tests", "web"]),
                         {"task": 30, "overall": 70, "label": "Tests web"})
        self.assertEqual(avancement.parse_args(["5", "Début"]), {"task": 5, "overall": None, "label": "Début"})
        for bad in ([], ["x"], ["101"], ["-3"]):
            with self.assertRaises(ValueError):
                avancement.parse_args(bad)
        self.assertEqual(len(avancement.parse_args(["1", "a" * 200])["label"]), avancement.LABEL_MAX)

    def test_command(self):
        self.assertEqual(avancement.parse_command('cd x && ccs chat avancement 50 20 "Build"'),
                         {"task": 50, "overall": 20, "label": "Build"})
        self.assertEqual(avancement.parse_command("/usr/bin/ccs chat progress 100")["task"], 100)
        self.assertIsNone(avancement.parse_command("ccs chat clear"))
        self.assertIsNone(avancement.parse_command("echo ccs chat avancement"))
        self.assertIsNone(avancement.parse_command("ccs chat avancement abc"))
        self.assertIsNone(avancement.parse_command(None))


class ReadTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".jsonl")
        os.close(fd)
        self.addCleanup(os.unlink, self.path)

    def write(self, *lines):
        with open(self.path, "w") as f:
            f.write("\n".join(lines) + "\n")

    def test_nothing(self):
        self.write(json.dumps({"type": "user"}))
        self.assertIsNone(avancement.read(self.path))
        self.assertIsNone(avancement.read(None))
        self.assertIsNone(avancement.read("/nonexistent/x.jsonl"))

    def test_last_announce_wins(self):
        self.write(_line("Bash", {"command": "ccs chat avancement 10 5 Un"}),
                   _line("Bash", {"command": "ccs chat avancement 60 30 Deux"}))
        p = avancement.read(self.path)
        self.assertEqual((p["task"], p["overall"], p["label"], p["source"]), (60, 30, "Deux", "ccs"))

    def test_todo_alone_and_after_announce(self):
        todos = {"todos": [{"content": "a", "status": "completed", "activeForm": "A"},
                           {"content": "b", "status": "in_progress", "activeForm": "Fait B"},
                           {"content": "c", "status": "pending"}, {"content": "d", "status": "pending"}]}
        self.write(_line("TodoWrite", todos))
        p = avancement.read(self.path)
        self.assertEqual((p["task"], p["overall"], p["label"], p["source"]), (25, None, "Fait B", "todo"))
        self.write(_line("Bash", {"command": "ccs chat avancement 10 40 X"}), _line("TodoWrite", todos))
        p = avancement.read(self.path)
        self.assertEqual((p["task"], p["overall"], p["label"]), (25, 40, "Fait B"))
        # une annonce plus récente que la liste de tâches l'emporte
        self.write(_line("TodoWrite", todos), _line("Bash", {"command": "ccs chat avancement 90 95 Fin"}))
        self.assertEqual(avancement.read(self.path)["task"], 90)

    def test_setting(self):
        with mock.patch("ccs_app.settings.load_settings", return_value={"chat": {"progress": False}}):
            self.assertFalse(avancement.setting())
        with mock.patch("ccs_app.settings.load_settings", return_value={}):
            self.assertTrue(avancement.setting())


class CliTest(unittest.TestCase):
    def test_cli(self):
        from ccs_app import cli
        with mock.patch("sys.stdout"):
            self.assertEqual(cli.main(["chat", "avancement", "20", "50", "Étape"]), 0)
        with mock.patch("sys.stderr"):
            self.assertEqual(cli.main(["chat", "avancement", "abc"]), 2)


if __name__ == "__main__":
    unittest.main()
