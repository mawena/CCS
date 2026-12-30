"""D'où viennent les sessions affichées : le pont de ce PC, un serveur CCS, ou une machine jointe
à travers ce serveur (`?machine=`, comme la version web)."""

import asyncio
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


class ServerTransport(client.WebTransport):
    """Serveur CCS, éventuellement relayé vers une de ses machines."""

    def __init__(self, server, machine="", shared=False):
        super().__init__(server)
        self.machine, self.shared = machine, shared

    def address(self):
        url = f"{self.server.url}/api/ws?protocol={protocol.PROTOCOL}"
        if self.machine:
            url += f"&machine={quote(self.machine, safe='')}" + ("&shared=1" if self.shared else "")
        return url

    async def connect(self):
        headers = {"Authorization": f"Bearer {self.server.token}"} if self.server.token else {}
        session = aiohttp.ClientSession(headers={"User-Agent": "CCS"})
        try:
            ws = await session.ws_connect(self.address(), max_msg_size=rpc.MAX_LINE, headers=headers,
                                          heartbeat=30, timeout=20)
        except aiohttp.WSServerHandshakeError as e:
            await session.close()
            if e.status in (401, 403):
                raise client.AuthError("Accès refusé : ajoute de nouveau ce serveur.") from None
            raise ConnectionError(f"Serveur : erreur {e.status}") from None
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
            await session.close()
            raise ConnectionError(f"Serveur injoignable : {e}") from None
        return client._WebLink(session, ws)


def transport(source, machine="", shared=False, items=None):
    if source == LOCAL:
        return client.LocalTransport()
    for s in servers.load() if items is None else items:
        if s.url == source:
            return ServerTransport(s, machine, shared)
    raise LookupError("Serveur inconnu.")
