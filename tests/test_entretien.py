"""Entretien : sondes de Vigie (sortie simulée) et sauvegardes chiffrées depuis l'accueil
(vrai gpg, trousseau temporaire, dossier de données temporaire)."""
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import entretien
from tests.test_backup import HAS_GPG, GpgCase


class VigieTest(unittest.TestCase):
    def setUp(self):
        entretien._cache.clear()

    def run_with(self, sondes, code=0):
        def run(cmd, **kw):
            self.assertEqual(cmd[1:], ["etat", "--json"])
            return subprocess.CompletedProcess(cmd, code, json.dumps(sondes), "")
        with mock.patch.object(entretien, "_vigie_bin", return_value="/x/vigie"):
            return entretien.vigie(True, run=run)

    def test_problemes_d_abord_et_compte(self):
        r = self.run_with([
            {"cle": "memoire", "categorie": "Mémoire", "nom": "RAM", "niveau": "ok", "valeur": "53 %"},
            {"cle": "systemd:echecs", "categorie": "systemd", "nom": "unités", "niveau": "critique", "valeur": "1"},
            {"cle": "disque:/", "categorie": "Disque", "nom": "/", "niveau": "attention", "valeur": "85 %", "metrique": 85},
            {"cle": "z", "nom": "inconnu", "niveau": "bizarre"}], code=2)
        self.assertEqual([s["niveau"] for s in r["sondes"]], ["critique", "attention", "attention", "ok"])
        self.assertEqual(r["compte"], {"critique": 1, "attention": 2, "ok": 1})
        self.assertEqual(r["niveau"], "critique")
        self.assertNotIn("metrique", r["sondes"][1])

    def test_tout_va_bien(self):
        r = self.run_with([{"cle": "memoire", "nom": "RAM", "niveau": "ok"}])
        self.assertEqual(r["niveau"], "ok")

    def test_absent(self):
        with mock.patch.object(entretien, "_vigie_bin", return_value=None):
            r = entretien.vigie(True)
        self.assertFalse(r["installe"])

    def test_reponse_illisible(self):
        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, "pas du json", "")
        with mock.patch.object(entretien, "_vigie_bin", return_value="/x/vigie"):
            r = entretien.vigie(True, run=run)
        self.assertIn("erreur", r)

    def test_cache(self):
        appels = []
        def run(cmd, **kw):
            appels.append(1)
            return subprocess.CompletedProcess(cmd, 0, "[]", "")
        with mock.patch.object(entretien, "_vigie_bin", return_value="/x/vigie"):
            entretien.vigie(True, run=run)
            entretien.vigie(False, run=run)
        self.assertEqual(len(appels), 1)


@unittest.skipUnless(HAS_GPG, "gpg absent")
class SauvegardeTest(GpgCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(Path(self.tmp) / "data")})
        p.start()
        self.addCleanup(p.stop)
        self.fill_store()

    def test_sauvegarder_lister_restaurer(self):
        r = entretien.sauvegarder("une-phrase-solide", now=1_700_000_000)
        self.assertEqual(len(r["sauvegardes"]), 1)
        chemin = Path(r["dossier"]) / r["nom"]
        self.assertEqual(chemin.stat().st_mode & 0o777, 0o600)
        self.assertEqual(Path(r["dossier"]).stat().st_mode & 0o777, 0o700)
        self.assertIn("settings.json", r["fichiers"])
        # aperçu sans rien écrire, puis restauration
        (self.store / "settings.json").write_text('{"modifie": true}')
        apercu = entretien.restaurer(r["nom"], "une-phrase-solide")
        self.assertFalse(apercu["fait"])
        self.assertIn("settings.json", apercu["ecrase"])
        self.assertIn("modifie", (self.store / "settings.json").read_text())
        fait = entretien.restaurer(r["nom"], "une-phrase-solide", confirmer=True)
        self.assertTrue(fait["fait"])
        self.assertNotIn("modifie", (self.store / "settings.json").read_text())

    def test_mauvaise_phrase(self):
        r = entretien.sauvegarder("une-phrase-solide")
        with self.assertRaises(entretien.EntretienError) as e:
            entretien.restaurer(r["nom"], "pas-la-bonne-phrase")
        self.assertIn("phrase", str(e.exception).lower())

    def test_phrase_trop_courte(self):
        with self.assertRaises(entretien.EntretienError):
            entretien.sauvegarder("court")

    def test_noms_refuses(self):
        for nom in ("../x.gpg", "settings.json", "ccs-sauvegarde-x/../../y.gpg", None):
            with self.assertRaises(entretien.EntretienError):
                entretien.restaurer(nom, "une-phrase-solide")
            with self.assertRaises(entretien.EntretienError):
                entretien.supprimer(nom)

    def test_supprimer_et_rotation(self):
        with mock.patch.object(entretien, "GARDER", 2):
            for i in range(4):
                nom = entretien.sauvegarder("une-phrase-solide", now=1_700_000_000 + i)["nom"]
                os.utime(entretien.dossier() / nom, (1_700_000_000 + i,) * 2)
        restantes = [s["nom"] for s in entretien.lister()["sauvegardes"]]
        self.assertEqual(len(restantes), 2)
        self.assertEqual(restantes[0], nom)
        nom = entretien.lister()["sauvegardes"][0]["nom"]
        self.assertEqual(len(entretien.supprimer(nom)["sauvegardes"]), 1)
