"""Jarvis dans l'application native : garde anti-écho, congé, conversation, dictée."""

import array
import json
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PyQt6.QtCore import QCoreApplication, QObject, pyqtSignal
except ImportError:
    raise unittest.SkipTest("PyQt6 absent") from None

from ccs_app.natif import assistant, audio, conge, direct, eveil

OUI = ["Merci.", "merci Jarvis", " Non merci, c'est bon.", "OK, merci beaucoup !", "Merci, bonne nuit.",
       "Arrête de m'écouter.", "Jarvis, arrête de m'écouter maintenant", "Tu peux arrêter d'écouter",
       "Ne m'écoute plus", "Mets-toi en veille", "Au revoir Jarvis", "C'est tout, merci", "Tais-toi."]
NON = ["", "Jarvis", "Merci de lancer les tests", "Merci, et lance les tests", "Arrête la session CCS",
       "Arrête la musique", "C'est bon", "Dis-lui merci", "Écoute", "Remercie Awa", "Arrête d'écouter la session CCS"]


def bloc(value):
    return array.array("h", [value, -value] * 640).tobytes()


class Regles(unittest.TestCase):
    def test_conge(self):
        self.assertEqual([p for p in OUI + NON if conge.conge(p)], OUI)

    def test_reveil(self):
        self.assertTrue(eveil.wakes(0.96, 0))
        self.assertTrue(eveil.wakes(0.01, 0.995))
        self.assertFalse(eveil.wakes(0.001, 1))
        self.assertFalse(eveil.wakes(0.9, 0.98))

    def test_garde(self):
        g = audio.Garde()
        self.assertEqual(g.filtrer(bloc(3000), 0), [bloc(3000)])       # il ne parle pas : tout passe
        g.sortie(5000, 0, 10)
        for i in range(20):                                            # son écho : jamais transmis
            self.assertEqual(g.filtrer(bloc(500), i * 0.08), [bytes(2560)])
        out = [g.filtrer(bloc(9000), 2 + i * 0.08) for i in range(4)]  # on lui coupe la parole
        self.assertEqual(out[:2], [[bytes(2560)]] * 2)
        self.assertEqual(out[2][-3:], [bloc(9000)] * 3)
        self.assertEqual(out[3], [bloc(9000)])
        g.couper(3)
        self.assertEqual(g.filtrer(bloc(500), 3.8), [bloc(500)])       # traîne passée

    def test_setup_keeps_the_server_prompt_and_adds_the_session(self):
        s = assistant.setup_now({"systemInstruction": {"parts": [{"text": "base"}]}, "tools": [1]}, "fil",
                                {"id": "x", "nom": "Paie « v2 »", "projet": "Boutique"})
        text = [p["text"] for p in s["systemInstruction"]["parts"]]
        self.assertEqual(text[:2], ["base", "fil"])
        self.assertIn("« Paie v2 »", text[2])
        self.assertIn("Date et heure : ", text[3])
        self.assertEqual(s["tools"], [1])

    def test_refusal_never_shows_the_address(self):
        self.assertIn("Quota", direct.refusal(1011))
        self.assertNotIn("https", direct.refusal(1008, "https://x?access_token=abc"))


class Micro(QObject):
    bloc = pyqtSignal(bytes)
    perdu = pyqtSignal()
    ouvert = False

    def ouvrir(self):
        self.ouvert = True

    def fermer(self):
        self.ouvert = False


class Sortie:
    parle = False

    def __init__(self):
        self.joue, self.coupe = [], 0

    def preparer(self):
        pass

    bip = fermer = preparer

    def niveau(self):
        return 0.0

    def jouer(self, data):
        self.joue.append(data)

    def couper(self):
        self.coupe += 1


class Pont(QObject):
    evenementDe = pyqtSignal(str, str, str)
    _run = pyqtSignal(object, object)

    def __init__(self):
        super().__init__()
        self._run.connect(lambda fn, args: fn(*args))
        self.asked, self.prefs, self.replies = [], {}, {}

    def _link(self, machine):
        return machine

    def ask_on(self, _lien, method, callback, chemin, corps):
        assert method == "jarvis.live"
        self.asked.append((chemin, corps))
        r = self.replies.get(chemin, {})
        callback(r, None)

    def pref(self, key, default=""):
        return self.prefs.get(key, default)

    def garder(self, key, value):
        self.prefs[key] = value


class Lien:
    made = []

    def __init__(self, token, model, setup, handle, told):
        self.token, self.model, self.setup, self.handle, self.told = token, model, setup, handle, told
        self.sent, self.closed = [], False
        Lien.made.append(self)

    def envoyer(self, m):
        self.sent.append(m)

    def fermer(self):
        self.closed = True


class Conversation(unittest.TestCase):
    def setUp(self):
        self.app = QCoreApplication.instance() or QCoreApplication([])
        Lien.made = []
        self.pont = Pont()
        self.pont.replies = {"session": {"jeton": "j", "modeles": ["a", "b"], "silence_s": 25, "voix": "Kore",
                                         "setup": {"systemInstruction": {"parts": [{"text": "base"}]}, "tools": [1],
                                                   "generationConfig": {"x": 1}}}}
        p = mock.patch.object(eveil, "missing", return_value="")
        p.start()
        self.addCleanup(p.stop)
        self.j = assistant.Assistant(self.pont, Lien, Micro(), Sortie())
        self.j.oreille = mock.Mock()
        self.addCleanup(self.j.stop)

    def open(self):
        self.j.basculer()
        link = Lien.made[-1]
        link.told("pret", None)
        return link

    def say(self, link, **content):
        link.told("message", {"serverContent": content})

    def lines(self):
        return [(x["genre"], x["texte"]) for x in self.j.fil_items]

    def test_voice_captured_while_connecting_is_sent(self):
        self.j.basculer()
        self.j.micro.bloc.emit(bloc(100))
        self.assertEqual(self.j.etat, "connexion")
        link = Lien.made[-1]
        link.told("pret", None)
        self.assertEqual(len(link.sent), 1)
        self.assertEqual(self.j.etat, "ecoute")
        self.j.micro.bloc.emit(bloc(100))
        self.assertEqual(len(link.sent), 2)

    def test_second_model_gets_its_own_token(self):
        self.j.basculer()
        Lien.made[-1].told("refus", "non")
        self.assertEqual([x.model for x in Lien.made], ["a", "b"])
        self.assertEqual([c for c, _ in self.pont.asked].count("session"), 2)
        Lien.made[-1].told("refus", "Quota épuisé")
        self.assertEqual((self.j.etat, self.j.texte), ("erreur", "Quota épuisé"))
        self.assertFalse(self.j.micro.ouvert)

    def test_transcript_and_exchange(self):
        link = self.open()
        self.say(link, inputTranscription={"text": " Quelle"})
        self.say(link, inputTranscription={"text": " heure ?"})
        self.say(link, outputTranscription={"text": "Midi."}, modelTurn={"parts": [{"inlineData": {"data": "AAAA"}}]})
        self.say(link, turnComplete=True)
        self.assertEqual(self.lines(), [("moi", "Quelle heure ?"), ("jarvis", "Midi.")])
        self.assertEqual(len(self.j.sortie.joue), 1)
        self.assertIn(("echange", {"moi": " Quelle heure ?", "jarvis": "Midi."}), self.pont.asked)

    def test_thanks_goes_back_to_wake_word_only(self):
        link = self.open()
        self.say(link, inputTranscription={"text": "Merci Jarvis."})
        self.say(link, turnComplete=True)
        self.j._beat()
        self.assertTrue(link.closed)
        self.assertEqual(self.j.etat, "veille")
        self.assertTrue(self.j.micro.ouvert)
        self.j.micro.bloc.emit(bloc(100))
        self.j.oreille.ajouter.assert_called_once()
        self.j._wake()
        self.assertEqual(self.j.etat, "connexion")

    def test_actions_need_the_screen(self):
        self.pont.replies["outil"] = {"reponse": {"en_attente": True}, "confirmation": {"id": "c", "question": "Vraiment ?"}}
        self.pont.replies["confirmer"] = {"message": "Fait."}
        self.j.contexte(json.dumps({"id": "s1", "nom": "N", "projet": "P", "machine": "pc"}), False)
        link = self.open()
        link.told("message", {"toolCall": {"functionCalls": [{"id": "1", "name": "ecrire_session",
                                                              "args": {"session": "ici", "texte": "va"}}]}})
        self.assertIn(("outil", {"nom": "ecrire_session", "args": {"session": "s1", "machine": "pc", "texte": "va"}}),
                      self.pont.asked)
        self.assertEqual(link.sent[-1]["toolResponse"]["functionResponses"][0]["response"], {"en_attente": True})
        self.assertNotIn("confirmer", [c for c, _ in self.pont.asked])
        self.j.confirmer("autre", True)                              # inconnue : rien
        self.assertNotIn("confirmer", [c for c, _ in self.pont.asked])
        self.j.confirmer("c", True)
        self.assertIn(("confirmer", {"id": "c", "accepte": True}), self.pont.asked)
        self.assertEqual(json.loads(self.j.confirmations), [])
        self.assertEqual(self.lines()[-1], ("note", "Fait."))

    def test_announcement_never_acts_nor_listens(self):
        self.pont.replies["prendre"] = {"parle": True}
        self.pont.evenementDe.emit("", "jarvis.annonce", json.dumps({"id": "a", "titre": "Rappel", "texte": "Eau"}))
        link = Lien.made[-1]
        link.told("pret", None)
        self.assertFalse(self.j.micro.ouvert)
        self.assertIn("[ANNONCE] Rappel. Eau", link.sent[0]["realtimeInput"]["text"])
        link.told("message", {"toolCall": {"functionCalls": [{"id": "1", "name": "lancer", "args": {}}]}})
        self.assertNotIn("outil", [c for c, _ in self.pont.asked])
        self.say(link, turnComplete=True)
        self.j._beat()
        self.assertTrue(link.closed)

    def test_announcement_of_another_machine_is_ignored(self):
        self.pont.evenementDe.emit("pc", "jarvis.annonce", json.dumps({"id": "a", "titre": "x", "texte": "y"}))
        self.assertEqual(json.loads(self.j.cartes), [])

    def test_text_waits_for_the_connection(self):
        self.j.ecrire("Bonjour")
        self.assertEqual(self.lines(), [])
        Lien.made[-1].told("pret", None)
        self.assertEqual(self.lines(), [("moi", "Bonjour")])
        self.assertEqual(Lien.made[-1].sent, [{"realtimeInput": {"text": "Bonjour"}}])

    def test_closing_the_panel_closes_the_mic(self):
        link = self.open()
        self.j.taire()
        self.assertTrue(link.closed)
        self.assertFalse(self.j.micro.ouvert)
        self.j._told(self.j.generation - 1, link, "message", {"serverContent": {"outputTranscription": {"text": "x"}}}, None)
        self.assertEqual(self.lines(), [])                           # réponse d'une conversation close

    def test_dictation_keeps_only_the_transcript(self):
        heard, ended = [], []
        self.j.dictee.connect(heard.append)
        self.j.dicteeFinie.connect(ended.append)
        self.j.dicter(True)
        self.j.micro.bloc.emit(bloc(100))
        link = Lien.made[-1]
        self.assertNotIn("tools", link.setup)
        link.told("pret", None)
        self.assertEqual(len(link.sent), 1)
        self.say(link, inputTranscription={"text": "bonjour"}, modelTurn={"parts": [{"inlineData": {"data": "AAAA"}}]})
        self.assertEqual((heard, self.j.sortie.joue), (["bonjour"], []))
        self.j.dicter(False)
        self.assertTrue(link.closed)
        self.assertFalse(self.j.micro.ouvert)
        self.assertEqual(ended, [])


if __name__ == "__main__":
    unittest.main()
