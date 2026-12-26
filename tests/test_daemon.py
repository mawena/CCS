import json
import unittest
import os
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from unittest import mock

from ccs_app import core, daemon, pause
from ccs_app.settings import load_settings
from ccs_app.store import Store
from tests.helpers import HomeTestCase, fake_http, write

NOW = datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc)


def usage(session, weekly=10, reset_min=120):
    return {"limits": [
        {"kind": "session", "percent": session,
         "resets_at": (NOW + timedelta(minutes=reset_min)).isoformat()},
        {"kind": "weekly_all", "percent": weekly,
         "resets_at": (NOW + timedelta(days=3)).isoformat()},
    ]}


def per_account(**by_name):
    """Réponse d'usage selon le jeton (AT-<profil>), ou exception."""
    def handler(method, url, body, headers):
        name = headers["Authorization"].split("AT-")[1]
        value = by_name[name]
        if isinstance(value, Exception):
            raise value
        return value
    return {"/api/oauth/usage": handler}


class DaemonBase(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.store_db = Store()
        self.sent = []
        self.d = daemon.Daemon(self.store_db, notifier=self.sent.append)
        self.settings = load_settings()
        # Les relevés sont horodatés par fetch_usage avec l'heure réelle.
        core_clock = mock.patch.object(core.time, "time", return_value=NOW.timestamp())
        core_clock.start()
        self.addCleanup(core_clock.stop)
        self.addCleanup(self.d.join_jobs)  # fils de fond (archive, budget) finis avant le nettoyage

    def state(self):
        return json.loads((self.store / "state.json").read_text())


class DaemonTest(DaemonBase):
    def test_tick_writes_state_and_samples(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertEqual(delay, 300)
        st = self.state()
        self.assertEqual(st["active"], "perso")
        self.assertEqual([a["name"] for a in st["accounts"]], ["perso", "pro"])
        self.assertEqual(st["accounts"][0]["limits"][0]["percent"], 30)
        self.assertIn("forecast", st["accounts"][0])
        self.assertEqual(st["best"]["name"], "perso")
        self.assertAlmostEqual(st["capacity"], 0.7 + 0.9)
        self.assertEqual(len(self.store_db.samples("pro", "session", 0)), 1)
        self.assertNotIn("AT-", (self.store / "state.json").read_text())

    def test_tick_fast_cadence_when_active_above_85(self):
        with fake_http(per_account(perso=usage(88), pro=usage(5))):
            self.assertEqual(self.d.tick(self.settings, NOW), 60)
        # Tick rapide suivant : seul le compte actif est relevé.
        with fake_http(per_account(perso=usage(89), pro=usage(5))) as calls:
            self.d.tick(self.settings, NOW + timedelta(seconds=60))
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.state()["accounts"]), 2)

    def test_tick_executes_auto_switch_and_logs_event(self):
        ok = subprocess.CompletedProcess([], 0, "basculé", "")
        with fake_http(per_account(perso=usage(99), pro=usage(5))), \
                mock.patch.object(core, "run_ccs", return_value=ok) as run:
            self.d.tick(self.settings, NOW)
        run.assert_called_once_with(["use", "pro"], timeout=120)
        ev = self.store_db.last_event("switch")
        self.assertEqual((ev.profile, ev.detail["mode"], ev.detail["from"]), ("pro", "auto", "perso"))
        self.assertEqual((ev.detail["percent"], ev.detail["threshold"]), (99.0, 98))
        self.assertTrue(any("Bascule automatique" in a.title for a in self.sent))

    def test_tick_with_network_error_keeps_last_state(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        later = NOW + timedelta(minutes=5)
        err = core.UsageError("réseau : coupé")
        with fake_http(per_account(perso=err, pro=err)):
            self.d.tick(self.settings, later)
        acc = self.state()["accounts"][0]
        self.assertIn("coupé", acc["error"])
        self.assertEqual(acc["limits"][0]["percent"], 30)

    def test_first_tick_records_initial_not_manual(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        self.assertEqual(self.store_db.last_event("switch").detail["mode"], "initial")

    def test_manual_switch_detected(self):
        self.store_db.add_event(NOW.timestamp() - 3600, "switch", "perso", {"mode": "initial"})
        write(self.home / ".claude.json",
              {"oauthAccount": json.loads((self.store / "pro" / "account.json").read_text())})
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        ev = self.store_db.last_event("switch")
        self.assertEqual((ev.profile, ev.detail["mode"]), ("pro", "manual"))

    def test_manual_switch_records_the_previous_account_and_its_origin(self):
        from ccs_app import switch_log
        self.store_db.add_event(NOW.timestamp() - 3600, "switch", "perso", {"mode": "initial"})
        switch_log.note_origin("pro", "projet", project="/w/GiGit", now=NOW.timestamp() - 5)
        write(self.home / ".claude.json",
              {"oauthAccount": json.loads((self.store / "pro" / "account.json").read_text())})
        self.d.detect_manual_switch(NOW)
        ev = self.store_db.last_event("switch")
        self.assertEqual(ev.detail, {"mode": "manual", "from": "perso", "via": "projet",
                                     "project": "/w/GiGit"})
        self.assertFalse((self.store / "switch-origin.json").exists())

    def test_manual_switch_without_origin(self):
        self.store_db.add_event(NOW.timestamp() - 3600, "switch", "perso", {"mode": "initial"})
        write(self.home / ".claude.json",
              {"oauthAccount": json.loads((self.store / "pro" / "account.json").read_text())})
        self.d.detect_manual_switch(NOW)
        self.assertEqual(self.store_db.last_event("switch").detail, {"mode": "manual", "from": "perso"})

    def test_session_alert_sent_once(self):
        with fake_http(per_account(perso=usage(82), pro=usage(5))):
            self.d.tick(self.settings, NOW)
            self.d.tick(self.settings, NOW + timedelta(minutes=5))
        titles = [a.title for a in self.sent]
        self.assertEqual(titles, ["perso : session à 82 %"])

    def test_no_profiles_is_idle(self):
        shutil.rmtree(self.store / "perso")
        shutil.rmtree(self.store / "pro")
        with fake_http({}) as calls:
            self.assertEqual(self.d.tick(self.settings, NOW), 300)
        self.assertEqual(calls, [])
        self.assertEqual(self.state()["accounts"], [])


class WeeklyForecastDaemonTest(DaemonBase):
    def test_state_contains_weekly_forecast(self):
        # Semaine : 4 jours écoulés (réinitialisation dans 3 jours).
        with fake_http(per_account(perso=usage(30, weekly=60), pro=usage(5, weekly=20))):
            self.d.tick(self.settings, NOW)
        perso, pro = self.state()["accounts"]
        self.assertEqual(perso["weekly_forecast"]["verdict"], "limit")
        self.assertAlmostEqual(perso["weekly_forecast"]["rate_per_day"], 15)
        self.assertEqual(pro["weekly_forecast"]["verdict"], "ok")

    def test_alert_two_days_before_once(self):
        with fake_http(per_account(perso=usage(30, weekly=80), pro=usage(5, weekly=20))):
            self.d.tick(self.settings, NOW)
            self.d.tick(self.settings, NOW + timedelta(minutes=5))
        titles = [a.title for a in self.sent if "semaine" in a.title]
        self.assertEqual(len(titles), 1)
        self.assertIn("perso : semaine épuisée", titles[0])


class PidTest(HomeTestCase):
    """Revue finale I1 : un pid recyclé ne doit jamais être pris pour le daemon."""

    def test_running_pid_ignores_unrelated_process(self):
        import sys
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "daemon"])
        self.addCleanup(p.kill)
        write(self.store / "daemon.pid", str(p.pid))
        self.assertIsNone(daemon.running_pid())
        self.assertFalse(daemon.request_refresh())
        self.assertIsNone(p.poll())  # pas tué par un SIGUSR1

    def test_running_pid_recognizes_renamed_process(self):
        """setproctitle installé : la ligne de commande n'est plus que « ccs-daemon »."""
        for title, expected in (("ccs-daemon", True), ("ccs-daemon-autre", False)):
            p = subprocess.Popen(["bash", "-c", f"exec -a {title} cat"], stdin=subprocess.PIPE)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            self.addCleanup(p.stdin.close)
            for _ in range(200):
                with open(f"/proc/{p.pid}/cmdline", "rb") as f:
                    if f.read().startswith(title.encode()):
                        break
                time.sleep(0.01)
            self.assertIs(daemon._is_our_daemon(p.pid), expected, title)

    def test_state_fresh(self):
        now = NOW.timestamp()
        self.assertTrue(daemon.state_fresh({"updated_at": now - 60}, now))
        self.assertFalse(daemon.state_fresh({"updated_at": now - 3600}, now))
        self.assertFalse(daemon.state_fresh({}, now))


def idle_usage(weekly=10):
    return {"limits": [
        {"kind": "session", "percent": 0, "resets_at": None},
        {"kind": "weekly_all", "percent": weekly,
         "resets_at": (NOW + timedelta(days=3)).isoformat()},
    ]}


class OrchestratorBase(DaemonBase):
    def setUp(self):
        super().setUp()
        self.started = []
        self.d.starter = lambda name, now: self.started.append(name)
        o = self.settings["orchestrator"]
        o["enabled"] = True
        # NOW = 09:00 UTC ; plage large pour être active quel que soit le fuseau du poste.
        o["active_hours"] = {"start": "00:00", "end": "23:59", "days": list(range(7))}


class OrchestratorDaemonTest(OrchestratorBase):
    def test_starts_idle_account_after_its_slot(self):
        self.settings["orchestrator"]["stagger"] = False
        with fake_http(per_account(perso=usage(30), pro=idle_usage())):
            self.d.tick(self.settings, NOW)
        self.assertEqual(self.started, ["pro"])
        ev = self.store_db.last_event("warmup", "pro")
        self.assertEqual(ev.detail["mode"], "orchestrator")

    def test_disabled_never_starts(self):
        self.settings["orchestrator"]["enabled"] = False
        with fake_http(per_account(perso=usage(30), pro=idle_usage())):
            self.d.tick(self.settings, NOW)
        self.assertEqual(self.started, [])

    def test_expiring_switch_executed(self):
        ok = subprocess.CompletedProcess([], 0, "basculé", "")
        with fake_http(per_account(perso=usage(40, reset_min=200), pro=usage(30, reset_min=40))), \
                mock.patch.object(core, "run_ccs", return_value=ok) as run:
            self.d.tick(self.settings, NOW)
        run.assert_called_once_with(["use", "pro"], timeout=120)
        detail = self.store_db.last_event("switch").detail
        self.assertEqual(detail["mode"], "early")
        self.assertEqual((detail["lost"], detail["expiring"]), (70.0, "pro"))

    def test_precise_wake_before_reset(self):
        with fake_http(per_account(perso=usage(30, reset_min=3), pro=usage(5, reset_min=250))):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 210, delta=1)

    def hours_from_now(self, start_min, end_min):
        """Plage dont le début/la fin sont à `start_min`/`end_min` minutes de NOW (heure locale)."""
        def at(m):
            return (NOW + timedelta(minutes=m)).astimezone().strftime("%H:%M")
        return {"start": at(start_min), "end": at(end_min), "days": list(range(7))}

    def test_wakes_up_at_the_start_of_the_range(self):
        # Hors plage, début dans 2 min : le sommeil de 5 min ne doit pas le dépasser.
        self.settings["orchestrator"]["active_hours"] = self.hours_from_now(2, 600)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 120 + daemon.EDGE_MARGIN_S, delta=1)

    def test_wakes_up_at_the_end_of_the_range(self):
        self.settings["orchestrator"]["active_hours"] = self.hours_from_now(-60, 2)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 120 + daemon.EDGE_MARGIN_S, delta=1)

    def test_edge_wake_keeps_a_one_second_floor(self):
        self.settings["orchestrator"]["active_hours"] = self.hours_from_now(1, 600)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW + timedelta(seconds=59.9))
        self.assertGreaterEqual(delay, 1.0)
        self.assertLess(delay, 5)

    def test_far_edge_does_not_shorten_the_poll(self):
        self.settings["orchestrator"]["active_hours"] = self.hours_from_now(120, 600)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertEqual(delay, 300)

    def test_orchestrator_disabled_ignores_the_range(self):
        self.settings["orchestrator"]["enabled"] = False
        self.settings["orchestrator"]["active_hours"] = self.hours_from_now(2, 600)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertEqual(delay, 300)

    def test_state_contains_plan(self):
        with fake_http(per_account(perso=usage(30), pro=idle_usage())):
            self.d.tick(self.settings, NOW)
        o = self.state()["orchestrator"]
        self.assertTrue(o["enabled"])
        self.assertTrue(o["active_now"])
        self.assertTrue(any(w["name"] == "perso" and w["kind"] == "current" for w in o["plan"]))


class ReviewDaemonTest(OrchestratorBase):
    def test_no_expiring_switch_when_auto_switch_disabled(self):
        self.settings["auto_switch"]["enabled"] = False
        with fake_http(per_account(perso=usage(40, reset_min=200), pro=usage(30, reset_min=40))), \
                mock.patch.object(core, "run_ccs") as run:
            self.d.tick(self.settings, NOW)
        run.assert_not_called()

    def test_failed_switch_does_not_notify(self):
        ko = subprocess.CompletedProcess([], 1, "", "ccs: erreur")
        with fake_http(per_account(perso=usage(40, reset_min=200), pro=usage(30, reset_min=40))), \
                mock.patch.object(core, "run_ccs", return_value=ko):
            self.d.tick(self.settings, NOW)
        self.assertFalse(any("Bascule" in a.title for a in self.sent))

    def test_stale_warmup_dirs_cleaned_at_start(self):
        import tempfile
        leftover = tempfile.mkdtemp(prefix="ccs-warmup-")
        daemon.clean_warmup_leftovers()
        self.assertFalse(os.path.exists(leftover))


class PauseDaemonTest(OrchestratorBase):
    def test_pause_blocks_auto_switch(self):
        pause.set_pause(NOW + timedelta(hours=1), now=NOW)
        with fake_http(per_account(perso=usage(99), pro=usage(5))), \
                mock.patch.object(core, "run_ccs") as run:
            self.d.tick(self.settings, NOW)
        run.assert_not_called()
        st = self.state()
        self.assertIn("pause", st["auto_switch"]["decision"]["reason"])
        self.assertTrue(st["auto_switch"]["enabled"])  # le réglage n'est pas touché
        self.assertTrue(st["auto_switch"]["paused"])
        self.assertTrue(st["orchestrator"]["paused"])
        self.assertEqual(st["pause"]["until"], (NOW + timedelta(hours=1)).isoformat())
        self.assertFalse(any("Bascule" in a.title or "épuisés" in a.title for a in self.sent))

    def test_pause_blocks_orchestrator_starts(self):
        pause.set_pause(None, now=NOW)
        self.settings["orchestrator"]["stagger"] = False
        with fake_http(per_account(perso=usage(30), pro=idle_usage())):
            self.d.tick(self.settings, NOW)
        self.assertEqual(self.started, [])
        o = self.state()["orchestrator"]
        self.assertTrue(all(w["kind"] == "current" for w in o["plan"]))
        self.assertIsNone(o["next_wake"])
        self.assertIsNone(self.state()["pause"]["until"])

    def test_pause_blocks_expiring_switch(self):
        pause.set_pause(None, now=NOW)
        with fake_http(per_account(perso=usage(40, reset_min=200), pro=usage(30, reset_min=40))), \
                mock.patch.object(core, "run_ccs") as run:
            self.d.tick(self.settings, NOW)
        run.assert_not_called()

    def test_pause_lifted_at_deadline(self):
        pause.set_pause(NOW - timedelta(minutes=1), now=NOW - timedelta(hours=1))
        ok = subprocess.CompletedProcess([], 0, "basculé", "")
        with fake_http(per_account(perso=usage(99), pro=usage(5))), \
                mock.patch.object(core, "run_ccs", return_value=ok) as run:
            self.d.tick(self.settings, NOW)
            self.d.tick(self.settings, NOW + timedelta(seconds=60))
        run.assert_called_once_with(["use", "pro"], timeout=120)
        self.assertIsNone(self.state()["pause"])
        self.assertFalse(self.state()["auto_switch"]["paused"])
        self.assertEqual([a.title for a in self.sent].count("Pause terminée"), 1)
        self.assertFalse((self.store / "pause.json").exists())

    def test_wakes_up_at_pause_end(self):
        self.settings["orchestrator"]["enabled"] = False
        pause.set_pause(NOW + timedelta(minutes=2), now=NOW)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 121, delta=1)

    def test_pause_until_start_of_range_wakes_once(self):
        # Pause « demain » = début de plage : un seul réveil, à l'échéance (+1 s).
        self.settings["orchestrator"]["active_hours"] = {
            "start": (NOW + timedelta(minutes=2)).astimezone().strftime("%H:%M"),
            "end": "23:59", "days": list(range(7))}
        pause.set_pause(NOW + timedelta(minutes=2), now=NOW)
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 121, delta=1)

    def test_no_pause_in_state_by_default(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        st = self.state()
        self.assertIsNone(st["pause"])
        self.assertFalse(st["auto_switch"]["paused"])


class UpdateStateTest(DaemonBase):
    def test_newer_release_shown_in_state(self):
        write(self.store / "updates.json", {"checked_at": NOW.timestamp(), "latest": {
            "version": "99.0.0", "url": "https://github.com/mawena/CCS/releases/tag/v99.0.0",
            "name": "CCS 99.0.0"}})
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        self.assertEqual(self.state()["update"]["version"], "99.0.0")
        self.assertIn("github.com/mawena/CCS", self.state()["update"]["url"])
        self.settings["updates"]["enabled"] = False
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW + timedelta(minutes=5))
        self.assertIsNone(self.state()["update"])

    def test_no_update_in_state_without_cache(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        self.assertIsNone(self.state()["update"])


class SelfRestartTest(unittest.TestCase):
    def test_code_stamp_changes_when_package_updated(self):
        import tempfile, time as _t
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d))
        p = os.path.join(d, "x.py")
        open(p, "w").write("a")
        before = daemon.code_stamp(d)
        os.utime(p, (_t.time() + 10, _t.time() + 10))
        self.assertNotEqual(daemon.code_stamp(d), before)
        self.assertEqual(daemon.EXIT_UPDATED, 75)


class RateLimitTest(DaemonBase):
    def test_rate_limited_account_not_refetched_for_5_min(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        err = core.UsageError("HTTP 429 : rate limited")
        with fake_http(per_account(perso=usage(31), pro=err)):
            self.d.tick(self.settings, NOW + timedelta(minutes=5))
        self.d.last_full = None  # relevé complet forcé : seul le délai de 5 min doit épargner pro
        with fake_http(per_account(perso=usage(32), pro=usage(6))) as calls:
            self.d.tick(self.settings, NOW + timedelta(minutes=7))
        fetched = [c[3]["Authorization"] for c in calls]
        self.assertNotIn("Bearer AT-pro", fetched)


class ActionsAndSessionsTest(DaemonBase):
    def test_notification_action_switches(self):
        with fake_http(per_account(perso=usage(30), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        ok = subprocess.CompletedProcess([], 0, "basculé", "")
        with mock.patch.object(core, "run_ccs", return_value=ok) as run:
            self.assertTrue(self.d.handle_action("use:pro", NOW))
        run.assert_called_once_with(["use", "pro"], timeout=120)
        ev = self.store_db.last_event("switch")
        self.assertEqual((ev.profile, ev.detail["mode"], ev.detail.get("via")), ("pro", "manual", "notification"))

    def test_notification_action_refused_for_unknown_or_active(self):
        with mock.patch.object(core, "run_ccs") as run:
            self.assertFalse(self.d.handle_action("use:inconnu", NOW))
            self.assertFalse(self.d.handle_action("use:perso", NOW))   # déjà actif
            self.assertFalse(self.d.handle_action("rm:pro", NOW))
        run.assert_not_called()

    def _sess(self, pid, state, since):
        from ccs_app.sessions import Session
        return Session(pid, f"s{pid}", f"gigit-{pid}", "/w/GiGit", "GiGit", state, None,
                       NOW.timestamp() - 3600, since, "interactive", "cli")

    def test_session_finished_notified_once(self):
        from ccs_app import sessions
        t = NOW.timestamp()
        seq = [[self._sess(1, "busy", t - 300)], [self._sess(1, "idle", t)], [self._sess(1, "busy", t + 10)],
               [self._sess(1, "idle", t + 100)]]
        with mock.patch.object(sessions, "list_sessions", side_effect=seq):
            for i in range(4):
                self.d.on_sessions(self.settings, NOW + timedelta(seconds=[0, 1, 10, 100][i]))
        titles = [a.title for a in self.sent]
        self.assertEqual(titles, ["GiGit a terminé"])

    def test_session_alerts_can_be_disabled(self):
        from ccs_app import sessions
        self.settings["alerts"]["sessions"] = False
        t = NOW.timestamp()
        with mock.patch.object(sessions, "list_sessions",
                               side_effect=[[self._sess(1, "busy", t - 300)], [self._sess(1, "waiting", t)]]):
            self.d.on_sessions(self.settings, NOW)
            self.d.on_sessions(self.settings, NOW)
        self.assertEqual(self.sent, [])


class WaitingReminderTest(ActionsAndSessionsTest):
    """Rappel unique quand une session attend une réponse depuis plus de N minutes."""

    def run_seq(self, steps):
        """steps : [(secondes après NOW, [sessions])] ; renvoie les titres notifiés."""
        from ccs_app import sessions
        with mock.patch.object(sessions, "list_sessions", side_effect=[s for _, s in steps]):
            for offset, _ in steps:
                self.d.on_sessions(self.settings, NOW + timedelta(seconds=offset))
        return [a.title for a in self.sent]

    def test_reminder_after_ten_minutes_once(self):
        t = NOW.timestamp()
        waiting = [self._sess(1, "waiting", t)]
        titles = self.run_seq([(0, [self._sess(1, "busy", t - 300)]), (1, waiting),
                               (300, waiting), (601, waiting), (1200, waiting), (3600, waiting)])
        self.assertEqual(titles, ["GiGit attend ta réponse", "GiGit attend toujours ta réponse"])
        self.assertIn("10 min", self.sent[-1].body)

    def test_reminder_again_after_a_new_wait(self):
        t = NOW.timestamp()
        titles = self.run_seq([(0, []), (601, [self._sess(1, "waiting", t)]),
                               (700, [self._sess(1, "busy", t + 700)]),
                               (800, [self._sess(1, "waiting", t + 800)]),
                               (1401, [self._sess(1, "waiting", t + 800)]),
                               (1500, [self._sess(1, "waiting", t + 800)])])
        self.assertEqual(titles.count("GiGit attend toujours ta réponse"), 2)

    def test_no_reminder_for_a_wait_older_than_the_service(self):
        # Service (re)démarré alors que la session attend depuis 1 h : pas de rappel.
        t = NOW.timestamp()
        old = [self._sess(1, "waiting", t - 3600)]
        self.assertEqual(self.run_seq([(0, old), (60, old), (600, old)]), [])

    def test_wait_started_just_before_the_service_is_reminded(self):
        t = NOW.timestamp()
        recent = [self._sess(1, "waiting", t - 300)]
        self.assertEqual(self.run_seq([(0, recent), (301, recent)]),
                         ["GiGit attend toujours ta réponse"])

    def test_threshold_setting(self):
        self.settings["alerts"]["waiting_reminder_min"] = 2
        t = NOW.timestamp()
        w = [self._sess(1, "waiting", t)]
        self.assertEqual(self.run_seq([(0, []), (60, w), (121, w)]),
                         ["GiGit attend toujours ta réponse"])

    def test_can_be_disabled(self):
        self.settings["alerts"]["waiting_reminder"] = False
        t = NOW.timestamp()
        w = [self._sess(1, "waiting", t)]
        self.assertEqual(self.run_seq([(0, []), (700, w), (1400, w)]), [])

    def test_independent_from_immediate_session_notifications(self):
        # Notifications immédiates coupées : le rappel (plus discret) reste possible.
        self.settings["alerts"]["sessions"] = False
        t = NOW.timestamp()
        titles = self.run_seq([(0, [self._sess(1, "busy", t - 300)]),
                               (1, [self._sess(1, "waiting", t)]),
                               (601, [self._sess(1, "waiting", t)])])
        self.assertEqual(titles, ["GiGit attend toujours ta réponse"])

    def test_session_without_state_date_counts_from_first_sight(self):
        steps = [(0, []), (60, [self._sess(1, "waiting", 0)]), (600, [self._sess(1, "waiting", 0)]),
                 (661, [self._sess(1, "waiting", 0)])]
        self.assertEqual(self.run_seq(steps), ["GiGit attend toujours ta réponse"])

    def test_pure_selection_and_next_due(self):
        t = NOW.timestamp()
        cur = [self._sess(1, "waiting", t - 700), self._sess(2, "waiting", t - 100),
               self._sess(3, "busy", t - 900), self._sess(4, "waiting", t - 900)]
        due, next_at = daemon.waiting_reminders(cur, {4}, t, 600)
        self.assertEqual([s.pid for s in due], [1])
        self.assertEqual(next_at, t + 500)
        self.assertEqual(daemon.waiting_reminders([], set(), t, 600), ([], None))

    def test_tick_wakes_up_for_the_next_reminder(self):
        from ccs_app import sessions
        t = NOW.timestamp()
        self.d.prev_sessions = {}
        with fake_http(per_account(perso=usage(30), pro=usage(5))), \
                mock.patch.object(sessions, "list_sessions",
                                  return_value=[self._sess(1, "waiting", t - 500)]):
            delay = self.d.tick(self.settings, NOW)
        self.assertAlmostEqual(delay, 101, delta=1)


class ShowSessionTest(ActionsAndSessionsTest):
    """Clic sur une notification de session : l'application s'ouvre sur cette session."""

    def setUp(self):
        super().setUp()
        self.shown = []
        self.d.shower = lambda ref, token=None: self.shown.append((ref, token))

    def test_session_notifications_open_the_session(self):
        from ccs_app import sessions
        t = NOW.timestamp()
        self.settings["alerts"]["waiting_reminder_min"] = 2
        seq = [[self._sess(7, "busy", t - 300)], [self._sess(7, "waiting", t)], [self._sess(7, "waiting", t)]]
        with mock.patch.object(sessions, "list_sessions", side_effect=seq):
            for offset in (0, 1, 200):
                self.d.on_sessions(self.settings, NOW + timedelta(seconds=offset))
        self.assertEqual([a.title for a in self.sent], ["GiGit attend ta réponse",
                                                        "GiGit attend toujours ta réponse"])
        for a in self.sent:
            self.assertEqual(a.default, "show:7:s7")
            self.assertEqual(a.actions, (("show:7:s7", "Afficher"),))

    def test_finished_session_too(self):
        from ccs_app import sessions
        t = NOW.timestamp()
        with mock.patch.object(sessions, "list_sessions",
                               side_effect=[[self._sess(3, "busy", t - 300)], [self._sess(3, "idle", t)]]):
            self.d.on_sessions(self.settings, NOW)
            self.d.on_sessions(self.settings, NOW + timedelta(seconds=1))
        self.assertEqual(self.sent[0].default, "show:3:s3")

    def test_show_action_never_switches_nor_wakes_the_service(self):
        with mock.patch.object(core, "run_ccs") as run:
            self.assertFalse(self.d.handle_action("show:7:s7", NOW, token="jeton-42"))
        run.assert_not_called()
        self.assertEqual(self.shown, [("7:s7", "jeton-42")])

    def test_show_failure_is_not_fatal(self):
        def boom(ref, token=None):
            raise OSError("pas d'affichage")
        self.d.shower = boom
        self.assertFalse(self.d.handle_action("show:7", NOW))

    def test_other_alerts_have_no_default_action(self):
        with fake_http(per_account(perso=usage(96), pro=usage(5))):
            self.d.tick(self.settings, NOW)
        self.assertTrue(self.sent)
        self.assertTrue(all(a.default is None for a in self.sent))


class ActionRevalidationTest(DaemonBase):
    def test_button_refused_when_target_no_longer_good(self):
        with fake_http(per_account(perso=usage(30), pro=usage(99))):
            self.d.tick(self.settings, NOW)
        with mock.patch.object(core, "run_ccs") as run:
            self.assertFalse(self.d.handle_action("use:pro", NOW + timedelta(minutes=1)))
        run.assert_not_called()
        self.assertIn("pro", self.sent[-1].title)

    def test_button_refused_when_target_data_stale(self):
        with fake_http(per_account(perso=usage(30), pro=usage(10))):
            self.d.tick(self.settings, NOW)
        with mock.patch.object(core, "run_ccs") as run:
            self.assertFalse(self.d.handle_action("use:pro", NOW + timedelta(hours=2)))
        run.assert_not_called()
