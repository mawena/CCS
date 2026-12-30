"""Lecture à voix haute des réponses, et radio demandée à Jarvis."""

import base64
import os
import tempfile

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot


def player(parent):
    """Lecteur et sortie de Qt, ou OSError si le module manque."""
    try:
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    except ImportError:
        raise OSError("le module audio de Qt manque (python3-pyqt6.qtmultimedia)") from None
    p, out = QMediaPlayer(parent), QAudioOutput(parent)
    p.setAudioOutput(out)
    return p, out


class Voix(QObject):
    """`voix` en QML. La voix est produite par le pont de la machine (`voice.speak`), en MP3."""

    fini = pyqtSignal(str)
    change = pyqtSignal()

    def __init__(self, pont):
        super().__init__(pont)
        self.pont, self.player, self.out, self.key, self.turn, self.path = pont, None, None, "", 0, ""

    cle = pyqtProperty(str, lambda s: s.key, notify=change)

    @pyqtSlot(str, str, str)
    def lire(self, machine, text, key):
        self.arreter()
        self.key, turn, parts = key, self.turn, []
        self.change.emit()

        def step(r, err):
            if turn != self.turn:
                return
            if err is not None:
                self._stop(getattr(err, "message", "") or str(err))
                return
            data = base64.b64decode(r.get("data") or "")
            parts.append(data)
            if data and not r.get("done", True):
                self.pont._ask_machine(machine, "voice.speak", step, text=text, offset=sum(map(len, parts)))
            else:
                self.jouer(b"".join(parts))
        self.pont._ask_machine(machine, "voice.speak", step, text=text, offset=0)

    @pyqtSlot(str, str)
    def extrait(self, name, key):
        """Extrait d'une voix de Jarvis."""
        self.arreter()
        self.key, turn = key, self.turn
        self.change.emit()

        def got(r, err):
            if turn == self.turn:
                if err is not None:
                    self._stop(getattr(err, "message", "") or str(err))
                else:
                    self.jouer(base64.b64decode(r.get("data") or ""))
        self.pont._ask_machine("", "jarvis.extrait", got, nom=name)

    def jouer(self, data):
        try:
            if self.player is None:
                self.player, self.out = player(self)
                self.player.mediaStatusChanged.connect(self._status)
                self.player.errorOccurred.connect(lambda _e, text: self._stop(text))
            fd, self.path = tempfile.mkstemp(suffix=".mp3", prefix="ccs-voix-")
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        except OSError as e:
            self._stop(str(e))
            return
        self.player.setSource(QUrl.fromLocalFile(self.path))
        self.player.play()

    def _status(self, status):
        if status == self.player.MediaStatus.EndOfMedia:
            self._stop()

    def _stop(self, error=""):
        key, self.key = self.key, ""
        self.turn += 1
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())
        if self.path:
            try:
                os.unlink(self.path)
            except OSError:
                pass
            self.path = ""
        if error:
            self.pont.toast.emit(f"Lecture impossible : {error}", "error")
        if key:
            self.change.emit()
            self.fini.emit(key)

    @pyqtSlot()
    def arreter(self):
        self._stop()


class Radio(QObject):
    """Radio jouée par ce PC : baisse pendant la conversation, obéit sans passer par le serveur."""

    change = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.player = self.out = None
        self.title, self.state, self.volume, self.low = "", "", 1.0, False

    def jouer(self, media):
        url = str(media.get("url") or "")
        if media.get("genre") != "radio" or not url.startswith("https://"):
            return
        if self.player is None:
            try:
                self.player, self.out = player(self)
            except OSError as e:
                self.title, self.state = str(media.get("titre") or "Radio"), str(e)
                self.change.emit()
                return
            self.player.playbackStateChanged.connect(self._state)
            self.player.errorOccurred.connect(lambda *_: self._say("ne répond pas"))
        self.title = str(media.get("titre") or "Radio")
        self._level()
        self._say("connexion…")
        self.player.setSource(QUrl(url))
        self.player.play()

    def _say(self, text):
        self.state = text
        self.change.emit()

    @property
    def joue(self):
        return self.player is not None and self.player.playbackState() == self.player.PlaybackState.PlayingState

    def _state(self, _state):
        if self.title:
            self._say("en direct" if self.joue else "en pause")

    def _level(self):
        if self.out is not None:
            self.out.setVolume(self.volume * (0.15 if self.low else 1))

    def baisser(self, low):
        if low != self.low:
            self.low = low
            self._level()

    def basculer(self):
        if self.player is not None:
            self.player.pause() if self.joue else self.player.play()

    def arreter(self):
        self.title = ""
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())
        self.change.emit()

    def obeir(self, name, args):
        """Réponse à l'outil si l'ordre vise cette radio, sinon None : il part au serveur."""
        if not self.title or name != "controler_media" or args.get("appareil") or args.get("lecteur"):
            return None
        order, title = str(args.get("commande") or "").lower(), self.title
        value = str(args.get("valeur", "")).replace("%", "").strip()
        if order == "pause":
            self.player.pause()
        elif order == "lecture":
            self.player.play()
        elif order == "arreter":
            self.arreter()
        elif order == "volume" and value.isdigit():
            self.volume = min(100, int(value)) / 100
            self._level()
        else:
            return None
        return {"reponse": {"fait": True, "lecteur": title}}
