"""Usage Codex et dépenses de l'API OpenAI (phase 105), avec un budget mensuel.

- **Codex** (abonnement ChatGPT) : lu dans les sessions que Codex écrit lui-même
  (`~/.codex/sessions/AAAA/MM/JJ/*.jsonl`, événements `token_count`) : jetons du jour et du mois,
  et limites de l'abonnement (fenêtre de 5 h et semaine : pourcentage utilisé, remise à zéro).
- **API OpenAI** (facturée à l'usage) : lue par l'API des coûts de l'organisation
  (`/v1/organization/costs`), avec une clé d'administration que Charles saisit lui-même (interface
  ou `ccs openai cle`). Elle est gardée dans `~/.config/ccs/openai-admin.json` (600) et ne sort
  jamais de cette machine : les clients ne voient que « clé présente » ou non.
- **Budget mensuel** en dollars : alerte à 80 % et 100 % (une fois par mois et par seuil), et
  alerte quand une limite Codex dépasse 90 % (une fois par fenêtre).
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from . import core

COSTS_URL = "https://api.openai.com/v1/organization/costs"
CACHE_TTL_S = 3600          # coûts de l'API : relus au plus une fois par heure
ALERT_PCTS = (80, 100)
LIMIT_ALERT_PCT = 90
MAX_BUDGET = 1_000_000.0
USAGE = "usage : ccs openai [cle [aucune]|budget <montant>|aucun]"


# ---- fichiers -----------------------------------------------------------------------

def _dir():
    return core.xdg_home("config") / "ccs"


def key_path():
    return _dir() / "openai-admin.json"


def budget_path():
    return _dir() / "openai-budget.json"


def cache_path():
    return core.xdg_home("cache") / "ccs" / "openai-couts.json"


def sessions_dir():
    return Path(os.environ.get("CODEX_HOME") or core.paths().home / ".codex") / "sessions"


def _key():
    k = core.load_json(key_path()).get("key")
    return k if isinstance(k, str) and k else None


def has_key():
    return _key() is not None


def valid_key(text):
    k = (text or "").strip()
    return k if k.startswith("sk-") and len(k) >= 20 and " " not in k else None


def clear_key():
    try:
        key_path().unlink()
    except FileNotFoundError:
        pass
    try:
        cache_path().unlink()
    except FileNotFoundError:
        pass


def set_key(text, fetch=None):
    """Garde la clé après l'avoir essayée : une clé refusée par OpenAI n'est pas gardée
    (ValueError). Une panne du réseau n'empêche pas de la garder."""
    key = valid_key(text)
    if not key:
        raise ValueError("Clé invalide : une clé d'administration OpenAI commence par « sk-admin- ».")
    fetch = fetch or fetch_costs
    try:
        data = fetch(key, _month_start(datetime.now()))
    except PermissionError as e:
        raise ValueError(str(e)) from None
    except OSError:
        data = None
    core.atomic_write_json(key_path(), {"key": key, "set": time.time()})
    if data is not None:
        _save_cache(data)
    return True


def load_budget():
    d = core.load_json(budget_path())
    m = d.get("monthly")
    return {"monthly": float(m) if isinstance(m, (int, float)) and m > 0 else None,
            "alerted": d.get("alerted") if isinstance(d.get("alerted"), dict) else {}}


def _write_budget(b):
    core.atomic_write_json(budget_path(), b)


def set_budget(amount):
    """`amount` en dollars, ou None/0 pour retirer le budget."""
    b = load_budget()
    if amount in (None, 0, 0.0):
        b["monthly"] = None
    else:
        a = float(amount)
        if not (0 < a <= MAX_BUDGET):
            raise ValueError("Montant invalide.")
        b["monthly"] = round(a, 2)
    _write_budget(b)
    return b["monthly"]


# ---- API OpenAI -----------------------------------------------------------------------

def _month_start(now):
    return datetime(now.year, now.month, 1).timestamp()


def fetch_costs(key, start, opener=urllib.request.urlopen):
    """[(début du jour, montant en $)] depuis `start`. PermissionError si la clé est refusée,
    OSError si OpenAI est injoignable."""
    days, page = [], None
    for _ in range(10):
        q = {"start_time": int(start), "bucket_width": "1d", "limit": 31}
        if page:
            q["page"] = page
        req = urllib.request.Request(f"{COSTS_URL}?{urllib.parse.urlencode(q)}",
                                     headers={"Authorization": f"Bearer {key}",
                                              "Content-Type": "application/json"})
        try:
            with opener(req, timeout=20) as r:
                body = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise PermissionError("Clé refusée par OpenAI (il faut une clé d'administration "
                                      "de l'organisation).") from None
            raise OSError(f"OpenAI a répondu {e.code}") from None
        except ValueError:
            raise OSError("Réponse illisible d'OpenAI") from None
        for b in body.get("data") or ():
            total = 0.0
            for res in b.get("results") or ():
                v = (res.get("amount") or {}).get("value")
                if isinstance(v, (int, float)):
                    total += float(v)
            days.append([int(b.get("start_time") or 0), round(total, 4)])
        page = body.get("next_page") if body.get("has_more") else None
        if not page:
            break
    days.sort()
    return days


def _save_cache(days, error=None):
    core.atomic_write_json(cache_path(), {"at": time.time(), "days": days, "error": error})


def api_costs(now=None, refresh=False, fetch=None):
    """{"key", "month", "today", "days", "error", "at"} ; relu chez OpenAI au plus une fois
    par heure (ou sur demande)."""
    now = now or datetime.now()
    key = _key()
    out = {"key": key is not None, "month": None, "today": None, "days": [], "error": None,
           "at": None}
    if not key:
        return out
    cache = core.load_json(cache_path())
    start = _month_start(now)
    fresh = (isinstance(cache.get("at"), (int, float))
             and time.time() - cache["at"] < CACHE_TTL_S
             and datetime.fromtimestamp(cache["at"]).month == now.month)
    if refresh or not fresh:
        try:
            days = (fetch or fetch_costs)(key, start)
            _save_cache(days)
            cache = {"at": time.time(), "days": days, "error": None}
        except (PermissionError, OSError) as e:
            _save_cache(cache.get("days") or [], str(e))
            cache = {"at": time.time(), "days": cache.get("days") or [], "error": str(e)}
    days = [d for d in cache.get("days") or () if isinstance(d, list) and len(d) == 2
            and d[0] >= start]
    today0 = datetime(now.year, now.month, now.day).timestamp()
    out.update(days=days, error=cache.get("error"), at=cache.get("at"),
               month=round(sum(d[1] for d in days), 2) if days or not cache.get("error") else None,
               today=round(sum(d[1] for d in days if d[0] >= today0), 2))
    return out


# ---- Codex ----------------------------------------------------------------------------

def _ts(raw):
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _limit_name(minutes):
    if not minutes:
        return "limite"
    if minutes <= 24 * 60:
        h = round(minutes / 60)
        return f"{h} h"
    d = round(minutes / 1440)
    return "semaine" if d == 7 else f"{d} jours"


def codex_usage(now=None, root=None):
    """Jetons Codex du jour et du mois, et dernières limites de l'abonnement connues."""
    now = now or datetime.now()
    root = Path(root or sessions_dir())
    month0 = _month_start(now)
    midnight = datetime(now.year, now.month, now.day)
    today0 = midnight.timestamp()
    # jetons des 7 derniers jours (aujourd'hui compris), pour la courbe de la tuile Codex
    week = [(midnight - timedelta(days=6 - i)).date().isoformat() for i in range(7)]
    week0 = (midnight - timedelta(days=6)).timestamp()
    by_day = dict.fromkeys(week, 0)
    zero = {"input": 0, "cached": 0, "output": 0, "total": 0}
    today, month = dict(zero), dict(zero)
    sessions, last_limits, last_at, plan = 0, None, 0.0, None
    files = []
    if root.is_dir():
        for p in root.rglob("*.jsonl"):
            try:
                if p.stat().st_mtime >= min(month0, week0):
                    files.append(p)
            except OSError:
                pass
    for p in files:
        prev = dict(zero)
        counted = False
        try:
            fh = open(p, errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"token_count"' not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                pl = ev.get("payload") if isinstance(ev, dict) else None
                if not isinstance(pl, dict) or pl.get("type") != "token_count":
                    continue
                ts = _ts(ev.get("timestamp")) or p.stat().st_mtime
                info = pl.get("info") or {}
                tot = info.get("total_token_usage") if isinstance(info, dict) else None
                if isinstance(tot, dict):
                    cur = {"input": int(tot.get("input_tokens") or 0),
                           "cached": int(tot.get("cached_input_tokens") or 0),
                           "output": int(tot.get("output_tokens") or 0),
                           "total": int(tot.get("total_tokens") or 0)}
                    delta = {k: max(0, cur[k] - prev[k]) for k in zero}
                    prev = cur
                    if ts >= week0 and delta["total"]:
                        day = datetime.fromtimestamp(ts).date().isoformat()
                        if day in by_day:
                            by_day[day] += delta["total"]
                    if ts >= month0 and delta["total"]:
                        counted = True
                        for k in zero:
                            month[k] += delta[k]
                            if ts >= today0:
                                today[k] += delta[k]
                rl = pl.get("rate_limits")
                if isinstance(rl, dict) and ts >= last_at:
                    last_limits, last_at = rl, ts
                    plan = rl.get("plan_type") or plan
        sessions += counted
    limits = []
    for slot in ("primary", "secondary"):
        r = (last_limits or {}).get(slot)
        if not isinstance(r, dict) or not isinstance(r.get("used_percent"), (int, float)):
            continue
        reset = _ts(r.get("resets_at"))
        if reset is None and isinstance(r.get("resets_in_seconds"), (int, float)):
            reset = last_at + r["resets_in_seconds"]
        if reset is not None and reset < time.time():
            used = 0.0   # fenêtre déjà remise à zéro depuis la dernière mesure
        else:
            used = float(r["used_percent"])
        limits.append({"name": _limit_name(r.get("window_minutes")), "used_pct": round(used, 1),
                       "resets_at": reset, "window_min": r.get("window_minutes")})
    return {"today": today, "month": month, "sessions": sessions, "limits": limits,
            "by_day": [[d, by_day[d]] for d in week],
            "plan": plan, "at": last_at or None}


# ---- résumé et alertes ---------------------------------------------------------------

def summary(now=None, refresh=False, fetch=None, root=None):
    now = now or datetime.now()
    api = api_costs(now, refresh=refresh, fetch=fetch)
    b = load_budget()
    pct = None
    if b["monthly"] and api["month"] is not None:
        pct = round(100 * api["month"] / b["monthly"], 1)
    return {"month": f"{now:%Y-%m}", "codex": codex_usage(now, root=root), "api": api,
            "budget": {"monthly": b["monthly"], "pct": pct, "alert_pcts": list(ALERT_PCTS)}}


def pending_alerts(now=None, fetch=None, root=None, st=None):
    """Alertes à envoyer maintenant (budget mensuel franchi, limite Codex presque atteinte) ;
    chacune n'est rendue qu'une fois."""
    from .alerts import Alert
    now = now or datetime.now()
    st = st or summary(now, fetch=fetch, root=root)
    b = load_budget()
    alerted = b["alerted"]
    month = st["month"]
    done = set(alerted.get(month) or [])
    out = []
    pct = st["budget"]["pct"]
    if pct is not None:
        for t in ALERT_PCTS:
            if pct >= t and f"budget:{t}" not in done:
                done.add(f"budget:{t}")
                out.append(Alert(f"openai-budget:{month}:{t}", "Budget OpenAI",
                                 f"{st['api']['month']:.2f} $ dépensés ce mois sur "
                                 f"{st['budget']['monthly']:.2f} $ ({pct:.0f} %)",
                                 2 if t >= 100 else 1))
    for lim in st["codex"]["limits"]:
        if lim["used_pct"] >= LIMIT_ALERT_PCT and lim.get("resets_at"):
            tag = f"codex:{lim['name']}:{int(lim['resets_at'])}"
            if tag not in done:
                done.add(tag)
                when = datetime.fromtimestamp(lim["resets_at"]).strftime("%d/%m %H:%M")
                out.append(Alert(f"openai-{tag}", "Limite Codex",
                                 f"Limite « {lim['name']} » utilisée à {lim['used_pct']:.0f} %, "
                                 f"remise à zéro le {when}", 1))
    if out:
        alerted = {month: sorted(done)}   # on n'oublie que les mois passés
        _write_budget({"monthly": b["monthly"], "alerted": alerted})
    return out


# ---- ligne de commande ------------------------------------------------------------------

def _tokens(n):
    return f"{n / 1e6:.2f} M" if n >= 1e6 else f"{n / 1e3:.1f} k" if n >= 1e3 else str(n)


def format_text(st):
    c, a, b = st["codex"], st["api"], st["budget"]
    lines = [f"Codex : {_tokens(c['today']['total'])} jetons aujourd'hui, "
             f"{_tokens(c['month']['total'])} ce mois ({c['sessions']} session(s))"]
    for lim in c["limits"]:
        when = (datetime.fromtimestamp(lim["resets_at"]).strftime("%d/%m %H:%M")
                if lim.get("resets_at") else "?")
        lines.append(f"  limite {lim['name']} : {lim['used_pct']:.0f} % (remise à zéro {when})")
    if not a["key"]:
        lines.append("API OpenAI : pas de clé d'administration (ccs openai cle)")
    else:
        m = "?" if a["month"] is None else f"{a['month']:.2f} $"
        lines.append(f"API OpenAI : {m} ce mois, {a['today'] or 0:.2f} $ aujourd'hui")
        if a["error"]:
            lines.append(f"  {a['error']}")
    if b["monthly"]:
        lines.append(f"Budget mensuel : {b['monthly']:.2f} $"
                     + (f" ({b['pct']:.0f} % utilisés)" if b["pct"] is not None else ""))
    return "\n".join(lines)


def command(args, read_key=None, out=print):
    if not args:
        out(format_text(summary(refresh=True)))
        return 0
    if args[0] == "cle":
        if args[1:2] in (["aucune"], ["aucun"]):
            clear_key()
            out("Clé d'administration OpenAI effacée.")
            return 0
        if read_key is None:
            import getpass
            import sys
            read_key = (lambda: getpass.getpass("Clé d'administration OpenAI : ")) \
                if sys.stdin.isatty() else (lambda: sys.stdin.readline())
        try:
            set_key(read_key())
        except ValueError as e:
            out(str(e))
            return 1
        out("Clé gardée (fichier 600, jamais envoyée aux autres appareils).")
        return 0
    if args[0] == "budget" and len(args) == 2:
        from .budget import parse_amount
        raw = args[1]
        try:
            amount = None if raw.lower() in ("aucun", "none", "0") else parse_amount(raw)
            if amount is None and raw.lower() not in ("aucun", "none", "0"):
                raise ValueError(raw)
            set_budget(amount)
        except (ValueError, TypeError):
            out("Montant invalide.")
            return 1
        out("Budget retiré." if amount is None else f"Budget mensuel : {amount:.2f} $")
        return 0
    out(USAGE)
    return 2
