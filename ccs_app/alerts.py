"""Alertes : quoi notifier, une seule fois par seuil et par fenêtre.

Pur, sauf le conseil de modèle qui lit la fin des journaux récents (avec cache), et
seulement quand le compte actif dépasse son seuil sans que le conseil de cette fenêtre
ait déjà été donné ; et le bilan de la semaine et le rapport mensuel, calculés dans un fil une fois dus.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .forecast import effective_percent, fmt_days, fmt_when, weekly_forecast

log = logging.getLogger("ccs.alerts")

# L'API renvoie des heures de réinitialisation qui varient de quelques
# secondes d'un appel à l'autre : on identifie une fenêtre à 10 min près.
WINDOW_ROUND_S = 600
RESET_MOVE = timedelta(minutes=30)
# Une réinitialisation n'est signalée que si le compte était bien entamé :
# avec l'orchestrateur, les fenêtres se renouvellent toutes les 5 h.
RESET_ALERT_MIN = 80


@dataclass
class Alert:
    key: str
    title: str
    body: str
    urgency: int  # 0 bas, 1 normal, 2 critique
    actions: tuple = ()  # ((clé, libellé), …) : boutons de la notification
    default: str | None = None  # clé invoquée par un clic sur la notification elle-même


def window_id(dt):
    return str(int(round(dt.timestamp() / WINDOW_ROUND_S))) if dt else "none"


def _hhmm(dt):
    return f"{dt.astimezone():%H:%M}"


def _suggestion(best, active):
    if best and best.name != active:
        return f"Meilleur compte : {best.name} ({best.reason}) — ccs {best.name}"
    return ""


def _switch_button(best, active):
    return ((f"use:{best.name}", f"Basculer sur {best.name}"),) if best and best.name != active else ()


def _session_alerts(acc, fc, best, cfg, now, sent):
    s = acc.session
    pct = effective_percent(s, now)
    buttons = _switch_button(best, acc.name)
    out = []
    for t in sorted(cfg["session_thresholds"], reverse=True):
        if pct < t:
            continue
        key = f"session{t}:{acc.name}:{window_id(s.resets_at)}"
        if key not in sent:
            out.append(Alert(key, f"{acc.name} : session à {pct:.0f} %",
                             _suggestion(best, acc.name) or "Aucun autre compte disponible.",
                             2 if t >= 95 else 1, buttons))
        break  # seul le plus haut seuil franchi compte
    if (fc is not None and fc.verdict == "limit" and fc.eta is not None
            and fc.eta - now <= timedelta(minutes=cfg["eta_minutes"])):
        key = f"eta:{acc.name}:{window_id(s.resets_at if s else None)}"
        if key not in sent:
            body = f"Limite de session estimée vers {_hhmm(fc.eta)}."
            sug = _suggestion(best, acc.name)
            out.append(Alert(key, f"{acc.name} : limite bientôt atteinte",
                             f"{body} {sug}".strip(), 1, buttons))
    return out


def _reset_alert(acc, prev, now, sent):
    cur = acc.session
    if prev is None or cur is None or prev.percent < RESET_ALERT_MIN:
        return None
    moved = (cur.resets_at is not None and prev.resets_at is not None
             and cur.resets_at - prev.resets_at > RESET_MOVE)
    if effective_percent(cur, now) > 0 and not moved:
        return None
    key = f"reset:{acc.name}:{window_id(prev.resets_at)}"
    if key in sent:
        return None
    return Alert(key, f"{acc.name} est de nouveau disponible",
                 f"Session réinitialisée ({effective_percent(cur, now):.0f} %).", 0)


def _weekly_forecast_alert(acc, wf, pace, cfg, now, sent):
    """Limite hebdomadaire prévue dans moins de N jours, avant la réinitialisation."""
    if not cfg["weekly_forecast"] or wf is None or wf.verdict != "limit" or wf.eta is None:
        return None
    if wf.eta - now > timedelta(days=cfg["weekly_forecast_days"]):
        return None
    key = f"weekly_forecast:{acc.name}:{window_id(acc.weekly.resets_at)}"
    if key in sent:
        return None
    reset = acc.weekly.resets_at
    if wf.eta <= now:
        return Alert(key, f"{acc.name} : limite de la semaine atteinte",
                     f"Réinitialisation {fmt_when(reset, now)}.", 1)
    rate = f" ({wf.rate_per_day:.0f} %/jour)" if wf.rate_per_day else ""
    budget = (f" Pour tenir jusqu'au bout : {pace.per_day_budget:.0f} %/jour."
              if pace is not None else "")
    return Alert(key, f"{acc.name} : semaine épuisée {fmt_when(wf.eta, now)}",
                 f"Au rythme actuel{rate}, la limite hebdomadaire sera atteinte "
                 f"{fmt_days(wf.days_before_reset or 0)} avant la réinitialisation "
                 f"({fmt_when(reset, now)}).{budget}", 1)


def pending_alerts(accounts, active, fc, paces, best, settings, now, sent_keys, previous_sessions,
                   weekly=None):
    cfg = settings["alerts"]
    if not cfg["enabled"]:
        return []
    out = []
    for acc in accounts:
        wf = (weekly.get(acc.name) if weekly is not None
              else weekly_forecast(acc.weekly, now))
        wa = _weekly_forecast_alert(acc, wf, paces.get(acc.name), cfg, now, sent_keys)
        if wa:
            out.append(wa)
        if acc.name == active and acc.session is not None:
            out += _session_alerts(acc, fc, best, cfg, now, sent_keys)
        if cfg["resets"]:
            a = _reset_alert(acc, previous_sessions.get(acc.name), now, sent_keys)
            if a:
                out.append(a)
        pace = paces.get(acc.name)
        if pace is not None and -pace.margin > cfg["weekly_ahead_points"]:
            key = f"weekly_ahead:{acc.name}:{window_id(acc.weekly.resets_at)}"
            # La prévision d'épuisement (envoyée ou en cours) dit déjà plus que l'avance.
            stronger = f"weekly_forecast:{acc.name}:{window_id(acc.weekly.resets_at)}"
            if key not in sent_keys and wa is None and stronger not in sent_keys:
                used = acc.weekly.percent
                out.append(Alert(key, f"{acc.name} : semaine en avance sur le rythme",
                                 f"{used:.0f} % utilisés pour {pace.ideal:.0f} % de la semaine "
                                 f"écoulée. Budget : {pace.per_day_budget:.0f} %/jour.", 1))
        if cfg["auth"] and acc.error and ("connexion expirée" in acc.error
                                          or "connexion perdue" in acc.error):
            key = f"auth:{acc.name}:{now.date().isoformat()}"
            if key not in sent_keys:
                out.append(Alert(key, f"{acc.name} : connexion expirée",
                                 f"Reconnecte ce compte : ccs remove {acc.name} puis ccs add {acc.name}.", 1))
    advice = _model_advice(next((a for a in accounts if a.name == active), None), cfg, now, sent_keys)
    if advice:
        out.append(advice)
    report = _weekly_report(accounts, settings, now, sent_keys)
    if report:
        out.append(report)
    monthly = _monthly_report(accounts, settings, now, sent_keys)
    if monthly:
        out.append(monthly)
    return out


def _weekly_report(accounts, settings, now, sent_keys):
    """Bilan de la semaine (calculé dans un fil quand il est dû, envoyé une fois par semaine)."""
    from . import weekly_report
    try:
        return weekly_report.pending_alert(accounts, settings, now, sent_keys)
    except Exception:  # noqa: BLE001 — historique illisible : pas de bilan, jamais de tick en échec
        log.exception("bilan de la semaine impossible")
        return None


def _monthly_report(accounts, settings, now, sent_keys):
    """Rapport du mois écoulé (calculé dans un fil le 1er, envoyé une fois par mois)."""
    from . import monthly_report
    try:
        return monthly_report.pending_alert(accounts, settings, now, sent_keys)
    except Exception:  # noqa: BLE001 — historique illisible : pas de rapport, jamais de tick en échec
        log.exception("rapport mensuel impossible")
        return None


def _model_advice(acc, cfg, now, sent_keys):
    """Conseil de modèle du compte actif ; une lecture impossible n'empêche aucune alerte."""
    from . import model_advice
    try:
        return model_advice.pending(acc, cfg, now, sent_keys)
    except Exception:  # noqa: BLE001 — journaux illisibles : pas de conseil, jamais de tick en échec
        log.exception("conseil de modèle impossible")
        return None


def decision_alert(decision, now):
    if decision.action == "switch":
        return Alert(f"switch:{now.timestamp():.0f}", f"Bascule automatique vers {decision.target}",
                     decision.reason + ". Les sessions ouvertes suivront à leur prochaine requête.", 1)
    if decision.action == "exhausted":
        reset = None
        if decision.source_reset is not None:
            reset = datetime.fromtimestamp(decision.source_reset, timezone.utc)
        from . import moteur_local
        extra = moteur_local.secours()
        return Alert(f"exhausted:{decision.source}:{window_id(reset)}",
                     "Comptes Claude presque épuisés",
                     decision.reason + (f". {extra}" if extra else ""), 2)
    return None
