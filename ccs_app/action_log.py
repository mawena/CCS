"""Journal commun des actions (phase 111) : bascules de comptes, synchronisations, commandes
root, accès au coffre, tâches déléguées, avec leur résultat.

Une ligne JSON par action dans `${XDG_STATE_HOME:-~/.local/state}/ccs/actions.jsonl` (600),
au-delà de `MAX_BYTES` l'ancien fichier devient `actions.jsonl.1` (un seul gardé). Aucun secret :
tout texte passe par `redact`, et les appelants ne donnent ni valeur ni contenu. Écrire ne lève
jamais et n'attend aucun verrou : l'action journalisée ne doit ni échouer ni ralentir.
"""

import fcntl
import json
import logging
import os
import socket
import time
from datetime import datetime

from . import core, redact

log = logging.getLogger("ccs.actions")

MAX_BYTES = 1024 * 1024       # par fichier ; deux fichiers au plus
LIMIT = 200                   # entrées lues par défaut
MAX_LIMIT = 1000
TYPES = {"compte": "Bascule de compte", "synchro": "Synchronisation", "root": "Commande root",
         "coffre": "Coffre", "tache": "Tâche déléguée"}
FIELD = 300


def path():
    return core.ccs_dir("state") / "actions.jsonl"


def host():
    return socket.gethostname().split(".")[0] or "cette machine"


def record(type_, action, result="", name=None, command=None, detail=None, machine=None,
           at=None, path_=None):
    """Ajoute une action au journal. `machine` : celle que l'action vise (ici par défaut).
    Ne lève jamais."""
    try:
        entry = {"at": float(at if at is not None else time.time()), "type": type_,
                 "action": redact.clip(action, 60), "result": redact.clip(result, 80),
                 "machine": redact.clip(machine or host(), 64)}
        for key, value in (("name", name), ("command", command), ("detail", detail)):
            if value:
                entry[key] = redact.clip(value, FIELD)
        _append(path_ or path(), json.dumps(entry, ensure_ascii=False).encode("utf-8") + b"\n")
        return entry
    except Exception as e:  # noqa: BLE001 — le journal ne doit jamais gêner l'action
        log.warning("journal des actions impossible à écrire (%s)", type(e).__name__)
        return None


def _append(target, data):
    os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
    _rotate(str(target), len(data))
    fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        if os.fstat(fd).st_mode & 0o077:
            os.fchmod(fd, 0o600)
        os.write(fd, data)            # un seul appel : les lignes ne se mélangent pas
    finally:
        os.close(fd)


def _rotate(target, more):
    try:
        if os.path.getsize(target) + more <= MAX_BYTES:
            return
        fd = os.open(target + ".lock", os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)     # occupé : un autre s'en charge
        if os.path.getsize(target) + more > MAX_BYTES:
            os.replace(target, target + ".1")
    except OSError:
        pass
    finally:
        os.close(fd)


def read(types=None, machine=None, since=None, until=None, limit=LIMIT, path_=None):
    """Entrées filtrées, la plus récente d'abord. `since`, `until` : secondes depuis 1970."""
    target = str(path_ or path())
    limit = max(1, min(int(limit), MAX_LIMIT))
    found = []
    for name in (target + ".1", target):
        try:
            with open(name, "rb") as f:
                lines = f.read(MAX_BYTES * 2).splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                e = json.loads(line)
                at = float(e["at"])
            except (ValueError, KeyError, TypeError):
                continue
            if ((types and e.get("type") not in types)
                    or (machine and str(e.get("machine", "")).casefold() != machine.casefold())
                    or (since is not None and at < since) or (until is not None and at >= until)):
                continue
            found.append(e)
    found.sort(key=lambda e: e["at"], reverse=True)
    return found[:limit]


def parse_since(text, now=None):
    """« 2h », « 7j » (ou « 7d »), « 2026-12-24 » → secondes. ValueError sinon."""
    text = (text or "").strip().lower()
    units = {"m": 60, "h": 3600, "j": 86400, "d": 86400}
    if text[-1:] in units and text[:-1].isdigit():
        return (time.time() if now is None else now) - int(text[:-1]) * units[text[-1]]
    return datetime.strptime(text, "%Y-%m-%d").timestamp()


def line(e):
    when = datetime.fromtimestamp(e["at"]).strftime("%d/%m %H:%M")
    what = " ".join(str(e[k]) for k in ("name", "command", "detail") if e.get(k))
    return (f"{when}  {e.get('machine', ''):<12} {TYPES.get(e.get('type'), e.get('type', '')):<18} "
            f"{e.get('action', '')}" + (f" : {e['result']}" if e.get("result") else "")
            + (f"  {what}" if what else ""))
