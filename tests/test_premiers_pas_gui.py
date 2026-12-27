"""Dialogue « Première configuration » (GTK, sous Xvfb)."""

import unittest
from unittest import mock

from tests.helpers import HomeTestCase, gui_ready

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Gtk
    GTK = gui_ready()
except (ImportError, ValueError):
    GTK = False

if GTK:
    from ccs_app import premiers_pas as pas
    from ccs_app.gui.premiers_pas_dialog import PremiersPasDialog


def etape(id_, etat, **plus):
    return {"id": id_, "titre": id_, "etat": etat, "detail": "détail", "commandes": [], "code": "", "facultative": False, **plus}


def boutons(w, out=None):
    out = [] if out is None else out
    if isinstance(w, Gtk.Button) and w.get_label():
        out.append(w)
    c = w.get_first_child()
    while c is not None:
        boutons(c, out)
        c = c.get_next_sibling()
    return out


@unittest.skipUnless(GTK, "CCS_GUI_TESTS=1 et un affichage (Xvfb) requis")
class PremiersPasDialogTest(HomeTestCase):
    def test_etapes_actions_et_fin(self):
        etat = {"etapes": [etape("outils", "a_faire", commandes=[{"nom": "Git", "detail": "a && b", "commande": "sudo apt install git"}]),
                           etape("compte", "a_faire"), etape("reseau", "attente", code="7F3K-92QD", facultative=True),
                           etape("session", "fait", facultative=True)], "courante": "outils", "reste": 3, "montrer": True}
        clics = []
        with mock.patch.object(pas, "etat", lambda: etat):
            d = PremiersPasDialog({"compte": ("Se connecter", lambda: clics.append("compte")),
                                   "session": ("Nouvelle session", lambda: clics.append("session"))},
                                  runner=lambda work, done: done(work()))
            self.addCleanup(d.stop)
            noms = [b.get_label() for b in boutons(d.page)]
            self.assertEqual(noms, ["Copier", "Se connecter", "Passer"])       # étape prête : aucun bouton
            next(b for b in boutons(d.page) if b.get_label() == "Se connecter").emit("clicked")
            self.assertEqual(clics, ["compte"])
            self.assertTrue(pas.lire()["commence"])
            next(b for b in boutons(d.page) if b.get_label() == "Passer").emit("clicked")
            self.assertEqual(pas.lire()["passees"], ["reseau"])
            self.assertEqual(d.fin.get_label(), "Finir plus tard")
            etat = {**etat, "etapes": [etape(i, "fait") for i in pas.ETAPES], "reste": 0, "courante": ""}
            d.relire()
            self.assertEqual(d.fin.get_label(), "Terminer")
            d.terminer()
            self.assertTrue(pas.lire()["termine"])


if __name__ == "__main__":
    unittest.main()
