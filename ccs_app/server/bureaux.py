"""Bureaux des machines dans CCS (`/bureau/<machine>/`) : relais vers GNOME-WEB par le réseau maillé.

L'interface (vendor/bureau, vendor/novnc) est servie par CCS, jamais par la machine : seules des
données traversent (JSON, fichiers à télécharger, image, son), avec un type de contenu imposé ici.
Une machine compromise ne peut donc pas faire exécuter de code dans l'origine de CCS.

Seules les machines du réseau maillé de ce serveur sont joignables, et par les super-administrateurs
seulement. Le certificat du portail est autosigné : c'est WireGuard qui chiffre et prouve l'adresse.
Le mot de passe Linux passe vers la machine sans être gardé ni journalisé ; le jeton qu'elle rend
devient un cookie `HttpOnly` limité à `/bureau/<machine>/`.
"""

import asyncio
import hashlib
import ipaddress
import json
import logging
import re
import time
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout, TCPConnector, WSMsgType, web

log = logging.getLogger("ccs.bureaux")

PREFIXE = "/bureau/"
MAILLE = ipaddress.ip_network("100.64.0.0/10")
PORTS = (8443, 443)
LOCAL = "127.0.0.1"                 # le portail de ce serveur peut n'écouter que là (derrière nginx)
COOKIE_DISTANT = "gnome_web"
NOM = r"[a-z0-9][a-z0-9-]{0,62}"
JETON = re.compile(r"[A-Za-z0-9_-]{20,100}")
SONDE_S, FRAIS_S = 3, 60
CSP = ("default-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
CSP_DONNEES = "default-src 'none'; sandbox; frame-ancestors 'none'"
PAGES = {"": "connexion.html", "bureau": "bureau.html", "a-propos": "a-propos.html"}
STATIQUES = {".css", ".js", ".svg", ".ico", ".png", ".webmanifest"}
API = {("GET", "info"), ("GET", "moi"), ("POST", "connexion"), ("POST", "code"), ("POST", "double-auth"),
       ("GET", "fichiers"), ("POST", "fichiers"), ("POST", "deconnexion"), ("POST", "fermer-session"),
       ("POST", "verrou")}
CORPS_MAX = 16384
INJOIGNABLE = "La machine ne répond pas. Vérifie qu'elle est allumée et dans le réseau."


def adresse(ip, port):
    """Origine d'un portail, écrite comme un navigateur : sans le port 443. Le portail compare
    `Origin` à `Host`, où aiohttp l'omet aussi ; avec « :443 » il refuse tout (« origine inconnue »)."""
    return f"https://{ip}" if port == 443 else f"https://{ip}:{port}"


def cookie(nom):
    return "ccs_bureau_" + hashlib.sha256(nom.encode()).hexdigest()[:12]


def candidats(etat):
    """Machines à sonder d'après `network.status` : {nom: [adresses]}, en ligne et sous Linux."""
    out = {}
    moi = etat.get("self") or {}
    for d in [moi, *(etat.get("peers") or [])]:
        nom = d.get("name") or ""
        if not re.fullmatch(NOM, nom) or not d.get("online") or d.get("os") != "linux":
            continue
        ips = []
        for ip in d.get("ips") or []:
            try:
                if ipaddress.ip_address(ip) in MAILLE:
                    ips.append(ip)
            except ValueError:
                pass
        if d is moi:
            ips.insert(0, LOCAL)
        if ips:
            out[nom] = ips
    return out


def fiche(infos):
    """Réponse de `/api/info` réduite à ce que CCS affiche ; None si ce n'est pas GNOME-WEB."""
    if not isinstance(infos, dict) or not all(isinstance(infos.get(k), str) for k in ("machine", "systeme", "version")):
        return None
    return {"systeme": infos["systeme"][:80], "version": infos["version"][:20],
            "ecran_reel": bool(infos.get("ecran_reel"))}


class Bureaux:
    """`acces(request)` : identité vérifiée d'un super-administrateur, ou une HTTPException.
    `reseau(request, qui)` : `network.status` de ce serveur. `suivre(ws, qui)` : gestionnaire de
    contexte qui rend un signal d'arrêt, posé quand la session de CCS se termine."""

    def __init__(self, web_dir, acces, origine_ok, reseau, suivre, ports=PORTS):
        self.dossier, self.ports = web_dir / "vendor", ports
        self.acces, self.origine_ok, self.reseau, self.suivre = acces, origine_ok, reseau, suivre
        self.portails = {}           # nom → (adresse, port)
        self.trouves = {}            # nom → fiche
        self.lu = 0.0
        self.verrou = asyncio.Lock()
        self._client = None

    def client(self):
        if self._client is None or self._client.closed:
            self._client = ClientSession(connector=TCPConnector(ssl=False, limit=0), auto_decompress=False,
                                         timeout=ClientTimeout(total=None, sock_connect=5))
        return self._client

    async def fermer(self, _app=None):
        if self._client:
            await self._client.close()

    # --- machines qui ont un bureau

    async def sonder(self, adresses):
        for ip in adresses:
            for port in self.ports:
                try:
                    async with self.client().get(f"https://{ip}:{port}/api/info", allow_redirects=False,
                                                 timeout=ClientTimeout(total=SONDE_S)) as r:
                        f = fiche(json.loads(await r.content.read(CORPS_MAX))) if r.status == 200 else None
                except (ClientError, OSError, ValueError, asyncio.TimeoutError):
                    continue
                if f:
                    return (ip, port), f
        return None

    async def chercher(self, request, qui, force=False):
        async with self.verrou:
            if not force and time.monotonic() - self.lu < FRAIS_S and self.lu:
                return
            machines = candidats(await self.reseau(request, qui))
            reponses = await asyncio.gather(*(self.sonder(a) for a in machines.values()))
            trouves = {n: r for n, r in zip(machines, reponses) if r}
            self.portails = {n: r[0] for n, r in trouves.items()}
            self.trouves = {n: r[1] for n, r in trouves.items()}
            self.lu = time.monotonic()

    async def liste(self, request):
        qui = await self.acces(request)
        await self.chercher(request, qui, force=True)
        return web.json_response({"bureaux": self.trouves})

    async def portail(self, request, qui):
        nom = request.match_info["machine"]
        if nom not in self.portails:
            await self.chercher(request, qui)
        if nom not in self.portails:
            raise web.HTTPNotFound(text=json.dumps({"erreur": INJOIGNABLE}), content_type="application/json")
        return nom, *self.portails[nom]

    # --- interface, servie par CCS

    async def racine(self, request):
        raise web.HTTPFound(PREFIXE + request.match_info["machine"] + "/")

    async def page(self, request):
        quoi = request.match_info.get("page", "")
        if quoi not in PAGES:
            raise web.HTTPNotFound()
        if not quoi and JETON.fullmatch(request.cookies.get(cookie(request.match_info["machine"]), "")):
            # déjà connecté à cette machine : droit au bureau
            try:
                qui = await self.acces(request)
                async with await self.demander(request, qui, "GET", "moi") as r:
                    ouvert = r.status == 200
            except (web.HTTPException, ClientError, OSError, asyncio.TimeoutError):
                ouvert = False
            if ouvert:
                raise web.HTTPFound("bureau")
        return self.fichier("bureau", PAGES[quoi])

    async def statique(self, request):
        return self.fichier("bureau", request.match_info.get("fichier", "favicon.ico"))

    async def novnc(self, request):
        return self.fichier("novnc", request.match_info["chemin"])

    def fichier(self, partie, chemin):
        base = (self.dossier / partie).resolve()
        f = (base / chemin).resolve()
        if not f.is_relative_to(base) or not f.is_file() or f.suffix not in STATIQUES | {".html"}:
            raise web.HTTPNotFound()
        r = web.FileResponse(f, headers={"Cache-Control": "no-cache"})
        r.headers["Content-Security-Policy"] = CSP
        if f.suffix == ".webmanifest":
            r.content_type = "application/manifest+json"
        return r

    # --- données, relayées

    async def demander(self, request, qui, methode, chemin, corps=None, **options):
        nom, ip, port = await self.portail(request, qui)
        base = adresse(ip, port)
        jeton = request.cookies.get(cookie(nom), "")
        entetes = {"Origin": base, **options.pop("entetes", {})}
        if JETON.fullmatch(jeton):
            entetes["Cookie"] = f"{COOKIE_DISTANT}={jeton}"
        return self.client().request(methode, f"{base}/api/{chemin}", data=corps, headers=entetes,
                                     allow_redirects=False, **options)

    async def api(self, request):
        action = request.match_info["action"]
        if (request.method, action) not in API:
            raise web.HTTPNotFound()
        if request.method == "POST" and not self.origine_ok(request):
            raise web.HTTPForbidden()
        qui = await self.acces(request)
        nom = request.match_info["machine"]
        entetes, delai = {}, ClientTimeout(total=100, sock_connect=5)
        chemin = action
        if action == "fichiers":
            chemin += "?" + "&".join(f"{k}={quote(request.query[k], safe='')}" for k in ("chemin", "nom") if k in request.query)
        if request.method == "POST" and action == "fichiers":
            if request.content_length is None:
                raise web.HTTPLengthRequired()
            corps, delai = request.content, ClientTimeout(total=None, sock_connect=5, sock_read=120)
            entetes = {"Content-Type": "application/octet-stream", "Content-Length": str(request.content_length)}
        elif request.method == "POST":
            corps = await request.content.read(CORPS_MAX + 1)
            if len(corps) > CORPS_MAX:
                raise web.HTTPRequestEntityTooLarge(CORPS_MAX, len(corps))
            entetes = {"Content-Type": "application/json"}
        else:
            corps = None
        try:
            async with await self.demander(request, qui, request.method, chemin, corps, entetes=entetes,
                                           timeout=delai) as r:
                texte = await r.content.read(4 << 20)
                try:
                    donnees = json.loads(texte) if texte else {}
                except ValueError:
                    donnees = {"erreur": "Réponse illisible de la machine."}
                reponse = web.json_response(donnees, status=r.status if 200 <= r.status < 600 else 502)
                if (attente := r.headers.get("Retry-After", "")).isdigit():
                    reponse.headers["Retry-After"] = attente
                pose = r.cookies.get(COOKIE_DISTANT)
        except (ClientError, OSError, asyncio.TimeoutError) as e:
            log.warning("bureau de %s injoignable : %s", nom, type(e).__name__)
            self.lu = 0.0                    # la machine a pu changer de port ou s'éteindre
            return self.donnees(web.json_response({"erreur": INJOIGNABLE}, status=502))
        if pose is not None:
            options = {"path": f"{PREFIXE}{nom}/", "secure": True, "httponly": True, "samesite": "Strict"}
            if JETON.fullmatch(pose.value):
                duree = int(pose["max-age"]) if str(pose["max-age"]).isdigit() else 12 * 3600
                reponse.set_cookie(cookie(nom), pose.value, max_age=min(duree, 7 * 86400), **options)
                log.info("%s ouvre le bureau de %s", qui[0], nom)
            else:
                reponse.del_cookie(cookie(nom), path=options["path"])
        return self.donnees(reponse)

    @staticmethod
    def donnees(reponse):
        reponse.headers["Content-Security-Policy"] = CSP_DONNEES
        reponse.headers["Cache-Control"] = "no-store"
        return reponse

    async def contenu(self, request):
        """Fichier récupéré : toujours un téléchargement, jamais affiché dans l'origine de CCS."""
        qui = await self.acces(request)
        chemin = "fichiers/contenu?chemin=" + quote(request.query.get("chemin", ""), safe="")
        try:
            r = await (await self.demander(request, qui, "GET", chemin, timeout=ClientTimeout(
                total=None, sock_connect=5, sock_read=120)))
        except (ClientError, OSError, asyncio.TimeoutError):
            return self.donnees(web.json_response({"erreur": INJOIGNABLE}, status=502))
        try:
            if r.status != 200:
                return self.donnees(web.json_response({"erreur": "Fichier indisponible."}, status=502 if r.status < 400 else r.status))
            nom = re.fullmatch(r"attachment; filename\*=UTF-8''([A-Za-z0-9%._~-]{1,1000})", r.headers.get("Content-Disposition", ""))
            reponse = web.StreamResponse(headers={
                "Content-Type": "application/octet-stream",
                "Content-Disposition": f"attachment; filename*=UTF-8''{nom[1] if nom else 'fichier'}"})
            self.donnees(reponse)
            if r.content_length is not None:
                reponse.content_length = r.content_length
            await reponse.prepare(request)
            try:
                async for bloc in r.content.iter_chunked(1 << 18):
                    await reponse.write(bloc)
            except (ClientError, asyncio.TimeoutError):
                if request.transport:        # coupé en route : ne pas finir proprement un fichier tronqué
                    request.transport.abort()
                return reponse
            await reponse.write_eof()
            return reponse
        finally:
            r.close()

    # --- écran et son

    async def canal(self, request):
        if not self.origine_ok(request):
            raise web.HTTPForbidden()
        qui = await self.acces(request)
        nom, ip, port = await self.portail(request, qui)
        jeton = request.cookies.get(cookie(nom), "")
        voie = request.match_info["voie"]
        suite = "?debit=leger" if voie == "son" and request.query.get("debit") == "leger" else ""
        ws = web.WebSocketResponse(heartbeat=30, compress=False, max_msg_size=16 << 20)
        await ws.prepare(request)
        if not JETON.fullmatch(jeton):
            await ws.close(code=4001, message=b"non connecte")
            return ws
        base = adresse(ip, port)
        try:
            distant = await self.client().ws_connect(
                f"{base}/{voie}{suite}", origin=base, headers={"Cookie": f"{COOKIE_DISTANT}={jeton}"},
                heartbeat=30, compress=0, max_msg_size=16 << 20)
        except (ClientError, OSError, asyncio.TimeoutError):
            await ws.close(code=1012, message=b"machine injoignable")
            return ws

        async def relayer(source, but):
            async for m in source:
                if m.type != WSMsgType.BINARY:
                    break
                await but.send_bytes(m.data)

        async with self.suivre(ws, qui) as arret:
            taches = [asyncio.ensure_future(t) for t in (relayer(distant, ws), relayer(ws, distant), arret.wait())]
            try:
                finies, _ = await asyncio.wait(taches, return_when=asyncio.FIRST_COMPLETED)
                if taches[2] in finies:
                    await ws.close(code=4001, message=b"session terminee")
                elif taches[0] in finies:
                    code = distant.close_code or 1012
                    await ws.close(code=code if code == 1000 or 4000 <= code < 5000 else 1012)
            finally:
                for t in taches:
                    t.cancel()
                await asyncio.gather(*taches, return_exceptions=True)
                await distant.close()
        return ws

    def installer(self, app):
        r, base = app.router, PREFIXE + "{machine:" + NOM + "}"
        r.add_get("/api/bureaux", self.liste)
        r.add_get(base, self.racine)
        r.add_get(base + "/", self.page)
        r.add_get(base + "/favicon.ico", self.statique)
        r.add_get(base + "/statique/{fichier}", self.statique)
        r.add_get(base + "/novnc/{chemin:.+}", self.novnc)
        r.add_get(base + "/api/fichiers/contenu", self.contenu)
        r.add_route("*", base + "/api/{action}", self.api)
        r.add_get(base + "/{voie:ws|son}", self.canal)
        r.add_get(base + "/{page}", self.page)
        app.on_cleanup.append(self.fermer)
