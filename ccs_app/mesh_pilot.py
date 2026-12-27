"""Piloter un nouveau PC sans rien y configurer (sessions du web, `ccs remote`).

Le PC et le VPS se parlent déjà pour les comptes (`mesh_accounts` : appareil accepté, reconnu par
`tailscale whois`). La même demande porte le nom d'utilisateur du PC ; la réponse, la clé publique
SSH du VPS. Le PC l'autorise, le VPS le déclare dans `machines.toml`.

- La clé n'est acceptée que depuis l'adresse du VPS dans le réseau maillé (`from="100.64.x"`).
- Une clé ou une machine déjà réglée à la main n'est jamais modifiée.
- Le clavier et la souris à distance (`ccs-entree`) sont activés une fois, sauf refus déjà donné.
- Les lecteurs (musique, vidéo) sont annoncés de même (`ccs-audio`), sans partager le son.
- Réglage « Piloter ce PC depuis mes appareils » (actif par défaut) : le couper retire la clé et
  arrête le clavier et les lecteurs.
"""

import contextlib
import fcntl
import getpass
import ipaddress
import os
import pwd
import re
from pathlib import Path

from . import audio, entree, settings

MARK = "ccs-pilotage"                  # commentaire de nos lignes d'authorized_keys
SSHD = "/usr/sbin/sshd"
# Comptes de l'écran de connexion : leur session lance aussi les services utilisateur.
GREETERS = frozenset({"gdm", "gdm-greeter", "gnome-initial-setup", "lightdm", "sddm"})
KEY_RE = re.compile(r"^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)) ([A-Za-z0-9+/]{60,2000}={0,2})(?: .*)?$")


def system_account(user=None):
    """Compte sans session de travail (écran de connexion…) : CCS n'y relie ni ne pilote rien.
    Sans `user` : le compte courant, reconnu aussi à son shell (`nologin`)."""
    if user is None:
        try:
            pw = pwd.getpwuid(os.getuid())
        except KeyError:
            return False
        if os.path.basename(pw.pw_shell) in ("nologin", "false"):
            return True
        user = pw.pw_name
    return user in GREETERS or user.startswith("gdm-")


def wanted(s=None):
    cfg = (s if s is not None else settings.load_settings()).get("network")
    return not isinstance(cfg, dict) or cfg.get("control", True) is not False


def set_wanted(value):
    s = settings.load_settings()
    cfg = s.get("network")
    s["network"] = cfg = cfg if isinstance(cfg, dict) else {}
    cfg["control"] = bool(value)
    if not value and cfg.get("keyboard"):
        cfg.pop("keyboard")              # rallumer le réglage le réactivera
        entree.service("off")
    media = not value and cfg.pop("media", None)
    settings.save_settings(s)
    if media and not audio.load_config()["active"]:
        audio.service("off")
    if not value:
        revoke()


def note_keyboard(on):
    """Choix de l'utilisateur (`ccs input enable|disable`) : il l'emporte sur l'activation d'office."""
    s = settings.load_settings()
    cfg = s.get("network")
    s["network"] = cfg = cfg if isinstance(cfg, dict) else {}
    cfg["keyboard"] = bool(on)
    settings.save_settings(s)


def enable_keyboard(device=entree.UINPUT):
    """PC accepté : clavier et souris à distance activés, une seule fois. True si c'est fait ici."""
    cfg = settings.load_settings().get("network")
    if not wanted() or (isinstance(cfg, dict) and cfg.get("keyboard") is not None) \
            or not os.path.exists(device) or os.getuid() == 0:
        return False
    ok, _err = entree.service("on")
    if ok:
        note_keyboard(True)
    return ok


def enable_players(systemctl="/usr/bin/systemctl"):
    """PC accepté : ses lecteurs annoncés aux autres appareils, une seule fois. True si c'est fait ici."""
    s = settings.load_settings()
    cfg = s.get("network")
    if not wanted(s) or (isinstance(cfg, dict) and cfg.get("media") is not None) \
            or not os.path.exists(systemctl) or os.getuid() == 0:
        return False
    ok, err = audio.service("on")
    if not ok:
        raise OSError(err)
    s["network"] = cfg = cfg if isinstance(cfg, dict) else {}
    cfg["media"] = True
    settings.save_settings(s)
    return True


def offer(sshd=SSHD):
    """Ce que le PC propose au VPS : {"user": …}, ou None (réglage coupé, pas de serveur SSH, root)."""
    if not wanted() or not os.path.exists(sshd) or os.getuid() == 0:
        return None
    return {"user": getpass.getuser()}


# ------------------------------------------------------------------ côté PC : authorized_keys

def _path():
    return Path.home() / ".ssh" / "authorized_keys"


@contextlib.contextmanager
def _locked():
    d = _path().parent
    d.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(d, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _lines():
    try:
        return _path().read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except FileNotFoundError:
        return []


def _write(lines):
    path = Path(os.path.realpath(_path()))        # un lien symbolique reste un lien
    tmp = path.with_name(f"{path.name}.{os.getpid()}.ccs")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write("".join(line + "\n" for line in lines))
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _ours(line):
    return line.startswith('from="') and line.endswith(" " + MARK)


def authorize(key, ip):
    """Autorise la clé du VPS, seulement depuis `ip`. Renvoie True si le fichier a changé."""
    m = KEY_RE.match(key) if isinstance(key, str) else None
    if not m or not wanted():
        return False
    line = f'from="{ipaddress.ip_address(ip)}" {m[1]} {m[2]} {MARK}'
    with _locked():
        old = _lines()
        others = [x for x in old if not _ours(x)]
        by_hand = any(m[2] in x.split() for x in others if not x.lstrip().startswith("#"))
        new = others if by_hand else [*others, line]
        if new == old:
            return False
        _write(new)
    return True


def revoke():
    with _locked():
        old = _lines()
        new = [x for x in old if not _ours(x)]
        if new != old:
            _write(new)
            return True
    return False


# ------------------------------------------------------------------ côté VPS : machines.toml

def receive(name, pilot):
    """Demande d'un PC accepté : le déclare (ou l'oublie) et renvoie la clé publique à autoriser."""
    from . import distant
    user = pilot.get("user") if isinstance(pilot, dict) else None
    if isinstance(user, str) and system_account(user):
        return None                      # l'écran de connexion d'un PC pas encore à jour
    if pilot is None:
        distant.forget_mesh(name)
        return None
    if not isinstance(user, str) or user == "root" or not distant.UNIX_USER.match(user):
        return None
    distant.declare_mesh(name, user)
    return distant.public_key()
