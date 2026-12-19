"""Page Projets : liste des dépôts (lecture seule), états de déploiement, suivi des releases."""

import os
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import projets
from tests.git_helpers import GitTestCase, commit_file, g


class ProjetsTestCase(GitTestCase):
    def setUp(self):
        super().setUp()
        self.home = Path(self.tmp) / "home"
        self.perso = self.home / "Work" / "perso"
        self.perso.mkdir(parents=True)
        os.environ["XDG_STATE_HOME"] = str(Path(self.tmp) / "etat")
        self.addCleanup(os.environ.pop, "XDG_STATE_HOME", None)
        projets._cache.update(t=0.0, cle=None, donnees=None)

    def depot(self, nom, changelog=None, roadmap=None, tag=None):
        d = self.perso / nom
        d.mkdir()
        g(d, "init", "-q", "-b", "develop")
        commit_file(d, "README.md", "x")
        if changelog:
            commit_file(d, "CHANGELOG.md", changelog)
        if roadmap:
            commit_file(d, "ROADMAP.md", roadmap)
        if tag:
            g(d, "tag", "-a", tag, "-m", tag)
        return d


class TestListe(ProjetsTestCase):
    def test_fiche_complete(self):
        d = self.depot("Demo", "# C\n\n## [Non publié]\n\n### Ajouté\n\n- a\n",
                       "# R\n\n## Phase 3 — Gros chantier (en cours)\n\n- [ ] x\n", tag="v1.2.0")
        (d / "sale.txt").write_text("x")
        (d / "README.md").write_text("modifié")
        r = projets.lister(self.home, paquets={"demo": "1.2.0-1"})["projets"]
        self.assertEqual(len(r), 1)
        p = r[0]
        self.assertEqual((p["nom"], p["branche"], p["modifies"], p["tag"]), ("Demo", "develop", 2, "v1.2.0"))
        self.assertTrue(p["a_publier"])
        self.assertIn("Phase 3", p["phase"])
        self.assertEqual(p["deploiement"], "deploye")
        self.assertTrue(p["sans_amont"])
        self.assertFalse(p["recette"])

    def test_deploiement(self):
        self.assertEqual(projets.etat_deploiement("ccs", "v2.22.0", {"ccs": "2.21.1"})[0], "en_retard")
        self.assertEqual(projets.etat_deploiement("ccs", "v2.22.0", {"ccs": "1:2.22.0-3"})[0], "deploye")
        self.assertEqual(projets.etat_deploiement("Coffre", "v1.0.0", {})[0], "sans_paquet")

    def test_recette_nom_et_changelog_vide(self):
        d = self.depot("Hangar", "## [Non publié]\n\n### Ajouté\n\n## [1.0.0] - x\n- a\n", tag="v1.0.0")
        commit_file(d, ".ccs/release.toml", 'nom = "hangar-web"\n')
        p = projets.lister(self.home, paquets={"hangar-web": "0.9.0"})["projets"][0]
        self.assertTrue(p["recette"])
        self.assertFalse(p["a_publier"])
        self.assertEqual(p["deploiement"], "en_retard")

    def test_ignore_non_depots_et_cache(self):
        (self.perso / "pas-un-depot").mkdir()
        self.depot("A")
        with mock.patch.object(projets, "fiche", side_effect=lambda d, p: {"nom": d.name}) as f:
            projets.lister(self.home, paquets={})
            projets.lister(self.home, paquets={})
            self.assertEqual(f.call_count, 1)       # deuxième appel : cache de 60 s
            projets.lister(self.home, force=True, paquets={})
            self.assertEqual(f.call_count, 2)

    def test_liste_en_lecture_seule(self):
        d = self.depot("A")
        avant = g(d, "status", "--porcelain=v2", "--branch"), g(d, "reflog")
        projets.lister(self.home, paquets={})
        self.assertEqual(avant, (g(d, "status", "--porcelain=v2", "--branch"), g(d, "reflog")))


class TestRelease(ProjetsTestCase):
    def test_chemin_inconnu_refuse(self):
        with self.assertRaises(ValueError):
            projets.plan("/tmp", home=self.home)
        with self.assertRaises(ValueError):
            projets.lancer("/etc", home=self.home)

    def test_plan_a_blanc(self):
        d = self.depot("Demo", "## [Non publié]\n\n### Corrigé\n\n- a\n\n## [1.0.0] - x\n", tag="v1.0.0")
        r = projets.plan(str(d), home=self.home)
        self.assertEqual(r["version"], "1.0.1")
        self.assertEqual(r["etapes"][0]["id"], "verifier")
        self.assertFalse(any("Attention" in ligne for ligne in r["journal"]))   # arbre propre, sur develop
        self.assertEqual(g(d, "tag", "--list").split(), ["v1.0.0"])

    def test_suivi_du_journal(self):
        base = projets.dossier_journaux() / "1-abcdef"
        Path(str(base) + ".log").write_text("a\nb\n")
        Path(str(base) + ".json").write_text('{"etat": "fini", "version": "1.1.0"}')
        r = projets.suivre("1-abcdef")
        self.assertEqual((r["lignes"], r["etat"], r["version"]), (["a", "b"], "fini", "1.1.0"))
        self.assertEqual(projets.suivre("1-abcdef", r["offset"])["lignes"], [])
        with self.assertRaises(ValueError):
            projets.suivre("../etc/passwd")

    def test_une_seule_release_a_la_fois(self):
        d = self.depot("Demo")
        base = projets.dossier_journaux() / "2-abcdef"
        Path(str(base) + ".json").write_text('{"etat": "en cours", "pid": %d, "dossier": "%s"}' % (os.getpid(), d))
        self.assertEqual(projets.en_cours()["id"], "2-abcdef")
        with self.assertRaises(ValueError):
            projets.lancer(str(d), home=self.home)


if __name__ == "__main__":
    unittest.main()
