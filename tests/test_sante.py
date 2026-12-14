"""Santé du parc : sondes et code de sortie."""

import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

from ccs_app import distant, sante
from ccs_app.doctor import AVERTISSEMENT, ERREUR, OK, Check

Usage = namedtuple("Usage", "total used free")
GB = 2 ** 30


class SanteTest(unittest.TestCase):
    def test_disk_thresholds(self):
        for used, want in ((50, OK), (86, AVERTISSEMENT), (96, ERREUR)):
            c = sante.disk(usage=lambda _p, u=used: Usage(100 * GB, u * GB, (100 - u) * GB))
            self.assertEqual(c.statut, want)

    def test_ram(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "meminfo"
            f.write_text("MemTotal: 1000 kB\nMemAvailable: 50 kB\n")
            self.assertEqual(sante.ram(str(f)).statut, ERREUR)
            f.write_text("MemTotal: 1000 kB\nMemAvailable: 500 kB\n")
            self.assertEqual(sante.ram(str(f)).statut, OK)
            self.assertEqual(sante.ram(str(Path(d) / "absent")).statut, AVERTISSEMENT)

    def test_mesh(self):
        self.assertEqual(sante.mesh({}).statut, ERREUR)
        self.assertEqual(sante.mesh({"a": "100.64.0.1"}).statut, OK)

    def test_machines(self):
        ms = [distant.Machine(id="1", name="a", online=True, cores=4, load=1.0),
              distant.Machine(id="2", name="b", online=False),
              distant.Machine(id="3", name="c", online=True, cores=2, load=6.0)]
        self.assertEqual([c.statut for c in sante.machines(ms)], [OK, AVERTISSEMENT, AVERTISSEMENT])

    def test_modal(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sante.modal(which=lambda _n: None, home=d).statut, AVERTISSEMENT)
            self.assertEqual(sante.modal(which=lambda n: "/x", home=d).statut, ERREUR)
            (Path(d) / ".modal.toml").write_text("")
            self.assertEqual(sante.modal(which=lambda n: "/x", home=d).statut, OK)

    def test_command_exit_code(self):
        out = []
        self.assertEqual(sante.command([], checks=[Check("a", OK, "ok")], out=out.append), 0)
        self.assertIn("Tout va bien", out[0])
        self.assertEqual(sante.command([], checks=[Check("a", ERREUR, "x", "fix")], out=out.append), 1)
        self.assertIn("→ fix", out[1])
        self.assertEqual(sante.command(["x"], out=out.append), 2)


if __name__ == "__main__":
    unittest.main()
