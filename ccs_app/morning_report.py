"""Compte rendu du matin : résumé de la nuit envoyé par mail (phase 74).

La nuit va de `morning_report.night_start` (20 h par défaut) la veille jusqu'à l'heure du
rapport (`morning_report.time`, 7 h par défaut). Le compte rendu rassemble :
- les chats ouverts (serveur web et version locale, fichiers `chats-*.json` de l'état de CCS) ;
- les sessions Claude Code qui attendent une réponse ou une permission (`sessions`) ;
- les tâches lancées, finies ou en échec pendant la nuit (`tasks`), et les travaux distants
  (`distant_jobs`) ;
- le coût de la nuit au tarif de l'API, avec les projets les plus chers (`costs`, comme le
  rapport mensuel).

Il part par `mailcow envoyer <de> <à> <sujet>` (corps sur l'entrée standard), une fois par jour :
le service appelle `tick` à chaque relevé, le calcul et l'envoi se font dans un fil, et la clé
`morning_report:AAAA-MM-JJ` est enregistrée comme alerte envoyée pour ne pas recommencer.
La mise en forme reprend celle des rapports de la semaine et du mois (`weekly_report`).
"""

import argparse
import json
import logging
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from . import core, costs, weekly_report

log = logging.getLogger("ccs.morning_report")

KEY_PREFIX = "morning_report:"
DEFAULT_TIME = "07:00"
DEFAULT_NIGHT_START = "20:00"
DEFAULT_TO = "charles.gamligo@mawena.cloud"
DEFAULT_FROM = "claude@mawena.cloud"
DUE_HOURS = 6                   # rattrapage : envoyé jusqu'à 6 h après l'heure si le PC dormait
RETRY_AFTER_S = 1800            # nouvel essai 30 min après un envoi raté
STALE_CHATS = timedelta(days=1)  # fichier de chats non modifié depuis : serveur arrêté
TOP_PROJECTS = 5
MAX_LINES = 15                  # lignes au plus par section (« … et N autres »)
SEND_TIMEOUT_S = 120


# --------------------------------------------------------------------------
# Période
# --------------------------------------------------------------------------

def _hhmm(text, default):
    """(heure, minute) d'un « HH:MM » ; la valeur par défaut si le texte est invalide."""
    for value in (text, default):
        try:
            h, m = (int(x) for x in str(value).split(":"))
            if 0 <= h < 24 and 0 <= m < 60:
                return h, m
        except ValueError:
            continue
    return 7, 0


def _at(day, hhmm):
    """Le jour `day` (datetime locale) à l'heure (h, m)."""
    return day.replace(hour=hhmm[0], minute=hhmm[1], second=0, microsecond=0)


def due_time(cfg, now):
    """Heure d'envoi du jour (heure locale) d'après `morning_report.time`."""
    return _at(now.astimezone(), _hhmm(cfg.get("time"), DEFAULT_TIME))


def night_start(cfg, end):
    """Début de la nuit qui finit à `end` : le dernier `night_start` avant `end` (la veille
    au soir d'ordinaire, le jour même si l'heure du rapport est plus tardive)."""
    local = end.astimezone()
    start = _at(local, _hhmm(cfg.get("night_start"), DEFAULT_NIGHT_START))
    if start >= local:
        start -= timedelta(days=1)
    return start


def report_key(day):
    return f"{KEY_PREFIX}{day.astimezone():%Y-%m-%d}"


# --------------------------------------------------------------------------
# Collecte
# --------------------------------------------------------------------------

@dataclass
class MorningReport:
    start: datetime
    end: datetime
    chats: list = field(default_factory=list)      # [{"title", "cwd", "busy"}]
    waiting: list = field(default_factory=list)    # [(nom, projet, libellé)]
    launched: list = field(default_factory=list)   # [Task] lancées, encore en cours
    done: list = field(default_factory=list)       # [(Task, état, détail)] finies cette nuit
    failed: list = field(default_factory=list)     # [texte] tâches et travaux distants en échec
    remote: list = field(default_factory=list)     # [texte] travaux distants (hors échecs)
    cost: costs.Cost = None
    projects: list = field(default_factory=list)   # [(projet, Cost)]


def open_chats(since, state_dir=None):
    """Chats ouverts des serveurs de chat encore actifs (fichier modifié depuis `since`
    moins un jour), sans doublon."""
    folder = Path(state_dir) if state_dir else core.ccs_dir("state")
    out, seen = [], set()
    limit = (since - STALE_CHATS).timestamp()
    for f in sorted(folder.glob("chats-*.json")):
        try:
            if f.stat().st_mtime < limit:
                continue
            chats = json.loads(f.read_text()).get("chats") or []
        except (OSError, ValueError, AttributeError):
            continue
        for c in chats:
            if not isinstance(c, dict) or c.get("chat_id") in seen:
                continue
            seen.add(c.get("chat_id"))
            out.append({"title": str(c.get("title") or "").strip(), "cwd": str(c.get("cwd") or ""),
                        "busy": bool(c.get("busy"))})
    return out


def waiting_sessions(sessions_list=None):
    """[(nom, projet, libellé)] des sessions qui attendent une réponse ou une permission."""
    from . import sessions
    items = sessions.list_sessions() if sessions_list is None else sessions_list
    return [(s.name, s.project, sessions.state_label(s)) for s in items if s.state == "waiting"]


def _between(ts, start, end):
    return isinstance(ts, (int, float)) and start <= ts < end


def _task_lines(task_list, start, end):
    """(lancées en cours, [(tâche, état, détail)] finies, [texte] échecs) pendant la nuit."""
    from . import tasks
    s, e = start.timestamp(), end.timestamp()
    launched, done, failed = [], [], []
    for t in task_list:
        last = t.extra.get("last_run") if isinstance(t.extra, dict) else None
        if isinstance(last, dict) and _between(last.get("finished"), s, e):
            state, detail = last.get("state"), tasks.last_run_text(t)   # tâche récurrente
        elif t.state in (tasks.DONE, tasks.FAILED, tasks.CANCELLED) and _between(t.finished, s, e):
            state, detail = t.state, (t.error or t.note) if t.state == tasks.FAILED else tasks.summary(t)
        elif t.state in (tasks.RUNNING, tasks.WAITING) and _between(t.started, s, e):
            launched.append(t)
            continue
        else:
            continue
        if state == tasks.FAILED:
            failed.append(f"tâche {t.id} : {tasks._short(t.message)}"
                          + (f" ({tasks._short(str(detail), 80)})" if detail else ""))
        else:
            done.append((t, state, detail))
    return launched, done, failed


def _remote_lines(jobs, start, end):
    """([texte] travaux distants de la nuit, [texte] échecs)."""
    from . import distant_jobs, tasks
    s, e = start.timestamp(), end.timestamp()
    out, failed = [], []
    for j in jobs:
        if not (_between(j.get("ended"), s, e) or _between(j.get("started") or j.get("created"), s, e)):
            continue
        where = f" sur {j['machine']}" if j.get("machine") else ""
        text = f"{tasks._short(j.get('text') or '')}{where}"
        if j.get("state") == "failed":
            code = f", code {j['code']}" if j.get("code") is not None else ""
            failed.append(f"travail distant {j.get('id')} : {text}{code}")
        else:
            out.append(f"{distant_jobs.label(j.get('state'))} — {text}")
    return out, failed


def build_report(start, end, projects_dir=None, chats=None, sessions_list=None, task_list=None,
                 jobs=None, answers=None):
    """Compte rendu de [start, end). Chaque source peut être fournie (tests) ; sinon lue."""
    from . import tasks
    if chats is None:
        chats = open_chats(start)
    if task_list is None:
        task_list = tasks.all()
    if jobs is None:
        try:
            from . import distant_jobs
            jobs = distant_jobs.list_jobs()
        except Exception:  # noqa: BLE001 — registre illisible : rapport sans travaux distants
            log.exception("travaux distants illisibles")
            jobs = []
    projects_dir = projects_dir or core.paths().config_dir / "projects"
    if answers is None:
        answers = costs.period_answers(projects_dir, start.timestamp(), end.timestamp())
    launched, done, failed = _task_lines(task_list, start, end)
    remote, remote_failed = _remote_lines(jobs, start, end)
    from .monthly_report import _project_costs
    return MorningReport(
        start=start, end=end, chats=chats, waiting=waiting_sessions(sessions_list),
        launched=launched, done=done, failed=failed + remote_failed, remote=remote,
        cost=costs.cost_of(a for items in answers.values() for a in items),
        projects=_project_costs(answers, projects_dir, TOP_PROJECTS))


# --------------------------------------------------------------------------
# Mise en forme
# --------------------------------------------------------------------------

def _hm(dt):
    return f"{dt.astimezone():%H:%M}"


def title(report):
    return (f"Compte rendu de la nuit du {weekly_report._date(report.start)} "
            f"({_hm(report.start)} – {_hm(report.end)})")


def subject(report):
    """Sujet du mail : date et faits saillants (attentes, échecs)."""
    parts = []
    if report.waiting:
        parts.append(weekly_report._plural(len(report.waiting), "attente"))
    if report.failed:
        parts.append(weekly_report._plural(len(report.failed), "échec"))
    tail = f" — {', '.join(parts)}" if parts else ""
    return f"CCS : compte rendu du {weekly_report._date(report.end)}{tail}"


def _cap(rows):
    if len(rows) <= MAX_LINES:
        return rows
    return rows[:MAX_LINES] + [f"… et {len(rows) - MAX_LINES} autres"]


def _project(cwd):
    return Path(cwd).name if cwd else "?"


def sections(report):
    """[(titre, [lignes])] du compte rendu ; une section vide dit « aucun »."""
    from . import tasks
    out = []
    chats = [f"{c['title'] or 'Sans titre'} ({_project(c['cwd'])})"
             + (" — travaille" if c["busy"] else "") for c in report.chats]
    out.append((f"Chats actifs ({len(report.chats)})", _cap(chats) or ["aucun chat ouvert"]))
    waiting = [f"{name} ({project}) : {label}" for name, project, label in report.waiting]
    out.append((f"En attente de ta réponse ou d'une permission ({len(report.waiting)})",
                _cap(waiting) or ["rien n'attend"]))
    rows = [f"en cours — {t.id} : {tasks._short(t.message)}" for t in report.launched]
    for t, state, detail in report.done:
        label = tasks.STATE_LABELS.get(state, state)
        rows.append(f"{label.lower()} — {t.id} : {tasks._short(t.message)}"
                    + (f" ({detail})" if detail else ""))
    out.append(("Tâches lancées ou finies", _cap(rows) or ["aucune tâche cette nuit"]))
    if report.remote:
        out.append(("Travaux distants", _cap(report.remote)))
    out.append((f"Échecs ({len(report.failed)})", _cap(report.failed) or ["aucun échec"]))
    c = report.cost
    if c is None or not c.reponses:
        cost_rows = ["aucune activité de Claude Code"]
    else:
        cost_rows = [f"{weekly_report._dollars(c)} au tarif de l'API, "
                     f"{weekly_report.fmt_tokens(c.total_tokens)} tokens, "
                     f"{weekly_report._plural(c.reponses, 'réponse')}"]
        cost_rows += [f"{name} : {weekly_report._dollars(pc)}" for name, pc in report.projects]
    out.append(("Coût de la nuit", cost_rows))
    return out


def format_text(report):
    """Corps du mail et texte de `ccs morning --dry-run`."""
    lines = [title(report)]
    for head, rows in sections(report):
        lines += ["", head] + [f"• {row}" for row in rows]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Envoi
# --------------------------------------------------------------------------

class SendError(Exception):
    pass


def mailcow_path():
    """Chemin de l'outil `mailcow` (PATH, puis ~/.local/bin) ; None s'il manque."""
    found = shutil.which("mailcow")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "mailcow"
    return str(local) if os.access(local, os.X_OK) else None


def send_mail(subject_text, body, to, sender, runner=None):
    """Envoie le mail par `mailcow envoyer`. `runner` remplace `subprocess.run` (tests).
    Lève SendError si l'outil manque ou si l'envoi échoue."""
    tool = mailcow_path() if runner is None else "mailcow"
    if not tool:
        raise SendError("outil mailcow introuvable (~/.local/bin/mailcow)")
    try:
        res = (runner or subprocess.run)(
            [tool, "envoyer", sender, to, subject_text], input=body, text=True,
            capture_output=True, timeout=SEND_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        raise SendError(f"envoi impossible : {e}") from None
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip().splitlines()
        raise SendError(f"envoi refusé (code {res.returncode})" + (f" : {err[-1]}" if err else ""))
    return (res.stdout or "").strip()


# --------------------------------------------------------------------------
# Commande `ccs morning`
# --------------------------------------------------------------------------

def add_arguments(parser):
    """Options de `ccs morning` (pour le sous-analyseur de cli)."""
    parser.add_argument("--dry-run", action="store_true", dest="afficher",
                        help="affiche le compte rendu sans l'envoyer")
    parser.add_argument("--to", dest="to", default=None, metavar="ADRESSE",
                        help="destinataire (par défaut : réglage morning_report.to)")
    # Ancien nom français : accepté, absent de l'aide.
    parser.add_argument("--afficher", action="store_true", dest="afficher", default=argparse.SUPPRESS,
                        help=argparse.SUPPRESS)


def _config(settings):
    from . import settings as settings_mod
    cfg = dict(settings_mod.DEFAULTS["morning_report"])
    cfg.update((settings or {}).get("morning_report") or {})
    return cfg


def command(args, now=None, settings=None, build=None, send=None):
    """`ccs morning [--dry-run] [--to ADRESSE]` : (code, texte). Codes : 0 réussi, 1 échec,
    2 usage. Le compte rendu couvre la nuit qui finit maintenant."""
    from . import settings as settings_mod
    if settings is None:
        settings = settings_mod.load_settings()
    cfg = _config(settings)
    to = getattr(args, "to", None) or cfg["to"]
    if not settings_mod._emails_ok(to, several=True):
        return 2, f"Usage : ccs morning [--dry-run] [--to ADRESSE] (adresse invalide : « {to} »)"
    from datetime import timezone
    end = now or datetime.now(timezone.utc)
    try:
        report = (build or build_report)(night_start(cfg, end), end)
    except Exception as e:  # noqa: BLE001 — journaux illisibles : message, pas de trace
        return 1, f"Compte rendu impossible : {e}"
    text = format_text(report)
    if getattr(args, "afficher", False):
        return 0, f"Sujet : {subject(report)}\nÀ : {to}\n\n{text}"
    try:
        (send or send_mail)(subject(report), text, to, cfg["from"])
    except SendError as e:
        return 1, f"Compte rendu non envoyé : {e}"
    return 0, f"Compte rendu envoyé à {to}."


# --------------------------------------------------------------------------
# Envoi quotidien (appelé à chaque relevé du service)
# --------------------------------------------------------------------------

_LOCK = threading.Lock()
_LAST_TRY = {}   # clé -> instant (s) du dernier essai, en cours ou raté


def clear_jobs():
    with _LOCK:
        _LAST_TRY.clear()


def due_key(settings, now, sent_keys):
    """Clé du compte rendu à envoyer maintenant, ou None : réglage actif, heure passée de
    moins de DUE_HOURS, pas encore envoyé ni tenté depuis RETRY_AFTER_S."""
    cfg = (settings or {}).get("morning_report") or {}
    if not cfg.get("enabled"):
        return None
    due = due_time(cfg, now)
    if not due <= now.astimezone() < due + timedelta(hours=DUE_HOURS):
        return None
    key = report_key(due)
    if key in sent_keys:
        return None
    with _LOCK:
        last = _LAST_TRY.get(key)
        if last is not None and now.timestamp() - last < RETRY_AFTER_S:
            return None
    return key


def run(settings, now, key, record, build=None, send=None):
    """Calcule et envoie le compte rendu `key` ; `record(key, sujet)` l'inscrit comme envoyé.
    Un échec est journalisé et retenté après RETRY_AFTER_S. Renvoie True si envoyé."""
    with _LOCK:
        for old in [k for k in _LAST_TRY if k != key]:
            del _LAST_TRY[old]
        _LAST_TRY[key] = now.timestamp()
    cfg = _config(settings)
    try:
        try:
            report = (build or build_report)(night_start(cfg, now), now)
        finally:
            costs.clear_cache()   # le service ne garde pas les journaux lus pour le rapport
        subj = subject(report)
        (send or send_mail)(subj, format_text(report), cfg["to"], cfg["from"])
    except Exception:  # noqa: BLE001 — mailcow absent ou journaux illisibles : nouvel essai
        log.exception("compte rendu du matin non envoyé")
        return False
    record(key, subj)
    log.info("compte rendu du matin envoyé à %s", cfg["to"])
    return True

