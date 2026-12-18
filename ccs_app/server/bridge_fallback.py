"""Secours quand Claude est plein (phase 73), pour le web et les applis : `fallback.*`.

Chaîne de secours `limit_resume.fallback_chain` (IA gratuites d'abord, API payante en dernier) :
état de chaque maillon, réordonner, remettre un maillon épuisé à prêt, enregistrer la clé d'une
IA gratuite, revenir à l'ordre recommandé. Toutes les méthodes renvoient le même état :

  {"enabled": bool, "chain": [{"link", "name", "label", "free", "state", "until", "key_url"}],
   "choices": [{"name", "label", "free", "key_url"}], "recommended": [noms]}

`recommended` : chaîne par défaut (toutes les IA gratuites, de la plus performante à la moins
performante, puis l'API payante) ; `key_url` : page où créer la clé (ou null).

`state` : « pret », « epuise » (quota gratuit, jusqu'à `until`) ou « sans_cle » (sans accent
dans le JSON). `link` est le maillon tel qu'écrit ; `name` le fournisseur résolu (« api » peut
devenir « api-2 »). Liste vide : secours désactivé.
"""

import asyncio

from .. import api_key, free_quota, limit_resume, providers, settings
from . import rpc

# états de limit_resume.chain_status → JSON des appareils (sans accent)
STATES = {"prêt": "pret", "épuisé": "epuise", "sans clé": "sans_cle"}
MAX_LINKS = 20


def _choices(known):
    """Fournisseurs utilisables comme maillon : gratuits d'abord, puis les autres ; « api »
    seul pour les profils API (il prend lui-même le premier profil prêt : api, api-2…)."""
    try:
        api_names = set(api_key.names()) - {limit_resume.AUTO_FALLBACK}
    except Exception:
        api_names = set()
    out = [{"name": n, "label": p.label, "free": bool(p.free), "key_url": p.key_url,
            "_rank": p.rank if p.rank is not None else 1000}
           for n, p in known.items() if n not in api_names and p.engine in ("claude", "codex")]
    out.sort(key=lambda c: (not c["free"], c["name"] == limit_resume.AUTO_FALLBACK, c["_rank"],
                            c["label"].casefold()))
    for c in out:
        del c["_rank"]
    return out


def state(now=None):
    """État complet renvoyé par les quatre méthodes."""
    known = providers.load()
    chain = limit_resume.config(settings.load_settings())["chain"]
    links = []
    for link, name, st, until in limit_resume.chain_status(chain, now):
        p = known.get(name) or known.get(link)
        links.append({"link": link, "name": name or link, "label": p.label if p else link,
                      "free": bool(p and p.free), "state": STATES.get(st, "sans_cle"),
                      "until": float(until) if until else None,
                      "key_url": p.key_url if p else None})
    return {"enabled": bool(chain), "chain": links, "choices": _choices(known),
            "recommended": list(limit_resume.default_chain())}


def save_chain(names):
    """Valide et enregistre `limit_resume.fallback_chain` ; ValueError (message en français)."""
    if not isinstance(names, list) or len(names) > MAX_LINKS:
        raise ValueError("Chaîne de secours invalide.")
    allowed = {c["name"] for c in _choices(providers.load())}
    chain = []
    for item in names:
        name = item.strip().casefold() if isinstance(item, str) else ""
        if name not in allowed:
            raise ValueError(f"Fournisseur inconnu : {item}.")
        if name in chain:
            raise ValueError(f"« {name} » est déjà dans la chaîne.")
        chain.append(name)
    s = settings.load_settings()
    cfg = s.get("limit_resume")
    s["limit_resume"] = {**(cfg if isinstance(cfg, dict) else {}), "fallback_chain": chain}
    settings.save_settings(s)


def reset():
    limit_resume.reset_chain()


def clear(name):
    if name not in providers.load():
        raise ValueError("Fournisseur inconnu.")
    free_quota.clear(name)


def save_key(name, key):
    """Clé d'une IA gratuite, comme `ccs provider key` (droits 600)."""
    p = providers.load().get(name)
    if p is None or not p.free:
        raise ValueError("Seule la clé d'une IA gratuite s'enregistre ici.")
    if not key.strip():
        raise ValueError("Colle la clé.")
    providers.save_key(name, key)


class FallbackApi:
    def __init__(self, bridge):
        self.bridge = bridge
        bridge.add_handlers({"fallback.state": self.get, "fallback.set": self.set,
                             "fallback.clear": self.clear, "fallback.key": self.key,
                             "fallback.reset": self.reset})

    @staticmethod
    async def _run(fn=None, *args):
        def work():
            if fn is not None:
                fn(*args)
            return state()
        try:
            return await asyncio.to_thread(work)
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None

    @staticmethod
    def _name(params):
        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            raise rpc.RpcError("invalide", "Fournisseur manquant.")
        return name.strip().casefold()

    async def get(self, _conn, _params):
        return await self._run()

    async def set(self, _conn, params):
        chain = params.get("chain")
        if not isinstance(chain, list):
            raise rpc.RpcError("invalide", "Chaîne de secours manquante.")
        return await self._run(save_chain, chain)

    async def clear(self, _conn, params):
        return await self._run(clear, self._name(params))

    async def key(self, _conn, params):
        key = params.get("key")
        if not isinstance(key, str) or not key.strip():
            raise rpc.RpcError("invalide", "Colle la clé.")
        return await self._run(save_key, self._name(params), key)

    async def reset(self, _conn, _params):
        return await self._run(reset)
