"""Liaison entre l'interface QML et le pont CCS : appels, événements, chats ouverts."""

import json
import os
import sys

from PyQt6.QtCore import (QAbstractListModel, QByteArray, QModelIndex, QObject, QSettings, Qt, pyqtProperty, pyqtSignal,
                          pyqtSlot)
from PyQt6.QtQml import QJSValue

from .. import __version__
from ..remote import client, servers
from . import liens, medias, rendu, terminal
from .discussion import Discussion, dumps, message


def save(name, data):
    """Écrit dans Téléchargements, sans rien écraser ; rend le chemin."""
    from PyQt6.QtCore import QStandardPaths
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or os.path.expanduser("~")
    os.makedirs(folder, exist_ok=True)
    root, ext = os.path.splitext(os.path.basename(name).lstrip(".") or "ccs")
    n = 1
    while True:
        path = os.path.join(folder, root + (f" ({n})" if n > 1 else "") + ext)
        try:
            with open(path, "xb") as f:
                f.write(data)
            return path
        except FileExistsError:
            n += 1


class Vues(QAbstractListModel):
    """Chats et terminaux ouverts, par petites touches : une vue ouverte n'est jamais reconstruite."""

    ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=ROLE):
        return self.rows[index.row()] if role == self.ROLE and 0 <= index.row() < len(self.rows) else None

    def roleNames(self):
        return {self.ROLE: QByteArray(b"chat")}

    def suivre(self, chats):
        for i in range(len(self.rows) - 1, -1, -1):
            if self.rows[i] not in chats:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self.rows[i]
                self.endRemoveRows()
        for chat in chats:
            if chat not in self.rows:
                at = len(self.rows)
                self.beginInsertRows(QModelIndex(), at, at)
                self.rows.append(chat)
                self.endInsertRows()


class Lien(QObject):
    """Connexion à une machine (la machine pilotée, ou une autre ouverte à côté comme sur le web)."""

    def __init__(self, pont, machine, nom, transport):
        super().__init__(pont)
        self.pont, self.machine, self.nom = pont, machine, nom
        self.etat, self.reason, self.again = "connexion", "", False
        self.transport = transport
        self.client = client.SyncBridgeClient(transport, lambda fn, *args: pont._run.emit(fn, args))
        self.client.on_event = self._event
        self.client.on_state = self._state

    def start(self):
        self.client.start()

    def stop(self):
        self.client.on_event = self.client.on_state = None
        self.client.stop()

    def _event(self, name, data):
        self.pont._event(self, name, data)

    def _state(self, state):
        self.pont._changed(self, state)


class Pont(QObject):
    evenement = pyqtSignal(str, str)      # nom, données JSON : machine pilotée
    evenementDe = pyqtSignal(str, str, str)   # machine, nom, données JSON : toutes les machines ouvertes
    etatChange = pyqtSignal()
    sourceChange = pyqtSignal()
    machinesChange = pyqtSignal()
    adminChange = pyqtSignal()
    chatsChange = pyqtSignal()
    ouvert = pyqtSignal(QObject)          # chat ou terminal à montrer
    toast = pyqtSignal(str, str)          # texte, niveau
    remue = pyqtSignal()                  # un chat a changé (état, titre, infos) : listes à relire
    raccourci = pyqtSignal(str)           # raccourci clavier capté (raccourcis.py)
    _run = pyqtSignal(object, object)     # d'un fil quelconque vers celui de l'interface

    def __init__(self, parent=None, transport=liens.transport, settings=None, http=liens.http):
        super().__init__(parent)
        self._run.connect(lambda fn, args: fn(*args), Qt.ConnectionType.QueuedConnection)
        self.prefs = settings or QSettings("ccs", "natif")
        self.make, self.http = transport, http
        self.liens, self._state = {}, "connexion"
        self._source = liens.default_source(self.prefs.value("source", "", str))
        self._machine, self._machine_name, self._as = "", "", ""
        self._machines, self._admin = [], {}
        self.chats, self.shown = {}, None
        self.medias = medias.Medias()
        self._vues = Vues(self)
        self.chatsChange.connect(lambda: self._vues.suivre(list(self.chats.values())))

    vues = pyqtProperty(QObject, lambda s: s._vues, constant=True)

    @property
    def pilote(self):
        """Machine pilotée."""
        return self.liens.get(self._machine)

    @property
    def serveur(self):
        """Pont du serveur : lui seul connaît la liste des machines."""
        return self.liens.get("") or self.pilote

    # ---- connexion --------------------------------------------------------------------------
    @pyqtSlot()
    def demarrer(self):
        self._open()

    def _open(self):
        for lien in self.liens.values():
            lien.stop()
            lien.deleteLater()
        for chat in self.chats.values():
            chat.deleteLater()
        self.liens, self.chats, self.shown = {}, {}, None
        self._machines, self._state = [], "connexion"
        ok = self._link(self._machine, self._machine_name) is not None
        if not ok:
            self._state = "refuse"
        self.chatsChange.emit()
        self.sourceChange.emit()
        self.machinesChange.emit()
        self.etatChange.emit()
        if ok:
            self._who()

    def _link(self, machine, nom=""):
        lien = self.liens.get(machine)
        if lien is not None:
            return lien
        info = self._info(machine)
        try:
            transport = self.make(self._source, machine, bool(info.get("shared_by")), self._as)
        except LookupError as e:
            self.toast.emit(str(e), "error")
            return None
        lien = self.liens[machine] = Lien(self, machine, nom or info.get("name") or machine or "Ce serveur", transport)
        lien.start()
        return lien

    def _info(self, machine):
        return next((m for m in self._machines if m.get("id") == machine), {})

    def _changed(self, lien, state):
        if self.liens.get(lien.machine) is not lien:
            return
        if state in ("online", "reconnected"):
            lien.again = state == "reconnected"
            lien.reason = ""
            if not lien.machine:
                self._ready(lien)            # autre machine : « machines.ready » confirme le tunnel
            return
        lien.etat = "refuse" if state == "auth" else "coupe"
        lien.reason = getattr(lien.transport, "reason", "")
        self._told(lien)

    def _told(self, lien):
        if lien is self.pilote:
            self._state = lien.etat
            self.etatChange.emit()
        self.machinesChange.emit()

    def _ready(self, lien):
        if lien.etat == "pret":
            return
        lien.etat = "pret"
        self._told(lien)
        self._sync(lien)
        if lien is self.serveur:
            self.lireMachines()
        if lien.again:
            for chat in list(self.chats.values()):
                if chat.lien is lien and chat.followed:
                    chat.attach(again=True)
            self._tell(lien, "reconnected", {})

    def _event(self, lien, name, data):
        if self.liens.get(lien.machine) is not lien:
            return
        if name == "machines.ready":
            self._ready(lien)
        elif name == "chat.event":
            chat = self.chats.get((lien.machine, data.get("chat_id")))
            if chat is not None:
                chat.receive(data)
        elif name == "chat.tags":
            for chat in self.chats.values():
                if chat.genre == "chat" and chat.lien is lien and chat.sessionId == data.get("session_id"):
                    chat.tagged(data.get("msg_id"), data.get("entry"))
        elif name == "shell.done":
            chat = self.chats.get((lien.machine, data.get("chat_id")))
            if chat is not None:
                chat.fil.shell_done(data)
        elif name.startswith("term."):
            for chat in self.chats.values():
                if chat.genre == "term" and chat.lien is lien and chat.term_id == str(data.get("term_id")):
                    chat.recevoir(name, data)
        self._tell(lien, name, data)

    def _tell(self, lien, name, data):
        text = dumps(data)
        self.evenementDe.emit(lien.machine, name, text)
        if lien is self.pilote:
            self.evenement.emit(name, text)

    etat = pyqtProperty(str, lambda s: s._state, notify=etatChange)
    source = pyqtProperty(str, lambda s: s._source, notify=sourceChange)
    machine = pyqtProperty(str, lambda s: s._machine, notify=sourceChange)
    enTantQue = pyqtProperty(str, lambda s: s._as, notify=sourceChange)
    version = pyqtProperty(str, lambda s: __version__, constant=True)
    maison = pyqtProperty(str, lambda s: os.path.expanduser("~"), constant=True)
    admin = pyqtProperty(str, lambda s: dumps(s._admin), notify=adminChange)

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
        if source != self._source:
            self._as, self._admin = "", {}
            self.adminChange.emit()
        self._source, self._machine, self._machine_name = source, machine, name
        self.prefs.setValue("source", source)
        self._open()

    @pyqtSlot(str)
    def voirComme(self, user):
        """Super-administrateur : sessions d'un autre compte ("" : le sien). Ses machines ne sont pas
        les miennes : on repart du serveur."""
        self._as = "" if user == self._admin.get("user") else user
        self._machine = self._machine_name = ""
        self._open()

    def _who(self):
        """Mon compte, et la liste des comptes si je suis super-administrateur."""
        source = self._source
        if source == liens.LOCAL:
            return

        def got(r, err):
            if source == self._source and not err:
                self._admin = r
                self.adminChange.emit()
        self._http("GET", "/api/session", None, got)

    # ---- machines : toutes à la fois ------------------------------------------------------------
    @pyqtProperty(str, notify=machinesChange)
    def machines(self):
        """Machine pilotée d'abord, puis le serveur et les autres : {id, name, online, …, etat, raison}."""
        local = self._source == liens.LOCAL
        rows = [{"id": "", "name": "Ce PC" if local else "Ce serveur", "online": True, "server": not local}]
        rows += [m for m in self._machines if m.get("id")]
        if self._machine and all(m["id"] != self._machine for m in rows):
            rows.append({"id": self._machine, "name": self._machine_name or self._machine, "online": True})
        for i, m in enumerate(rows):
            lien = self.liens.get(m["id"])
            rows[i] = dict(m, pilotee=m["id"] == self._machine, etat=lien.etat if lien else "",
                           raison=lien.reason if lien else "")
        return dumps(sorted(rows, key=lambda m: not m["pilotee"]))

    @pyqtSlot()
    def lireMachines(self):
        """La liste vient toujours du serveur, même quand une autre machine est pilotée."""
        lien = None if self._source == liens.LOCAL else self._link("")

        def got(r, err):
            if err is not None:
                return
            rows = [dict(m, joignable=bool(m.get("online") and (m.get("tunnel") or m.get("mesh_ip"))))
                    for m in r.get("machines") or [] if not m.get("local")]
            if rows != self._machines:
                self._machines = rows
                self.machinesChange.emit()
        self.ask_on(lien, "machines.list", got)

    @pyqtSlot(str)
    def relier(self, machine):
        """Ouvre la connexion d'une machine à côté des autres, sans changer la machine pilotée."""
        lien = self._link(machine)
        if lien is not None and lien.etat == "pret":
            self._sync(lien)
        self.machinesChange.emit()

    @pyqtSlot(str, result=str)
    def nomMachine(self, machine):
        lien = self.liens.get(machine)
        return self._info(machine).get("name") or (lien.nom if lien else "") or machine or "Ce serveur"

    # ---- fils d'arrière-plan ----------------------------------------------------------------------
    def _bg(self, work, callback):
        """`work()` hors du fil de l'interface, puis `callback(résultat)` dedans."""
        import threading
        threading.Thread(target=lambda: self._run.emit(callback, (work(),)), daemon=True).start()

    def _http(self, method, path, body, callback):
        source = self._source
        self._bg(lambda: self.http(source, method, path, body), lambda out: callback(*out))

    @pyqtSlot(str, str, str, QJSValue)
    def web(self, method, path, body, callback):
        callback = QJSValue(callback)
        self._http(method, path, json.loads(body) if body else None,
                   lambda r, err: callback.isCallable() and self._reply(callback, dumps(r), err))

    @pyqtSlot(str, str, str, str, QJSValue)
    def ajouterServeur(self, url, user, password, code, callback):
        """Appairage par mot de passe et code ; le mot de passe n'est ni gardé ni journalisé."""
        callback = QJSValue(callback)
        import socket

        def work():
            try:
                r = servers.pair(url, user, password, code, f"{socket.gethostname()} (bureau)")
                return {"ok": True} if not isinstance(r, dict) else r
            except Exception as e:
                return {"erreur": message(e)}
        self._bg(work, lambda out: self._reply(callback, dumps(out)))

    @staticmethod
    def _reply(callback, *texts):
        """Rappel QML ; une erreur du script y resterait muette."""
        out = callback.call([QJSValue(t) for t in texts])
        if out.isError():
            print(f"QML : {out.toString()} (ligne {out.property('lineNumber').toInt()})", file=sys.stderr)

    # ---- appels -------------------------------------------------------------------------------
    def ask_on(self, lien, method, callback=None, **params):
        if lien is None:
            return

        def done(result, err):
            if self.liens.get(lien.machine) is lien and callback is not None:
                callback(result, err)
        lien.client.call(method, done, **params)

    def ask(self, method, callback=None, **params):
        self.ask_on(self.pilote, method, callback, **params)

    @pyqtSlot(str, str, QJSValue)
    def appeler(self, method, params, callback):
        self.appelerSur(self._machine, method, params, callback)

    @pyqtSlot(str, str, str, QJSValue)
    def appelerSur(self, machine, method, params, callback):
        """Appel au pont d'une machine ; la connexion s'ouvre au premier besoin."""
        callback = QJSValue(callback)            # l'original disparaît à la fin de cet appel

        def done(result, err):
            if callback.isCallable():
                self._reply(callback, dumps(result or {}), message(err) if err is not None else "")
        self.ask_on(self._link(machine), method, done, **json.loads(params or "{}"))

    # ---- chats et terminaux -----------------------------------------------------------------------
    @pyqtProperty("QVariantList", notify=chatsChange)
    def discussions(self):
        return list(self.chats.values())

    @pyqtSlot()
    def synchroniser(self):
        for lien in list(self.liens.values()):
            if lien.etat == "pret":
                self._sync(lien)

    def _sync(self, lien):
        def got(r, err):
            if err is not None:
                return
            alive = {c["chat_id"]: c for c in r.get("chats") or []}
            before = set(self.chats)
            for (machine, cid), chat in list(self.chats.items()):
                if machine == lien.machine and chat.genre == "chat" and cid not in alive and not chat.gone:
                    chat.gone = True
                    chat.change.emit()
            for cid, c in alive.items():
                chat = self.chats.get((lien.machine, cid))
                if chat is not None and chat._cwd != (c.get("cwd") or chat._cwd):   # même numéro, autre chat
                    self.chats.pop((lien.machine, cid)).deleteLater()
                    chat = None
                if chat is None:
                    chat = self._add(cid, c.get("cwd") or "", c.get("title"), c.get("path"), c.get("session_id"),
                                     c.get("options"), lien)
                old = (chat.fil.state, chat._title, chat.infos, chat.fil.session_id, chat.gone)
                chat.gone = False
                chat.fil.state = c.get("state") or chat.fil.state
                chat.fil.session_id = c.get("session_id") or chat.fil.session_id
                chat.path = c.get("path") or chat.path
                chat.known_seq = c.get("seq") or 0
                chat._title = c.get("title") or chat._title
                chat.infos = {k: c.get(k) for k in ("progress", "cost", "pinned", "important") if c.get(k)}
                if old != (chat.fil.state, chat._title, chat.infos, chat.fil.session_id, chat.gone):
                    chat.change.emit()
            self._tell(lien, "natif.depenses", {"jour": r.get("api_today"), "soldes": r.get("api_balances")})
            if set(self.chats) != before:
                self.chatsChange.emit()
            if self.wanted in self.chats:
                chat, self.wanted = self.chats[self.wanted], None
                self.montrer(chat)
        self.ask_on(lien, "chat.list", got)
        self.ask_on(lien, "term.list", lambda r, err: err is None and self._terms(lien, r.get("terms") or []))

    def _terms(self, lien, terms):
        alive, changed = {str(t["term_id"]) for t in terms}, False
        for chat in self.chats.values():
            if chat.genre == "term" and chat.lien is lien and chat.term_id and chat.term_id not in alive:
                chat.disparu()
        known = {c.term_id for c in self.chats.values() if c.genre == "term" and c.lien is lien}
        for t in terms:
            if str(t["term_id"]) not in known:
                self._term(lien, t.get("cwd") or "", t.get("name") or "Terminal", str(t["term_id"]))
                changed = True
        if changed:
            self.chatsChange.emit()

    def _term(self, lien, cwd, title, term_id=""):
        self._seq = getattr(self, "_seq", 0) + 1
        term = terminal.Terminal(self, lien, cwd, title, term_id, f"term-{self._seq}")
        term.erreur.connect(lambda text: self.toast.emit(text, "error"))
        term.change.connect(self.remue)
        self.chats[(lien.machine, term._id)] = term
        return term

    @pyqtSlot(str, str, str, str)
    def ouvrirTerminal(self, machine, cwd, title="", command=""):
        """Terminal dans un dossier d'une machine ; `command` : liste JSON (connexion d'un compte…)."""
        lien = self._link(machine)
        if lien is None:
            return
        term = self._term(lien, cwd, title or os.path.basename(cwd.rstrip("/")) or "Terminal")
        term.command = json.loads(command) if command else None
        self.chatsChange.emit()
        self.montrer(term)

    def _add(self, cid, cwd, title, path, sid, options, lien=None):
        lien = lien or self.pilote
        chat = Discussion(self, cid, cwd, title or "", path, sid, options, lien)
        chat.erreur.connect(lambda text: self.toast.emit(text, "error"))
        chat.change.connect(self.remue)
        self.chats[(lien.machine if lien else "", cid)] = chat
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

    wanted = None

    @pyqtSlot(str, str)
    def montrerChat(self, machine, chat_id):
        """Chat lancé par le serveur (modèle) : montré dès que la liste le connaît."""
        self.wanted = (machine, chat_id)
        lien = self._link(machine)
        if lien is not None and lien.etat == "pret":
            self._sync(lien)

    @pyqtSlot(result=QObject)
    def montre(self):
        """Dernier chat montré, pour une page Sessions créée après coup."""
        return self.shown if self.shown in self.chats.values() else next(iter(self.chats.values()), None)

    @pyqtSlot(str, str, str, str)
    def ouvrir(self, cwd, session_id, title, options="{}"):
        self.ouvrirSur(self._machine, cwd, session_id, title, options)

    @pyqtSlot(str, str, str, str, str)
    def ouvrirSur(self, machine, cwd, session_id, title, options="{}"):
        lien = self._link(machine)
        if lien is None:
            return
        for chat in self.chats.values():
            if session_id and chat.lien is lien and chat.sessionId == session_id and not chat.gone:
                self.montrer(chat)
                return
        opts = {k: v for k, v in json.loads(options or "{}").items() if v}
        first = opts.pop("texte", "")

        def got(r, err):
            if err is not None:
                self.toast.emit(message(err), "error")
                return
            cid = r["chat_id"]
            for key, chat in list(self.chats.items()):       # chat arrêté repris : le nouveau le remplace
                if chat.gone and session_id and chat.lien is lien and chat.sessionId == session_id:
                    del self.chats[key]
            chat = self.chats.get((machine, cid)) or self._add(
                cid, r.get("cwd") or cwd, title, r.get("path"), session_id or r.get("session_id"), r.get("options"), lien)
            chat.known_seq = r.get("seq") or 0
            self.chatsChange.emit()
            self.montrer(chat)
            if first:
                chat.envoyerTexte(first)
        self.ask_on(lien, "chat.open", got, cwd=cwd, session_id=session_id or None,
                    **({"options": opts} if opts else {}))

    @pyqtSlot(QObject)
    def fermer(self, chat):
        if chat.genre == "term":
            if chat.term_id and not chat.exited:
                chat.ask("term.close", term_id=chat.term_id)
            self._drop(chat)
            return

        def done(_r, err):
            if err is not None and getattr(err, "code", "") != "introuvable":
                self.toast.emit(message(err), "error")
                return
            self._drop(chat)
        chat.ask("chat.close", done, chat_id=chat._id)

    def _drop(self, chat):
        self.chats = {k: c for k, c in self.chats.items() if c is not chat}
        self.chatsChange.emit()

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

    def _ask_machine(self, machine, method, callback, **params):
        self.ask_on(self._link(machine), method, callback, **params)

    @pyqtSlot(str, str, bool, QJSValue)
    def media(self, machine, path, image, callback):
        """Image, son ou vidéo d'une machine : rappel (adresse pour QML, erreur)."""
        callback = QJSValue(callback)
        self.medias.load(self._ask_machine, machine, path, image, lambda url, err: self._reply(callback, url, err))

    @pyqtSlot(str, str)
    def telecharger(self, machine, path):
        """Fichier d'une machine, enregistré dans Téléchargements."""
        name = os.path.basename(path)

        def got(data, err):
            if data is None:
                self.toast.emit(err, "error")
                return
            try:
                self.toast.emit(f"Enregistré : {save(name, data)}", "info")
            except OSError as e:
                self.toast.emit(f"Enregistrement impossible : {e.strerror}", "error")
        self.toast.emit(f"Téléchargement de « {name} »…", "info")
        self.medias.read(self._ask_machine, machine, path, got, medias.MAX_SEND)

    @pyqtSlot(str, str, str, bool, QJSValue)
    def envoyer(self, machine, folder, url, replace, callback):
        """Fichier de ce PC envoyé dans un dossier d'une machine : rappel (erreur, "" si envoyé)."""
        from PyQt6.QtCore import QUrl
        callback = QJSValue(callback)
        path = QUrl(url).toLocalFile() if url.startswith("file:") else url
        if not os.path.isfile(path):
            self._reply(callback, "Seuls les fichiers peuvent être envoyés.")
            return
        medias.send(self._ask_machine, machine, folder, os.path.basename(path), path,
                    lambda pct: True, lambda err: self._reply(callback, err), replace)

    @pyqtSlot(str, result=str)
    def blocs(self, text):
        """Markdown d'un fichier, en blocs sûrs comme dans le chat."""
        return dumps(rendu.blocks(text))

    @pyqtSlot(str, str, str, QJSValue)
    def exporter(self, machine, method, params, callback):
        """Fichier produit par le pont, livré par morceaux ({data, done, name}) : enregistré dans
        Téléchargements. Rappel (chemin, erreur)."""
        import base64

        callback = QJSValue(callback)
        lien, parts = self._link(machine), []

        def step(r, err):
            if err is not None:
                self._reply(callback, "", message(err))
                return
            chunk = base64.b64decode(r.get("data") or "")
            parts.append(chunk)
            if chunk and not r.get("done", True):
                self.ask_on(lien, method, step, **dict(json.loads(params), offset=sum(map(len, parts))))
                return
            try:
                self._reply(callback, save(r.get("name") or json.loads(params).get("name") or "ccs", b"".join(parts)), "")
            except OSError as e:
                self._reply(callback, "", f"Enregistrement impossible : {e.strerror}")
        self.ask_on(lien, method, step, **dict(json.loads(params), offset=0))

    @pyqtSlot(str)
    def ouvrirFichier(self, path):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @pyqtSlot(str)
    def lien(self, url):
        from PyQt6.QtCore import QUrl
        from PyQt6.QtGui import QDesktopServices
        if url.startswith(("http://", "https://", "mailto:")):
            QDesktopServices.openUrl(QUrl(url))

    def stop(self):
        for lien in self.liens.values():
            lien.stop()
        self.medias.close()
