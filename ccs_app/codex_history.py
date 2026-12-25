"""Historique des fils Codex, relu depuis `~/.codex/sessions` (lecture seule).

Codex écrit chaque fil dans `AAAA/MM/JJ/rollout-<date>-<fil>.jsonl`, dans un format à lui. CCS en
tient une copie traduite au format des journaux de Claude Code, `~/.local/share/ccs/codex/<fil>.jsonl` :
la liste des sessions, l'aperçu, la recherche, l'export et la reprise lisent alors un fil Codex comme
une conversation Claude, sans rien savoir de Codex.

La copie est refaite quand le fil a grandi. Les lignes propres à CCS qu'elle porte (titre donné par
« Renommer ») sont gardées.
"""

import json
import logging
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from . import codex_relay, core

log = logging.getLogger(__name__)

ENTRYPOINT = "codex"
SOURCES = ("exec", "cli", "vscode")          # fils ouverts par l'utilisateur, pas les sous-agents
NAME = re.compile(r"^rollout-.*?-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.jsonl$")
MARK = "ccs-codex"
LIST_TTL_S = 5
OUTPUT_MAX = 20_000

_lock = threading.Lock()
_listing = (0.0, None, {})


def source_dir():
    return Path(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")) / "sessions"


def mirror_dir():
    return core.ccs_dir("data") / "codex"


def rollouts():
    """{fil: fichier} ; relu au plus toutes les LIST_TTL_S secondes."""
    global _listing
    root, now = source_dir(), time.monotonic()
    at, seen, files = _listing
    if seen == str(root) and now - at < LIST_TTL_S:
        return files
    files = {}
    if root.is_dir():
        for path in sorted(root.glob("*/*/*/rollout-*.jsonl")):
            m = NAME.match(path.name)
            if m:
                files[m.group(1)] = path
    _listing = (now, str(root), files)
    return files


# ---------------------------------------------------------------- traduction

def _text(content):
    if isinstance(content, str):
        return content
    return "\n".join(b["text"] for b in content or () if isinstance(b, dict) and isinstance(b.get("text"), str))


def _said(text):
    """Texte tapé par l'utilisateur, ou "" (contexte et consignes injectés par Codex)."""
    text = (text or "").strip()
    if text.startswith(("<environment_context", "<user_instructions", "<permissions", "<turn_aborted",
                        "<skill", "# AGENTS.md instructions")):
        return ""
    if text.startswith("Tu reprends une conversation menée jusqu'ici par Claude"):
        return codex_relay.SHOWN_HANDOVER
    return text


def _tool(p):
    """Appel d'outil Codex → (nom, entrée) du chat. Même vocabulaire que `codex_engine.Translator`."""
    kind, name = p.get("type"), str(p.get("name") or "")
    if kind == "local_shell_call":
        cmd = (p.get("action") or {}).get("command")
        return "Bash", {"command": " ".join(cmd) if isinstance(cmd, list) else str(cmd or "")}
    if kind == "web_search_call":
        return "WebSearch", {"query": str((p.get("action") or {}).get("query") or "")}
    raw = p.get("arguments") if kind == "function_call" else p.get("input")
    args = raw if isinstance(raw, dict) else None
    if args is None:
        try:
            args = json.loads(raw)
        except (TypeError, ValueError):
            args = None
    if name in ("shell", "exec_command", "shell_command", "local_shell"):
        cmd = (args or {}).get("command", (args or {}).get("cmd", raw))
        return "Bash", {"command": " ".join(map(str, cmd)) if isinstance(cmd, list) else str(cmd or "")}
    if name == "apply_patch":
        patch = str(raw or "")
        files = re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", patch, re.M)
        return "Edit", {"file_path": ", ".join(files)}
    if name == "exec":                       # « code mode » : un petit programme qui appelle les outils
        return "Bash", {"command": str(raw or "").strip()[:2000]}
    return name or "?", args if isinstance(args, dict) else {"input": str(raw or "")[:2000]}


def translate(lines):
    """Lignes d'un fil Codex → (méta, lignes au format Claude Code), ou (None, []) si ce n'est pas
    un fil de l'utilisateur."""
    meta, model, out = None, "", []
    for n, raw in enumerate(lines):
        try:
            d = json.loads(raw)
        except ValueError:
            continue
        p = d.get("payload") if isinstance(d, dict) else None
        if not isinstance(p, dict):
            continue
        kind = d.get("type")
        if kind == "session_meta":
            if meta is None:
                if p.get("source") not in SOURCES:
                    return None, []
                meta = {"id": str(p.get("id") or ""), "cwd": str(p.get("cwd") or "")}
            continue
        if meta is None:
            continue
        if kind == "turn_context":
            model = str(p.get("model") or model)
            continue
        ts = d.get("timestamp")
        base = {"sessionId": meta["id"], "cwd": meta["cwd"], "timestamp": ts, "entrypoint": ENTRYPOINT}
        if kind == "compacted":
            out.append({**base, "type": "system", "subtype": "compact_boundary", "uuid": f"{meta['id']}-{n}"})
            continue
        if kind != "response_item":
            continue
        what, uid = p.get("type"), str(p.get("id") or f"{meta['id']}-{n}")
        if what == "message" and p.get("role") == "user":
            text = _said(_text(p.get("content")))
            if text:
                out.append({**base, "type": "user", "uuid": uid,
                            "message": {"role": "user", "content": [{"type": "text", "text": text}]}})
        elif what == "message" and p.get("role") == "assistant":
            text = _text(p.get("content")).strip()
            if text:
                out.append({**base, "type": "assistant", "uuid": uid, "message": {
                    "role": "assistant", "id": uid, "model": model, "content": [{"type": "text", "text": text}]}})
        elif what in ("function_call", "custom_tool_call", "local_shell_call", "web_search_call"):
            name, args = _tool(p)
            out.append({**base, "type": "assistant", "uuid": uid, "message": {
                "role": "assistant", "id": uid, "model": model,
                "content": [{"type": "tool_use", "id": str(p.get("call_id") or uid), "name": name, "input": args}]}})
        elif what in ("function_call_output", "custom_tool_call_output"):
            result = p.get("output")
            if isinstance(result, dict):
                result = result.get("content")
            out.append({**base, "type": "user", "uuid": uid, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": str(p.get("call_id") or ""),
                 "content": _text(result)[:OUTPUT_MAX]}]}})
    return meta, out


# ---------------------------------------------------------------- copies

def _dump(d):
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n"


def _head(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.loads(f.readline() or "null")
        return d if isinstance(d, dict) and d.get("type") == MARK else None
    except (OSError, ValueError):
        return None


def _titles(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [ln for ln in f if ln.startswith('{"type":"custom-title"')]
    except OSError:
        return []


def _refresh(thread, source):
    """Copie à jour du fil, ou None (sous-agent, fil vide, illisible)."""
    dest = mirror_dir() / f"{thread}.jsonl"
    try:
        st = source.stat()
        stamp = [st.st_size, st.st_mtime_ns]
        with _lock:
            if (_head(dest) or {}).get("stamp") == stamp:
                return dest
            with open(source, encoding="utf-8", errors="replace") as f:
                # ligne en cours d'écriture : `json.loads` échoue, elle viendra au passage suivant
                meta, lines = translate(f)
            if meta is None or not any(d["type"] == "user" for d in lines):
                return None
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=f".{thread}.", dir=dest.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(_dump({"type": MARK, "stamp": stamp}))
                    f.writelines(_dump(d) for d in lines)
                    f.writelines(_titles(dest))
                os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))     # triée à sa vraie date
                os.replace(tmp, dest)
            except BaseException:
                os.unlink(tmp)
                raise
            return dest
    except OSError as e:
        log.warning("fil Codex %s illisible : %s", thread, e)
        return None


def journal(thread):
    """Copie à jour d'un fil Codex, ou None si ce n'en est pas un."""
    source = rollouts().get(thread or "")
    return _refresh(thread, source) if source else None


def journals():
    """Copies à jour de tous les fils de l'utilisateur."""
    return [p for p in (_refresh(t, s) for t, s in rollouts().items()) if p]


def is_mirror(path):
    return Path(path).parent == mirror_dir()
