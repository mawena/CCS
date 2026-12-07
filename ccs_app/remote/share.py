"""Liens de partage depuis le bureau (phase 78.2).

Les liens sont tenus par ccs-auth (fichier réservé à root) : le bureau ne peut pas les créer
lui-même. Il passe donc, comme la version web, par le WebSocket de ccs-web (`share.create`,
`share.list`, `share.revoke`), avec le jeton d'appareil d'un serveur appairé. ccs-web n'accepte
le partage que pour le compte du jeton et sur sa propre machine : on choisit donc de préférence
le serveur appairé sous le compte local.

Sans GTK : testable sans écran ni réseau (la fonction d'appel est injectable)."""

import asyncio
import getpass
import os
import itertools
import time

DURATIONS = ((1, "1 heure"), (24, "1 jour"), (168, "7 jours"), (720, "30 jours"))
DEFAULT_HOURS = 24

_ids = itertools.count(1)


class ShareError(Exception):
    """Partage impossible (pas de serveur, refus, serveur injoignable) : message lisible."""


def pick_server(items, user=None):
    """Serveur à utiliser : celui appairé sous le compte local, sinon le premier (None si aucun)."""
    items = list(items or [])
    user = user if user is not None else getpass.getuser()
    for server in items:
        if server.user == user:
            return server
    return items[0] if items else None


def duration_label(hours):
    for h, label in DURATIONS:
        if h == hours:
            return label
    return f"{hours} h"


def expires_text(expires, now=None):
    """« expire dans 3 h », « expire dans 2 j », « expiré »."""
    now = time.time() if now is None else now
    left = int(expires or 0) - now
    if left <= 0:
        return "expiré"
    if left < 3600:
        return f"expire dans {max(1, int(left // 60))} min"
    if left < 86400:
        return f"expire dans {int(left // 3600)} h"
    return f"expire dans {int(left // 86400)} j"


def check_hours(hours):
    try:
        hours = int(hours)
    except (TypeError, ValueError):
        raise ShareError("Durée invalide.") from None
    if not 1 <= hours <= 720:
        raise ShareError("Durée invalide (de 1 h à 30 jours).")
    return hours


async def _ws_call(server, method, params):
    """Un appel ponctuel sur le WebSocket de ccs-web : on ignore les événements jusqu'à la
    réponse portant notre numéro."""
    import aiohttp
    from ..server import protocol, rpc
    mid = next(_ids)
    async with aiohttp.ClientSession(headers={"User-Agent": "CCS"}) as session:
        try:
            ws = await session.ws_connect(server.url + f"/api/ws?protocol={protocol.PROTOCOL}",
                                          max_msg_size=rpc.MAX_LINE,
                                          headers={"Authorization": f"Bearer {server.token}"},
                                          timeout=20)
        except aiohttp.WSServerHandshakeError as e:
            if e.status in (401, 403):
                raise ShareError("Jeton refusé : appaire de nouveau ce serveur.") from None
            raise ShareError(f"Serveur : erreur {e.status}") from None
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
            raise ShareError(f"Serveur injoignable : {e}") from None
        async with ws:
            await ws.send_json({"id": mid, "method": method, "params": params})
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    break
                data = msg.json()
                if data.get("id") != mid:
                    continue            # événement ou autre réponse
                if "error" in data:
                    raise ShareError((data["error"] or {}).get("message") or "Requête refusée.")
                return data.get("result") or {}
    raise ShareError("Connexion fermée par le serveur.")


def call(server, method, caller=None, timeout=30, **params):
    """Appel bloquant (à lancer hors de l'interface). `caller(server, method, params)` remplace
    le réseau dans les tests."""
    if server is None:
        raise ShareError("Aucun serveur CCS appairé : appaire celui de cette machine "
                         "dans les Réglages.")
    if caller is not None:
        return caller(server, method, params)
    try:
        return asyncio.run(asyncio.wait_for(_ws_call(server, method, params), timeout))
    except asyncio.TimeoutError:
        raise ShareError("Le serveur ne répond pas.") from None


def create(server, conversation, hours, caller=None):
    """Crée un lien en lecture seule : {"token", "url", "expires"}."""
    result = call(server, "share.create", caller=caller, conversation=str(conversation),
                  hours=check_hours(hours))
    if not result.get("url"):
        raise ShareError("Réponse du serveur incomplète.")
    return result


def active(server, conversation=None, caller=None, now=None):
    """Liens encore valides (de la conversation donnée, sinon tous), les plus récents d'abord."""
    now = time.time() if now is None else now
    shares = call(server, "share.list", caller=caller).get("shares") or []
    wanted = None if conversation is None else os.path.realpath(str(conversation))
    out = [s for s in shares if int(s.get("expires") or 0) > now
           and (wanted is None or os.path.realpath(str(s.get("conversation") or "")) == wanted)]
    return sorted(out, key=lambda s: s.get("created") or 0, reverse=True)


def revoke(server, token, caller=None):
    return bool(call(server, "share.revoke", caller=caller, token=str(token)).get("revoked"))
