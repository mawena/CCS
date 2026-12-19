"""Coûts complets du mois au même endroit (phase 118).

Postes, tous ramenés en dollars :

- **Abonnements** Claude et ChatGPT : montants fixes saisis dans `settings["couts"]["abonnements"]`
  (liste de `{nom, montant, devise}`), convertis avec `couts.taux`.
- **Modal** : `modal billing summary --json --profile <profil>` pour chaque profil de
  `~/.modal.toml`. Seuls les NOMS de profils sont lus dans ce fichier : les jetons ne sont jamais
  lus, affichés ni journalisés (c'est la CLI qui les utilise). La limite de dépense du compte n'est
  pas exposée par la CLI : l'interface le dit.
- **API OpenAI** : `openai_usage.api_costs` (clé d'administration déjà enregistrée).
- **Codemagic** : pas d'API de facturation avec les jetons présents (ils servent à lancer des
  constructions) : montant saisi à la main (`couts.codemagic`).
- **API Anthropic** : pas d'API de facturation accessible avec une clé d'inférence : montant saisi
  à la main (`couts.anthropic_api`). Indicatif, hors total : l'équivalent API de l'usage Claude
  Code du mois (`costs.period_cost`), ce que l'abonnement aurait coûté au jeton.

Les appels réseau ne bloquent jamais l'appelant : ils tournent dans un fil, le résultat est gardé
(mémoire et `~/.cache/ccs/couts.json`) et `mois()` rend tout de suite le dernier relevé.
"""

import json
import logging
import subprocess
import threading
import time
import tomllib
from datetime import datetime
from pathlib import Path

from . import core

log = logging.getLogger("ccs.couts")

TTL_S = 3600            # relevé distant refait au plus une fois par heure
WAIT_S = 3.0            # attente maximale d'un relevé demandé (le reste continue en fond)
MODAL_TIMEOUT_S = 25
USAGE = "usage : ccs couts [actualiser]"

_lock = threading.Lock()
_thread = None
_memo = {}              # {"at", "mois", "modal", "openai", "equivalent"}


def cache_path():
    return core.xdg_home("cache") / "ccs" / "couts.json"


def modal_config_path():
    return core.paths().home / ".modal.toml"


# ---- relevés distants ---------------------------------------------------------------------

def modal_profiles(path=None):
    """Noms des profils Modal (jamais leurs jetons : le reste du fichier est jeté tout de suite)."""
    try:
        data = tomllib.loads(Path(path or modal_config_path()).read_text())
    except (OSError, ValueError):
        return []
    return [str(n) for n, v in data.items() if isinstance(v, dict)]


def _modal_run(profile):
    return subprocess.run(["modal", "billing", "summary", "--json", "--profile", profile],
                          capture_output=True, text=True, timeout=MODAL_TIMEOUT_S, check=False)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def modal_profile(profile, run=None):
    """{profil, depense, consomme, credits, erreur} pour le mois en cours. La sortie d'erreur de
    la CLI n'est jamais gardée (elle pourrait citer la configuration)."""
    out = {"profil": profile, "depense": None, "consomme": None, "credits": None, "erreur": None}
    try:
        r = (run or _modal_run)(profile)
        if r.returncode != 0:
            out["erreur"] = "Modal a refusé la demande (limite atteinte ou profil invalide)."
            return out
        d = json.loads(r.stdout)
        out["depense"] = _num(d.get("billed_cost"))
        out["consomme"] = _num(d.get("metered_cost"))
        adj = d.get("adjustments") or {}
        out["credits"] = _num(adj.get("credits"))
        if out["depense"] is None:
            out["erreur"] = "Réponse de Modal illisible."
    except FileNotFoundError:
        out["erreur"] = "La commande « modal » est absente de cette machine."
    except subprocess.TimeoutExpired:
        out["erreur"] = "Modal n'a pas répondu à temps."
    except (ValueError, AttributeError):
        out["erreur"] = "Réponse de Modal illisible."
    return out


def fetch_modal(profiles=None, run=None):
    names = modal_profiles() if profiles is None else profiles
    results = [None] * len(names)

    def one(i, name):
        results[i] = modal_profile(name, run)
    threads = [threading.Thread(target=one, args=(i, n), daemon=True) for i, n in enumerate(names)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(MODAL_TIMEOUT_S + 5)
    return [r or {"profil": n, "depense": None, "consomme": None, "credits": None,
                  "erreur": "Modal n'a pas répondu à temps."} for r, n in zip(results, names)]


def fetch_openai(now=None):
    from . import openai_usage
    a = openai_usage.api_costs(now)
    return {"cle": a["key"], "montant": a["month"], "erreur": a["error"]}


def fetch_equivalent(now=None):
    from . import costs
    now = now or datetime.now()
    start = datetime(now.year, now.month, 1).timestamp()
    c = costs.period_cost(core.paths().config_dir / "projects", start, now.timestamp())
    return round(float(getattr(c, "dollars", 0) or 0), 2)


# ---- cache --------------------------------------------------------------------------------

def _month(now):
    return f"{now:%Y-%m}"


def _load_memo(now):
    if _memo.get("mois") == _month(now):
        return
    disk = core.load_json(cache_path())
    _memo.clear()
    if disk.get("mois") == _month(now):
        _memo.update(disk)


def _refresh(now, fetchers):
    """Relève les sources distantes (une par une : l'échec de l'une ne perd pas les autres)."""
    res = {}
    for name, fn in fetchers.items():
        try:
            res[name] = fn()
        except Exception:  # noqa: BLE001 — une source en panne ne bloque pas les autres
            log.warning("coûts : relevé « %s » impossible", name, exc_info=False)
    with _lock:
        _load_memo(now)
        _memo.update(res)
        _memo.update(mois=_month(now), at=time.time())
        try:
            core.atomic_write_json(cache_path(), dict(_memo))
        except OSError:
            log.warning("coûts : cache non écrit")


def _start(now, fetchers):
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return _thread
        _thread = threading.Thread(target=_refresh, args=(now, fetchers), name="ccs-couts", daemon=True)
        _thread.start()
        return _thread


# ---- agrégat ------------------------------------------------------------------------------

def _taux(cfg, devise):
    d = (devise or "USD").upper()
    if d in ("USD", "$"):
        return 1.0
    t = (cfg.get("taux") or {}).get(d)
    return float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else None


def abonnements(cfg):
    """Entrées valides de `couts.abonnements` : [{nom, montant, devise}] (les autres sont ignorées)."""
    out = []
    for a in cfg.get("abonnements") or ():
        if not isinstance(a, dict):
            continue
        nom = " ".join(str(a.get("nom") or "").split())[:60]
        m = a.get("montant")
        if not nom or isinstance(m, bool) or not isinstance(m, (int, float)) or not 0 <= m <= 1_000_000:
            continue
        devise = str(a.get("devise") or "USD").upper()[:5]
        out.append({"nom": nom, "montant": round(float(m), 2), "devise": devise})
    return out


def _poste(pid, nom, groupe, montant=None, devise="USD", etat="ok", detail="", usd=None, indicatif=False):
    return {"id": pid, "nom": nom, "groupe": groupe, "montant": montant, "devise": devise,
            "usd": usd, "etat": etat, "detail": detail, "indicatif": indicatif, "part": None}


def postes(cfg, memo):
    """Liste des postes du mois, à partir des réglages et du dernier relevé distant."""
    out = []
    for i, a in enumerate(abonnements(cfg)):
        t = _taux(cfg, a["devise"])
        usd = round(a["montant"] * t, 2) if t else None
        out.append(_poste(f"abo{i}", a["nom"], "Abonnements", a["montant"], a["devise"],
                          "ok" if t else "erreur",
                          "" if t else f"Taux de change {a['devise']} → $ manquant (couts.taux).", usd))
    # Modal : un poste par profil
    modal = memo.get("modal")
    if modal is None:
        out.append(_poste("modal", "Modal", "Calcul", etat="attente",
                          detail="Relevé en cours…" if memo.get("at") is None
                          else "Pas encore de relevé."))
    elif not modal:
        out.append(_poste("modal", "Modal", "Calcul", etat="vide",
                          detail="Aucun profil dans ~/.modal.toml sur cette machine."))
    for m in modal or ():
        if m.get("erreur"):
            out.append(_poste(f"modal:{m['profil']}", f"Modal · {m['profil']}", "Calcul",
                              etat="erreur", detail=m["erreur"]))
        else:
            extra = ""
            if m.get("consomme") is not None and m.get("credits"):
                extra = f"Consommé {m['consomme']:.2f} $, crédits {m['credits']:.2f} $."
            out.append(_poste(f"modal:{m['profil']}", f"Modal · {m['profil']}", "Calcul",
                              m["depense"], "USD", "ok", extra, m["depense"]))
    # API OpenAI
    o = memo.get("openai")
    if o is None:
        out.append(_poste("openai", "API OpenAI", "API", etat="attente", detail="Relevé en cours…"))
    elif not o.get("cle"):
        out.append(_poste("openai", "API OpenAI", "API", etat="non_configure",
                          detail="Pas de clé d'administration : ajoute-la dans « OpenAI et Codex »."))
    elif o.get("montant") is None:
        out.append(_poste("openai", "API OpenAI", "API", etat="erreur",
                          detail=o.get("erreur") or "Relevé indisponible."))
    else:
        out.append(_poste("openai", "API OpenAI", "API", o["montant"], "USD", "ok",
                          o.get("erreur") or "", o["montant"]))
    # Saisis à la main
    for pid, nom, groupe, hint in (
            ("anthropic", "API Anthropic", "API",
             "Pas de relevé automatique : saisis le montant lu sur console.anthropic.com."),
            ("codemagic", "Codemagic", "Calcul",
             "Pas de relevé automatique : saisis le montant lu sur codemagic.io.")):
        v = cfg.get("anthropic_api" if pid == "anthropic" else "codemagic")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            out.append(_poste(pid, nom, groupe, float(v), "USD", "ok", "Saisi à la main.", float(v)))
        else:
            out.append(_poste(pid, nom, groupe, etat="non_configure", detail=hint))
    eq = memo.get("equivalent")
    if eq is not None:
        out.append(_poste("equivalent", "Claude Code (équivalent API)", "Indicatif", float(eq), "USD", "ok",
                          "Ce que l'usage aurait coûté au jeton : déjà couvert par l'abonnement, "
                          "hors total.", float(eq), indicatif=True))
    return out


def totaux(liste):
    comptes = [p for p in liste if p["usd"] is not None and not p["indicatif"]]
    total = round(sum(p["usd"] for p in comptes), 2)
    for p in liste:
        p["part"] = (round(100 * p["usd"] / total, 1)
                     if total > 0 and p["usd"] is not None and not p["indicatif"] else None)
    return total


def mois(now=None, refresh=False, settings=None, wait=WAIT_S, fetchers=None):
    """Coûts du mois : {mois, total, postes, at, en_cours, modal_limite_connue}. Rend tout de suite
    le dernier relevé ; un relevé trop vieux (ou demandé par `refresh`) part en fond et on
    l'attend `wait` secondes au plus."""
    now = now or datetime.now()
    if settings is None:
        from .settings import load_settings
        settings = load_settings()
    cfg = settings.get("couts") or {}
    fetchers = fetchers or {"modal": fetch_modal, "openai": lambda: fetch_openai(now),
                            "equivalent": lambda: fetch_equivalent(now)}
    with _lock:
        _load_memo(now)
        at = _memo.get("at")
    if refresh or at is None or time.time() - at > TTL_S:
        t = _start(now, fetchers)
        if wait:
            t.join(wait)
    with _lock:
        _load_memo(now)
        memo = dict(_memo)
    liste = postes(cfg, memo)
    total = totaux(liste)
    return {"mois": _month(now), "total": total, "postes": liste, "at": memo.get("at"),
            "en_cours": _thread is not None and _thread.is_alive(),
            "modal_limite_connue": False}


def reset():
    """Oublie le relevé gardé (tests)."""
    global _thread
    _memo.clear()
    _thread = None


def save_config(params):
    """Enregistre les montants saisis (abonnements, Codemagic, API Anthropic). ValueError si faux."""
    from .settings import load_settings, save_settings
    s = load_settings()
    c = s.setdefault("couts", {})
    if "abonnements" in params:
        raw = params["abonnements"]
        if not isinstance(raw, list) or len(raw) > 30:
            raise ValueError("Liste d'abonnements invalide.")
        clean = abonnements({"abonnements": raw})
        if len(clean) != len(raw):
            raise ValueError("Chaque abonnement a un nom et un montant positif.")
        for a in clean:
            if _taux(c, a["devise"]) is None:
                raise ValueError(f"Devise inconnue : {a['devise']} (taux à ajouter dans couts.taux).")
        c["abonnements"] = clean
    for k in ("codemagic", "anthropic_api"):
        if k in params:
            v = params[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1_000_000:
                raise ValueError("Montant invalide.")
            c[k] = round(float(v), 2)
    save_settings(s)
    return c


# ---- ligne de commande -----------------------------------------------------------------

def format_text(st):
    lines = [f"Coûts de {st['mois']} : {st['total']:.2f} $"]
    for p in st["postes"]:
        if p["usd"] is not None:
            part = f" ({p['part']:.0f} %)" if p["part"] is not None else " (indicatif)"
            orig = f" [{p['montant']:.2f} {p['devise']}]" if p["devise"] != "USD" else ""
            lines.append(f"  {p['nom']} : {p['usd']:.2f} ${orig}{part}")
        else:
            lines.append(f"  {p['nom']} : — {p['detail']}")
    return "\n".join(lines)


def command(args, out=print):
    if args and args[0] not in ("actualiser",):
        out(USAGE)
        return 2
    out(format_text(mois(refresh=True, wait=60)))
    return 0
