"""Serveur CCS ajouté d'office sur un PC accepté dans le réseau maillé, sans mot de passe ni code.

Le PC a besoin d'un jeton d'application pour joindre CCS (Pilotage, Son, sessions du serveur). D'habitude
il l'obtient par « Ajouter un serveur ». Un PC accepté depuis CCS le reçoit avec les comptes
(`mesh_accounts` : appareil reconnu par `tailscale whois`, échange chiffré par WireGuard).

- Sur le VPS, `ccs-auth` ne crée ce jeton que pour un super-administrateur, reconnu par le noyau
  (SO_PEERCRED sur `/run/ccs/pc.sock`), jamais par ce que la demande déclare.
- Un seul jeton par PC : en demander un autre révoque le précédent. « Arrêter » (page Réseau) ou
  retirer l'appareil le révoque aussi. Il figure dans la liste des appareils, comme les autres.
- Sur le PC, rien si un serveur est déjà réglé. Un serveur retiré à la main ne revient pas.
"""

import hashlib
import json
import os
import socket

from . import mesh_pilot, settings
from .remote import servers
from .server import paths

TIMEOUT_S = 10


class ServerError(Exception):
    pass


def token_id(token):
    """Identifiant public d'un jeton (celui de la liste des appareils)."""
    return hashlib.sha256(token.encode()).hexdigest()[:12]


# ------------------------------------------------------------------ côté VPS

def ask(method, **params):
    """Une demande à `ccs-auth`, sur la socket réservée à l'utilisateur qui appelle."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(TIMEOUT_S)
            s.connect(str(paths.pc_socket()))
            s.sendall(json.dumps({"id": 1, "method": method, "params": params}).encode() + b"\n")
            with s.makefile("rb") as f:
                r = json.loads(f.readline(64 * 1024) or b"{}")
    except (OSError, ValueError) as e:
        raise ServerError(f"ccs-auth injoignable ({type(e).__name__})") from None
    if "result" not in r:
        raise ServerError(str((r.get("error") or {}).get("message") or "réponse vide"))
    return r["result"]


def grant(entry, name, held):
    """Serveur à donner au PC `name` ({url, user, token}), ou None s'il a déjà le bon jeton.
    `held` : identifiant du jeton qu'il détient (« » : aucun). Note le nouveau dans `entry`."""
    if not isinstance(held, str):
        raise ServerError("demande invalide")
    old = entry.get("token")
    if held and held == old:
        return None
    out = ask("pc_token", name=name, replace=old or "")
    entry["token"] = token_id(out["token"])
    return out


def revoke(entry):
    """Révoque le jeton d'un PC refusé ou retiré."""
    if entry.get("token"):
        ask("pc_revoke", token_id=entry["token"])
        entry.pop("token", None)


# ------------------------------------------------------------------ côté PC

def _config(s):
    cfg = s.get("network")
    return cfg if isinstance(cfg, dict) else {}


def offer():
    """Identifiant du jeton reçu d'office, « » pour en demander un, None pour ne rien demander."""
    s = settings.load_settings()
    if not mesh_pilot.wanted(s) or os.getuid() == 0:
        return None
    mine, known = _config(s).get("server"), servers.load()
    if mine:
        entry = next((k for k in known if k.name == mine), None)
        return token_id(entry.token) if entry else None      # retiré à la main : on n'y revient pas
    return None if known else ""


def receive(data):
    """Enregistre le serveur donné par le VPS ; renvoie son nom."""
    values = {k: data.get(k) for k in ("url", "user", "token")} if isinstance(data, dict) else {}
    if not values or not all(isinstance(v, str) and v for v in values.values()):
        raise ValueError("serveur illisible")
    url = servers.normalize_url(values["url"])
    server = servers.Server(servers._name_for(url), url, values["user"], values["token"])
    s = settings.load_settings()
    s["network"] = {**_config(s), "server": server.name}
    settings.save_settings(s)
    servers.add(server)
    return server.name
