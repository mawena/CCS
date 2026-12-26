"""Charge des PC du réseau maillé : chacun la joint à sa demande de comptes (`mesh_accounts`, toutes
les 20 s), le VPS garde la dernière. Rien d'autre que quatre nombres, et seulement d'un PC autorisé ;
une mesure qui n'arrive plus est oubliée."""

import contextlib
import fcntl
import math
import os
import time

from . import core

FRESH_S = 75                 # trois envois manqués : la mesure ne dit plus rien
KEYS = ("cores", "load", "mem_used", "mem_total")


def read(proc="/proc"):
    """{cores, load, mem_used, mem_total} de cette machine (octets), ou None si illisible."""
    try:
        with open(f"{proc}/meminfo", encoding="utf-8") as f:
            kb = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in f)}
        return {"cores": os.cpu_count() or 1, "load": round(os.getloadavg()[0], 2),
                "mem_used": (kb["MemTotal"] - kb["MemAvailable"]) * 1024, "mem_total": kb["MemTotal"] * 1024}
    except (OSError, ValueError, KeyError, IndexError):
        return None


def clean(load):
    """La mesure reçue si elle est plausible, sinon None."""
    if not isinstance(load, dict):
        return None
    out = {k: load.get(k) for k in KEYS}
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
           or not 0 <= v < 2 ** 50 for v in out.values()):
        return None
    return out if out["cores"] >= 1 and 0 < out["mem_total"] >= out["mem_used"] else None


def _path():
    return core.ccs_dir("cache") / "charges-pc.json"


def _fresh(data, now):
    return {k: v for k, v in data.items() if isinstance(v, dict) and abs(now - (v.get("at") or 0)) < FRESH_S}


def record(name, load, now=time.time):
    load = clean(load)
    if load is None:
        return
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # plusieurs PC à la fois : chacun dans son fil
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        core.atomic_write_json(path, {**_fresh(core.load_json(path), now()), name: {**load, "at": now()}})


def recent(now=time.time):
    """{nom du PC: {cores, load, mem_used, mem_total, at}} : seulement les mesures fraîches."""
    with contextlib.suppress(OSError):
        return _fresh(core.load_json(_path()), now())
    return {}
