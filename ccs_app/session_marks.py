"""Sessions (conversations) épinglées ou importantes, d'après leur identifiant.

Gardées par CCS sur la machine, donc partagées par tous les appareils qui s'y connectent :

    ${XDG_DATA_HOME:-~/.local/share}/ccs/session-marks.json
    {"version": 1, "marks": {<session_id>: {"pinned": <heure ou 0>, "important": <bool>}}}

Une session épinglée passe en tête des listes, dans l'ordre où elle a été épinglée.
"""

import re
import threading
import time

from . import core

VERSION = 1
NONE = {"pinned": 0, "important": False}
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_lock = threading.Lock()         # le pont écrit depuis plusieurs fils


def path():
    return core.ccs_dir("data") / "session-marks.json"


def valid_id(session_id):
    return isinstance(session_id, str) and _ID.fullmatch(session_id) is not None


def _clean_one(raw):
    if not isinstance(raw, dict):
        return None
    pinned = raw.get("pinned")
    pinned = float(pinned) if isinstance(pinned, (int, float)) and not isinstance(pinned, bool) and pinned > 0 else 0
    important = raw.get("important") is True
    return {"pinned": pinned, "important": important} if pinned or important else None


def load():
    """identifiant → {pinned, important}. Fichier absent, illisible ou d'une autre version : vide."""
    data = core.load_json(path())
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("marks"), dict):
        return {}
    cleaned = ((sid, _clean_one(raw)) for sid, raw in data["marks"].items() if valid_id(sid))
    return {sid: mark for sid, mark in cleaned if mark}


def _save(marks):
    p = path()
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    core.atomic_write_json(p, {"version": VERSION, "marks": marks})


def set_mark(session_id, pinned=None, important=None, now=None):
    """Change ce qui est donné (None : inchangé) ; rend la marque ({} s'il n'y en a plus).
    ValueError si l'identifiant est refusé."""
    if not valid_id(session_id):
        raise ValueError("identifiant de session invalide")
    with _lock:
        marks = load()
        cur = dict(marks.get(session_id) or NONE)
        if pinned is not None:
            if not pinned:
                cur["pinned"] = 0
            elif not cur["pinned"]:
                cur["pinned"] = time.time() if now is None else now
        if important is not None:
            cur["important"] = bool(important)
        mark = _clean_one(cur)
        if mark:
            marks[session_id] = mark
        else:
            marks.pop(session_id, None)
        _save(marks)
    return mark or {}


def follow(old, new):
    """Un chat ouvert change de conversation (`/clear`) : l'épingle suit le chat ; « important »
    vaut pour les deux, car l'ancienne conversation le reste. Vrai si quelque chose a changé."""
    if old == new or not valid_id(old) or not valid_id(new):
        return False
    with _lock:
        marks = load()
        mark = marks.get(old)
        if not mark:
            return False
        mine = marks.get(new) or NONE
        marks[new] = {"pinned": mark["pinned"] or mine["pinned"], "important": mark["important"] or mine["important"]}
        if mark["important"]:
            marks[old] = {"pinned": 0, "important": True}
        else:
            del marks[old]
        _save(marks)
    return True


def pinned_first(items, marks, key):
    """`items` avec les épinglés en tête (dans l'ordre où ils l'ont été), le reste inchangé.
    `key(item)` : identifiant dans `marks` (sessions ou projets)."""
    def at(item):
        return (marks.get(key(item)) or NONE)["pinned"]
    return sorted((i for i in items if at(i)), key=at) + [i for i in items if not at(i)]
