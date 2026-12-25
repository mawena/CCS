"""Coffre-fort de secrets (phase 87), côté pont : le gardien du coffre ouvert, son socket
(`$XDG_RUNTIME_DIR/ccs/coffre.sock`, pair vérifié par SO_PEERCRED), ses méthodes et événements.

Méthodes :
    coffre.status {}              {initialise, ouvert, expire_a, restant, nb, permanent, demande}
    coffre.creer {maitre}         {ok, error?}
    coffre.ouvrir {maitre, id?}   {ok, error?} ; error "maitre" si le mot de passe est refusé
    coffre.refuser {id}           {ok} : refuse la demande en cours (ouverture ou valeur)
    coffre.fournir {id, valeur, identifiant?}   {ok, error?} : donne la valeur demandée, rangée
                                  dans le coffre sous le nom de la demande
    coffre.permanent {actif}      {ok, error?} : mode permanent (coffre ouvert requis)
    coffre.fermer {}              {had}
    coffre.lister {}              {entrees: [...]} sans aucune valeur ; error "ferme" si fermé
    coffre.ajouter {nom, type, identifiant?, valeur, note?}   {ok, error?} (remplace si le nom existe)
    coffre.supprimer {nom}        {ok}
    coffre.reveler {nom}          {valeur} (journalisé « revele », source web)
    coffre.journal {limite?}      {journal: [...]}, plus récent d'abord
    coffre.changer {ancien, nouveau}   {ok, error?} (nouveau sel)
Événements :
    coffre.ask {id, noms, commande, expires_at}   une commande attend l'ouverture du coffre
    coffre.ask {…, type: "valeur", nom, source, entree, note}   une entrée manque : sa valeur est
                                  demandée aux appareils (jamais dans un événement ni un avis)
    coffre.resolved {id, ok}
    coffre.used {nom, commande, source, at}
    coffre.unlocked {expires_at}
    coffre.locked {reason}        expired, fermer, revoke, stop
    coffre.changed {}

Ops du socket (une ligne JSON) : status, get {noms, commande, source, demander?, type?} (réponse :
une ligne `{"ok": true, "noms": [...], "tailles": [...]}` puis les valeurs brutes à la suite),
demander {nom, type, commande, source, note?} (range la valeur sans la rendre), add, list,
delete, lock, watch, et `rpc {methode, params}` par lequel un pont relais transmet `coffre.*` au
pont qui tient le coffre. Jamais un secret dans un journal, une exception, un événement ou un avis.

Intégration `ccs root` : quand le gardien root demande le mot de passe (`root.ask`) alors que le
coffre est ouvert et contient `root@<machine>` ou `root`, le pont répond seul (vérifié par sudo).
"""

import asyncio
import json
import logging
import secrets
import threading
import time

from .. import coffre, distant, phone, phone_reply, root_keeper, settings
from . import rpc

log = logging.getLogger("ccs.coffre")

KEEP_S = 3600
ASK_TIMEOUT_S = coffre.ASK_TIMEOUT_S
RELAY_RETRY_S = 2
MAX_NOMS = 16


def _maitre_ok(value):
    return isinstance(value, str) and value != ""


class _Demande:
    def __init__(self, rid, noms, commande, source, expires_at, future, type_="ouvrir",
                 entree="motdepasse", note=""):
        self.type = type_               # "ouvrir" (mot de passe maître) ou "valeur" (entrée absente)
        self.entree = entree            # type de l'entrée à créer
        self.note = note
        self.id = rid
        self.noms = noms
        self.commande = commande
        self.source = source
        self.expires_at = expires_at
        self.future = future
        self.timer = None

    def data(self):
        d = {"id": self.id, "noms": list(self.noms), "commande": self.commande,
             "expires_at": self.expires_at}
        if self.type == "valeur":
            d.update(type="valeur", nom=self.noms[0], source=self.source, entree=self.entree,
                     note=self.note)
        return d


class Gardien:
    """Le coffre ouvert (ou non) et la demande d'ouverture en cours. Dans la boucle du pont.
    `listeners` : fonctions `(événement, données)`, qui peuvent rendre une coroutine."""

    def __init__(self, clock=time.time, keep_s=KEEP_S, ask_timeout=ASK_TIMEOUT_S, path=None,
                 journal=None, n=coffre.SCRYPT_N):
        self.clock = clock
        self.keep_s = keep_s
        self.ask_timeout = ask_timeout
        self.path = path
        self.journal_path = journal
        self.n = n
        self.listeners = []
        self.coffre = None
        self._expires_at = 0.0
        self._expiry = None
        self._demande = None

    # ---- événements, journal --------------------------------------------------------

    def _emit(self, event, data):
        for fn in list(self.listeners):
            try:
                res = fn(event, dict(data))
                if asyncio.iscoroutine(res):
                    asyncio.ensure_future(res)
            except Exception as e:  # noqa: BLE001
                log.warning("coffre : diffusion de %s impossible (%s)", event, type(e).__name__)

    def journaliser(self, nom, action, commande=None, source=None):
        return coffre.journaliser(nom, action, commande, source, at=self.clock(),
                                  path=self.journal_path)

    # ---- état -------------------------------------------------------------------------

    def ouvert(self):
        """Vrai si le coffre est ouvert ; le ferme s'il a expiré."""
        if self.coffre is not None and self.clock() >= self._expires_at:
            self.fermer("expired")
        return self.coffre is not None

    def busy(self):
        return self._demande is not None

    def initialise(self):
        return coffre.initialise(self.path)

    def status(self):
        ouvert = self.ouvert()
        d = self._demande
        return {"initialise": self.initialise(), "ouvert": ouvert,
                "expire_a": self._expires_at if ouvert and self._expires_at != float("inf") else None,
                "restant": (0 if not ouvert else None if self._expires_at == float("inf")
                            else max(0, int(self._expires_at - self.clock()))),
                "nb": len(self.coffre) if ouvert else None,
                "permanent": bool(ouvert and self.coffre.permanent),
                "demande": d.data() if d is not None else None}

    def _set_open(self, c):
        if self.coffre is not None and self.coffre is not c:
            self.coffre.fermer()
        if self._expiry is not None:
            self._expiry.cancel()
            self._expiry = None
        self.coffre = c
        if c.permanent:                   # mode permanent : ouvert jusqu'à « Fermer » ou l'arrêt
            self._expires_at = float("inf")
            log.info("coffre : ouvert (mode permanent)")
        else:
            self._expires_at = self.clock() + self.keep_s
            try:
                self._expiry = asyncio.get_running_loop().call_later(self.keep_s, self._expire, c)
            except RuntimeError:
                self._expiry = None
            log.info("coffre : ouvert pour %d s", self.keep_s)
        self._emit("coffre.unlocked", {"expires_at": None if c.permanent else self._expires_at})
        d = self._demande
        if d is not None and d.type == "ouvrir":
            self._finish(d, True)

    def _expire(self, c):
        self._expiry = None
        if self.coffre is c:
            self.fermer("expired")

    def fermer(self, reason="fermer"):
        """Ferme le coffre (clé et valeurs effacées). Vrai s'il était ouvert."""
        if self._expiry is not None:
            self._expiry.cancel()
            self._expiry = None
        c, self.coffre = self.coffre, None
        self._expires_at = 0.0
        if c is None:
            return False
        d = self._demande
        if d is not None and d.type == "valeur":     # la valeur n'aurait plus où aller
            self._finish(d, False)
        c.fermer()
        log.info("coffre : fermé (%s)", reason)
        self.journaliser(None, "ferme", source=reason)
        self._emit("coffre.locked", {"reason": reason})
        return True

    def close(self):
        d = self._demande
        if d is not None:
            self._finish(d, False)
        self.fermer("stop")

    # ---- mot de passe maître --------------------------------------------------------

    async def creer(self, maitre):
        if not _maitre_ok(maitre):
            return {"ok": False, "error": "court"}
        try:
            c = await asyncio.to_thread(coffre.Coffre.creer, maitre, self.n, self.path, self.clock)
        except coffre.CoffreError as e:
            return {"ok": False, "error": e.code}
        except OSError as e:
            log.warning("coffre : création impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        finally:
            maitre = None
        self.journaliser(None, "ouvert", source="creation")
        self._set_open(c)
        self._emit("coffre.changed", {})
        return {"ok": True}

    async def ouvrir(self, maitre, rid=None):
        if not _maitre_ok(maitre):
            return {"ok": False, "error": "maitre"}
        try:
            c = await asyncio.to_thread(coffre.Coffre.ouvrir, maitre, self.path, self.clock)
        except coffre.CoffreError as e:
            if e.code == "maitre":
                self.journaliser(None, "echec", source="ouverture")
            return {"ok": False, "error": e.code}
        except OSError as e:
            log.warning("coffre : ouverture impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        finally:
            maitre = None
        self.journaliser(None, "ouvert", source="web")
        self._set_open(c)
        return {"ok": True}

    async def ouvrir_auto(self):
        """Ouvre seul avec la clé d'appareil (mode permanent). Vrai si ouvert."""
        if self.ouvert():
            return True
        try:
            c = await asyncio.to_thread(coffre.Coffre.ouvrir_auto, self.path, self.clock)
        except coffre.CoffreError:
            return False
        except OSError as e:
            log.warning("coffre : ouverture automatique impossible (%s)", type(e).__name__)
            return False
        self.journaliser(None, "ouvert", source="permanent")
        self._set_open(c)
        return True

    def permanent(self, actif):
        """Active ou retire le mode permanent (coffre ouvert requis)."""
        if not self.ouvert():
            return {"ok": False, "error": "ferme"}
        try:
            if actif:
                self.coffre.activer_permanent()
            else:
                self.coffre.desactiver_permanent()
        except OSError as e:
            log.warning("coffre : mode permanent impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        self.journaliser(None, "permanent" if actif else "temporaire", source="web")
        self._set_open(self.coffre)
        self._emit("coffre.changed", {})
        return {"ok": True}

    async def changer(self, ancien, nouveau):
        if not _maitre_ok(ancien) or not _maitre_ok(nouveau):
            return {"ok": False, "error": "maitre"}
        if len(nouveau) < coffre.MIN_MAITRE:
            return {"ok": False, "error": "court"}

        def work(c):
            if c is not None and c.verifie(ancien):
                c.changer(nouveau)
                return c
            other = coffre.Coffre.ouvrir(ancien, self.path, self.clock)
            try:
                other.changer(nouveau)
            finally:
                other.fermer()
            return None

        try:
            await asyncio.to_thread(work, self.coffre if self.ouvert() else None)
        except coffre.CoffreError as e:
            if e.code == "maitre":
                self.journaliser(None, "echec", source="changement")
            return {"ok": False, "error": e.code}
        except OSError as e:
            log.warning("coffre : changement impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        finally:
            ancien = nouveau = None
        self._emit("coffre.changed", {})
        return {"ok": True}

    # ---- entrées ----------------------------------------------------------------------

    def lister(self):
        if not self.ouvert():
            return {"error": "ferme", "entrees": []}
        return {"entrees": self.coffre.lister()}

    def ajouter(self, nom, type_, valeur, identifiant=None, note=None, source="web",
                commande=None):
        if not self.ouvert():
            return {"ok": False, "error": "ferme"}
        try:
            self.coffre.ajouter(nom, type_ or "motdepasse", valeur, identifiant, note)
        except coffre.CoffreError as e:
            return {"ok": False, "error": e.code}
        except OSError as e:
            log.warning("coffre : enregistrement impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        finally:
            valeur = None
        self.journaliser(nom, "ajoute", commande, source)
        self._emit("coffre.changed", {})
        d = self._demande
        if d is not None and d.type == "valeur" and d.noms[0] == nom:
            self._finish(d, True)
        return {"ok": True}

    def fournir(self, rid, valeur, identifiant=None):
        """La valeur demandée, donnée par un appareil : rangée sous le nom de la demande."""
        d = self._demande
        if d is None or d.type != "valeur" or rid != d.id:
            return {"ok": False, "error": "introuvable"}
        if not isinstance(valeur, str) or not valeur:
            return {"ok": False, "error": "valeur"}
        return self.ajouter(d.noms[0], d.entree, valeur, identifiant, d.note, source="demande",
                            commande=d.commande)

    def supprimer(self, nom, source="web"):
        if not self.ouvert():
            return {"ok": False, "error": "ferme"}
        try:
            had = self.coffre.supprimer(nom)
        except OSError as e:
            log.warning("coffre : enregistrement impossible (%s)", type(e).__name__)
            return {"ok": False, "error": "disque"}
        if not had:
            return {"ok": False, "error": "inconnu"}
        self.journaliser(nom, "supprime", source=source)
        self._emit("coffre.changed", {})
        return {"ok": True}

    def reveler(self, nom):
        """Valeur en clair pour la page web (`bytearray`, à effacer) ; CoffreError."""
        if not self.ouvert():
            raise coffre.CoffreError("ferme")
        val = self.coffre.valeur(nom)
        self.journaliser(nom, "revele", source="web")
        return val

    def utilise(self, nom, commande, source):
        """Note un usage : compteur, journal, événement `coffre.used`."""
        if self.coffre is not None:
            self.coffre.marquer(nom)
        cmd = root_keeper.clean_command(commande)
        self.journaliser(nom, "utilise", cmd, source)
        self._emit("coffre.used", {"nom": nom, "commande": cmd, "source": source, "at": self.clock()})

    # ---- demandes des commandes -----------------------------------------------------

    def _new_demande(self, noms, commande, source, delai=None, **kw):
        loop = asyncio.get_running_loop()
        delai = self.ask_timeout if delai is None else delai
        d = _Demande(secrets.token_urlsafe(9), noms, commande, source,
                     self.clock() + delai, loop.create_future(), **kw)
        d.timer = loop.call_later(delai, self._timeout, d)
        self._demande = d
        log.info("coffre : demande %s envoyée aux appareils", d.id)
        self._emit("coffre.ask", d.data())
        return d

    def _timeout(self, d):
        if self._demande is d:
            log.info("coffre : demande %s sans réponse, abandonnée", d.id)
            self.journaliser(self._nom_demande(d), "refuse", d.commande, d.source)
            self._finish(d, False)

    @staticmethod
    def _nom_demande(d):
        return d.noms[0] if d.type == "valeur" else None

    def _finish(self, d, ok):
        if self._demande is not d:
            return
        self._demande = None
        if d.timer is not None:
            d.timer.cancel()
        if not d.future.done():
            d.future.set_result(ok)
        self._emit("coffre.resolved", {"id": d.id, "ok": ok})

    def refuser(self, rid):
        d = self._demande
        if d is None or rid != d.id:
            return {"ok": False, "error": "introuvable"}
        self.journaliser(self._nom_demande(d), "refuse", d.commande, d.source)
        self._finish(d, False)
        return {"ok": True}

    @staticmethod
    def _demandable(nom):
        """Un mot de passe root ne se demande pas ici : `ccs root` le vérifie par sudo."""
        return nom != "root" and not nom.startswith("root@")

    async def _ouvrir_par_demande(self, noms, commande, source):
        """Coffre fermé : demande d'ouverture aux appareils. Code d'erreur, ou None une fois ouvert."""
        if not self.ouvert():
            if not self.initialise():
                return "absent"
            d = self._demande or self._new_demande(noms, commande, source)
            ok = await asyncio.shield(d.future)
            if not ok or not self.ouvert():
                return "refuse"
        return None

    async def _demander_valeur(self, nom, commande, source, limite, entree, note):
        """Demande la valeur d'une entrée absente aux appareils, jusqu'à `limite` (horloge de la
        boucle). Une seule demande à la fois : les autres attendent leur tour. Code ou None."""
        loop = asyncio.get_running_loop()
        while True:
            if not self.ouvert():
                return "ferme"
            if nom in self.coffre:
                return None
            reste = limite - loop.time()
            if reste <= 0:
                return "refuse"
            d = self._demande
            if d is None:
                d = self._new_demande([nom], commande, source, reste, type_="valeur",
                                      entree=entree, note=note)
            mienne = d.type == "valeur" and d.noms[0] == nom
            done, _ = await asyncio.wait({d.future}, timeout=reste)
            if not done or (mienne and not d.future.result()):
                return "refuse"

    async def _completer(self, noms, commande, source, demander, entree, note=""):
        """Ouvre le coffre et, si `demander`, fait saisir les entrées absentes. Code ou None."""
        limite = asyncio.get_running_loop().time() + self.ask_timeout
        code = await self._ouvrir_par_demande(noms, commande, source)
        if code is None and demander:
            absents = [n for n in noms if n not in self.coffre]
            if all(self._demandable(n) for n in absents):
                for n in absents:
                    code = await self._demander_valeur(n, commande, source, limite, entree, note)
                    if code is not None:
                        break
        if code is None and not self.ouvert():
            code = "ferme"
        return code

    async def demander(self, nom, type_, commande, source="cli", note=None):
        """Fait ranger une entrée par un appareil, sans rendre sa valeur à personne."""
        if not isinstance(nom, str) or not coffre.NOM_RE.fullmatch(nom) or not self._demandable(nom):
            return {"ok": False, "error": "nom"}
        if type_ not in coffre.TYPES:
            return {"ok": False, "error": "type"}
        note = root_keeper.clean_command(note) if note else ""
        existe = self.ouvert() and nom in self.coffre
        code = await self._completer([nom], root_keeper.clean_command(commande),
                                     str(source or "cli")[:32], True, type_, note)
        if code is not None:
            return {"ok": False, "error": code}
        return {"ok": True, "existe": existe}

    async def get(self, noms, commande, source="cli", demander=False, type_=None):
        """({nom: bytearray}, None) ou (None, code). Coffre fermé : demande d'ouverture aux
        appareils, attendue `ask_timeout` secondes ; `demander` : les entrées absentes sont
        demandées aussi (même délai). Les valeurs sont à effacer par l'appelant."""
        if not isinstance(noms, list) or not noms or len(noms) > MAX_NOMS \
                or not all(isinstance(n, str) and coffre.NOM_RE.fullmatch(n) for n in noms):
            return None, "nom"
        noms = list(dict.fromkeys(noms))
        commande = root_keeper.clean_command(commande)
        source = str(source or "cli")[:32]
        entree = type_ if type_ in coffre.TYPES else "motdepasse"
        code = await self._completer(noms, commande, source, demander, entree)
        if code is not None:
            return None, code
        missing = [n for n in noms if n not in self.coffre]
        if missing:
            for n in missing:
                self.journaliser(n, "echec", commande, source)
            return None, "inconnu"
        vals = {n: self.coffre.valeur(n) for n in noms}
        for n in noms:
            self.utilise(n, commande, source)
        return vals, None


# --------------------------------------------------------------------------
# Socket
# --------------------------------------------------------------------------

class CoffreServer(root_keeper.KeeperServer):
    """Socket du coffre : même contrôle du pair que celui du gardien root (`keeper` = Gardien)."""

    def __init__(self, gardien, path=None, peer=root_keeper.peer_uid, dispatch=None):
        super().__init__(gardien, path or coffre.socket_path(), peer)
        self.dispatch = dispatch

    async def _handle(self, req, reader, writer):
        g = self.keeper
        op = req.get("op")
        if op == "get":
            vals, code = await g.get(req.get("noms"), req.get("commande"), req.get("source") or "cli",
                                     req.get("demander") is True, req.get("type"))
            if vals is None:
                root_keeper._send_json(writer, {"ok": False, "error": code})
                await writer.drain()
                return
            noms = list(vals)
            head = json.dumps({"ok": True, "noms": noms,
                               "tailles": [len(vals[n]) for n in noms]}).encode() + b"\n"
            msg = bytearray(head)
            for n in noms:
                msg += vals[n]
                coffre.wipe(vals[n])
            try:
                writer.write(msg)
                writer.close()
                await writer.wait_closed()
            finally:
                coffre.wipe(msg)
        elif op == "status":
            root_keeper._send_json(writer, g.status())
            await writer.drain()
        elif op == "add":
            valeur = req.pop("valeur", None)
            res = g.ajouter(req.get("nom"), req.get("type"), valeur, req.get("identifiant"),
                            req.get("note"), source="cli")
            valeur = None
            req.clear()
            root_keeper._send_json(writer, res)
            await writer.drain()
        elif op == "demander":
            res = await g.demander(req.get("nom"), req.get("type"), req.get("commande"),
                                   req.get("source") or "cli", req.get("note"))
            root_keeper._send_json(writer, res)
            await writer.drain()
        elif op == "list":
            root_keeper._send_json(writer, g.lister())
            await writer.drain()
        elif op == "delete":
            root_keeper._send_json(writer, g.supprimer(req.get("nom"), source="cli"))
            await writer.drain()
        elif op == "lock":
            root_keeper._send_json(writer, {"ok": True, "had": g.fermer("fermer")})
            await writer.drain()
        elif op == "rpc" and self.dispatch is not None:
            params = req.pop("params", None)
            req_m = req.get("methode")
            req.clear()
            try:
                res = await self.dispatch(req_m, params if isinstance(params, dict) else {})
            except rpc.RpcError as e:
                res = {"ok": False, "error": e.code}
            params = None
            root_keeper._send_json(writer, res)
            await writer.drain()
        elif op == "watch":
            await self._watch(reader, writer)


# --------------------------------------------------------------------------
# API du pont
# --------------------------------------------------------------------------

METHODS = ("status", "creer", "ouvrir", "refuser", "fermer", "lister", "ajouter", "supprimer",
           "reveler", "journal", "changer", "permanent", "fournir")


class CoffreApi:
    def __init__(self, bridge, gardien=None, path=None, run=None, urlopen=None,
                 listener_factory=None, load_settings=None, root=None, fetch_distant=None):
        self.bridge = bridge
        self.gardien = gardien or Gardien(clock=bridge.clock)
        self.gardien.listeners.append(self._on_event)
        self.server = CoffreServer(self.gardien, path, dispatch=self.dispatch)
        self.owner = False
        self.revokes = phone_reply.Replies()
        self.listener = None
        self._relay = None
        self._loop = None
        self._run = run
        self._urlopen = urlopen
        self._listener_factory = listener_factory or phone_reply.Listener
        self._load_settings = load_settings or settings.load_settings
        self._root_done = set()
        self._fetch_distant = fetch_distant or coffre.fetch_distant
        self.root = root if root is not None else getattr(bridge, "hubs", {}).get("root")
        if self.root is not None:
            self.root.keeper.listeners.append(self._on_root_event)
            self.root.keeper.on_validated.append(self._garder_root)
        bridge.prepare_hooks.append(self.start)
        bridge.stop_hooks.append(self.stop)
        bridge.busy_checks.append(self.gardien.busy)
        bridge.add_handlers({f"coffre.{m}": self._handler(m) for m in METHODS})

    # ---- gardien ou relais ------------------------------------------------------------

    async def start(self):
        self._loop = asyncio.get_running_loop()
        if not await self._own():
            self._relay = asyncio.ensure_future(self._relay_loop())

    async def _own(self):
        try:
            await self.server.start()
        except root_keeper.AlreadyServed:
            return False
        except OSError as e:
            log.warning("coffre : socket impossible à ouvrir (%s)", type(e).__name__)
            return False
        self.owner = True
        asyncio.ensure_future(self._demarrer_coffre())
        return True

    async def _demarrer_coffre(self):
        """Mode permanent : le coffre s'ouvre seul au démarrage ; le mot de passe root déjà gardé
        (`root.vault`) y est rangé s'il n'y est pas encore."""
        try:
            if await self.gardien.ouvrir_auto():
                self._migrer_root()
        except Exception as e:  # noqa: BLE001
            log.warning("coffre : démarrage automatique impossible (%s)", type(e).__name__)

    def _nom_root(self):
        return f"root@{self.root.keeper.machine}"

    def _migrer_root(self):
        """Copie le mot de passe de `root.vault` dans le coffre (une fois)."""
        if self.root is None or not self.gardien.ouvert():
            return
        keeper = self.root.keeper
        nom = self._nom_root()
        if nom in self.gardien.coffre or keeper._secret is None:
            return
        self._ranger_root(keeper._secret, source="migration")

    def _ranger_root(self, secret, source="root"):
        """Ajoute le mot de passe root de cette machine au coffre (local ou distant)."""
        nom = self._nom_root()
        valeur = bytearray(secret.view())
        try:
            if self.gardien.ouvert():
                if source == "root" and nom in self.gardien.coffre:
                    return                # déjà rangé (réponse venue du coffre lui-même)
                self.gardien.ajouter(nom, "motdepasse", valeur, note="Mot de passe sudo", source=source)
                return
            machine = self._coffre_distant()
            if machine is not None and self._loop is not None:
                v = bytes(valeur)
                self._loop.run_in_executor(None, self._ajouter_distant, machine, nom, v)
        finally:
            coffre.wipe(valeur)

    def _ajouter_distant(self, machine, nom, valeur):
        try:
            coffre.ajouter_distant(machine, nom, valeur, "Mot de passe sudo")
        except (OSError, ValueError, coffre.CoffreError) as e:
            log.info("coffre : ajout dans le coffre de %s impossible (%s)", machine, type(e).__name__)

    async def _relay_loop(self):
        while True:
            try:
                r, w = await root_keeper.async_open(self.server.path)
                try:
                    w.write(b'{"op": "watch"}\n')
                    await w.drain()
                    while True:
                        line = await r.readline()
                        if not line:
                            break
                        msg = json.loads(line)
                        await self.bridge.broadcast(msg["event"], msg["data"])
                finally:
                    w.close()
            except (OSError, ValueError, KeyError, TypeError, asyncio.TimeoutError):
                pass
            await asyncio.sleep(RELAY_RETRY_S)
            if await self._own():
                return

    async def stop(self):
        if self._relay is not None:
            self._relay.cancel()
            self._relay = None
        self.gardien.close()
        await self.server.close()
        self.owner = False
        self._stop_listener()

    # ---- méthodes ---------------------------------------------------------------------

    def _handler(self, methode):
        async def handle(_conn, params):
            return await self.call(methode, params)
        return handle

    async def call(self, methode, params):
        """Méthode `coffre.<methode>` : sur place si ce pont tient le coffre, sinon transmise."""
        if methode == "journal":
            return await self.dispatch(methode, params)
        if self.owner:
            return await self.dispatch(methode, params)
        try:
            # Le délai couvre Scrypt (ouvrir, changer) chez le pont qui tient le coffre.
            res = await root_keeper.async_request("rpc", path=self.server.path, timeout=60,
                                                  methode=methode, params=dict(params))
        except (OSError, ValueError, asyncio.TimeoutError):
            if methode == "status":
                return {"initialise": self.gardien.initialise(), "ouvert": False, "expire_a": None,
                        "restant": 0, "nb": None, "demande": None}
            raise rpc.RpcError("injoignable", "Coffre injoignable.") from None
        finally:
            params.clear()
        return res

    async def dispatch(self, methode, params):
        g = self.gardien
        try:
            if methode == "status":
                return g.status()
            if methode == "creer":
                return await g.creer(params.pop("maitre", None))
            if methode == "ouvrir":
                return await g.ouvrir(params.pop("maitre", None), params.get("id"))
            if methode == "refuser":
                return g.refuser(params.get("id"))
            if methode == "fournir":
                return g.fournir(params.get("id"), params.pop("valeur", None),
                                 params.get("identifiant"))
            if methode == "fermer":
                return {"had": g.fermer("fermer")}
            if methode == "lister":
                return g.lister()
            if methode == "ajouter":
                return g.ajouter(params.get("nom"), params.get("type"), params.pop("valeur", None),
                                 params.get("identifiant"), params.get("note"))
            if methode == "supprimer":
                return g.supprimer(params.get("nom"))
            if methode == "reveler":
                try:
                    val = g.reveler(params.get("nom"))
                except coffre.CoffreError as e:
                    return {"ok": False, "error": e.code}
                try:
                    return {"valeur": val.decode("utf-8", "replace")}
                finally:
                    coffre.wipe(val)
            if methode == "journal":
                try:
                    limite = max(1, min(coffre.JOURNAL_MAX, int(params.get("limite") or 100)))
                except (TypeError, ValueError):
                    limite = 100
                return {"journal": coffre.lire_journal(limite, g.journal_path)}
            if methode == "permanent":
                return g.permanent(bool(params.get("actif")))
            if methode == "changer":
                return await g.changer(params.pop("ancien", None), params.pop("nouveau", None))
        finally:
            params.clear()
        raise rpc.RpcError("inconnu", "Méthode du coffre inconnue.")

    # ---- intégration root -------------------------------------------------------------

    def _garder_root(self, secret):
        """Un appareil vient de donner le mot de passe root (vérifié par sudo) : on le range dans le
        coffre, pour ne plus jamais le redemander."""
        if self.owner or self._coffre_distant() is not None:
            self._ranger_root(secret)

    def _root_noms(self):
        keeper = self.root.keeper
        return list(dict.fromkeys([f"root@{root_keeper.machine_name()}", f"root@{keeper.machine}",
                                   "root"]))

    def _on_root_event(self, event, data):
        if event != "root.ask" or "error" in data or not self.owner:
            return None
        rid = data.get("id")
        if not isinstance(rid, str) or rid in self._root_done:
            return None
        nom = None
        if self.gardien.ouvert():
            nom = next((n for n in self._root_noms() if n in self.gardien.coffre), None)
        if nom is not None:
            self._root_done.add(rid)
            return self._answer_root(rid, nom, data.get("command"))
        machine = self._coffre_distant()
        if machine is None:
            return None
        self._root_done.add(rid)
        return self._answer_root_distant(rid, machine, data.get("command"))

    def _coffre_distant(self):
        """Machine dont le coffre répond pour root ici (réglage `coffre.distant`), ou None.
        lp-work, que CCS n'utilise plus, compte comme vide."""
        try:
            m = ((self._load_settings() or {}).get("coffre") or {}).get("distant")
        except Exception:  # noqa: BLE001 — réglages illisibles : pas de coffre distant
            return None
        if not isinstance(m, str) or not m.strip():
            return None
        m = m.strip()
        if distant.same_machine(m, "lp-work"):
            return None
        return None if m in (root_keeper.machine_name(), self.root.keeper.machine) else m

    async def _answer_root_distant(self, rid, machine, command):
        """Mot de passe root d'ici pris dans le coffre de `machine` (par SSH, réseau maillé)."""
        await asyncio.sleep(0)
        keeper = self.root.keeper
        noms = list(dict.fromkeys([f"root@{root_keeper.machine_name()}", f"root@{keeper.machine}"]))
        source = f"root:{root_keeper.machine_name()}"
        cmd = command or "sudo"
        vals = None
        for nom in noms:
            try:
                vals, code = await asyncio.to_thread(self._fetch_distant, machine, [nom], cmd,
                                                     source)
            except (OSError, ValueError, coffre.CoffreError) as e:
                log.info("coffre : coffre de %s injoignable (%s)", machine, type(e).__name__)
                return
            if vals is not None:
                break
            if code != "inconnu":
                log.info("coffre : coffre de %s : %s", machine, code)
                return
        if not vals:
            return
        val = vals.get(nom)
        try:
            if val is None:
                return
            res = await keeper.answer(rid, val)
            if not res.get("ok"):
                log.info("coffre : mot de passe root du coffre de %s refusé par sudo", machine)
        except root_keeper.KeeperError as e:
            log.info("coffre : réponse root impossible (%s)", e.code)
        finally:
            for b in vals.values():
                coffre.wipe(b)

    async def _answer_root(self, rid, nom, command):
        await asyncio.sleep(0)            # laisse `ask` finir d'ouvrir sa demande
        g = self.gardien
        if not g.ouvert() or nom not in g.coffre:
            return
        val = g.coffre.valeur(nom)
        try:
            res = await self.root.keeper.answer(rid, val)
        except root_keeper.KeeperError as e:
            log.info("coffre : réponse root impossible (%s)", e.code)
            return
        finally:
            coffre.wipe(val)
        if res.get("ok"):
            g.utilise(nom, command, "root")
        else:
            log.info("coffre : mot de passe root du coffre refusé par sudo")
            g.journaliser(nom, "echec", command, "root")

    # ---- événements, avis -------------------------------------------------------------

    def _on_event(self, event, data):
        try:
            if event == "coffre.ask":
                self._phone_ask(data)
            elif event == "coffre.used":
                self._phone_used(data)
            elif event == "coffre.locked":
                self.revokes.settle_all()
                self._stop_listener()
        except Exception as e:  # noqa: BLE001 — un avis manqué n'empêche pas la diffusion
            log.warning("coffre : avis téléphone impossible (%s)", type(e).__name__)
        return self.bridge.broadcast(event, data)

    def _phone(self):
        s = self._load_settings()
        if not phone.ready(s):
            return None, None
        return s, phone.config(s)

    def _send(self, cfg, msg, actions=None, click=None):
        def work():
            phone.deliver(cfg, msg, self._urlopen, actions=actions, click=click)
        if self._run is not None:
            self._run(work)
        else:
            threading.Thread(target=work, name="ccs-telephone-coffre", daemon=True).start()

    def _phone_ask(self, data):
        _s, cfg = self._phone()
        if cfg is None:
            return
        cmd = str(data.get("commande") or "").strip()
        noms = ", ".join(data.get("noms") or [])
        if data.get("type") == "valeur":
            body = f"Valeur de « {noms} » demandée par : {cmd}" if cfg["show_content"] and cmd \
                else "Une commande demande un secret"
        else:
            body = f"Ouvrir le coffre pour {cmd} ({noms})" if cfg["show_content"] and cmd \
                else "Une commande attend l'ouverture du coffre"
        self._send(cfg, phone.Message("coffre", "Coffre-fort", body[:500], 5, ("lock",)),
                   click="ccs://coffre")

    def _phone_used(self, data):
        s, cfg = self._phone()
        if cfg is None:
            return
        topic = phone_reply.reply_topic(s)
        rid = secrets.token_urlsafe(6)
        ttl = max(60, self.gardien.status()["restant"])
        token = self.revokes.issue(rid, ttl=ttl)
        cmd = str(data.get("commande") or "").strip()
        body = f"« {data.get('nom')} » utilisé par : {cmd}" if cfg["show_content"] and cmd \
            else "Une entrée du coffre a servi à une commande"
        msg = phone.Message("coffre", "Coffre-fort", body[:500], 3, ("key",))
        self._send(cfg, msg, phone_reply.revoke_header(cfg, topic, rid, token), click="ccs://coffre")
        if self.listener is None:
            self.listener = self._listener_factory(cfg, topic, self._on_body)
            self.listener.start()

    def _on_body(self, body):
        if self.revokes.verify(body, decisions=("revoke",)) is None:
            return
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self._revoke)

    def _revoke(self):
        log.info("coffre : fermé depuis le téléphone")
        self.gardien.fermer("revoke")

    def _stop_listener(self):
        listener, self.listener = self.listener, None
        if listener is not None:
            listener.stop()
