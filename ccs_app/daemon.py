"""Service de collecte : relevés, prévisions, bascule automatique, alertes, état partagé."""

import fcntl
import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

from . import (alerts, autoswitch, core, limit_resume, notify, orchestrator, pause, phone, quiet, relais,
               switch_log, updates)
from .forecast import (AccountState, best_account, capacity, effective_percent,
                       session_forecast, weekly_forecast, weekly_pace)
from .settings import load_settings
from .store import RETENTION_S, Store

log = logging.getLogger("ccs.daemon")

FAST_PERCENT = 85
FAST_ETA = timedelta(minutes=15)
HISTORY = timedelta(hours=5)
EVENTS_LOOKBACK = timedelta(hours=8)
ALERTS_LOOKBACK = timedelta(days=8)
RATE_LIMIT_PAUSE = timedelta(minutes=5)
SESSION_NOTIFY_GAP_S = 120
TASKS_WAKE_S = 30           # réveil tant qu'une tâche est en file, en cours ou en attente
ARCHIVE_EVERY_S = 30 * 60   # un passage d'archive toutes les 30 min
MENAGE_EVERY_S = 30 * 60    # ménage de la mémoire (si menage.auto) : au plus toutes les 30 min
BUDGET_EVERY_S = 15 * 60    # alertes de budget : au plus toutes les 15 min
ACCOUNTS_EVERY_S = 3 * 60   # synchro des connexions (Claude, fournisseurs, Codex) : toutes les 3 min
ACCOUNTS_WATCH_S = 20       # une connexion qui change ici part vers les autres machines sous 20 s
EDGE_MARGIN_S = 2.0  # marge après une borne de plage horaire (début ou fin) avant de se réveiller


def _iso(dt):
    return dt.isoformat() if dt else None


def states_from_state(state):
    """AccountState reconstruits depuis state.json (hook, CLI)."""
    out = []
    for a in (state or {}).get("accounts") or []:
        limits = [core.Limit(l["kind"], l.get("label", l["kind"]), float(l["percent"]),
                             core.parse_dt(l.get("resets_at"))) for l in a.get("limits") or []]
        out.append(AccountState(a["name"], bool(a.get("active")), limits, a.get("fetched_at"),
                                a.get("error")))
    return out


def waiting_reminders(sessions, reminded, ts, threshold_s):
    """Sessions en attente depuis au moins `threshold_s` et pas encore rappelées,
    et instant du prochain rappel (None s'il n'y en a pas) : ([Session], float | None)."""
    due, next_at = [], None
    for s in sessions:
        if s.state != "waiting" or s.pid in reminded:
            continue
        at = (s.state_since or ts) + threshold_s
        if at <= ts:
            due.append(s)
        elif next_at is None or at < next_at:
            next_at = at
    return due, next_at


def state_path():
    return core.paths().store / "state.json"


def pid_path():
    return core.paths().store / "daemon.pid"


def _show_session(ref, token=None):
    from . import desktop
    return desktop.show_session(ref, token)


def _show_task(task_id, token=None):
    from . import desktop
    return desktop.show_task(task_id, token)


def _session_alert(key, title, body, session):
    """Notification d'une session : un clic (ou « Afficher ») ouvre l'application dessus."""
    from .attention import SHOW_PREFIX, session_ref
    show = SHOW_PREFIX + session_ref(session)
    return alerts.Alert(key, title, body, 1, ((show, "Afficher"),), default=show)


def _task_project(alert):
    """Nom du dossier de la tâche d'une alerte « task:<id>:… » (None sinon) : le seul
    détail transmis au téléphone (jamais de chemin complet ni de message)."""
    parts = str(alert.key).split(":")
    if len(parts) < 2 or parts[0] not in ("task", "tache"):
        return None
    try:
        from . import tasks
        t = tasks.get(parts[1])
        return (os.path.basename((t.cwd or "").rstrip("/")) or None) if t else None
    except Exception:
        log.exception("projet de la tâche introuvable")
        return None


class Daemon:
    def __init__(self, store, notifier=notify.send, starter=None, shower=None):
        self.store = store
        self._notifier = notifier
        self.settings = None        # réglages du tick en cours (envoi au téléphone)
        self.background_jobs = True  # tâches, archive, budget : coupé pour l'observation seule
        self.last_archive = None
        self.last_accounts = None
        self.last_budget = None
        self.last_menage = None
        self.jobs = {}              # nom -> fil de fond (jamais deux à la fois)
        self.jobs_lock = threading.Lock()
        self.tasks_active = False   # une tâche en file, en cours ou en attente
        self.starter = starter or self._start_window
        self.shower = shower or _show_session  # (référence de session, jeton d'activation)
        self.task_shower = _show_task          # (identifiant de tâche, jeton d'activation)
        self.states = {}            # dernier AccountState connu par profil
        self.previous_sessions = {}  # limite session au tick précédent
        self.last_full = None
        self.last_prune = None
        self.cooldown = {}          # profil -> instant avant lequel ne pas réinterroger (429)
        self.prev_sessions = None   # pid -> Session (dernier état vu)
        self.sessions_lock = threading.Lock()
        self.session_notified = {}  # pid -> instant de la dernière notification
        self.reminded = set()       # pid des sessions en attente déjà rappelées (cette attente)
        self.next_reminder = None   # instant du prochain rappel d'attente (secondes)
        self.waiting_seen = {}      # pid -> premier relevé où la session attendait
        self.hooks = []             # fonctions (daemon, states, settings, now) appelées à chaque tick

    # ---- envoi des alertes (bureau + téléphone, à un seul endroit) -------------

    @property
    def notifier(self):
        return self._send

    @notifier.setter
    def notifier(self, fn):
        self._notifier = fn

    def _send(self, alert):
        """Envoie l'alerte au bureau, puis la propose au téléphone (`phone.send` décide :
        interrupteur, événement, ne pas déranger). Aucune erreur ne remonte."""
        try:
            phone.send(alert, self.settings, datetime.now(timezone.utc),
                       project=_task_project(alert))
        except Exception:
            log.exception("envoi au téléphone en échec")
        try:
            relais.send(alert, self.settings)   # SMS : alertes urgentes seulement
        except Exception:
            log.exception("envoi du SMS en échec")
        return self._notifier(alert)

    # ---- tâches de fond ------------------------------------------------------

    def _spawn(self, name, fn):
        """Lance `fn` dans un fil unique `name` ; ignoré si le précédent tourne encore.
        Une erreur est journalisée, jamais propagée."""
        def work():
            try:
                fn()
            except Exception:
                log.exception("tâche de fond « %s » en échec", name)
        with self.jobs_lock:
            cur = self.jobs.get(name)
            if cur is not None and cur.is_alive():
                return None
            t = threading.Thread(target=work, name=f"ccs-{name}", daemon=True)
            self.jobs[name] = t
        t.start()
        return t

    def join_jobs(self, timeout=60):
        for t in list(self.jobs.values()):
            t.join(timeout)

    def _run_archive(self, settings, now):
        from . import archive, trash
        res = archive.tick(now.timestamp(), settings)   # l'archive compte en secondes
        if trash.purge(now.timestamp()):
            log.info("corbeille : conversations de plus de %s jours effacées", trash.DAYS)
        if res.changed or res.errors:
            log.info("archive : %s ajoutée(s), %s mise(s) à jour, %s supprimée(s), erreurs : %s",
                     res.archived, res.updated, res.pruned, res.errors)

    def _run_budget(self, settings, now):
        from . import budget
        if not settings["budget"]["enabled"]:
            return
        for a in budget.pending_alerts(now, settings):
            self.notifier(a)
        from . import openai_usage
        try:
            for a in openai_usage.pending_alerts(now):
                self.notifier(a)
        except Exception:   # OpenAI injoignable ou fichier illisible : réessayé dans 15 min
            log.debug("openai : alertes non vérifiées", exc_info=True)

    def _run_accounts(self):
        from . import account_sync
        res = account_sync.sync()
        if any(res["recu"].values()):
            for line in account_sync.describe(res):
                log.info("comptes : %s", line)
        self._connection_alerts(res.get("tableau"))

    def _connection_alerts(self, board, now=None):
        """Tableau des connexions : une connexion morte ou qui expire bientôt est signalée (une
        fois par jour et par problème), sur le bureau et les téléphones."""
        if not board:
            return
        now = now or datetime.now()
        day = f"{now:%Y-%m-%d}"
        todo = [a for a in board.get("alerts") or () if a.get("level") in ("error", "warn")]
        if not todo:
            return
        sent = {e.detail.get("key") for e in self.store.events(
            (now - timedelta(days=2)).timestamp(), type="alert")}
        for a in todo:
            key = f"connexion:{a.get('machine')}:{a.get('kind')}:{day}"
            if key in sent:
                continue
            self.notifier(alerts.Alert(key, "Connexion à vérifier", a.get("text", ""),
                                       2 if a["level"] == "error" else 1))
            self.store.add_event(now.timestamp(), "alert", None, {"key": key, "title": a.get("text", "")})

    def _background(self, settings, now):
        """Archive (30 min), budget (15 min), connexions (3 min) et compte rendu du matin,
        chacun dans son fil."""
        if not self.background_jobs:
            return
        ts = now.timestamp()
        if settings["archive"]["enabled"] and (
                self.last_archive is None or ts - self.last_archive >= ARCHIVE_EVERY_S):
            if self._spawn("archive", lambda: self._run_archive(settings, now)):
                self.last_archive = ts
        if settings["budget"]["enabled"] and (
                self.last_budget is None or ts - self.last_budget >= BUDGET_EVERY_S):
            if self._spawn("budget", lambda: self._run_budget(settings, now)):
                self.last_budget = ts
        if self.last_accounts is None or ts - self.last_accounts >= ACCOUNTS_EVERY_S:
            if self._spawn("accounts", self._run_accounts):
                self.last_accounts = ts
        if settings["menage"]["auto"] and (
                self.last_menage is None or ts - self.last_menage >= MENAGE_EVERY_S):
            if self._spawn("menage", lambda: self._run_menage(settings)):
                self.last_menage = ts
        self._morning_report(settings, now)

    def _run_menage(self, settings):
        from . import menage
        for r in menage.passage_auto(settings):
            log.info("ménage : %s (PID %s) %s, %s Mo rendus", r["nom"], r["pid"], r["resultat"],
                     r["mem_ko"] // 1024)

    def watch_accounts(self, stop):
        """Fil de veille : un jeton renouvelé, une connexion, une clé ou une connexion Codex qui
        change ici part tout de suite vers les autres machines, sans attendre le tour de 3 min."""
        from . import account_sync
        last = None
        while not stop.wait(ACCOUNTS_WATCH_S):
            try:
                sig = account_sync.local_signature()
            except Exception:
                continue
            if sig == last:
                continue
            if last is None or not self.background_jobs:
                last = sig
            elif self._spawn("accounts", self._run_accounts):
                self.last_accounts = time.time()
                last = sig

    def watch_mesh_accounts(self, stop):
        """Fil des comptes par le réseau maillé (`mesh_accounts`) : le VPS les sert, un PC relié
        vient les chercher, sans SSH."""
        from . import mesh_accounts
        service = mesh_accounts.Service(on_ask=self._accounts_asked)
        while True:
            try:
                service.step()
            except Exception:
                log.exception("comptes par le réseau maillé")
            if stop.wait(ACCOUNTS_WATCH_S):
                return

    def _accounts_asked(self, name):
        """Un appareil du réseau, jamais autorisé, demande les comptes."""
        self.notifier(alerts.Alert(f"comptes-pc:{name}", f"{name} demande tes comptes",
                                   "Pour l'autoriser : CCS web, page Réseau, « Partager mes comptes ».", 1))

    def _morning_report(self, settings, now):
        """Compte rendu du matin par mail : une fois par jour à l'heure réglée, dans un fil ;
        l'envoi réussi est inscrit comme alerte (clé `morning_report:AAAA-MM-JJ`)."""
        from . import morning_report
        if not settings.get("morning_report", {}).get("enabled"):
            return
        sent = {e.detail.get("key") for e in self.store.events(
            (now - timedelta(days=2)).timestamp(), type="alert")}
        key = morning_report.due_key(settings, now, sent)
        if key is None:
            return

        def record(k, subject):
            self.store.add_event(now.timestamp(), "alert", None, {"key": k, "title": subject})
        self._spawn("morning-report", lambda: morning_report.run(settings, now, key, record))

    def _run_tasks(self, settings, now, paused):
        """File de tâches : un tour (`tasks.tick`), alertes envoyées. Renvoie True s'il
        reste une tâche en file, en cours ou en attente (réveil toutes les 30 s)."""
        if not self.background_jobs:
            return False
        try:
            from . import tasks
            state = core.load_json(state_path())
            for a in tasks.tick(now, settings, state, paused is not None) or []:
                self.notifier(a)
            return settings["tasks"]["enabled"] and any(
                t.state in (tasks.QUEUED, tasks.RUNNING, tasks.WAITING) for t in tasks.all())
        except Exception:
            log.exception("file de tâches en échec")
            return False

    # ---- collecte ---------------------------------------------------------

    def collect(self, now, only=None):
        profiles = [p for p in core.list_profiles() if (only is None or p.name in only)
                    and self.cooldown.get(p.name, now) <= now]
        results = {}

        def fetch(name):
            try:
                results[name] = core.fetch_usage(name)
            except Exception as e:  # un compte en panne ne doit pas bloquer les autres
                log.exception("relevé de %s", name)
                results[name] = core.UsageResult(None, None, f"erreur interne : {e}")
        threads = [threading.Thread(target=fetch, args=(p.name,)) for p in profiles]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        out = []
        for p in profiles:
            r = results[p.name]
            limits = core.parse_limits(r.usage)
            if r.error is None and limits:
                self.store.add_samples(r.fetched_at, p.name, limits)
            elif r.error:
                if r.error.startswith("HTTP 429"):
                    self.cooldown[p.name] = now + RATE_LIMIT_PAUSE
                last = self.store.last_event("error", p.name)
                if not last or last.detail.get("message") != r.error:
                    self.store.add_event(now.timestamp(), "error", p.name,
                                         {"op": "fetch", "message": r.error})
            out.append(AccountState(p.name, p.active, limits, r.fetched_at, r.error))
        return out

    def _start_window(self, name, now):
        from . import warmup
        t = threading.Thread(target=warmup.run, daemon=True,
                             args=(name, now.astimezone().strftime("%H:%M"), self.store, now),
                             kwargs={"mode": warmup.ORCHESTRATOR})
        t.start()
        self.workers = [w for w in getattr(self, "workers", []) if w.is_alive()] + [t]

    def join_workers(self, timeout=60):
        """À l'arrêt : laisse les démarrages en cours finir (jeton relu, dossier supprimé)."""
        for w in getattr(self, "workers", []):
            w.join(timeout)
        self.join_jobs(timeout)

    # ---- actions de notification et sessions ---------------------------------

    def handle_action(self, key, now, settings=None, token=None):
        """Clic dans une notification. « use:<profil> » : bascule, revérifiée au moment du clic
        (True si elle a eu lieu : relevé immédiat). « show:<session> » : ouvre l'application
        sur cette session (`token` : jeton d'activation du bureau)."""
        kind, _, name = key.partition(":")
        if kind == "show":
            try:
                self.shower(name, token)
            except Exception:
                log.exception("affichage de la session impossible")
            return False
        if kind == "task":
            try:
                self.task_shower(name.partition(":")[0], token)
            except Exception:
                log.exception("affichage de la tâche impossible")
            return False
        if kind != "use":
            return False
        names = {p.name for p in core.list_profiles()}
        before = core.active_profile_name()
        if name not in names or before == name:
            return False
        settings = settings or load_settings()
        target = self.states.get(name)
        problem = None
        if target is None or target.fetched_at is None \
                or now.timestamp() - target.fetched_at > autoswitch.STALE_S:
            problem = "données trop anciennes"
        elif target.blocking_error:
            problem = target.blocking_error
        elif effective_percent(target.session, now) >= 95 \
                or target.other_max_effective(now) >= settings["auto_switch"]["target_max_weekly"]:
            problem = "presque épuisé"
        if problem:
            self.notifier(alerts.Alert(f"refus:{name}:{now.timestamp():.0f}",
                                       f"{name} n'est plus un bon choix", f"Bascule annulée : {problem}.", 1))
            return False
        r = core.run_ccs(["use", name], timeout=120)
        if r.returncode != 0:
            self.store.add_event(now.timestamp(), "error", name,
                                 {"op": "notification", "message": (r.stderr or r.stdout).strip(),
                                  "via": "notification", "from": before})
            return False
        self.store.add_event(now.timestamp(), "switch", name,
                             {"mode": "manual", "via": "notification", "from": before})
        return True

    def on_sessions(self, settings, now):
        """Compare l'état des sessions Claude Code et prévient quand l'une finit ou attend."""
        with self.sessions_lock:
            self._on_sessions(settings, now)

    def _on_sessions(self, settings, now):
        from . import sessions
        cur = sessions.list_sessions()
        if self.background_jobs:
            try:
                from . import context_alert
                for a in context_alert.tick(cur, settings):
                    self.notifier(a)
            except Exception:
                log.exception("alerte de contexte lourd en échec")
        prev, self.prev_sessions = self.prev_sessions, {s.pid: s for s in cur}
        cfg = settings["alerts"]
        ts = now.timestamp()
        self._remind_waiting(cur, prev is None, cfg, ts)
        if prev is None or not (cfg["enabled"] and cfg["sessions"]):
            return
        for s, kind in sessions.transitions(prev, cur, ts):
            if ts - self.session_notified.get(s.pid, 0) < SESSION_NOTIFY_GAP_S:
                continue
            self.session_notified[s.pid] = ts
            if kind == "waiting":
                title = f"{s.project} attend ta réponse"
                body = f"Session {s.name}" + (f" — {s.waiting_for}" if s.waiting_for else "")
            else:
                title, body = f"{s.project} a terminé", f"Session {s.name} — prête pour la suite."
            # Clé « attente:… » pour l'attente, « session:… » pour la fin (voir quiet.kind).
            prefix = "attente" if kind == "waiting" else "session"
            self.notifier(_session_alert(f"{prefix}:{s.pid}:{ts:.0f}", title, body, s))

    def _remind_waiting(self, cur, first, cfg, ts):
        """Rappel unique par attente : session « waiting » depuis plus de N minutes."""
        threshold = cfg["waiting_reminder_min"] * 60
        waiting = {s.pid for s in cur if s.state == "waiting"}
        # Session qui n'attend plus (ou disparue) : rappel de nouveau possible à sa prochaine attente.
        self.reminded &= waiting
        # Fiche sans date de changement d'état : l'attente part du premier relevé qui l'a vue.
        self.waiting_seen = {pid: t for pid, t in self.waiting_seen.items() if pid in waiting}
        for s in cur:
            if s.state == "waiting":
                self.waiting_seen.setdefault(s.pid, ts)
                if not s.state_since:
                    s.state_since = self.waiting_seen[s.pid]
        if first:
            # Service (re)démarré : une attente déjà ancienne n'est pas rappelée à nouveau.
            self.reminded |= {s.pid for s in cur if s.state == "waiting"
                              and ts - (s.state_since or ts) >= threshold}
        if not (cfg["enabled"] and cfg["waiting_reminder"] and threshold > 0):
            self.next_reminder = None
            return
        due, self.next_reminder = waiting_reminders(cur, self.reminded, ts, threshold)
        for s in due:
            self.reminded.add(s.pid)
            minutes = int((ts - (s.state_since or ts)) // 60)
            body = f"Session {s.name} — en attente depuis {minutes} min"
            if s.waiting_for:
                body += f" ({s.waiting_for})"
            self.notifier(_session_alert(f"rappel:{s.pid}:{ts:.0f}",
                                         f"{s.project} attend toujours ta réponse", body, s))

    def detect_manual_switch(self, now):
        active = core.active_profile_name()
        if not active:
            return
        last = self.store.last_event("switch")
        if last is None:
            # Premier relevé : point de départ, pas une bascule de l'utilisateur.
            self.store.add_event(now.timestamp(), "switch", active, {"mode": "initial"})
        elif last.profile != active:
            # Compte quitté, et origine notée par l'application (ou l'icône…) juste avant
            # son « ccs use » : pour le journal des bascules.
            detail = {"mode": "manual", "from": last.profile}
            detail.update(switch_log.take_origin(active, now.timestamp()) or {})
            self.store.add_event(now.timestamp(), "switch", active, detail)

    # ---- tick ---------------------------------------------------------------

    def tick(self, settings, now):
        self.settings = settings
        poll = settings["poll"]
        paused = self._pause(settings, now)
        self.detect_manual_switch(now)
        profiles = {p.name: p for p in core.list_profiles()}
        active = next((n for n, p in profiles.items() if p.active), None)

        full = (self.last_full is None
                or (now - self.last_full).total_seconds() >= poll["normal_s"] - 1
                or not set(profiles) <= set(self.states))
        fresh = self.collect(now, None if full else [active] if active else [])
        if full:
            self.last_full = now
        for s in fresh:
            self.states[s.name] = s
        states = []
        for name, p in profiles.items():
            if name in self.states:
                s = self.states[name]
                s.active = p.active
                states.append(s)

        forecasts = {s.name: self._forecast(s, now) for s in states}
        paces = {s.name: weekly_pace(s.weekly, now) for s in states}
        weeklies = {s.name: weekly_forecast(s.weekly, now) for s in states}
        fc = forecasts.get(active)
        act = next((s for s in states if s.name == active), None)
        fast = act is not None and (
            act.max_effective(now) >= FAST_PERCENT
            or (fc and fc.verdict == "limit" and fc.eta and fc.eta - now < FAST_ETA))
        delay = poll["fast_s"] if fast else poll["normal_s"]

        ocfg = settings["orchestrator"]
        # En pause : ni bascule automatique ni action de l'orchestrateur (la réserve
        # reste calculée : elle oriente aussi la recommandation affichée).
        orch_on = ocfg["enabled"] and paused is None
        reserve = orchestrator.reserve_set(states, paces, ocfg) if ocfg["enabled"] else set()
        events = self.store.events((now - EVENTS_LOOKBACK).timestamp())
        if paused is not None:
            decision = autoswitch.none(f"en pause {pause.label(paused, now)}")
        else:
            decision = autoswitch.decide(states, active, fc, settings, now, events, delay, reserve)
        switched = False
        if decision.action == "switch":
            switched = autoswitch.execute(decision, self.store, now)
        elif orch_on and settings["auto_switch"]["enabled"]:
            early = orchestrator.expiring_decision(states, active, now, ocfg, events, reserve)
            if early is not None:
                decision = early
                switched = autoswitch.execute(early, self.store, now, mode=autoswitch.EARLY)
        if switched:
            delay = poll["fast_s"]
        best = best_account(states, now, reserve=reserve)

        if orch_on:
            for name in orchestrator.starts_due(states, now, ocfg, self.store):
                local = now.astimezone()
                self.store.add_event(now.timestamp(), "warmup", name, {
                    "mode": "orchestrator", "date": local.date().isoformat(),
                    "time": f"{local:%H:%M}", "ok": None, "message": "en cours"})
                self.starter(name, now)
            wake = orchestrator.next_wake(states, now, ocfg)
            if wake is not None:
                delay = max(30.0, min(delay, (wake - now).total_seconds()))
            # Réveil précis aux bornes de la plage horaire (début : premières décisions,
            # fin : bascules anticipées arrêtées), sans attendre le relevé suivant.
            edge = orchestrator.next_edge(now, ocfg["active_hours"])
            if edge is not None:
                delay = min(delay, max(1.0, (edge - now).total_seconds() + EDGE_MARGIN_S))
        if paused is not None and paused.until is not None:
            # Réveil à l'échéance de la pause, pour reprendre sans attendre le relevé suivant.
            delay = max(1.0, min(delay, (paused.until - now).total_seconds() + 1))

        self.tasks_active = self._run_tasks(settings, now, paused)
        if self.tasks_active:
            delay = min(delay, TASKS_WAKE_S)
        self._background(settings, now)

        sent = {e.detail.get("key") for e in
                self.store.events((now - ALERTS_LOOKBACK).timestamp(), type="alert")}
        pending = alerts.pending_alerts(states, active, fc, paces, best, settings, now,
                                        sent, self.previous_sessions, weeklies)
        da = alerts.decision_alert(decision, now)
        if decision.action == "switch" and not switched:
            da = None  # échec journalisé (event error), pas d'annonce trompeuse
        if da and da.key not in sent and settings["alerts"]["enabled"]:
            pending.append(da)
        for a in pending:
            self.notifier(a)
            self.store.add_event(now.timestamp(), "alert", None, {"key": a.key, "title": a.title})

        try:
            self.on_sessions(settings, now)
        except Exception:
            log.exception("suivi des sessions en échec")
        if self.next_reminder is not None:
            # Réveil à l'heure du prochain rappel d'attente.
            delay = max(5.0, min(delay, self.next_reminder - now.timestamp() + 1))

        for hook in self.hooks:
            try:
                hook(self, states, settings, now)
            except Exception:  # un module optionnel ne doit pas arrêter la collecte
                log.exception("erreur dans un module du daemon")

        try:
            quiet.flush(now, self.notifier, settings)  # fin de silence : résumé unique
            qwake = quiet.next_wake(now, settings)
        except Exception:
            log.exception("silence : résumé impossible")
            qwake = None
        if qwake is not None:
            # Réveil à la fin du silence (résumé sans attendre le relevé suivant).
            delay = max(1.0, min(delay, (qwake - now).total_seconds() + EDGE_MARGIN_S))

        self.previous_sessions = {s.name: s.session for s in states}
        self.write_state(states, profiles, forecasts, paces, best, decision, settings, now,
                         reserve, weeklies, paused)
        if self.background_jobs:
            # Conversations bloquées par une limite : relance à la levée (`limit_resume`).
            rwake = limit_resume.advance(now.timestamp(), states, active, settings, reserve,
                                         self.notifier)
            if rwake is not None:
                delay = max(5.0, min(delay, rwake - now.timestamp() + 1))
        if self.last_prune is None or now - self.last_prune > timedelta(days=1):
            self.store.prune(now.timestamp() - RETENTION_S)
            self.last_prune = now
        return delay

    def _pause(self, settings, now):
        """Pause en cours ; une pause échue est levée et annoncée une fois."""
        try:
            ended = pause.expire(now)
        except OSError:  # fichier impossible à supprimer : la pause échue ne compte plus
            log.exception("levée de la pause impossible")
            ended = None
        if ended is not None and settings["alerts"]["enabled"]:
            a = alerts.Alert(f"pause_end:{ended.since.timestamp():.0f}", "Pause terminée",
                             "La bascule automatique et l'orchestrateur reprennent "
                             "selon les réglages.", 0)
            self.notifier(a)
            self.store.add_event(now.timestamp(), "alert", None, {"key": a.key, "title": a.title})
        return pause.pause_state(now)

    def _forecast(self, s, now):
        samples = [(ts, pct) for ts, pct, _ in
                   self.store.samples(s.name, "session", (now - HISTORY).timestamp())]
        return session_forecast(samples, s.session, now)

    # ---- état partagé -------------------------------------------------------

    def write_state(self, states, profiles, forecasts, paces, best, decision, settings, now,
                    reserve=frozenset(), weeklies=None, paused=None):
        last_auto = self.store.last_event("switch")
        accounts = []
        for s in states:
            p = profiles[s.name]
            fc, pace = forecasts.get(s.name), paces.get(s.name)
            wf = (weeklies or {}).get(s.name)
            accounts.append({
                "name": s.name, "email": p.email, "org": p.org, "plan": p.plan,
                "active": s.active, "error": s.error, "fetched_at": s.fetched_at,
                "limits": [{"kind": l.kind, "label": l.label, "percent": l.percent,
                            "resets_at": _iso(l.resets_at)} for l in s.limits],
                "forecast": fc and {"verdict": fc.verdict, "eta": _iso(fc.eta),
                                    "rate_per_min": fc.rate_per_min,
                                    "minutes_before_reset": fc.minutes_before_reset},
                "pace": pace and {"ideal": pace.ideal, "margin": pace.margin,
                                  "per_day_budget": pace.per_day_budget,
                                  "days_left": pace.days_left},
                "weekly_forecast": wf and wf.as_dict(),
            })
        core.atomic_write_json(state_path(), {
            "updated_at": now.timestamp(),
            "active": next((s.name for s in states if s.active), None),
            "capacity": capacity(states, now),
            "best": best and {"name": best.name, "reason": best.reason},
            "auto_switch": {
                "enabled": settings["auto_switch"]["enabled"],
                "paused": paused is not None,
                "decision": {"action": decision.action, "target": decision.target,
                             "reason": decision.reason},
                "last": last_auto and {"ts": last_auto.ts, "profile": last_auto.profile,
                                       "mode": last_auto.detail.get("mode")},
            },
            "accounts": accounts,
            "orchestrator": self._orchestrator_state(states, settings, now, reserve, paused),
            # Mode pause : {"since", "until" (None : reprise manuelle), "label"} ou None.
            "pause": paused.as_dict(now) if paused is not None else None,
            # Ne pas déranger : {"active", "until", "source" ("plage" | "temporaire"), "held"}.
            "quiet": quiet.state_dict(now, settings),
            # Nouvelle version publiée : {"version", "url", "name"} ou None (cache, sans réseau).
            "update": self._update_state(settings),
        })

    @staticmethod
    def _update_state(settings):
        if not settings["updates"]["enabled"]:
            return None
        release = updates.available()
        return release and {"version": release.version, "url": release.url, "name": release.name}

    def _orchestrator_state(self, states, settings, now, reserve, paused=None):
        ocfg = settings["orchestrator"]
        running = ocfg["enabled"] and paused is None
        bounds = orchestrator.period_bounds(now, ocfg["active_hours"])
        wake = orchestrator.next_wake(states, now, ocfg) if running else None
        return {
            "enabled": ocfg["enabled"],
            "paused": paused is not None,
            "active_now": bounds is not None,
            "period": bounds and [_iso(bounds[0]), _iso(bounds[1])],
            "reserve": sorted(reserve),
            "next_wake": _iso(wake),
            # Désactivé ou en pause : seulement les fenêtres en cours, rien de « prévu ».
            "plan": [{"name": w.name, "start": _iso(w.start), "end": _iso(w.end), "kind": w.kind}
                     for w in orchestrator.plan(states, now, ocfg)
                     if running or w.kind == "current"],
        }


# --------------------------------------------------------------------------
# Processus
# --------------------------------------------------------------------------

STALE_STATE_S = 600
# Code de sortie quand une nouvelle version est installée : systemd
# (Restart=on-failure) relance aussitôt le service avec le nouveau code.
EXIT_UPDATED = 75
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def code_stamp(path=PACKAGE_DIR):
    """Empreinte (mtime la plus récente) des fichiers Python du paquet."""
    latest = 0.0
    for root, _dirs, files in os.walk(path):
        for f in files:
            if f.endswith(".py"):
                try:
                    latest = max(latest, os.stat(os.path.join(root, f)).st_mtime)
                except OSError:
                    pass
    return latest


def state_fresh(state, now=None):
    now = time.time() if now is None else now
    updated = (state or {}).get("updated_at")
    return bool(updated) and now - updated <= STALE_STATE_S


def _is_our_daemon(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = f.read()
    except OSError:
        return False
    if cmd.rstrip(b"\0 ") == b"ccs-daemon":  # ligne de commande renommée par setproctitle (procname)
        return True
    return b"daemon" in cmd and (b"claude-accounts" in cmd or b"ccs_app" in cmd)


def clean_warmup_leftovers():
    """Supprime les dossiers temporaires de warm-up laissés par un arrêt brutal."""
    import glob
    import shutil
    import tempfile
    for d in glob.glob(os.path.join(tempfile.gettempdir(), "ccs-warmup-*")):
        try:
            if os.stat(d).st_uid == os.getuid():
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def running_pid():
    """Pid du daemon, seulement s'il tient le verrou du fichier pid (pas de pid recyclé)."""
    try:
        with open(pid_path(), "r+") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                pid = int(f.read().strip() or 0)
                return pid if pid and _is_our_daemon(pid) else None
            fcntl.flock(f, fcntl.LOCK_UN)
            return None
    except (OSError, ValueError):
        return None


def request_refresh():
    """Demande une collecte immédiate au daemon ; False s'il ne tourne pas."""
    pid = running_pid()
    if not pid:
        return False
    os.kill(pid, signal.SIGUSR1)
    return True


def run():
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s")
    wake = threading.Event()
    stop = threading.Event()
    # Gestionnaires posés avant d'annoncer le pid : un SIGUSR1 précoce ne tue pas le daemon.
    signal.signal(signal.SIGUSR1, lambda *_: wake.set())
    signal.signal(signal.SIGTERM, lambda *_: (stop.set(), wake.set()))
    signal.signal(signal.SIGINT, lambda *_: (stop.set(), wake.set()))
    core.paths().store.mkdir(mode=0o700, parents=True, exist_ok=True)
    pid_file = open(pid_path(), "a+")
    try:
        fcntl.flock(pid_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log.error("daemon déjà lancé (pid %s)", running_pid())
        return 1
    pid_file.seek(0)
    pid_file.truncate()
    pid_file.write(str(os.getpid()))
    pid_file.flush()
    clean_warmup_leftovers()
    d = Daemon(Store())
    from . import desktop, sessions

    def now_utc():
        return datetime.now(timezone.utc)

    def on_action(key, token=None):
        if d.handle_action(key, now_utc(), token=token):
            wake.set()
    bridge = desktop.Bridge(on_action, lambda: d.on_sessions(load_settings(), now_utc()),
                            sessions.sessions_dir())
    bridge.start()
    d.notifier = bridge.send
    threading.Thread(target=d.watch_accounts, args=(stop,), name="ccs-veille-connexions",
                     daemon=True).start()
    threading.Thread(target=d.watch_mesh_accounts, args=(stop,), name="ccs-comptes-reseau",
                     daemon=True).start()
    try:
        from . import warmup
        d.hooks.append(warmup.hook)
    except ImportError:
        pass
    d.hooks.append(updates.hook)  # nouvelle version : au plus une vérification par jour
    log.info("daemon démarré")
    stamp = code_stamp()
    exit_code = 0
    try:
        while not stop.is_set():
            if code_stamp() != stamp:
                log.info("nouvelle version installée : redémarrage du service")
                exit_code = EXIT_UPDATED
                break
            try:
                delay = d.tick(load_settings(), datetime.now(timezone.utc))
            except Exception:
                log.exception("tick en échec")
                delay = 60
            wake.wait(delay)
            wake.clear()
    finally:
        d.join_workers()
        pid_file.seek(0)
        pid_file.truncate()
        pid_file.close()
    log.info("daemon arrêté")
    return exit_code


def observe_once():
    """Relevé et état partagé seulement : aucune bascule, alerte ni démarrage."""
    d = Daemon(Store(), notifier=lambda _a: None, starter=lambda *_: None)
    d.background_jobs = False  # ni tâche lancée, ni archive, ni budget
    s = load_settings()
    s["auto_switch"]["enabled"] = False
    s["orchestrator"]["enabled"] = False
    s["alerts"]["enabled"] = False
    d.prev_sessions = {}
    d.tick(s, datetime.now(timezone.utc))
    return 0


def collect_once():
    d = Daemon(Store())
    d.tick(load_settings(), datetime.now(timezone.utc))
    return 0

