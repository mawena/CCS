"""Accès temporaire au réseau maillé : une machine y reste tant que la page de CCS est ouverte.

La page demande une clé jetable (un seul appareil, éphémère), à donner à `web/temporaire.sh` sur la
machine. L'accès tient à la connexion de la page : fermée depuis plus de `GRACE_S`, la clé est annulée
et l'appareil supprimé du réseau, ce qui arrête aussi le script. Un rechargement ou une coupure
passagère reprend l'accès avant ce délai.

Les accès en cours sont notés sur disque : après un redémarrage du pont, ceux que leur page ne
reprend pas sont retirés. La machine n'est jamais « acceptée » : elle ne reçoit aucun compte.
"""

import asyncio
import logging
import secrets
import time

from . import core, network

log = logging.getLogger(__name__)

GRACE_S = 30
RESTART_GRACE_S = 90      # après un redémarrage, laisser aux pages le temps de se reconnecter
TICK_S = 5
KEY_TTL_S = 10 * 60
MAX_OPEN = 5


class TempAccess:
    def __init__(self, run=None, path=None, clock=time.monotonic, now=time.time):
        self._run = run
        self.path = path or core.ccs_dir("state") / "reseau-temporaire.json"
        self.clock, self.now = clock, now
        self.items = {k: v for k, v in core.load_json(self.path).items()
                      if isinstance(v, dict) and v.get("key_id")}
        self.pages = {}                 # accès → connexions des pages qui le tiennent
        self.deadlines = {k: clock() + RESTART_GRACE_S for k in self.items}
        self._task = None
        self._stopping = {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        core.atomic_write_json(self.path, self.items)

    def watch(self):
        """Lance la surveillance s'il y a des accès à suivre (dans la boucle du pont)."""
        if self.items and (self._task is None or self._task.done()):
            self._task = asyncio.get_running_loop().create_task(self._loop())

    async def _loop(self):
        while self.items:
            await self.sweep()
            await asyncio.sleep(TICK_S)

    async def sweep(self):
        for sid in [k for k, t in self.deadlines.items() if t <= self.clock()]:
            try:
                await self.stop(sid)
            except network.NetworkError as e:       # headscale muet : nouvel essai au tour suivant
                log.warning("accès temporaire non retiré : %s", e)

    def _hold(self, sid, conn):
        self.pages.setdefault(sid, set()).add(conn)
        self.deadlines.pop(sid, None)

    def forget(self, conn):
        """Page fermée ou coupée : le délai de grâce commence."""
        for sid, conns in self.pages.items():
            if conn in conns:
                conns.discard(conn)
                if not conns and sid in self.items:
                    self.deadlines[sid] = self.clock() + GRACE_S

    async def start(self, conn, name=None):
        if len(self.items) >= MAX_OPEN:
            raise network.NetworkError(f"Déjà {MAX_OPEN} accès temporaires ouverts : ferme une page.")
        name = name or f"temp-{secrets.token_hex(2)}"
        key_id, key = await asyncio.to_thread(network.temp_key, KEY_TTL_S, self._run)
        sid = secrets.token_urlsafe(12)
        self.items[sid] = {"key_id": key_id, "name": name, "expires_at": self.now() + KEY_TTL_S, "joined": False}
        self._hold(sid, conn)
        if getattr(conn, "closed", False):          # page fermée pendant la création de la clé
            self.forget(conn)
        self._save()
        self.watch()
        return {"id": sid, "key": key, "name": name, "expires_at": self.items[sid]["expires_at"]}

    async def state(self, conn, sid):
        """État vu par la page, qui reprend l'accès au passage : waiting, online, offline, expired ou ended."""
        if sid not in self.items or sid in self._stopping:
            return {"state": "ended"}
        self._hold(sid, conn)
        node = await asyncio.to_thread(network.node_of_key, self.items[sid]["key_id"], self._run)
        item = self.items.get(sid)
        if item is None:
            return {"state": "ended"}
        out = {"name": item["name"], "expires_at": item["expires_at"]}
        if node:
            if not item["joined"]:
                item["joined"] = True
                self._save()
            return {**out, "state": "online" if node["online"] else "offline",
                    "name": node["name"], "ip": next(iter(node["ips"]), "")}
        if item["joined"] or self.now() > item["expires_at"]:    # partie d'elle-même, ou clé jamais utilisée
            await self.stop(sid)
            return {**out, "state": "ended" if item["joined"] else "expired"}
        return {**out, "state": "waiting"}

    async def stop(self, sid):
        """Annule la clé puis retire l'appareil ; l'accès n'est oublié qu'une fois tout retiré."""
        if sid not in self.items:
            return
        task = self._stopping.get(sid)
        if task is None:
            task = self._stopping[sid] = asyncio.ensure_future(self._remove(sid))
        await asyncio.shield(task)

    async def _remove(self, sid):
        try:
            await asyncio.to_thread(network.drop_key, self.items[sid]["key_id"], self._run)
        except network.NetworkError:
            self.deadlines[sid] = self.clock() + TICK_S
            raise
        finally:
            self._stopping.pop(sid, None)
        self.items.pop(sid, None)
        self.pages.pop(sid, None)
        self.deadlines.pop(sid, None)
        self._save()
