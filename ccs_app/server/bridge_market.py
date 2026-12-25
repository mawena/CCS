"""Market dans le pont. `market.workspace` prépare le dossier du chat Market (CLAUDE.md, droits des
outils) et renvoie son chemin ; la feuille « Nouvelle session » y ouvre alors un chat ordinaire.

Page « Market » : `market.search` (annonces comparées, doublons regroupés), `market.item` (détails
d'une annonce) et `market.alerts`, `.alert_add`, `.alert_set`, `.alert_remove`. Les alertes sont
relancées par la minuterie du pont (`market_watch.tick`, rythme très bas), une seule à la fois."""

import argparse
import asyncio
import logging

from .. import market, market_cli, market_sites, market_watch
from . import rpc

log = logging.getLogger("ccs.bridge.market")


class MarketApi:
    def __init__(self, bridge, workspace=None, tick=None):
        self.bridge = bridge
        self._workspace = workspace or market.workspace_dir
        self._tick = tick or market_watch.tick
        self._watch = None
        self._searching = False
        bridge.add_handlers({
            "market.workspace": self.workspace, "market.search": self.search, "market.item": self.item,
            "market.alerts": self.alerts, "market.alert_add": self.alert_add,
            "market.alert_set": self.alert_set, "market.alert_remove": self.alert_remove})
        bridge.tick_hooks.append(self.watch_pass)
        bridge.restart_checks.append(self.watching)      # ne pas couper un passage en cours

    async def workspace(self, _conn, _params):
        d = await asyncio.to_thread(market.workspace, self._workspace())
        return {"cwd": str(d)}

    # ---- alertes ---------------------------------------------------------------------------

    def watching(self):
        return self._watch is not None and not self._watch.done()

    async def watch_pass(self):
        """Chaque minute : lance le passage dans un fil (Facebook prend plusieurs minutes) sans
        retenir la minuterie du pont."""
        if not self.watching():
            self._watch = asyncio.create_task(self._pass())

    async def _pass(self):
        try:
            found = await asyncio.to_thread(self._tick)
        except Exception:  # noqa: BLE001 — une panne ne doit pas arrêter les passages suivants
            log.exception("alertes Market")
            return
        for a, hits in found or []:
            await self.bridge.broadcast("notice", {"text": f"Market, {a['query']} : {market_watch.line(hits[0])}"
                                                   + (f" (+{len(hits) - 1})" if len(hits) > 1 else "")})

    @staticmethod
    async def _do(fn, *args):
        try:
            return await asyncio.to_thread(fn, *args)
        except market.MarketError as e:
            raise rpc.RpcError("invalide", str(e)) from None

    @staticmethod
    def _id(params):
        if not isinstance(params.get("id"), str):
            raise rpc.RpcError("invalide", "Alerte manquante.")
        return params["id"]

    async def alerts(self, _conn, _params):
        return await asyncio.to_thread(market_watch.overview)

    async def alert_add(self, _conn, params):
        def work():
            a = market_watch.add(params.get("query"), params.get("any") or (), params.get("none") or (),
                                 params.get("min"), params.get("max"), params.get("sites"))
            return market_watch.first_pass(a["id"])
        return await self._do(work)

    async def alert_set(self, _conn, params):
        return market_watch.public(await self._do(market_watch.set_active, self._id(params), bool(params.get("active"))))

    async def alert_remove(self, _conn, params):
        await self._do(market_watch.remove, self._id(params))
        return {"ok": True}

    # ---- comparateur -----------------------------------------------------------------------

    async def search(self, _conn, params):
        query = str(params.get("query") or "").strip()[:100]
        if not market_sites.words(query):
            raise rpc.RpcError("invalide", "Donne au moins un mot à chercher.")
        if self._searching:                  # un seul Chrome à la fois
            raise rpc.RpcError("occupe", "Une recherche est déjà en cours.")
        self._searching = True

        def work():
            args = argparse.Namespace(query=query, min=market_watch._price(params.get("min"), "minimum"),
                                      max=market_watch._price(params.get("max"), "maximum"), city=None, limit=None,
                                      site=",".join(params.get("sites") or []) or None)
            errors = []
            cards = market_cli.search(args, market, market_sites, errors.append)
            # Facebook ajoute des annonces sans rapport : même tri que les autres sites
            cards = market_sites.select(cards, query, args.min, args.max)
            items = [i for i in market_watch.compare(cards) if i["price"] is None  # prix en milliers corrigés
                     or not ((args.min and i["price"] < args.min) or (args.max and i["price"] > args.max))]
            return {"items": items, "errors": errors}
        try:
            return await self._do(work)
        finally:
            self._searching = False

    async def item(self, _conn, params):
        url = params.get("url")
        if not isinstance(url, str) or len(url) > 1000:
            raise rpc.RpcError("invalide", "Annonce manquante.")
        return await self._do(lambda: market_sites.item(url) if market_sites.site_for(url)
                              else market.run(lambda fb: fb.item(url)))
