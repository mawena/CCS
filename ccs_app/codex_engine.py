"""Moteur Codex : un chat CCS mené par `codex exec --json` (ChatGPT) au lieu de `claude -p`.

Même interface que `chat_engine.ChatSession` (le pont et le bureau ne voient pas la différence)
et mêmes événements (`chat_protocol`) : les appareils (web, Android, iPhone, Windows, bureau)
affichent un chat Codex comme un chat Claude, sans rien changer chez eux.

Différences avec Claude :
- un processus par message (`codex exec`, puis `codex exec resume <fil>`), pas de processus
  qui vit entre deux messages ; un message envoyé pendant un tour attend la fin du tour ;
- pas de demande d'autorisation outil par outil : les droits du chat choisissent le bac à sable
  (« Demander » et « Plan » : lecture seule ; « Modifications acceptées » : écriture dans le
  projet ; « Tout autoriser » : sans bac à sable) ;
- l'abonnement ChatGPT paie : coût 0 $, seuls les jetons sont comptés.

Événements de `codex exec --json` (JSONL) : `thread.started {thread_id}`, `turn.started`,
`item.started|updated|completed {item: {id, type, …}}`, `turn.completed {usage}`,
`turn.failed {error}`, `error {message}`.
"""

import collections
import json
import uuid
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time

from . import chat_protocol as proto, providers
from .chat_engine import (RICH_HINT, STDERR_LINES, ContextUsage, ProcessExited, StateChanged,
                          ChatSession)
from .chat_options import ChatOptions

log = logging.getLogger(__name__)

ENGINE = "codex"
AUTH_FILE = "~/.codex/auth.json"
# Droits du chat → bac à sable de Codex
SANDBOX = {"manual": "read-only", "plan": "read-only", "default": "read-only",
           "acceptEdits": "workspace-write", "auto": "workspace-write", "dontAsk": "workspace-write"}
BYPASS = "bypassPermissions"
LIMIT_WORDS = ("usage limit", "rate limit", "too many requests", "quota", "429")
CONTEXT_WINDOW = 272_000   # fenêtre des modèles GPT-6 (`codex debug models`) : jauge du contexte
IMAGE_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


def codex_bin():
    return shutil.which("codex") or os.path.expanduser("~/.local/bin/codex")


def is_codex(provider):
    """Vrai si le fournisseur (nom) fait tourner le moteur Codex."""
    if not provider:
        return False
    try:
        return providers.get(provider).engine == ENGINE
    except (ValueError, KeyError):
        return False


def make_session(cwd, session_id=None, options=None, on_event=None, claude=None, environ=None,
                 **kw):
    """Moteur du chat selon le fournisseur : Codex, mode direct ou Claude (`ChatSession`)."""
    options = options or ChatOptions()
    from . import direct_engine
    if direct_engine.is_direct(options.provider):
        return direct_engine.DirectSession(cwd, session_id=session_id, options=options, on_event=on_event,
                                           environ=environ, **kw)
    if is_codex(options.provider):
        return CodexSession(cwd, session_id=session_id, options=options, on_event=on_event,
                            environ=environ, **kw)
    return ChatSession(cwd, session_id=session_id, options=options, on_event=on_event,
                       claude=claude, environ=environ, **kw)


def _usage(u, model):
    """Usage d'un tour au format de `token_use.turn_usage` (OpenAI : `input_tokens` inclut le
    cache)."""
    if not isinstance(u, dict):
        return {}
    def n(key):
        try:
            return max(0, int(u.get(key) or 0))
        except (TypeError, ValueError):
            return 0
    total_in, cached, out = n("input_tokens"), n("cached_input_tokens"), n("output_tokens")
    if not (total_in or out):
        return {}
    res = {"input": max(0, total_in - cached), "cache_read": cached, "cache_write": 0,
           "output": out, "cost_usd": 0.0, "context": total_in + out}
    if model:
        res["model"] = model
    return res


def _limit(text):
    low = (text or "").casefold()
    return any(w in low for w in LIMIT_WORDS)


def _auth(text):
    low = text.lower()
    return "sign in again" in low or "401" in low or "log out" in low


class Translator:
    """Traduit les lignes de `codex exec --json` en événements `chat_protocol`. Sans état
    partagé : un par processus."""

    def __init__(self, model="", rights="manual"):
        self.model = model or ""
        self.rights = rights
        self.thread_id = None
        # Codex numérote ses items « item_0 » à chaque tour : sans préfixe propre au tour, les clients
        # (iPhone, web) prennent la réponse suivante pour la mise à jour de la première bulle.
        self._tour = uuid.uuid4().hex[:8]
        self._text = {}        # id d'item agent_message → texte déjà transmis
        self._started = set()  # items outil déjà annoncés (ToolUse)
        self.last_usage = {}
        self.finished = False  # turn.completed ou turn.failed reçu

    def line(self, line):
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        if not isinstance(ev, dict):
            return []
        kind = ev.get("type")
        if kind == "thread.started":
            self.thread_id = str(ev.get("thread_id") or "") or None
            return [proto.Init(self.thread_id or "", self.model, self.rights)]
        if kind in ("item.started", "item.updated", "item.completed"):
            item = ev.get("item") if isinstance(ev.get("item"), dict) else {}
            return self._item(kind.split(".", 1)[1], item)
        if kind == "turn.completed":
            self.finished = True
            self.last_usage = _usage(ev.get("usage"), self.model)
            return [proto.TurnResult(ok=True, subtype="success", context_window=CONTEXT_WINDOW,
                                     usage=self.last_usage)]
        if kind == "turn.failed":
            self.finished = True
            err = ev.get("error") if isinstance(ev.get("error"), dict) else {}
            text = str(err.get("message") or "Codex : le tour a échoué.")
            if _auth(text):
                text += "\nCodex n'est plus connecté : lancer « codex login » sur une machine (ccs sync le partage)."
            return [proto.TurnResult(ok=False, subtype="error_during_execution", text=text,
                                     is_limit=_limit(text))]
        if kind == "error":
            return [proto.Unknown({"type": "codex_error", "message": str(ev.get("message") or "")})]
        return []

    def _item(self, phase, item):
        iid = f"{self._tour}-{item.get('id') or ''}"
        kind = item.get("type") or item.get("item_type")
        if kind == "agent_message":
            text = str(item.get("text") or "")
            sent = self._text.get(iid, "")
            if phase == "completed":
                self._text.pop(iid, None)
                return [proto.AssistantText(iid, text)] if text else []
            if text.startswith(sent) and len(text) > len(sent):
                self._text[iid] = text
                return [proto.TextDelta(iid, 0, text[len(sent):])]
            return []
        if kind == "reasoning":
            return [proto.Thinking(iid)] if phase == "started" else []
        if kind == "todo_list":
            items = tuple((str(t.get("text") or ""), "completed" if t.get("completed") else "pending")
                          for t in item.get("items") or () if isinstance(t, dict))
            return [proto.Todos(items)]
        if kind == "error":
            if "code mode" in str(item.get("message") or "").lower():
                return []   # avertissement de démarrage du CLI, sans effet sur le tour
            return [proto.AssistantText(iid, "⚠ " + str(item.get("message") or ""))]
        tool = self._tool(kind, item)
        if tool is None:
            return []
        name, tool_input = tool
        out = []
        if iid not in self._started:
            self._started.add(iid)
            out.append(proto.ToolUse(iid, name, tool_input))
        if phase == "completed":
            self._started.discard(iid)
            text, is_error = self._result(kind, item)
            out.append(proto.ToolResult(iid, text, is_error))
        return out

    @staticmethod
    def _tool(kind, item):
        if kind == "command_execution":
            return "Bash", {"command": str(item.get("command") or "")}
        if kind == "file_change":
            changes = [c for c in item.get("changes") or () if isinstance(c, dict)]
            paths = [str(c.get("path") or "") for c in changes]
            return "Edit", {"file_path": paths[0] if len(paths) == 1 else ", ".join(paths),
                            "changes": [{"path": str(c.get("path") or ""), "kind": str(c.get("kind") or "")}
                                        for c in changes]}
        if kind == "mcp_tool_call":
            args = item.get("arguments")
            return (f"mcp__{item.get('server') or '?'}__{item.get('tool') or '?'}",
                    args if isinstance(args, dict) else {})
        if kind == "web_search":
            return "WebSearch", {"query": str(item.get("query") or "")}
        if kind in ("collab_tool_call", "subagent", "agent"):
            return "Agent", {"description": str(item.get("prompt") or item.get("description") or "")[:200]}
        return None

    @staticmethod
    def _result(kind, item):
        failed = item.get("status") in ("failed", "declined")
        if kind == "command_execution":
            code = item.get("exit_code")
            text = str(item.get("aggregated_output") or "")
            return text or (f"(code {code})" if code is not None else ""), failed or bool(code)
        if kind == "file_change":
            lines = [f"{c.get('kind') or 'update'} {c.get('path') or ''}"
                     for c in item.get("changes") or () if isinstance(c, dict)]
            return "\n".join(lines), failed
        if kind == "mcp_tool_call":
            err = item.get("error")
            if err:
                return str(err.get("message") if isinstance(err, dict) else err), True
            result = item.get("result")
            return (json.dumps(result, ensure_ascii=False)[:20000] if result is not None else ""), failed
        return "", failed


class CodexSession:
    """Chat Codex : même interface que `ChatSession` (voir le module)."""

    engine = ENGINE

    def __init__(self, cwd, session_id=None, options=None, on_event=None, codex=None,
                 environ=None, clock=time.time, auto_clear=None):
        self.cwd = str(cwd)
        self.session_id = session_id          # identifiant du fil Codex (thread_id)
        self.options = options or ChatOptions(provider="codex")
        self.on_event = on_event
        self.auto_clear = auto_clear
        self._codex = codex
        self._environ = environ
        self._clock = clock
        self.state = "stopped"
        self.pid = None
        self.started_at = None
        self.last_activity = clock()
        self.effort = self.options.effort
        self._proc = None
        self._lock = threading.RLock()
        self._queue = collections.deque()     # messages envoyés pendant un tour
        self._requested_stop = False
        self._last_context = 0

    # ------------------------------------------------------------------ état

    def _emit(self, ev):
        if self.on_event:
            try:
                self.on_event(ev)
            except Exception:
                log.exception("on_event a levé")

    def _set_state(self, state, proc=None):
        with self._lock:
            if proc is not None and proc is not self._proc:
                return
            if state == self.state:
                return
            self.state = state
        self._emit(StateChanged(state))

    def _model(self):
        model = self.options.model
        if model and not providers.codex_model_ok(model):
            model = None   # refusé pour ce compte ChatGPT (ancien défaut, autre offre) : le défaut
        if not model:
            try:
                model = providers.get(self.options.provider or "codex").default_model
            except (ValueError, KeyError):
                model = None
        return model

    # ------------------------------------------------------------- lancement

    def _argv(self, images):
        argv = [self._codex or codex_bin(), "exec"]
        if self.session_id:
            argv.append("resume")
        argv += ["--json", "--skip-git-repo-check"]
        rights = self.options.rights or "manual"
        if rights == BYPASS:
            argv.append("--dangerously-bypass-approvals-and-sandbox")
        elif self.session_id:      # `resume` n'a pas -s : par la configuration
            argv += ["-c", f'sandbox_mode="{SANDBOX.get(rights, "read-only")}"']
        else:
            argv += ["-s", SANDBOX.get(rights, "read-only")]
        model = self._model()
        if model:
            argv += ["-m", model]
        if self.options.ultracode:     # délégation automatique des tâches (sous-agents)
            argv += ["-c", 'model_reasoning_effort="ultra"']
        elif self.options.effort in ("low", "medium", "high", "xhigh", "max"):
            argv += ["-c", f'model_reasoning_effort="{self.options.effort}"']
        argv += ["-c", "developer_instructions=" + json.dumps(RICH_HINT, ensure_ascii=False)]
        for path in images:
            argv += ["-i", path]
        if self.session_id:
            argv.append(self.session_id)
        else:
            argv += ["-C", self.cwd]
        argv.append("-")           # le message arrive par stdin (pas de limite de longueur)
        return argv

    def _env(self):
        from .terminal import SESSION_VARS
        from . import task_runner
        env = dict(self._environ) if self._environ is not None else task_runner.environment()
        for v in SESSION_VARS:
            env.pop(v, None)
        env.pop("OPENAI_API_KEY", None)   # l'abonnement ChatGPT, pas une clé d'API facturée
        return env

    @staticmethod
    def _image_files(images, folder):
        paths = []
        for i, (media_type, data) in enumerate(images or ()):
            path = os.path.join(folder, f"image{i}{IMAGE_EXT.get(media_type, '.png')}")
            with open(path, "wb") as f:
                f.write(data)
            paths.append(path)
        return paths

    def _run(self, text, images):
        """Lance un tour (verrou pris). Faux, avec ProcessExited, si impossible."""
        self._set_state("starting")
        folder = tempfile.mkdtemp(prefix="ccs-codex-") if images else None
        try:
            paths = self._image_files(images, folder) if folder else []
            proc = subprocess.Popen(self._argv(paths), cwd=self.cwd, env=self._env(),
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, bufsize=0)
        except OSError as e:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            self._set_state("stopped")
            self._emit(ProcessExited(127, f"Impossible de lancer codex : {e}"))
            return False
        self._proc, self.pid = proc, proc.pid
        self.started_at = self.last_activity = self._clock()
        self._requested_stop = False
        self._set_state("busy")
        tr = Translator(self._model() or "", self.options.rights or "manual")
        tail = collections.deque(maxlen=STDERR_LINES)
        err = threading.Thread(target=ChatSession._read_stderr, args=(proc, tail), daemon=True)
        out = threading.Thread(target=self._read, args=(proc, tr, tail, err, folder), daemon=True)
        err.start()
        out.start()
        threading.Thread(target=self._feed, args=(proc, text), daemon=True).start()
        return True

    @staticmethod
    def _feed(proc, text):
        try:
            proc.stdin.write(text.encode("utf-8"))
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    def _read(self, proc, tr, tail, err_thread, folder):
        try:
            for raw in iter(proc.stdout.readline, b""):
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                self.last_activity = self._clock()
                try:
                    evs = tr.line(line)
                except Exception:
                    log.exception("codex : ligne ignorée")
                    continue
                for ev in evs:
                    self._handle(proc, tr, ev)
        except (OSError, ValueError):
            pass
        code = proc.wait()
        err_thread.join(2)
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        with self._lock:
            current = proc is self._proc
            requested = self._requested_stop if current else True
            if current:
                self._proc, self.pid = None, None
        if not current:
            return
        if not tr.finished:
            # sorti sans fin de tour : erreur (connexion, modèle refusé) ou arrêt demandé
            text = "\n".join(tail)
            self._emit(proto.TurnResult(ok=False, subtype="error_during_execution",
                                        text=text[-2000:], is_limit=_limit(text),
                                        interrupted=requested))
        self._emit(ProcessExited(code, "\n".join(tail), requested or code == 0))
        with self._lock:
            nxt = self._queue.popleft() if self._queue and not requested else None
            if not nxt:
                self._queue.clear()
        if self.state == "suspended":
            return
        if nxt:
            with self._lock:
                self._run(*nxt)
        else:
            # le fil existe : la conversation reprend au prochain message (comme une mise en veille)
            self._set_state("idle" if self.session_id else "stopped")

    def _handle(self, proc, tr, ev):
        if isinstance(ev, proto.Init) and ev.session_id:
            self.session_id = ev.session_id
        if isinstance(ev, proto.Unknown):
            log.info("codex : %s", (ev.raw or {}).get("message", "")[:300])
            return
        self._emit(ev)
        if isinstance(ev, proto.TurnResult) and ev.usage:
            self._last_context = int(ev.usage.get("context") or 0)
            self.request_context()

    # ------------------------------------------------------------------- API

    def send(self, text, images=(), uuid=None):
        """Envoie un message : nouveau tour, ou file d'attente si un tour est en cours."""
        if text.strip() == "/clear" and not images:
            return self.request_clear()
        with self._lock:
            if self._proc is not None:
                self._queue.append((text, list(images or ())))
                return True
            return self._run(text, list(images or ()))

    def send_if_idle(self, text):
        with self._lock:
            if self._proc is not None or self.state in ("busy", "starting"):
                return False
            return self._run(text, [])

    def interrupt(self):
        with self._lock:
            proc = self._proc
            if proc is None:
                return False
            self._requested_stop = True
        threading.Thread(target=ChatSession._terminate, args=(proc, 3), daemon=True).start()
        return True

    def stop(self, grace_s=5):
        with self._lock:
            proc = self._proc
            self._requested_stop = True
            self._queue.clear()
        if proc is not None:
            ChatSession._terminate(proc, grace_s)
        self._set_state("stopped")

    def wake(self):
        with self._lock:                  # pas de processus entre deux messages : prêt tout de suite
            if self._proc is None:
                self._set_state("idle")
        return True

    def suspend_if_idle(self, now, idle_s):
        return False      # pas de processus entre deux messages : rien à mettre en veille

    def stop_task(self, task_id):
        return False

    def answer(self, request_id, decision, message=""):
        return False      # Codex ne demande pas d'autorisation outil par outil (bac à sable)

    def answer_questions(self, request_id, answers):
        return False

    def set_options(self, options):
        with self._lock:
            self.options = options
        self.effort = options.effort

    def switch_provider(self, provider):
        """Un chat Codex ne change pas de moteur en route (fils incompatibles)."""
        return False

    def leave_paid_if_idle(self):
        return False

    def background_finished(self, tool_id):
        pass

    def request_context(self):
        if self._last_context:
            pct = min(100, round(100 * self._last_context / CONTEXT_WINDOW))
            self._emit(ContextUsage(pct, self._last_context, CONTEXT_WINDOW))
            return True
        return False

    def request_clear(self):
        """`/clear` : le prochain message ouvre un nouveau fil Codex."""
        with self._lock:
            if self._proc is not None:
                return False
            self.session_id = None
        self._emit(proto.ConversationReset("", "manual"))
        return True
