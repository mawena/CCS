"""Comptes du VPS sur un nouveau PC, sans SSH ni clé à coller.

Le serveur du réseau maillé (le VPS) garde les comptes. Le service CCS de chaque PC relié vient les
chercher : il envoie ce qu'il a, reçoit ce qui est plus récent (mêmes règles que `account_sync`),
et recommence dès qu'une connexion change d'un côté ou de l'autre.

- L'échange passe seulement par le réseau maillé (chiffré par WireGuard) : le serveur n'écoute que
  sur son adresse 100.64.x, le PC part de la sienne.
- Le serveur reconnaît l'appareil par `tailscale whois`, jamais par ce qu'il déclare. Un PC accepté
  depuis CCS (`network.register`) reçoit les comptes ; tout autre appareil doit être autorisé une
  fois (page Réseau, ou `ccs network accounts <nom> on`).
- Un secret créé par le PC à son premier contact évite qu'un autre utilisateur de ce PC demande les
  comptes à sa place.
- Seuls les fichiers de connexion prévus voyagent : ni l'un ni l'autre ne peut faire écrire ailleurs.
- La demande porte aussi la charge du PC (`mesh_load`), affichée page Réseau et par Jarvis, et de quoi
  le piloter depuis le VPS (`mesh_pilot`). La réponse ajoute le serveur CCS au PC (`mesh_server`).
"""

import contextlib
import fcntl
import hashlib
import http.client
import http.server
import json
import logging
import os
import re
import secrets
import subprocess
import threading
import time

from . import account_sync, chat_options, core, mesh_join, mesh_load, mesh_pilot, mesh_server, network, settings

log = logging.getLogger("ccs.comptes")

PORT = 8791
SERVER_NODE = "srv-mawena-cloud"       # nom du VPS dans le réseau maillé
# Nom prévu pour le VPS : reconnu dès la 3.6.0, à donner quand tous les PC l'auront installée.
SERVER_NODES = (SERVER_NODE, "mawena-srv-cloud-1")
MAX_BODY = 8 * 1024 * 1024
TIMEOUT_S = 30
AGAIN_S = 2 * 60                       # un autre secret qui ne revient plus n'attend plus d'accord
FULL_EVERY_S = 3 * 60                  # échange complet même sans changement signalé
APPROVED, PENDING, REFUSED = "approved", "pending", "refused"
KEY_FILE_RE = re.compile(r"^\.config/[A-Za-z0-9][A-Za-z0-9._-]*/cle$")


class AccountsError(Exception):
    pass


# ------------------------------------------------------------------ communs

def wanted(s=None):
    """Réglage « Recevoir mes comptes sur ce PC » (actif par défaut)."""
    cfg = (s if s is not None else settings.load_settings()).get("network")
    return not isinstance(cfg, dict) or cfg.get("accounts", True) is not False


def set_wanted(value):
    s = settings.load_settings()
    cfg = s.get("network")
    s["network"] = cfg = cfg if isinstance(cfg, dict) else {}
    cfg["accounts"] = bool(value)
    settings.save_settings(s)


def signature():
    """Empreinte des connexions de cette machine : change quand un compte, un jeton ou une clé
    change, pas quand CCS écrit autre chose dans son dossier."""
    from pathlib import Path
    store = core.paths().store
    files = [account_sync.live_path(), store / ".supprimes.json"]
    try:
        for d in sorted(store.iterdir()):
            if d.is_dir() and not d.name.startswith("."):
                files += [d / "account.json", d / "oauth.json"]
    except OSError:
        pass
    files += [Path.home() / rel for rel in account_sync.shared_files()]
    h = hashlib.sha256()
    for p in files:
        try:
            st = p.stat()
            h.update(f"{p}|{st.st_mtime_ns}|{st.st_size}\n".encode())
        except OSError:
            h.update(f"{p}|-\n".encode())
    return h.hexdigest()


def _allowed(rel, files):
    return isinstance(rel, str) and (rel in files or bool(KEY_FILE_RE.match(rel)))


def _only(items, files):
    return {rel: f for rel, f in (items or {}).items() if _allowed(rel, files)}


# ------------------------------------------------------------------ registre du serveur

def registry_path():
    return core.ccs_dir("config") / "comptes-pc.json"


@contextlib.contextmanager
def _registry():
    """Registre {clé de machine: {name, state, secret, asked_at, synced_at, again}}, modifié sous
    verrou (le pont et le service l'écrivent tous les deux)."""
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = core.load_json(path)
        before = json.dumps(data, sort_keys=True)
        yield data
        if json.dumps(data, sort_keys=True) != before:
            core.atomic_write_json(path, data)
            os.chmod(path, 0o600)


def set_state(mkey, name, state):
    """Accord (ou refus) pour un appareil. L'accord oublie l'ancien secret : le PC en repose un."""
    if not mkey:
        return
    with _registry() as reg:
        e = reg.setdefault(mkey, {})
        e.update(name=name, state=state)
        e.pop("again", None)
        if state == APPROVED:
            e.pop("secret", None)
        else:
            _revoke_server(e, name)


def _revoke_server(entry, name):
    try:
        mesh_server.revoke(entry)
    except mesh_server.ServerError as e:
        log.warning("accès à CCS de %s non révoqué : %s", name, e)


def forget(mkey):
    with _registry() as reg:
        e = reg.pop(mkey, None)
        if e:
            _revoke_server(e, e.get("name"))


def states(nodes, now=time.time):
    """{nom de l'appareil: {state, synced_at}} pour les appareils qui ont demandé les comptes."""
    reg = core.load_json(registry_path())
    out = {}
    for n in nodes:
        e = reg.get(n.get("mkey") or "")
        if isinstance(e, dict) and e.get("asked_at"):
            out[n["name"]] = {"state": PENDING if now() - (e.get("again") or 0) < AGAIN_S else e.get("state", PENDING),
                              "synced_at": e.get("synced_at")}
    return out


def whois(ip, port, run=None):
    """(clé de machine, nom) de l'appareil du réseau maillé qui se connecte, ou None."""
    try:
        r = network._run(["tailscale", "whois", "--json", f"{ip}:{port}"], run=run)
        node = json.loads(r.stdout or "{}").get("Node") or {}
    except (network.NetworkError, ValueError, AttributeError):
        return None
    if not node.get("Machine"):
        return None
    return node["Machine"], network._short(node.get("Name")) or "appareil"


def _digest(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def admit(mkey, name, secret, now=time.time):
    """État de l'appareil : (approved | pending | refused, première demande ?). Le premier secret
    présenté est retenu ; un autre secret redemande l'accord sans couper le PC déjà connu."""
    if not isinstance(secret, str) or not 32 <= len(secret) <= 200:
        raise AccountsError("secret manquant")
    d = _digest(secret)
    with _registry() as reg:
        e = reg.setdefault(mkey, {"state": PENDING})
        first = not e.get("asked_at")
        e["name"] = name
        e.setdefault("asked_at", now())
        if not e.get("secret"):
            e["secret"] = d
        if not secrets.compare_digest(e["secret"], d):
            new = not e.get("again")
            e["again"] = now()
            return PENDING, new
        return e.get("state", PENDING), first and e.get("state", PENDING) == PENDING


def exchange(view, name, sync=None):
    """Fusionne ce que le PC a envoyé avec les connexions du serveur ; renvoie ce que le PC doit
    écrire (None s'il est à jour)."""
    files = account_sync.shared_files()
    if not isinstance(view, dict) or not all(isinstance(view.get(k) or {}, dict) for k in "pslf"):
        raise AccountsError("contenu invalide")
    view = {**view, "f": _only(view.get("f"), files)}
    # un PC accepté est connecté même si Claude Code n'y a encore jamais servi
    view["l"] = {**(view.get("l") or {}), "cfg": True}
    box = {}
    pc = name if name != "ici" else "ici (pc)"

    def remote(action, data=None, timeout=30):
        out = view
        if action != "lire":
            box["todo"] = todo = json.loads(data)
            out = [*(todo.get("p") or {}), *("~" + f for f in todo.get("f") or {})]
            if todo.get("c"):
                out.append("+" + str(todo["c"].get("name")))
        return subprocess.CompletedProcess([], 0, json.dumps(out), "")

    res = (sync or account_sync.sync)(
        runners_fn=lambda _only: ({"ici": account_sync._local_runner, pc: remote}, []), save_board=False)
    if "ici" not in res["machines"]:
        raise AccountsError("connexions du serveur illisibles")
    account_sync._log(res, False)
    return box.get("todo")


def answer(body, peer, now=time.time, on_ask=None, sync=None):
    """Réponse à une demande de `peer` (clé de machine, nom)."""
    mkey, name = peer
    state, asked = admit(mkey, name, body.get("secret"), now)
    if asked and on_ask:
        on_ask(name)
    if state != APPROVED:
        return {"state": state}
    if body.get("root") is True:           # ce PC demande le mot de passe root : montré par le pont
        from . import root_keeper
        try:
            root_keeper.request("ring", machine=name)
        except (OSError, ValueError) as e:
            log.warning("demande root de %s non montrée : %s", name, e)
        return {"state": state}
    mesh_load.record(name, body.get("load"), now)
    out = {"state": state, "files": account_sync.shared_files(),
           "rights": chat_options.default_rights(settings.load_settings())}
    if "pilot" in body:                    # absent : CCS d'avant la 2.36.0
        try:
            out["pilot_key"] = mesh_pilot.receive(name, body["pilot"])
        except Exception as e:  # noqa: BLE001 — les comptes passent avant tout
            log.warning("pilotage de %s impossible à régler : %s", name, e)
    if "server" in body:                   # absent : PC déjà relié à un serveur, ou CCS d'avant la 2.41.0
        try:
            with _registry() as reg:
                given = mesh_server.grant(reg[mkey], name, body["server"])
            if given:
                out["server"] = given
        except (mesh_server.ServerError, KeyError) as e:
            log.warning("serveur CCS non donné à %s : %s", name, e)
    if "view" in body:
        out["todo"] = exchange(body["view"], name, sync)
        with _registry() as reg:
            if mkey in reg:
                reg[mkey]["synced_at"] = now()
    out["sig"] = signature()
    return out


class _Handler(http.server.BaseHTTPRequestHandler):
    timeout = TIMEOUT_S
    server_version, sys_version = "CCS", ""

    def do_POST(self):
        size = self.headers.get("Content-Length") or ""
        if self.path != "/comptes" or not size.isdigit() or int(size) > MAX_BODY:
            return self._send(400, {"error": "demande invalide"})
        peer = self.server.who(*self.client_address[:2])
        if peer is None or self.client_address[0] == self.server.server_address[0]:
            return self._send(403, {"error": "appareil inconnu"})
        try:
            body = json.loads(self.rfile.read(int(size)))
            if not isinstance(body, dict):
                raise ValueError("objet attendu")
            out = answer(body, peer, on_ask=self.server.on_ask)
        except (ValueError, AccountsError) as e:
            return self._send(400, {"error": str(e)[:200]})
        except Exception:   # jamais le détail au client ; les jetons ne sont pas journalisés
            log.exception("comptes demandés par %s : échec", peer[1])
            return self._send(500, {"error": "échec côté serveur"})
        self._send(200, out)

    def _send(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True

    def log_message(self, *_a):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, ip, port=PORT, on_ask=None, who=whois):
        self.who, self.on_ask = who, on_ask
        super().__init__((ip, port), _Handler)


# ------------------------------------------------------------------ côté PC

def _cache():
    return core.ccs_dir("cache") / "comptes-vps.json"


def last():
    """Dernier état connu de ce PC : {state, at, names, error}."""
    return core.load_json(_cache())


def text(st=None):
    """Ligne d'état affichée par l'application de bureau et `ccs network accounts`."""
    st = last() if st is None else st
    if not wanted():
        return "Coupé : ce PC garde ses propres comptes"
    state = st.get("state")
    if st.get("error"):
        return st["error"]
    if state == PENDING:
        return "En attente de ton accord (CCS web, page Réseau)"
    if state == REFUSED:
        return "Refusé depuis la page Réseau de CCS"
    if state == APPROVED and st.get("at"):
        names = ", ".join(st.get("names") or [])
        return time.strftime("À jour à %H:%M", time.localtime(st["at"])) + (f" : {names}" if names else "")
    return "Dès que ce PC sera relié au réseau"


def follow_rights(value):
    """Droits des nouveaux chats réglés sur le VPS : repris une fois par changement, un choix fait
    ensuite sur ce PC est gardé. True si le réglage a changé ici."""
    if value not in chat_options.RIGHT_VALUES:
        return False
    s = settings.load_settings()
    cfg = s["network"] if isinstance(s.get("network"), dict) else {}
    seen = cfg.get("rights")                   # dernière valeur reçue
    if value == seen or (seen is None and value == "manual"):
        return False
    s["network"] = {**cfg, "rights": value}
    changed = s["chat"]["rights"] != value
    s["chat"]["rights"] = value
    settings.save_settings(s)
    return changed


def _secret():
    path = core.ccs_dir("config") / "comptes-vps.secret"
    from . import root_vault
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # sous verrou : au premier démarrage, le service et l'application le demandent en même temps
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = root_vault._read_private(path)
        if raw and len(raw) >= 32:
            return raw.decode()
        value = secrets.token_urlsafe(32)
        root_vault._write_private(path, value.encode())
        return value


class Client:
    """Va chercher les comptes sur le VPS. `step()` se rappelle toutes les 20 s."""

    def __init__(self, status=network.status, link=mesh_join.read, runner=None, port=PORT,
                 clock=time.monotonic):
        self._status, self._link, self._port, self._clock = status, link, port, clock
        self._runner = runner or account_sync._local_runner
        self._theirs = self._mine = None
        self._full = None

    def _peer(self):
        """(adresse du VPS, la nôtre) si ce PC est relié à notre réseau et voit le VPS."""
        me = self._link()
        if me["state"] != mesh_join.ON or not me["ip"]:
            return None
        for d in self._status().get("peers") or []:
            if d["name"] in SERVER_NODES and d["online"]:
                ip = next((i for i in d["ips"] if ":" not in i), None)
                return (ip, me["ip"]) if ip else None
        return None

    def _post(self, peer, body):
        # partir de notre adresse du réseau maillé : si la liaison vient de tomber, rien ne sort
        c = http.client.HTTPConnection(peer[0], self._port, timeout=TIMEOUT_S, source_address=(peer[1], 0))
        try:
            c.request("POST", "/comptes", json.dumps(body), {"Content-Type": "application/json"})
            r = c.getresponse()
            data = json.loads(r.read(MAX_BODY + 1) or b"{}")
            if r.status != 200:
                raise AccountsError(f"Le VPS a répondu : {data.get('error', r.status)}")
            return data
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise AccountsError(f"VPS injoignable pour les comptes ({type(e).__name__})") from None
        finally:
            c.close()

    def _agent(self, action, data):
        r = self._runner(action, json.dumps(data))
        if r.returncode != 0:
            raise AccountsError("connexions de ce PC illisibles")
        return json.loads(r.stdout)

    def _note(self, state, **more):
        old = last()
        new = {"state": state, "at": old.get("at"), "names": old.get("names"), **more}
        if new != old:
            core.atomic_write_json(_cache(), new)

    def step(self, force=False):
        """Un passage. Renvoie la liste de ce qui a été reçu, ou None s'il n'y avait rien à faire."""
        if mesh_pilot.system_account() or not (wanted() or mesh_pilot.wanted()):
            return None
        try:
            peer = self._peer()
        except network.NetworkError:
            peer = None
        if peer is None:
            return None
        try:
            return self._sync(peer, force)
        except AccountsError as e:
            self._note(last().get("state"), error=str(e))
            raise

    def _sync(self, peer, force):
        secret = _secret()
        ask = {"secret": secret, "load": mesh_load.read(), "pilot": mesh_pilot.offer()}
        held = mesh_server.offer()
        if held is not None:
            ask["server"] = held
        hello = self._post(peer, ask)
        if hello.get("state") != APPROVED:
            self._note(hello.get("state"))
            return None
        try:
            if hello.get("pilot_key") and mesh_pilot.authorize(hello["pilot_key"], peer[0]):
                log.info("ce PC peut être piloté depuis le VPS")
        except (OSError, ValueError) as e:
            log.warning("clé du VPS impossible à autoriser : %s", e)
        try:
            if held is not None and hello.get("server"):
                log.info("serveur CCS ajouté : %s", mesh_server.receive(hello["server"]))
        except (OSError, ValueError) as e:
            log.warning("serveur CCS impossible à ajouter : %s", e)
        try:
            if mesh_pilot.enable_keyboard():
                log.info("clavier et souris à distance activés")
        except OSError as e:
            log.warning("clavier à distance impossible à activer : %s", e)
        try:
            if mesh_pilot.enable_players():
                log.info("lecteurs de ce PC pilotables à distance")
        except OSError as e:
            log.warning("lecteurs impossibles à annoncer : %s", e)
        try:
            if follow_rights(hello.get("rights")):
                log.info("droits des nouveaux chats repris du VPS : %s", hello["rights"])
        except OSError as e:
            log.warning("droits des nouveaux chats non repris : %s", e)
        if not wanted():
            return None
        mine, now = signature(), self._clock()
        if not force and self._full is not None and now - self._full < FULL_EVERY_S \
                and hello.get("sig") == self._theirs and mine == self._mine:
            return None
        files = sorted({*account_sync.shared_files(), *(hello.get("files") or [])})
        view = self._agent("lire", {"f": [f for f in files if _allowed(f, account_sync.shared_files())]})
        r = self._post(peer, {"secret": secret, "view": view})
        if r.get("state") != APPROVED:
            self._note(r.get("state"))
            return None
        got, todo = [], r.get("todo")
        if todo:
            todo["f"] = _only(todo.get("f"), account_sync.shared_files())
            got = self._agent("ecrire", todo)
        self._theirs, self._mine, self._full = r.get("sig"), signature(), now
        names = sorted({*(view.get("p") or {}), *((todo or {}).get("p") or {})}
                       - {g[1:] for g in got if g.startswith("-")})
        self._note(APPROVED, at=time.time(), names=names)
        return got


def ring(client=None, installed=network.installed, is_server=network.is_server):
    """Prévient le VPS que ce PC demande le mot de passe root. False si rien n'est parti."""
    if os.environ.get("CCS_NO_ACCOUNT_SYNC") == "1" or mesh_pilot.system_account() \
            or not mesh_pilot.wanted() \
            or not installed() or is_server():
        return False
    client = client or Client()
    peer = client._peer()
    if peer is None:
        return False
    return client._post(peer, {"secret": _secret(), "root": True}).get("state") == APPROVED


# ------------------------------------------------------------------ service

class Service:
    """Dans le service CCS : écoute sur le VPS, va chercher les comptes sur un PC."""

    def __init__(self, on_ask=None, client=None, link=mesh_join.read, is_server=network.is_server,
                 server=Server, installed=network.installed):
        self.on_ask, self.client, self._link = on_ask, client or Client(), link
        self._is_server, self._make, self._installed = is_server, server, installed
        self.httpd = None
        self._told = ""

    def step(self):
        if os.environ.get("CCS_NO_ACCOUNT_SYNC") == "1" or not self._installed():
            return
        if self._is_server():
            self._listen()
            return
        try:
            got = self.client.step()
        except AccountsError as e:
            if str(e) != self._told:           # une fois par panne, pas toutes les 20 s
                self._told = str(e)
                log.warning("%s", e)
            return
        self._told = ""
        if got:
            log.info("comptes reçus du VPS : %s", ", ".join(got))

    def _listen(self):
        if self.httpd is not None:
            return
        me = self._link()
        # plusieurs utilisateurs sur le serveur : seul celui qui pilote le réseau sert ses comptes
        import getpass
        if me["state"] != mesh_join.ON or not me["ip"] or me["operator"] != getpass.getuser():
            return
        try:
            self.httpd = self._make(me["ip"], on_ask=self.on_ask)
        except OSError as e:
            log.debug("comptes : écoute impossible (%s)", e)
            return
        threading.Thread(target=self.httpd.serve_forever, name="ccs-comptes", daemon=True).start()
        log.info("comptes servis aux PC du réseau sur %s:%s", me["ip"], PORT)
