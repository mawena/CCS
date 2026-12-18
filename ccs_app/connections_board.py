"""Tableau des connexions (phase 104) : machines × fournisseurs (Claude, Codex, clés).

Construit à chaque synchronisation (`account_sync.sync`, toutes les 3 min par le démon) à partir
de ce que chaque machine a renvoyé, puis gardé dans `~/.claude-accounts/.tableau.json` : les
clients le lisent par `connections.board` sans relancer de SSH. Aucun jeton ni aucune clé n'y
entre : seulement des états, des noms de compte et des dates.

États : « ok » (connecté), « dead » (connexion morte : jeton effacé après un refus), « absent »
(jamais connecté ici), « unreachable » (machine injoignable).
"""

import base64
import json
import time
from datetime import datetime

from . import core

WARN_S = 3 * 86400       # connexion Claude qui expire dans moins de 3 jours : alerte
NOTICE_S = 7 * 86400     # moins de 7 jours : signalée dans le tableau
FILE = ".tableau.json"
CODEX_AUTH = ".codex/auth.json"


def _claude(view, reconnected):
    live = view.get("l") or {}
    if reconnected or live.get("ok"):
        acc = (live.get("account") or {}).get("emailAddress") or ""
        oauth = (live.get("oauth") or {}).get("claudeAiOauth") or {}
        exp = oauth.get("refreshTokenExpiresAt")
        exp = float(exp) / 1000 if isinstance(exp, (int, float)) and exp > 0 else None
        return {"state": "ok", "account": acc or (reconnected or ""), "expires": None if reconnected else exp}
    if not live.get("cfg"):
        return {"state": "absent", "account": "", "expires": None}
    acc = ""
    for p in (view.get("p") or {}).values():
        a = p.get("account") or {}
        if f"{a.get('accountUuid')}|{a.get('organizationUuid')}" == live.get("key"):
            acc = a.get("emailAddress") or ""
    return {"state": "dead" if live.get("key") else "absent", "account": acc, "expires": None}


def _codex(view):
    f = (view.get("f") or {}).get(CODEX_AUTH)
    if not f:
        return {"state": "absent", "refreshed": None}
    try:
        data = json.loads(base64.b64decode(f.get("d") or ""))
    except (ValueError, TypeError):
        return {"state": "dead", "refreshed": None}
    tokens = data.get("tokens") if isinstance(data, dict) else None
    ok = bool((isinstance(tokens, dict) and tokens.get("refresh_token")) or
              (isinstance(data, dict) and data.get("OPENAI_API_KEY")))
    refreshed = None
    raw = data.get("last_refresh") if isinstance(data, dict) else None
    if isinstance(raw, str):
        try:
            refreshed = datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            refreshed = None
    return {"state": "ok" if ok else "dead", "refreshed": refreshed or f.get("m")}


def _days(s):
    d = max(0, int(s // 86400))
    return "moins d'un jour" if d == 0 else f"{d} jour{'s' if d > 1 else ''}"


def board(views, received=None, skipped=(), key_files=None, now=None):
    """`views` : {machine: sortie « lire » de l'agent} ; `received` : {machine: éléments posés}
    (un « +compte » = reconnectée pendant ce tour) ; `skipped` : [(machine, raison)] ;
    `key_files` : {chemin relatif: libellé du fournisseur}."""
    now = time.time() if now is None else now
    received = received or {}
    key_files = key_files or {}
    machines, alerts = [], []
    for mid in sorted(views):
        view = views[mid]
        plus = [n[1:] for n in received.get(mid, ()) if isinstance(n, str) and n.startswith("+")]
        claude = _claude(view, plus[0] if plus else None)
        codex = _codex(view)
        have = view.get("f") or {}
        keys = {label: rel in have for rel, label in sorted(key_files.items())}
        machines.append({"id": mid, "claude": claude, "codex": codex, "keys": keys,
                         "profiles": len(view.get("p") or {})})
        who = f" ({claude['account']})" if claude["account"] else ""
        if claude["state"] == "dead":
            alerts.append({"level": "error", "machine": mid, "kind": "claude",
                           "text": f"{mid} : connexion Claude morte{who}, à reconnecter"})
        elif claude["expires"] and claude["expires"] - now < NOTICE_S:
            left = claude["expires"] - now
            alerts.append({"level": "error" if left <= 0 else "warn" if left < WARN_S else "info",
                           "machine": mid, "kind": "claude-exp",
                           "text": f"{mid} : connexion Claude{who} " + (
                               "expirée" if left <= 0 else f"expire dans {_days(left)}")})
        if codex["state"] == "dead":
            alerts.append({"level": "warn", "machine": mid, "kind": "codex",
                           "text": f"{mid} : connexion Codex illisible ou vide, relancer « codex login »"})
    if views and all(m["codex"]["state"] != "ok" for m in machines):
        alerts.append({"level": "info", "machine": "", "kind": "codex-none",
                       "text": "Codex n'est connecté sur aucune machine (« codex login »)"})
    unreachable = [{"id": m, "why": why} for m, why in skipped if m != "réseau"]
    for u in unreachable:
        if "injoignable" in u["why"]:
            alerts.append({"level": "info", "machine": u["id"], "kind": "reach",
                           "text": f"{u['id']} : {u['why']}"})
    order = {"error": 0, "warn": 1, "info": 2}
    alerts.sort(key=lambda a: (order[a["level"]], a["machine"]))
    return {"at": now, "machines": machines, "unreachable": unreachable,
            "providers": sorted(set(key_files.values())), "alerts": alerts}


def key_files():
    """{chemin relatif au dossier personnel: libellé} des clés des fournisseurs."""
    from pathlib import Path
    from . import providers
    home = Path.home()
    out = {}
    try:
        for p in providers.load().values():
            if not p.key_path():
                continue
            try:
                rel = str(Path(p.key_path()).relative_to(home))
            except ValueError:
                continue
            out[rel] = getattr(p, "label", "") or p.name
    except Exception:   # configuration illisible : tableau sans les clés
        pass
    return out


def path():
    return core.paths().store / FILE


def save(data):
    core.atomic_write_json(path(), data)


def load():
    """Dernier tableau connu, ou None s'il n'y en a pas encore (aucune synchro depuis la 2.19)."""
    data = core.load_json(path())
    return data if data.get("machines") is not None else None
