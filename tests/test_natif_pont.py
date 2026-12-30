"""Pont de l'application native : chat montré dès qu'il existe, fichiers envoyés."""

import os
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PyQt6.QtCore import QCoreApplication, QUrl
    from PyQt6.QtQml import QJSEngine, QJSValue
except ImportError:
    raise unittest.SkipTest("PyQt6 absent") from None

from ccs_app.natif import medias
from ccs_app.natif.pont import Pont

APP = QCoreApplication.instance() or QCoreApplication([])


class MontrerChat(unittest.TestCase):
    def faux(self, etat):
        lien = types.SimpleNamespace(etat=etat)
        return types.SimpleNamespace(wanted=None, _link=lambda m: lien if m != "inconnue" else None,
                                     _sync=mock.Mock()), lien

    def test_ready_machine_is_read_at_once(self):
        pont, lien = self.faux("pret")
        Pont.montrerChat(pont, "pc", "c1")
        self.assertEqual(pont.wanted, ("pc", "c1"))
        pont._sync.assert_called_once_with(lien)

    def test_waits_for_the_connection(self):
        for machine, etat in (("pc", "connexion"), ("inconnue", "pret")):
            pont, _ = self.faux(etat)
            Pont.montrerChat(pont, machine, "c1")
            self.assertEqual(pont.wanted, (machine, "c1"))
            pont._sync.assert_not_called()


class Envoyer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.engine, self.replies, self.asked = QJSEngine(), [], []
        self.pont = types.SimpleNamespace(_reply=lambda _cb, *a: self.replies.append(a), _ask_machine=self.ask)
        self.error = None

    def ask(self, machine, method, done, **params):
        self.asked.append((machine, method, params))
        done({}, self.error)

    def send(self, path, replace=False):
        Pont.envoyer(self.pont, "pc", "/srv", path, replace, QJSValue())

    def test_file_in_pieces(self):
        path = os.path.join(self.dir.name, "a é.bin")
        with open(path, "wb") as f:
            f.write(b"x" * 25)
        with mock.patch.object(medias, "CHUNK", 10):
            self.send(QUrl.fromLocalFile(path).toString(), True)
        self.assertEqual([(p["offset"], p["last"], p["replace"]) for _, _, p in self.asked],
                         [(0, False, True), (10, False, True), (20, True, True)])
        self.assertEqual({(m, n, p["dir"], p["name"]) for m, n, p in self.asked},
                         {("pc", "files.upload", "/srv", "a é.bin")})
        self.assertEqual(self.replies, [("",)])

    def test_refused(self):
        self.send(self.dir.name)
        self.assertEqual((self.asked, self.replies), ([], [("Seuls les fichiers peuvent être envoyés.",)]))
        path = os.path.join(self.dir.name, "b")
        open(path, "w").close()
        self.error = "Existe déjà."
        self.send(path)
        self.assertEqual(self.replies[-1], ("Existe déjà.",))


if __name__ == "__main__":
    unittest.main()
