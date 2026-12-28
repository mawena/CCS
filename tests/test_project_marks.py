"""Projets épinglés, couleur et étiquette (project_marks) : fichier CCS partagé par tous les appareils."""

import os
import tempfile
import unittest
from unittest import mock

from ccs_app import core, project_marks


class ProjectMarksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        env = mock.patch.dict(os.environ, {"HOME": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_pin_color_label_are_kept_and_cleaned(self):
        self.assertEqual(project_marks.load(), {})
        m = project_marks.set_mark("/p/a/", pinned=True, now=10)
        self.assertEqual(m, {"pinned": 10, "important": False, "color": "", "label": ""})
        project_marks.set_mark("/p/a", pinned=True, now=99)          # déjà épinglé : l'heure reste
        project_marks.set_mark("/p/a", color="vert", label="  client   urgent " + "x" * 40)
        got = project_marks.load()["/p/a"]
        self.assertEqual((got["pinned"], got["color"]), (10, "vert"))
        self.assertTrue(got["label"].startswith("client urgent x"))
        self.assertEqual(len(got["label"]), project_marks.LABEL_MAX)
        self.assertEqual(oct(project_marks.path().parent.stat().st_mode & 0o777), "0o700")

    def test_empty_mark_is_dropped(self):
        project_marks.set_mark("/p/a", pinned=True, color="bleu")
        project_marks.set_mark("/p/a", pinned=False, color="")
        self.assertEqual(project_marks.load(), {})

    def test_bad_values_are_refused_and_bad_file_ignored(self):
        for kw in ({"color": "fuchsia"}, {"label": 3}):
            with self.assertRaises(ValueError):
                project_marks.set_mark("/p/a", **kw)
        with self.assertRaises(ValueError):
            project_marks.set_mark("relatif", pinned=True)
        project_marks.path().parent.mkdir(parents=True, exist_ok=True)
        core.atomic_write_json(project_marks.path(), {"version": 1, "marks": {
            "relatif": {"pinned": 1}, "/ok": {"pinned": True, "color": "fuchsia", "label": "a"}, "/rien": {}}})
        self.assertEqual(project_marks.load(), {"/ok": {"pinned": 0, "important": False, "color": "", "label": "a"}})
        core.atomic_write_json(project_marks.path(), {"version": 2, "marks": {"/ok": {"label": "a"}}})
        self.assertEqual(project_marks.load(), {})


if __name__ == "__main__":
    unittest.main()
