"""Pont CCS d'un utilisateur : tourne sous lui (service `ccs-bridge@<utilisateur>`, ou
`ccs bridge --local` pour `ccs tui` sur la machine même) et fait pour le web, le terminal et
le bureau ce que l'application GTK fait en local : comptes, chats, fichiers, feuille de route…

Toute connexion commence par `hello` : le ticket remis par `ccs-auth` (HMAC de l'empreinte de
la session par la clé du pont) est vérifié ; en mode local, le socket est en 0600 dans le
dossier de l'utilisateur et `hello` suffit. `hello {protocol}` déclare la version du protocole que
le client connaît (absente : ancien client) ; la réponse donne celle du pont et la version de CCS.
Les anciens noms de méthode et de paramètre sont acceptés (`protocol.py`).

Mise à jour de CCS : le pont (local ou service `ccs-bridge@` du serveur) relit chaque minute la
version installée ; si elle a changé et qu'aucun travail ne tourne (chat au travail, relais, limite
attendue, terminal ou commande `!` du pont), il enregistre ses chats ouverts, les ferme et se
relance sur le nouveau code (`restart`, repris par `ccs bridge`) ; au démarrage, il les rouvre
avec les mêmes identifiants (`bridge_chat`). Les appareils se reconnectent seuls. Depuis 1.18.0,
le postinst de `ccs-serveur` ne relance plus les ponts : ils le font seuls à ce passage.

Arrêt (SIGTERM : `systemctl stop`, ancien pont remplacé par le client) : arrêt propre, les
`stop_hooks` passent (chats enregistrés avec ceux qui travaillaient, relancés au démarrage).
"""

import asyncio
import copy
import dataclasses
import hashlib
import hmac
import logging
import os
import re
import shutil
import signal
import subprocess
import time
from datetime import datetime, timezone

from .. import __version__, account_colors, claude_install, core, daemon, pause, settings
from . import protocol, rpc, shares

log = logging.getLogger("ccs.bridge")

IDLE_STOP = 12 * 3600
_VERSION_LINE = re.compile(r"""^__version__\s*=\s*["']([^"']+)["']""", re.M)


def installed_version(path=None):
    """Version de CCS écrite sur le disque (celle qu'un nouveau processus chargerait), ou None."""
    path = path or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "__init__.py")
    try:
        with open(path, encoding="utf-8") as f:
            m = _VERSION_LINE.search(f.read(4096))
    except OSError:
        return None
    return m.group(1) if m else None


def start_daemon_unit(run=None):
    """Lance le service systemd `ccs-daemon` s'il est activé ; False s'il ne l'est pas ou si le
    systemd de l'utilisateur ne répond pas."""
    from .. import doctor
    run = run or doctor.systemctl
    if run("is-enabled", doctor.SERVICE)[0] != 0:
        return False
    return run("start", doctor.SERVICE)[0] == 0


class Bridge:
    def __init__(self, user, key, local=False, clock=time.time, start_daemon=True,
                 install_claude=True, popen=subprocess.Popen, daemon_pid=None, installer=None,
                 version_on_disk=installed_version, start_unit=start_daemon_unit):
        self.user = user
        self.key = key
        self.local = local
        self.clock = clock
        self.start_daemon = start_daemon
        self.install_claude = install_claude
        self._popen = popen
        self._daemon_pid = daemon_pid or daemon.running_pid
        self._installer = installer or claude_install
        self._start_unit = start_unit
        self._daemon_proc = None
        self.clients = set()
        self.busy_checks = []        # fonctions qui disent « un travail est en cours »
        self.close_hooks = []        # appelées à la fermeture d'une connexion
        self.tick_hooks = []         # coroutines appelées chaque minute (ménage)
        self.prepare_hooks = []      # coroutines appelées au démarrage (`prepare`)
        self.stop_hooks = []         # coroutines appelées à l'arrêt du pont (chats fermés, gardien root)
        self.restart_checks = []     # « on perdrait ceci à une relance » (terminaux, commandes)
        self._version_on_disk = version_on_disk
        self.restart = False         # arrêté pour se relancer sur le code mis à jour
        self.last_activity = clock()
        self._server = None
        self.socket_path = None      # socket écouté (nom du fichier des chats ouverts)
        self.preparing = False       # `serve` : le démarrage (`prepare_hooks`) est en cours
        self._handlers = {}
        self._share_handlers = {}    # ouverts à une connexion de partage (`hello` restreint)
        self._stop = asyncio.Event()
        self.add_handlers({
            "accounts.state": self.accounts_state,
            "accounts.refresh": self.accounts_refresh,
            "accounts.switch": self.accounts_switch,
            "accounts.remove": self.accounts_remove,
            "accounts.sync": self.accounts_sync,
            "connections.board": self.connections_board,
            "openai.usage": self.openai_usage,
            "openai.key": self.openai_key,
            "openai.budget": self.openai_budget,
            "moteur_local.etat": self.moteur_local_etat,
            "moteur_local.essai": self.moteur_local_essai,
            "couts.mois": self.couts_mois,
            "couts.config": self.couts_config,
            "relais.etat": self.relais_etat,
            "relais.config": self.relais_config,
            "relais.cle": self.relais_cle,
            "relais.essai": self.relais_essai,
            "menage.list": self.menage_list,
            "menage.stop": self.menage_stop,
            "entretien.vigie": self.entretien_vigie,
            "entretien.sauvegardes": self.entretien_sauvegardes,
            "entretien.sauvegarder": self.entretien_sauvegarder,
            "entretien.restaurer": self.entretien_restaurer,
            "entretien.supprimer": self.entretien_supprimer,
            "projets.list": self.projets_list,
            "projets.release": self.projets_release,
            "pause.set": self.pause_set,
            "settings.get": self.settings_get,
            "settings.set": self.settings_set,
        })

    # ---- serveur ---------------------------------------------------------------------

    def add_handlers(self, handlers):
        self._handlers.update(handlers)

    def add_share_handlers(self, handlers):
        """Méthodes servies sans `ok` : chacune vérifie elle-même `conn.peer["share"]`."""
        self._share_handlers.update(handlers)

    def handlers(self):
        out = {"hello": self.hello}
        for name, fn in self._handlers.items():
            out[name] = self._guarded(fn)
        out.update(self._share_handlers)
        return out

    def _share_hello(self, conn, params):
        """`hello` d'une page de partage : n'ouvre que `share.render` pour cette conversation."""
        share, t = params.get("share"), params.get("ticket")
        if (self.local or self.key is None or not isinstance(share, dict) or not isinstance(t, str)
                or not isinstance(share.get("hash"), str) or not isinstance(share.get("conversation"), str)
                or not isinstance(share.get("expires"), int) or isinstance(share.get("expires"), bool)):
            raise rpc.RpcError("refuse", "Ticket manquant.")
        msg = shares.ticket_message(share["hash"], share["conversation"], share["expires"])
        expected = hmac.new(self.key, msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, t) or share["expires"] <= self.clock():
            log.warning("ticket de partage refusé")
            raise rpc.RpcError("refuse", "Ticket invalide.")
        conn.peer["share"] = {"conversation": share["conversation"], "expires": share["expires"]}
        return {"user": self.user, "share": True}

    def _guarded(self, fn):
        async def handler(conn, params):
            if not conn.peer.get("ok"):
                # le refus part d'abord, la connexion est fermée juste après
                asyncio.get_running_loop().call_later(0.05, conn.close)
                raise rpc.RpcError("refuse", "Connexion non authentifiée.")
            self.last_activity = self.clock()
            return await fn(conn, params)
        return handler

    async def hello(self, conn, params):
        if "share" in params:
            return self._share_hello(conn, params)
        if not self.local:
            t, h = params.get("ticket"), params.get("session_hash")
            if not isinstance(t, str) or not isinstance(h, str) or self.key is None:
                raise rpc.RpcError("refuse", "Ticket manquant.")
            expected = hmac.new(self.key, h.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, t):
                log.warning("ticket refusé")
                raise rpc.RpcError("refuse", "Ticket invalide.")
        conn.peer["ok"] = True
        conn.peer["protocol"] = protocol.client_protocol(params.get("protocol"))
        self.last_activity = self.clock()
        return {"user": self.user, "protocol": protocol.PROTOCOL, "version": __version__}

    @staticmethod
    def keeps_local(method):
        """Sur une connexion relayée vers une autre machine, ce qui reste traité ici (noms déjà
        ramenés aux nouveaux par `protocol.normalize`)."""
        return method == "hello" or method.startswith(("machines.", "network.", "jarvis.", "audio.", "input.",
                                                           "templates."))

    def _on_connect(self, conn):
        self.clients.add(conn)

    def _on_close(self, conn):
        self.clients.discard(conn)
        for hook in self.close_hooks:
            hook(conn)
        self.last_activity = self.clock()

    async def start(self, socket_path):
        self.socket_path = str(socket_path)
        self._server = rpc.RpcServer(self.handlers(), on_connect=self._on_connect,
                                     on_close=self._on_close, keep_local=self.keeps_local,
                                     normalize=protocol.normalize,
                                     downgrade=protocol.downgrade_result)
        await self._server.start_unix(socket_path, 0o600 if self.local else 0o660)

    async def prepare(self):
        """Sans session graphique (VPS), personne ne lance le service `ccs-daemon` : le pont le
        lance s'il ne tourne pas. Par systemd d'abord : lancé à côté, il tiendrait le verrou et
        empêcherait le vrai service de démarrer. Claude Code est installé s'il manque."""
        await asyncio.to_thread(remove_old_cache)
        if (self.start_daemon and await asyncio.to_thread(self._daemon_pid) is None
                and not await asyncio.to_thread(self._start_unit)):
            try:
                self._daemon_proc = self._popen([core.ccs_bin(), "daemon"],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                start_new_session=True)
                log.info("service de fond lancé par le pont")
            except OSError:
                log.warning("service de fond impossible à lancer")
        if self.install_claude and not await asyncio.to_thread(self._installer.installed):
            asyncio.ensure_future(self._install_claude())
        for hook in self.prepare_hooks:
            try:
                await hook()
            except Exception:
                log.exception("démarrage du pont")

    async def _install_claude(self):
        await self.broadcast("notice", {"text": "Installation de Claude Code en cours…"})
        ok, text = await asyncio.to_thread(self._installer.install)
        await self.broadcast("notice", {"text": "Claude Code installé." if ok else
                                        f"Claude Code n'a pas pu s'installer : {text}"})

    async def stop(self):
        self._stop.set()
        hooks, self.stop_hooks = self.stop_hooks, []
        for hook in hooks:
            try:
                await hook()
            except Exception:
                log.exception("arrêt du pont")
        if self._daemon_proc is not None:
            if self._daemon_proc.poll() is None:
                self._daemon_proc.terminate()
                await asyncio.to_thread(self._daemon_proc.wait, 10)
            self._daemon_proc = None
        if self._server is not None:
            await self._server.close()
            self._server = None

    def should_stop(self):
        if self.clients or any(check() for check in self.busy_checks):
            return False
        return self.clock() - self.last_activity > IDLE_STOP

    def should_restart(self):
        """Pont (local ou service du serveur) dont CCS a été mis à jour (version sur le disque
        différente de celle chargée) et qui ne fait rien qu'on perdrait : il peut se relancer sur
        le nouveau code (ses chats sont enregistrés puis rouverts)."""
        if any(check() for check in self.busy_checks + self.restart_checks):
            return False
        found = self._version_on_disk()
        return bool(found) and found != __version__

    def _on_signal(self, signame):
        log.info("pont de %s arrêté : %s", self.user, signame)
        self._stop.set()

    async def serve(self, socket_path):
        loop = asyncio.get_running_loop()
        try:          # systemctl stop, ancien pont remplacé : arrêt propre, stop_hooks compris
            loop.add_signal_handler(signal.SIGTERM, self._on_signal, "SIGTERM")
            handled = True
        except (NotImplementedError, RuntimeError, ValueError):
            handled = False       # hors du fil principal (tests) : pas de gestionnaire
        try:
            await self._serve(socket_path)
        finally:
            if handled:
                loop.remove_signal_handler(signal.SIGTERM)

    async def _serve(self, socket_path):
        self.preparing = True     # avant `start` : un client arrivé tôt attend la restauration
        await self.start(socket_path)
        try:
            await self.prepare()
        finally:
            self.preparing = False
        log.info("pont de %s prêt sur %s", self.user, socket_path)
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=60)
            except asyncio.TimeoutError:
                for hook in self.tick_hooks:
                    try:
                        await hook()
                    except Exception:
                        log.exception("ménage du pont")
                if self.should_restart():
                    log.info("pont de %s relancé : CCS mis à jour (%s → %s)", self.user, __version__,
                             self._version_on_disk())
                    self.restart = True
                    break
                if self.should_stop():
                    log.info("pont de %s arrêté : inactif depuis 12 h", self.user)
                    break
        await self.stop()

    @staticmethod
    def reaches_relayed(event):
        """Événements de cette machine encore envoyés à une connexion relayée vers une autre :
        seulement ce qui reste traité ici (`keeps_local`). Les autres (`root.*`, `chat.tags`)
        viennent de la machine relayée ; sinon le web les montrerait deux fois."""
        return event in ("notice", "audio", "input", "jarvis.annonce")

    async def broadcast(self, event, data):
        for conn in list(self.clients):
            if conn.peer.get("forward") and not self.reaches_relayed(event):
                continue
            if conn.peer.get("ok"):
                # anciennes valeurs pour un ancien client : compatibilité 1.x, à retirer en 2.0
                await conn.push(event, protocol.event_data(conn, event, data))

    # ---- comptes et réglages ---------------------------------------------------------

    async def accounts_state(self, _conn, _params):
        def work():
            now = datetime.now(timezone.utc)
            st = pause.pause_state(now)
            profiles = core.list_profiles()
            names = [p.name for p in profiles]
            chosen = settings.load_settings().get("appearance", {}).get("account_colors") or {}
            return {
                "user": self.user,
                "home": os.path.expanduser("~"),
                "colors": {n: account_colors.color_for(n, names, chosen) for n in names},
                "profiles": [dataclasses.asdict(p) for p in profiles],
                "active": core.active_profile_name(),
                "state": core.load_json(daemon.state_path()),
                "pause": None if st is None else {
                    "until": st.until.isoformat() if st.until else None,
                    "label": pause.label(st, now)},
                "pause_choices": pause.choices(now),
            }
        return await asyncio.to_thread(work)

    async def accounts_refresh(self, _conn, _params):
        def work():
            if not daemon.request_refresh():
                daemon.collect_once()
        await asyncio.to_thread(work)
        return {}

    async def accounts_sync(self, _conn, _params):
        """Synchronise tout de suite les connexions (Claude, fournisseurs, Codex) avec les autres
        machines : une machine déconnectée est reconnectée."""
        res = await asyncio.to_thread(core.run_ccs, ["sync"], 120)
        lines = (getattr(res, "stdout", "") or "").strip().splitlines()
        if getattr(res, "returncode", 1) != 0:
            msg = (getattr(res, "stderr", "") or "").strip().splitlines()[-1:] or ["La synchronisation a échoué."]
            raise rpc.RpcError("refuse", msg[0])
        return {"lines": lines}

    async def connections_board(self, _conn, _params):
        """Tableau des connexions (machines × fournisseurs), tel que la dernière synchro l'a vu :
        pas de SSH ici. `null` tant qu'aucune synchro complète n'a eu lieu."""
        from .. import connections_board
        return {"board": await asyncio.to_thread(connections_board.load)}

    async def menage_list(self, _conn, params):
        """Processus oubliés (serveurs de dev, Gradle, navigateurs de test…) et RAM qu'ils rendraient.
        Réservé au super-admin (filtré par le serveur web)."""
        from .. import menage
        return await asyncio.to_thread(menage.resume)

    async def menage_stop(self, _conn, params):
        """Arrête les oubliés : ceux de `pids`, ou tous sans `pids`. Seuls les processus que le
        ménage juge oubliés sont visés ; renvoie le résultat de chacun et l'état à jour."""
        from .. import menage
        pids = params.get("pids")
        if pids is not None and (not isinstance(pids, list) or not all(
                isinstance(p, int) and not isinstance(p, bool) for p in pids)):
            raise rpc.RpcError("invalide", "Liste de PID invalide.")
        res = await asyncio.to_thread(menage.stop, pids)
        return {"arretes": res, **await asyncio.to_thread(menage.resume)}

    async def entretien_vigie(self, _conn, params):
        """Sondes de Vigie (disque, RAM, services, certificats…), problèmes d'abord ; 1 min de cache."""
        from .. import entretien
        return await asyncio.to_thread(entretien.vigie, bool(params.get("refresh")))

    async def entretien_sauvegardes(self, _conn, params):
        from .. import entretien
        return await asyncio.to_thread(entretien.lister)

    async def entretien_sauvegarder(self, _conn, params):
        """Sauvegarde chiffrée des comptes et réglages ; `phrase` passe à gpg par un tube."""
        from .. import entretien
        try:
            return await asyncio.to_thread(entretien.sauvegarder, params.get("phrase"))
        except entretien.EntretienError as e:
            raise rpc.RpcError("refuse", str(e))

    async def entretien_restaurer(self, _conn, params):
        """Sans `confirmer` : contenu et ce qui serait écrasé ; avec : restaure."""
        from .. import entretien
        try:
            return await asyncio.to_thread(entretien.restaurer, params.get("nom"), params.get("phrase"),
                                           params.get("confirmer") is True)
        except entretien.EntretienError as e:
            raise rpc.RpcError("refuse", str(e))

    async def entretien_supprimer(self, _conn, params):
        from .. import entretien
        try:
            return await asyncio.to_thread(entretien.supprimer, params.get("nom"))
        except entretien.EntretienError as e:
            raise rpc.RpcError("refuse", str(e))

    async def projets_list(self, _conn, params):
        """Les projets git des trois dossiers de travail (lecture seule, cache 60 s)."""
        from .. import projets
        return await asyncio.to_thread(projets.lister, None, bool(params.get("refresh")))

    async def projets_release(self, _conn, params):
        """Release d'un projet de la liste. `sec` : plan à blanc ; sinon lance la release dans un
        processus détaché → {id} ; avec `id` : suit le journal depuis `offset`."""
        from .. import projets
        try:
            if params.get("id"):
                return await asyncio.to_thread(projets.suivre, params["id"], params.get("offset", 0))
            chemin, version = str(params.get("chemin") or ""), str(params.get("version") or "") or None
            if params.get("sec"):
                return await asyncio.to_thread(projets.plan, chemin, version)
            return await asyncio.to_thread(projets.lancer, chemin, version)
        except ValueError as e:
            raise rpc.RpcError("refuse", str(e))

    async def moteur_local_etat(self, _conn, _params):
        """État du moteur local (Atelier) : actif, joignable, modèle, latence. Jamais la clé."""
        from .. import moteur_local
        return await asyncio.to_thread(moteur_local.etat)

    async def moteur_local_essai(self, _conn, params):
        """Envoie un texte court au moteur local (même coupé : c'est un essai) et mesure la latence."""
        from .. import moteur_local
        texte = params.get("texte")
        return await asyncio.to_thread(moteur_local.essai, texte if isinstance(texte, str) else "")

    async def openai_usage(self, _conn, params):
        """Usage Codex, dépenses de l'API OpenAI et budget du mois. `refresh` relit OpenAI tout
        de suite (sinon au plus une fois par heure). La clé n'est jamais renvoyée."""
        from .. import openai_usage
        return await asyncio.to_thread(openai_usage.summary, None, bool(params.get("refresh")))

    async def openai_key(self, _conn, params):
        """Garde (`key`) ou efface (`key` vide ou absent) la clé d'administration OpenAI."""
        from .. import openai_usage
        key = params.get("key")
        if not isinstance(key, str) or not key.strip():
            await asyncio.to_thread(openai_usage.clear_key)
        else:
            try:
                await asyncio.to_thread(openai_usage.set_key, key)
            except ValueError as e:
                raise rpc.RpcError("invalide", str(e)) from None
        return await asyncio.to_thread(openai_usage.summary)

    async def openai_budget(self, _conn, params):
        """Budget mensuel en dollars (`amount`, null ou 0 pour le retirer)."""
        from .. import openai_usage
        amount = params.get("amount")
        if amount is not None and (isinstance(amount, bool) or not isinstance(amount, (int, float))):
            raise rpc.RpcError("invalide", "Montant invalide.")
        try:
            await asyncio.to_thread(openai_usage.set_budget, amount)
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None
        return await asyncio.to_thread(openai_usage.summary)

    async def couts_mois(self, _conn, params):
        """Coûts complets du mois (abonnements, Modal, API, Codemagic). Rend tout de suite le
        dernier relevé ; `refresh` en lance un nouveau (attendu 3 s au plus)."""
        from .. import couts
        return await asyncio.to_thread(couts.mois, None, bool(params.get("refresh")))

    async def couts_config(self, _conn, params):
        """Enregistre les montants saisis : `abonnements`, `codemagic`, `anthropic_api`."""
        from .. import couts
        try:
            await asyncio.to_thread(couts.save_config, params)
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None
        return await asyncio.to_thread(couts.mois, None, False, None, 0)

    async def relais_etat(self, _conn, _params):
        """Réglages de Relais et « clé enregistrée oui/non » : la clé n'est jamais renvoyée."""
        from .. import relais
        return await asyncio.to_thread(relais.status)

    async def relais_config(self, _conn, params):
        """Adresse de Relais (`url`) et numéro à prévenir (`numero`)."""
        from .. import relais, settings
        url, numero = params.get("url"), params.get("numero")

        def work():
            s = settings.load_settings()
            new = dict(s["relais"], **{k: v for k, v in (("url", url), ("numero", numero))
                                       if isinstance(v, str)})
            if not settings._valid("relais.url", new["url"], "") or not settings._valid(
                    "relais.numero", new["numero"], ""):
                raise ValueError("Adresse ou numéro invalide (numéro au format +228 90 12 34 56).")
            s["relais"] = new
            settings.save_settings(s)
            return relais.status(s)
        try:
            return await asyncio.to_thread(work)
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None

    async def relais_cle(self, _conn, params):
        """Garde (`key`) ou efface (`key` vide) la clé d'appli Relais (fichier 600)."""
        from .. import relais
        key = params.get("key")
        if not isinstance(key, str) or not key.strip():
            await asyncio.to_thread(relais.clear_key)
        else:
            try:
                await asyncio.to_thread(relais.set_key, key)
            except ValueError as e:
                raise rpc.RpcError("invalide", str(e)) from None
        return await asyncio.to_thread(relais.status)

    async def relais_essai(self, _conn, _params):
        """SMS d'essai (envoi réel : seulement sur demande de Charles)."""
        from .. import relais
        ok, message = await asyncio.to_thread(relais.send_test)
        return {"ok": ok, "message": message}

    async def accounts_switch(self, _conn, params):
        name = params.get("name")
        names = [p.name for p in await asyncio.to_thread(core.list_profiles)]
        if name not in names:
            raise rpc.RpcError("invalide", "Compte inconnu.")
        res = await asyncio.to_thread(core.run_ccs, ["switch", name])
        return {"ok": getattr(res, "returncode", 1) == 0}

    async def accounts_remove(self, _conn, params):
        """Supprime un profil (l'actif aussi : `ccs remove` bascule ou déconnecte) ; la synchro l'efface aussi des autres machines."""
        name = params.get("name")
        profiles = await asyncio.to_thread(core.list_profiles)
        if name not in [p.name for p in profiles]:
            raise rpc.RpcError("invalide", "Compte inconnu.")
        res = await asyncio.to_thread(core.run_ccs, ["remove", name])
        if getattr(res, "returncode", 1) != 0:
            msg = (getattr(res, "stderr", "") or "").strip().splitlines()[-1:] or ["La suppression a échoué."]
            raise rpc.RpcError("refuse", msg[0])
        try:   # propage tout de suite la suppression aux autres machines
            subprocess.Popen([core.ccs_bin(), "sync", "--quiet"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass   # le démon s'en chargera au prochain tour
        return {"ok": True}

    async def pause_set(self, _conn, params):
        choice = params.get("choice")
        if not isinstance(choice, str):
            raise rpc.RpcError("invalide", "Choix de pause manquant.")
        try:
            st = await asyncio.to_thread(pause.apply, choice)
        except (ValueError, KeyError):
            raise rpc.RpcError("invalide", "Choix de pause inconnu.") from None
        return {"paused": st is not None}

    async def settings_get(self, _conn, _params):
        return {"settings": await asyncio.to_thread(settings.load_settings)}

    async def settings_set(self, _conn, params):
        path, value = params.get("path"), params.get("value")
        keys = path.split(".") if isinstance(path, str) and path else []
        default = settings.DEFAULTS
        for k in keys:
            if not isinstance(default, dict) or k not in default:
                raise rpc.RpcError("invalide", f"Réglage inconnu : {path}")
            default = default[k]

        def work():
            s = copy.deepcopy(settings.load_settings())
            node = s
            for k in keys[:-1]:
                node = node.setdefault(k, {})
            node[keys[-1]] = value
            bad = []
            cleaned = settings._clean(s, settings.DEFAULTS, "", bad)
            if path in bad:
                return False
            settings.save_settings(cleaned)
            return True
        if not await asyncio.to_thread(work):
            raise rpc.RpcError("invalide", f"Valeur refusée pour {path}.")
        return {}


def remove_old_cache():
    """Retire une fois l'ancien dossier `~/.cache/ccs/distant-en-cours/` (abandonné en 0.32.0)."""
    old = core.ccs_dir("cache") / "distant-en-cours"
    if old.is_dir() and not old.is_symlink():
        shutil.rmtree(old, ignore_errors=True)


def build(user, key, local=False, chat=None, **kwargs):
    """Pont complet, tel que le lance `ccs bridge` : comptes et réglages, chats, données
    (projets, fichiers, feuille de route, tâches, analyse) et terminaux. `chat` : options du
    moteur de chat (`claude`, `environ`), pour le banc d'essai."""
    from . import (bridge_admin, bridge_audio, bridge_chat, bridge_coffre, bridge_data, bridge_export, bridge_fallback, bridge_files,
                   bridge_git, bridge_input, bridge_jarvis, bridge_machines, bridge_market, bridge_network, bridge_office, bridge_pilot, bridge_root,
                   bridge_search, bridge_share, bridge_templates, bridge_term, bridge_voice, bridge_work)
    b = Bridge(user, key, local=local, **kwargs)
    b.hubs = {"chat": bridge_chat.ChatHub(b, **(chat or {})), "data": bridge_data.DataApi(b),
              "term": bridge_term.TermHub(b), "work": bridge_work.WorkApi(b),
              "admin": bridge_admin.AdminApi(b), "git": bridge_git.GitApi(b),
              "files": bridge_files.FileOps(b), "office": bridge_office.OfficeApi(b), "machines": bridge_machines.MachinesApi(b),
              "network": bridge_network.NetworkApi(b), "jarvis": bridge_jarvis.JarvisApi(b),
              "audio": bridge_audio.AudioApi(b), "input": bridge_input.InputApi(b)}
    b.hubs["root"] = bridge_root.RootApi(b, machines=b.hubs["machines"])   # y compris celui d'un autre PC
    b.hubs["coffre"] = bridge_coffre.CoffreApi(b)        # coffre-fort de secrets, répond à `ccs root` (phase 87)
    # Jarvis aux commandes du réseau : s'appuie sur les chats et les liens vers les machines
    b.hubs["search"] = bridge_search.SearchApi(b)         # recherche globale et journal (phases 110, 111)
    b.hubs["pilot"] = bridge_pilot.PilotApi(b, b.hubs["machines"], b.hubs["chat"])
    b.hubs["market"] = bridge_market.MarketApi(b)        # dossier du chat Market (phase 45)
    b.hubs["export"] = bridge_export.ExportApi(b)        # export Markdown et PDF (phase 72)
    b.hubs["fallback"] = bridge_fallback.FallbackApi(b)  # secours quand Claude est plein (phase 73)
    b.hubs["share"] = bridge_share.ShareApi(b)           # lien de partage en lecture seule (phase 78)
    b.hubs["templates"] = bridge_templates.TemplatesApi(b)  # modèles de chat (phase 75)
    b.hubs["voice"] = bridge_voice.VoiceApi(b)            # voix ElevenLabs à la demande (phase 80)
    return b
