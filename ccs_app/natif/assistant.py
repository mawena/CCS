"""Jarvis dans l'application : la même conversation que sa page (app.js), sans navigateur.

Le micro n'est ouvert qu'à la demande ; en veille, rien ne sort de ce PC avant « Hey Jarvis »."""

import base64
import json
import re
import time
from datetime import datetime

from PyQt6.QtCore import QObject, Qt, QTimer, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtQml import QJSValue

from . import audio, eveil
from .conge import conge
from .direct import Direct
from .discussion import Modele, dumps, message
from .voix import Radio

AGE_MAX = 9 * 60                       # s : le serveur accorde 10 minutes pour ouvrir un jeton
HANDLE_MAX = 3600
CONFIRM_MS = 90_000
EARLY_MAX = 100                        # 8 s de voix gardées pendant la connexion
IMAGE_SIDE = 1280
ICI = re.compile(r"(ici|cette session|la session|session courante)", re.I)
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
TEXTES = {
    "arret": ("À l'arrêt", "Clique sur le cercle pour parler."),
    "veille": ("En veille : dis « Hey Jarvis »", "Rien n'est envoyé avant « Hey Jarvis »."),
    "connexion": ("Connexion…", "Tu peux déjà parler."),
    "ecoute": ("Je t'écoute", "Clique sur le cercle pour me mettre en veille."),
    "parle": ("Jarvis parle", "Parle pour l'interrompre."),
    "action": ("J'agis…", "Un instant."),
    "erreur": ("Erreur", "Clique sur le cercle pour réessayer."),
}


def situation(ctx):
    if not ctx:
        return []

    def said(s):
        return re.sub(r"[«»\s]+", " ", str(s or "")).strip()[:80]
    return [{"text": f"L'utilisateur te parle depuis le chat de la session Claude « {said(ctx.get('nom'))} » "
             f"(projet « {said(ctx.get('projet'))} »). "
             "« Ici », « il », « lui », « Claude », « cette session » : c'est elle. Pour elle, donne session = ici dans "
             "les outils (lire_session, ecrire_session, repondre_session, suivre_session, interrompre_session, "
             "lire_sous_agent). « Dis-lui de… », ou une demande de code ou de travail sur ce projet : ecrire_session "
             "avec session = ici, plutôt que lancer_claude. Lis la session avant d'en parler."}]


def now_text(now=None):
    now = now or datetime.now().astimezone()
    return f"{JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]} {now.year} à {now:%H:%M} ({now:%Z}, UTC{now:%z})"


def setup_now(setup, thread, ctx):
    """Consigne du serveur, complétée du fil récent, du chat d'où l'on parle et de l'heure de ce PC."""
    parts = [*setup["systemInstruction"]["parts"], *([{"text": thread}] if thread else []), *situation(ctx),
             {"text": f"Date et heure : {now_text()}."}]
    return {**setup, "systemInstruction": {"parts": parts}}


def audio_message(bloc):
    return {"realtimeInput": {"audio": {"data": base64.b64encode(bloc).decode("ascii"),
                                        "mimeType": "audio/pcm;rate=16000"}}}


class Assistant(QObject):
    """`jarvis` en QML."""

    change = pyqtSignal()                # état, réveil, contexte, radio
    niveauChange = pyqtSignal()
    listes = pyqtSignal()                # cartes et confirmations
    dictee = pyqtSignal(str)             # morceau de texte dicté
    dicteeFinie = pyqtSignal(str)        # raison, ou ""
    annonceRecue = pyqtSignal(str, str)  # titre, texte : pour une notification du bureau
    _tick = 200

    def __init__(self, pont, direct=Direct, micro=None, sortie=None):
        super().__init__(pont)
        self.pont, self.direct = pont, direct
        self.garde = audio.Garde()
        self.micro = micro or audio.Micro(self)
        self.sortie = sortie or audio.HautParleur(self.garde, self)
        self.micro.bloc.connect(self._bloc)
        self.micro.perdu.connect(self._lost)
        self.radio_ = Radio(self)
        self.radio_.change.connect(self.change)
        self.oreille = eveil.Eveil(lambda: pont._run.emit(self._wake, ()),
                                   lambda text: pont._run.emit(self._deaf, (text,)))
        self.fil_items, self.model = [], Modele(lambda: self.fil_items, self)
        self.cards, self.asks = [], []
        self.lien, self.generation, self.en_cours = None, 0, False
        self.early, self.active_at, self.silence, self.actions = [], 0.0, 25.0, 0
        self.level, self._etat, self._detail = 0.0, "arret", ""
        self.handle, self.handle_at, self.voice = None, 0.0, None
        self.bubbles, self.said, self.tour = {}, "", {"moi": "", "jarvis": ""}
        self.annonce, self.to_say, self.adieu = None, [], 0.0
        self.eveil_on = self.eveil_once = False   # case cochée ; seulement jusqu'à la fermeture du panneau
        self.ahead = None                         # (heure, réponse ou None, attentes) : jeton préparé en veille
        self.ctx, self.dict = None, None
        self.timer = QTimer(self, interval=self._tick)
        self.timer.timeout.connect(self._beat)
        self.meter = QTimer(self, interval=50)
        self.meter.timeout.connect(self._meter)
        pont.evenementDe.connect(self._event)

    # ---- ce que QML lit ------------------------------------------------------------------------
    etat = pyqtProperty(str, lambda s: s._etat, notify=change)
    texte = pyqtProperty(str, lambda s: s._detail or TEXTES[s._etat][0], notify=change)
    aide = pyqtProperty(str, lambda s: TEXTES[s._etat][1], notify=change)
    actif = pyqtProperty(bool, lambda s: s.en_cours, notify=change)
    reveil = pyqtProperty(bool, lambda s: s.eveil_on, notify=change)
    micOuvert = pyqtProperty(bool, lambda s: s.micro.ouvert, notify=change)
    niveau = pyqtProperty(float, lambda s: s.sortie.niveau() if s.sortie.parle else s.level, notify=niveauChange)
    fil = pyqtProperty(QObject, lambda s: s.model, constant=True)
    cartes = pyqtProperty(str, lambda s: dumps(s.cards), notify=listes)
    confirmations = pyqtProperty(str, lambda s: dumps(s.asks), notify=listes)
    sujet = pyqtProperty(str, lambda s: dumps(s.ctx or {}), notify=change)
    dicte = pyqtProperty(bool, lambda s: s.dict is not None, notify=change)
    radio = pyqtProperty(str, lambda s: dumps({"titre": s.radio_.title, "etat": s.radio_.state,
                                               "joue": s.radio_.joue}), notify=change)

    @pyqtSlot(result=str)
    def reveilImpossible(self):
        return eveil.missing()

    # ---- serveur ---------------------------------------------------------------------------------
    def api(self, path, body=None, callback=None):
        """`callback(réponse, erreur)` ; Jarvis tourne sur le serveur, quelle que soit la machine pilotée."""
        def done(r, err):
            if callback:
                callback(r or {}, message(err) if err is not None else "")
        self.pont.ask_on(self.pont._link(""), "jarvis.live", done, chemin=path, corps=body or {})

    @pyqtSlot(str, str, QJSValue)
    def demander(self, path, body, callback):
        """Boutons des panneaux : rappel (réponse JSON, erreur)."""
        callback = QJSValue(callback)
        self.api(path, json.loads(body or "{}"),
                 lambda r, err: callback.isCallable() and self.pont._reply(callback, dumps(r), err))

    def _prepare(self):
        """En veille, un jeton prêt d'avance : la connexion part aussitôt après « Hey Jarvis »."""
        if self.en_cours or not self.eveil_on or not self.micro.ouvert or self.dict is not None:
            return
        if self.ahead and time.monotonic() - self.ahead["at"] < AGE_MAX:
            return
        self.ahead = ahead = {"at": time.monotonic(), "r": None, "wait": []}

        def got(r, err):
            if err and self.ahead is ahead:
                self.ahead = None
                QTimer.singleShot(15000, self._prepare)
            ahead["r"], ahead["done"] = (r, err), True
            for callback in ahead["wait"]:
                callback(r, err)
        self.api("session", callback=got)

    def _session(self, callback):
        ahead, self.ahead = self.ahead, None

        def got(r, err):
            self.api("session", callback=callback) if err else callback(r, "")
        if not ahead or time.monotonic() - ahead["at"] >= AGE_MAX:
            self.api("session", callback=callback)
        elif ahead.get("done"):
            got(*ahead["r"])
        else:
            ahead["wait"].append(got)

    # ---- états ----------------------------------------------------------------------------------
    def _show(self, etat, detail=""):
        self._etat, self._detail = etat, detail
        self.radio_.baisser(self.en_cours)
        busy = self.en_cours or self.micro.ouvert or self.sortie.parle
        self.timer.start() if busy or self.to_say else self.timer.stop()
        self.meter.start() if busy else self.meter.stop()
        self.change.emit()

    def _rest(self):
        self._show("veille" if self.eveil_on and self.micro.ouvert else "arret")
        self._prepare()

    def _meter(self):
        self.niveauChange.emit()

    # ---- micro ------------------------------------------------------------------------------------
    def _bloc(self, bloc):
        self.level = min(1.0, audio.level(audio.samples(bloc)) / 6000)
        if self.dict is not None:
            self._send(self.dict, bloc)
            return
        if not self.en_cours or self.annonce or self.adieu:
            if self.eveil_on:
                self.oreille.ajouter(bloc)
            return
        for part in self.garde.filtrer(bloc, time.monotonic()):
            if self.lien:
                self.lien.envoyer(audio_message(part))
            elif len(self.early) < EARLY_MAX:
                self.early.append(part)

    @staticmethod
    def _send(d, bloc):
        if d["lien"]:
            d["lien"].envoyer(audio_message(bloc))
        elif len(d["early"]) < EARLY_MAX:
            d["early"].append(bloc)

    def _wake(self):
        if not self.eveil_on or self.dict is not None or (self.en_cours and not (self.annonce or self.adieu)):
            return
        if self.annonce or self.adieu:
            self.terminer()
        try:
            self.sortie.preparer()
            self.sortie.bip()
        except OSError:
            pass
        self.demarrer()

    def _deaf(self, text):
        self.eveil_on = self.eveil_once = False
        if not self.en_cours:
            self.micro.fermer()
            self._show("erreur", text)

    def _lost(self):
        if self.dict is not None:
            self.dicter(False)
            self.dicteeFinie.emit("Micro perdu.")
        if self.en_cours and not self.annonce:
            self.terminer()
        self._retake()

    def _retake(self):
        if self.en_cours or not self.eveil_on or self.micro.ouvert:
            return
        try:
            self.micro.ouvrir()
            self.oreille.vider()
            self._rest()
        except OSError:
            self._show("erreur", "Micro perdu : nouvel essai…")
            QTimer.singleShot(5000, self._retake)

    # ---- conversation --------------------------------------------------------------------------
    def demarrer(self, annonce=None):
        if self.en_cours:
            return
        if self.dict is not None:
            self.dicter(False)
            self.dicteeFinie.emit("")
        self.en_cours, self.annonce = True, annonce
        self.generation += 1
        self.early, self.bubbles = [], {}
        self._show("connexion")
        try:
            self.sortie.preparer()
            if not annonce:                       # une annonce n'a besoin que du haut-parleur
                self.micro.ouvrir()
        except OSError as e:
            self._failed(self.generation, f"Son impossible : {e}")
            return
        fresh = self.handle if self.handle and time.monotonic() - self.handle_at < HANDLE_MAX else None
        self._try(self.generation, [fresh, None] if fresh else [None], "")

    def _failed(self, g, error):
        if g == self.generation:
            self.terminer()
            self._show("erreur", error or "Jarvis est injoignable.")

    def _try(self, g, handles, error):
        if g != self.generation:
            return
        if not handles:
            self._failed(g, error)
            return
        handle, rest, got = handles[0], handles[1:], {}

        def both():
            if g != self.generation or len(got) < 2:
                return
            s, err = got["session"]
            if err:
                self._failed(g, err)
                return
            if handle and self.voice is not None and s.get("voix") != self.voice:
                self._try(g, rest, error)         # voix changée : une reprise garderait l'ancienne
                return
            self.voice, self.silence = s.get("voix"), float(s.get("silence_s") or 25)
            self._open(g, s, got["contexte"][0].get("texte") or "", handle, list(s["modeles"]), rest)

        def take(key):
            def done(r, err):
                got[key] = (r, err)
                both()
            return done
        self._session(take("session"))
        self.api("contexte", callback=take("contexte"))

    def _open(self, g, s, thread, handle, models, rest):
        def told(what, value):
            self.pont._run.emit(self._told, (g, link, what, value, again))

        def again(error):
            """Modèle de secours : un jeton ne sert qu'à une connexion, il en faut un autre."""
            if len(models) < 2:
                self._try(g, rest, error)
                return
            self.api("session", callback=lambda r, err: g == self.generation and (
                self._failed(g, err) if err else self._open(g, r, thread, handle, models[1:], rest)))
        link = self.direct(s["jeton"], models[0], setup_now(s["setup"], thread, self.ctx), handle, told)
        self.opening = link

    def _told(self, g, link, what, value, again):
        if g != self.generation:
            link.fermer()
        elif what == "refus":
            again(value)
        elif what == "pret":
            self.lien = link
            for bloc in self.early:
                link.envoyer(audio_message(bloc))
            self.early, self.active_at = [], time.monotonic()
            self._show("parle" if self.annonce else "ecoute")
            if self.annonce:
                link.envoyer({"realtimeInput": {"text": f"[ANNONCE] {self.annonce['titre']}. {self.annonce['texte']}"}})
            for waiting in self.after:
                waiting()
            self.after = []
        elif what == "message":
            self._message(value)
        elif what == "fin":
            self.terminer()
            if value not in (1000, 1001):
                self._line("note", f"Conversation coupée ({value}). Elle reprendra où elle en était.")

    opening, after = None, []

    def terminer(self):
        self._keep_turn()
        self.generation += 1
        for link in {self.lien, self.opening} - {None}:
            link.fermer()
        self.lien = self.opening = self.annonce = None
        self.en_cours, self.adieu, self.said, self.actions = False, 0.0, "", 0
        self.early, self.after = [], []
        self.sortie.couper()
        self.garde.vider()
        self.oreille.vider()
        if not self.eveil_on and self.dict is None:
            self.micro.fermer()
            self.level = 0.0
        self._rest()

    def _watch(self):
        """Fin d'une conversation : le micro reste ouvert pour le seul « Hey Jarvis »."""
        if not self.eveil_on and self.micro.ouvert and not eveil.missing():
            self.eveil_on = self.eveil_once = True

    def _farewell(self):
        if not self.adieu and not self.annonce:
            self.adieu = time.monotonic()
            self._watch()

    def _beat(self):
        now = time.monotonic()
        if not self.lien:
            if self.to_say and not self.en_cours and self.dict is None:
                self._say_next()
            self._prepare()
            return
        if self.sortie.parle or self.actions:
            self.active_at = now
        quiet = now - self.active_at > self.silence
        if self.annonce:
            if (self.annonce.get("dite") and not self.sortie.parle) or quiet:
                self.terminer()
            return
        if self.adieu and not self.sortie.parle and now - self.adieu > 5:
            self.terminer()
            return
        wanted = "action" if self.actions else "parle" if self.sortie.parle else "ecoute"
        if wanted != self._etat:
            self._show(wanted)
        if quiet:
            self._watch()
            self.terminer()

    # ---- messages de Gemini ----------------------------------------------------------------------
    def _message(self, m):
        c = m.get("serverContent")
        if c:
            heard = (c.get("inputTranscription") or {}).get("text")
            spoken = (c.get("outputTranscription") or {}).get("text")
            if heard:
                self.said += heard
                self._write("moi", heard)
                self.active_at = time.monotonic()
            if c.get("modelTurn") or c.get("outputTranscription") or c.get("turnComplete"):
                if self.said and conge(self.said):
                    self._farewell()
                self.said = ""
            if spoken:
                self._write("jarvis", spoken)
            for part in (c.get("modelTurn") or {}).get("parts") or []:
                if part.get("inlineData"):
                    self.sortie.jouer(base64.b64decode(part["inlineData"]["data"]))
                    self.active_at = time.monotonic()
            if c.get("interrupted"):
                self.sortie.couper()
            if c.get("turnComplete") or c.get("interrupted"):
                self.bubbles = {}
                self._keep_turn()
            if c.get("turnComplete"):
                if self.annonce:
                    self.annonce["dite"] = True
                if self.adieu:
                    self.adieu = 1e-9                 # sa phrase est finie
        for call in (m.get("toolCall") or {}).get("functionCalls") or []:
            self._act(call)
        resume = m.get("sessionResumptionUpdate") or {}
        if resume.get("resumable"):
            self.handle, self.handle_at = resume.get("newHandle"), time.monotonic()
        if "goAway" in m:
            self.terminer()
            self.demarrer()

    def _keep_turn(self):
        tour, self.tour = self.tour, {"moi": "", "jarvis": ""}
        if tour["moi"].strip() or tour["jarvis"].strip():
            self.api("echange", tour)

    def _act(self, call):
        name, args, g, link = call.get("name"), call.get("args") or {}, self.generation, self.lien

        def answer(response):
            link.envoyer({"toolResponse": {"functionResponses": [{"id": call.get("id"), "name": name,
                                                                  "response": response}]}})
        if name == "mettre_en_veille" and not self.annonce:
            self._farewell()
            answer({"fait": True})
            return
        if self.annonce:
            answer({"erreur": "Aucune action pendant une annonce."})
            return
        if self.ctx and ICI.fullmatch(str(args.get("session") or "")):
            args = {**args, "session": self.ctx["id"], **({"machine": self.ctx["machine"]} if self.ctx.get("machine") else {})}
        self.actions += 1

        def done(r, err):
            if err:
                r = {"reponse": {"erreur": err}}
            for card in reversed(r.get("cartes") or ([r["carte"]] if r.get("carte") else [])):
                self._card(card)
            if r.get("media"):
                self.radio_.jouer(r["media"])
            if name in ("memoriser", "oublier", "changer_voix"):
                self.ahead = None
            if r.get("confirmation"):
                self._ask(r["confirmation"])
            if g == self.generation:
                self.actions -= 1
                self.active_at = time.monotonic()
                answer(r.get("reponse"))
        local = self.radio_.obeir(name, args)
        done(local, "") if local else self.api("outil", {"nom": name, "args": args}, done)

    # ---- fil, cartes, confirmations --------------------------------------------------------------
    def _line(self, genre, text, image=""):
        self.fil_items.append({"genre": genre, "texte": text, "image": image})
        self.model.apply("insert", len(self.fil_items) - 1)
        return self.fil_items[-1]

    def _write(self, who, text):
        self.tour[who] += text
        item = self.bubbles.get(who)
        if item is None:
            self.bubbles[who] = self._line(who, text.lstrip())
            return
        item["texte"] += text
        self.model.apply("change", next(i for i, x in enumerate(self.fil_items) if x is item))

    def _card(self, card):
        link = str(card.get("lien") or "")
        self.cards.insert(0, {"titre": str(card.get("titre") or ""), "texte": str(card.get("texte") or ""),
                              "lien": link if link.startswith("https://") else ""})
        del self.cards[60:]
        self.listes.emit()

    def _ask(self, ask):
        """Action à confirmer à l'écran : jamais acceptée à la voix."""
        self.asks.append({"id": ask["id"], "question": ask["question"]})
        self.listes.emit()
        QTimer.singleShot(CONFIRM_MS, lambda: self._asked(ask["id"]))

    def _asked(self, ident):
        self.asks = [a for a in self.asks if a["id"] != ident]
        self.listes.emit()

    @pyqtSlot(str, bool)
    def confirmer(self, ident, ok):
        if all(a["id"] != ident for a in self.asks):
            return
        self._asked(ident)

        def done(r, err):
            self._line("note", err or r.get("message") or "")
            if r.get("confirmation"):
                self._ask(r["confirmation"])
        self.api("confirmer", {"id": ident, "accepte": ok}, done)

    # ---- gestes -----------------------------------------------------------------------------------
    @pyqtSlot()
    def basculer(self):
        """Le cercle."""
        if self.annonce:                          # répondre à ce qu'il vient de dire
            self.terminer()
            self.demarrer()
        elif self.en_cours:
            self._watch()
            self.terminer()
        else:
            self.demarrer()

    @pyqtSlot(bool)
    def ecouter(self, on):
        """Case « Écouter Hey Jarvis »."""
        self.eveil_once = False
        self.pont.garder("jarvisReveil", "1" if on else "")
        why = eveil.missing() if on else ""
        self.eveil_on = on and not why
        if why:
            self._show(self._etat if self.en_cours else "erreur", "" if self.en_cours else why)
            return
        if on:
            try:
                self.micro.ouvrir()
                self.oreille.vider()
            except OSError as e:
                self.eveil_on = False
                self._show("erreur", f"Écoute impossible : {e}")
                return
        elif not self.en_cours and self.dict is None:
            self.micro.fermer()
        self.change.emit() if self.en_cours else self._rest()

    @pyqtSlot()
    def reprendreReveil(self):
        """Au lancement : la case était cochée."""
        if self.pont.pref("jarvisReveil", "") == "1" and not eveil.missing():
            self.ecouter(True)

    def _with_link(self, then):
        """`then()` une fois la conversation ouverte."""
        if self.annonce:
            self.terminer()
        if self.lien:
            then()
            return
        if not self.en_cours:
            self.demarrer()
        if self.en_cours:
            self.after = [*self.after, then]

    @pyqtSlot(str)
    def ecrire(self, text):
        text = text.strip()
        if not text:
            return

        def go():
            self._line("moi", text)
            self.tour["moi"] += text
            self.bubbles, self.active_at = {}, time.monotonic()
            self.lien.envoyer({"realtimeInput": {"text": text}})
        self._with_link(go)

    @pyqtSlot(str)
    def montrer(self, url):
        """Une image choisie sur ce PC, réduite ici, envoyée à Gemini sur ce geste."""
        from PyQt6.QtCore import QBuffer, QIODevice
        from PyQt6.QtGui import QImage
        img = QImage(QUrl(url).toLocalFile() if url.startswith("file:") else url)
        if img.isNull():
            self._line("note", "Image illisible.")
            return
        if max(img.width(), img.height()) > IMAGE_SIDE:
            img = img.scaled(IMAGE_SIDE, IMAGE_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.convertToFormat(QImage.Format.Format_RGB32).save(buf, "JPEG", 80)
        data = bytes(buf.data())

        def go():
            self._line("moi", "", self.pont.medias.image(data))
            self.bubbles, self.active_at, g = {}, time.monotonic(), self.generation
            self.lien.envoyer({"realtimeInput": {"video": {"data": base64.b64encode(data).decode("ascii"),
                                                           "mimeType": "image/jpeg"}}})
            # Gemini ne garantit aucun ordre entre image et texte : sans cette pause, il répond avant de l'avoir vue
            QTimer.singleShot(1000, lambda: g == self.generation and self.lien and self.lien.envoyer(
                {"realtimeInput": {"text": "Voici une image. Dis en une phrase ce que tu vois, puis attends ma question."}}))
        # avant l'envoi : le serveur se méfie de ce qui y est écrit
        self.api("image", callback=lambda _r, err: self._line("note", err) if err else self._with_link(go))

    @pyqtSlot()
    def montrerEcran(self):
        """Capture choisie dans la fenêtre du système (portail XDG), puis montrée comme une photo."""
        from .capture import Capture
        self.capture = Capture(self.montrer, lambda text: self._line("note", text), self)
        self.capture.demander()

    @pyqtSlot(str, bool)
    def contexte(self, ctx, speak):
        """Chat d'où l'on parle ({id, nom, projet, machine} ou {}) ; `speak` : écouter tout de suite."""
        ctx = json.loads(ctx or "{}") or None
        if (ctx or {}).get("id") != (self.ctx or {}).get("id"):
            self.handle = None                    # autre sujet : rien à reprendre
            if self.en_cours and not self.annonce:
                self.terminer()
        self.ctx = ctx
        self.change.emit()
        if speak:
            if self.annonce:
                self.terminer()
            self.demarrer()

    @pyqtSlot()
    def taire(self):
        """Panneau du chat fermé."""
        if self.annonce:
            return
        if self.eveil_once:
            self.eveil_on = self.eveil_once = False
        if self.en_cours:
            self.terminer()
        elif not self.eveil_on and self.dict is None:
            self.micro.fermer()
            self._rest()

    @pyqtSlot()
    def radioBasculer(self):
        self.radio_.basculer()

    @pyqtSlot()
    def radioArreter(self):
        self.radio_.arreter()

    # ---- annonces ---------------------------------------------------------------------------------
    def _event(self, machine, name, data):
        if name != "jarvis.annonce" or machine != "":
            return
        a = json.loads(data)
        self._card({"titre": a.get("titre"), "texte": str(a.get("texte") or "")[:600]})
        self.annonceRecue.emit(str(a.get("titre") or "Jarvis"), str(a.get("texte") or "")[:300])
        if self.pont.pref("jarvisAnnonces", "1") == "1":
            self.to_say.append(a)
            self._say_next()

    def _say_next(self):
        """Dite par un seul appareil : le premier qui la prend."""
        if self.en_cours or self.dict is not None or not self.to_say:
            self.timer.start()
            return
        a = self.to_say.pop(0)

        def taken(r, err):
            if not err and r.get("parle"):
                if self.en_cours or self.dict is not None:
                    return                        # la carte suffit
                try:
                    self.sortie.preparer()
                    self.sortie.bip()
                except OSError:
                    return
                self.demarrer(a)
        self.api("prendre", {"id": a.get("id")}, taken)

    # ---- dictée -----------------------------------------------------------------------------------
    @pyqtSlot(bool)
    def dicter(self, on):
        """Dictée dans un champ : seule la transcription de Gemini est gardée, sa voix est ignorée."""
        old, self.dict = self.dict, None
        if old and old["lien"]:
            old["lien"].fermer()
        if not on:
            if old and not self.en_cours:
                if not self.eveil_on:
                    self.micro.fermer()
                self._rest()
            return
        if self.en_cours:
            self.terminer()
        d = self.dict = {"lien": None, "early": []}
        try:
            self.micro.ouvrir()
        except OSError as e:
            self._dictation_end(d, f"Micro indisponible : {e}")
            return
        self.change.emit()

        def open_(r, err):
            if d is not self.dict:
                return
            if err:
                self._dictation_end(d, err)
                return
            setup = {k: v for k, v in r["setup"].items() if k in ("generationConfig", "responseModalities")}
            setup.update(inputAudioTranscription={}, systemInstruction={"parts": [{
                "text": "Tu es une dictée. Écoute en français et ne réponds jamais : reste silencieux."}]})
            link = self.direct(r["jeton"], r["modeles"][0], setup, None,
                               lambda what, value: self.pont._run.emit(self._dictated, (d, link, what, value)))
        self._session(open_)

    def _dictated(self, d, link, what, value):
        if d is not self.dict:
            link.fermer()
        elif what == "pret":
            d["lien"] = link
            for bloc in d["early"]:
                link.envoyer(audio_message(bloc))
            d["early"] = []
        elif what == "message":
            text = ((value.get("serverContent") or {}).get("inputTranscription") or {}).get("text")
            if text:
                self.dictee.emit(text)
        else:
            self._dictation_end(d, value if what == "refus" else "")

    def _dictation_end(self, d, error):
        if d is self.dict:
            self.dicter(False)
            self.dicteeFinie.emit(error)

    def stop(self):
        self.dicter(False)
        self.eveil_on = False
        self.terminer()
        self.micro.fermer()
        self.sortie.fermer()
        self.oreille.fermer()
        self.radio_.arreter()
