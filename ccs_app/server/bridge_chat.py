"""Chats du pont : un `ChatSession` (moteur du chat) par conversation ouverte, qui vit dans le pont (il survit aux
déconnexions). Chaque événement est numéroté et gardé (2000 par chat) : un appareil qui revient
demande ce qu'il a manqué depuis son dernier numéro ; tous les appareils attachés reçoivent les
mêmes événements. Identifiants `c<boot>-<n>` : `boot` est tiré au hasard à chaque démarrage du
pont ; un chat rouvert après un redémarrage garde le sien, et aucun nouveau chat ne prend un
identifiant déjà pris : un identifiant ne désigne donc jamais un autre chat.

Reprise après un redémarrage (mise à jour, SIGTERM) : les chats ouverts sont écrits dans un fichier
d'état (`state_file`, sous `$XDG_STATE_HOME/ccs`) à chaque ouverture, fermeture, changement d'état
ou de conversation. Au démarrage (`restore`), chacun est recréé avec son identifiant, son dossier,
sa conversation et ses options, suspendu (sans processus : le prochain message relance `claude`
avec `--resume`) ; ceux qui travaillaient reçoivent « continue ». `chat.list`, `chat.attach` et
`chat.open` attendent la fin de la reprise. Un chat fermé exprès sort du fichier.

Compactage automatique (réglage `context_alert.auto_compact`) : quand Claude revient au repos, le
pont mesure le contexte ; au-delà du seuil il envoie `/compact` lui-même, même sans appareil
attaché, et l'écrit dans le fil (`events.Notice`).

Relance après une limite (`limit_resume`) : toutes les CHECK_S secondes, le pont fait avancer les
marqueurs de limite et, pour chaque chat bloqué, écrit « relance prévue à HH:MM » dans le fil puis
envoie « continue » quand la limite est levée (web, Android, iPhone et TUI passent tous par ici).

Mise en veille (réglage `chat.idle_suspend_min`) : au même passage, un chat au repos depuis ce
délai voit son processus `claude` arrêté (état `suspended`) ; le prochain message le relance.

Chat bloqué (réglage `stuck_chat`, module `stuck_chat`) : au même passage, un chat censé
travailler (état `busy`) sans aucune activité depuis `minutes` minutes est signalé (note dans le
fil, notification du bureau et du téléphone) ; avec `action: "nudge"`, il reçoit aussi une seule
fois « Continue. ». Un second avis part s'il est toujours bloqué une période plus tard. Les chats
qui attendent une permission ou une réponse, et ceux en pause de quota, ne comptent pas.

Fermeture : `chat.close {keep_if_shared: true}` (onglet du bureau refermé) ne fait que détacher
l'appareil si un autre appareil suit encore ce chat ; sinon le chat est fermé comme avant. À
l'arrêt du pont (inactivité, relance après une mise à jour, SIGTERM), tous les chats sont fermés,
mais restent dans le fichier d'état pour être rouverts au démarrage suivant.

Sous-agents de fond : la CLI ne passe dans le flux que leur lancement et leur fin. Tant qu'il y en
a un en cours, le pont relit toutes les WATCH_S secondes sa transcription (`subagents.Tails`) et
écrit ses étapes dans le fil (`parent_id` : son appel Task/Agent), comme pour un sous-agent au
premier plan. `chat.attach` rend la liste des sous-agents (`agents`, disque compris : lancés avant
une reprise ou un compactage) et `chat.agent_log` les étapes d'un sous-agent, pour remplir sa vue."""

import asyncio
import base64
import binascii
import collections
import dataclasses
import hashlib
import itertools
import logging
import os
import re
import secrets
import time
import uuid as uuidlib
from datetime import datetime, timezone
from pathlib import Path

from .. import api_costs, avancement, core, chat_engine, chat_options, conversations, providers, chat_protocol as proto, context_alert, free_quota, limit_events, \
    limit_resume, markdown_render, message_tags, notify, phone, session_marks, sessions, settings, stuck_chat, subagents
from ..alerts import Alert
from .. import codex_engine, codex_history, codex_relay, direct_engine, direct_history, preview
from ..codex_engine import make_session as ChatSession   # Claude, Codex ou mode direct
from . import events, rpc
from .bridge_data import safe_path

LAST_ONLY = ("Hello", "Init", "Status", "Todos", "ContextUsage")   # `_recents` : le dernier suffit
BUFFER = 2000
WATCH_S = 3                  # relecture des transcriptions des sous-agents de fond
BUSY = ("starting", "busy", "permission")
_SESSION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")      # nom d'un journal `<id>.jsonl`
_CHAT_ID = re.compile(r"c([0-9a-f]{1,32})-([0-9]{1,9})")
STATE_VERSION = 1
RESTORE_WAIT_S = 60          # attente maximale de la reprise par list/attach/open
FALLBACK_MIN_S = 60           # profil API quitté dès qu'un compte se libère (1 min contre les relevés en retard)
RESTORED_NOTE = "Pont relancé : « continue » envoyé."

log = logging.getLogger(__name__)


class _Chat:
    def __init__(self, chat_id, cwd):
        self.chat_id = chat_id
        self.cwd = cwd
        self.engine = None
        self.buf = collections.deque(maxlen=BUFFER)
        self.seq = 0
        self.opened_at = time.time()
        self.conns = set()
        self.auto = context_alert.AutoCompact()
        self.follower = limit_resume.Follower()     # relance après une limite
        self.agents = subagents.Subagents()         # sous-agents lancés (Jarvis)
        self.tails = subagents.Tails()              # étapes des sous-agents de fond
        self.working = False        # au travail au dernier changement d'état (hors arrêt)
        self.title = None           # titre du journal, pour le fichier d'état
        self.saved_sid = None       # conversation au dernier enregistrement
        self.claude_sid = None      # secours Codex : conversation Claude d'origine, rouverte au retour
        self.claude_model = None    # … et son modèle
        self.handover_seq = 0       # numéro d'événement au passage sur Codex (`codex_relay.digest`)
        self.pending_prefix = None  # retour sur Claude : préfixe du prochain message (`codex_relay.back`)
        self.fallback = None        # (fournisseur, depuis) : passé sur le secours après une limite
        self.quota_hit = None       # (ts, texte) : quota d'une IA gratuite épuisé vu en fin de tour
        self.stuck = stuck_chat.Watch()     # suivi d'un blocage (aucune activité en plein tour)


def _billing(name):
    """« gratuit », « abonnement ChatGPT » ou « facturé à l'usage » selon le fournisseur de secours."""
    if codex_engine.is_codex(name):
        return "abonnement ChatGPT"
    return "gratuit" if free_quota.is_free(name) else "facturé à l'usage"


def transcript_of(cwd, session_id):
    """Chemin du journal `.jsonl` de la conversation s'il existe, sinon None."""
    if not session_id:
        return None
    for folder in dict.fromkeys((cwd, os.path.realpath(cwd))):
        path = sessions.transcript_path(folder, session_id)
        if path.is_file():
            return str(path)
    path = (direct_history.journal(session_id)        # mode direct : journal tenu par CCS
            or codex_history.journal(session_id))     # fil Codex : copie au même format
    return str(path) if path else None


_titles = {}  # chemin du journal → entrée lue jusqu'ici (lecture de la seule fin nouvelle)


def journal_title(path):
    """Titre d'une conversation ouverte : celui donné par `/rename` ou par CCS, sinon le titre
    automatique de Claude Code ; None s'il n'y en a pas encore."""
    if not path:
        return None
    try:
        entry = _titles[path] = conversations.read_entry(Path(path), _titles.get(path))
    except OSError:
        return None
    return entry["custom_title"] or entry["ai_title"] or None


def _history_before(chat):
    """Heure (epoch) depuis laquelle le tampon a tout gardé : l'ouverture du chat, ou son plus vieil
    événement s'il a débordé. Le client montre le journal d'avant cette heure, sans doublon."""
    if chat.buf and chat.buf[0]["seq"] > 1:
        return chat.buf[0]["ts"]
    return chat.opened_at


def _recents(chat, n):
    """Ouverture légère (`recents`) : les `n` derniers événements au lieu de tout le tampon (plusieurs
    Mo), avec ce que le journal ne redonne pas : autorisations en attente et derniers réglages."""
    items = list(chat.buf)
    old, late = items[:-n], items[-n:]
    if not old:
        return {"events": items, "recents": True}
    settled = {i["event"].get("request_id") for i in items if i["event"].get("type") == "PermissionSettled"}
    waiting = getattr(chat.engine, "_perms", None)
    keep, last = {}, {}                      # une demande peut être rappelée à la fin d'un tour
    shown = {i["event"].get("request_id") for i in late if i["event"].get("type") == "PermissionRequest"}
    for item in old:
        ev = item["event"]
        if ev.get("type") == "PermissionRequest":
            rid = ev.get("request_id")
            if rid not in settled and rid not in shown and (waiting is None or rid in waiting):
                keep[rid] = item
        elif ev.get("type") in LAST_ONLY and not ev.get("parent_id"):
            last[ev["type"]] = item
    return {"events": sorted([*keep.values(), *last.values()], key=lambda i: i["seq"]) + late,
            "history_before": late[0]["ts"], "recents": True}


def _is_api_profile(provider):
    """`provider` est-il un profil API Anthropic (api, api-2…), le secours automatique ?"""
    if not provider:
        return False
    try:
        from .. import api_key  # noqa: import tardif (providers.json)
        return provider in api_key.names()
    except Exception:
        return provider == limit_resume.AUTO_FALLBACK or provider.startswith("api-")


def _info(chat):
    """Champs communs de chat.open, chat.attach et chat.list : options du moteur, conversation,
    journal, heure de début du tampon et secours en cours (`fallback` : fournisseur pris d'office
    quand Claude est plein, ou None ; `fallback_free` : vrai si c'est une IA gratuite)."""
    sid = chat.engine.session_id
    fallback = chat.fallback[0] if getattr(chat, "fallback", None) else None
    return {"options": {**dataclasses.asdict(chat.engine.options),
                        "engine": getattr(chat.engine, "engine", "claude")}, "session_id": sid,
            "path": transcript_of(chat.cwd, sid), "history_before": _history_before(chat),
            "pid": chat.engine.pid, "devices": len(chat.conns),
            "fallback": fallback, "fallback_free": free_quota.is_free(fallback)}


def _uuid(raw):
    """Identifiant du message envoyé : celui proposé par l'appareil s'il a la forme d'un uuid
    (il le connaît ainsi sans attendre), sinon un nouveau."""
    try:
        return str(uuidlib.UUID(raw)) if isinstance(raw, str) else str(uuidlib.uuid4())
    except ValueError:
        return str(uuidlib.uuid4())


def _options(raw):
    raw = raw if isinstance(raw, dict) else {}
    names = {f.name for f in dataclasses.fields(chat_options.ChatOptions)}
    options = chat_options.ChatOptions(**{k: v for k, v in raw.items() if k in names})
    if options.provider:                 # fournisseur inconnu ou sans clé : refusé avant de lancer
        try:
            provider = providers.get(options.provider)
            # mode direct : Ollama arrêté n'empêche pas de relire la conversation, l'envoi le dira
            problem = None if provider.engine == direct_engine.ENGINE else providers.key_problem(provider)
        except ValueError as e:
            problem = str(e)
        if problem:
            raise rpc.RpcError("invalide", problem)
    return options


def provider_list():
    """Fournisseurs à proposer : [{name, label, models: [[id, libellé]], problem}]."""
    out = []
    for name, label, models in providers.choices():
        problem = None
        if not providers.is_claude(name):
            try:
                problem = providers.key_problem(providers.get(name))
            except ValueError as e:
                problem = str(e)
        out.append({"name": name, "label": label, "models": [[m, lab] for lab, m in models],
                    "problem": problem})
    return out


class ChatHub:
    def __init__(self, bridge, claude=None, environ=None):
        self.bridge = bridge
        self.claude = claude
        self.environ = environ
        self.chats = {}
        self.boot = secrets.token_hex(3)
        self._ids = itertools.count(1)
        self._loop = None
        self._ready = asyncio.Event()  # reprise des chats d'avant le redémarrage finie
        self._saved = []             # dernier contenu écrit dans le fichier d'état
        self._closing = False        # close_all : plus rien n'est écrit
        self._limited = False        # un chat attend la levée d'une limite : le pont reste ouvert
        self._watch = None           # tâche qui suit les sous-agents de fond
        self.event_hooks = []       # fonctions (chat, événement) appelées à chaque événement (Jarvis)
        self.alert_sender = self._send_alert   # avis d'un chat bloqué (remplacé dans les tests)
        bridge.busy_checks.append(self.busy)
        bridge.tick_hooks.append(self.limits_pass)
        bridge.tick_hooks.append(self.suspend_pass)
        bridge.tick_hooks.append(self.stuck_pass)
        bridge.tick_hooks.append(self.persist_pass)
        getattr(bridge, "prepare_hooks", []).append(self.restore)
        getattr(bridge, "stop_hooks", []).append(self.close_all)
        bridge.close_hooks.append(self._forget)
        bridge.add_handlers({
            "chat.open": self.open, "chat.list": self.list, "chat.attach": self.attach,
            "chat.send": self.send, "chat.answer": self.answer, "chat.questions": self.questions,
            "chat.interrupt": self.interrupt, "chat.options": self.options,
            "chat.close": self.close, "chat.render": self.render, "chat.context": self.context,
            "chat.tags": self.tags, "chat.tag": self.tag, "chat.agent_log": self.agent_log,
            "chat.works": self.works,
            "chat.providers": self.providers, "chat.account": self.account, "chat.progress": self.progress,
        })

    # ---- état ------------------------------------------------------------------------

    def busy(self):
        return self._limited or any(c.engine is not None and c.engine.state in BUSY
                                    for c in self.chats.values())

    def _forget(self, conn):
        for chat in self.chats.values():
            chat.conns.discard(conn)

    def _get(self, params):
        chat = self.chats.get(params.get("chat_id"))
        if chat is None:
            raise rpc.RpcError("introuvable", "Chat inconnu ou fermé.")
        return chat

    def _record(self, chat, ev, cfg=None):
        """Garde l'événement et l'envoie aux appareils attachés. `cfg` : réglages du contexte lus
        par `_on_event` (retour au repos, mesure du contexte), pour le compactage automatique."""
        if chat.chat_id not in self.chats:
            return
        if isinstance(ev, chat_engine.StateChanged) and ev.state != "stopped":
            # « stopped » (processus tué avec le pont, plantage) ne change pas le drapeau : un
            # chat coupé en plein travail reçoit « continue » à la reprise
            chat.working = ev.state in BUSY
        auto = context_alert.auto_on(cfg)
        if auto and isinstance(ev, chat_engine.ContextUsage):
            ev = dataclasses.replace(ev, auto_compact=True)     # les appareils ne proposent rien
        if isinstance(ev, proto.TurnResult) and (ev.is_limit or not ev.ok):
            # quota d'une IA gratuite : maillon suivant de la chaîne (`_next_link`), pas de
            # marqueur de limite (il n'y a pas de compte Claude à attendre)
            provider = getattr(chat.engine.options, "provider", None)
            if free_quota.is_free(provider) and (ev.is_limit or free_quota.is_quota_error(ev.text)):
                chat.quota_hit = (time.time(), ev.text or "")
            elif ev.is_limit:
                chat.follower.limit_hit()
        chat.agents.feed(ev)
        if isinstance(ev, proto.TurnResult) and isinstance(ev.usage, dict):
            chat.cost_usd = getattr(chat, "cost_usd", 0.0) + float(ev.usage.get("cost_usd") or 0)
        if isinstance(ev, (proto.ToolUse, proto.ToolResult, proto.Unknown)):
            self._ensure_watch()
        chat.seq += 1
        item = {"seq": chat.seq, "ts": time.time(), "event": events.to_json(ev)}
        chat.buf.append(item)
        for conn in list(chat.conns):
            if not conn.closed:
                asyncio.ensure_future(conn.push("chat.event", {"chat_id": chat.chat_id, **item}))
        for hook in self.event_hooks:
            try:
                hook(chat, ev)
            except Exception:
                log.exception("suivi d'un événement de chat")
        note = self._auto_compact(chat, ev, cfg, auto)
        if note:
            self._record(chat, events.Notice(*note))
        sid = getattr(chat.engine, "session_id", None)
        if isinstance(ev, chat_engine.StateChanged) or sid != chat.saved_sid:
            if sid and chat.saved_sid and sid != chat.saved_sid:
                try:
                    session_marks.follow(chat.saved_sid, sid)      # `/clear` : l'épingle suit le chat
                except OSError:
                    log.warning("épingle de session non déplacée", exc_info=True)
            chat.saved_sid = sid
            self._persist()       # état ou conversation changés

    @staticmethod
    def _auto_compact(chat, ev, cfg, auto):
        """Suit le moteur pour le compactage automatique (`context_alert.AutoCompact`) : mesure
        le contexte à chaque retour au repos, envoie `/compact` au-delà du seuil. Renvoie la note
        (texte, genre) à écrire dans le fil, ou None."""
        state, engine = chat.auto, chat.engine
        kind = None
        if isinstance(ev, proto.Compacted):
            state.on_compacted()
        elif isinstance(ev, proto.TurnResult):
            state.on_turn(ev.ok and not ev.interrupted and not ev.is_limit)
        elif isinstance(ev, chat_engine.StateChanged):
            kind = state.on_state(ev.state)
            if auto and ev.state == "idle":
                engine.request_context()        # la réponse (ContextUsage) repasse par ici
        elif isinstance(ev, chat_engine.ContextUsage) and cfg is not None:
            kind = state.measured(cfg, ev.total)
            if kind == "compact":
                ok = engine.send_if_idle(context_alert.COMPACT_COMMAND)
                state.sent(ok)
                kind = kind if ok else None
        return context_alert.auto_note(kind, getattr(ev, "total", 0)) if kind else None

    @staticmethod
    def _context_cfg():
        try:
            return context_alert.config(settings.load_settings())
        except Exception:         # réglages illisibles : pas de compactage automatique
            return None

    def _on_event(self, chat):
        def handler(ev):          # appelé par le fil de lecture du moteur
            cfg = None
            if isinstance(ev, chat_engine.ContextUsage) or (
                    isinstance(ev, chat_engine.StateChanged) and ev.state == "idle"):
                cfg = self._context_cfg()       # lu ici, hors de la boucle du pont
            if self._loop is not None and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._record, chat, ev, cfg)
        return handler

    # ---- méthodes --------------------------------------------------------------------

    async def open(self, conn, params):
        self._loop = asyncio.get_running_loop()
        await self._wait_ready()
        cwd, session_id = params.get("cwd"), params.get("session_id")
        if isinstance(cwd, str) and cwd.startswith("~"):          # « ~/Repo/P » tapé au téléphone
            cwd = os.path.normpath(os.path.expanduser(cwd))
        if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
            raise rpc.RpcError("invalide", "Dossier du projet introuvable.")
        safe_path(cwd)                       # dossier personnel ou dossiers de sites seulement
        if session_id is not None and session_id != "" and not (
                isinstance(session_id, str) and _SESSION_ID.fullmatch(session_id)):
            raise rpc.RpcError("invalide", "Conversation invalide.")
        if session_id:
            for chat in self.chats.values():
                if chat.engine.session_id == session_id:
                    chat.conns.add(conn)
                    return {"chat_id": chat.chat_id, "seq": chat.seq, "cwd": chat.cwd, **_info(chat)}
        raw = dict(params.get("options") or {}) if isinstance(params.get("options"), dict) else {}
        direct = await asyncio.to_thread(direct_history.journal, session_id) if session_id else None
        if direct:                       # conversation du mode direct : jamais `claude --resume`
            raw["provider"] = await asyncio.to_thread(direct_history.provider_of, direct)
            raw["model"] = await asyncio.to_thread(providers.last_model, direct)
        elif session_id and not raw.get("provider"):
            # reprise : l'appareil ne connaît pas le fournisseur ; sans lui, claude enverrait le
            # modèle repris du journal (Venice, DeepSeek…) chez Anthropic, qui le refuse
            journal = await asyncio.to_thread(transcript_of, cwd, session_id)
            model = await asyncio.to_thread(providers.last_model, journal)
            provider = providers.for_model(model)
            if journal and codex_history.is_mirror(journal):       # fil Codex : jamais `claude --resume`
                provider = codex_engine.ENGINE
            if provider and (not raw.get("model") or providers.for_model(raw["model"]) == provider):
                raw["provider"] = provider
                raw["model"] = raw.get("model") or model
        if not session_id and not raw.get("rights"):       # nouvelle session : droits des réglages
            raw["rights"] = chat_options.default_rights(await asyncio.to_thread(settings.load_settings))
        chat = _Chat(self._new_id(), cwd)
        chat.engine = ChatSession(cwd, session_id=session_id or None,
                                  options=_options(raw),
                                  on_event=self._on_event(chat), claude=self.claude,
                                  environ=self.environ)
        chat.conns.add(conn)
        self.chats[chat.chat_id] = chat
        self._persist()
        return {"chat_id": chat.chat_id, "seq": 0, "cwd": chat.cwd, **_info(chat)}

    async def list(self, _conn, _params):
        await self._wait_ready()
        chats = [{"chat_id": c.chat_id, "cwd": c.cwd, "state": c.engine.state, "seq": c.seq,
                  **_info(c)} for c in self.chats.values()]

        progress = avancement.setting()

        sessions = {c.chat_id: c.engine.session_id for c in self.chats.values()}
        spent = {}

        def titles():
            marked = session_marks.load()
            for c in chats:
                c.update(marked.get(c["session_id"] or "", session_marks.NONE))
                c["title"] = journal_title(c["path"])
                c["progress"] = avancement.read(c["path"]) if progress else None
            try:
                by, today = api_costs.totals()
            except OSError:
                by, today = {}, 0.0
            spent["today"] = round(today, 4)
            spent["balances"] = api_costs.balances_soon()
            for c in chats:
                usd = by.get(sessions.get(c["chat_id"]) or "")
                c["cost"] = round(usd, 4) if usd else None
        await asyncio.to_thread(titles)
        return {"chats": chats, "api_today": spent.get("today") or None,
                "api_balances": spent.get("balances") or None}

    async def attach(self, conn, params):
        await self._wait_ready()
        chat = self._get(params)
        since = params.get("since") if isinstance(params.get("since"), int) else 0
        chat.conns.add(conn)
        agents = await asyncio.to_thread(self._agents_of, chat)
        out = {"events": [i for i in chat.buf if i["seq"] > since], "seq": chat.seq,
               "state": chat.engine.state, "agents": agents, **_info(chat)}
        recents = params.get("recents")
        if isinstance(recents, int) and not isinstance(recents, bool) and recents > 0:
            out.update(_recents(chat, recents))
        return out

    async def send(self, _conn, params):
        chat = self._get(params)
        text = params.get("text")
        if not isinstance(text, str):
            raise rpc.RpcError("invalide", "Message manquant.")
        images = []
        for img in params.get("images") or ():
            try:
                images.append((str(img["media_type"]), base64.b64decode(img["data"], validate=True)))
            except (KeyError, TypeError, binascii.Error):
                raise rpc.RpcError("invalide", "Image illisible.") from None
        uid = _uuid(params.get("uuid"))
        chat.follower.typed()
        prefix = chat.pending_prefix
        ok = await asyncio.to_thread(chat.engine.send, prefix + text if prefix else text, images, uid)
        if ok:
            chat.pending_prefix = None
            shown, nonce = params.get("shown"), params.get("nonce")
            self._record(chat, chat_engine.UserSent(
                shown if isinstance(shown, str) else text, len(images),
                nonce if isinstance(nonce, str) else "", uid))
        return {"ok": bool(ok), "uuid": uid}

    async def answer(self, _conn, params):
        chat = self._get(params)
        rid, decision = params.get("request_id"), params.get("decision")
        if not isinstance(rid, str) or decision not in ("allow", "always", "deny"):
            raise rpc.RpcError("invalide", "Réponse invalide.")
        await asyncio.to_thread(chat.engine.answer, rid, decision, str(params.get("message") or ""))
        self._record(chat, events.PermissionSettled(rid, decision))
        return {}

    async def questions(self, _conn, params):
        chat = self._get(params)
        await asyncio.to_thread(chat.engine.answer_questions, str(params.get("request_id")),
                                params.get("answers") or {})
        self._record(chat, events.PermissionSettled(str(params.get("request_id")), "answered"))
        return {}

    async def providers(self, _conn, _params):
        def work():
            return {"providers": provider_list(),
                    "form": chat_options.new_session_form(settings.load_settings())}
        return await asyncio.to_thread(work)

    async def interrupt(self, _conn, params):
        await asyncio.to_thread(self._get(params).engine.interrupt)
        return {}

    async def options(self, _conn, params):
        chat = self._get(params)
        raw = dict(params.get("options") or {}) if isinstance(params.get("options"), dict) else {}
        raw["provider"] = chat.engine.options.provider   # fixé à l'ouverture : claude n'en change pas en route
        await asyncio.to_thread(chat.engine.set_options, _options(raw))
        return {}

    async def account(self, _conn, params):
        """Bouton « Revenir sur le compte » : la conversation quitte le fournisseur (profil API,
        OpenRouter…) et repasse sur l'abonnement Claude, relancée avec --resume au prochain message."""
        chat = self._get(params)
        if chat.claude_sid and codex_engine.is_codex(chat.engine.options.provider):
            if chat.engine.state not in ("idle", "suspended", "stopped"):
                raise rpc.RpcError("occupe", "Codex travaille : attends la fin du tour.")
            await self._back_to_claude(chat)
            self._persist()
        elif await asyncio.to_thread(chat.engine.switch_provider, None):
            chat.fallback = None
            self._record(chat, events.Notice(
                "Retour sur le compte Claude : la conversation reprend sur l'abonnement "
                "au prochain message.", "info"))
            self._persist()
        return {"options": dataclasses.asdict(chat.engine.options)}

    async def progress(self, _conn, params):
        """Avancement d'un chat (en-tête du chat) : null si le réglage est coupé ou rien d'annoncé."""
        chat = self._get(params)
        if not avancement.setting():
            return {"progress": None}
        path = transcript_of(chat.cwd, chat.engine.session_id)
        return {"progress": await asyncio.to_thread(avancement.read, path)}

    async def context(self, _conn, params):
        await asyncio.to_thread(self._get(params).engine.request_context)
        return {}

    async def close(self, conn, params):
        chat = self._get(params)
        if params.get("keep_if_shared") is True:
            others = [c for c in chat.conns if c is not conn and not getattr(c, "closed", False)]
            if others:            # suivi ailleurs (web, téléphone) : on détache seulement cet appareil
                chat.conns.discard(conn)
                return {"closed": False, "devices": len(others)}
        del self.chats[chat.chat_id]
        self._persist()               # fermé exprès : ne sera pas rouvert
        await asyncio.to_thread(chat.engine.stop)
        return {"closed": True}

    async def close_all(self):
        """Arrêt du pont : enregistre les chats (avec ceux qui travaillent) puis les arrête ; le
        fichier d'état reste, pour les rouvrir au démarrage suivant."""
        if not self._closing:
            await asyncio.to_thread(self._refresh_titles)
            self._persist()
            self._closing = True
        if self._watch is not None:
            self._watch.cancel()
        chats, self.chats = list(self.chats.values()), {}
        for chat in chats:
            await asyncio.to_thread(chat.engine.stop)

    # ---- reprise après un redémarrage -------------------------------------------------------

    def state_file(self):
        """Fichier des chats ouverts : un par pont (local ou serveur, et socket écouté)."""
        mode = "local" if getattr(self.bridge, "local", False) else "serveur"
        sock = getattr(self.bridge, "socket_path", None)
        tag = hashlib.sha256(str(sock).encode()).hexdigest()[:12] if sock else "defaut"
        return core.ccs_dir("state") / f"chats-{mode}-{tag}.json"

    def _new_id(self):
        while True:
            chat_id = f"c{self.boot}-{next(self._ids)}"
            if chat_id not in self.chats:
                return chat_id

    async def _wait_ready(self):
        """Pendant le démarrage du pont, attend la reprise des chats (identifiants connus)."""
        if getattr(self.bridge, "preparing", False) and not self._ready.is_set():
            try:
                await asyncio.wait_for(self._ready.wait(), RESTORE_WAIT_S)
            except asyncio.TimeoutError:
                log.warning("reprise des chats trop longue : on répond sans attendre")

    def _snapshot(self):
        out = []
        for chat in self.chats.values():
            try:
                engine = chat.engine
                out.append({"chat_id": chat.chat_id, "cwd": chat.cwd,
                            "session_id": engine.session_id,
                            "options": dataclasses.asdict(engine.options),
                            "busy": bool(chat.working or engine.state in BUSY),
                            "fallback": chat.fallback is not None,
                            "claude_sid": chat.claude_sid, "claude_model": chat.claude_model,
                            "title": chat.title})
            except Exception:       # moteur incomplet (tests) : ce chat n'est pas gardé
                continue
        return out

    def _persist(self):
        """Écrit les chats ouverts s'ils ont changé (fichier supprimé quand il n'y en a plus)."""
        if self._closing:
            return
        snap = self._snapshot()
        if snap == self._saved:
            return
        try:
            path = self.state_file()
            if snap:
                core.atomic_write_json(path, {"version": STATE_VERSION, "chats": snap})
            else:
                path.unlink(missing_ok=True)
            self._saved = snap
        except (OSError, TypeError, ValueError):
            log.warning("chats ouverts impossibles à enregistrer", exc_info=True)

    def _refresh_titles(self):
        for chat in list(self.chats.values()):
            try:
                title = journal_title(transcript_of(chat.cwd, chat.engine.session_id))
            except Exception:
                continue
            if title:
                chat.title = title

    async def persist_pass(self, now=None):
        """Un passage (chaque minute) : titres relus, fichier d'état réécrit s'il a changé."""
        if self.chats:
            await asyncio.to_thread(self._refresh_titles)
        self._persist()

    @staticmethod
    def _entry(raw):
        """Entrée valide du fichier d'état → (chat_id, cwd, session_id, options, busy, title),
        ou None (entrée abîmée, dossier disparu, fournisseur refusé)."""
        if not isinstance(raw, dict):
            return None
        chat_id, cwd, sid = raw.get("chat_id"), raw.get("cwd"), raw.get("session_id")
        if not isinstance(chat_id, str) or not _CHAT_ID.fullmatch(chat_id):
            return None
        if not isinstance(cwd, str) or not os.path.isabs(cwd) or not os.path.isdir(cwd):
            return None
        try:
            safe_path(cwd)
        except Exception:
            return None
        if sid is not None and not (isinstance(sid, str) and _SESSION_ID.fullmatch(sid)):
            return None
        opts = raw.get("options") if isinstance(raw.get("options"), dict) else {}
        fallback = raw.get("fallback")
        if not isinstance(fallback, bool):   # fichier d'avant 1.35.1 : un profil API est un secours
            fallback = _is_api_profile(opts.get("provider"))
        try:
            options = _options(opts)
        except Exception:
            if not fallback:
                return None
            try:                             # secours sans clé utilisable : rouvert sur l'abonnement
                options, fallback = _options({**opts, "provider": None}), False
            except Exception:
                return None
        title = raw.get("title") if isinstance(raw.get("title"), str) else None
        return chat_id, cwd, sid or None, options, raw.get("busy") is True, title, fallback

    async def restore(self):
        """Démarrage du pont : rouvre les chats du fichier d'état, suspendus ; ceux qui
        travaillaient reçoivent « continue »."""
        self._loop = asyncio.get_running_loop()
        try:
            await self._restore()
        finally:
            self._ready.set()

    async def _restore(self):
        data = await asyncio.to_thread(core.load_json, self.state_file())
        items = data.get("chats") if isinstance(data, dict) else None
        if not isinstance(items, list):
            return
        resume = []
        for raw in items:
            entry = self._entry(raw)
            if entry is None or entry[0] in self.chats:
                if entry is None:
                    log.warning("chat d'avant le redémarrage ignoré : %r", raw)
                continue
            chat_id, cwd, sid, options, busy, title, fallback = entry
            boot, n = _CHAT_ID.fullmatch(chat_id).groups()
            if boot == self.boot:         # même tirage (rare) : les nouveaux numéros passent après
                self._ids = itertools.count(max(int(n) + 1, next(self._ids)))
            chat = _Chat(chat_id, cwd)
            chat.title, chat.saved_sid = title, sid
            chat.engine = ChatSession(cwd, session_id=sid, options=options,
                                      on_event=self._on_event(chat), claude=self.claude,
                                      environ=self.environ)
            chat.engine.state = "suspended"       # pas de processus : le prochain message le lance
            if fallback and options.provider:     # secours gardé : retour à l'abonnement possible
                chat.fallback = (options.provider, 0)
                csid = raw.get("claude_sid")
                if isinstance(csid, str) and _SESSION_ID.fullmatch(csid):
                    chat.claude_sid = csid
                    model = raw.get("claude_model")
                    chat.claude_model = model if isinstance(model, str) and model else None
            self.chats[chat_id] = chat
            if busy and sid:
                resume.append(chat)
        log.info("%d chat(s) rouvert(s) après le redémarrage", len(self.chats))
        for chat in resume:
            uid = await asyncio.to_thread(self._send_continue, chat.engine)
            if uid is None:
                self._record(chat, events.Notice(
                    "Pont relancé, mais la relance a échoué : tape « continue ».", "warning"))
                continue
            self._record(chat, chat_engine.UserSent(limit_resume.TEXT, 0, "", uid))
            self._record(chat, events.Notice(RESTORED_NOTE, "info"))
        self._saved = None            # réécrit tel quel (entrées ignorées retirées)
        self._persist()

    # ---- sous-agents -----------------------------------------------------------------------

    @staticmethod
    def _agents_of(chat):
        """Sous-agents du chat (suivis en direct, complétés par le disque). Ceux que le pont n'a pas
        vus lancer, d'avant l'ouverture du chat, sont morts avec l'ancien processus `claude`."""
        return [{k: item[k] for k in ("tool_id", "description", "type", "background",
                                      "state", "started", "summary")}
                for item in ChatHub._agent_items(chat)]

    @staticmethod
    def _agent_items(chat):
        """Sous-agents suivis en direct complétés par le disque ; ceux d'avant l'ouverture du chat
        encore « en cours » sur le disque sont morts avec l'ancien processus : arrêtés."""
        live = chat.agents.items()
        known = {i["tool_id"] for i in live}
        out = subagents.merge(live, subagents.from_transcript(transcript_of(chat.cwd, chat.engine.session_id)))
        for item in out:
            if item["tool_id"] not in known and item["state"] == "running" \
                    and (item["started"] or 0) < chat.opened_at:
                item["state"] = "stopped"
        return out

    async def works(self, _conn, params):
        """Panneau « Travaux » : la conversation (état, moteur, coût de la session) et l'arbre de
        ses sous-agents (imbrication, état, durée, étapes). Relu par les clients pendant que le
        panneau est ouvert."""
        chat = self._get(params)

        def work():
            return subagents.tree(self._agent_items(chat))
        options = chat.engine.options
        return {"state": chat.engine.state, "engine": getattr(chat.engine, "engine", "claude"),
                "provider": getattr(options, "provider", None) or "",
                "model": getattr(options, "model", None) or "", "started": chat.opened_at,
                "cost_usd": round(getattr(chat, "cost_usd", 0.0), 4),
                "running": chat.agents.running(), "agents": await asyncio.to_thread(work)}

    async def agent_log(self, _conn, params):
        """Étapes d'un sous-agent lues dans sa transcription : sa vue reconstruite après un
        rechargement, une reprise ou un compactage."""
        chat = self._get(params)
        tool_id = params.get("tool_id")
        if not isinstance(tool_id, str) or not tool_id:
            raise rpc.RpcError("invalide", "Sous-agent manquant.")

        def work():
            path = transcript_of(chat.cwd, chat.engine.session_id)
            items = subagents.merge(chat.agents.items(), subagents.from_transcript(path))
            item = next((i for i in items if i["tool_id"] == tool_id), None)
            return [events.to_json(ev) for ev in subagents.read_log(path, item)] if item else []
        return {"events": await asyncio.to_thread(work)}

    def _ensure_watch(self):
        """Lance le suivi des transcriptions s'il y a un sous-agent de fond à suivre."""
        if self._watch is not None and not self._watch.done():
            return
        if any(c.tails.wants(c.agents.items()) for c in self.chats.values()):
            self._watch = asyncio.ensure_future(self._watch_agents())

    async def _watch_agents(self):
        """Toutes les WATCH_S secondes, les étapes nouvelles des sous-agents de fond ; s'arrête
        quand il n'y a plus rien à suivre (relancé au prochain lancement)."""
        def poll(chat, items):
            return chat.tails.poll(transcript_of(chat.cwd, chat.engine.session_id), items)
        while True:
            await asyncio.sleep(WATCH_S)
            followed = False
            for chat in list(self.chats.values()):
                items = chat.agents.items()
                if not chat.tails.wants(items):
                    continue
                followed = True
                try:
                    evs = await asyncio.to_thread(poll, chat, items)
                except Exception:          # transcription illisible : nouvel essai au passage suivant
                    evs = []
                for ev in evs:
                    self._record(chat, ev)
            if not followed:
                return

    # ---- mise en veille --------------------------------------------------------------------

    async def suspend_pass(self, now=None):
        """Un passage (chaque minute) : les chats au repos depuis `chat.idle_suspend_min` minutes
        arrêtent leur processus `claude` (le moteur dit lui-même s'il peut : rien en attente)."""
        if not self.chats:
            return
        try:
            minutes = int((await asyncio.to_thread(self._settings)).get("chat", {}).get("idle_suspend_min", 0))
        except (TypeError, ValueError, AttributeError):
            minutes = 0
        if minutes <= 0:
            return
        now = time.time() if now is None else now
        for chat in list(self.chats.values()):
            await asyncio.to_thread(chat.engine.suspend_if_idle, now, minutes * 60)

    # ---- chat bloqué --------------------------------------------------------------------

    @staticmethod
    def _last_activity(chat):
        """Dernier signe de vie d'un chat : ligne de la CLI, envoi, ou événement du fil (étapes
        des sous-agents de fond comprises). Les notes de CCS (`Notice`) ne comptent pas."""
        engine = chat.engine
        times = [getattr(engine, "last_activity", None), getattr(engine, "_activity_at", None)]
        for item in reversed(chat.buf):
            if item.get("event", {}).get("type") != "Notice":
                times.append(item.get("ts"))
                break
        times = [t for t in times if isinstance(t, (int, float)) and t > 0]
        return max(times) if times else None

    @staticmethod
    def _quota_paused(chat, marks):
        """Pause de quota : limite en attente de levée, ou quota d'une IA gratuite épuisé."""
        sid = chat.engine.session_id
        ev = marks.get(sid) if sid else None
        return ((ev is not None and ev.outcome in limit_events.WAITING)
                or chat.follower.limit_seen is not None or chat.quota_hit is not None)

    @staticmethod
    def _send_alert(alert):
        """Avis au bureau et au téléphone (chacun décide : ne pas déranger, interrupteur)."""
        notify.send(alert)
        phone.send(alert, settings.load_settings(), datetime.now(timezone.utc))

    async def stuck_pass(self, now=None):
        """Un passage (chaque minute) : signale, et relance si réglé, les chats censés travailler
        qui ne bougent plus depuis `stuck_chat.minutes` minutes."""
        if not self.chats:
            return
        cfg = stuck_chat.config(await asyncio.to_thread(self._settings))
        if not cfg["enabled"]:
            for chat in self.chats.values():
                chat.stuck.reset()
            return
        ts = time.time() if now is None else now
        marks = None
        for chat in list(self.chats.values()):
            engine = chat.engine
            busy = engine.state == "busy"
            excluded = bool(getattr(engine, "_perms", None))
            if busy and not excluded:
                if marks is None:
                    marks = await asyncio.to_thread(limit_events.load_all)
                excluded = self._quota_paused(chat, marks)
            last = self._last_activity(chat)
            actions = stuck_chat.step(chat.stuck, busy, last, ts, cfg, excluded)
            nudged = False
            if ("nudge",) in actions:
                uid = str(uuidlib.uuid4())
                nudged = await asyncio.to_thread(engine.send, stuck_chat.TEXT, (), uid)
                if nudged:
                    self._record(chat, chat_engine.UserSent(stuck_chat.TEXT, 0, "", uid))
                chat.stuck.absorb(self._last_activity(chat))
            for act in actions:
                if act[0] != "notify":
                    continue
                text = stuck_chat.message(act[1], act[2], nudged)
                self._record(chat, events.Notice(text, "warning"))
                title = f"Chat bloqué : {Path(chat.cwd).name or chat.cwd}"
                alert = Alert(f"bloque:{chat.chat_id}:{int(ts)}", title, text, 1)
                try:
                    await asyncio.to_thread(self.alert_sender, alert)
                except Exception:
                    log.exception("avis de chat bloqué en échec")

    # ---- relance après une limite -------------------------------------------------------

    @staticmethod
    def _send_continue(engine):
        """« continue » si Claude attend un message : au repos (processus en vie) ou suspendu
        (relancé par l'envoi)."""
        uid = str(uuidlib.uuid4())
        if engine.state == "idle":
            return uid if engine.send_if_idle(limit_resume.TEXT) else None
        if engine.state == "suspended":
            return uid if engine.send(limit_resume.TEXT, (), uid) else None
        return None

    async def limits_pass(self, now=None):
        """Un passage (chaque minute) : avance les marqueurs, puis notes et relances de chaque chat."""
        if not self.chats:
            self._limited = False
            return
        cfg = limit_resume.config(await asyncio.to_thread(self._settings))
        await asyncio.to_thread(limit_resume.advance, None, notifier=notify.send)
        marks = await asyncio.to_thread(limit_events.load_all)
        self._limited = any(c.engine.session_id in marks for c in self.chats.values())
        ts = time.time() if now is None else now
        free = None               # un compte Claude libre ? (calculé au besoin)
        for chat in list(self.chats.values()):
            engine = chat.engine
            sid = engine.session_id
            ev = marks.get(sid) if sid else None
            can = engine.state in ("idle", "suspended")
            if cfg["enabled"] and await self._next_link(chat, can, cfg["chain"], ts):
                continue
            if cfg["enabled"] and await self._to_fallback(chat, ev, can, cfg["chain"], ts):
                continue
            if (chat.claude_sid and chat.fallback is not None and can
                    and codex_engine.is_codex(engine.options.provider)
                    and ts - chat.fallback[1] >= FALLBACK_MIN_S):
                if free is None:
                    free = await asyncio.to_thread(limit_resume.any_usable, ts)
                if free:
                    await self._back_to_claude(chat)
                    self._persist()
                    continue
            if chat.fallback is not None and ev is None:   # même en plein tour : pris au prochain message
                if chat.fallback[0] != engine.options.provider:
                    chat.fallback = None           # fournisseur changé à la main
                elif ts - chat.fallback[1] >= FALLBACK_MIN_S:
                    if free is None:
                        free = await asyncio.to_thread(limit_resume.any_usable, ts)
                    if free and await asyncio.to_thread(engine.switch_provider, None):
                        chat.fallback = None
                        self._record(chat, events.Notice(
                            "Un compte Claude est libre : la conversation repasse sur l'abonnement "
                            "au prochain message.", "info"))
            if engine.options.provider is None:
                leave = getattr(engine, "leave_paid_if_idle", None)
                if leave is not None:
                    await asyncio.to_thread(leave)
            actions = await asyncio.to_thread(chat.follower.step, ev, ts,
                                              can, cfg["enabled"], sid, chat.cwd)
            for act in actions:
                if act[0] == "send":
                    uid = await asyncio.to_thread(self._send_continue, engine)
                    if uid is None:
                        self._record(chat, events.Notice(
                            "Limite levée, mais la relance a échoué : tape « continue ».", "warning"))
                        break
                    self._record(chat, chat_engine.UserSent(limit_resume.TEXT, 0, "", uid))
                else:
                    self._record(chat, events.Notice(act[1], act[2]))

    async def _to_fallback(self, chat, ev, can, chain, ts):
        """Limite sans compte libre (marqueur « planned ») et secours prêt : la conversation passe
        sur le premier maillon prêt de la chaîne de secours (IA gratuites d'abord, API payante en
        dernier) et reprend tout de suite. `chain` : liste de maillons (ou un seul nom, ancien
        réglage). Vrai si c'est fait."""
        engine = chat.engine
        if (not chain or ev is None or ev.outcome != "planned" or not can
                or engine.options.provider is not None):
            return False
        typed = chat.follower.typed_at
        if typed is not None and typed > ev.ts:
            return False           # Charles a écrit depuis : on ne relance pas à sa place
        chain = [chain] if isinstance(chain, str) else list(chain)
        name = await asyncio.to_thread(limit_resume.resolve_chain, chain, None, ts)
        if name is None:
            # aucun maillon prêt : avertir si l'API payante est réglée mais sans clé valable
            api = await asyncio.to_thread(limit_resume.resolve_fallback, "api")
            key = ("secours", ev.ts)
            if (key not in chat.follower.shown and "api" in chain
                    and not await asyncio.to_thread(limit_resume.fallback_ready, api)
                    and await asyncio.to_thread(limit_resume.fallback_configured, api)):
                chat.follower.shown.add(key)
                self._record(chat, events.Notice(
                    f"Secours « {api} » indisponible (clé absente ou mal protégée) : "
                    f"« ccs provider key {api} » pour l'enregistrer.", "warning"))
            return False
        if not await asyncio.to_thread(limit_events.consume, ev.session_id, ev.ts):
            return False
        if codex_engine.is_codex(name):
            return await self._to_codex(chat, name, ts, ts)
        await asyncio.to_thread(engine.switch_provider, name)
        chat.fallback = (name, ts)
        chat.quota_hit = None
        uid = str(uuidlib.uuid4())   # `send` relance le processus chez le secours (`--resume`)
        if not await asyncio.to_thread(engine.send, limit_resume.TEXT, (), uid):
            self._record(chat, events.Notice(
                f"Passée sur « {name} », mais la relance a échoué : tape « continue ».", "warning"))
            return True
        self._record(chat, chat_engine.UserSent(limit_resume.TEXT, 0, "", uid))
        self._record(chat, events.Notice(
            f"Limite atteinte et aucun compte libre : la conversation continue sur « {name} » "
            f"({_billing(name)}). Retour à l'abonnement dès qu'un compte se libère.", "warning"))
        return True

    async def _next_link(self, chat, can, chain, ts):
        """Quota d'une IA gratuite épuisé en fin de tour (`chat.quota_hit`) : le fournisseur est
        noté épuisé (`free_quota`), puis, si la conversation y était passée en secours, elle passe
        au maillon suivant de la chaîne et reprend. Vrai si elle a été relancée."""
        hit = chat.quota_hit
        if hit is None:
            return False
        engine = chat.engine
        current = engine.options.provider
        if not free_quota.is_free(current):
            chat.quota_hit = None          # fournisseur changé entre-temps
            return False
        if not can:
            return False                   # tour en cours : au prochain passage
        chat.quota_hit = None
        hit_ts, text = hit
        until = await asyncio.to_thread(free_quota.exhausted_until, current, ts)
        if until is None:                  # le proxy OpenAI l'a peut-être déjà noté
            until = await asyncio.to_thread(
                free_quota.mark, current, free_quota.until_from_text(text, ts), text, ts)
        when = time.strftime("%H:%M", time.localtime(until))
        if chat.fallback is None:          # choisi à la main : seulement prévenir
            self._record(chat, events.Notice(
                f"Quota gratuit de « {current} » épuisé jusqu'à {when} : choisis un autre "
                "fournisseur ou attends.", "warning"))
            return False
        chain = [chain] if isinstance(chain, str) else list(chain or ())
        nxt = await asyncio.to_thread(limit_resume.resolve_chain, chain, current, ts)
        if nxt is None:
            self._record(chat, events.Notice(
                f"Quota gratuit de « {current} » épuisé jusqu'à {when}, et plus aucun secours "
                "prêt : retour à l'abonnement dès qu'un compte se libère.", "warning"))
            return False
        typed = chat.follower.typed_at
        if typed is not None and typed > hit_ts:
            return False           # Charles a écrit depuis : on ne relance pas à sa place
        if codex_engine.is_codex(nxt):
            return await self._to_codex(chat, nxt, chat.fallback[1], ts)
        await asyncio.to_thread(engine.switch_provider, nxt)
        await asyncio.to_thread(engine.switch_provider, nxt)
        chat.fallback = (nxt, chat.fallback[1])   # même départ : le retour à l'abonnement suit
        uid = str(uuidlib.uuid4())
        if not await asyncio.to_thread(engine.send, limit_resume.TEXT, (), uid):
            self._record(chat, events.Notice(
                f"Passée sur « {nxt} », mais la relance a échoué : tape « continue ».", "warning"))
            return True
        self._record(chat, chat_engine.UserSent(limit_resume.TEXT, 0, "", uid))
        self._record(chat, events.Notice(
            f"Quota gratuit de « {current} » épuisé jusqu'à {when} : la conversation continue "
            f"sur « {nxt} » ({_billing(nxt)}). Retour à l'abonnement dès qu'un compte se libère.",
            "warning"))
        return True

    def _new_engine(self, chat, session_id, options):
        engine = ChatSession(chat.cwd, session_id=session_id, options=options,
                             on_event=self._on_event(chat), claude=self.claude, environ=self.environ)
        engine.state = "suspended"        # pas de processus : le prochain envoi le lance
        return engine

    async def _to_codex(self, chat, name, since, ts):
        """Secours sur Codex : le fil Claude ne se reprend pas chez Codex, un nouveau fil Codex
        reçoit le contexte récent de la conversation (`codex_relay.handover`) et continue. La
        conversation Claude est gardée (`claude_sid`) pour le retour. Vrai si c'est fait."""
        old = chat.engine
        sid = old.session_id
        path = transcript_of(chat.cwd, sid)
        try:
            msgs = await asyncio.to_thread(preview.read_messages, path, 200, False) if path else []
        except Exception:
            log.warning("conversation Claude illisible pour le passage sur Codex", exc_info=True)
            msgs = []
        try:
            new = self._new_engine(chat, None, dataclasses.replace(old.options, provider=name, model=None))
        except Exception:
            log.warning("moteur Codex impossible à créer", exc_info=True)
            self._record(chat, events.Notice(
                f"Limite atteinte, mais « {name} » n'a pas pu démarrer : tape « continue » plus tard.",
                "warning"))
            return False
        await asyncio.to_thread(old.stop)
        chat.engine = new
        if old.options.provider is None or not chat.claude_sid:
            chat.claude_sid = sid
            chat.claude_model = old.options.model if old.options.provider is None else chat.claude_model
        chat.fallback = (name, since)
        chat.quota_hit = None
        chat.handover_seq = chat.seq
        text = codex_relay.handover(msgs, chat.cwd)
        uid = str(uuidlib.uuid4())
        if not await asyncio.to_thread(new.send, text, (), uid):
            self._record(chat, events.Notice(
                f"Passée sur « {name} », mais la relance a échoué : tape « continue ».", "warning"))
            self._persist()
            return True
        self._record(chat, chat_engine.UserSent(codex_relay.SHOWN_HANDOVER, 0, "", uid))
        self._record(chat, events.Notice(
            "Limite Claude atteinte et aucun compte libre : la conversation continue sur Codex "
            "(abonnement ChatGPT), qui a reçu le contexte récent. Retour sur Claude dès qu'un "
            "compte se libère, avec le résumé de ce que Codex a fait.", "warning"))
        self._persist()
        return True

    async def _back_to_claude(self, chat):
        """Retour du secours Codex : la conversation Claude d'origine est rouverte (`--resume`) et
        son prochain message commence par ce que Codex a fait entre-temps."""
        old = chat.engine
        digest = codex_relay.digest(list(chat.buf), chat.handover_seq)
        options = dataclasses.replace(old.options, provider=None, model=chat.claude_model)
        await asyncio.to_thread(old.stop)
        chat.engine = self._new_engine(chat, chat.claude_sid, options)
        chat.pending_prefix = codex_relay.back(digest)
        chat.claude_sid = chat.claude_model = None
        chat.fallback = None
        self._record(chat, events.Notice(
            "Un compte Claude est libre : la conversation repasse sur Claude au prochain message, "
            "avec le résumé de ce que Codex a fait.", "info"))

    @staticmethod
    def _settings():
        try:
            return settings.load_settings()
        except Exception:
            return {}

    # ---- étiquettes ----------------------------------------------------------------------

    async def tags(self, _conn, params):
        """Messages étiquetés d'une conversation, et les étiquettes déjà utilisées ailleurs."""
        sid = params.get("session_id")
        if not message_tags.valid_session(sid):
            raise rpc.RpcError("invalide", "Conversation inconnue.")
        msgs, known = await asyncio.to_thread(
            lambda: (message_tags.load(sid), message_tags.known_tags()))
        return {"messages": msgs, "known": known}

    async def tag(self, _conn, params):
        """Pose (ou retire, liste vide) les étiquettes d'un message ; les appareils connectés
        reçoivent `chat.tags` et mettent leur fil à jour."""
        sid, msg_id, tags = params.get("session_id"), params.get("msg_id"), params.get("tags")
        if not message_tags.valid_session(sid) or not message_tags.valid_message(msg_id) \
                or not isinstance(tags, list):
            raise rpc.RpcError("invalide", "Étiquettes invalides.")
        text, role = params.get("text"), params.get("role")
        entry = await asyncio.to_thread(
            message_tags.set_tags, sid, msg_id, tags, text if isinstance(text, str) else "",
            role if isinstance(role, str) else "")
        await self.bridge.broadcast("chat.tags", {"session_id": sid, "msg_id": msg_id, "entry": entry})
        return {"entry": entry}

    async def render(self, _conn, params):
        text = params.get("markdown")
        if not isinstance(text, str):
            raise rpc.RpcError("invalide", "Texte manquant.")
        return {"html": markdown_render.to_html(text)}
