"""L'application Windows (windows-app) : version alignée sur CCS, tests node et workflow présents."""
import json
import os
import shutil
import subprocess
import unittest

import ccs_app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "windows-app")


class WindowsAppTests(unittest.TestCase):
    def test_version_alignee(self):
        with open(os.path.join(APP, "package.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], ccs_app.__version__)

    def test_workflow_joint_les_exe_a_la_release(self):
        with open(os.path.join(ROOT, ".github", "workflows", "windows.yml"), encoding="utf-8") as f:
            texte = f.read()
        self.assertIn("windows-latest", texte)
        self.assertIn("gh release upload", texte)

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_tests_node(self):
        r = subprocess.run(["node", "--test", "test/"], cwd=APP, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
