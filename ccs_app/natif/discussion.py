"""Un chat ouvert : son fil, ses sous-agents, ses pièces jointes et ses envois, pour QML."""

import base64
import json
import os
import re
import time
import uuid

from PyQt6.QtCore import (QAbstractListModel, QByteArray, QModelIndex, QObject, Qt, QTimer, QVariant, pyqtProperty,
                          pyqtSignal, pyqtSlot)

from .. import chat_quote
from . import fil, medias

HISTORY = 200
RECENTS = 150             # événements redemandés à l'ouverture ; le reste vient du journal, bien plus léger
MAX_IMAGE = 5 * 1024 * 1024
IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp")
FLUSH_MS = 90             # le texte qui arrive est redessiné au plus ~11 fois par seconde
CONTEXT_MS = 400
PROGRESS_MS = 1500


def dumps(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def message(err):
    return getattr(err, "message", "") or str(err) or "Erreur."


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
    joints = pyqtSignal()                 # pièces jointes, citation
    erreur = pyqtSignal(str)
    lu = pyqtSignal(str)                  # fin d'un tour : texte de la dernière réponse
    trouve = pyqtSignal(str)              # recherche : lignes de la liste QML

    def __init__(self, pont, chat_id, cwd, title="", path=None, session_id=None, options=None, lien=None):
        super().__init__(pont)
        self.lien = lien
        self.infos = {}                      # chat.list : avancement, coût, épingle, important
        self.active_at = time.time()
        self.pont, self._id, self._cwd, self._title = pont, chat_id, cwd, title
        self.path, self.loaded, self.gone, self.followed = path, False, False, False
        self.known_seq, self.early = 0, None  # dernier numéro (chat.list) ; arrivés pendant le rattachement
        self.full, self.before, self.shown_n = False, None, 0
        self.vues_agents = {}                # sous-agent → modèle de sa vue
        self.known_tags, self.commands, self.files = [], [], None
        self.quote, self.images, self.docs, self.folder = None, [], [], None
        self.waiting, self.sending, self._progress, self.fallback = [], False, None, None
        self.model = Modele(lambda: self.fil.items if hasattr(self, "fil") else [], self)
        self.fil = fil.Fil(self.model.apply, cwd, self._agent)
        self.fil.session_id = session_id
        self.fil.options.update({k: v for k, v in (options or {}).items() if v is not None})
        self.timer = self._timer(FLUSH_MS, self._flush)
        self.ctx_timer = self._timer(CONTEXT_MS, lambda: not self.gone and self.ask("chat.context", chat_id=self._id))
        self.progress_timer = self._timer(PROGRESS_MS, self._read_progress)

    def _timer(self, ms, work):
        timer = QTimer(self, interval=ms, singleShot=True)
        timer.timeout.connect(work)
        return timer

    def _agent(self, tid):
        """Fil d'un sous-agent, avec son modèle pour la liste QML."""
        holder = {}
        self.vues_agents[tid] = Modele(lambda: holder["fil"].items if holder else [], self)
        holder["fil"] = fil.Fil(self.vues_agents[tid].apply, self._cwd)
        holder["fil"].ctx = self.fil.ctx
        return holder["fil"]

    def _flush(self):
        self.fil.flush()

    # ---- lu par QML -----------------------------------------------------------------------
    chatId = pyqtProperty(str, lambda s: s._id, notify=change)
    cwd = pyqtProperty(str, lambda s: s._cwd, notify=change)
    genre = pyqtProperty(str, lambda s: "chat", constant=True)
    machine = pyqtProperty(str, lambda s: s.lien.machine if s.lien else "", constant=True)
    machineNom = pyqtProperty(str, lambda s: s.lien.nom if s.lien else "", constant=True)
    cle = pyqtProperty(str, lambda s: s.key(), constant=True)
    chemin = pyqtProperty(str, lambda s: s.path or "", notify=change)
    activite = pyqtProperty(float, lambda s: s.active_at, notify=change)
    infosTexte = pyqtProperty(str, lambda s: dumps(s.infos), notify=change)
    sessionId = pyqtProperty(str, lambda s: s.fil.session_id or "", notify=change)
    etat = pyqtProperty(str, lambda s: "stopped" if s.gone else s.fil.state, notify=change)
    etatTexte = pyqtProperty(str, lambda s: "Arrêté" if s.gone else fil.status(s.fil.state, s.fil.who()),
                             notify=change)
    messages = pyqtProperty(QObject, lambda s: s.model, constant=True)
    options = pyqtProperty(str, lambda s: dumps(s.fil.options), notify=change)
    modeles = pyqtProperty(str, lambda s: dumps(s.fil.models), notify=change)
    taches = pyqtProperty(str, lambda s: dumps(s.fil.todos), notify=change)
    contexte = pyqtProperty(str, lambda s: dumps(
        {**s.fil.context, "seuil": s.fil.context_cfg.get("threshold_tokens") or 150000} if s.fil.context else None),
        notify=change)
    avancement = pyqtProperty(str, lambda s: dumps(s._progress), notify=change)
    moteur = pyqtProperty(str, lambda s: s.fil.who(), notify=change)
    secours = pyqtProperty(str, lambda s: s._fallback_text(), notify=change)
    cacheExpire = pyqtProperty(str, lambda s: dumps(s.fil.expired), notify=change)
    citation = pyqtProperty(str, lambda s: dumps(s.quote), notify=joints)
    pieces = pyqtProperty(str, lambda s: dumps(
        [{"genre": "image", "nom": i["nom"], "vue": i["vue"]} for i in s.images]
        + [{"genre": "doc", **{k: d[k] for k in ("nom", "pct", "echec", "chemin")}} for d in s.docs]), notify=joints)

    @pyqtProperty(str, notify=change)
    def titre(self):
        return self._title or os.path.basename(self._cwd.rstrip("/")) or self._cwd

    @pyqtProperty(str, notify=change)
    def sousAgents(self):
        """Du plus ancien au plus récent : {id, nom, statut, fini, arrete}."""
        return dumps([{k: a["carte"][k] for k in ("id", "nom", "statut", "fini", "arrete")}
                      for a in self.fil.agents.values()])

    @pyqtProperty(str, notify=change)
    def etiquettes(self):
        return dumps({"messages": self.fil.tags, "connues": self.known_tags})

    def _fallback_text(self):
        f = self.fallback
        if not f or self.fil.options.get("provider") != f["name"]:
            return ""
        return f"Secours : {f['name']} ({'gratuit' if f['free'] else 'facturé'})"

    def key(self):
        return f"{self.machine}~{self._id}"

    def ask(self, method, callback=None, **params):
        self.pont.ask_on(self.lien, method, callback, **params)

    def _told(self, _r, err):
        if err is not None:
            self.erreur.emit(message(err))

    # ---- pont -----------------------------------------------------------------------------
    def attach(self, again=False):
        fresh = not self.fil.seq
        since = max(0, self.known_seq - RECENTS) if fresh else self.fil.seq
        if self.early is None:
            self.early = []

        def got(r, err):
            early, self.early = self.early or [], None
            apply(r, err)
            for item in early:
                self.receive(item)

        def apply(r, err):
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
                options, tags = dict(self.fil.options), self.fil.tags
                self.fil.clear()
                self.vues_agents.clear()
                self.fil.options, self.fil.tags, self.loaded = options, tags, False
                self.known_seq = r.get("seq") or 0
                self.attach()
                return
            self.gone = False
            self.path = r.get("path") or self.path
            self.fil.session_id = r.get("session_id") or self.fil.session_id
            self.fil.options.update({k: v for k, v in (r.get("options") or {}).items()})
            if "fallback" in r:
                self.fallback = {"name": r["fallback"], "free": bool(r.get("fallback_free"))} if r["fallback"] else None
            self.fil.restore_agents(r.get("agents"))
            for item in r.get("events") or []:
                self.fil.receive(item)
            self.fil.flush()
            self.fil.state = r.get("state") or self.fil.state
            before = r.get("history_before")
            if fresh and since and not r.get("recents"):       # serveur d'avant la 3.8.1
                before = next((i.get("ts") for i in r.get("events") or []), None)
            self._history(before)
            self._know()
            if fresh and since and not r.get("recents") and self.fil.state == "permission" and not self.fil.perms:
                self.fil.notice("Une demande plus ancienne attend ta réponse : réponds-y dans la version web. "
                                "Un serveur CCS 3.8.1 ou plus récent la montre ici.")
            self.progress_timer.start(0)
            self.change.emit()
            waiting, self.waiting = self.waiting, []
            for args in waiting:                    # écrits hors ligne : ils partent au retour du réseau
                self._send(*args)
            for run in list(self.fil.shells):       # une fin de commande a pu être manquée
                self.ask("shell.poll", lambda r, e: e is None and r.get("done") and self.fil.shell_done(r), run_id=run)
        self.ask("chat.attach", got, chat_id=self._id, since=since, **({"recents": RECENTS} if fresh else {}))

    def _know(self):
        """Commandes et réglage du contexte, fichiers du projet, étiquettes."""
        def work(r, err):
            if err is None:
                self.commands, self.fil.context_cfg = r.get("commands") or [], r.get("context") or {}
                self.change.emit()

        def files(r, err):
            if err is None:
                self.files = r.get("files") or []
                self.fil.set_files(self.files)
        if not self.commands:
            self.ask("work.commands", work, chat_id=self._id)
        if self.files is None:
            self.files = []
            self.ask("work.files", files, chat_id=self._id)
        self._read_tags()

    def _read_tags(self):
        sid = self.fil.session_id

        def got(r, err):
            if err is None and sid == self.fil.session_id:
                self.fil.set_tags(r.get("messages"))
                self.known_tags = r.get("known") or []
                self.change.emit()
        if sid:
            self.ask("chat.tags", got, session_id=sid)

    def _read_progress(self):
        def got(r, err):
            new = r.get("progress") if err is None else None
            if new != self._progress:
                self._progress = new
                self.change.emit()
        if self.followed and not self.gone:
            self.ask("chat.progress", got, chat_id=self._id)
            self.progress_timer.start(20000)         # une autre session peut aussi l'annoncer

    def _history(self, before, limit=HISTORY):
        if self.loaded or not self.path:
            return
        self.loaded = True
        self.before = {"before": before} if isinstance(before, (int, float)) else {}

        def got(r, err):
            if err is None:
                rows = r.get("messages") or []
                self.shown_n, self.full = len(rows), len(rows) < limit
                self.fil.history(rows)
            else:
                self.loaded = False              # relu au retour de la connexion
        self.ask("conversations.messages", got, path=self.path, limit=limit, **self.before)

    def _all(self, then):
        """Tout le journal, pour chercher ou retrouver un message : le fil n'a que les derniers."""
        if self.full or not self.path or self.before is None:
            then()
            return
        self.full = True

        def got(r, err):
            if err is None:
                rows = r.get("messages") or []
                self.fil.history(rows[:max(0, len(rows) - self.shown_n)])
            else:
                self.full = False
            then()
        self.ask("conversations.messages", got, path=self.path, limit=100000, **self.before)

    def receive(self, item):
        if self.early is not None:               # le rejeu d'abord, sinon il passerait pour déjà vu
            self.early.append(item)
            return
        before, sid = self.fil.state, self.fil.session_id
        kind = self.fil.receive(item)
        if self.fil.state != before and self.fil.state in ("busy", "permission"):
            self.active_at = time.time()
        if before in ("busy", "permission") and self.fil.state == "idle" and self.fil.last_reply:
            self.lu.emit(self.fil.last_reply["texte"])
        if self.fil.session_id != sid:
            self._read_tags()
        if kind == "TextDelta":
            if not self.timer.isActive():
                self.timer.start()
        elif kind:
            if kind in ("TurnResult", "LocalCommand"):
                self.ctx_timer.start()
            if kind in ("ToolResult", "Todos"):
                self.progress_timer.start(PROGRESS_MS)
            if kind == "TurnResult" and self.files is not None:      # Claude a pu créer des fichiers
                self.files = None
                self._know()
            self.change.emit()

    # ---- envoi ----------------------------------------------------------------------------
    @pyqtSlot(str)
    def envoyer(self, text):
        """Le texte de la saisie, avec la citation et les pièces jointes du moment."""
        text = text.strip()
        if text.startswith("!") and len(text) > 1 and not self.images and not self.docs:
            self._shell(text[1:].strip())
            return
        if any(d["echec"] for d in self.docs):
            self.erreur.emit("Un fichier n'est pas parti : retire-le puis joins-le de nouveau.")
            return
        if any(not d["chemin"] for d in self.docs):       # l'envoi du document finit, puis le message part
            self.sending = text
            self.pont.toast.emit("Envoi des fichiers en cours…", "info")
            return
        paths = [d["chemin"] for d in self.docs]
        joined = ("Fichiers joints :\n" if len(paths) > 1 else "Fichier joint : ") + "\n".join(
            f"`{p}`" for p in paths) if paths else ""
        full = "\n\n".join(x for x in (text, joined) if x)
        if not full and not self.images:
            return
        command = fil.slash(text) and not self.images
        self._post(full, self.images, self.quote)
        if not command:                                   # `/compact`… : la citation attend
            self.quote = None
        self.images, self.docs, self.folder = [], [], None
        self.joints.emit()

    @pyqtSlot(str)
    def envoyerTexte(self, text):
        """Texte préparé ailleurs (« Compacter », bouton d'un message…) : ni citation ni pièce jointe."""
        self._post(text, [], None)

    def _post(self, text, images, quote):
        command = fil.slash(text) and not images
        notes = "" if command else "".join(self.fil.shell_notes)
        shown = chat_quote.compose(quote["auteur"], quote["texte"], text) if quote and not command else text
        sent = chat_quote.compose(quote["auteur"], quote["texte"], notes + text) if quote and not command else notes + text
        if not command:
            self.fil.shell_notes = []
        uid = str(uuid.uuid4())
        bubble = self.fil.user(shown, time.time(), len(images), uid)
        bubble["vues"] = [i["vue"] for i in images]
        self.active_at = time.time()
        self._send(bubble, sent, shown, [{"media_type": i["type"], "data": i["data"]} for i in images])

    def _send(self, bubble, sent, shown, images):
        def mark(state):
            bubble["envoi"] = state
            self.fil._changed(bubble)
        if self.lien is not None and self.lien.etat != "pret":
            mark("attente")
            self.waiting.append((bubble, sent, shown, images))
            return
        mark("")
        nonce = uuid.uuid4().hex
        self.fil.own.add(nonce)

        def done(r, err):
            if err is not None or not r.get("ok", True):
                self.fil.own.discard(nonce)
                bubble["reessai"] = [sent, shown, images]
                self.erreur.emit("Le message n'est pas parti : " + (message(err) if err is not None
                                                                    else f"{self.fil.who()} n'a pas pu démarrer."))
                mark("echec")
            elif r.get("uuid") and r["uuid"] != bubble["uid"]:
                bubble["uid"] = r["uuid"]
                self.fil._changed(bubble)
        self.ask("chat.send", done, chat_id=self._id, text=sent, shown=shown, images=images, nonce=nonce,
                 uuid=bubble["uid"])

    @pyqtSlot(str)
    def renvoyer(self, uid):
        for item in self.fil.items:
            if item["genre"] == "moi" and item["uid"] == uid and item["envoi"] == "echec":
                self._send(item, *item.pop("reessai"))
                return

    def _shell(self, command):
        card = self.fil.shell(command)

        def started(r, err):
            if err is not None:
                self.fil.shell_end(card, {"code": 127, "output": message(err)})
            else:
                self.fil.shell_started(card, r["run_id"])
        self.ask("shell.run", started, chat_id=self._id, command=command)

    @pyqtSlot(str)
    def arreterCommande(self, run):
        self.ask("shell.stop", run_id=run)

    # ---- citation et pièces jointes ----------------------------------------------------------
    @pyqtSlot(str, str, bool)
    def citer(self, author, text, picked=False):
        """`author` : « claude » ou « moi » ; vide pour retirer la citation."""
        text = chat_quote.excerpt(text if picked or author != chat_quote.ME else chat_quote.source_text(text),
                                  chat_quote.SELECTION_MAX if picked else chat_quote.QUOTE_MAX)
        self.quote = {"auteur": author, "texte": text} if author in chat_quote.LABELS and text else None
        self.joints.emit()

    @pyqtSlot(str, result=str)
    def texteDe(self, text):
        """Ce que l'utilisateur a tapé, sans sa citation."""
        return chat_quote.source_text(text)

    @pyqtSlot(str)
    def joindre(self, url):
        """Fichier de ce PC : une image va avec le message, le reste est envoyé sur la machine."""
        import mimetypes

        from PyQt6.QtCore import QUrl
        path = QUrl(url).toLocalFile() if url.startswith("file:") else url
        if not os.path.isfile(path):
            self.erreur.emit("Seuls les fichiers peuvent être joints.")
            return
        kind = mimetypes.guess_type(path)[0] or ""
        if kind in IMAGES and os.path.getsize(path) <= MAX_IMAGE:
            with open(path, "rb") as f:
                self.joindreImage(f.read(), kind, os.path.basename(path))
        else:
            self._document(path)

    def joindreImage(self, data, kind="image/png", name="Image collée"):
        if len(data) > MAX_IMAGE:
            self.erreur.emit(f"{name} : image trop lourde (5 Mo au plus).")
            return
        self.images.append({"nom": name, "type": kind, "data": base64.b64encode(data).decode("ascii"),
                            "vue": self.pont.medias.image(data)})
        self.joints.emit()

    def _document(self, path):
        doc = {"nom": os.path.basename(path), "pct": 0, "echec": "", "chemin": ""}
        self.docs.append(doc)
        self.joints.emit()
        name = re.sub(r"[/\0]", "_", doc["nom"]) or "fichier"

        def ask(_machine, method, callback, **params):
            self.ask(method, callback, **params)

        def progress(pct):
            doc["pct"] = pct
            self.joints.emit()
            return doc in self.docs                       # retiré : l'envoi s'arrête

        def end(folder, err):
            if doc not in self.docs:
                return
            doc["echec"], doc["chemin"] = err, "" if err else f"{folder}/{name}"
            self.joints.emit()
            if self.sending is not False and all(d["chemin"] or d["echec"] for d in self.docs):
                text, self.sending = self.sending, False
                self.envoyer(text)

        def start(r, err):
            if err is not None:
                end("", message(err))
                return
            self.folder = r["dir"]
            medias.send(ask, "", r["dir"], name, path, progress, lambda e: end(r["dir"], e))
        if self.folder:
            start({"dir": self.folder}, None)
        else:
            self.ask("files.attach_dir", start)

    @pyqtSlot(int)
    def retirer(self, index):
        if index < len(self.images):
            del self.images[index]
        elif index - len(self.images) < len(self.docs):
            del self.docs[index - len(self.images)]
        self.joints.emit()

    @pyqtSlot(result=bool)
    def coller(self):
        """Image ou fichiers du presse-papiers ; faux s'il n'y a que du texte."""
        from PyQt6.QtCore import QBuffer, QIODevice
        from PyQt6.QtGui import QGuiApplication
        mime = QGuiApplication.clipboard().mimeData()
        if mime.hasUrls() and any(u.isLocalFile() for u in mime.urls()):
            for u in mime.urls():
                if u.isLocalFile():
                    self.joindre(u.toString())
            return True
        if mime.hasImage() and not mime.hasText():
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            QGuiApplication.clipboard().image().save(buf, "PNG")
            self.joindreImage(bytes(buf.data()))
            return True
        return False

    @pyqtSlot(str)
    def chargerImages(self, uid):
        """Images d'un message envoyé d'un autre appareil, ou d'avant : relues dans le journal."""
        item = next((i for i in self.fil.items if i["genre"] == "moi" and i["uid"] == uid), None)
        if item is None or item["vues"] or item.get("cherche", 0) > 3 or not self.path:
            return
        item["cherche"] = item.get("cherche", 0) + 1

        def got(r, err):
            found = r.get("images") or [] if err is None else []
            if found:
                item["vues"] = [self.pont.medias.image(base64.b64decode(i["data"])) for i in found]
                self.fil._changed(item)
            elif item["cherche"] < 4:                     # la ligne peut ne pas être écrite encore
                QTimer.singleShot(1500 * item["cherche"], lambda: self.chargerImages(uid))
        self.ask("conversations.images", got, path=self.path, uuid=uid)

    # ---- sous-agents -------------------------------------------------------------------------
    @pyqtSlot(str, result=QObject)
    def vueAgent(self, tid):
        agent = self.fil.agents.get(tid)
        if agent is not None and agent["repris"] and not agent["lu"]:
            agent["lu"] = True

            def got(r, err):
                if err is None:
                    self.fil.agent_log(tid, r.get("events") or [])
                else:
                    agent["lu"] = False
            self.ask("chat.agent_log", got, chat_id=self._id, tool_id=tid)
        return self.vues_agents.get(tid)

    # ---- lecture du fil ------------------------------------------------------------------------
    @pyqtSlot(result=str)
    def envoyes(self):
        return dumps(self.fil.sent())

    @pyqtSlot(str)
    def chercher(self, text):
        """`trouve` : lignes (la plus récente d'abord) des éléments qui contiennent `text`."""
        def found():
            n = len(self.fil.items)
            self.trouve.emit(dumps([n - 1 - i for i in reversed(self.fil.find(text))]))
        self._all(found) if text.strip() else self.trouve.emit("[]")

    @pyqtSlot(str)
    def allerA(self, uid):
        """`trouve` avec la ligne d'un message étiqueté ; tout le journal est lu s'il le faut."""
        def row():
            n = len(self.fil.items)
            return [n - 1 - i for i, item in enumerate(self.fil.items) if item.get("uid") == uid][:1]
        if row():
            self.trouve.emit(dumps(row()))
        else:
            self._all(lambda: self.trouve.emit(dumps(row())))

    @pyqtSlot(result=str)
    def galerie(self):
        return dumps(self.fil.medias())

    @pyqtSlot(str, result=str)
    def completer(self, before):
        """Suggestions pour le texte avant le curseur : {debut, items: [{titre, sous, texte}]}."""
        m = re.match(r"^/(\S*)$", before)
        if m:
            q = m[1].lower()
            rows = sorted((c for c in self.commands if q in c["name"].lower()),
                          key=lambda c: (not c["name"].lower().startswith(q), c["name"]))
            return dumps({"debut": 0, "items": [{"titre": "/" + c["name"], "texte": f"/{c['name']} ", "sous": " · ".join(
                x for x in (c.get("hint"), c.get("description")) if x)} for c in rows[:8]]})
        m = re.search(r"(?:^|\s)@([^\s@]*)$", before)
        if not m:
            return dumps({"debut": 0, "items": []})
        q = m[1].lower()
        rows = sorted((f for f in self.files or [] if q in f.lower()),
                      key=lambda f: (not f.rsplit("/", 1)[-1].lower().startswith(q), len(f), f))
        return dumps({"debut": len(before) - len(m[1]) - 1, "items": [
            {"titre": f.rsplit("/", 1)[-1], "sous": f.rpartition("/")[0], "texte": f"@{f} "} for f in rows[:8]]})

    @pyqtSlot(str, str, str, str)
    def etiqueter(self, uid, author, text, tags):
        """`tags` : étiquettes séparées par des virgules ; vide, le message n'en a plus."""
        out = []
        for t in tags.split(","):
            t = " ".join(t.split())[:40].strip()
            if t and t.casefold() not in [x.casefold() for x in out]:
                out.append(t)
        sid = self.fil.session_id
        if not sid or not uid:
            self.erreur.emit("Ce message ne peut pas encore être étiqueté : attends que Claude ait commencé la "
                             "conversation.")
            return

        def done(r, err):
            if err is not None:
                self.erreur.emit(f"Étiquettes non enregistrées : {message(err)}")
            elif sid == self.fil.session_id:
                self.tagged(uid, r.get("entry"))
        self.ask("chat.tag", done, session_id=sid, msg_id=uid, tags=out[:10], text=text,
                 role="user" if author == chat_quote.ME else "assistant")

    def tagged(self, uid, entry):
        self.fil.apply_tag(uid, entry)
        known = [t.casefold() for t in self.known_tags]
        self.known_tags += [t for t in (entry or {}).get("tags") or [] if t.casefold() not in known]
        self.change.emit()

    # ---- réglages et réponses ---------------------------------------------------------------------
    def _tell(self, method, **params):
        self.ask(method, self._told, chat_id=self._id, **params)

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

    @pyqtSlot()
    def compteClaude(self):
        """Hors abonnement (profil API, OpenRouter…) : retour sur le compte Claude."""
        def done(r, err):
            if err is not None:
                self.erreur.emit(message(err))
            else:
                self.fil.options.update(r.get("options") or {})
                self.change.emit()
        self.ask("chat.account", done, chat_id=self._id)

    def rename(self, title):
        self._title = title or self._title
        self.change.emit()
