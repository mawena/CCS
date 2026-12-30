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
from ccs_app.natif.discussion import Discussion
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


class Rejoindre(unittest.TestCase):
    """Ouverture d'un chat : derniers événements, puis le journal ; rien de perdu ni en double."""

    def setUp(self):
        from PyQt6.QtCore import QObject
        self.asked, outer = [], self

        class Faux(QObject):
            def ask_on(self, _lien, method, callback=None, **params):
                outer.asked.append((method, params, callback))
        self.pont = Faux()
        self.chat = Discussion(self.pont, "c1", "/srv", path="/j.jsonl", session_id="s")

    def last(self, method):
        return next((p, cb) for m, p, cb in reversed(self.asked) if m == method)

    @staticmethod
    def said(seq, text):
        return {"seq": seq, "ts": 1000 + seq, "event": {"type": "AssistantText", "msg_id": f"m{seq}", "text": text}}

    def texts(self):
        return [i["texte"] for i in self.chat.fil.items if i["genre"] == "claude"]

    def test_only_the_end_is_replayed(self):
        self.chat.known_seq = 2000
        self.chat.attach()
        params, done = self.last("chat.attach")
        self.assertEqual((params["since"], params["recents"]), (1850, 150))
        done({"events": [self.said(1851, "fin")], "seq": 2000, "state": "idle", "history_before": 1}, None)
        params, done = self.last("conversations.messages")
        self.assertEqual(params["before"], 2851)            # ancien serveur : heure du premier événement repris
        done(None, RuntimeError("Connexion perdue."))
        self.assertFalse(self.chat.loaded)                  # relu à la reconnexion

    def test_new_server_gives_the_hour(self):
        self.chat.known_seq = 2000
        self.chat.attach()
        self.last("chat.attach")[1]({"events": [self.said(5, "a")], "seq": 2000, "recents": True,
                                     "history_before": 77}, None)
        self.assertEqual(self.last("conversations.messages")[0]["before"], 77)

    def test_events_arriving_first_do_not_hide_the_replay(self):
        self.chat.attach()
        self.chat.receive(self.said(9, "neuf"))
        self.last("chat.attach")[1]({"events": [self.said(8, "huit"), self.said(9, "neuf")], "seq": 9}, None)
        self.assertEqual(self.texts(), ["huit", "neuf"])

    def test_old_server_with_an_older_request_says_so(self):
        self.chat.known_seq = 2000
        self.chat.attach()
        self.last("chat.attach")[1]({"events": [self.said(1900, "fin")], "seq": 2000, "state": "permission"}, None)
        self.assertEqual(sum(m == "chat.attach" for m, _p, _cb in self.asked), 1)    # rien de lourd
        self.assertIn("version web", str(self.chat.fil.items[-1]))

    def test_restarted_bridge_starts_over(self):
        self.chat.receive(self.said(50, "avant"))
        self.chat.known_seq = 2000
        self.chat.attach(again=True)
        self.last("chat.attach")[1]({"events": [], "seq": 3}, None)
        self.assertEqual(self.last("chat.attach")[0]["since"], 0)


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
