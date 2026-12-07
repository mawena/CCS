"""Modèles de chat (phase 75), pour le web et les applis : `templates.*`.

Un modèle enregistre ce qu'on choisit en ouvrant un chat, pour le relancer d'un geste :

  {"id": "a1b2c3d4", "name": "Point du matin", "message": "Fais le point",
   "cwd": "~/Work/perso/CCS", "machine": "", "account": "",
   "options": {"model": "", "effort": "", "rights": "manual", "provider": ""}}

- `message` : premier message envoyé à Claude ("" : aucun) ;
- `cwd` : dossier du projet (absolu ou commençant par « ~ ») ;
- `machine` : id de la machine du réseau ("" : ce serveur) ;
- `account` : profil Claude sur lequel basculer avant d'ouvrir ("" : le compte actif) ;
- `options` : les mêmes que `chat.open` (`model`, `effort`, `rights`, `provider`).

Méthodes (toutes traitées sur le serveur, même quand une autre machine est pilotée) :

  templates.list                     → {"templates": [modèle…]}  (triés par nom)
  templates.save {template}          → {"template": modèle, "templates": [...]}
        création si `id` absent ou inconnu, mise à jour sinon
  templates.delete {id}              → {"templates": [...]}
  templates.start {id, overrides?}   → {"chat_id", "cwd", "project", "machine", "local", "sent"}
        `overrides` : mêmes champs qu'un modèle, appliqués pour ce lancement seulement ;
        `machine` vaut "" quand le chat est ouvert sur ce serveur.

Erreurs : « invalide » (champ refusé, compte inconnu), « introuvable » (id ou machine inconnus,
machine hors ligne), « interne » (bascule de compte ratée).
"""

import asyncio
import secrets
import threading

from .. import core
from . import rpc

VERSION = 1
MAX_TEMPLATES = 100
MAX_NAME = 80
MAX_MESSAGE = 20000
MAX_FIELD = 400
OPTION_KEYS = ("model", "effort", "rights", "provider")
FIELDS = ("name", "message", "cwd", "machine", "account", "options")
_lock = threading.Lock()


def path():
    return core.ccs_dir("state") / "modeles-chat.json"


def load():
    """Modèles enregistrés (les entrées abîmées sont ignorées), triés par nom."""
    raw = core.load_json(path()).get("templates")
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            out.append(clean(item, keep_id=True))
        except ValueError:
            continue
    out.sort(key=lambda t: t["name"].casefold())
    return out


def _write(templates):
    core.atomic_write_json(path(), {"version": VERSION, "templates": templates})


def _text(value, label, limit, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(f"{label} invalide.")
    value = value.strip() if label != "Message" else value
    if required and not value.strip():
        raise ValueError(f"{label} manquant.")
    if len(value) > limit:
        raise ValueError(f"{label} trop long ({limit} caractères au plus).")
    return value


def clean(raw, keep_id=False):
    """Modèle validé et normalisé ; ValueError (message en français) sinon."""
    if not isinstance(raw, dict):
        raise ValueError("Modèle invalide.")
    cwd = _text(raw.get("cwd"), "Dossier", MAX_FIELD, required=True)
    if not cwd.startswith(("/", "~")):
        raise ValueError("Dossier invalide : chemin absolu ou commençant par « ~ » attendu.")
    opts = raw.get("options")
    if opts is not None and not isinstance(opts, dict):
        raise ValueError("Options invalides.")
    options = {}
    for key in OPTION_KEYS:
        value = (opts or {}).get(key)
        options[key] = _text(value, f"Option {key}", MAX_FIELD)
    options["rights"] = options["rights"] or "manual"
    out = {"id": "",
           "name": _text(raw.get("name"), "Nom", MAX_NAME, required=True),
           "message": _text(raw.get("message"), "Message", MAX_MESSAGE),
           "cwd": cwd,
           "machine": _text(raw.get("machine"), "Machine", MAX_FIELD),
           "account": _text(raw.get("account"), "Compte", MAX_FIELD),
           "options": options}
    if keep_id:
        tid = raw.get("id")
        if not isinstance(tid, str) or not tid.strip():
            raise ValueError("Identifiant invalide.")
        out["id"] = tid.strip()[:40]
    return out


def save(raw):
    """Crée ou met à jour (par `id`) ; renvoie (modèle enregistré, liste)."""
    template = clean(raw)
    tid = raw.get("id") if isinstance(raw.get("id"), str) else ""
    with _lock:
        templates = load()
        known = {t["id"] for t in templates}
        if tid and tid in known:
            template["id"] = tid
            templates = [template if t["id"] == tid else t for t in templates]
        else:
            if len(templates) >= MAX_TEMPLATES:
                raise ValueError(f"Trop de modèles ({MAX_TEMPLATES} au plus).")
            template["id"] = _new_id(known)
            templates.append(template)
        templates.sort(key=lambda t: t["name"].casefold())
        _write(templates)
    return template, templates


def delete(tid):
    with _lock:
        templates = load()
        left = [t for t in templates if t["id"] != tid]
        if len(left) == len(templates):
            raise LookupError("Modèle inconnu.")
        _write(left)
    return left


def get(tid):
    for t in load():
        if t["id"] == tid:
            return t
    raise LookupError("Modèle inconnu.")


def merged(template, overrides):
    """Modèle avec les champs de `overrides` (pour un lancement), revalidé."""
    if overrides is None:
        return template
    if not isinstance(overrides, dict):
        raise ValueError("Changements invalides.")
    raw = dict(template)
    for key in FIELDS:
        if key in overrides:
            raw[key] = overrides[key]
    if isinstance(overrides.get("options"), dict):
        raw["options"] = dict(template["options"], **overrides["options"])
    out = clean(raw)
    out["id"] = template["id"]
    return out


def _new_id(known):
    while True:
        tid = secrets.token_hex(4)
        if tid not in known:
            return tid


class TemplatesApi:
    def __init__(self, bridge):
        self.bridge = bridge
        bridge.add_handlers({"templates.list": self.list, "templates.save": self.save,
                             "templates.delete": self.delete, "templates.start": self.start})

    @staticmethod
    async def _run(fn, *args):
        try:
            return await asyncio.to_thread(fn, *args)
        except LookupError as e:
            raise rpc.RpcError("introuvable", str(e)) from None
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None

    async def list(self, _conn, _params):
        return {"templates": await asyncio.to_thread(load)}

    async def save(self, _conn, params):
        template, templates = await self._run(save, params.get("template"))
        return {"template": template, "templates": templates}

    async def delete(self, _conn, params):
        tid = params.get("id")
        if not isinstance(tid, str) or not tid:
            raise rpc.RpcError("invalide", "Identifiant manquant.")
        return {"templates": await self._run(delete, tid)}

    async def start(self, conn, params):
        """Ouvre le chat du modèle (comme `chat.open`) puis envoie le message de départ."""
        tid = params.get("id")
        if not isinstance(tid, str) or not tid:
            raise rpc.RpcError("invalide", "Identifiant manquant.")
        template = await self._run(get, tid)
        t = await self._run(merged, template, params.get("overrides"))
        pilot = getattr(self.bridge, "hubs", {}).get("pilot")
        if pilot is None:
            raise rpc.RpcError("introuvable", "Ouverture de chat indisponible sur ce pont.")
        machine = await self._machine(pilot, t["machine"])
        if t["account"]:
            await self._switch(pilot, machine, t["account"])
        options = {k: v for k, v in t["options"].items() if v}
        res = await pilot._start_on(conn, machine, t["cwd"], t["message"] or None, options)
        local = bool(machine.get("local"))
        return {"chat_id": res.get("chat_id"), "cwd": res.get("cwd"), "project": res.get("project"),
                "machine": "" if local else machine["id"], "local": local,
                "sent": bool(res.get("sent"))}

    @staticmethod
    async def _machine(pilot, wanted):
        """Machine du modèle : "" ou la machine locale → ici ; sinon id exact, en ligne."""
        machines = await pilot._machine_list()
        here = next(m for m in machines if m.get("local"))
        if not wanted or wanted == here.get("id"):
            return here
        for m in machines:
            if m.get("id") == wanted:
                if not m.get("online"):
                    raise rpc.RpcError("introuvable", f"Machine « {wanted} » hors ligne.")
                return m
        raise rpc.RpcError("introuvable", f"Machine « {wanted} » inconnue.")

    async def _switch(self, pilot, machine, account):
        """Bascule sur le compte du modèle s'il n'est pas déjà actif (sur la machine visée)."""
        if machine.get("local"):
            active = await asyncio.to_thread(core.active_profile_name)
            if active == account:
                return
            res = await self.bridge.accounts_switch(None, {"name": account})
        else:
            state = await pilot._call(machine["id"], "accounts.state")
            if state.get("active") == account:
                return
            res = await pilot._call(machine["id"], "accounts.switch", name=account)
        if not res.get("ok"):
            raise rpc.RpcError("interne", f"Bascule sur le compte « {account} » impossible.")
