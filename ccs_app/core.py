"""Profils, jetons OAuth et API d'usage (même format de stockage que `ccs`).

Chaque profil vit dans ~/.claude-accounts/<nom>/ : oauth.json (claudeAiOauth +
organizationUuid), account.json (oauthAccount), usage.json (dernier usage).
"""

import fcntl
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
TOKEN_URL = "https://platform.claude.com/v1/oauth/token"
CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
DEFAULT_SCOPES = ["user:profile", "user:inference", "user:sessions:claude_code"]
USER_AGENT = "ccs/0.1"

# Marge avant expiration à partir de laquelle on renouvelle le jeton.
EXPIRY_MARGIN_MS = 2 * 60 * 1000

LIMIT_LABELS = {
    "session": "Session (5 h)",
    "weekly_all": "Semaine · tous modèles",
    "weekly_opus": "Semaine · Opus",
    "weekly_sonnet": "Semaine · Sonnet",
    "weekly_scoped": "Semaine",  # suivi de la portée : « Semaine · Fable »
}
# Ancien format de réponse : clé -> kind du nouveau format.
LEGACY_KINDS = [
    ("five_hour", "session"),
    ("seven_day", "weekly_all"),
    ("seven_day_opus", "weekly_opus"),
    ("seven_day_sonnet", "weekly_sonnet"),
]

DAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
          "juil.", "août", "sept.", "oct.", "nov.", "déc."]


class UsageError(Exception):
    pass


# --------------------------------------------------------------------------
# Chemins (relus à chaque appel : HOME, CLAUDE_CONFIG_DIR, CCS_HOME)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Paths:
    home: Path
    config_dir: Path
    creds: Path
    global_json: Path
    store: Path


def paths():
    home = Path(os.environ.get("HOME") or Path.home())
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        config_dir = Path(os.environ["CLAUDE_CONFIG_DIR"])
        global_json = config_dir / ".claude.json"
    else:
        config_dir = home / ".claude"
        global_json = home / ".claude.json"
    store = Path(os.environ.get("CCS_HOME") or home / ".claude-accounts")
    return Paths(home, config_dir, config_dir / ".credentials.json", global_json, store)


# Racines XDG (seul endroit qui les calcule) : la variable si elle est un chemin absolu,
# sinon le dossier habituel sous HOME. Les dossiers de CCS sont `<racine>/ccs`.
_XDG = {"config": ("XDG_CONFIG_HOME", ".config"), "cache": ("XDG_CACHE_HOME", ".cache"),
        "data": ("XDG_DATA_HOME", ".local/share"), "state": ("XDG_STATE_HOME", ".local/state")}


def xdg_home(kind):
    """Racine XDG `config`, `cache`, `data` ou `state` (relue à chaque appel)."""
    var, default = _XDG[kind]
    value = os.environ.get(var, "")
    return Path(value) if os.path.isabs(value) else paths().home / default


def ccs_dir(kind):
    """`${XDG_<KIND>_HOME}/ccs` : configuration, cache, données ou état de CCS hors du store."""
    return xdg_home(kind) / "ccs"


# --------------------------------------------------------------------------
# Fichiers
# --------------------------------------------------------------------------

def load_json(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def atomic_write_json(path, data):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())   # jetons OAuth : jamais de fichier vide après une coupure
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


@contextmanager
def store_lock():
    """Empêche deux renouvellements simultanés du même jeton (rotation)."""
    store = paths().store
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(store / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


# --------------------------------------------------------------------------
# Profils
# --------------------------------------------------------------------------

@dataclass
class Profile:
    name: str
    email: str
    org: str
    plan: str
    active: bool


def account_key(acc):
    return f"{acc.get('accountUuid')}|{acc.get('organizationUuid')}" if acc else None


def live_account():
    return load_json(paths().global_json).get("oauthAccount") or None


def live_logged_in():
    oauth = load_json(paths().creds).get("claudeAiOauth") or {}
    return bool(oauth.get("refreshToken"))


def list_profiles():
    store = paths().store
    if not store.is_dir():
        return []
    live = account_key(live_account())
    out = []
    for d in sorted(p for p in store.iterdir() if p.is_dir()):
        acc = load_json(d / "account.json")
        if not acc.get("accountUuid"):
            continue
        oauth = load_json(d / "oauth.json").get("claudeAiOauth") or {}
        out.append(Profile(
            name=d.name,
            email=acc.get("emailAddress", "?"),
            org=acc.get("organizationName", ""),
            plan=oauth.get("subscriptionType") or "?",
            active=live is not None and account_key(acc) == live,
        ))
    out.sort(key=lambda p: not p.active)
    return out


def active_profile_name():
    for p in list_profiles():
        if p.active:
            return p.name
    return None


def claude_running():
    try:
        r = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "claude"],
                           capture_output=True, timeout=5)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------

def http_json(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        **({"Content-Type": "application/json"} if body is not None else {}),
        **(headers or {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:200]
        raise UsageError(f"HTTP {e.code} : {detail}") from e
    except urllib.error.URLError as e:
        raise UsageError(f"réseau : {e.reason}") from e
    except (OSError, ValueError) as e:
        raise UsageError(f"réseau : {e}") from e


def refresh_tokens(oauth):
    try:
        data = http_json("POST", TOKEN_URL, {
            "grant_type": "refresh_token",
            "refresh_token": oauth["refreshToken"],
            "client_id": CLIENT_ID,
            "scope": " ".join(oauth.get("scopes") or DEFAULT_SCOPES),
        })
    except UsageError as e:
        if "invalid_grant" in str(e):
            raise UsageError("connexion expirée ou révoquée : supprime ce profil puis rajoute le compte") from e
        raise
    now = time.time() * 1000
    new = dict(oauth)
    new["accessToken"] = data["access_token"]
    new["refreshToken"] = data.get("refresh_token") or oauth["refreshToken"]
    new["expiresAt"] = int(now + data["expires_in"] * 1000)
    if data.get("refresh_token_expires_in"):
        new["refreshTokenExpiresAt"] = int(now + data["refresh_token_expires_in"] * 1000)
    if data.get("scope"):
        new["scopes"] = data["scope"].split()
    return new


def access_token(name, force_refresh=False):
    """Jeton d'accès valide pour le profil, renouvelé si besoin.

    Le compte actif est lu dans le fichier de connexion vivant (sa copie dans
    le profil peut être périmée). On ne renouvelle jamais son jeton pendant
    qu'une session Claude Code tourne : elle le fait elle-même.
    """
    p = paths()
    with store_lock():
        pfile = p.store / name / "oauth.json"
        live = load_json(p.creds).get("claudeAiOauth") or {}
        stored = load_json(pfile).get("claudeAiOauth") or {}
        # Actif si ~/.claude.json le désigne, ou si son jeton est celui du fichier
        # vivant (fichier ~/.claude.json en cours de réécriture, bascule en cours…).
        active = (active_profile_name() == name or
                  (live.get("refreshToken") and live.get("refreshToken") == stored.get("refreshToken")))
        oauth = live if active else stored
        if not oauth.get("refreshToken"):
            raise UsageError(f"connexion perdue : reconnecte ce compte avec "
                             f"« ccs remove {name} » puis « ccs add {name} »")
        fresh = oauth.get("expiresAt", 0) - time.time() * 1000 > EXPIRY_MARGIN_MS
        if fresh and not force_refresh:
            return oauth["accessToken"]
        if live_logged_in() and live_account() is None:
            raise UsageError("compte connecté illisible pour l'instant ; nouvel essai au prochain relevé")
        if active and claude_running():
            raise UsageError("jeton expiré ; Claude Code le renouvellera à sa prochaine requête")
        old_refresh = oauth["refreshToken"]
        new = refresh_tokens(oauth)
        creds = load_json(p.creds)
        if (creds.get("claudeAiOauth") or {}).get("refreshToken") == old_refresh:
            creds["claudeAiOauth"] = new
            atomic_write_json(p.creds, creds)
        prof = load_json(pfile)
        # Copie absente ou vide (connexion perdue puis retrouvée) : on la remplit.
        if (prof.get("claudeAiOauth") or {}).get("refreshToken") in (old_refresh, None, "") or not active:
            prof["claudeAiOauth"] = new
            atomic_write_json(pfile, prof)
        return new["accessToken"]


@dataclass
class UsageResult:
    usage: dict | None
    fetched_at: float | None
    error: str | None


def _get_usage(token):
    return http_json("GET", USAGE_URL, headers={
        "Authorization": f"Bearer {token}",
        "anthropic-beta": "oauth-2025-04-20",
    })


FRESH_S = 30            # relevé récent réutilisé tel quel
PAUSE_MIN_S = 300       # première pause après un 429
PAUSE_MAX_S = 1800      # pause la plus longue


def fetch_usage(name, max_age=0):
    """Usage du profil ; en cas d'erreur, dernier usage connu + message."""
    cache = paths().store / name / "usage.json"
    c = load_json(cache)
    now = time.time()
    # Pause partagée par tous les processus (démon, `ccs usage`…) après un 429.
    if (c.get("pauseUntil") or 0) > now:
        return UsageResult(c.get("data"), c.get("fetchedAt"),
                           c.get("lastError") or "HTTP 429 (pause en cours)")
    # Relevé tout frais d'un autre processus : inutile de redemander.
    if max_age and c.get("data") and now - (c.get("fetchedAt") or 0) < max_age:
        return UsageResult(c["data"], c["fetchedAt"], None)
    try:
        try:
            data = _get_usage(access_token(name))
        except UsageError as e:
            if not str(e).startswith("HTTP 401") or active_profile_name() == name:
                raise
            data = _get_usage(access_token(name, force_refresh=True))
        now = time.time()
        atomic_write_json(cache, {"fetchedAt": now, "data": data})
        return UsageResult(data, now, None)
    except UsageError as e:
        c = load_json(cache)
        if str(e).startswith("HTTP 429"):
            # Attente doublée à chaque 429 de suite : 5, 10, 20 puis 30 min au plus.
            pause = min(PAUSE_MAX_S, max(PAUSE_MIN_S, 2 * (c.get("pauseS") or 0)))
            c.update(pauseS=pause, pauseUntil=time.time() + pause, lastError=str(e))
            atomic_write_json(cache, c)
        return UsageResult(c.get("data"), c.get("fetchedAt"), str(e))


# --------------------------------------------------------------------------
# Limites
# --------------------------------------------------------------------------

@dataclass
class Limit:
    kind: str
    label: str
    percent: float
    resets_at: datetime | None


def _scope_part(value):
    """Nom lisible d'une partie de portée (modèle, surface), sinon ""."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("display_name", "name", "id"):
            if isinstance(value.get(key), str) and value[key].strip():
                return value[key].strip()
    return ""


def scope_text(scope):
    """Portée d'une limite en texte (« Fable », « Fable · Claude Code »).

    Jamais de données brutes : une forme inconnue donne "".
    """
    if isinstance(scope, str):
        return scope.strip()
    if not isinstance(scope, dict):
        return ""
    parts = [_scope_part(scope.get(key)) for key in ("model", "surface")]
    return " · ".join(p for p in parts if p)


def label_for(kind, scope=None):
    if not isinstance(kind, str) or not kind:
        kind = "inconnu"
    label = LIMIT_LABELS.get(kind) or kind.replace("_", " ").capitalize()
    scope = scope_text(scope)
    return f"{label} · {scope}" if scope else label


def parse_dt(s):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_limits(usage):
    if not usage:
        return []
    out = []
    for lim in usage.get("limits") or []:
        kind = lim.get("kind")
        if not isinstance(kind, str) or not kind:
            kind = "inconnu"
        out.append(Limit(kind, label_for(kind, lim.get("scope")),
                         float(lim.get("percent") or 0), parse_dt(lim.get("resets_at"))))
    if not out:
        for key, kind in LEGACY_KINDS:
            w = usage.get(key)
            if w and w.get("utilization") is not None:
                out.append(Limit(kind, label_for(kind), float(w["utilization"]),
                                 parse_dt(w.get("resets_at"))))
    return out


# --------------------------------------------------------------------------
# Formats
# --------------------------------------------------------------------------

def fmt_reset(dt, now=None):
    if not dt:
        return ""
    now = now or datetime.now(timezone.utc)
    secs = (dt - now).total_seconds()
    if secs <= 0:
        return "réinitialisé"
    if secs < 24 * 3600:
        h, m = int(secs // 3600), int(secs % 3600 // 60)
        return f"réinitialisation dans {h} h {m:02d}" if h else f"réinitialisation dans {m} min"
    local = dt.astimezone()
    return (f"réinitialisation {DAYS[local.weekday()]} {local.day} "
            f"{MONTHS[local.month - 1]} à {local:%H:%M}")


def fr(value, digits=1):
    """Nombre à la française (virgule décimale)."""
    return f"{value:.{digits}f}".replace(".", ",")


def fmt_time(ts):
    if not ts:
        return ""
    return datetime.fromtimestamp(ts).strftime("%H:%M")


# --------------------------------------------------------------------------
# ccs
# --------------------------------------------------------------------------

def ccs_bin():
    if os.environ.get("CCS_BIN"):
        return os.environ["CCS_BIN"]
    here = Path(__file__)
    if here.parts[:4] == ("/", "usr", "lib", "ccs"):
        return "/usr/bin/ccs"  # version installée : jamais une ancienne copie du PATH
    sibling = here.resolve().parent.parent / "bin" / "ccs"
    if sibling.exists():
        return str(sibling)
    return shutil.which("ccs") or "/usr/bin/ccs"


def run_ccs(args, timeout=None):
    """Lance `ccs`. CCS_VIA vide : `ccs use` ne note pas l'origine de la bascule pour le
    journal (switch_log) ; l'appelant l'a notée (application, icône…) ou le service
    enregistre lui-même sa bascule (automatique, notification, hook)."""
    p = paths()
    env = dict(os.environ, NO_COLOR="1", CCS_VIA="",
               PATH=f"{p.home}/.local/bin:{os.environ.get('PATH', '/usr/bin:/bin')}")
    try:
        return subprocess.run([ccs_bin(), *args], capture_output=True, text=True, env=env,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess([ccs_bin(), *args], 124, "",
                                           f"ccs {' '.join(args)} : délai de {timeout} s dépassé")
