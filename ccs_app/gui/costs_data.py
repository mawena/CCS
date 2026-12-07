"""Coûts par jour (phase 77.2, bureau) : préparation des séries du graphique à partir de
`costs.by_project_day`, sans GTK (testable sans écran)."""

ALL = ""            # filtre « Tous les projets »
SIDES = (("subscription", "Abonnement (équiv. API)"), ("api", "API"))


def dollars(value):
    """Montant en dollars à la française : « 12,34 $ » ; 4 décimales sous un cent."""
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        n = 0.0
    digits = 4 if 0 < n < 0.01 else 2
    text = f"{n:,.{digits}f}".replace(",", " ").replace(".", ",")
    return f"{text} $"


def short_date(iso):
    """« 2026-12-07 » → « 7/12 »."""
    try:
        _y, m, d = str(iso).split("-")
        return f"{int(d)}/{int(m)}"
    except ValueError:
        return str(iso)


def project_choices(report):
    """Choix du filtre : (valeur, libellé), « Tous les projets » d'abord, puis les projets du
    plus cher au moins cher (ordre de l'agrégation)."""
    return [(ALL, "Tous les projets")] + [(p, p) for p in (report or {}).get("projects") or []]


def _side_day(part, date, project):
    per = ((part or {}).get("by_day") or {}).get(date) or {}
    if project == ALL:
        return sum(float(v or 0) for v in per.values())
    return float(per.get(project) or 0)


def daily_series(report, project=ALL):
    """Une entrée par jour (du plus ancien au plus récent) :
    {"date", "label", "subscription", "api", "total"} pour le projet choisi (ou tous)."""
    report = report or {}
    days = []
    for date in report.get("dates") or []:
        sub = _side_day(report.get("subscription"), date, project)
        api = _side_day(report.get("api"), date, project)
        days.append({"date": date, "label": short_date(date), "subscription": sub, "api": api,
                     "total": sub + api})
    return days


def totals(report, project=ALL):
    """Totaux de la période pour le projet choisi : {"subscription", "api", "total",
    "responses", "unknown"} (réponses et tarifs inconnus : toute la part, sans filtre)."""
    report = report or {}
    out = {"responses": 0, "unknown": False}
    for side, _label in SIDES:
        part = report.get(side) or {}
        if project == ALL:
            out[side] = float(part.get("total") or 0)
        else:
            out[side] = float((part.get("by_project") or {}).get(project) or 0)
        out["responses"] += int(part.get("responses") or 0)
        out["unknown"] = out["unknown"] or bool(part.get("unknown"))
    out["total"] = out["subscription"] + out["api"]
    return out


def label_step(count, most=8):
    """Une date sur `step` sous l'axe : au plus `most` étiquettes."""
    return max(1, -(-count // most))


def day_tooltip(day):
    """Infobulle d'une colonne : date, total puis chaque part non nulle."""
    lines = [f"{day['date']} : {dollars(day['total'])}"]
    lines += [f"{label} : {dollars(day[side])}" for side, label in SIDES if day[side] > 0]
    return "\n".join(lines)


def day_index(x, width, count):
    """Colonne sous l'abscisse `x` (None hors du graphique)."""
    if count <= 0 or width <= 0 or not 0 <= x < width:
        return None
    return min(count - 1, int(x / (width / count)))
