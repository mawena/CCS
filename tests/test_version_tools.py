"""Outillage de release : scripts/version.py et nom du cache du service worker."""
import datetime as dt
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from ccs_app.server import web as webmod

RACINE = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("version_script", RACINE / "scripts/version.py")
version = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(version)

FICHIERS = ["ccs_app/__init__.py", "windows-app/package.json", "android-app/app/build.gradle.kts",
            "ios-app/project.yml", "CHANGELOG.md", "debian/changelog"]


class VersionScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for rel in FICHIERS:
            (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(RACINE / rel, self.tmp / rel)
        cl = self.tmp / "CHANGELOG.md"
        cl.write_text(cl.read_text().replace("## [Non publié]\n", "## [Non publié]\n\n### Ajouté\n\n- **Truc** : `nouveau`.\n", 1))

    def test_tous_les_fichiers(self):
        avant = version.actuelle(self.tmp)
        maj, mi, pa = (int(x) for x in avant.split("."))
        nouvelle = f"{maj}.{mi + 1}.0"
        out = version.calculer(nouvelle, self.tmp, jour=dt.date(2000, 1, 1))
        self.assertEqual(set(out), {self.tmp / r for r in FICHIERS})
        for contenu in out.values():
            self.assertIn(nouvelle, contenu)
        deb = out[self.tmp / "debian/changelog"]
        self.assertTrue(deb.startswith(f"ccs ({nouvelle}) noble"))
        self.assertIn("  * Truc : nouveau.", deb)
        cl = out[self.tmp / "CHANGELOG.md"]
        self.assertIn(f"## [Non publié]\n\n## [{nouvelle}] - 2000-01-01\n\n### Ajouté", cl)
        g = (self.tmp / "android-app/app/build.gradle.kts").read_text()
        code = int(version.re.search(r"versionCode = (\d+)", g).group(1))
        self.assertIn(f"versionCode = {code + 1}", out[self.tmp / "android-app/app/build.gradle.kts"])

    def test_date_debian_croissante(self):
        out = version.calculer("99.0.0", self.tmp, jour=dt.date(2000, 1, 1))
        lignes = [l for l in out[self.tmp / "debian/changelog"].splitlines() if l.startswith(" -- ")]
        d = [version.email.utils.parsedate_to_datetime(l.split("  ", 1)[1]) for l in lignes[:2]]
        self.assertGreater(d[0], d[1])

    def test_refus(self):
        with self.assertRaises(version.ErreurVersion):
            version.calculer("1.0", self.tmp)
        with self.assertRaises(version.ErreurVersion):
            version.calculer(version.actuelle(self.tmp), self.tmp)


class ServiceWorkerCacheTest(unittest.TestCase):
    def test_nom_depend_du_contenu(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "sw.js").write_text('const CACHE = "ccs-dev";\nconst SHELL = [];\n')
        (tmp / "a.js").write_text("1")
        premier = webmod.service_worker_source(tmp)
        self.assertRegex(premier, r'const CACHE = "ccs-[0-9a-f]{12}";')
        empreinte = webmod.web_fingerprint(tmp)
        (tmp / "a.js").write_text("2")
        self.assertNotEqual(empreinte, webmod.web_fingerprint(tmp))

    def test_vrai_sw(self):
        self.assertRegex(webmod.service_worker_source(), r'const CACHE = "ccs-[0-9a-f]{12}";')


if __name__ == "__main__":
    unittest.main()
