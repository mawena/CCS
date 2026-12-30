"""Micro et haut-parleur de Jarvis, et la garde qui l'empêche de s'entendre parler."""

import array
import math
import sys
import time

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

RATE_IN, RATE_OUT = 16000, 24000
BLOCK = 1280                      # échantillons : 80 ms de micro, ce que le réveil attend
STEP = 1920                       # 80 ms de sa voix

# Même règle que garde.js (Jarvis) et GardeEcho.kt (Android) : modifier les trois.
TRAINE = 0.7                      # s : retard du haut-parleur et résonance de la pièce
MARGE = 4                         # 12 dB au-dessus de l'écho attendu
PLANCHER = 700                    # au casque l'écho est nul : un souffle ne suffit pas
BLOCS = 3                         # 240 ms de suite
APPRENTISSAGE = 12                # blocs entendus avant de croire ce qu'on a appris


def samples(data):
    pcm = array.array("h")
    pcm.frombytes(data[:len(data) & ~1])
    if sys.byteorder == "big":
        pcm.byteswap()
    return pcm


def level(pcm):
    return math.sqrt(sum(v * v for v in pcm) / (len(pcm) or 1))


class Garde:
    """Pendant que Jarvis parle, et juste après, le micro ne passe que s'il dépasse nettement l'écho."""

    def __init__(self):
        self.part = self.appris = 0
        self.vider()

    def vider(self):
        self.dehors, self.suite, self.ouverte, self.retenus = [], 0, False, []

    def sortie(self, niveau, debut, fin):
        self.dehors.append([niveau, debut, fin])

    def couper(self, t):
        self.dehors = [[n, a, min(b, t)] for n, a, b in self.dehors if a <= t]

    def filtrer(self, bloc, t):
        """Blocs à transmettre pour ce bloc (octets) : lui, du silence, ou lui et le début retenu."""
        self.dehors = [d for d in self.dehors if d[2] + TRAINE > t]
        joues = [d[0] for d in self.dehors if d[1] <= t]
        if not joues:
            self.suite, self.ouverte, self.retenus = 0, False, []
            return [bloc]
        fort, niveau = max(joues), level(samples(bloc))
        sur = self.appris >= APPRENTISSAGE
        self.suite = self.suite + 1 if sur and niveau > max(PLANCHER, self.part * fort * MARGE) else 0
        if fort > 200:
            r = niveau / fort
            # après l'apprentissage, la part monte lentement : une phrase dite pendant la sienne ne la fausse pas
            self.part = max(self.part * 0.99, min(r, self.part * 1.02 + 1e-4)) if sur else max(self.part, r)
            self.appris += 1
        if self.ouverte:
            return [bloc]
        if self.suite >= BLOCS:
            self.ouverte, debut, self.retenus = True, self.retenus, []
            return [*debut, bloc]
        self.retenus = [*self.retenus, bloc][-BLOCS - 1:]
        return [bytes(len(bloc))]


def _format(rate):
    from PyQt6.QtMultimedia import QAudioFormat
    f = QAudioFormat()
    f.setSampleRate(rate)
    f.setChannelCount(1)
    f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return f


class Micro(QObject):
    """Blocs de 80 ms, 16 kHz, 16 bits. Un seul micro pour Jarvis, le réveil et la dictée."""

    bloc = pyqtSignal(bytes)
    perdu = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.io = None
        self.rest = b""

    @property
    def ouvert(self):
        return self.source is not None

    def ouvrir(self):
        if self.source is not None:
            return
        try:
            from PyQt6.QtMultimedia import QAudio, QAudioSource, QMediaDevices
        except ImportError:
            raise OSError("le module audio de Qt manque (python3-pyqt6.qtmultimedia)") from None
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise OSError("aucun micro sur ce PC")
        self.rest = b""
        self.source = QAudioSource(device, _format(RATE_IN), self)
        self.source.setBufferSize(BLOCK * 8)
        self.io = self.source.start()
        if self.io is None or self.source.error() not in (QAudio.Error.NoError, QAudio.Error.UnderrunError):
            self.fermer()
            raise OSError("micro indisponible")
        self.io.readyRead.connect(self._read)
        self.source.stateChanged.connect(self._state)

    def _state(self, state):
        from PyQt6.QtMultimedia import QAudio
        if self.source is not None and state == QAudio.State.StoppedState:
            self.fermer()
            self.perdu.emit()

    def _read(self):
        if self.io is None:
            return
        self.rest += bytes(self.io.readAll())
        size = BLOCK * 2
        while len(self.rest) >= size and self.source is not None:
            bloc, self.rest = self.rest[:size], self.rest[size:]
            self.bloc.emit(bloc)

    def fermer(self):
        source, self.source, self.io, self.rest = self.source, None, None, b""
        if source is not None:
            source.stop()
            source.deleteLater()


class HautParleur(QObject):
    """Voix de Jarvis (24 kHz) : s'arrête net quand on lui coupe la parole."""

    def __init__(self, garde, parent=None):
        super().__init__(parent)
        self.garde, self.sink, self.io = garde, None, None
        self.wait, self.fin, self.niveaux = bytearray(), 0.0, []
        self.timer = QTimer(self, interval=20)
        self.timer.timeout.connect(self._feed)

    def preparer(self):
        if self.sink is not None:
            return
        try:
            from PyQt6.QtMultimedia import QAudioSink, QMediaDevices
        except ImportError:
            raise OSError("le module audio de Qt manque (python3-pyqt6.qtmultimedia)") from None
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise OSError("aucun haut-parleur sur ce PC")
        self.sink = QAudioSink(device, _format(RATE_OUT), self)
        self.sink.setBufferSize(RATE_OUT * 2 // 5)       # 200 ms : la parole coupée s'arrête vite
        self.io = self.sink.start()

    def jouer(self, data):
        pcm = samples(data)
        if self.sink is None or not pcm:
            return
        now = time.monotonic()
        self.fin = max(self.fin, now + 0.03)
        for i in range(0, len(pcm), STEP):
            part, t = pcm[i:i + STEP], self.fin + i / RATE_OUT
            n = level(part)
            self.garde.sortie(n, t, t + len(part) / RATE_OUT)
            self.niveaux.append((n, t + len(part) / RATE_OUT))
        self.fin += len(pcm) / RATE_OUT
        self.wait += data[:len(pcm) * 2]
        self.timer.start()
        self._feed()

    def _feed(self):
        if self.io is None or not self.wait:
            self.timer.stop()
            return
        n = min(self.sink.bytesFree(), len(self.wait)) & ~1
        if n > 0:
            done = self.io.write(bytes(self.wait[:n]))
            del self.wait[:max(done, 0)]

    def couper(self):
        self.timer.stop()
        self.wait.clear()
        self.niveaux.clear()
        self.fin = 0.0
        self.garde.couper(time.monotonic())
        if self.sink is not None:
            self.sink.reset()
            self.io = self.sink.start()

    def fermer(self):
        self.timer.stop()
        self.wait.clear()
        self.niveaux.clear()
        self.fin = 0.0
        sink, self.sink, self.io = self.sink, None, None
        if sink is not None:
            sink.stop()
            sink.deleteLater()

    @property
    def parle(self):
        return time.monotonic() < self.fin

    def niveau(self):
        now = time.monotonic()
        while self.niveaux and self.niveaux[0][1] < now:
            self.niveaux.pop(0)
        return min(1.0, self.niveaux[0][0] / 9000) if self.niveaux and self.parle else 0.0

    def bip(self):
        if self.sink is None:
            return
        n, pcm, phase = RATE_OUT * 18 // 100, array.array("h"), 0.0
        for i in range(n):
            x = i / n
            phase += 2 * math.pi * 660 * (1.5 ** min(1.0, x * 1.5)) / RATE_OUT
            pcm.append(int(3900 * (0.01 ** x) * math.sin(phase)))
        self.jouer(pcm.tobytes())
