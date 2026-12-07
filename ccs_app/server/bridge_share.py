"""Lien de partage en lecture seule (phase 78), côté pont de l'utilisateur.

- `share.check {conversation}` (connexion authentifiée) : vérifie que le chemin est bien une
  conversation lisible par ce compte (mêmes règles que `conversations.export`) et renvoie
  `{conversation, title}` (chemin résolu). `ccs-web` l'appelle avant de demander le partage
  à `ccs-auth`.
- `share.render {}` : seulement sur une connexion ouverte par un `hello` de partage (ticket
  restreint remis par `ccs-auth` pour un jeton de partage valide, propre à UNE conversation et
  à une date d'expiration). Renvoie `{title, markdown}` : titre, dates et échanges, sans les
  appels d'outils, sans dossier, branche, identifiant de session ni coût.
"""
import asyncio
import time

from .. import conversations, preview
from . import rpc
from .bridge_data import safe_path

MAX_SHARE = 5 * 1024 * 1024        # Markdown plus gros : page de partage refusée


def _conversation(path_text):
    path = safe_path(path_text)
    if path.suffix != ".jsonl":
        raise rpc.RpcError("invalide", "Ce n'est pas une conversation.")
    try:
        return path, conversations.from_journal(path)
    except OSError:
        raise rpc.RpcError("introuvable", "Conversation introuvable.") from None


def public_markdown(conv):
    """Markdown publiable : métadonnées réduites au titre et aux dates, outils retirés."""
    meta = {"title": getattr(conv, "title", "") or "Conversation",
            "started_at": getattr(conv, "started_at", None),
            "updated_at": getattr(conv, "updated_at", None)}
    messages = [m for m in preview.read_messages(conv.path, results=False) if m.role != preview.TOOL]
    return meta["title"], preview.to_markdown(meta, messages, results=False)


class ShareApi:
    def __init__(self, bridge, clock=time.time):
        self.bridge = bridge
        self.clock = clock
        bridge.add_handlers({"share.check": self.check})
        bridge.add_share_handlers({"share.render": self.render})

    async def check(self, _conn, params):
        path, conv = await asyncio.to_thread(_conversation, params.get("conversation"))
        return {"conversation": str(path), "title": (getattr(conv, "title", "") or "")[:200]}

    async def render(self, conn, _params):
        share = conn.peer.get("share")
        if not share or share.get("expires", 0) <= self.clock():
            raise rpc.RpcError("refuse", "Partage invalide.")
        _path, conv = await asyncio.to_thread(_conversation, share["conversation"])
        try:
            title, md = await asyncio.to_thread(public_markdown, conv)
        except OSError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        if len(md.encode("utf-8")) > MAX_SHARE:
            raise rpc.RpcError("trop_gros", "Conversation trop longue pour être partagée.")
        return {"title": title, "markdown": md}
