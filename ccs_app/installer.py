"""Mise à jour en un clic : télécharge de la release GitHub le .deb de chaque paquet CCS
installé (ccs, et ccs-bureau, ccs-serveur, ccs-desktop, ccs-all s'ils sont là : même version exigée),
les vérifie et les installe ensemble, sans jamais retirer de paquet (`--no-remove`).

Logique sans GTK ; réseau (`opener`), exécution de commandes (`run`) et progression
(`progress`) sont injectables. Sécurité : seules les URL de téléchargement du dépôt
mawena/CCS sont acceptées (redirections vers les hôtes de stockage GitHub comprises),
la somme SHA-256 est vérifiée contre `SHA256SUMS`, puis `dpkg-deb -f` doit confirmer
le nom du paquet et la version annoncée, plus récente que l'installée. Toute erreur laisse
le système intact et nettoie le dossier temporaire (privé, 0700), sauf quand on propose la
commande `sudo apt install` à copier : le paquet vérifié reste alors disponible.
"""

import hashlib
import http.client
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, updates

REPO = "mawena/CCS"
API_RELEASES = f"https://api.github.com/repos/{REPO}/releases"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
API_ASSET_PREFIX = f"https://api.github.com/repos/{REPO}/releases/assets/"
# Hôtes vers lesquels GitHub redirige les téléchargements de pièces jointes.
REDIRECT_HOSTS = ("objects.githubusercontent.com", "release-assets.githubusercontent.com")
USER_AGENT = "ccs"
TIMEOUT_S = 20
MAX_JSON = 1 << 20
MAX_SUMS = 1 << 16
MAX_DEB = 64 << 20
CHUNK = 1 << 16

PHASES = ("download", "verify", "install")
# Même version, mis à jour ensemble : ccs-bureau et ccs-serveur exigent ccs de même version.
PACKAGES = ("ccs", "ccs-bureau", "ccs-natif", "ccs-serveur", "ccs-desktop", "ccs-all")
UNIT_PREFIX = "ccs-maj-"


class InstallError(Exception):
    """Échec clair, rien d'installé. `fallback` : commande à copier, si elle aide."""

    def __init__(self, message, fallback=None):
        super().__init__(message)
        self.fallback = fallback


@dataclass
class Plan:
    version: str
    notes: str
    deb_name: str
    deb_url: str
    sums_url: str
    others: dict = field(default_factory=dict)   # {paquet: (nom du .deb, url)} hors ccs


@dataclass
class Result:
    ok: bool
    version: str
    message: str
    fallback: str = None


# --------------------------------------------------------------------------
# Réseau : liste blanche d'URL
# --------------------------------------------------------------------------

def allowed_url(url, version=None):
    """Vrai pour une pièce jointe de ce dépôt (page de téléchargement de la version
    annoncée, ou URL d'API des pièces jointes), en https, sans caractère douteux."""
    if not isinstance(url, str) or not url.isprintable() or " " in url or "\\" in url:
        return False
    if url.startswith(API_ASSET_PREFIX):
        return url[len(API_ASSET_PREFIX):].isdigit()
    base = f"{DOWNLOAD_PREFIX}v{version}/"
    if version is None or not url.startswith(base):
        return False
    rest = url[len(base):]
    return bool(rest) and not any(c in rest for c in "/?#%") and rest != ".."


def allowed_redirect(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in REDIRECT_HOSTS and p.port in (None, 443)


def _version_of(url):
    m = re.search(r"/releases/download/v([^/]+)/", url or "")
    return m.group(1) if m else None


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Une redirection ne mène qu'au dépôt ou au stockage des pièces jointes de GitHub."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not (allowed_redirect(newurl) or allowed_url(newurl, _version_of(req.full_url))
                or allowed_url(newurl)):
            raise urllib.error.URLError(f"redirection refusée : {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def default_opener(req, timeout=TIMEOUT_S):
    return urllib.request.build_opener(_Redirects).open(req, timeout=timeout)


def _request(url, accept=None):
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                "Accept": accept or "*/*"})


def _network_error(e):
    if isinstance(e, urllib.error.HTTPError):
        return InstallError(f"GitHub a répondu HTTP {e.code}.")
    if isinstance(e, urllib.error.URLError):
        return InstallError(f"Réseau indisponible : {e.reason}.")
    return InstallError(f"Réseau indisponible : {e}.")


_NET = (OSError, http.client.HTTPException)


def fetch_json(url, opener=None):
    opener = opener or default_opener
    try:
        with opener(_request(url, "application/vnd.github+json"), timeout=TIMEOUT_S) as r:
            return json.loads(r.read(MAX_JSON))
    except ValueError as e:
        raise InstallError("Réponse de GitHub illisible.") from e
    except _NET as e:
        raise _network_error(e) from e


def download(url, dest, limit, opener=None, progress=None):
    """Télécharge `url` dans `dest` (au plus `limit` octets). progress(fait, total|None)."""
    if not (allowed_url(url, _version_of(url))):
        raise InstallError("Adresse de téléchargement refusée : elle ne vient pas du dépôt "
                           f"{REPO}.")
    opener = opener or default_opener
    total = None
    done = 0
    try:
        with opener(_request(url, "application/octet-stream"), timeout=TIMEOUT_S) as r:
            try:
                total = int(r.headers.get("Content-Length")) if r.headers else None
            except (TypeError, ValueError, AttributeError):
                total = None
            if total is not None and total > limit:
                raise InstallError("Fichier annoncé trop volumineux, téléchargement refusé.")
            fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                while True:
                    chunk = r.read(CHUNK)
                    if not chunk:
                        break
                    done += len(chunk)
                    if done > limit:
                        raise InstallError("Fichier trop volumineux, téléchargement interrompu.")
                    out.write(chunk)
                    if progress:
                        progress(done, total)
    except _NET as e:
        raise _network_error(e) from e
    if total is not None and done != total:
        raise InstallError("Téléchargement incomplet.")


# --------------------------------------------------------------------------
# Release et pièces jointes
# --------------------------------------------------------------------------

def deb_name(version, package="ccs"):
    return f"{package}_{version}_all.deb"


def _asset_url(asset, version):
    for key in ("browser_download_url", "url"):
        if allowed_url(asset.get(key), version):
            return asset[key]
    return None


def plan_from_release(data):
    """Plan d'installation d'après la réponse de l'API, ou InstallError."""
    release = updates.parse_release(data)
    if release is None:
        raise InstallError("Aucune version publiée lisible sur GitHub.")
    v = release.version
    assets = data.get("assets")
    by_name = {}
    for a in assets if isinstance(assets, list) else []:
        if isinstance(a, dict) and isinstance(a.get("name"), str):
            by_name.setdefault(a["name"], a)
    deb, sums = by_name.get(deb_name(v)), by_name.get("SHA256SUMS")
    if deb is None or sums is None:
        raise InstallError(f"La version {v} n'a pas de pièce jointe {deb_name(v)} et SHA256SUMS.")
    deb_url, sums_url = _asset_url(deb, v), _asset_url(sums, v)
    if deb_url is None or sums_url is None:
        raise InstallError("Adresse de téléchargement refusée : elle ne vient pas du dépôt "
                           f"{REPO}.")
    others = {}
    for pkg in PACKAGES[1:]:
        asset = by_name.get(deb_name(v, pkg))
        url = _asset_url(asset, v) if asset else None
        if url:
            others[pkg] = (deb_name(v, pkg), url)
    notes = data.get("body") if isinstance(data.get("body"), str) else ""
    return Plan(v, notes, deb_name(v), deb_url, sums_url, others)


def fetch_plan(version=None, opener=None):
    """Dernière release, ou celle de `version` (tag annoncé)."""
    if version is None:
        url = f"{API_RELEASES}/latest"
    else:
        if updates.parse_version(version) is None:
            raise InstallError(f"Version illisible : {version}")
        url = f"{API_RELEASES}/tags/v{version.strip().lstrip('vV')}"
    return plan_from_release(fetch_json(url, opener))


# --------------------------------------------------------------------------
# Vérifications
# --------------------------------------------------------------------------

def parse_sums(text):
    """{nom: somme} d'un fichier `sha256sum` (« <hex>  <nom> » ou « <hex> *<nom> »)."""
    sums = {}
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]?(\S.*)", line.strip("\r\n"))
        if m:
            sums[os.path.basename(m.group(2).strip())] = m.group(1).lower()
    return sums


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sum(deb_path, sums_text, name):
    expected = parse_sums(sums_text).get(name)
    if expected is None:
        raise InstallError(f"SHA256SUMS ne contient pas {name} : paquet refusé.")
    if sha256_file(deb_path) != expected:
        raise InstallError("La somme SHA-256 du paquet ne correspond pas : fichier refusé.")


def _run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def check_package(path, version, current, run=None, package="ccs"):
    """`dpkg-deb -f` : Package = celui attendu, Version = annoncée, plus récente que l'installée."""
    rc, out = (run or _run)(["dpkg-deb", "-f", str(path), "Package", "Version"])
    if rc != 0:
        raise InstallError("Le fichier téléchargé n'est pas un paquet Debian lisible.")
    fields = {}
    for line in out.splitlines():
        k, sep, v = line.partition(":")
        if sep:
            fields[k.strip()] = v.strip()
    if fields.get("Package") != package:
        raise InstallError(f"Le paquet téléchargé n'est pas « {package} » : refusé.")
    if fields.get("Version") != version:
        raise InstallError(f"Le paquet est en version {fields.get('Version')}, "
                           f"pas {version} : refusé.")
    if not updates.is_newer(version, current):
        raise InstallError(f"La version {version} n'est pas plus récente que {current}.")


def is_package_install(run=None, path=None):
    """Vrai si ce code vient du paquet dpkg (sinon : copie de développement, mise à jour
    par git)."""
    path = str(path or Path(__file__).resolve())
    rc, out = (run or _run)(["dpkg", "-S", path])
    return rc == 0 and out.startswith("ccs:")


def installed_packages(run=None):
    """Paquets CCS installés, « ccs » en tête."""
    _rc, out = (run or _run)(["dpkg-query", "-W", "-f", "${Package} ${db:Status-Status}\n", *PACKAGES])
    found = {parts[0] for parts in (line.split() for line in (out or "").splitlines())
             if len(parts) == 2 and parts[1] == "installed"}
    return ["ccs"] + [p for p in PACKAGES[1:] if p in found]


def install_command(deb_paths, via="pkexec", detach=False):
    """Commande d'installation. --no-remove : apt-get -y échoue plutôt que de retirer un paquet
    (ccs-bureau…) pour résoudre les dépendances. via="pkexec" : fenêtre polkit ; via="ccs-root" :
    commande sans préfixe, lancée par sudo avec le mot de passe de `ccs root`. detach : apt-get
    tourne dans une unité systemd à part (`systemd-run --wait`), hors de l'arbre du processus
    appelant : le redémarrage du pont d'où vient la commande (un chat) ne coupe pas apt."""
    cmd = ["apt-get", "install", "-y", "--no-remove", *(str(Path(d).resolve()) for d in deb_paths)]
    if detach:
        cmd = ["systemd-run", f"--unit={UNIT_PREFIX}{int(time.time())}", "--collect", "--wait",
               "--quiet", "--", *cmd]
    return ["pkexec", *cmd] if via == "pkexec" else cmd


def manual_command(deb_paths):
    return "sudo apt install " + " ".join(shlex.quote(str(Path(d).resolve())) for d in deb_paths)


def root_route(askpass=None):
    """« ccs-root » si `ccs-askpass` est là (mot de passe demandé sur les appareils de
    l'utilisateur, même sans écran), sinon « pkexec »."""
    if askpass is None:
        from . import root_keeper
        askpass = root_keeper.askpass_path()
    return "ccs-root" if askpass else "pkexec"


def can_detach(which=shutil.which):
    return which("systemd-run") is not None


def _run_root(cmd):
    """Comme `ccs root -- <cmd>`, sortie capturée : (code, sortie), (None, "") si impossible."""
    from . import root_keeper
    askpass = root_keeper.askpass_path()
    if askpass is None or not root_keeper.ensure_keeper():
        return None, ""
    env = dict(os.environ, SUDO_ASKPASS=askpass, CCS_ROOT_COMMAND=shlex.join(cmd))
    try:
        r = subprocess.run(["sudo", "-k", "-A", "--", *cmd], env=env, capture_output=True,
                           text=True, timeout=1200)
    except (OSError, subprocess.SubprocessError):
        return None, ""
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def _install(deb_paths, run, via="pkexec", detach=False, root_run=None):
    manual = manual_command(deb_paths)
    cmd = install_command(deb_paths, via, detach)
    rc, out = run(cmd) if via == "pkexec" else (root_run or _run_root)(cmd)
    tool = "pkexec" if via == "pkexec" else "ccs root"
    if rc is None:
        raise InstallError(f"{tool} est indisponible : installe le paquet avec la commande "
                           "ci-dessous.", fallback=manual)
    if rc in (126, 127) or (via != "pkexec" and rc == 1 and "sudo:" in out):
        raise InstallError("Mot de passe refusé ou demande fermée : rien n'a été installé. "
                           "Tu peux installer avec la commande ci-dessous.", fallback=manual)
    if rc != 0:
        tail = " ".join(out.strip().splitlines()[-2:])[:300]
        if detach and not tail:
            tail = f"Journal : journalctl -u '{UNIT_PREFIX}*'"
        raise InstallError(f"L'installation a échoué (code {rc}). {tail}".strip())


# --------------------------------------------------------------------------
# Enchaînement
# --------------------------------------------------------------------------

def install(plan=None, current=None, opener=None, run=None, progress=None, tmp_root=None,
            via="pkexec", detach=False, root_run=None):
    """Télécharge, vérifie et installe. Renvoie un Result ; lève InstallError.
    progress(phase, fraction|None) avec phase dans PHASES."""
    current = current or __version__
    run = run or _run
    note = progress or (lambda *_: None)
    if plan is None:
        plan = fetch_plan(opener=opener)
    if not updates.is_newer(plan.version, current):
        return Result(True, current, f"CCS {current} est déjà à jour.")
    packages = installed_packages(run)
    missing = [p for p in packages[1:] if p not in plan.others]
    if missing:
        raise InstallError(f"La version {plan.version} n'a pas de paquet {', '.join(missing)} : mise à "
                           "jour impossible sans casser l'installation.")
    wanted = [("ccs", plan.deb_name, plan.deb_url)] + [(p, *plan.others[p]) for p in packages[1:]]
    tmp = tempfile.mkdtemp(prefix="ccs-maj-", dir=tmp_root)
    os.chmod(tmp, 0o700)
    keep = False
    try:
        sums = os.path.join(tmp, "SHA256SUMS")
        note("download", 0.0)
        download(plan.sums_url, sums, MAX_SUMS, opener)
        debs = []
        for i, (pkg, name, url) in enumerate(wanted):
            path = os.path.join(tmp, name)
            download(url, path, MAX_DEB, opener, lambda done, total, i=i: note(
                "download", (i + done / total) / len(wanted) if total else None))
            debs.append((pkg, name, path))
        note("download", 1.0)
        note("verify", None)
        try:
            text = Path(sums).read_text(encoding="utf-8")
        except (OSError, ValueError) as e:
            raise InstallError("SHA256SUMS illisible.") from e
        for pkg, name, path in debs:
            verify_sum(path, text, name)
            check_package(path, plan.version, current, run, pkg)
        note("install", None)
        try:
            _install([path for _pkg, _name, path in debs], run, via, detach, root_run)
        except InstallError as e:
            keep = e.fallback is not None  # le paquet vérifié reste pour la commande manuelle
            raise
        return Result(True, plan.version, f"CCS {plan.version} est installé.")
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------
# Sous-commande « ccs update »
# --------------------------------------------------------------------------

USAGE = """usage : ccs update [--check]

Installe la dernière version de CCS publiée sur GitHub (téléchargement, vérification
SHA-256 et du paquet, puis installation après mot de passe).
  --verifier   indique seulement s'il y a une nouvelle version, sans rien installer"""


def command(args, opener=None, run=None, out=print, current=None, via=None, detach=None,
            root_run=None):
    """(code, texte) de `ccs update [--check]`. Code 0 : à jour / installé /
    nouvelle version signalée ; 1 : échec ; 2 : usage. `out(ligne)` reçoit la progression."""
    args = list(args)
    if args in (["-h"], ["--help"], ["--aide"]):
        return 0, USAGE
    if args not in ([], ["--verifier"]):
        return 2, USAGE
    current = current or __version__
    if not is_package_install(run):
        return 1, "Copie de développement : mise à jour par git."
    try:
        plan = fetch_plan(opener=opener)
        if not updates.is_newer(plan.version, current):
            return 0, f"CCS {current} est à jour."
        if args:
            return 0, f"CCS {plan.version} est disponible (installée : {current})."
        via = via or root_route()
        detach = can_detach() if detach is None else detach
        labels = {"download": "Téléchargement…", "verify": "Vérification…",
                  "install": "Installation (mot de passe demandé"
                             + (" sur tes appareils" if via == "ccs-root" else "")
                             + ")…"}
        seen = []

        def progress(phase, _fraction):
            if phase not in seen:
                seen.append(phase)
                out(labels[phase])
        result = install(plan, current, opener, run, progress, via=via, detach=detach,
                         root_run=root_run)
    except InstallError as e:
        return 1, str(e) + (f"\n  {e.fallback}" if e.fallback else "")
    return 0, result.message


# --------------------------------------------------------------------------
# Notes de version
# --------------------------------------------------------------------------

def plain_notes(markdown):
    """Corps Markdown de la release en texte lisible (sans balisage)."""
    lines = []
    for raw in (markdown or "").replace("\r", "").splitlines():
        line = raw.rstrip()
        if re.match(r"\s*(```.*|---+|\*\*\*+)$", line):
            continue
        m = re.match(r"\s{0,3}#{1,6}\s+(.*)", line)
        if m:
            if lines and lines[-1] != "":
                lines.append("")
            line = m.group(1).strip()
        line = re.sub(r"^(\s*)[-*+]\s+(\[[ xX]\]\s+)?", lambda g: f"{g.group(1)}• ", line)
        line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\(([^)]*)\)", r"\1 (\2)", line)
        line = re.sub(r"(\*\*|__)(.+?)\1", r"\2", line)
        line = re.sub(r"`([^`]*)`", r"\1", line)
        if line == "" and lines and lines[-1] == "":
            continue
        lines.append(line)
    return "\n".join(lines).strip()


# ---- version déjà en mémoire ----------------------------------------------------------------

def code_stamp(root=None):
    """Empreinte du code de CCS sur le disque (date de modification la plus récente des .py du
    paquet et de `gui/`) ; elle change quand un nouveau paquet remplace les fichiers. None si
    le dossier est illisible. Sert à proposer de relancer une application ouverte avant."""
    root = Path(root) if root is not None else Path(__file__).resolve().parent
    stamps = []
    for folder in (root, root / "gui"):
        try:
            stamps += [e.stat().st_mtime for e in os.scandir(folder)
                       if e.name.endswith(".py") and e.is_file()]
        except OSError:
            continue
    return max(stamps) if stamps else None
