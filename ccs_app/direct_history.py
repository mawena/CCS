"""Conversations du mode direct (`direct_engine`) : journaux tenus par CCS lui-même.

Un fichier par conversation, `~/.local/share/ccs/direct/<id>.jsonl`, au format des journaux de Claude
Code : la liste des sessions, l'aperçu, la recherche, l'export et la reprise les lisent comme une
conversation Claude. La première ligne porte la marque de CCS et le fournisseur de la conversation.
"""

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from . import core

ENTRYPOINT = "direct"
MARK = "ccs-direct"
ID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")


def folder():
    return core.ccs_dir("data") / "direct"


def path_of(session_id):
    return folder() / f"{session_id}.jsonl"


def journal(session_id):
    """Journal de la conversation, ou None si ce n'en est pas une du mode direct."""
    if not session_id or not ID.match(session_id):
        return None
    path = path_of(session_id)
    return path if path.is_file() else None


def journals():
    root = folder()
    return sorted(root.glob("*.jsonl")) if root.is_dir() else []


def is_direct(path):
    return bool(path) and Path(path).parent == folder()


def _entries(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue          # ligne coupée par un arrêt brutal
                if isinstance(d, dict):
                    yield d
    except OSError:
        return


def provider_of(path):
    """Nom du fournisseur noté en tête du journal."""
    head = next(_entries(path), {})
    return str(head.get("provider") or "direct") if head.get("type") == MARK else "direct"


def _append(session_id, lines):
    """Ajoute des lignes en un seul write() (O_APPEND) : « Renommer » peut écrire au même moment."""
    path = path_of(session_id)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = "".join(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n" for d in lines).encode()
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_CLOEXEC, 0o600)
    try:
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            data = b"\n" + data       # dernière ligne coupée : on la referme d'abord
        os.write(fd, data)
    finally:
        os.close(fd)


def add(session_id, cwd, provider, role, content, uid, model=None):
    """Écrit un message (`role` : user ou assistant ; `content` : blocs au format de Claude)."""
    message = {"role": role, "content": content}
    if role == "assistant":
        message.update(id=uid, model=model or "")
    line = {"type": role, "uuid": uid, "sessionId": session_id, "cwd": cwd,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "entrypoint": ENTRYPOINT, "message": message}
    head = [] if path_of(session_id).exists() else [{"type": MARK, "provider": provider}]
    _append(session_id, [*head, line])


def messages(session_id):
    """Messages de la conversation, au format de l'API d'Ollama : [{role, content, images?}]."""
    path = journal(session_id)
    out = []
    for d in _entries(path) if path else ():
        role, content = d.get("type"), (d.get("message") or {}).get("content")
        if role not in ("user", "assistant") or not isinstance(content, list):
            continue
        blocks = [b for b in content if isinstance(b, dict)]
        m = {"role": role, "content": "\n".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text")}
        images = [str((b.get("source") or {}).get("data") or "") for b in blocks if b.get("type") == "image"]
        if any(images):
            m["images"] = [i for i in images if i]
        out.append(m)
    return out
