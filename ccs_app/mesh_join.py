"""Relier CE PC au réseau maillé depuis CCS, et couper ou rétablir la liaison (paramètres du bureau).

Le paquet `ccs-desktop` installe le client `tailscale` et autorise l'utilisateur à le piloter
(`tailscale set --operator`). Au premier lancement, CCS demande au serveur Headscale une
inscription : le serveur répond par un lien à usage unique. Rien n'entre dans le réseau sans
accord : un appareil déjà connecté à CCS (téléphone) ouvre le lien et valide, après comparaison du
code court affiché des deux côtés. Aucune clé d'entrée n'est donc livrée dans le paquet, qui est
public.

Un PC déjà relié à un autre réseau Tailscale (travail…) n'est jamais modifié.
"""

import getpass
import json
import os
import re
import shutil
import subprocess
import time

from . import network, settings

CCS_URL = "https://ccs.mawena.cloud"
AUTH_RE = re.compile(r"^" + re.escape(network.SERVER_URL) + r"/register/([A-Za-z0-9:_-]{8,200})/?$")
RENEW_S = 12 * 60          # Headscale oublie une demande après 15 min : on en refait une avant

ABSENT, STOPPED, FOREIGN, OFF, PENDING, ON = "absent", "arrete", "autre", "coupe", "attente", "relie"
LABELS = {
    ABSENT: "Le client du réseau (tailscale) n'est pas installé : sudo apt install ccs-desktop",
    STOPPED: "Le service tailscaled ne répond pas : sudo systemctl enable --now tailscaled",
    FOREIGN: "Ce PC est déjà relié à un autre réseau Tailscale : CCS n'y touche pas.",
    OFF: "Liaison coupée",
    PENDING: "En attente de ton accord",
    ON: "Relié",
}


def wanted(s=None):
    """Interrupteur « Réseau maillé » des paramètres (actif par défaut)."""
    cfg = (s if s is not None else settings.load_settings()).get("network")
    return not isinstance(cfg, dict) or cfg.get("mesh", True) is not False


def set_wanted(value):
    s = settings.load_settings()
    cfg = s.get("network")
    s["network"] = cfg = cfg if isinstance(cfg, dict) else {}
    cfg["mesh"] = bool(value)
    settings.save_settings(s)


def _json(argv, run=None):
    r = network._run(argv, run=run)
    try:
        data = json.loads(r.stdout or "")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def read(run=None):
    """État de la liaison : {state, ip, name, key, operator}. `key` : demande en attente d'accord."""
    out = {"state": ABSENT, "ip": "", "name": "", "key": "", "operator": ""}
    if run is None and not network.installed():
        return out
    try:
        st = _json(["tailscale", "status", "--json"], run)
        prefs = _json(["tailscale", "debug", "prefs"], run) or {}
    except network.NetworkError:
        st = None
    if st is None:
        return {**out, "state": STOPPED}
    out["operator"] = prefs.get("OperatorUser") or ""
    backend = st.get("BackendState") or ""
    ours = (prefs.get("ControlURL") or "").rstrip("/") == network.SERVER_URL
    if backend not in ("NeedsLogin", "NoState") and not ours:
        return {**out, "state": FOREIGN}
    if backend in ("Running", "Starting"):
        me = st.get("Self") or {}
        ips = me.get("TailscaleIPs") or [""]
        return {**out, "state": ON, "ip": ips[0], "name": network._short(me.get("DNSName")) or me.get("HostName", "")}
    if backend == "Stopped":
        return {**out, "state": OFF}
    m = AUTH_RE.match(st.get("AuthURL") or "")
    if m:
        return {**out, "state": PENDING, "key": m.group(1)}
    return {**out, "state": OFF, "new": True}


def approve_url(key):
    """Page de CCS où un appareil déjà connecté donne son accord."""
    return f"{CCS_URL}/#/reseau/inscrire/{key}"


def short_code(key):
    """Code à comparer entre ce PC et le téléphone : « 7F3K-92QD »."""
    tail = re.sub(r"[^A-Za-z0-9]", "", key or "")[-8:].upper()
    return f"{tail[:4]}-{tail[4:]}" if len(tail) == 8 else tail


def _fail(r, default):
    lines = [ln for ln in ((r.stderr or "") + "\n" + (r.stdout or "")).splitlines() if ln.strip()]
    raise network.NetworkError(lines[0].strip()[:300] if lines else default)


def allow_user(user=None, run=None):
    """Laisse `user` piloter tailscale sans root (fenêtre de mot de passe du système)."""
    user = user or getpass.getuser()
    argv = ["tailscale", "set", f"--operator={user}"]
    if os.geteuid() != 0:
        argv = ["pkexec", *argv]
    r = network._run(argv, run=run, timeout=180)
    if r.returncode != 0:
        _fail(r, "Droit de piloter tailscale refusé.")


def disconnect(run=None):
    """Coupe la liaison sans désinscrire le PC : la rétablir ne redemande pas d'accord."""
    if read(run)["state"] in (FOREIGN, ABSENT):
        return
    if run is None and network.is_server():
        raise network.NetworkError("Cette machine héberge le réseau : la couper isolerait tous les appareils.")
    r = network._run(["tailscale", "down"], run=run, timeout=30)
    if r.returncode != 0:
        _fail(r, "tailscale down a échoué.")


class Joiner:
    """Relie ce PC. `step()` se rappelle toutes les quelques secondes tant que l'état n'est pas
    « relié » : il lance la demande, la renouvelle avant son expiration, puis constate l'accord."""

    def __init__(self, run=None, popen=subprocess.Popen, clock=time.monotonic, user=None):
        self._run, self._popen, self._clock = run, popen, clock
        self.user = user or getpass.getuser()
        self.proc = None
        self.started = 0.0

    def step(self, ask=True):
        """`ask` : peut ouvrir la fenêtre de mot de passe du système (geste de l'utilisateur)."""
        st = read(self._run)
        if st["state"] in (ABSENT, STOPPED, FOREIGN):
            self.stop()
            return st
        if st["state"] == ON:
            self.stop()
            return st
        running = self.proc is not None and self.proc.poll() is None
        if running and self._clock() - self.started < RENEW_S:
            return st
        failed = self.proc is not None and not running and self.proc.returncode
        if failed and self._clock() - self.started < 5:      # refus immédiat : ne pas insister en boucle
            self.proc = None
            raise network.NetworkError("tailscale n'a pas pu demander l'inscription "
                                       f"(code {failed}) : essaie `ccs network join` dans un terminal.")
        self.stop()
        if os.geteuid() != 0 and st["operator"] != self.user:
            if not ask:
                raise network.NetworkError("CCS n'a pas encore le droit de relier ce PC : touche « Réessayer » "
                                           "(mot de passe administrateur demandé une fois).")
            allow_user(self.user, self._run)
        argv = ["tailscale", "up"]
        if st.get("new") or st["state"] == PENDING:
            argv += [f"--login-server={network.SERVER_URL}", "--accept-dns=false"]
            if os.geteuid() != 0:
                argv.append(f"--operator={self.user}")
            if st["state"] == PENDING:
                argv.append("--force-reauth")
        self.proc = self._popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        self.started = self._clock()
        return st

    def stop(self):
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()


def join(out=print, wait_s=RENEW_S, sleep=time.sleep, joiner=None, clock=time.monotonic):
    """`ccs network join` : relie ce PC et attend l'accord. True si relié."""
    j = joiner or Joiner()
    end, told = clock() + wait_s, ""
    try:
        while True:
            st = j.step()
            if st["state"] == ON:
                out(f"Relié au réseau : {st['name']} ({st['ip']}).")
                return True
            if st["state"] in (ABSENT, STOPPED, FOREIGN):
                raise network.NetworkError(LABELS[st["state"]])
            if st["key"] and st["key"] != told:
                told = st["key"]
                out(f"Ouvre ce lien sur un appareil déjà connecté à CCS et vérifie le code "
                    f"{short_code(told)} :\n  {approve_url(told)}")
                _print_qr(approve_url(told), out)
            if clock() >= end:
                return False
            sleep(2)
    finally:
        j.stop()


def _print_qr(text, out):
    if shutil.get_terminal_size().columns < 60:
        return
    try:
        import io
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(text)
        buf = io.StringIO()
        qr.print_ascii(out=buf, invert=True)
        out(buf.getvalue())
    except Exception:  # noqa: BLE001 — python3-qrcode absent : le lien suffit
        pass
