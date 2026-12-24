"""Tableau de bord du quota (`ccs quota`) : comptes (session, semaine, remise à zéro), alertes avant
la limite, dépenses récentes par projet (équivalent API + dépenses réelles du proxy).

Tout vient de données déjà relevées (`state.json` du service, journaux de Claude Code) : aucune
requête réseau. Les entrées sont injectables pour les tests.
"""

import time
from datetime import datetime, timezone

from . import core, costs, forecast

ATTENTION, CRITIQUE = 80.0, 95.0
USAGE = "usage : ccs quota [jours]   (jours : période des dépenses, 7 par défaut, 1 à 90)"
TOP = 5


def level(percent):
    """'critique' ≥ 95 %, 'attention' ≥ 80 %, sinon 'ok'."""
    if percent >= CRITIQUE:
        return "critique"
    return "attention" if percent >= ATTENTION else "ok"


def account_rows(accounts, now):
    """Une ligne par compte : nom, actif, session %, semaine %, pire niveau, erreur bloquante."""
    rows = []
    for a in accounts:
        sess, week = a.session, a.weekly
        s = forecast.effective_percent(sess, now) if sess else 0.0
        w = forecast.effective_percent(week, now) if week else 0.0
        rows.append({"name": a.name, "active": a.active, "session": s, "weekly": w,
                     "level": level(a.max_effective(now)), "error": a.blocking_error,
                     "weekly_resets": week.resets_at if week else None})
    return rows


def alerts(rows):
    """Phrases d'alerte, la plus grave d'abord."""
    out = []
    for r in rows:
        if r["error"]:
            out.append((3, f"{r['name']} : compte inutilisable ({r['error']})"))
        elif r["level"] == "critique":
            out.append((2, f"{r['name']} : limite presque atteinte (session {r['session']:.0f} %, "
                           f"semaine {r['weekly']:.0f} %)"))
        elif r["level"] == "attention":
            out.append((1, f"{r['name']} : à surveiller (session {r['session']:.0f} %, "
                           f"semaine {r['weekly']:.0f} %)"))
    out.sort(key=lambda t: -t[0])
    return [t for _, t in out]


def spend_rows(data, top=TOP):
    """[(projet, équivalent API, dépenses réelles)] du plus cher au moins cher, et le total."""
    sub, api = data["subscription"]["by_project"], data["api"]["by_project"]
    rows = [(p, sub.get(p, 0.0), api.get(p, 0.0)) for p in data["projects"]]
    return rows[:top], sum(r[1] for r in rows), sum(r[2] for r in rows)


def format_text(rows, data, days, now):
    lines = ["Comptes"]
    if not rows:
        lines.append("  Aucun compte relevé : le service CCS tourne-t-il ? (ccs doctor)")
    for r in rows:
        mark = {"critique": "✖", "attention": "▲", "ok": "✔"}[r["level"]]
        reset = f", semaine remise à zéro {forecast.fmt_when(r['weekly_resets'], now)}" \
            if r["weekly_resets"] else ""
        star = " (actif)" if r["active"] else ""
        lines.append(f"  {mark} {r['name']}{star} : session {r['session']:.0f} %, "
                     f"semaine {r['weekly']:.0f} %{reset}")
    al = alerts(rows)
    lines += ["", "Alertes"] + ([f"  • {a}" for a in al] or ["  Aucune."])
    top, total_sub, total_api = spend_rows(data)
    lines += ["", f"Dépenses sur {days} jour{'s' if days > 1 else ''} (équivalent API / réelles)"]
    if not top:
        lines.append("  Aucune dépense.")
    for p, s, a in top:
        lines.append(f"  {p} : {costs.format_dollars(s)} / {costs.format_dollars(a)}")
    lines.append(f"  Total : {costs.format_dollars(total_sub)} / {costs.format_dollars(total_api)}")
    return "\n".join(lines)


def command(args, accounts=None, projects_dir=None, now=None, out=None):
    """« ccs quota [jours] » : code de sortie 0 (2 si usage faux)."""
    out = out or print
    args = list(args or [])
    days = 7
    if args:
        if len(args) > 1 or not args[0].isdecimal() or not 1 <= int(args[0]) <= 90:
            out(USAGE)
            return 2
        days = int(args[0])
    if accounts is None:
        try:
            from . import daemon
            accounts = forecast.accounts_from_state(core.load_json(daemon.state_path()))
        except Exception:  # noqa: BLE001 — état absent ou illisible : aucun compte
            accounts = []
    projects_dir = projects_dir or core.paths().config_dir / "projects"
    ts = time.time() if now is None else now
    try:
        data = costs.by_project_day(projects_dir, days, now=ts)
    except Exception as e:  # noqa: BLE001 — journaux illisibles : on montre au moins les comptes
        data = {"projects": [], "subscription": {"by_project": {}}, "api": {"by_project": {}}}
        out(f"(dépenses illisibles : {e})")
    rows = account_rows(accounts, datetime.fromtimestamp(ts, timezone.utc))
    out(format_text(rows, data, days, datetime.fromtimestamp(ts, timezone.utc)))
    return 0
