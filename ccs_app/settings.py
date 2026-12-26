"""Réglages utilisateur (~/.claude-accounts/settings.json), fusionnés avec les défauts."""

import copy
import json
import logging
import math
import re

from . import core, launch_options, phone

log = logging.getLogger("ccs.settings")

DEFAULTS = {
    "auto_switch": {
        "enabled": True,
        "threshold": 98,
        "target_max_session": 80,
        "target_max_weekly": 95,
    },
    "alerts": {
        "enabled": True,
        "session_thresholds": [80, 95],
        "eta_minutes": 20,
        "weekly_ahead_points": 15,
        "weekly_forecast": True,
        "weekly_forecast_days": 2,
        "resets": True,
        "auth": True,
        "sessions": True,
        "waiting_reminder": True,
        "waiting_reminder_min": 10,
        # Conseil de modèle : compte actif au-delà de ce % (session ou semaine) avec un
        # modèle cher → proposer la famille moins chère (une fois par fenêtre de 5 h).
        "model_advice": True,
        "model_advice_pct": 80,
        # Bilan de la semaine : notification une fois par semaine, au début de la semaine
        # de la plupart des comptes (jour None) ou le jour donné (0 = lundi) à l'heure donnée.
        "weekly_report": True,
        "weekly_report_day": None,
        "weekly_report_hour": 9,
        # Rapport mensuel : notification le 1er du mois (ou le 2), à l'heure donnée.
        "monthly_report": True,
        "monthly_report_hour": 9,
        # Ne pas déranger : pendant la plage (qui peut passer minuit, heure locale réelle,
        # jours = jour de début) les notifications sont retenues puis résumées en une seule ;
        # « attend ta réponse » (et son rappel) passe quand allow_waiting.
        "quiet": {
            "enabled": False,
            "start": "22:00",
            "end": "08:00",
            "days": [0, 1, 2, 3, 4, 5, 6],
            "allow_waiting": True,
        },
    },
    "poll": {"normal_s": 300, "fast_s": 60},
    # Conseiller de formule (`advisor`) : semaines analysées, marge de sécurité,
    # tarifs surchargés ({"pro": 20, "max5": 100, "max20": 200} en $ par mois) et
    # formule imposée par profil ({"perso": "max5"}) si la détection se trompe.
    "advisor": {
        "weeks": 4,
        "margin_pct": 20,
        "plan_prices": {},
        "profile_plans": {},
        "max_accounts": 3,
    },
    "updates": {"enabled": True},
    # Moteur local (Atelier, API compatible OpenAI) pour les petites tâches : message de commit,
    # résumé de fiche, secours quand les comptes sont épuisés. Désactivé par défaut.
    "moteur_local": {"actif": False, "url": "http://127.0.0.1:8080/v1", "modele": "default"},
    # Réveil des comptes (`warmup`) : par profil, une liste de créneaux
    # {"time": "HH:MM", "days": [0…6] (facultatif, 0 = lundi ; absent = tous les jours)},
    # par ex. {"perso": [{"time": "07:00", "days": [0, 1, 2, 3, 4]}]}. Vide : aucun réveil.
    "warmup": {},
    "orchestrator": {
        "enabled": False,
        "active_hours": {"start": "08:00", "end": "02:00", "days": [0, 1, 2, 3, 4, 5, 6]},
        "stagger": True,
        "expiring_switch": True,
        "expiring_within_min": 60,
        "expiring_min_left": 30,
        "expiring_cooldown_min": 30,
        "reserve_points": 10,
        "max_weekly_start": 95,
    },
    # File de tâches, téléphone (ntfy), archive, sessions, contexte lourd, budget par projet :
    # mêmes valeurs que les DEFAULTS des modules.
    "tasks": {"enabled": True, "night": {"start": "23:00", "end": "07:00"}, "max_attempts": 3},
    "phone": {
        "enabled": False,
        "server": "https://ntfy.sh",
        "topic": "",
        "events": {"waiting": True, "task": True, "switch": True, "exhausted": True},
        # show_content : la notification d'autorisation montre la commande exacte (sinon le
        # type et le projet seulement) ; reply_topic : sujet secret où le téléphone répond.
        "show_content": False,
        "reply_topic": "",
        # mode : tout | questions | long (voir phone.py) ; long_min : durée d'un « long travail ».
        "mode": "tout",
        "long_min": 10,
    },
    "archive": {"enabled": True, "idle_days": 1, "max_age_days": 0},
    "sessions": {"idle_hours": 2},
    # Ménage de la mémoire (`ccs menage`) : auto = le service arrête lui-même, toutes les 30 min,
    # les processus oubliés (serveurs de dev, Gradle, navigateurs de test) ; hours = seuil d'inactivité.
    "menage": {"auto": False, "hours": 2},
    # auto_compact : dans les chats, CCS envoie `/compact` tout seul au-delà du seuil.
    "context_alert": {"enabled": True, "threshold_tokens": 150000, "auto_compact": True},
    "budget": {"enabled": True, "alert_pcts": [80, 100]},
    # Compte rendu du matin par mail (`ccs morning`) : envoyé chaque jour à `time` (HH:MM), il
    # couvre la nuit depuis `night_start` la veille ; envoi par `mailcow envoyer` de `from` à `to`
    # (adresses séparées par des virgules). Coupé par défaut : il faut mailcow sur la machine.
    "morning_report": {"enabled": False, "time": "07:00", "night_start": "20:00",
                       "to": "charles.gamligo@mawena.cloud", "from": "claude@mawena.cloud"},
    # Chats : idle_suspend_min : minutes d'inactivité avant de suspendre le processus claude d'un
    # chat (0 = jamais) ; rights : mode de permission des nouveaux chats ; auto_clear : Claude
    # peut effacer la conversation en fin de sujet (`ccs chat clear`) ; read_aloud : l'appli de
    # bureau lit à voix haute chaque réponse à la fin du tour (la version web a son propre réglage) ;
    # progress : Claude annonce l'avancement de sa session (`ccs chat avancement`), affiché par CCS.
    "chat": {"idle_suspend_min": 30, "rights": "manual", "auto_clear": True, "read_aloud": False,
             "progress": True},
    "files": {"layout": "B", "show_ignored": False},
    # Page Git : disposition A, B ou C ; fetch automatique en minutes (0 = jamais).
    "git": {"layout": "A", "fetch_minutes": 5, "avatars": True},
    # Réseau maillé (`mesh_join`) : ce PC s'y relie au lancement de l'application de bureau.
    # accounts : ce PC reçoit les comptes gardés par le VPS (`mesh_accounts`).
    # control : le VPS peut ouvrir des sessions sur ce PC (`mesh_pilot`).
    # keyboard (absent : pas encore décidé) : clavier et souris à distance (`entree`).
    # media (de même) : lecteurs de ce PC (musique, vidéo) annoncés aux autres appareils (`audio`).
    "network": {"mesh": True, "accounts": True, "control": True},
    # color_scheme : auto (suit le système), light ou dark.
    "appearance": {"color_scheme": "auto", "account_colors": {}},
    # Relance après une limite (`limit_resume`) : quand la limite se lève, CCS envoie « continue »
    # aux conversations bloquées ; outside : conversation fermée hors de CCS, « notify »
    # (notification) ou « resume » (claude --resume en arrière-plan). Le profil API (clé enregistrée)
    # prend le relais d'office quand aucun compte n'est libre, jusqu'à ce qu'un compte se libère.
    "limit_resume": {"enabled": True, "outside": "notify"},
    # Chat bloqué (`stuck_chat`) : un chat censé travailler qui ne bouge plus depuis `minutes`
    # minutes est signalé (bureau, téléphone, fil) ; action « nudge » : il reçoit aussi une fois
    # « Continue. ». Les chats qui attendent une permission, une réponse ou un quota ne comptent pas.
    "stuck_chat": {"enabled": True, "minutes": 15, "action": "notify"},
    # Jarvis (assistant vocal, `server/bridge_jarvis.py`) : sa page et la socket de son service.
    "jarvis": {"url": "https://jarvis.mawena.cloud", "socket": "/run/jarvis/jarvis.sock"},
    # Coffre d'une autre machine (id `ccs remote machines`) qui répond aux demandes root d'ici
    # quand le coffre local n'a pas le mot de passe (vide : aucun ; lp-work compte comme vide).
    "coffre": {"distant": ""},
    # Coûts du mois (`ccs couts`) : abonnements fixes [{"nom", "montant", "devise"}], Codemagic et
    # API Anthropic saisis à la main (en $, 0 = rien), taux de change vers le dollar.
    "couts": {"abonnements": [], "codemagic": 0, "anthropic_api": 0, "taux": {"EUR": 1.08}},
    # Alertes urgentes par SMS via Relais (`relais.py`) : la clé de l'appli est dans un fichier
    # à part (jamais ici) ; sans clé enregistrée, rien n'est envoyé.
    "relais": {"url": "https://relais.mawena.cloud", "numero": ""},
}


def settings_path():
    return core.paths().store / "settings.json"


def _merge(base, override):
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


# --------------------------------------------------------------------------
# Validation (fichier édité à la main) : une clé invalide retombe sur sa valeur
# par défaut, les clés inconnues sont conservées, le fichier n'est jamais réécrit.
# --------------------------------------------------------------------------

# Bornes (min, max) des nombres, là où le code en suppose ; ailleurs : 0 à 100 000.
BOUNDS = {
    "phone.long_min": (1, 1440),
    "auto_switch.threshold": (1, 100),
    "auto_switch.target_max_session": (0, 100),
    "auto_switch.target_max_weekly": (0, 100),
    "alerts.eta_minutes": (1, 1440),
    "alerts.weekly_ahead_points": (0, 100),
    "alerts.weekly_forecast_days": (0, 7),
    "alerts.waiting_reminder_min": (1, 1440),
    "alerts.model_advice_pct": (0, 100),
    "alerts.weekly_report_hour": (0, 23),
    "alerts.monthly_report_hour": (0, 23),
    "poll.normal_s": (10, 86400),
    "poll.fast_s": (5, 86400),
    "advisor.weeks": (1, 52),
    "advisor.margin_pct": (0, 100),
    "advisor.max_accounts": (1, 50),
    "orchestrator.expiring_within_min": (1, 1440),
    "orchestrator.expiring_min_left": (0, 1440),
    "orchestrator.expiring_cooldown_min": (0, 1440),
    "orchestrator.reserve_points": (0, 100),
    "orchestrator.max_weekly_start": (0, 100),
    "tasks.max_attempts": (1, 10),
    "archive.idle_days": (0, 3650),
    "archive.max_age_days": (0, 36500),
    "sessions.idle_hours": (0.01, 720),
    "menage.hours": (0.5, 168),
    "context_alert.threshold_tokens": (1000, 10_000_000),
    "chat.idle_suspend_min": (0, 1440),
    "stuck_chat.minutes": (1, 1440),
    "git.fetch_minutes": (0, 1440),
}
INTEGERS = {"alerts.weekly_report_hour", "alerts.monthly_report_hour", "advisor.weeks",
            "advisor.max_accounts", "tasks.max_attempts", "archive.idle_days",
            "archive.max_age_days", "context_alert.threshold_tokens",
            "chat.idle_suspend_min", "stuck_chat.minutes", "git.fetch_minutes"}
CHOICES = {
    "phone.mode": tuple(m for m, _ in phone.MODES),
    # Mode de Claude Code, ou mot des droits de `ccs task` (converti à la lecture).
    "chat.rights": launch_options.PERMISSION_MODE_VALUES + launch_options.RIGHTS_WORDS,
    "files.layout": ("A", "B"),
    "git.layout": ("A", "B", "C"),
    "limit_resume.outside": ("notify", "resume"),
    "stuck_chat.action": ("notify", "nudge"),
    "appearance.color_scheme": ("auto", "light", "dark"),
}
# Anciennes valeurs (avant la 1.0.0), converties à la lecture : à retirer en 2.0.
OLD_VALUES = {"appearance.color_scheme": {"clair": "light", "sombre": "dark"}}
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_HHMM = re.compile(r"^(\d{1,2}):(\d{2})$")
_MACHINE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _in_bounds(path, v):
    lo, hi = BOUNDS.get(path, (0, 100000))
    return _is_number(v) and lo <= v <= hi


def _hhmm_ok(v):
    m = _HHMM.match(v) if isinstance(v, str) else None
    return bool(m) and int(m.group(1)) < 24 and int(m.group(2)) < 60


_EMAIL = re.compile(r"[^@\s,<>]+@[^@\s,<>]+\.[^@\s,<>]+")


def _emails_ok(v, several=False):
    """Adresse e-mail simple (« a@b.c ») ; plusieurs, séparées par des virgules, si `several`."""
    if not isinstance(v, str):
        return False
    parts = [p.strip() for p in v.split(",")] if several else [v]
    return all(_EMAIL.fullmatch(p) for p in parts)


def _days_ok(v):
    return isinstance(v, list) and all(isinstance(d, int) and not isinstance(d, bool)
                                       and 0 <= d <= 6 for d in v)


def _valid(path, v, default):
    """Une valeur est-elle acceptable pour cette clé ? (type de la valeur par défaut)"""
    if path == "alerts.weekly_report_day":
        return v is None or (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 6)
    if path == "alerts.session_thresholds":
        return isinstance(v, list) and all(_in_bounds("pct", x) and x <= 100 for x in v)
    if path == "phone.server":
        return isinstance(v, str) and phone.valid_server(v)
    if path in ("phone.topic", "phone.reply_topic"):
        return isinstance(v, str) and (v == "" or phone.valid_topic(v))
    if path == "moteur_local.url":
        return isinstance(v, str) and bool(re.fullmatch(r"https?://[^\s/]+(/\S*)?", v)) and len(v) <= 300
    if path == "moteur_local.modele":
        return isinstance(v, str) and bool(re.fullmatch(r"[\w.:/@-]{1,100}", v))
    if path == "jarvis.url":
        return isinstance(v, str) and len(v) <= 300 and bool(re.fullmatch(r"https://[^\s/@]+(/\S*)?", v))
    if path == "jarvis.socket":
        return isinstance(v, str) and len(v) <= 100 and v.startswith("/")
    if path == "coffre.distant":
        return isinstance(v, str) and (v == "" or bool(_MACHINE.match(v)))
    if path == "relais.url":
        return isinstance(v, str) and re.fullmatch(r"https?://[^\s/]+(/\S*)?", v) is not None
    if path == "relais.numero":
        return isinstance(v, str) and re.fullmatch(r"(\+|00)?[0-9 ]{0,20}", v) is not None
    if path == "couts.abonnements":
        return isinstance(v, list) and all(isinstance(x, dict) for x in v)
    if path in CHOICES:
        return isinstance(v, str) and v in CHOICES[path]
    if path == "budget.alert_pcts":
        return (isinstance(v, list) and all(_is_number(x) and 0 < x <= 1000 for x in v))
    if path in ("tasks.night.start", "tasks.night.end", "morning_report.time",
                "morning_report.night_start"):
        return _hhmm_ok(v)
    if path in ("morning_report.to", "morning_report.from"):
        return _emails_ok(v, several=path.endswith(".to"))
    if isinstance(default, bool):
        return isinstance(v, bool)
    if _is_number(default):
        return _in_bounds(path, v) and (path not in INTEGERS or isinstance(v, int))
    if isinstance(default, list):
        return isinstance(v, list)
    if isinstance(default, str):
        return isinstance(v, str)
    return True


def _clean_active_hours(value, default, path, bad):
    if not isinstance(value, dict):
        bad.append(path)
        return copy.deepcopy(default)
    out = copy.deepcopy(value)
    for key in ("start", "end"):
        if key in value and not _hhmm_ok(value[key]):
            bad.append(f"{path}.{key}")
            out[key] = default[key]
    if "days" in value and not _days_ok(value["days"]):
        bad.append(f"{path}.days")
        out["days"] = list(default["days"])
    return _merge(default, out)


def _clean_quiet(value, default, path, bad):
    """Plage de silence : horaires et jours comme la plage de l'orchestrateur, plus deux booléens."""
    out = _clean_active_hours(value, default, path, bad)
    if isinstance(value, dict):
        for key in ("enabled", "allow_waiting"):
            if key in value and not isinstance(value[key], bool):
                bad.append(f"{path}.{key}")
                out[key] = default[key]
    return out


def _clean_dict_of(value, ok, path, bad):
    """Dictionnaire libre : les entrées invalides sont retirées une à une."""
    if not isinstance(value, dict):
        bad.append(path)
        return {}
    out = {}
    for k, v in value.items():
        if ok(v):
            out[k] = copy.deepcopy(v)
        else:
            bad.append(f"{path}.{k}")
    return out


def _slot_ok(slot):
    return (isinstance(slot, dict) and _hhmm_ok(slot.get("time"))
            and ("days" not in slot or _days_ok(slot["days"])))


def _clean_warmup(value, path, bad):
    if not isinstance(value, dict):
        bad.append(path)
        return {}
    out = {}
    for name, slots in value.items():
        if not isinstance(slots, list):
            bad.append(f"{path}.{name}")
            continue
        good = [copy.deepcopy(s) for s in slots if _slot_ok(s)]
        if len(good) != len(slots):
            bad.append(f"{path}.{name}")
        out[name] = good
    return out


def _clean(value, default, path, bad):
    """Valeur validée de `path` (dict : récursif) ; `bad` reçoit les chemins ignorés."""
    if path == "orchestrator.active_hours":
        return _clean_active_hours(value, default, path, bad)
    if path == "alerts.quiet":
        return _clean_quiet(value, default, path, bad)
    if path == "advisor.plan_prices":
        return _clean_dict_of(value, lambda v: _is_number(v) and v > 0, path, bad)
    if path == "couts.taux":
        return _clean_dict_of(value, lambda v: _is_number(v) and v > 0, path, bad)
    if path == "advisor.profile_plans":
        return _clean_dict_of(value, lambda v: isinstance(v, str), path, bad)
    if path == "appearance.account_colors":
        return _clean_dict_of(value, lambda v: isinstance(v, str) and bool(_COLOR.match(v)), path, bad)
    if path == "warmup":
        return _clean_warmup(value, path, bad)
    if isinstance(default, dict):
        if not isinstance(value, dict):
            bad.append(path)
            return copy.deepcopy(default)
        out = {}
        for key, dv in default.items():
            sub = f"{path}.{key}" if path else key
            out[key] = _clean(value[key], dv, sub, bad) if key in value else copy.deepcopy(dv)
        for key, v in value.items():  # clés inconnues : conservées, sans effet
            if key not in default:
                out[key] = copy.deepcopy(v)
        return out
    if isinstance(value, str) and value in OLD_VALUES.get(path, {}):
        value = OLD_VALUES[path][value]
    if _valid(path, value, default):
        return copy.deepcopy(value)
    bad.append(path)
    return copy.deepcopy(default)


UNREADABLE = "settings.json illisible"
_reported = set()


def _read():
    """(contenu, lisible) : le fichier tel qu'il est, sans jamais l'écrire."""
    try:
        text = settings_path().read_text()
    except OSError:
        return {}, True  # absent : les valeurs par défaut sont normales
    try:
        data = json.loads(text)
    except ValueError:
        return {}, False
    return (data, True) if isinstance(data, dict) else ({}, False)


def _load():
    raw, readable = _read()
    bad = []
    out = _clean(raw, DEFAULTS, "", bad)
    return out, ([] if readable else [UNREADABLE]) + sorted(set(bad))


def problems():
    """Clés du fichier ignorées (valeur invalide) ; [] si tout va bien."""
    return _load()[1]


def load_settings():
    out, bad = _load()
    key = tuple(bad)
    if bad and key not in _reported:  # une seule fois par ensemble de clés
        _reported.add(key)
        log.warning("réglages ignorés (valeurs par défaut utilisées) : %s", ", ".join(bad))
    return out


def save_settings(s):
    core.atomic_write_json(settings_path(), s)
