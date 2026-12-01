"""Profil « API Anthropic » : la clé du fournisseur `api`, profil sans session.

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
PREFIX = "sk-ant-"
TEST_MODEL = "claude-haiku-5-5"
API_URL = "https://api.anthropic.com/v1/messages"
CONSOLE_URL = "https://console.anthropic.com/settings/keys"


def _provider():
    return providers.get(NAME)


def _read_key():
    try:
        with open(_provider().key_path()) as f:
            return f.read().strip()
    except OSError:
        return ""


def state():
    """{configured, hint, problem, console} ; `hint` : « …abcd » ou ""."""
    p = _provider()
    problem = providers.key_problem(p)
    key = _read_key() if problem is None else ""
    return {"name": NAME, "label": p.label, "configured": problem is None,
            "hint": f"…{key[-4:]}" if len(key) >= 8 else "",
            "problem": None if problem is None or not os.path.exists(p.key_path()) else problem,
            "console": CONSOLE_URL}


def save(text):
    """Enregistre la clé (600). ValueError si elle n'a pas la forme d'une clé Anthropic."""
    text = (text or "").strip()
    if not text.startswith(PREFIX) or len(text) < 20 or any(c.isspace() for c in text):
        raise ValueError(f"Ce n'est pas une clé d'API Anthropic (elle commence par « {PREFIX} »).")
    providers.save_key(NAME, text)
    return state()


def remove():
    """Efface la clé : le profil API ne prend plus le relais."""
    try:
        os.remove(_provider().key_path())
    except FileNotFoundError:
        pass
    return state()


def test(urlopen=None, timeout=20):
    """Essaie la clé : {ok, text}. Un message lisible, jamais la clé."""
    key = _read_key()
    if not key:
        return {"ok": False, "text": "Aucune clé enregistrée."}
    body = json.dumps({"model": TEST_MODEL, "max_tokens": 1,
                       "messages": [{"role": "user", "content": "ok"}]}).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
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
    return known.get(e.code) or f"Erreur {e.code} : {msg[:160] or 'refus de l’API'}"
