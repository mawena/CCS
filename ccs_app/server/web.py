"""ccs-web : le seul service du serveur joignable depuis Internet (derrière nginx), sans droits.

Il sert la version web, transmet les connexions à `ccs-auth` et relaie chaque WebSocket vers le
pont de l'utilisateur connecté, en présentant le ticket que `ccs-auth` a remis. Il ne garde
aucun secret : session et appareil sont des cookies `HttpOnly`, `Secure`, `SameSite=Strict`.
"""

import asyncio
import base64
import hashlib
import json
import logging
import re
from pathlib import Path

from aiohttp import WSMsgType, web

from .. import __version__
from . import paths, portier, protocol, rpc, share_page
from .tokens import DEVICE_AGE, MAX_AGE, session_hash

log = logging.getLogger("ccs.web")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
SW_CACHE_LINE = re.compile(r'^const CACHE = "[^"]*";', re.M)
_sw_cache: dict[str, str] = {}


def web_fingerprint(root: Path = WEB_DIR) -> str:
    """Empreinte courte du contenu des fichiers web (chemins et octets).

    Elle nomme le cache du service worker : toute mise à jour de l'interface change le
    nom, le navigateur jette l'ancien cache et recharge tout, sans numéro à monter à la main.
    """
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(f.relative_to(root).as_posix().encode() + b"\0")
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


def service_worker_source(root: Path = WEB_DIR) -> str:
    """sw.js avec `CACHE` remplacé par `ccs-<empreinte>` (calculé une fois par démarrage)."""
    key = str(root)
    if key not in _sw_cache:
        src = (root / "sw.js").read_text(encoding="utf-8")
        _sw_cache[key] = SW_CACHE_LINE.sub(f'const CACHE = "ccs-{web_fingerprint(root)}";', src, count=1)
    return _sw_cache[key]
DEFAULT_CONFIG = {"listen": "127.0.0.1:8420", "origin": "https://ccs.mawena.cloud"}
# img-src et media-src https : images et lecteurs du chat riche ; blob: pour les fichiers locaux
# lus par l'explorateur (docs/chat-riche.md) ; frame-src blob: pour les PDF de la visionneuse.
CSP = ("default-src 'self'; img-src 'self' data: blob: https:; media-src 'self' blob: https:; frame-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
# page publique d'un lien de partage : ni script, ni image, ni connexion, ni cadre
SHARE_CSP = ("default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; "
             "base-uri 'none'; form-action 'none'")
SHARE_PREFIX = "/partage/"
SHARE_TOKEN = re.compile(r"[A-Za-z0-9_-]{20,100}")
SHARE_METHODS = ("share.create", "share.list", "share.revoke")
SESSION, DEVICE = "ccs_session", "ccs_device"
RECHECK_S = 300          # une session expirée ou révoquée ferme ses WebSocket au plus tard après ce délai
CLOSED_BY_AUTH = 4001
BRIDGE_LOST = 1012       # connexion au pont perdue : le navigateur se reconnecte
MACHINE_DOWN = 4010      # `?machine=` : l'autre machine est injoignable (raison en clair)
JARVIS_DOWN = 4011       # /api/jarvis/oreille : Jarvis est injoignable ou le lien est rompu
JARVIS_FIRST_S = 10      # délai pour le premier message de l'oreille (`hello` ou `pair`)
# oreille → cerveau : JSON court ou trame de son (0x01 + phrase u32 + 16 000 échantillons i16)
JARVIS_MAX_IN = 64 * 1024


def _reason(text):
    """Raison de fermeture d'un WebSocket : 123 octets au plus, sans couper un caractère."""
    return str(text).encode("utf-8")[:120].decode("utf-8", "ignore").encode("utf-8")


def load_config(path=None):
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(path or paths.web_config(), encoding="utf-8") as f:
            data = json.load(f)
        for k in cfg:
            if isinstance(data.get(k), str) and data[k].strip():
                cfg[k] = data[k].strip().rstrip("/")
    except (OSError, ValueError, AttributeError):
        pass
    return cfg


def client_ip(remote, headers):
    """Adresse du client : celle que nginx transmet, seulement si la connexion vient de lui."""
    if remote in ("127.0.0.1", "::1"):
        fwd = headers.get("X-Forwarded-For", "")
        last = fwd.split(",")[-1].strip() if fwd else ""
        if last:
            return last
    return remote or "?"


class AuthClient:
    """Client de `ccs-auth` (reconnexion à la demande)."""

    def __init__(self, path=None):
        self.path = path or paths.auth_socket()
        self._client = None
        self._lock = asyncio.Lock()

    async def call(self, method, /, **params):
        async with self._lock:
            if self._client is None or not self._client.connected:
                self._client = rpc.RpcClient()
                await self._client.connect_unix(self.path)
        return await self._client.call(method, **params)


class BridgeConnector:
    async def connect(self, user, ticket, shash, client_protocol=0):
        """`client_protocol` : version du protocole déclarée par le client (`?protocol=`)."""
        c = rpc.RpcClient()
        await c.connect_unix(paths.bridge_socket(user))
        params = {"ticket": ticket, "session_hash": shash}
        if client_protocol:
            params["protocol"] = client_protocol
        await c.call("hello", **params)
        return c

    async def connect_share(self, opened):
        """Connexion restreinte d'une page de partage : `opened` vient de `share_open`."""
        c = rpc.RpcClient()
        await c.connect_unix(paths.bridge_socket(opened["user"]))
        await c.call("hello", ticket=opened["ticket"],
                     share={"hash": opened["hash"], "conversation": opened["conversation"],
                            "expires": opened["expires"]})
        return c


def make_app(auth, bridges, config):
    allowed = {config["origin"], f"http://{config['listen']}"}
    app = web.Application(client_max_size=rpc.MAX_LINE)
    open_ws = {}             # jeton (session ou application) → {WebSocket: signal d'arrêt}
    portier_cfg = config.get("portier") or portier.DISABLED

    async def close_all(token):
        for stop in list(open_ws.pop(token, {}).values()):
            stop.set()

    def forget_ws(token, ws):
        conns = open_ws.get(token)
        if conns is not None:
            conns.pop(ws, None)
            if not conns:
                del open_ws[token]

    async def add_headers(request, response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith(SHARE_PREFIX):
            response.headers["Content-Security-Policy"] = SHARE_CSP
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            response.headers["Cache-Control"] = "no-store"
            return
        response.headers["Content-Security-Policy"] = CSP
        if isinstance(response, web.FileResponse):
            # fichiers de l'interface : revalidés à chaque chargement (ETag, Last-Modified → 304)
            response.headers.setdefault("Cache-Control", "no-cache")
        else:
            response.headers.setdefault("Cache-Control", "no-store")
    app.on_response_prepare.append(add_headers)

    def ip(request):
        return client_ip(request.remote, request.headers)

    def portier_user(request):
        """Nom vérifié par Portier (en-tête de nginx), seulement en mode Portier et depuis nginx."""
        return portier.trusted_user(portier_cfg, request.remote, request.headers)

    def origin_ok(request):
        origin = request.headers.get("Origin")
        return origin is None or origin in allowed

    async def body(request):
        try:
            data = await request.json()
        except (ValueError, UnicodeDecodeError):
            raise web.HTTPBadRequest(text="JSON attendu") from None
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(text="objet JSON attendu")
        return data

    def set_cookie(resp, name, value, max_age):
        resp.set_cookie(name, value, max_age=max_age, path="/", secure=True, httponly=True,
                        samesite="Strict")

    def login_reply(result):
        """Réponse au navigateur : les jetons partent en cookies, jamais dans le corps."""
        public = {k: v for k, v in result.items() if k not in ("session", "device", "ticket")}
        resp = web.json_response(public)
        if result.get("status") == "ok" and result.get("session"):
            set_cookie(resp, SESSION, result["session"], MAX_AGE)
            if result.get("device"):
                set_cookie(resp, DEVICE, result["device"], DEVICE_AGE)
        return resp

    async def safe_call(method, **params):
        try:
            return await auth.call(method, **params)
        except rpc.RpcError as e:
            if e.code == "refuse":
                raise web.HTTPUnauthorized(text=e.message) from None
            raise web.HTTPServiceUnavailable(text="Service de connexion indisponible.") from None
        except OSError:
            raise web.HTTPServiceUnavailable(text="Service de connexion indisponible.") from None

    async def health(_request):
        return web.json_response({"ok": True, "version": __version__})

    async def login(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        d = await body(request)
        result = await safe_call("login", user=str(d.get("user") or ""), password=str(d.get("password") or ""),
                                 code=str(d.get("code") or ""), remember=bool(d.get("remember")),
                                 device=request.cookies.get(DEVICE, ""), ip=ip(request))
        return login_reply(result)

    async def enroll(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        d = await body(request)
        result = await safe_call("enroll", pending=str(d.get("pending") or ""), code=str(d.get("code") or ""),
                                 remember=bool(d.get("remember")), ip=ip(request))
        if "token" in result:                       # appairage d'un appareil
            return web.json_response({k: v for k, v in result.items() if k != "ticket"})
        return login_reply(result)

    async def pair(request):
        d = await body(request)
        result = await safe_call("pair", user=str(d.get("user") or ""), password=str(d.get("password") or ""),
                                 code=str(d.get("code") or ""), name=str(d.get("name") or "appareil"),
                                 ip=ip(request))
        return web.json_response({k: v for k, v in result.items() if k != "ticket"})

    async def logout(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        session = request.cookies.get(SESSION)
        if session:
            await safe_call("logout", session=session)
            await close_all(session)
        # en mode Portier, la vraie déconnexion se fait sur Portier
        redirect = portier_cfg["logout"] if portier_user(request) else ""
        resp = web.json_response({"redirect": redirect} if redirect else {})
        resp.del_cookie(SESSION, path="/")
        return resp

    async def session_info(request):
        who = await identify(request)
        if who is None:
            raise web.HTTPUnauthorized()
        out = {"user": who[0]}
        if who[3] == "portier":
            out["portier"] = True
        try:
            r = await auth.call("users", **who_params(request))
            if r.get("admin"):
                out["admin"] = True
                out["users"] = r.get("users") or []
        except (OSError, rpc.RpcError):
            pass                             # ccs-auth d'avant 1.33 : pas de super-admin
        return web.json_response(out)

    async def portier_info(_request):
        """Pour la page de connexion : bouton « Se connecter via Portier » si le mode est actif."""
        enabled = bool(portier_cfg["enabled"])
        login_url = portier.login_url(portier_cfg, config["origin"])
        # `actif`, `connexion` : compatibilité 1.x (applis mobiles), à retirer en 2.0
        return web.json_response({"enabled": enabled, "login": login_url,
                                  "actif": enabled, "connexion": login_url})

    def who_params(request, app=True):
        """Identité transmise à ccs-auth : jeton d'appareil (Bearer, sauf `app=False`), Portier
        ou cookie de session."""
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            if not app:
                raise web.HTTPForbidden(text="Un jeton d'appareil ne crée pas d'autre jeton.")
            return {"app": header[7:].strip()}
        p_user = portier_user(request)
        return {"portier": p_user} if p_user else {"session": request.cookies.get(SESSION, "")}

    async def grants_get(request):
        return web.json_response(await safe_call("grants_list", **who_params(request)))

    async def grants_post(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        body = await request.json()
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        method = "grant_remove" if body.get("remove") else "grant_add"
        return web.json_response(await safe_call(method, machine=str(body.get("machine") or ""),
                                                 name=str(body.get("name") or ""),
                                                 user=str(body.get("user") or ""), **who_params(request)))

    async def tokens(request):
        return web.json_response(await safe_call("tokens", **who_params(request)))

    async def app_token(request):
        """Jeton d'appareil pour l'application Android connectée par Portier (ou par une session) :
        durable et révocable, alors que la session de Portier finit par expirer."""
        if not origin_ok(request):
            raise web.HTTPForbidden()
        d = await body(request)
        return web.json_response(await safe_call("app_token", name=str(d.get("name") or "appareil")[:60],
                                                 **who_params(request, app=False)))

    async def revoke(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        d = await body(request)
        token_id = str(d.get("token_id") or "")
        result = await safe_call("revoke", token_id=token_id, **who_params(request))
        if result.get("revoked") and token_id:
            # WebSocket de ce jeton fermés tout de suite, sans attendre la revérification
            for tok in [t for t in open_ws if session_hash(t)[:12] == token_id]:
                await close_all(tok)
        return web.json_response(result)

    async def identify(request):
        """(utilisateur, ticket, jeton, sorte) d'après le jeton d'application, l'en-tête de Portier
        ou le cookie de session. Le jeton d'application (API à clé) passe toujours avant Portier."""
        header = request.headers.get("Authorization", "")
        kind = "session"
        try:
            if header.startswith("Bearer "):
                kind = "app"
                token = header[7:].strip()
                r = await auth.call("check_app", token=token)
            else:
                p_user = portier_user(request)
                if p_user:
                    try:
                        r = await auth.call("portier", portier=p_user)
                        return r["user"], r["ticket"], r["token"], "portier"
                    except rpc.RpcError:
                        pass                 # ccs-auth refuse : connexion habituelle de CCS
                token = request.cookies.get(SESSION, "")
                if not token:
                    return None
                r = await auth.call("check", session=token)
        except rpc.RpcError:
            return None
        return r["user"], r["ticket"], token, kind

    async def recheck(ws, who, stop):
        """Session, jeton d'application ou Portier revérifié toutes les 5 min : `stop` posé si
        `ccs-auth` le refuse (expiré, révoqué)."""
        user, _ticket, token, kind = who
        while not ws.closed:
            await asyncio.sleep(RECHECK_S)
            try:
                if kind == "portier":
                    await auth.call("portier", portier=user)
                elif kind == "app":
                    await auth.call("check_app", token=token)
                else:
                    await auth.call("check", session=token)
            except rpc.RpcError as e:
                if e.code == "refuse":
                    stop.set()
                    return
            except OSError:
                pass

    async def ws_handler(request):
        if not origin_ok(request):
            raise web.HTTPForbidden()
        who = await identify(request)
        if who is None:
            raise web.HTTPUnauthorized()
        user, ticket, token, kind = who
        bridge_token = token                 # la déconnexion ferme ce WebSocket par `token`
        target = request.query.get("as") or ""
        if target and target != user:
            # super-admin : ccs-auth vérifie le droit et remet le ticket du pont de l'autre compte
            try:
                r = await auth.call("as_user", target=target, **who_params(request))
            except rpc.RpcError:
                raise web.HTTPForbidden(text="Réservé aux super-administrateurs.") from None
            log.warning("super-admin : %s ouvre la session de %s", user, r["user"])
            user, ticket, bridge_token = r["user"], r["ticket"], r["token"]
        machine = request.query.get("machine") or ""
        shared = False
        if machine and request.query.get("shared") and not (target and target != user):
            # machine privée d'un autre compte, ouverte par un super-admin : on passe par le pont du
            # propriétaire, avec ses identifiants, mais sans toucher à ses réglages locaux
            try:
                r = await auth.call("grant_open", machine=machine, **who_params(request))
            except rpc.RpcError:
                raise web.HTTPForbidden(text="Machine non partagée avec ce compte.") from None
            user, ticket, bridge_token, shared = r["user"], r["ticket"], r["token"], True
        # le réseau maillé et la santé du parc sont ceux du serveur : réservés aux super-administrateurs
        try:
            is_admin = bool((await auth.call("users", **who_params(request))).get("admin"))
        except (OSError, rpc.RpcError):
            is_admin = False
        client_protocol = protocol.client_protocol(request.query.get("protocol"))
        ws = web.WebSocketResponse(max_msg_size=rpc.MAX_LINE, heartbeat=30)
        await ws.prepare(request)
        try:
            bridge = await bridges.connect(user, ticket, session_hash(bridge_token), client_protocol)
        except (OSError, rpc.RpcError):
            log.warning("pont de %s injoignable", user)
            await ws.close(code=1011, message=b"pont injoignable")
            return ws
        ready_sent = []

        def on_event(name, data):
            if name in ("machines.ready", "machine.ready"):
                ready_sent.append(name)
            if not ws.closed:
                asyncio.ensure_future(ws.send_json({"event": name, "data": data}))
        bridge.on_event = on_event

        if machine:
            # le pont relaie cette connexion vers le pont CCS de l'autre machine (tunnel Ricochet)
            # et pousse lui-même `machines.ready`
            try:
                ready = await bridge.call("machines.attach", machine=machine)
            except (OSError, rpc.RpcError) as e:
                why = e.message if isinstance(e, rpc.RpcError) else "pont injoignable"
                await bridge.close()
                await ws.close(code=MACHINE_DOWN, message=why.encode("utf-8")[:120].decode("utf-8", "ignore").encode("utf-8"))
                return ws
            if not ready_sent:
                # pont pas encore redémarré depuis la mise à jour : compatibilité 1.x, à retirer en 2.0
                await ws.send_json({"event": "machines.ready" if client_protocol else "machine.ready",
                                    "data": ready})

        async def share_call(name, params):
            """Liens de partage : tenus par ccs-auth, pour le compte connecté seulement (ni
            consultation d'un autre compte, ni autre machine)."""
            if machine or bridge_token != token:
                raise rpc.RpcError("refuse", "Partage possible seulement pour ton propre compte, "
                                             "sur cette machine.")
            who_ = who_params(request)
            if name == "share.create":
                checked = await bridge.call("share.check", conversation=params.get("conversation"))
                r = await auth.call("share_create", conversation=checked["conversation"],
                                    title=checked.get("title", ""), hours=params.get("hours"), **who_)
                return {"token": r["token"], "url": share_url(r["token"]), "expires": r["expires"]}
            if name == "share.list":
                r = await auth.call("share_list", **who_)
                return {"shares": [dict(e, url=share_url(e["token"])) for e in r.get("shares", [])]}
            r = await auth.call("share_revoke", token=str(params.get("token") or ""), **who_)
            return {"revoked": bool(r.get("revoked"))}

        async def handle(msg):
            mid = msg.get("id")
            method, params = msg.get("method"), msg.get("params") or {}
            name = protocol.normalize(method, {})[0] if isinstance(method, str) else ""
            if (not isinstance(method, str) or not isinstance(params, dict)
                    or name in ("hello", "machines.attach")
                    or (shared and name.startswith(("machines.", "network.", "jarvis.", "audio.", "input.",
                                                    "templates.")))
                    or (not is_admin and (name.startswith("network.") or name in ("sante.run", "accounts.sync", "connections.board")
                                          or name.startswith(("openai.", "menage.", "projets.", "entretien.", "moteur_local.", "couts.", "relais."))))
                    or (name.startswith("share.") and name not in SHARE_METHODS)):
                reply = {"id": mid, "error": {"code": "refuse", "message": "Requête refusée."}}
            elif name in SHARE_METHODS:
                try:
                    reply = {"id": mid, "result": await share_call(name, params)}
                except rpc.RpcError as e:
                    reply = {"id": mid, "error": {"code": e.code, "message": e.message}}
                except OSError:
                    reply = {"id": mid, "error": {"code": "indisponible",
                                                  "message": "Service de connexion indisponible."}}
            elif name == "machines.list":
                try:
                    result = await bridge.call(method, **params)
                    mine = await auth.call("grants_mine", **who_params(request))
                    have = {m.get("id") for m in result.get("machines", [])}
                    result["machines"] = result.get("machines", []) + [
                        {"id": g["id"], "name": g["name"], "shared_by": g["owner"], "kind": "ssh",
                         "online": True, "tunnel": True, "tools": [], "running": 0, "waiting": 0, "limit": 0}
                        for g in mine.get("machines", []) if g["id"] not in have]
                    reply = {"id": mid, "result": result}
                except rpc.RpcError as e:
                    reply = {"id": mid, "error": {"code": e.code, "message": e.message}}
                except (OSError, Exception):
                    log.exception("machines.list de %s", user)
                    reply = {"id": mid, "error": {"code": "interne", "message": "Erreur interne."}}
            else:
                try:
                    reply = {"id": mid, "result": await bridge.call(method, **params)}
                except rpc.RpcError as e:
                    reply = {"id": mid, "error": {"code": e.code, "message": e.message}}
                except Exception:
                    # le client attend une réponse à chaque requête, même en cas de panne
                    log.exception("requête %s de %s", name or "?", user)
                    reply = {"id": mid, "error": {"code": "interne", "message": "Erreur interne."}}
            if not ws.closed:
                await ws.send_json(reply)

        stop = asyncio.Event()
        open_ws.setdefault(token, {})[ws] = stop
        watcher = asyncio.ensure_future(recheck(ws, who, stop))
        tasks = set()
        stopped = asyncio.ensure_future(stop.wait())
        bridge_down = asyncio.ensure_future(bridge.wait_closed())
        try:
            while True:
                receiving = asyncio.ensure_future(ws.receive())
                await asyncio.wait({receiving, stopped, bridge_down}, return_when=asyncio.FIRST_COMPLETED)
                if stop.is_set():
                    receiving.cancel()
                    await ws.close(code=CLOSED_BY_AUTH, message=b"session terminee")
                    break
                if bridge_down.done():
                    # sans pont derrière, le WebSocket ne servirait plus : le navigateur se reconnecte
                    receiving.cancel()
                    log.warning("connexion au pont de %s perdue", user)
                    await ws.close(code=BRIDGE_LOST, message=b"pont deconnecte")
                    break
                msg = receiving.result()
                if msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except ValueError:
                    continue
                if isinstance(data, dict):
                    t = asyncio.ensure_future(handle(data))
                    tasks.add(t)
                    t.add_done_callback(tasks.discard)
        finally:
            watcher.cancel()
            stopped.cancel()
            bridge_down.cancel()
            for t in tasks:
                t.cancel()
            forget_ws(token, ws)
            await bridge.close()
        return ws

    async def jarvis_handler(request):
        """Oreille de Jarvis (bouton de la version web, applis) : mêmes contrôles que `/api/ws`
        (origine, session, jeton d'application ou Portier, revérification, déconnexion), puis
        relais des messages texte et binaires vers le cerveau, par le pont de l'utilisateur
        (`bridge_jarvis`). `?fp=` : empreinte du cerveau (sinon celle déjà enregistrée). Le
        premier message de l'oreille (`hello` ou `pair`) part avec l'ouverture du lien.
        Injoignable ou lien rompu : message `{"type": "relay_error", "message"}` puis code 4011."""
        if not origin_ok(request):
            raise web.HTTPForbidden()
        who = await identify(request)
        if who is None:
            raise web.HTTPUnauthorized()
        user, ticket, token, _kind = who
        ws = web.WebSocketResponse(max_msg_size=JARVIS_MAX_IN, heartbeat=30)
        await ws.prepare(request)

        async def fail(message, code=JARVIS_DOWN):
            if not ws.closed:
                await ws.send_json({"type": "relay_error", "message": message})
                await ws.close(code=code, message=_reason(message))

        try:
            first = await ws.receive(timeout=JARVIS_FIRST_S)
        except asyncio.TimeoutError:
            await fail("Premier message de l'oreille attendu.", 1008)
            return ws
        if first.type != WSMsgType.TEXT:
            if first.type not in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                await fail("Premier message de l'oreille attendu.", 1008)
            return ws
        try:
            bridge = await bridges.connect(user, ticket, session_hash(token), protocol.PROTOCOL)
        except (OSError, rpc.RpcError):
            log.warning("pont de %s injoignable", user)
            await fail("Pont CCS injoignable.", 1011)
            return ws
        outbox = asyncio.Queue()

        def on_event(name, data):
            if name == "jarvis.message":
                outbox.put_nowait(data)
            elif name == "jarvis.closed":
                outbox.put_nowait({"closed": str(data.get("reason") or "")})
        bridge.on_event = on_event

        async def deliver():
            """Messages du cerveau vers l'oreille, dans l'ordre, jusqu'à sa fermeture."""
            while not ws.closed:
                item = await outbox.get()
                if "closed" in item:
                    await ws.close(code=1000, message=_reason(item["closed"]))
                elif "text" in item:
                    await ws.send_str(item["text"])
                elif "binary" in item:
                    await ws.send_bytes(base64.b64decode(item["binary"]))

        try:
            await bridge.call("jarvis.open", fingerprint=request.query.get("fp", ""), first=first.data)
        except (OSError, rpc.RpcError) as e:
            await bridge.close()
            await fail(e.message if isinstance(e, rpc.RpcError) else "Pont CCS injoignable.")
            return ws
        stop = asyncio.Event()
        open_ws.setdefault(token, {})[ws] = stop
        watcher = asyncio.ensure_future(recheck(ws, who, stop))
        sender = asyncio.ensure_future(deliver())
        stopped = asyncio.ensure_future(stop.wait())
        bridge_down = asyncio.ensure_future(bridge.wait_closed())
        try:
            while True:
                receiving = asyncio.ensure_future(ws.receive())
                await asyncio.wait({receiving, stopped, bridge_down, sender},
                                   return_when=asyncio.FIRST_COMPLETED)
                if not receiving.done():
                    receiving.cancel()
                    if stop.is_set():
                        await ws.close(code=CLOSED_BY_AUTH, message=b"session terminee")
                    elif bridge_down.done():
                        await fail("Pont CCS déconnecté.")
                    break
                msg = receiving.result()
                if msg.type == WSMsgType.TEXT:
                    params = {"text": msg.data}
                elif msg.type == WSMsgType.BINARY:
                    params = {"binary": base64.b64encode(msg.data).decode()}
                else:
                    break                     # fermé par l'oreille, ou message trop gros
                try:
                    await bridge.call("jarvis.send", **params)
                except (OSError, rpc.RpcError) as e:
                    await fail(e.message if isinstance(e, rpc.RpcError) else "Pont CCS injoignable.")
                    break
        finally:
            for t in (watcher, stopped, bridge_down):
                t.cancel()
            forget_ws(token, ws)
            if not sender.done():
                sender.cancel()
            try:
                await asyncio.wait_for(bridge.call("jarvis.close"), 2)
            except (OSError, rpc.RpcError, asyncio.TimeoutError):
                pass
            await bridge.close()
            if not ws.closed:
                await ws.close()
        return ws

    def share_url(share_token):
        return config["origin"].rstrip("/") + SHARE_PREFIX + share_token

    def share_missing():
        return web.Response(status=404, text=share_page.NOT_FOUND, content_type="text/html")

    async def share_handler(request):
        """Page publique d'un lien de partage, SANS authentification : seule route ouverte à
        un inconnu (en plus de la page de connexion). Toute erreur donne la même 404."""
        share_token = request.match_info.get("token", "")
        if not SHARE_TOKEN.fullmatch(share_token):
            return share_missing()
        try:
            opened = await auth.call("share_open", token=share_token)
            bridge = await bridges.connect_share(opened)
        except (OSError, rpc.RpcError, KeyError, TypeError):
            return share_missing()
        try:
            r = await bridge.call("share.render")
        except (OSError, rpc.RpcError):
            return share_missing()
        finally:
            await bridge.close()
        return web.Response(text=share_page.render(r.get("title", ""), r.get("markdown", "")),
                            content_type="text/html")

    async def index(_request):
        return web.FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    app.router.add_get("/api/health", health)
    app.router.add_post("/api/login", login)
    app.router.add_post("/api/enroll", enroll)
    app.router.add_post("/api/pair", pair)
    app.router.add_post("/api/logout", logout)
    app.router.add_get("/api/session", session_info)
    app.router.add_get("/api/portier", portier_info)
    app.router.add_get("/api/tokens", tokens)
    app.router.add_post("/api/revoke", revoke)
    app.router.add_post("/api/apptoken", app_token)
    app.router.add_post("/api/app-token", app_token)   # compatibilité 1.x (applis mobiles), à retirer en 2.0
    app.router.add_get("/api/grants", grants_get)
    app.router.add_post("/api/grants", grants_post)
    app.router.add_get("/api/ws", ws_handler)
    app.router.add_get("/api/jarvis/oreille", jarvis_handler)
    app.router.add_get(SHARE_PREFIX + "{token}", share_handler)
    async def service_worker(_request):
        return web.Response(text=service_worker_source(), content_type="text/javascript",
                            headers={"Cache-Control": "no-cache"})

    app.router.add_get("/", index)
    app.router.add_get("/sw.js", service_worker)
    app.router.add_static("/", WEB_DIR, show_index=False, follow_symlinks=False)
    return app


async def serve():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config = load_config()
    config["portier"] = portier.load()
    host, _, port = config["listen"].rpartition(":")
    app = make_app(AuthClient(), BridgeConnector(), config)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, host or "127.0.0.1", int(port)).start()
    log.info("ccs-web prêt sur %s (site %s%s)", config["listen"], config["origin"],
             ", mode Portier" if config["portier"]["enabled"] else "")
    await asyncio.Event().wait()
