"""Jarvis, l'assistant vocal (projet voisin `~/Work/perso/Jarvis`), pour les applis CCS.

Le service de Jarvis tourne sur la même machine et n'écoute que sur une socket Unix. Le pont lui
transmet les demandes des applis, déjà authentifiées par CCS (la version web de Jarvis, elle, passe
par Portier) :

- `jarvis.live {chemin, corps}` : `session` (jeton éphémère de la voix en direct), `outil`,
  `confirmer`, `prendre`, `messages` (notifications lues par l'appli Android), `contexte` et `echange`
  (mémoire des conversations, commune à tous les appareils),
  `accueil` (brief du jour pour la page d'accueil, sans modèle). La voix ne passe pas ici : l'appli parle directement au modèle.
- `jarvis.page` : adresse de la page de Jarvis, pour les boutons « Parler à Jarvis ».
- `jarvis.announce {id, titre, texte}` : appelée par Jarvis (rappel, travail terminé), diffusée aux
  appareils connectés par l'événement `jarvis.annonce`.

Jamais relayées vers une machine pilotée (voir `Bridge.keeps_local`).
"""

import asyncio
import http.client
import json
import logging
import socket

from .. import settings
from . import rpc

log = logging.getLogger("ccs.bridge.jarvis")

CHEMINS = ("session", "outil", "confirmer", "prendre", "messages", "accueil",
           "contexte", "echange")
DELAI_S = 45                 # une action de Jarvis interroge parfois tout le réseau
MAX_REPONSE = 1024 * 1024


class _SocketHTTP(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("jarvis", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def demander(path, chemin, corps):
    """POST au service de Jarvis (dans un fil) → réponse JSON."""
    conn = _SocketHTTP(path, DELAI_S)
    try:
        conn.request("POST", f"/api/{chemin}", json.dumps(corps),
                     {"Content-Type": "application/json", "X-Jarvis": "1"})
        r = conn.getresponse()
        data = json.loads(r.read(MAX_REPONSE))
    except (OSError, ValueError, http.client.HTTPException) as e:
        log.warning("Jarvis injoignable (%s) : %s", path, e)
        raise rpc.RpcError("indisponible", "Jarvis est injoignable sur ce serveur.") from None
    finally:
        conn.close()
    if r.status != 200 or not isinstance(data, dict):
        message = data.get("erreur") if isinstance(data, dict) else None
        raise rpc.RpcError("indisponible", message or f"Jarvis a répondu une erreur ({r.status}).")
    return data


class JarvisApi:
    def __init__(self, bridge):
        self.bridge = bridge
        bridge.add_handlers({"jarvis.live": self.live, "jarvis.page": self.page,
                             "jarvis.announce": self.announce})

    async def live(self, _conn, params):
        chemin, corps = params.get("chemin"), params.get("corps") or {}
        if chemin not in CHEMINS or not isinstance(corps, dict):
            raise rpc.RpcError("invalide", "Demande à Jarvis invalide.")
        cfg = (await asyncio.to_thread(settings.load_settings))["jarvis"]
        return await asyncio.to_thread(demander, cfg["socket"], chemin, corps)

    async def page(self, _conn, _params):
        return {"url": (await asyncio.to_thread(settings.load_settings))["jarvis"]["url"]}

    async def announce(self, _conn, params):
        annonce = {k: params.get(k) for k in ("id", "titre", "texte")}
        if not all(isinstance(v, str) for v in annonce.values()):
            raise rpc.RpcError("invalide", "Annonce invalide.")
        annonce["texte"] = annonce["texte"][:2000]
        await self.bridge.broadcast("jarvis.annonce", annonce)
        return {}
