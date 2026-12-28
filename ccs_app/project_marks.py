"""Projets épinglés ou importants, couleur et étiquette de chaque projet (page Sessions).

Gardés par CCS sur la machine, donc partagés par tous les appareils qui s'y connectent :

    ${XDG_DATA_HOME:-~/.local/share}/ccs/project-marks.json
    {"version": 1, "marks": {<dossier>: {"pinned": <heure ou 0>, "important": <bool>,
                                                 "color": "", "label": ""}}}

Un projet épinglé passe en tête de liste, dans l'ordre où il a été épinglé.
"""

import os
import time

from . import core

VERSION = 1
COLORS = ("rouge", "orange", "jaune", "vert", "bleu", "violet", "gris")
LABEL_MAX = 24


def path():
    return core.ccs_dir("data") / "project-marks.json"


def _clean_one(raw):
    if not isinstance(raw, dict):
        return None
    pinned = raw.get("pinned")
    pinned = float(pinned) if isinstance(pinned, (int, float)) and not isinstance(pinned, bool) and pinned > 0 else 0
    color = raw.get("color") if raw.get("color") in COLORS else ""
    label = raw.get("label") if isinstance(raw.get("label"), str) else ""
    label = " ".join(label.split())[:LABEL_MAX]
    important = raw.get("important") is True
    if not (pinned or important or color or label):
        return None
    return {"pinned": pinned, "important": important, "color": color, "label": label}


def load():
    """dossier → {pinned, important, color, label}. Fichier absent, illisible ou d'une autre version : vide."""
    data = core.load_json(path())
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("marks"), dict):
        return {}
    out = {}
    for cwd, raw in data["marks"].items():
        mark = _clean_one(raw)
        if isinstance(cwd, str) and os.path.isabs(cwd) and mark:
            out[cwd] = mark
    return out


def _save(marks):
    p = path()
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    core.atomic_write_json(p, {"version": VERSION, "marks": marks})


def set_mark(cwd, pinned=None, color=None, label=None, important=None, now=None):
    """Change ce qui est donné (None : inchangé) ; un projet sans rien n'est plus gardé.
    Rend la marque du projet ({} s'il n'en a plus). ValueError si une valeur est refusée."""
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        raise ValueError("dossier absolu attendu")
    cwd = os.path.normpath(cwd)
    if color is not None and color != "" and color not in COLORS:
        raise ValueError("couleur inconnue")
    if label is not None and not isinstance(label, str):
        raise ValueError("étiquette invalide")
    marks = load()
    cur = dict(marks.get(cwd) or {"pinned": 0, "important": False, "color": "", "label": ""})
    if pinned is not None:
        if not pinned:
            cur["pinned"] = 0
        elif not cur["pinned"]:
            cur["pinned"] = time.time() if now is None else now
    if important is not None:
        cur["important"] = bool(important)
    if color is not None:
        cur["color"] = color
    if label is not None:
        cur["label"] = label
    mark = _clean_one(cur)
    if mark:
        marks[cwd] = mark
    else:
        marks.pop(cwd, None)
    _save(marks)
    return mark or {}
