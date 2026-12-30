"""Liaison entre l'interface QML et le pont CCS : appels, événements, chats ouverts."""

import json
import os
import sys
import time
import uuid

from PyQt6.QtCore import (QAbstractListModel, QByteArray, QModelIndex, QObject, QSettings, Qt, QTimer, QVariant,
                          pyqtProperty, pyqtSignal, pyqtSlot)
from PyQt6.QtQml import QJSValue

from .. import __version__
from ..remote import client, servers
from . import fil, liens

HISTORY = 200
IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp")
MAX_IMAGE = 5 * 1024 * 1024
FLUSH_MS = 90             # le texte qui arrive est redessiné au plus ~11 fois par seconde


def dumps(value):
    return json.dumps(value, ensure_ascii=False, default=str)


class Modele(QAbstractListModel):
    """Le fil, du plus récent au plus ancien : la liste QML part du bas et y reste collée."""

    ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items, self.n = items, 0

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.n

    def data(self, index, role=ROLE):
        i = self.n - 1 - index.row()
        return dumps(self.items()[i]) if role == self.ROLE and 0 <= i < self.n else QVariant()

    def roleNames(self):
        return {self.ROLE: QByteArray(b"brut")}

    def apply(self, op, i):
        if op == "insert":
            row = self.n - i
            self.beginInsertRows(QModelIndex(), row, row)
            self.n += 1
            self.endInsertRows()
        elif op == "remove":
            row = self.n - 1 - i
            self.beginRemoveRows(QModelIndex(), row, row)
            self.n -= 1
            self.endRemoveRows()
        elif op == "change":
            at = self.index(self.n - 1 - i)
            self.dataChanged.emit(at, at, [self.ROLE])
        else:
            self.beginResetModel()
            self.n = len(self.items())
            self.endResetModel()


class Discussion(QObject):
    change = pyqtSignal()
    erreur = pyqtSignal(str)

    def __init__(self, pont, chat_id, cwd, title="", path=None, session_id=None, options=None):
        super().__init__(pont)
        self.pont, self._id, self._cwd, self._title = pont, chat_id, cwd, title
        self.path, self.loaded, self.gone, self.followed = path, False, False, False
        self._dirty = False
        self.model = Modele(lambda: self.fil.items if hasattr(self, "fil") else [], self)
        self.fil = fil.Fil(self.model.apply)
        self.fil.session_id = session_id
        self.fil.options.update({k: v for k, v in (options or {}).items() if v is not None})
        self.timer = QTimer(self, interval=FLUSH_MS, singleShot=True)
        self.timer.timeout.connect(self._flush)

    def _flush(self):
        self.fil.flush()

    def _soon(self):
        if not self.timer.isActive():
            self.timer.start()

    # ---- lu par QML -----------------------------------------------------------------------
    chatId = pyqtProperty(str, lambda s: s._id, notify=change)
    cwd = pyqtProperty(str, lambda s: s._cwd, notify=change)
    sessionId = pyqtProperty(str, lambda s: s.fil.session_id or "", notify=change)
    etat = pyqtProperty(str, lambda s: "stopped" if s.gone else s.fil.state, notify=change)
    etatTexte = pyqtProperty(str, lambda s: "Arrêté" if s.gone else fil.status(s.fil.state), notify=change)
    messages = pyqtProperty(QObject, lambda s: s.model, constant=True)
    options = pyqtProperty(str, lambda s: dumps(s.fil.options), notify=change)
    modeles = pyqtProperty(str, lambda s: dumps(s.fil.models), notify=change)
    taches = pyqtProperty(str, lambda s: dumps(s.fil.todos), notify=change)
    contexte = pyqtProperty(str, lambda s: dumps(s.fil.context), notify=change)

    @pyqtProperty(str, notify=change)
    def titre(self):
        return self._title or os.path.basename(self._cwd.rstrip("/")) or self._cwd

    # ---- pont -----------------------------------------------------------------------------
    def attach(self, again=False):
        def got(r, err):
            if err is not None:
                if getattr(err, "code", "") == "introuvable":
                    self.gone = True
                    self._history(None)
                    self.change.emit()
                elif getattr(err, "code", "") != "interne":
                    self.erreur.emit(message(err))
                return
            other = r.get("session_id") and self.fil.session_id and r["session_id"] != self.fil.session_id
            if again and ((r.get("seq") or 0) < self.fil.seq or other):   # pont relancé : on repart de zéro
                options = dict(self.fil.options)
                self.fil.clear()
                self.fil.options, self.loaded = options, False
                self.attach()
                return
            self.gone = False
            self.path = r.get("path") or self.path
            self.fil.session_id = r.get("session_id") or self.fil.session_id
            self.fil.options.update({k: v for k, v in (r.get("options") or {}).items()})
            for item in r.get("events") or []:
                self.fil.receive(item)
            self.fil.flush()
            self.fil.state = r.get("state") or self.fil.state
            self._history(r.get("history_before"))
            self.change.emit()
        self.pont.ask("chat.attach", got, chat_id=self._id, since=self.fil.seq)

    def _history(self, before):
        if self.loaded or not self.path:
            return
        self.loaded = True
        extra = {"before": before} if isinstance(before, (int, float)) else {}
        self.pont.ask("conversations.messages",
                      lambda r, err: err is None and self.fil.history(r.get("messages") or []),
                      path=self.path, limit=HISTORY, **extra)

    def receive(self, item):
        kind = self.fil.receive(item)
        if kind == "TextDelta":
            self._soon()
        elif kind:
            self.change.emit()

    @pyqtSlot(str, str)
    def envoyer(self, text, images="[]"):
        text, pictures = text.strip(), json.loads(images or "[]")
        if not text and not pictures:
            return
        nonce, uid = uuid.uuid4().hex, str(uuid.uuid4())
        self.fil.own.add(nonce)
        bubble = self.fil.user(text, time.time(), len(pictures), uid)

        def done(r, err):
            if err is not None or not r.get("ok", True):
                self.fil.own.discard(nonce)
                bubble["echec"] = True
                self.fil._changed(bubble)
                self.erreur.emit("Message non envoyé" + (f" : {message(err)}" if err is not None else "."))
        self.pont.ask("chat.send", done, chat_id=self._id, text=text, shown=text, images=pictures,
                      nonce=nonce, uuid=uid)

    def _tell(self, method, **params):
        self.pont.ask(method, lambda _r, err: err is not None and self.erreur.emit(message(err)),
                      chat_id=self._id, **params)

    @pyqtSlot(str, str, str)
    def repondre(self, request_id, decision, reason=""):
        self._tell("chat.answer", request_id=request_id, decision=decision, message=reason)

    @pyqtSlot(str, str)
    def repondreQuestions(self, request_id, answers):
        self._tell("chat.questions", request_id=request_id, answers=json.loads(answers))

    @pyqtSlot()
    def arreter(self):
        self._tell("chat.interrupt")

    @pyqtSlot(str, str)
    def regler(self, key, value):
        self.fil.options[key] = value or None
        self._tell("chat.options", options=self.fil.options)
        self.change.emit()

    def rename(self, title):
        self._title = title or self._title
        self.change.emit()


def message(err):
    return getattr(err, "message", "") or str(err) or "Erreur."


class Pont(QObject):
    evenement = pyqtSignal(str, str)      # nom, données JSON
    etatChange = pyqtSignal()
    sourceChange = pyqtSignal()
    chatsChange = pyqtSignal()
    ouvert = pyqtSignal(QObject)          # chat à montrer
    toast = pyqtSignal(str, str)          # texte, niveau
    _run = pyqtSignal(object, object)     # d'un fil quelconque vers celui de l'interface

    def __init__(self, parent=None, transport=liens.transport, settings=None):
        super().__init__(parent)
        self._run.connect(lambda fn, args: fn(*args), Qt.ConnectionType.QueuedConnection)
        self.prefs = settings or QSettings("ccs", "natif")
        self.make = transport
        self.client, self._state = None, "connexion"
        self._source = liens.default_source(self.prefs.value("source", "", str))
        self._machine, self._machine_name = "", ""
        self.chats, self.shown = {}, None

    # ---- connexion --------------------------------------------------------------------------
    @pyqtSlot()
    def demarrer(self):
        self._open()

    def _open(self):
        old, self.client = self.client, None
        if old is not None:
            old.on_event = old.on_state = None
            old.stop()
        for chat in self.chats.values():
            chat.deleteLater()
        self.chats, self.shown = {}, None
        self._state = "connexion"
        try:
            transport = self.make(self._source, self._machine)
        except LookupError as e:
            self._state = "refuse"
            self.toast.emit(str(e), "error")
            self.etatChange.emit()
            return
        mine = client.SyncBridgeClient(transport, lambda fn, *args: self._run.emit(fn, args))
        mine.on_event = lambda name, data: mine is self.client and self._event(name, data)
        mine.on_state = lambda state: mine is self.client and self._changed(state)
        self.client = mine
        mine.start()
        self.chatsChange.emit()
        self.sourceChange.emit()
        self.etatChange.emit()

    def _changed(self, state):
        back = state in ("online", "reconnected")
        self._state = "pret" if back else "refuse" if state == "auth" else "coupe"
        self.etatChange.emit()
        if back:
            self.synchroniser()
            if state == "reconnected":
                for chat in self.chats.values():
                    if chat.followed:
                        chat.attach(again=True)
                self.evenement.emit("reconnected", "{}")

    def _event(self, name, data):
        if name == "chat.event":
            chat = self.chats.get(data.get("chat_id"))
            if chat is not None:
                chat.receive(data)
        self.evenement.emit(name, dumps(data))

    etat = pyqtProperty(str, lambda s: s._state, notify=etatChange)
    source = pyqtProperty(str, lambda s: s._source, notify=sourceChange)
    machine = pyqtProperty(str, lambda s: s._machine, notify=sourceChange)
    version = pyqtProperty(str, lambda s: __version__, constant=True)
    maison = pyqtProperty(str, lambda s: os.path.expanduser("~"), constant=True)

    @pyqtProperty(str, notify=sourceChange)
    def sourceNom(self):
        if self._machine:
            return self._machine_name or self._machine
        return next((s["name"] for s in liens.sources() if s["id"] == self._source), "Ce PC")

    @pyqtSlot(result=str)
    def sources(self):
        return dumps(liens.sources())

    @pyqtSlot(str, str, str)
    def choisir(self, source, machine="", name=""):
        self._source, self._machine, self._machine_name = source, machine, name
        self.prefs.setValue("source", source)
        self._open()

    @pyqtSlot(str, str, str, str, QJSValue)
    def ajouterServeur(self, url, user, password, code, callback):
        """Appairage par mot de passe et code ; le mot de passe n'est ni gardé ni journalisé."""
        callback = QJSValue(callback)
        import socket
        import threading

        def work():
            try:
                r = servers.pair(url, user, password, code, f"{socket.gethostname()} (bureau)")
                out = {"ok": True} if not isinstance(r, dict) else r
            except Exception as e:
                out = {"erreur": message(e)}
            self._run.emit(self._reply, (callback, dumps(out)))
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _reply(callback, *texts):
        """Rappel QML ; une erreur du script y resterait muette."""
        out = callback.call([QJSValue(t) for t in texts])
        if out.isError():
            print(f"QML : {out.toString()} (ligne {out.property('lineNumber').toInt()})", file=sys.stderr)

    # ---- appels -------------------------------------------------------------------------------
    def ask(self, method, callback=None, **params):
        mine = self.client
        if mine is None:
            return

        def done(result, err):
            if mine is self.client and callback is not None:
                callback(result, err)
        mine.call(method, done, **params)

    @pyqtSlot(str, str, QJSValue)
    def appeler(self, method, params, callback):
        callback = QJSValue(callback)            # l'original disparaît à la fin de cet appel

        def done(result, err):
            if callback.isCallable():
                self._reply(callback, dumps(result or {}), message(err) if err is not None else "")
        self.ask(method, done, **json.loads(params or "{}"))

    # ---- chats ----------------------------------------------------------------------------------
    @pyqtProperty("QVariantList", notify=chatsChange)
    def discussions(self):
        return list(self.chats.values())

    @pyqtSlot()
    def synchroniser(self):
        def got(r, err):
            if err is not None:
                return
            alive = {c["chat_id"]: c for c in r.get("chats") or []}
            for cid, chat in list(self.chats.items()):
                if cid not in alive:
                    chat.gone = True
                    chat.change.emit()
            for cid, c in alive.items():
                chat = self.chats.get(cid)
                if chat is None:
                    chat = self._add(cid, c.get("cwd") or "", c.get("title"), c.get("path"), c.get("session_id"),
                                     c.get("options"))
                chat.fil.state = c.get("state") or chat.fil.state
                chat._title = c.get("title") or chat._title
                chat.change.emit()
            self.chatsChange.emit()
        self.ask("chat.list", got)

    def _add(self, cid, cwd, title, path, sid, options):
        chat = Discussion(self, cid, cwd, title or "", path, sid, options)
        chat.erreur.connect(lambda text: self.toast.emit(text, "error"))
        self.chats[cid] = chat
        return chat

    @pyqtSlot(QObject)
    def suivre(self, chat):
        """Abonne au chat affiché, la première fois."""
        if not chat.followed:
            chat.followed = True
            chat.attach()

    @pyqtSlot(QObject)
    def montrer(self, chat):
        """Ouvre l'onglet du chat (et la page Sessions)."""
        self.shown = chat
        self.suivre(chat)
        self.ouvert.emit(chat)

    @pyqtSlot(result=QObject)
    def montre(self):
        """Dernier chat montré, pour une page Sessions créée après coup."""
        return self.shown if self.shown in self.chats.values() else next(iter(self.chats.values()), None)

    @pyqtSlot(str, str, str, str)
    def ouvrir(self, cwd, session_id, title, options="{}"):
        for chat in self.chats.values():
            if session_id and chat.fil.session_id == session_id and not chat.gone:
                self.montrer(chat)
                return
        opts = {k: v for k, v in json.loads(options or "{}").items() if v}
        first = opts.pop("texte", "")

        def got(r, err):
            if err is not None:
                self.toast.emit(message(err), "error")
                return
            cid = r["chat_id"]
            for old, chat in list(self.chats.items()):       # chat arrêté repris : le nouveau le remplace
                if chat.gone and session_id and chat.fil.session_id == session_id:
                    del self.chats[old]
            chat = self.chats.get(cid) or self._add(cid, r.get("cwd") or cwd, title, r.get("path"),
                                                    session_id or r.get("session_id"), r.get("options"))
            self.chatsChange.emit()
            self.montrer(chat)
            if first:
                chat.envoyer(first, "[]")
        self.ask("chat.open", got, cwd=cwd, session_id=session_id or None, **({"options": opts} if opts else {}))

    @pyqtSlot(QObject)
    def fermer(self, chat):
        def done(_r, err):
            if err is not None and getattr(err, "code", "") != "introuvable":
                self.toast.emit(message(err), "error")
                return
            self.chats.pop(chat._id, None)
            self.chatsChange.emit()
        self.ask("chat.close", done, chat_id=chat._id)

    # ---- réglages de l'interface ------------------------------------------------------------------
    @pyqtSlot(str, str, result=str)
    def pref(self, key, default=""):
        return str(self.prefs.value(f"ui/{key}", default))

    @pyqtSlot(str, str)
    def garder(self, key, value):
        self.prefs.setValue(f"ui/{key}", value)

    @pyqtSlot(str)
    def copier(self, text):
        from PyQt6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(text)

    @pyqtSlot(str, result=str)
    def lireImage(self, url):
        """Image locale jointe à un message : {url, type, data} ou {erreur}."""
        import base64
        import mimetypes

        from PyQt6.QtCore import QUrl
        path = QUrl(url).toLocalFile() or url
        kind = mimetypes.guess_type(path)[0] or ""
        if kind not in IMAGES:
            return dumps({"erreur": "Seules les images PNG, JPEG, GIF et WebP peuvent être jointes."})
        try:
            if os.path.getsize(path) > MAX_IMAGE:
                return dumps({"erreur": "Image trop lourde (5 Mo au plus)."})
            with open(path, "rb") as f:
                data = base64.b64encode(f.read()).decode("ascii")
        except OSError as e:
            return dumps({"erreur": f"Image illisible : {e.strerror}"})
        return dumps({"url": url, "type": kind, "data": data})

    @pyqtSlot(str)
    def lien(self, url):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        if url.startswith(("http://", "https://", "mailto:")):
            QDesktopServices.openUrl(QUrl(url))

    def stop(self):
        if self.client is not None:
            self.client.on_event = self.client.on_state = None
            self.client.stop()
