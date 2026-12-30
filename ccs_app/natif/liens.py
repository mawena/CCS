"""D'où viennent les sessions affichées : le pont de ce PC, un serveur CCS, ou une machine jointe
à travers ce serveur (`?machine=`, comme la version web)."""

import asyncio
import json
import urllib.error
import urllib.request
from urllib.parse import quote

import aiohttp

from ..remote import client, servers
from ..server import protocol, rpc

LOCAL = "local"


def sources(items=None):
    """[{id, name, local}] : ce PC, puis les serveurs CCS enregistrés."""
    out = [{"id": LOCAL, "name": "Ce PC", "local": True}]
    for s in servers.load() if items is None else items:
        out.append({"id": s.url, "name": s.name, "local": False})
    return out


def default_source(saved, items=None):
    """Dernière source choisie si elle existe encore ; sinon le premier serveur, comme le web."""
    known = [s["id"] for s in sources(items)]
    if saved in known:
        return saved
    return known[1] if len(known) > 1 else LOCAL


MACHINE_DOWN = 4010                          # le serveur n'arrive pas à joindre cette machine


class _Link(client._WebLink):
    """Garde la raison donnée par le serveur quand une machine est injoignable."""

    def __init__(self, session, ws, owner):
        super().__init__(session, ws)
        self.owner = owner

    async def recv(self):
        msg = await self.ws.receive()
        if msg.type == aiohttp.WSMsgType.CLOSE and msg.data == MACHINE_DOWN:
            self.owner.reason = str(msg.extra or "machine injoignable")
        if msg.type != aiohttp.WSMsgType.TEXT:
            return None
        try:
            data = json.loads(msg.data)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}


class ServerTransport(client.WebTransport):
    """Serveur CCS, éventuellement relayé vers une de ses machines."""

    def __init__(self, server, machine="", shared=False, as_user=""):
        super().__init__(server)
        self.machine, self.shared, self.as_user, self.reason = machine, shared, as_user, ""

    def address(self):
        url = f"{self.server.url}/api/ws?protocol={protocol.PROTOCOL}"
        if self.machine:
            url += f"&machine={quote(self.machine, safe='')}" + ("&shared=1" if self.shared else "")
        if self.as_user:                     # super-administrateur : sessions d'un autre compte
            url += f"&as={quote(self.as_user, safe='')}"
        return url

    async def connect(self):
        headers = {"Authorization": f"Bearer {self.server.token}"} if self.server.token else {}
        session = aiohttp.ClientSession(headers={"User-Agent": "CCS"})
        try:
            ws = await session.ws_connect(self.address(), max_msg_size=rpc.MAX_LINE, headers=headers,
                                          heartbeat=client.HEARTBEAT, compress=15, timeout=20)
        except aiohttp.WSServerHandshakeError as e:
            await session.close()
            if e.status in (401, 403):
                raise client.AuthError("Accès refusé : ajoute de nouveau ce serveur.") from None
            raise ConnectionError(f"Serveur : erreur {e.status}") from None
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
            await session.close()
            raise ConnectionError(f"Serveur injoignable : {e}") from None
        self.reason = ""
        return _Link(session, ws, self)


def transport(source, machine="", shared=False, as_user="", items=None):
    if source == LOCAL:
        return client.LocalTransport()
    for s in servers.load() if items is None else items:
        if s.url == source:
            return ServerTransport(s, machine, shared, as_user)
    raise LookupError("Serveur inconnu.")


def http(source, method, path, body=None, items=None, timeout=20):
    """Appel HTTP (bloquant) au serveur CCS : comptes, jetons, partages, bureaux. (données, erreur)."""
    server = next((s for s in (servers.load() if items is None else items) if s.url == source), None)
    if server is None:
        return {}, "Disponible avec un serveur CCS."
    if not path.startswith("/api/"):
        return {}, "Adresse refusée."
    req = urllib.request.Request(server.url + path, method=method,
                                 data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"Authorization": f"Bearer {server.token}", "User-Agent": "CCS",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}"), ""
    except urllib.error.HTTPError as e:
        text = e.read(4000).decode("utf-8", "replace")
        try:
            data = json.loads(text)
            text = data.get("erreur") or data.get("message") or text
        except (ValueError, AttributeError):
            pass
        return {}, text if text and len(text) < 300 and "<" not in text else f"Erreur {e.code}."
    except (OSError, ValueError) as e:
        return {}, f"Serveur injoignable : {getattr(e, 'reason', e)}"
