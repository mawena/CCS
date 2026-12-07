"""Quotas des IA gratuites (OpenRouter « :free », Groq, Gemini) : qui est épuisé, jusqu'à quand.

Quand l'abonnement Claude est plein, la conversation passe sur le premier maillon prêt de la
chaîne de secours (`limit_resume.fallback_chain`). Quand le quota gratuit de ce maillon est
épuisé (erreur 429), il est noté ici jusqu'à son renouvellement (heure annoncée par le service,
sinon minuit UTC suivant, l'heure de remise à zéro des quotas journaliers), et la conversation
passe au maillon suivant.

État : `~/.local/state/ccs/free_quota.json`, {nom: {"until": horodatage, "reason": texte}}.
"""

import json
import re
import time

from . import core

# texte d'une erreur de quota (claude, le proxy OpenAI ou le service lui-même)
QUOTA_RE = re.compile(r"\b429\b|rate[ _-]?limit|quota|resource[_ ]exhausted|too many requests",
                      re.IGNORECASE)
# message que le proxy OpenAI renvoie à claude quand un quota du jour est épuisé
EXHAUSTED_TEXT = "quota gratuit épuisé"
MARGIN_S = 60
PACIFIC_S = 8 * 3600


def path():
    return core.ccs_dir("state") / "free_quota.json"


def _load():
    data = core.load_json(path())
    return data if isinstance(data, dict) else {}


def next_midnight_utc(now=None):
    now = time.time() if now is None else now
    return (int(now) // 86400 + 1) * 86400


def mark(name, until=None, reason="", now=None):
    """Note le quota de `name` épuisé jusqu'à `until` (défaut : minuit UTC suivant + 1 min)."""
    now = time.time() if now is None else now
    if until is None or until <= now:
        until = next_midnight_utc(now) + MARGIN_S
    data = _load()
    data[name] = {"until": float(until), "reason": str(reason)[:300]}
    core.atomic_write_json(path(), data)
    return until


def clear(name=None):
    """Oublie l'épuisement de `name` (de tous si None)."""
    data = _load()
    if name is None:
        data = {}
    elif data.pop(name, None) is None:
        return
    core.atomic_write_json(path(), data)


def exhausted_until(name, now=None):
    """Horodatage de fin d'épuisement de `name`, ou None s'il est disponible."""
    now = time.time() if now is None else now
    entry = _load().get(name)
    if not isinstance(entry, dict):
        return None
    try:
        until = float(entry.get("until") or 0)
    except (TypeError, ValueError):
        return None
    return until if until > now else None


def is_quota_error(text):
    return bool(text) and bool(QUOTA_RE.search(str(text)))


# --------------------------------------------------------------------------
# Erreurs amont du proxy OpenAI (Groq, Gemini)
# --------------------------------------------------------------------------

def _duration(value):
    """« 2m59.56s », « 7.66s », « 1h2m », « 30 », « 17s » → secondes (None si illisible)."""
    value = str(value or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    total, found = 0.0, False
    for amount, unit in re.findall(r"([\d.]+)\s*(ms|h|m|s)", value):
        try:
            amount = float(amount)
        except ValueError:
            return None
        total += amount * {"h": 3600, "m": 60, "s": 1, "ms": 0.001}[unit]
        found = True
    return total if found else None


def classify(status, headers, body, now=None):
    """Erreur 429 (ou 413 « tokens per minute » de Groq) d'un service gratuit : None si ce
    n'en est pas une ; sinon (jour, jusqu'à).
    `jour` vrai : quota journalier épuisé (à noter, passer au maillon suivant) ; faux : limite
    par minute, claude réessaie seul. `jusqu'à` : fin annoncée (horodatage) ou None.

    Groq : en-têtes `x-ratelimit-remaining-requests` (0 : quota du jour) et
    `x-ratelimit-reset-requests` ; Gemini : `RESOURCE_EXHAUSTED` avec « PerDay » dans le corps."""
    now = time.time() if now is None else now
    text = body if isinstance(body, str) else json.dumps(body or "", ensure_ascii=False)
    if status == 413 and re.search(r"tokens per minute|\bTPM\b", text, re.IGNORECASE):
        # Groq : requête plus grosse que la limite de jetons par minute (8K en gratuit) ; elle
        # ne passera pas en réessayant : le maillon est sauté pour la journée
        return True, None
    if status != 429:
        return None
    headers = {str(k).lower(): v for k, v in (headers or {}).items()}
    remaining = str(headers.get("x-ratelimit-remaining-requests", "")).strip()
    if remaining == "0":
        reset = _duration(headers.get("x-ratelimit-reset-requests"))
        return True, (now + reset + MARGIN_S) if reset else None
    if re.search(r"per[ _-]?day|daily|PerDay", text, re.IGNORECASE):
        # quota du jour Gemini : renouvelé à minuit, heure du Pacifique (UTC-8, UTC-7 l'été)
        return True, next_midnight_utc(now - PACIFIC_S) + PACIFIC_S + MARGIN_S
    return False, None


def until_from_text(text, now=None):
    """Fin d'épuisement devinée d'après le texte d'une erreur vue en fin de tour : limite par
    minute (« per minute », RPM, TPM) → dans 2 min ; sinon None (minuit UTC, quota du jour)."""
    now = time.time() if now is None else now
    if re.search(r"per[ _-]?min|\bRPM\b|\bTPM\b|tokens per minute", str(text or ""), re.IGNORECASE):
        return now + 120
    return None


def is_free(name):
    """Vrai si le fournisseur `name` est une offre gratuite (préréglage `free`)."""
    if not name:
        return False
    from . import providers
    try:
        return bool(providers.get(name).free)
    except (KeyError, ValueError):
        return False
