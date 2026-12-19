"""Release en un clic : dépôt temporaire avec origin local, gh et depot.py simulés, aucun réseau."""

import subprocess
import unittest
from pathlib import Path

from ccs_app import release
from tests.git_helpers import GitTestCase, commit_file, g

CHANGELOG = """# Changelog

## [Non publié]

### Ajouté

- Une nouveauté.

## [1.0.0] - 2026-01-01

- Départ.
"""
RECETTE = """nom = "demo"
version = "echo {version} > VERSION"
tests = "echo tests ok"
construire = "mkdir -p dist && echo paquet > dist/demo_{version}.deb"
fichiers = ["dist/*.deb"]
apt = true
deployer = "echo deploye {version}"
"""


class Faux:
    """Lanceur : gh et depot.py sont simulés (enregistrés), le reste tourne pour de vrai."""

    def __init__(self, gh_ok=True):
        self.appels = []
        self.gh_ok = gh_ok

    def __call__(self, argv, cwd, journal, env=None):
        if argv[0] == "gh" or "synchroniser" in argv:
            self.appels.append(list(argv))
            journal("(simulé) " + " ".join(argv[:3]))
            return (0 if self.gh_ok or argv[0] != "gh" else 1), ""
        return release.lancer(argv, cwd, journal, env)


class ReleaseTestCase(GitTestCase):
    def setUp(self):
        super().setUp()
        base = Path(self.tmp)
        self.origin = base / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.repo = base / "demo"
        self.repo.mkdir()
        g(self.repo, "init", "-q", "-b", "main")
        commit_file(self.repo, "CHANGELOG.md", CHANGELOG)
        commit_file(self.repo, ".ccs/release.toml", RECETTE)
        g(self.repo, "tag", "-a", "v1.0.0", "-m", "1.0.0")
        g(self.repo, "remote", "add", "origin", str(self.origin))
        g(self.repo, "checkout", "-q", "-b", "develop")
        g(self.repo, "push", "-q", "origin", "main", "develop", "v1.0.0")
        self.faux = Faux()
        self.journal = []

    def lancer(self, version=None, sec=False, repo=None):
        r = release.Release(repo or self.repo, version, sec, self.journal.append, self.faux,
                            depot=Path("/inexistant/depot.py"))
        return r.executer()

    def sha(self, ref, repo=None):
        return g(repo or self.repo, "rev-parse", ref).strip()


class TestPur(unittest.TestCase):
    def test_proposition_semver(self):
        def cl(corps):
            return f"## [Non publié]\n\n{corps}\n\n## [1.2.3] - x\n"
        self.assertEqual(release.proposer_version("v1.2.3", cl("### Ajouté\n\n- a")), "1.3.0")
        self.assertEqual(release.proposer_version("v1.2.3", cl("### Corrigé\n\n- a")), "1.2.4")
        self.assertEqual(release.proposer_version("v1.2.3", cl("### Corrigé\n\n- BREAKING : x")), "2.0.0")
        self.assertEqual(release.proposer_version("", cl("### Ajouté\n\n- a")), "0.1.0")

    def test_section_vide(self):
        self.assertFalse(release.section_non_vide("## [Non publié]\n\n### Ajouté\n\n## [1.0.0] - x\n- a\n"))
        self.assertTrue(release.section_non_vide("## [Non publié]\n\n- a\n"))

    def test_recette_par_defaut(self):
        r = release.lire_recette("/tmp")
        self.assertEqual((r.nom, r.presente, r.apt), ("tmp", False, False))


class TestPlan(ReleaseTestCase):
    def test_a_blanc_ne_change_rien(self):
        avant = (self.sha("develop"), g(self.repo, "branch", "-a"), g(self.repo, "worktree", "list"))
        res = self.lancer(sec=True)
        self.assertTrue(res.ok)
        self.assertEqual(res.version, "1.1.0")
        self.assertEqual([e[0] for e in res.etapes],
                         ["verifier", "version", "worktree", "changelog", "tests", "construire", "main",
                          "develop", "pousser", "gh", "apt", "deployer", "nettoyer"])
        self.assertEqual(avant, (self.sha("develop"), g(self.repo, "branch", "-a"), g(self.repo, "worktree", "list")))
        self.assertEqual(self.faux.appels, [])


class TestRelease(ReleaseTestCase):
    def test_release_complete(self):
        res = self.lancer()
        self.assertTrue(res.ok, res.erreur)
        self.assertEqual([e[0] for e in res.etapes],
                         ["verifier", "version", "worktree", "changelog", "tests", "construire", "main",
                          "develop", "pousser", "gh", "apt", "deployer", "nettoyer"])
        # main et develop poussés, tag annoté présent sur origin et sur la fusion
        self.assertEqual(self.sha("main"), self.sha("main", self.origin))
        self.assertEqual(self.sha("develop"), self.sha("develop", self.origin))
        self.assertEqual(g(self.repo, "cat-file", "-t", "v1.1.0").strip(), "tag")
        self.assertEqual(self.sha("v1.1.0^{commit}"), self.sha("main"))
        self.assertEqual(g(self.origin, "cat-file", "-t", "v1.1.0").strip(), "tag")
        # la fusion dans develop contient la version et le CHANGELOG publié
        self.assertEqual(g(self.repo, "show", "develop:VERSION").strip(), "1.1.0")
        self.assertIn("## [1.1.0] - ", g(self.repo, "show", "develop:CHANGELOG.md"))
        self.assertIn("## [Non publié]", g(self.repo, "show", "develop:CHANGELOG.md"))
        # gh après le tag distant, avec les fichiers construits dans le worktree (pas dans le dépôt)
        gh, depot = self.faux.appels
        self.assertEqual(gh[:4], ["gh", "release", "create", "v1.1.0"])
        self.assertTrue(gh[-1].endswith("dist/demo_1.1.0.deb"))
        self.assertEqual(depot[-2:], ["synchroniser", "demo"])
        self.assertFalse((self.repo / "dist").exists())
        # notes = section du CHANGELOG
        # plus de branche release ni de worktree temporaire
        self.assertEqual(g(self.repo, "branch", "--list", "release/*").strip(), "")
        self.assertEqual(len(g(self.repo, "worktree", "list").strip().splitlines()), 1)
        self.assertTrue(any("deploye 1.1.0" in ligne for ligne in self.journal))

    def test_sans_recette(self):
        g(self.repo, "rm", "-q", ".ccs/release.toml")
        g(self.repo, "commit", "-q", "-m", "sans recette")
        g(self.repo, "push", "-q", "origin", "develop")
        res = self.lancer()
        self.assertTrue(res.ok, res.erreur)
        self.assertEqual([e[0] for e in res.etapes],
                         ["verifier", "version", "worktree", "changelog", "main", "develop", "pousser", "gh",
                          "nettoyer"])
        self.assertEqual(len(self.faux.appels), 1)   # gh seulement : ni APT ni déploiement

    def test_refus_arbre_sale(self):
        (self.repo / "sale.txt").write_text("x")
        res = self.lancer()
        self.assertFalse(res.ok)
        self.assertIn("pas propre", res.erreur)
        self.assertEqual(self.faux.appels, [])

    def test_refus_pas_sur_develop(self):
        g(self.repo, "checkout", "-q", "main")
        res = self.lancer()
        self.assertIn("develop", res.erreur)
        self.assertFalse(res.ok)

    def test_refus_non_poussee(self):
        commit_file(self.repo, "a.txt", "a")
        res = self.lancer()
        self.assertIn("non poussés", res.erreur)

    def test_refus_version_non_croissante(self):
        for v in ("1.0.0", "0.9.0"):
            res = self.lancer(version=v)
            self.assertFalse(res.ok)
            self.assertIn("pas supérieure", res.erreur)
        self.assertEqual(self.lancer(version="abc").erreur.startswith("Version"), True)
        self.assertEqual(self.faux.appels, [])
        self.assertEqual(g(self.origin, "tag", "--list").split(), ["v1.0.0"])

    def test_changelog_vide(self):
        commit_file(self.repo, "CHANGELOG.md", CHANGELOG.replace("- Une nouveauté.\n", ""))
        g(self.repo, "push", "-q", "origin", "develop")
        res = self.lancer()
        self.assertIn("vide", res.erreur)

    def test_echec_construction_ne_detruit_rien(self):
        commit_file(self.repo, ".ccs/release.toml", RECETTE.replace("echo tests ok", "false"))
        g(self.repo, "push", "-q", "origin", "develop")
        avant = self.sha("develop")
        res = self.lancer()
        self.assertFalse(res.ok)
        self.assertEqual(res.etapes[-1], ("tests", "echec"))
        self.assertEqual(self.sha("develop"), avant)
        self.assertEqual(self.sha("develop", self.origin), avant)
        self.assertEqual(g(self.repo, "branch", "--list", "release/*").strip(), "")
        self.assertEqual(len(g(self.repo, "worktree", "list").strip().splitlines()), 1)
        self.assertEqual(self.faux.appels, [])

    def test_pas_de_gh_si_tag_absent_du_distant(self):
        """Si le push du tag échoue, gh release create n'est jamais lancé."""
        crochet = self.origin / "hooks" / "pre-receive"
        crochet.write_text("#!/bin/sh\nwhile read a b ref; do case $ref in refs/tags/*) exit 1;; esac; done\n")
        crochet.chmod(0o755)
        res = self.lancer()
        self.assertFalse(res.ok)
        self.assertEqual(res.etapes[-1], ("pousser", "echec"))
        self.assertEqual(self.faux.appels, [])
        self.assertIn("rien n'est défait", "\n".join(self.journal))


if __name__ == "__main__":
    unittest.main()
