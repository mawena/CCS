"""Dépenses des services passés par le proxy OpenAI (Venice…) : prix, journal, plafond du jour.

Chaque réponse ajoute une ligne à `~/.local/state/ccs/depenses-api.jsonl` (heure, fournisseur,
modèle, session, jetons d'entrée, en cache, de sortie, coût en $). Les prix viennent du
catalogue du service (`/models`, gardé une heure), sinon de la table ci-dessous.
"""

import json
import threading
import time
import urllib.request
from datetime import datetime

from . import core

# $ par million de jetons : (entrée, sortie, entrée en cache). Secours si /models est muet.
KNOWN_PRICES = {
    "deepseek-v4-1-flash-1017-uncensored": (0.33, 1.32, 0.00825),
    "deepseek-v4-flash-0731": (0.13, 0.26, 0.028),
    "qwen-3-8-flash": (0.14, 0.49, 0.014),
    "glm-5-3-flash-uncensored": (0.165, 0.55, 0.033),
    "minimax-m3-1-flash": (0.1875, 0.75, 0.01875),
}
PRICES_TTL_S = 3600
_lock = threading.Lock()
_prices = {}        # base_url -> (heure, {modèle: (entrée, sortie, cache)})
_today = {}         # (jour, fournisseur) -> $ (tenu à jour en mémoire, relu au démarrage)
_sessions = {}      # (fournisseur, session) -> $ (idem)


def log_path():
    return core.ccs_dir("state") / "depenses-api.jsonl"


def _usd(value):
    if isinstance(value, dict):
        value = value.get("usd")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_catalog(data):
    out = {}
    for m in data.get("data") or ():
        pricing = (m.get("model_spec") or {}).get("pricing") or m.get("pricing") or {}
        inp, outp = _usd(pricing.get("input")), _usd(pricing.get("output"))
        if m.get("id") and inp is not None and outp is not None:
            cache = _usd(pricing.get("cache_input"))
            out[m["id"]] = (inp, outp, inp if cache is None else cache)
    return out


def prices(base_url, timeout=10):
    """{modèle: (entrée, sortie, cache)} en $/M, depuis `<base_url>/models` (gardé une heure)."""
    with _lock:
        hit = _prices.get(base_url)
        if hit and time.time() - hit[0] < PRICES_TTL_S:
            return hit[1]
    try:
        req = urllib.request.Request(base_url + "/models", headers={"User-Agent": "ccs"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            found = _parse_catalog(json.load(r))
    except (OSError, ValueError):
        found = {}
    table = {**KNOWN_PRICES, **found}
    with _lock:
        _prices[base_url] = (time.time(), table)
    return table


def cost(usage, price):
    """Coût en $ d'une consommation au format Anthropic (input_tokens = hors cache)."""
    if not price:
        return 0.0
    inp, outp, cache = price
    return (usage.get("input_tokens", 0) * inp + usage.get("cache_read_input_tokens", 0) * cache
            + usage.get("output_tokens", 0) * outp) / 1e6


def _day(ts=None):
    return datetime.fromtimestamp(ts or time.time()).strftime("%Y-%m-%d")


def entries(path=None):
    try:
        with open(path or log_path(), encoding="utf-8") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except FileNotFoundError:
        return


def spent_today(provider, path=None):
    """$ dépensés aujourd'hui chez ce fournisseur."""
    key = (_day(), provider)
    with _lock:
        if key in _today:
            return _today[key]
    total = sum(float(e.get("usd") or 0) for e in entries(path)
                if e.get("provider") == provider and str(e.get("t", "")).startswith(key[0]))
    with _lock:
        _today.setdefault(key, total)
        return _today[key]


def spent_session(provider, session, path=None):
    """$ dépensés par cette session chez ce fournisseur (tous jours confondus)."""
    if not session:
        return 0.0
    key = (provider, session)
    with _lock:
        if key in _sessions:
            return _sessions[key]
    total = sum(float(e.get("usd") or 0) for e in entries(path)
                if e.get("provider") == provider and e.get("session") == session)
    with _lock:
        _sessions.setdefault(key, total)
        return _sessions[key]


def session_cost(session, path=None):
    """$ dépensés par cette session, tous fournisseurs confondus (lu dans le journal)."""
    if not session:
        return 0.0
    return sum(float(e.get("usd") or 0) for e in entries(path) if e.get("session") == session)


def totals(path=None):
    """({session: $}, $ du jour tous fournisseurs) en une lecture du journal."""
    by, today, day = {}, 0.0, _day()
    for e in entries(path):
        usd = float(e.get("usd") or 0)
        if e.get("session"):
            by[e["session"]] = by.get(e["session"], 0.0) + usd
        if str(e.get("t", "")).startswith(day):
            today += usd
    return by, today


BALANCES_TTL_S = 600
_balances = {}      # « all » -> (heure, {libellé: $})


def _get_json(url, key, timeout):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key, "User-Agent": "ccs"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def balance(provider, timeout=8):
    """Crédit restant en $ chez ce fournisseur (Venice, OpenRouter), ou None s'il est illisible."""
    from . import providers
    host = provider.base_url.split("/")[2] if "://" in provider.base_url else ""
    if host not in ("api.venice.ai", "openrouter.ai") or providers.key_problem(provider):
        return None
    try:
        with open(provider.key_path(), encoding="utf-8") as f:
            key = f.read().strip()
        if host == "api.venice.ai":
            data = _get_json("https://api.venice.ai/api/v1/api_keys/rate_limits", key, timeout)
            return float((data.get("data") or {}).get("balances", {}).get("USD") or 0)
        data = (_get_json("https://openrouter.ai/api/v1/credits", key, timeout).get("data") or {})
        return max(0.0, float(data.get("total_credits") or 0) - float(data.get("total_usage") or 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def balances(max_age=BALANCES_TTL_S):
    """{libellé: $} des fournisseurs dont le solde est lisible (gardé dix minutes)."""
    with _lock:
        hit = _balances.get("all")
        if hit and time.time() - hit[0] < max_age:
            return hit[1]
    from . import providers
    found = {}
    try:
        known = providers.load()
    except (OSError, ValueError):
        known = {}
    for prov in known.values():
        usd = balance(prov)
        if usd is not None:
            found[prov.label] = round(usd, 2)
    with _lock:
        _balances["all"] = (time.time(), found)
    return found


_refreshing = threading.Event()


def balances_soon():
    """Soldes gardés en mémoire, sans attendre le réseau : relus en arrière-plan s'ils sont vieux."""
    with _lock:
        hit = _balances.get("all")
    if (not hit or time.time() - hit[0] >= BALANCES_TTL_S) and not _refreshing.is_set():
        _refreshing.set()

        def run():
            try:
                balances()
            finally:
                _refreshing.clear()
        threading.Thread(target=run, name="ccs-soldes", daemon=True).start()
    return hit[1] if hit else {}


def record(provider, base_url, model, session, usage, path=None):
    """Ajoute la consommation d'une réponse au journal ; renvoie son coût en $."""
    if not usage:
        return 0.0
    usd = cost(usage, prices(base_url).get(model))
    line = {"t": datetime.now().isoformat(timespec="seconds"), "provider": provider,
            "model": model, "session": session or "",
            "in": usage.get("input_tokens", 0), "cache": usage.get("cache_read_input_tokens", 0),
            "out": usage.get("output_tokens", 0), "usd": round(usd, 6)}
    spent_today(provider, path)       # charge le total du jour avant d'y ajouter
    spent_session(provider, session, path)
    with _lock:
        key = (_day(), provider)
        _today[key] = _today.get(key, 0.0) + usd
        if session:
            _sessions[(provider, session)] = _sessions.get((provider, session), 0.0) + usd
        p = path or log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    return usd


def summary(days=1, path=None, out=None):
    """Résumé des dépenses des `days` derniers jours : par jour, fournisseur et session."""
    since = _day(time.time() - (days - 1) * 86400)
    by_day, by_session = {}, {}
    for e in entries(path):
        day = str(e.get("t", ""))[:10]
        if day < since:
            continue
        k = (day, e.get("provider"))
        d = by_day.setdefault(k, [0.0, 0, 0, 0, 0])
        d[0] += float(e.get("usd") or 0)
        d[1] += int(e.get("in") or 0)
        d[2] += int(e.get("cache") or 0)
        d[3] += int(e.get("out") or 0)
        d[4] += 1
        s = (e.get("provider"), e.get("session") or "?")
        by_session[s] = by_session.get(s, 0.0) + float(e.get("usd") or 0)
    lines = []
    if not by_day:
        lines.append("Aucune dépense enregistrée.")
    for (day, prov), (usd, inp, cache, outp, n) in sorted(by_day.items()):
        total_in = inp + cache
        rate = f"{100 * cache / total_in:.0f} %" if total_in else "—"
        lines.append(f"{day} {prov:<10} {usd:8.3f} $  {n} appels, entrée {total_in:,} jetons "
                     f"(cache {rate}), sortie {outp:,}".replace(",", " "))
    top = sorted(by_session.items(), key=lambda kv: -kv[1])[:5]
    if top and len(by_session) > 1:
        lines.append("Sessions les plus chères :")
        lines += [f"  {prov} {sess[:16]:<16} {usd:8.3f} $" for (prov, sess), usd in top]
    text = "\n".join(lines)
    if out is not None:
        print(text, file=out)
    return text
