"""Logique des sous-onglets Clavier et Souris de l'appli GTK (`ccs_app/entree_ui.py`), sans GTK."""

import threading
import unittest

from ccs_app import entree_ui as ui


class MachinesTest(unittest.TestCase):
    def test_tri_et_filtre(self):
        devices = [{"device": "b", "label": "PC"}, {"device": "a", "label": "lp-home"},
                   {"device": "c", "label": "Souris seule", "keyboard": False}, {"label": "sans nom"}, "x"]
        self.assertEqual([m["device"] for m in ui.machines_pour(devices, "keyboard")], ["a", "b"])
        self.assertEqual([m["device"] for m in ui.machines_pour(devices, "mouse")], ["a", "b", "c"])
        self.assertEqual(ui.machines_pour(None), [])

    def test_cible_valide(self):
        ms = [{"device": "a"}, {"device": "b"}]
        self.assertEqual(ui.cible_valide(ms, "b"), "b")
        self.assertEqual(ui.cible_valide(ms, "z"), "a")
        self.assertEqual(ui.cible_valide([], "b"), "")

    def test_libelle(self):
        self.assertEqual(ui.libelle_machine({"device": "a", "label": "PC", "age": 5}), "PC")
        self.assertEqual(ui.libelle_machine({"device": "a", "age": 500}), "a (inactive)")
        self.assertEqual(ui.libelle_machine({"device": "a", "age": "?"}), "a")

    def test_limiteur(self):
        t = [0.0]
        lim = ui.Limiteur(3, horloge=lambda: t[0])
        self.assertTrue(lim.autorise())
        t[0] = 2
        self.assertFalse(lim.autorise())
        t[0] = 3.5
        self.assertTrue(lim.autorise())


class FileEnvoiTest(unittest.TestCase):
    def test_ordre_et_fusion(self):
        recus, bloque = [], threading.Event()

        def envoyer(cible, events):
            bloque.wait(2)
            recus.append((cible, list(events)))
        f = ui.FileEnvoi(envoyer)
        self.assertFalse(f.ajouter("", [{"t": "text", "text": "a"}]))
        self.assertFalse(f.ajouter("pc", []))
        f.ajouter("pc", [1])
        f.ajouter("pc", [2])
        f.ajouter("pc", [3])
        f.ajouter("lp", [4])
        bloque.set()
        self.assertTrue(f.attendre())
        flat = [(c, e) for c, evs in recus for e in evs]
        self.assertEqual(flat, [("pc", 1), ("pc", 2), ("pc", 3), ("lp", 4)])
        self.assertLessEqual(len(recus), 3)        # 2 et 3 partent ensemble

    def test_erreur(self):
        erreurs = []

        def envoyer(_c, _e):
            raise OSError("pont absent")
        f = ui.FileEnvoi(envoyer, erreurs.append)
        f.ajouter("pc", [1])
        f.attendre()
        self.assertEqual([str(e) for e in erreurs], ["pont absent"])


class ClavierTest(unittest.TestCase):
    def test_touches_nommees(self):
        self.assertEqual(ui.depuis_touche("Return"), {"t": "key", "key": "Enter", "mods": []})
        self.assertEqual(ui.depuis_touche("ISO_Left_Tab", shift=True),
                         {"t": "key", "key": "Tab", "mods": ["shift"]})
        self.assertEqual(ui.depuis_touche("Next")["key"], "PageDown")
        self.assertEqual(ui.depuis_touche("Left")["key"], "ArrowLeft")
        self.assertEqual(ui.depuis_touche("XF86AudioRaiseVolume")["key"], "AudioVolumeUp")
        self.assertEqual(ui.depuis_touche("F11")["key"], "F11")

    def test_texte_et_raccourcis(self):
        self.assertEqual(ui.depuis_touche("eacute", "é"), {"t": "text", "text": "é"})
        self.assertEqual(ui.depuis_touche("A", "A", shift=True), {"t": "text", "text": "A"})
        self.assertEqual(ui.depuis_touche("space", ""), {"t": "text", "text": " "})
        self.assertEqual(ui.depuis_touche("KP_5", "5"), {"t": "text", "text": "5"})
        self.assertEqual(ui.depuis_touche("C", "C", ctrl=True, shift=True),
                         {"t": "key", "key": "C", "mods": ["ctrl", "shift"]})
        self.assertEqual(ui.depuis_touche("c", "c", ctrl=True), {"t": "key", "key": "c", "mods": ["ctrl"]})

    def test_touches_ignorees(self):
        for nom in ("Control_L", "Shift_R", "Caps_Lock", "dead_circumflex", "", "VoidSymbol"):
            self.assertIsNone(ui.depuis_touche(nom))

    def test_modificateurs_a_bascule(self):
        self.assertEqual(ui.avec_mods({"t": "text", "text": "c"}, ["ctrl"]),
                         {"t": "key", "key": "c", "mods": ["ctrl"]})
        self.assertEqual(ui.avec_mods(ui.evenement_touche("Tab", ["shift"]), ["alt", "ctrl", "alt"]),
                         {"t": "key", "key": "Tab", "mods": ["ctrl", "shift", "alt"]})
        self.assertEqual(ui.avec_mods({"t": "key", "key": "x"}, ["meta"])["mods"], ["meta"])
        self.assertEqual(ui.avec_mods({"t": "text", "text": "abc"}, ["ctrl"]), {"t": "text", "text": "abc"})
        self.assertEqual(ui.avec_mods({"t": "text", "text": "a"}, []), {"t": "text", "text": "a"})
        self.assertEqual(ui.normaliser_mods(["meta", "inconnu", "ctrl"]), ["ctrl", "meta"])

    def test_listes_de_boutons(self):
        self.assertEqual(len(ui.FONCTIONS), 12)
        for r in ui.RACCOURCIS:
            self.assertEqual(ui.normaliser_mods(r["mods"]), r["mods"])


class SourisTest(unittest.TestCase):
    def test_sensibilite(self):
        self.assertEqual(ui.lire_sensibilite(None), 1.2)
        self.assertEqual(ui.lire_sensibilite("x"), 1.2)
        self.assertEqual(ui.lire_sensibilite(float("nan")), 1.2)
        self.assertEqual(ui.lire_sensibilite(9), 3.0)
        self.assertEqual(ui.lire_sensibilite(0.1), 0.5)
        self.assertEqual(ui.lire_sensibilite(1.234), 1.23)

    def test_acceleration(self):
        self.assertAlmostEqual(ui.accelerer(0, 2), 0)
        self.assertAlmostEqual(ui.accelerer(16, 1), 32)
        self.assertAlmostEqual(ui.accelerer(-100, 1), -250)

    def test_crans(self):
        self.assertEqual(ui.crans(50), (2, 2))
        self.assertEqual(ui.crans(-30), (-1, -6))
        self.assertEqual(ui.crans_molette(0.0, -2.5), (0, -1))
        self.assertEqual(ui.crans_molette(1, 0), (1, 0))

    def test_regroupeur(self):
        t, envois, minuteurs = [0.0], [], []
        r = ui.Regroupeur(envois.append, horloge=lambda: t[0],
                          minuteur=lambda ms, fn: minuteurs.append((ms, fn)) or len(minuteurs),
                          annuler=lambda _j: None)
        r.ajouter(3.6, -1.2)                       # premier : envoyé tout de suite
        self.assertEqual(envois, [{"t": "move", "dx": 3, "dy": -1}])
        t[0] = 5
        r.ajouter(1.0, 0)
        r.ajouter(1.0, 0)                          # regroupés jusqu'à l'échéance
        self.assertEqual(len(envois), 1)
        self.assertEqual(minuteurs[0][0], 15)
        t[0] = 20
        self.assertFalse(minuteurs[0][1]())
        self.assertEqual(envois[-1], {"t": "move", "dx": 2, "dy": 0})
        r.ajouter(0.2, 0)
        r.arreter()
        self.assertIsNone(r.vider())

    def test_regroupeur_sans_minuteur(self):
        envois = []
        r = ui.Regroupeur(envois.append, horloge=lambda: 0.0)
        r.ajouter(2, 2)
        r.ajouter(2, 2)
        self.assertEqual(len(envois), 2)


class ReglagesTest(unittest.TestCase):
    def test_lecture_et_ecriture(self):
        self.assertEqual(ui.reglages_entree({}), {"cible": "", "sensibilite": 1.2})
        self.assertEqual(ui.reglages_entree({"entree": {"cible": 3, "sensibilite": "2"}}),
                         {"cible": "", "sensibilite": 2.0})
        s = {"theme": "sombre", "entree": {"cible": "pc"}}
        out = ui.avec_reglage(s, sensibilite=1.5)
        self.assertEqual(out, {"theme": "sombre", "entree": {"cible": "pc", "sensibilite": 1.5}})
        self.assertEqual(s["entree"], {"cible": "pc"})       # copie : l'original ne bouge pas


if __name__ == "__main__":
    unittest.main()
