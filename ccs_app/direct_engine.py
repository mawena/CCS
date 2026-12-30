"""Mode direct : un chat CCS mené par un modèle local d'Ollama, sans Claude Code.

Même interface que `chat_engine.ChatSession` et mêmes événements (`chat_protocol`) que les autres
moteurs : les appareils affichent un chat direct comme un chat Claude.

Différences avec Claude Code :
- le message part tel quel au modèle, avec une consigne de quelques lignes au lieu des dizaines de
  milliers de jetons de Claude Code : un petit modèle local répond en moins d'une seconde ;
- aucun outil : le modèle ne lit ni n'écrit de fichier et ne lance pas de commande ;
- pas de processus : une requête HTTP par message ; un message envoyé pendant une réponse attend ;
- rien ne sort de la machine et rien n'est facturé. Jamais dans la chaîne de secours.
"""

import base64
import collections
import http.client
import json
import logging
import socket
import threading
import time
import uuid as uuidlib
from urllib.parse import urlsplit

from . import chat_protocol as proto, direct_history as history, providers
from .chat_engine import ContextUsage, StateChanged
from .chat_options import ChatOptions

log = logging.getLogger(__name__)

ENGINE = "direct"
PROBE_TIMEOUT_S = 1.5
PROBE_TTL_S = 15.0
READ_TIMEOUT_S = 600        # premier mot : le modèle peut devoir être chargé depuis le disque
HISTORY_MAX = 400           # messages renvoyés au modèle ; Ollama coupe ensuite à sa fenêtre
SYSTEM = ("Tu es un assistant qui discute dans l'application CCS. Réponds dans la langue de "
          "l'utilisateur, simplement et sans détour. Tu n'as accès ni aux fichiers, ni à internet, "
          "ni à des outils : si on te le demande, dis-le.")

_lock = threading.Lock()
_probes = {}                # base_url -> (instant, modèles [(nom, capacités)], ou None si injoignable)


class DirectError(Exception):
    """Ollama injoignable, ou réponse en erreur (texte montré à l'utilisateur)."""


def is_direct(provider):
    """Vrai si le fournisseur (nom) fait tourner le mode direct."""
    if not provider:
        return False
    try:
        return providers.get(provider).engine == ENGINE
    except (ValueError, KeyError):
        return False


# ------------------------------------------------------------------ Ollama

def _connect(base_url, timeout):
    u = urlsplit(base_url)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return cls(u.hostname, u.port, timeout=timeout), u.path.rstrip("/")


def _get(base_url, path, timeout=PROBE_TIMEOUT_S):
    conn, root = _connect(base_url, timeout)
    try:
        conn.request("GET", root + path)
        r = conn.getresponse()
        data = json.loads(r.read(5_000_000))
        if r.status != 200 or not isinstance(data, dict):
            raise ValueError(f"réponse {r.status}")
        return data
    finally:
        conn.close()


def probe(base_url, force=False):
    """Modèles de conversation installés [(nom, capacités)], du plus récent au plus ancien ; None si
    Ollama ne répond pas. Gardé PROBE_TTL_S secondes."""
    now = time.monotonic()
    with _lock:
        hit = _probes.get(base_url)
    if hit and not force and now - hit[0] < PROBE_TTL_S:
        return hit[1]
    try:
        found = [(str(m["name"]), tuple(m.get("capabilities") or ()))
                 for m in _get(base_url, "/api/tags").get("models") or ()
                 if isinstance(m, dict) and m.get("name")]
        found = [m for m in found if not m[1] or "completion" in m[1]]
    except (OSError, ValueError, http.client.HTTPException):
        found = None
    with _lock:
        _probes[base_url] = (now, found)
    return found


def problem(provider):
    """Ce qui empêche d'ouvrir un chat direct (texte), ou None."""
    found = probe(provider.base_url)
    if found is None:
        return "Ollama ne répond pas sur cette machine"
    if not found:
        return "aucun modèle installé dans Ollama (« ollama pull <modèle> »)"
    return None


def models(provider):
    """[(libellé, modèle)] : ceux de la configuration, sinon ceux qu'Ollama a sur cette machine."""
    return list(provider.models) or [(name, name) for name, _caps in probe(provider.base_url) or ()]


def _usage(done, model):
    def n(key):
        value = done.get(key)
        return value if isinstance(value, int) and value > 0 else 0
    read, out = n("prompt_eval_count"), n("eval_count")
    if not (read or out):
        return {}
    return {"input": read, "cache_read": 0, "cache_write": 0, "output": out, "cost_usd": 0.0,
            "context": read + out, "model": model}


# ------------------------------------------------------------------ session

class _Turn:
    """Une réponse en cours : la connexion, pour pouvoir la couper."""

    def __init__(self):
        self.sock = None
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        sock = self.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class DirectSession:
    """Chat direct : même interface que `ChatSession` (voir le module)."""

    engine = ENGINE
    pid = None

    def __init__(self, cwd, session_id=None, options=None, on_event=None, environ=None,
                 clock=time.time, auto_clear=None):
        self.cwd = str(cwd)
        self.session_id = session_id
        self.options = options or ChatOptions(provider=ENGINE)
        self.on_event = on_event
        self.auto_clear = auto_clear
        self._clock = clock
        self.state = "stopped"
        self.started_at = None
        self.last_activity = clock()
        self.effort = None
        self._turn = None
        self._lock = threading.RLock()
        self._queue = collections.deque()     # messages envoyés pendant une réponse
        self._last_context = 0
        self._window = 0

    # -------------------------------------------------------------- état

    def _emit(self, ev):
        if self.on_event:
            try:
                self.on_event(ev)
            except Exception:
                log.exception("on_event a levé")

    def _set_state(self, state):
        with self._lock:
            if state == self.state:
                return
            self.state = state
        self._emit(StateChanged(state))

    def _provider(self):
        return providers.get(self.options.provider or ENGINE)

    def _model(self, provider):
        if self.options.model:
            return self.options.model
        if provider.default_model:
            return provider.default_model
        found = probe(provider.base_url)
        if not found:
            raise DirectError(problem(provider) or "Aucun modèle.")
        return found[0][0]

    # -------------------------------------------------------------- tour

    def _run(self, text, images, uid):
        """Lance une réponse (verrou pris)."""
        fresh = not self.session_id
        if fresh:
            self.session_id = str(uuidlib.uuid4())
        self.started_at = self.last_activity = self._clock()
        turn = self._turn = _Turn()
        threading.Thread(target=self._answer, args=(turn, text, images, uid or str(uuidlib.uuid4())),
                         name="ccs-direct", daemon=True).start()
        self._set_state("busy")
        return True

    def _answer(self, turn, text, images, uid):
        sid, name = self.session_id, self.options.provider or ENGINE
        reply_id, said, done, error, model = str(uuidlib.uuid4()), [], {}, "", ""
        try:
            content = [{"type": "text", "text": text}]
            for media_type, data in images or ():
                content.append({"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                            "data": base64.b64encode(data).decode("ascii")}})
            history.add(sid, self.cwd, name, "user", content, uid)
            provider = self._provider()
            model = self._model(provider)
            self._emit(proto.Init(sid, model, self.options.rights or "manual"))
            if images and not self._sees(provider, model):
                raise DirectError(f"« {model} » ne sait pas lire les images.")
            for piece in self._stream(turn, provider, model, sid, done):
                said.append(piece)
                self._emit(proto.TextDelta(reply_id, 0, piece))
        except DirectError as e:
            error = str(e)
        except (OSError, ValueError, http.client.HTTPException) as e:
            log.info("mode direct : %s", e)
            error = "" if turn.cancelled else f"Ollama ne répond pas ou a coupé la réponse ({e})."
        except Exception as e:
            log.exception("mode direct : tour perdu")
            error = f"Erreur du mode direct : {e}"
        reply = "".join(said)
        if reply.strip():                     # réponse coupée comprise : elle reste dans la conversation
            try:
                history.add(sid, self.cwd, name, "assistant", [{"type": "text", "text": reply}], reply_id, model)
            except OSError as e:
                log.warning("journal du mode direct : %s", e)
            self._emit(proto.AssistantText(reply_id, reply))
        self._finish(turn, done, error, model)

    @staticmethod
    def _sees(provider, model):
        caps = dict(probe(provider.base_url) or ()).get(model) or ()
        return not caps or "vision" in caps   # capacités inconnues : Ollama tranchera

    def _stream(self, turn, provider, model, sid, done):
        """Morceaux de la réponse ; `done` reçoit la dernière ligne (compteurs)."""
        body = json.dumps({
            "model": model, "stream": True, "think": False,      # la réflexion prend des minutes ici
            "messages": [{"role": "system", "content": SYSTEM}, *history.messages(sid)[-HISTORY_MAX:]]})
        conn, root = _connect(provider.base_url, READ_TIMEOUT_S)
        try:
            conn.connect()
            turn.sock = conn.sock             # gardé : http.client l'oublie une fois la réponse ouverte
            if turn.cancelled:
                return
            conn.request("POST", root + "/api/chat", body=body.encode(),
                         headers={"Content-Type": "application/json"})
            r = conn.getresponse()
            for raw in r:
                if turn.cancelled:
                    return
                self.last_activity = self._clock()
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                if d.get("error"):
                    raise DirectError(f"Ollama : {d['error']}")
                piece = (d.get("message") or {}).get("content")
                if piece:
                    yield piece
                if d.get("done"):
                    done.update(d)
                    return
            if r.status != 200:
                raise DirectError(f"Ollama a répondu {r.status}.")
            if not turn.cancelled:
                raise DirectError("Ollama a coupé la réponse avant la fin.")
        finally:
            turn.sock = None
            conn.close()

    def _finish(self, turn, done, error, model):
        with self._lock:
            if turn is not self._turn:        # chat arrêté ou vidé entre-temps
                return
        usage = _usage(done, model)
        if usage:
            self._last_context = usage["context"]
            self._window = self._read_window(model) or self._window
        if turn.cancelled:
            self._emit(proto.TurnResult(ok=False, subtype="error_during_execution", interrupted=True))
        elif error:
            self._emit(proto.TurnResult(ok=False, subtype="error_during_execution", text=error))
        else:
            self._emit(proto.TurnResult(ok=True, subtype="success", usage=usage,
                                        context_window=self._window or None))
        self.request_context()
        with self._lock:
            if turn is not self._turn:
                return
            self._turn = None
            if self._queue:
                self._run(*self._queue.popleft())
                return
        self._set_state("idle")

    def _read_window(self, model):
        """Taille du contexte avec laquelle Ollama a chargé le modèle (0 si inconnue)."""
        try:
            for m in _get(self._provider().base_url, "/api/ps").get("models") or ():
                if model in (m.get("name"), m.get("model")):
                    return int(m.get("context_length") or 0)
        except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
            pass
        return 0

    # --------------------------------------------------------------- API

    def send(self, text, images=(), uuid=None):
        """Envoie un message : réponse tout de suite, ou après celle en cours."""
        command = text.strip() if not images else ""
        if command == "/clear":
            return self.request_clear()
        if command.split(" ")[0] == "/compact":
            self._emit(proto.LocalCommand("Rien à compacter en mode direct : les plus vieux messages "
                                          "sortent seuls de la mémoire du modèle. /clear repart à vide."))
            return True
        with self._lock:
            item = (text, list(images or ()), uuid)
            if self._turn is not None:
                self._queue.append(item)
                return True
            return self._run(*item)

    def send_if_idle(self, text):
        """Envois automatiques de CCS (compactage, relance) : sans objet pour une commande."""
        with self._lock:
            if self._turn is not None or text.strip().startswith("/"):
                return False
            return self._run(text, [], None)

    def interrupt(self):
        with self._lock:
            turn = self._turn
            self._queue.clear()
        if turn is None:
            return False
        turn.cancel()
        return True

    def stop(self, grace_s=5):
        with self._lock:
            turn, self._turn = self._turn, None
            self._queue.clear()
        if turn is not None:
            turn.cancel()
        self._set_state("stopped")

    def wake(self):
        with self._lock:
            if self._turn is None:
                self._set_state("idle")
        return True

    def suspend_if_idle(self, now, idle_s):
        return False      # pas de processus ; Ollama décharge lui-même le modèle inutilisé

    def stop_task(self, task_id):
        return False

    def answer(self, request_id, decision, message=""):
        return False

    def answer_questions(self, request_id, answers):
        return False

    def set_options(self, options):
        with self._lock:
            self.options = options

    def switch_provider(self, provider):
        """Un chat direct ne change pas de moteur en route (conversation tenue par CCS)."""
        return False

    def leave_paid_if_idle(self):
        return False

    def background_finished(self, tool_id):
        pass

    def request_context(self):
        if not (self._last_context and self._window):
            return False
        pct = min(100, round(100 * self._last_context / self._window))
        self._emit(ContextUsage(pct, self._last_context, self._window))
        return True

    def request_clear(self):
        """`/clear` : le prochain message ouvre une nouvelle conversation."""
        with self._lock:
            if self._turn is not None:
                return False
            self.session_id = None
            self._last_context = 0
        self._emit(proto.ConversationReset("", "manual"))
        return True


def ask(provider, model=None, text="Réponds seulement : ok"):
    """Un échange sans conversation (`ccs provider test`) : (réussi, texte)."""
    problem_text = problem(provider)
    if problem_text:
        return False, problem_text
    model = model or provider.default_model or probe(provider.base_url)[0][0]
    conn, root = _connect(provider.base_url, READ_TIMEOUT_S)
    try:
        conn.request("POST", root + "/api/chat", body=json.dumps({
            "model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": text}]}).encode(),
            headers={"Content-Type": "application/json"})
        d = json.loads(conn.getresponse().read())
        if d.get("error"):
            return False, str(d["error"])
        return True, str((d.get("message") or {}).get("content") or "").strip()
    except (OSError, ValueError, AttributeError, http.client.HTTPException) as e:
        return False, f"Ollama ne répond pas ({e})"
    finally:
        conn.close()
