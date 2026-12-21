"""Profils « API Anthropic » : clés d'API (fournisseur `api`, puis `api-2`, `api-3`…), sans session.

Quand aucun compte Claude n'est libre, les chats passent d'office sur ce profil (si la clé est
là), et reviennent sur un compte dès qu'il se libère (`server/bridge_chat.py`).

Partagé par le pont (web, téléphones) et le bureau. La clé n'est jamais renvoyée : seulement
ses 4 derniers caractères. L'essai envoie une requête d'un seul jeton à l'API (quelques
millièmes de centime), sans passer par Claude Code.
"""

import json
import os
import urllib.error
import urllib.request

from . import providers

NAME = "api"
BASE_URL = "https://api.anthropic.com"
PREFIX = "sk-ant-"
TEST_MODEL = "claude-haiku-5-5"
API_URL = "https://api.anthropic.com/v1/messages"
CONSOLE_URL = "https://console.anthropic.com/settings/keys"


def names():
    """Profils API Anthropic : `api`, puis ceux ajoutés (`api-2`…) dans providers.json."""
    out = [NAME]
    for name, p in sorted(providers.load().items(), key=lambda kv: _rank(kv[0])):
        if name != NAME and _is_api(name, p):
            out.append(name)
    return out


def _rank(name):
    tail = name.rpartition("-")[2]
    return (int(tail) if tail.isdecimal() else 999, name)


def _is_api(name, p):
    return (name == NAME or name.startswith(NAME + "-")) and p.native and p.base_url == BASE_URL


def _provider(name=NAME):
    name = name or NAME
    p = providers.get(name)
    if p is None or not _is_api(name, p):
        raise ValueError(f"Profil API inconnu : {name}")
    return p


def _read_key(name=NAME):
    try:
        with open(_provider(name).key_path()) as f:
            return f.read().strip()
    except OSError:
        return ""


def state(name=NAME):
    """{name, label, configured, hint, problem, workspace, console} ; `hint` : « …abcd » ou ""."""
    p = _provider(name)
    problem = providers.key_problem(p)
    key = _read_key(p.name) if problem is None else ""
    return {"name": p.name, "label": p.label, "configured": problem is None,
            "hint": f"…{key[-4:]}" if len(key) >= 8 else "",
            "problem": None if problem is None or not os.path.exists(p.key_path()) else problem,
            "workspace": p.workspace or "", "console": CONSOLE_URL}


def states():
    return [state(n) for n in names()]


def save(text, name=NAME, workspace=None):
    """Enregistre la clé (600) et, si donné, l'espace de travail ("" : l'efface).
    `text` vide : garde la clé actuelle. ValueError si la forme est mauvaise."""
    p = _provider(name)
    text = (text or "").strip()
    if text or workspace is None:
        if not text.startswith(PREFIX) or len(text) < 20 or any(c.isspace() for c in text):
            raise ValueError(f"Ce n'est pas une clé d'API Anthropic (elle commence par « {PREFIX} »).")
    if workspace is not None:
        workspace = workspace.strip()
        if workspace and not providers.WORKSPACE_RE.match(workspace):
            raise ValueError("Identifiant d'espace de travail invalide (ex. wrkspc_01AbC…).")
        providers.update_config(p.name, {"workspace": workspace or None})
    if text:
        providers.save_key(p.name, text)
    return state(p.name)


def create():
    """Ajoute un profil API (api-2, api-3…) sans clé ; renvoie son état."""
    taken = set(providers.load())
    n = 2
    while f"{NAME}-{n}" in taken:
        n += 1
    name = f"{NAME}-{n}"
    base = providers.PRESETS[NAME]
    providers.update_config(name, {
        "label": f"{base['label']} {n}", "base_url": BASE_URL, "native": True,
        "key_file": f"~/.config/anthropic/cle-{n}",
        "default_model": base.get("default_model"),
        "models": [list(m) if isinstance(m, (list, tuple)) else m for m in base.get("models", [])]})
    return state(name)


def remove(name=NAME):
    """Efface la clé ; un profil ajouté (api-2…) disparaît avec elle."""
    p = _provider(name)
    try:
        os.remove(p.key_path())
    except FileNotFoundError:
        pass
    if p.name != NAME:
        providers.update_config(p.name, None)
        return None
    providers.update_config(p.name, {"workspace": None})
    return state(p.name)


def test(name=NAME, urlopen=None, timeout=20):
    """Essaie la clé : {ok, text}. Un message lisible, jamais la clé."""
    p = _provider(name)
    key = _read_key(p.name)
    if not key:
        return {"ok": False, "text": "Aucune clé enregistrée."}
    body = json.dumps({"model": TEST_MODEL, "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01",
               "content-type": "application/json"}
    if p.workspace:
        headers["anthropic-workspace-id"] = p.workspace
    req = urllib.request.Request(API_URL, data=body, method="POST", headers=headers)
    try:
        with (urlopen or urllib.request.urlopen)(req, timeout=timeout) as r:
            r.read()
        return {"ok": True, "text": "La clé marche."}
    except urllib.error.HTTPError as e:
        return {"ok": False, "text": _http_text(e)}
    except (urllib.error.URLError, OSError) as e:
        return {"ok": False, "text": f"API injoignable : {getattr(e, 'reason', e)}"}


def _http_text(e):
    try:
        msg = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")
    except (ValueError, AttributeError, OSError):
        msg = ""
    known = {401: "Clé refusée (invalide ou révoquée).",
             403: "Clé sans droit sur cette API.",
             429: "Trop de requêtes ou crédit épuisé pour le moment."}
    if "credit" in msg.lower():
        return "Crédit API épuisé : recharge l'organisation sur la Console."
    if "workspace" in msg.lower():
        return ("Cette clé n'est liée à aucun espace de travail : colle son « Workspace ID » "
                "(Console → Settings → Workspaces), ou crée une clé dans un espace (sk-ant-api03-…).")
    return known.get(e.code) or f"Erreur {e.code} : {msg[:160] or 'refus de l’API'}"
