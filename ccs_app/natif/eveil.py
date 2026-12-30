""" « Hey Jarvis » reconnu sur ce PC (openWakeWord) : rien ne part tant qu'il n'est pas dit.

Demande `python3-onnxruntime` et `python3-numpy` ; sans eux, le réveil vocal n'est pas proposé."""

import importlib.util
import queue
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ("melspectrogram", "embedding_model", "hey_jarvis_v0.1", "hey_jarvis_fr")
# Mêmes seuils dans eveil.js (Jarvis) et MotEveil.kt (Android) : modifier les trois.
SUR, DOUTE, SUR_FR = 0.95, 0.002, 0.99


def wakes(origine, francais):
    return origine >= SUR or (origine >= DOUTE and francais >= SUR_FR)


def folder():
    for path in (Path("/usr/share/ccs/eveil"), HERE.parent.parent / "android-app/app/src/main/assets/jarvis"):
        if all((path / f"{n}.onnx").exists() for n in NAMES):
            return path
    return None


def missing():
    """Ce qui empêche le réveil vocal, ou ""."""
    if any(importlib.util.find_spec(m) is None for m in ("onnxruntime", "numpy")):
        return "Le réveil vocal demande le paquet python3-onnxruntime, absent de cette version d'Ubuntu ou pas installé."
    return "" if folder() else "Les modèles du réveil vocal manquent : réinstalle ccs-natif."


class Eveil:
    """`on_wake()` et `on_error(texte)` sont appelés depuis le fil d'écoute."""

    def __init__(self, on_wake, on_error):
        self.on_wake, self.on_error = on_wake, on_error
        self.blocks = queue.Queue(maxsize=5)
        self.thread, self.again = None, threading.Event()

    def ajouter(self, bloc):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, daemon=True, name="eveil")
            self.thread.start()
        try:
            self.blocks.put_nowait(bloc)
        except queue.Full:              # PC trop chargé : on saute
            pass

    def vider(self):
        self.again.set()

    def fermer(self):
        if self.thread is not None:
            self.again.set()
            while True:
                try:
                    self.blocks.put_nowait(None)
                    break
                except queue.Full:
                    try:
                        self.blocks.get_nowait()
                    except queue.Empty:
                        pass
            self.thread = None

    def _run(self):
        try:
            models = Modeles(folder())
        except Exception as e:           # paquet abîmé, processeur non pris en charge
            self.on_error(f"Réveil vocal impossible : {e}")
            return
        while (bloc := self.blocks.get()) is not None:
            if self.again.is_set():
                self.again.clear()
                models.vider()
            if wakes(*models.ecouter(bloc)):
                models.vider()
                self.on_wake()


class Modeles:
    def __init__(self, path):
        import numpy
        import onnxruntime
        self.np = numpy
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.mel, self.emb, self.mot, self.mot_fr = (
            onnxruntime.InferenceSession(str(path / f"{n}.onnx"), options, providers=["CPUExecutionProvider"])
            for n in NAMES)
        self.vider()

    def vider(self):
        np = self.np
        self.brut = np.zeros(1760, np.float32)            # bloc + 3 trames de recouvrement
        self.trames = np.ones((76, 32), np.float32)
        self.empreintes = np.zeros((0, 96), np.float32)

    @staticmethod
    def _call(model, data):
        return model.run(None, {model.get_inputs()[0].name: data})[0]

    def ecouter(self, bloc):
        """(note du modèle d'origine, note du modèle français) après ce bloc de 80 ms."""
        np = self.np
        pcm = np.frombuffer(bloc, "<i2").astype(np.float32)          # échelle int16, comme à l'entraînement
        self.brut = np.concatenate([self.brut[len(pcm):], pcm])
        mel = self._call(self.mel, self.brut[None]).reshape(-1, 32) / 10 + 2
        self.trames = np.concatenate([self.trames, mel])[-76:].astype(np.float32)
        e = self._call(self.emb, self.trames.reshape(1, 76, 32, 1)).reshape(1, 96)
        self.empreintes = np.concatenate([self.empreintes, e])[-16:]
        if len(self.empreintes) < 16:
            return 0.0, 0.0
        window = self.empreintes[None].astype(np.float32)
        origine = float(self._call(self.mot, window).ravel()[0])
        if not DOUTE <= origine < SUR:                              # l'autre avis est inutile
            return origine, 0.0
        return origine, float(self._call(self.mot_fr, window).ravel()[0])
