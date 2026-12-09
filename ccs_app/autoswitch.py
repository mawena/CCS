"""Bascule automatique : décision (pure) et exécution (via `ccs use`)."""

from dataclasses import dataclass

from . import core
from .forecast import STALE_S, best_account, effective_percent

COOLDOWN_S = 300
MANUAL_RESPECT_S = 300
MANUAL_OVERRIDE = 99.5

# `detail.mode` des bascules dans l'historique : « auto », « early » (orchestrateur, quota sur le
# point d'expirer), « blocked » (hook StopFailure), « manual », « initial ».
EARLY, BLOCKED = "early", "blocked"
# modes d'avant la 1.0.0, relus : compatibilité 1.x, à retirer en 2.0
OLD_MODES = {"anticipee": EARLY, "blocage": BLOCKED}


def switch_mode(detail):
    """Mode d'une bascule (ou d'un échec de bascule) de l'historique, ancien nom ramené au nouveau."""
    mode = detail.get("mode") if isinstance(detail, dict) else None
    return OLD_MODES.get(mode, mode)


@dataclass
class Decision:
    action: str  # "none" | "switch" | "exhausted"
    target: str | None
    reason: str
    source: str | None = None
    source_reset: float | None = None
    # Précisions gardées dans l'événement de bascule pour le journal (switch_log) :
    # pourcentage et seuil, projection, quota qui expire…
    detail: dict | None = None


def none(reason):
    return Decision("none", None, reason)


def _blocked_until(a, now, max_session, max_weekly):
    """Moment où le compte redevient utilisable (None si inconnu)."""
    times = []
    for lim in a.limits:
        cap = max_session if lim.kind == "session" else max_weekly
        if effective_percent(lim, now) >= cap and lim.resets_at:
            times.append(lim.resets_at)
    return max(times) if times else None


def decide(accounts, active, fc, settings, now, events, poll_s, reserve=frozenset()):
    cfg = settings["auto_switch"]
    if not cfg["enabled"]:
        return none("bascule automatique désactivée")
    if active is None:
        return none("compte actif non enregistré dans un profil")
    act = next((a for a in accounts if a.name == active), None)
    if act is None or not act.limits or act.fetched_at is None:
        return none("pas de données pour le compte actif")
    ts = now.timestamp()
    if ts - act.fetched_at > STALE_S:
        return none("données du compte actif périmées")

    current = act.max_effective(now)
    projected = effective_percent(act.session, now)
    if fc is not None and fc.rate_per_min:
        projected += fc.rate_per_min * poll_s / 60
    if current < cfg["threshold"] and projected < 100:
        return none(f"{active} à {current:.0f} %")

    switches = [e for e in events if e.type == "switch"]
    autos = [e for e in switches if e.detail.get("mode") == "auto"]
    if autos and ts - autos[-1].ts < COOLDOWN_S:
        return none("bascule automatique récente")
    last = switches[-1] if switches else None
    if (last and last.detail.get("mode") == "manual" and last.profile == active
            and ts - last.ts < MANUAL_RESPECT_S and current < MANUAL_OVERRIDE):
        return none("bascule manuelle récente respectée")

    exclude = {active}
    for e in autos:
        left = e.detail.get("from")
        until = e.detail.get("from_reset")
        if left and (until is None or until > ts):
            exclude.add(left)

    # Une cible doit avoir des données fraîches et sans erreur (jeton révoqué,
    # réseau…) : on ne bascule jamais sur la foi d'un vieux pourcentage.
    eligible = [a for a in accounts if a.name == active or
                (not a.blocking_error and a.fetched_at is not None and ts - a.fetched_at <= STALE_S)]
    source_reset = act.session.resets_at.timestamp() if act.session and act.session.resets_at else None
    rec = best_account(eligible, now, exclude,
                       max_session=cfg["target_max_session"], max_weekly=cfg["target_max_weekly"],
                       reserve=reserve)
    if rec:
        detail = {"percent": round(current, 1), "threshold": cfg["threshold"]}
        if current < cfg["threshold"]:
            detail["projected"] = round(projected, 1)  # bascule sur la projection
        return Decision("switch", rec.name,
                        f"{active} à {current:.0f} % → {rec.name} ({rec.reason})",
                        active, source_reset, detail)

    upcoming = []
    for a in eligible:
        if a.name == active or not a.limits:
            continue
        t = _blocked_until(a, now, cfg["target_max_session"], cfg["target_max_weekly"])
        if t:
            upcoming.append((t, a.name))
    if upcoming:
        t, name = min(upcoming)
        nxt = f"prochain disponible : {name} à {t.astimezone():%H:%M}"
    else:
        nxt = "prochain disponible : inconnu"
    return Decision("exhausted", None,
                    f"tous les comptes sont presque épuisés ; {nxt}", active, source_reset)


def rescue(accounts, active, settings, now, reserve=frozenset()):
    """Bascule de secours quand une session vient d'être bloquée (limite atteinte) :
    pas de seuil ni de délai, mais une cible aux données fraîches et sans erreur
    bloquante, sous 95 % de session et de semaine."""
    ts = now.timestamp()
    eligible = [a for a in accounts if a.name != active and not a.blocking_error
                and a.fetched_at is not None and ts - a.fetched_at <= STALE_S]
    rec = best_account(eligible, now, max_session=95,
                       max_weekly=settings["auto_switch"]["target_max_weekly"], reserve=reserve)
    if rec:
        return Decision("switch", rec.name, f"{active} bloqué → {rec.name} ({rec.reason})", active, None)
    upcoming = sorted((t, a.name) for a in accounts if a.name != active and a.limits
                      for t in [_blocked_until(a, now, 95, 95)] if t)
    nxt = (f"prochain disponible : {upcoming[0][1]} à {upcoming[0][0].astimezone():%H:%M}"
           if upcoming else "pas de prochaine disponibilité connue")
    return Decision("exhausted", None, nxt, active, None)


def execute(decision, store, now, mode="auto"):
    if decision.action != "switch":
        return False
    r = core.run_ccs(["use", decision.target], timeout=120)
    ts = now.timestamp()
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip().replace("ccs: ", "")
        store.add_event(ts, "error", decision.target, {
            "op": "auto_switch", "message": msg, "mode": mode, "from": decision.source,
            "reason": decision.reason})
        return False
    detail = dict(decision.detail or {})
    detail.update({"mode": mode, "from": decision.source, "from_reset": decision.source_reset,
                   "reason": decision.reason})
    store.add_event(ts, "switch", decision.target, detail)
    return True
