"""ccs-auth : le seul service du serveur qui tourne en root, et il ne fait que ceci.

Il vérifie une connexion (compte Ubuntu par PAM, groupe `ccs`, `root` refusé, code TOTP),
tient les sessions et les jetons, démarre le pont de l'utilisateur et remet à `ccs-web` un
ticket que seul ce pont sait vérifier. Il écoute sur `/run/ccs/auth.sock`, ouvert au seul groupe
`ccs-web`, et sur `/run/ccs/pc.sock`, qui ne sait que donner ou révoquer le jeton d'un PC accepté
dans le réseau maillé (`mesh_server`), à un super-administrateur reconnu par le noyau. Rien de
secret ne va au journal.
"""

import asyncio
import grp
import hashlib
import hmac
import logging
import os
import pwd
import secrets
import stat
import subprocess
import time

from .. import root_keeper
from . import pam_auth, paths, portier, rpc, totp
from .grants import GrantStore
from .ratelimit import Limiter
from .shares import ShareStore, ticket_message
from .tokens import TokenStore, session_hash

log = logging.getLogger("ccs.auth")

REFUSED = {"status": "refused", "message": "Identifiant, mot de passe ou code incorrect. Un code ne sert qu'une fois : essaie avec le suivant."}
PENDING_TTL = 600
PC_PREFIX = "Réseau maillé : "       # nom des jetons donnés d'office aux PC acceptés
WEB_GROUP = "ccs-web"


def _group_exists(name):
    try:
        grp.getgrnam(name)
        return True
    except KeyError:
        return False


def _chown(path, user):
    """Le fichier ou le dossier appartient à l'utilisateur ; un dossier au groupe ccs-web.
    Jamais à travers un lien symbolique (le dossier du pont appartient à l'utilisateur)."""
    pw = pwd.getpwnam(user)
    gid = -1
    if os.path.isdir(path) and not os.path.islink(path) and _group_exists(WEB_GROUP):
        gid = grp.getgrnam(WEB_GROUP).gr_gid
    os.chown(path, pw.pw_uid, gid, follow_symlinks=False)


def _ccs_members(group="ccs"):
    """Membres du groupe `ccs` (secondaires et principaux)."""
    try:
        g = grp.getgrnam(group)
    except KeyError:
        return []
    users = set(g.gr_mem)
    users.update(p.pw_name for p in pwd.getpwall() if p.pw_gid == g.gr_gid)
    return sorted(users)


def read_admins(path=None):
    """Comptes listés dans `/etc/ccs/admins` (un par ligne, `#` pour commenter)."""
    try:
        text = (path or paths.etc_dir() / "admins").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.split("#", 1)[0].strip() for line in text.splitlines()} - {""}


def bridge_unit(user, admins=None):
    """Service du pont : `ccs-bridge@` pour un administrateur, `ccs-bridge-isole@` sinon (ni
    processus, ni /tmp, ni dossiers des autres comptes visibles depuis le chat)."""
    user = paths.check_user(user)
    admin = user in (read_admins() if admins is None else admins)
    return f"ccs-bridge@{user}.service" if admin else f"ccs-bridge-isole@{user}.service"


def bridge_alive(user):
    """Vrai si le pont de `user` répond sur son socket. Un fichier socket resté après un arrêt
    du pont existe encore mais refuse la connexion : il faut alors relancer le service."""
    import socket
    sock = paths.bridge_socket(user)
    if not sock.exists():
        return False
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(2)
    try:
        s.connect(str(sock))
        return True
    except OSError:
        return False
    finally:
        s.close()


def start_bridge(user, timeout=20):
    """Démarre le pont de `user` par systemd (isolé s'il n'est pas administrateur) et attend
    son socket. Les deux services sont en conflit : démarrer l'un arrête l'autre."""
    unit = bridge_unit(user)
    try:
        done = subprocess.run(["systemctl", "start", unit],
                              check=False, timeout=timeout, capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("démarrage du pont %s impossible : %s", unit, exc)
        return
    if done.returncode:
        log.warning("démarrage du pont %s refusé : %s", unit, (done.stderr or "").strip()[:300])
    sock = paths.bridge_socket(user)
    deadline = time.monotonic() + 10
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.1)


class AuthService:
    def __init__(self, tokens, pam_check=pam_auth.authenticate, allowed=pam_auth.allowed,
                 spawn_bridge=start_bridge, clock=time.time, host="ccs.mawena.cloud",
                 refuse_delay=1.0, chown=_chown, limiter=None, portier_config=portier.load,
                 admins_file=None, list_users=None, shares=None, grants=None):
        self.tokens = tokens
        self.grants = grants if grants is not None else GrantStore(paths.grants_file())
        self.shares = shares if shares is not None else ShareStore(paths.shares_file(), clock=clock)
        self.pam_check = pam_check
        self.allowed = allowed
        self.spawn_bridge = spawn_bridge
        self.bridge_alive = bridge_alive
        self.clock = clock
        self.host = host
        self.refuse_delay = refuse_delay
        self.chown = chown
        self.limiter = limiter or Limiter()
        self.portier_config = portier_config
        self.admins_file = admins_file or (lambda: paths.etc_dir() / "admins")
        self.list_users = list_users or _ccs_members
        self.sleep = asyncio.sleep
        self._pending = {}          # jeton d'inscription → {user, secret, expires, pair}
        self._replay = totp.ReplayGuard()   # un code TOTP ne sert qu'une fois

    def handlers(self):
        def wrap(method):
            async def handler(_conn, params):
                return await method(params)
            return handler
        return {name: wrap(getattr(self, attr)) for name, attr in (
            ("login", "login"), ("enroll", "enroll"), ("pair", "pair"), ("check", "check"),
            ("check_app", "check_app"), ("logout", "logout"), ("app_token", "app_token"),
            ("tokens", "tokens_list"), ("revoke", "revoke"), ("portier", "portier"),
            ("users", "users"), ("as_user", "as_user"),
            ("grants_list", "grants_list"), ("grants_mine", "grants_mine"), ("grant_add", "grant_add"),
            ("grant_remove", "grant_remove"), ("grant_open", "grant_open"),
            ("share_create", "share_create"), ("share_list", "share_list"),
            ("share_revoke", "share_revoke"), ("share_open", "share_open"))}

    def pc_handlers(self):
        """Les seules méthodes de `/run/ccs/pc.sock`."""
        return {"pc_token": self.pc_token, "pc_revoke": self.pc_revoke}

    @staticmethod
    def identify(conn):
        """Compte à l'autre bout de la socket, donné par le noyau ; aucun s'il est illisible."""
        try:
            uid = root_keeper.peer_uid(conn._writer.get_extra_info("socket"))
            conn.peer["user"] = pwd.getpwuid(uid).pw_name
        except (OSError, KeyError, AttributeError):
            conn.peer["user"] = None

    def _pc_owner(self, conn):
        user = conn.peer.get("user")
        if not user or user not in self._admins() or not self.allowed(user):
            raise rpc.RpcError("refuse", "Réservé aux super-administrateurs.")
        return user

    def _revoke_pc(self, user, token_id):
        """Révoque un jeton donné ici, jamais celui d'un appareil appairé à la main."""
        return any(t["id"] == token_id and t["kind"] == "app" and t["name"].startswith(PC_PREFIX)
                   for t in self.tokens.list_tokens(user)) and self.tokens.revoke(user, token_id)

    async def pc_token(self, conn, params):
        """Jeton d'un PC accepté dans le réseau maillé ; `replace` : son jeton précédent, révoqué."""
        user, name = self._pc_owner(conn), self._str(params, "name")[:40] or "PC"
        self._revoke_pc(user, self._str(params, "replace"))
        log.info("jeton donné à un PC du réseau maillé : %s pour %s", name, user)
        return {"url": "https://" + self.host, "user": user, "token": self.tokens.new_app(user, PC_PREFIX + name)}

    async def pc_revoke(self, conn, params):
        return {"revoked": self._revoke_pc(self._pc_owner(conn), self._str(params, "token_id"))}

    # ---- outils ----------------------------------------------------------------------

    @staticmethod
    def _str(params, key):
        v = params.get(key)
        return v if isinstance(v, str) else ""

    def _keys(self, user, ip):
        return ("u:" + user, "ip:" + ip)

    def _blocked(self, user, ip):
        now = self.clock()
        wait = max(self.limiter.retry_after(k, now) for k in self._keys(user, ip))
        return {"status": "blocked", "retry_after": wait} if wait else None

    async def _refuse(self, user, ip, started, reason, count=True):
        if count:
            now = self.clock()
            for k in self._keys(user, ip):
                self.limiter.failure(k, now)
        log.warning("connexion refusée : %r depuis %s (%s)", user[:40], ip, reason)
        remaining = self.refuse_delay - (asyncio.get_running_loop().time() - started)
        if remaining > 0:
            await self.sleep(remaining)
        return dict(REFUSED)

    def _canonical_key(self, user):
        p = paths.canonical_key(user)
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(p.parent, 0o700)
        try:
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                key = f.read(64)
            if len(key) == 32:
                return key
        except FileNotFoundError:
            pass
        key = secrets.token_bytes(32)
        tmp = p.with_name(f".{p.name}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        os.replace(tmp, p)
        return key

    def _ensure_key(self, user):
        """Copie de la clé dans le dossier du pont (à l'utilisateur, groupe ccs-web, 2750).
        L'utilisateur peut y poser n'importe quoi : la copie n'est lue que sans suivre de lien,
        et réécrite en supprimant l'entrée puis en créant un fichier neuf (O_EXCL)."""
        key = self._canonical_key(user)
        d = paths.bridge_dir(user)
        d.parent.mkdir(parents=True, exist_ok=True)          # /run/ccs/bridge : à root
        if d.is_symlink():
            d.unlink()
        d.mkdir(exist_ok=True)
        os.chmod(d, 0o2750)
        self.chown(d, user)
        key_path = paths.bridge_key(user)
        try:
            fd = os.open(key_path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as f:
                st = os.fstat(f.fileno())
                current = f.read(64)
            if current == key and stat.S_ISREG(st.st_mode) and st.st_nlink == 1 \
                    and stat.S_IMODE(st.st_mode) == 0o600:
                return key
        except OSError:
            pass
        try:
            os.unlink(key_path)                               # l'entrée seule, jamais sa cible
        except FileNotFoundError:
            pass
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        self.chown(key_path, user)
        return key

    async def _ticket(self, user, token):
        key = self._ensure_key(user)
        if not await asyncio.to_thread(self.bridge_alive, user):
            await asyncio.to_thread(self.spawn_bridge, user)
        return hmac.new(key, session_hash(token).encode(), hashlib.sha256).hexdigest()

    async def _open(self, user, ip, remember=False, pair=None):
        for k in self._keys(user, ip):
            self.limiter.success(k)
        if pair is not None:
            token = self.tokens.new_app(user, pair[:60] or "appareil")
            log.info("appareil appairé : %s depuis %s", user, ip)
            return {"status": "ok", "user": user, "token": token,
                    "ticket": await self._ticket(user, token)}
        session = self.tokens.new_session(user)
        out = {"status": "ok", "user": user, "session": session,
               "ticket": await self._ticket(user, session)}
        if remember:
            out["device"] = self.tokens.new_device(user)
        log.info("connexion : %s depuis %s", user, ip)
        return out

    # ---- connexion -------------------------------------------------------------------

    async def _authenticate(self, params, pair=None):
        started = asyncio.get_running_loop().time()
        user, password = self._str(params, "user"), self._str(params, "password")
        code, device, ip = self._str(params, "code"), self._str(params, "device"), self._str(params, "ip")
        blocked = self._blocked(user, ip)
        if blocked:
            log.warning("connexion bloquée : %r depuis %s", user[:40], ip)
            return blocked
        # PAM est appelé même pour un compte refusé : même durée, aucun indice sur le motif
        pam_ok = bool(user and password) and await asyncio.to_thread(self.pam_check, user, password)
        ok = pam_ok and self.allowed(user)
        if not ok:
            return await self._refuse(user, ip, started, "compte ou mot de passe")
        secret = totp.load(user)
        if secret is None:
            pending = secrets.token_urlsafe(24)
            secret = totp.new_secret()
            now = self.clock()
            for k in [k for k, e in self._pending.items() if e["expires"] < now]:
                del self._pending[k]
            self._pending[pending] = {"user": user, "secret": secret, "pair": pair,
                                      "remember": bool(params.get("remember")),
                                      "expires": self.clock() + PENDING_TTL}
            log.info("inscription du code commencée : %s", user)
            return {"status": "enroll", "pending": pending, "secret": secret,
                    "qr_svg": totp.qr_svg(totp.uri(user, secret, self.host))}
        if pair is None and device and self.tokens.check_device(device, user):
            return await self._open(user, ip, remember=False)
        if not code:
            return {"status": "code"}
        if not self._replay.verify(user, secret, code, self.clock()):
            return await self._refuse(user, ip, started, "code")
        return await self._open(user, ip, remember=bool(params.get("remember")), pair=pair)

    async def login(self, params):
        return await self._authenticate(params)

    async def pair(self, params):
        return await self._authenticate(params, pair=self._str(params, "name") or "appareil")

    async def enroll(self, params):
        started = asyncio.get_running_loop().time()
        ip = self._str(params, "ip")
        entry = self._pending.get(self._str(params, "pending"))
        if entry is None or entry["expires"] < self.clock():
            self._pending.pop(self._str(params, "pending"), None)
            return await self._refuse("", ip, started, "inscription expirée", count=False)
        user = entry["user"]
        blocked = self._blocked(user, ip)
        if blocked:
            return blocked
        if not self._replay.verify(user, entry["secret"], self._str(params, "code"), self.clock()):
            return await self._refuse(user, ip, started, "premier code")
        totp.save(user, entry["secret"])
        del self._pending[self._str(params, "pending")]
        log.info("code enregistré : %s", user)
        remember = bool(params.get("remember")) or entry["remember"]
        return await self._open(user, ip, remember=remember, pair=entry["pair"])

    # ---- sessions et jetons ----------------------------------------------------------

    def _portier_user(self, params):
        """Utilisateur annoncé par Portier (via `ccs-web`) : revérifié ici, d'après la
        configuration lue à chaque appel, pour que `ccs-web` ne puisse pas s'en passer."""
        user = self._str(params, "portier")
        if not (portier.allows(self.portier_config(), user) and self.allowed(user)):
            log.warning("mode Portier refusé : %r", user[:40])
            raise rpc.RpcError("refuse", "Mode Portier refusé.")
        return user

    def _session_user(self, params):
        if self._str(params, "app"):
            user = self.tokens.check_app(self._str(params, "app"))
            if user is None:
                raise rpc.RpcError("refuse", "Jeton inconnu ou révoqué.")
            return user
        if self._str(params, "portier"):
            return self._portier_user(params)
        user = self.tokens.check_session(self._str(params, "session"))
        if user is None:
            raise rpc.RpcError("refuse", "Session expirée.")
        return user

    async def check(self, params):
        user = self._session_user(params)
        return {"user": user, "ticket": await self._ticket(user, self._str(params, "session"))}

    async def check_app(self, params):
        token = self._str(params, "token")
        user = self.tokens.check_app(token)
        if user is None:
            raise rpc.RpcError("refuse", "Jeton inconnu ou révoqué.")
        return {"user": user, "ticket": await self._ticket(user, token)}

    async def portier(self, params):
        """Ticket du pont pour un utilisateur vérifié par Portier : jeton éphémère, propre à une
        connexion, jamais enregistré (rien à révoquer : Portier tient la session)."""
        user = self._portier_user(params)
        token = "portier:" + secrets.token_urlsafe(24)
        return {"user": user, "token": token, "ticket": await self._ticket(user, token)}

    # ---- super-administrateurs -------------------------------------------------------

    def _admins(self):
        """Comptes listés dans `/etc/ccs/admins` (un par ligne, `#` pour commenter), lu à chaque
        appel : retirer une ligne retire le droit aussitôt."""
        return read_admins(self.admins_file())

    def _admin_user(self, params):
        user = self._session_user(params)
        if user not in self._admins() or not self.allowed(user):
            raise rpc.RpcError("refuse", "Réservé aux super-administrateurs.")
        return user

    async def users(self, params):
        """Pour un super-administrateur : les comptes CCS qu'il peut consulter ; sinon `admin` faux."""
        try:
            self._admin_user(params)
        except rpc.RpcError:
            self._session_user(params)           # session invalide : erreur ; simple compte : rien
            return {"admin": False, "users": []}
        return {"admin": True, "users": sorted(u for u in self.list_users() if self.allowed(u))}

    async def as_user(self, params):
        """Ticket du pont d'un autre compte CCS, pour un super-administrateur seulement : jeton
        éphémère propre à cette connexion, jamais enregistré. Journalisé."""
        admin = self._admin_user(params)
        target = self._str(params, "target")
        if not self.allowed(target):
            raise rpc.RpcError("refuse", "Compte inconnu ou hors du groupe ccs.")
        log.warning("super-admin : %s consulte la session de %s", admin, target)
        token = f"admin:{admin}:" + secrets.token_urlsafe(24)
        return {"user": target, "admin": admin, "token": token, "ticket": await self._ticket(target, token)}

    # ---- machines privées partagées ---------------------------------------------------

    def _live_grants(self, grants):
        """Un partage ne vaut que tant que son propriétaire est super-administrateur et que le
        compte destinataire existe."""
        admins = self._admins()
        return [g for g in grants if g["owner"] in admins and self.allowed(g["owner"]) and self.allowed(g["user"])]

    async def grants_list(self, params):
        """Super-administrateur : tous les partages et les comptes auxquels on peut en donner."""
        admin = self._admin_user(params)
        users = sorted(u for u in self.list_users() if self.allowed(u) and u != admin)
        return {"grants": self._live_grants(self.grants.all()), "users": users}

    async def grants_mine(self, params):
        """Machines privées d'autres comptes ouvertes à celui-ci."""
        user = self._session_user(params)
        return {"machines": [{"id": g["machine"], "name": g["name"], "owner": g["owner"]}
                             for g in self._live_grants(self.grants.for_user(user))]}

    async def grant_add(self, params):
        admin = self._admin_user(params)
        machine, user = self._str(params, "machine"), self._str(params, "user")
        if not machine or len(machine) > 80 or not user or user == admin or not self.allowed(user):
            raise rpc.RpcError("invalide", "Machine ou compte invalide.")
        self.grants.add(admin, machine, self._str(params, "name")[:80], user)
        log.warning("super-admin : %s partage la machine %s avec %s", admin, machine, user)
        return {}

    async def grant_remove(self, params):
        admin = self._admin_user(params)
        removed = self.grants.remove(admin, self._str(params, "machine"), self._str(params, "user"))
        if removed:
            log.warning("super-admin : %s retire le partage de %s à %s", admin, self._str(params, "machine"),
                        self._str(params, "user"))
        return {"removed": removed}

    async def grant_open(self, params):
        """Ticket du pont du propriétaire pour atteindre la machine partagée (jeton éphémère propre
        à cette connexion, jamais enregistré). Le relais web n'y laisse passer que la machine."""
        user = self._session_user(params)
        machine = self._str(params, "machine")
        g = next((g for g in self._live_grants(self.grants.for_user(user)) if g["machine"] == machine), None)
        if g is None:
            raise rpc.RpcError("refuse", "Machine non partagée avec ce compte.")
        log.warning("machine partagée : %s ouvre %s de %s", user, machine, g["owner"])
        token = f"shared:{user}:" + secrets.token_urlsafe(24)
        return {"user": g["owner"], "token": token, "ticket": await self._ticket(g["owner"], token)}

    async def logout(self, params):
        self.tokens.end_session(self._str(params, "session"))
        return {}

    async def app_token(self, params):
        if self._str(params, "app"):
            raise rpc.RpcError("refuse", "Un jeton d'appareil ne crée pas d'autre jeton.")
        user = self._session_user(params)
        return {"token": self.tokens.new_app(user, self._str(params, "name")[:60] or "appareil")}

    async def tokens_list(self, params):
        return {"tokens": self.tokens.list_tokens(self._session_user(params))}

    async def revoke(self, params):
        user = self._session_user(params)
        return {"revoked": self.tokens.revoke(user, self._str(params, "token_id"))}

    # ---- liens de partage en lecture seule (phase 78) ---------------------------------

    async def share_create(self, params):
        """Nouveau lien pour une conversation du compte. `ccs-web` a d'abord fait vérifier le
        chemin par le pont du compte ; le rendu le revérifie de toute façon sous ce compte."""
        user = self._session_user(params)
        conversation, hours = self._str(params, "conversation"), params.get("hours")
        if not conversation or not self.shares.valid_hours(hours):
            raise rpc.RpcError("invalide", "Durée de 1 à 720 heures et conversation attendues.")
        try:
            entry = self.shares.create(user, conversation, hours, self._str(params, "title"))
        except OverflowError:
            raise rpc.RpcError("invalide", "Trop de liens de partage actifs : révoque-en.") from None
        log.info("partage créé par %s (%d h)", user, hours)
        return {"token": entry["token"], "expires": entry["expires"]}

    async def share_list(self, params):
        user = self._session_user(params)
        keep = ("token", "conversation", "title", "created", "expires")
        return {"shares": [{k: e.get(k) for k in keep} for e in self.shares.list(user)]}

    async def share_revoke(self, params):
        user = self._session_user(params)
        return {"revoked": self.shares.revoke(user, self._str(params, "token"))}

    async def share_open(self, params):
        """Pour la page publique : partage valide → ticket du pont restreint à cette
        conversation et à cette échéance. Sinon « introuvable », sans plus de détail."""
        entry = self.shares.lookup(self._str(params, "token"))
        if entry is None or not self.allowed(entry["user"]):
            raise rpc.RpcError("introuvable", "Partage introuvable.")
        user = entry["user"]
        key = self._ensure_key(user)
        if not await asyncio.to_thread(self.bridge_alive, user):
            await asyncio.to_thread(self.spawn_bridge, user)
        msg = ticket_message(entry["hash"], entry["conversation"], entry["expires"])
        return {"user": user, "hash": entry["hash"], "conversation": entry["conversation"],
                "expires": int(entry["expires"]),
                "ticket": hmac.new(key, msg, hashlib.sha256).hexdigest()}


async def serve():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    svc = AuthService(TokenStore(paths.sessions_file()))
    server = rpc.RpcServer(svc.handlers())
    group = WEB_GROUP if _group_exists(WEB_GROUP) else None
    await server.start_unix(paths.auth_socket(), 0o660, group)
    pc = rpc.RpcServer(svc.pc_handlers(), on_connect=svc.identify)
    await pc.start_unix(paths.pc_socket(), 0o666)
    log.info("ccs-auth prêt sur %s", paths.auth_socket())
    await asyncio.Event().wait()
