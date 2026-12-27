"""Interroger toutes les machines depuis le bureau (recherche globale, journal), comme `fanout.js`.

Ce PC est lu directement, donc même hors ligne ; le serveur CCS et les autres machines, par le pont du
serveur (`machines.*`, qui borne le délai de chacune), chacune dans son fil : une machine éteinte ou
lente ne retient rien. Sans GTK : `deliver` ramène chaque réponse dans le fil de l'interface.
"""

import asyncio
import threading
from dataclasses import dataclass

from . import action_log, audio

ATTENTE, OK, ERREUR = "attente", "ok", "erreur"
SERVEUR = ""


@dataclass(frozen=True)
class Cible:
    id: str           # « » : le serveur CCS
    nom: str
    ici: bool = False


def _ici(method, params):
    from .server.bridge_search import SearchApi
    api = SearchApi()
    run = {"search": api.local, "search_task": api.task, "journal": api.journal}[method]
    return asyncio.run(run(None, params))


def _serveur_ici():
    """Ce PC est-il le serveur CCS ? (son pont répond sur un socket local)"""
    try:
        return isinstance(audio.server_transport(), audio.ServerSocketTransport)
    except audio.AudioError:
        return False


class Parc:
    def __init__(self, call=None, here=None, server_here=None, host=None, thread=None):
        self.call = call or audio.call
        self.here = here or _ici
        self.server_here = server_here or _serveur_ici
        self.host = (host or action_log.host()).lower()
        self.thread = thread or (lambda fn: threading.Thread(target=fn, daemon=True).start())

    def demander(self, cible, method, params):
        if cible.ici:
            return self.here(method, params)
        return self.call(f"machines.{method}", **params, machine=cible.id)

    def interroger(self, method, params, update, deliver=lambda fn: fn()):
        """`update(cible, état, valeur)` : ATTENTE, puis OK (réponse) ou ERREUR (texte)."""
        def dire(cible, etat, valeur=None):
            deliver(lambda: update(cible, etat, valeur))

        def une(cible):
            dire(cible, ATTENTE)

            def work():
                try:
                    r = self.demander(cible, method, params)
                except Exception as e:  # noqa: BLE001 — montré à côté du nom de la machine
                    dire(cible, ERREUR, str(e) or "Erreur inattendue.")
                else:
                    dire(cible, OK, r)
            self.thread(work)

        def autres():
            if not self.server_here():
                une(Cible(SERVEUR, "Serveur CCS"))
            try:
                machines = self.call("machines.list").get("machines") or []
            except Exception:  # noqa: BLE001 — serveur injoignable : déjà dit sur sa ligne
                return
            for m in machines:
                noms = {str(m.get(k) or "").lower() for k in ("host", "name", "id")}
                if m.get("local") or m.get("shared_by") or self.host in noms:
                    continue
                cible = Cible(m["id"], m.get("name") or m["id"])
                if not m.get("online"):
                    dire(cible, ERREUR, "hors ligne")
                elif not (m.get("tunnel") or m.get("mesh_ip")):
                    dire(cible, ERREUR, "sans SSH")
                else:
                    une(cible)
        une(Cible(SERVEUR if self.server_here() else self.host, "Ce PC", ici=True))
        self.thread(autres)


def ranger(reponses):
    """Réponses {Cible: (état, valeur)} : ce PC, le serveur, puis les autres par nom."""
    return sorted(reponses.items(), key=lambda kv: (not kv[0].ici, kv[0].id != SERVEUR, kv[0].nom))


def fichiers(hits):
    """Lignes trouvées, groupées par fichier : [(chemin complet, [hits])]."""
    out = {}
    for h in hits:
        out.setdefault(f"{h['root']}/{h['path']}", []).append(h)
    return list(out.items())


def compte(r):
    return len(r.get("conversations") or []) + len(fichiers(r.get("files") or [])) + len(r.get("tasks") or [])
