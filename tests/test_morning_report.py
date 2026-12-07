"""Compte rendu du matin (phase 74) : période, collecte, mise en forme, envoi simulé.

Aucun vrai mail n'est envoyé : `send_mail` reçoit un `runner` factice, `command` et `run`
une fonction d'envoi factice.
"""

import argparse
import copy
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from ccs_app import morning_report as mr, settings, tasks
from ccs_app.costs import Answer
from ccs_app.settings import DEFAULTS
from tests.helpers import HomeTestCase, write

# Mardi 10 novembre 2026, 07:00 heure locale.
NOW = datetime(2026, 11, 10, 7, 0).astimezone()
START = datetime(2026, 11, 9, 20, 0).astimezone()


def ts(*args):
    return datetime(*args).astimezone().timestamp()


def cfg(**kw):
    c = copy.deepcopy(DEFAULTS["morning_report"])
    c.update(kw)
    return c


def conf(**kw):
    s = copy.deepcopy(DEFAULTS)
    s["morning_report"].update(kw)
    return s


def task(id, state, message="corriger le bug", **kw):
    return tasks.Task(id=id, message=message, cwd="/p/Projet", state=state, **kw)


def report(**kw):
    r = mr.MorningReport(start=START, end=NOW)
    for k, v in kw.items():
        setattr(r, k, v)
    return r


class PeriodTest(unittest.TestCase):
    def test_due_time_and_night_start(self):
        self.assertEqual(mr.due_time(cfg(time="06:30"), NOW), NOW.replace(hour=6, minute=30))
        self.assertEqual(mr.night_start(cfg(), NOW), START)
        # Heure du rapport plus tardive que le début de la nuit : le jour même.
        late = NOW.replace(hour=21)
        self.assertEqual(mr.night_start(cfg(), late), late.replace(hour=20))

    def test_invalid_hour_falls_back(self):
        self.assertEqual(mr.due_time(cfg(time="25:00"), NOW).hour, 7)
        self.assertEqual(mr.night_start(cfg(night_start="x"), NOW), START)

    def test_report_key(self):
        self.assertEqual(mr.report_key(NOW), "morning_report:2026-11-10")


class DueKeyTest(unittest.TestCase):
    def setUp(self):
        mr.clear_jobs()
        self.addCleanup(mr.clear_jobs)

    def test_disabled(self):
        self.assertIsNone(mr.due_key(conf(enabled=False), NOW, set()))

    def test_window(self):
        s = conf(enabled=True)
        self.assertIsNone(mr.due_key(s, NOW - timedelta(minutes=1), set()))
        self.assertEqual(mr.due_key(s, NOW, set()), "morning_report:2026-11-10")
        self.assertEqual(mr.due_key(s, NOW + timedelta(hours=5), set()), "morning_report:2026-11-10")
        self.assertIsNone(mr.due_key(s, NOW + timedelta(hours=mr.DUE_HOURS), set()))

    def test_already_sent(self):
        self.assertIsNone(mr.due_key(conf(enabled=True), NOW, {"morning_report:2026-11-10"}))

    def test_retry_after_failure(self):
        s = conf(enabled=True)
        record = mock.Mock()
        with self.assertLogs("ccs.morning_report", "ERROR"):
            ok = mr.run(s, NOW, "morning_report:2026-11-10", record,
                        build=lambda a, b: report(),
                        send=mock.Mock(side_effect=mr.SendError("non")))
        self.assertFalse(ok)
        record.assert_not_called()
        self.assertIsNone(mr.due_key(s, NOW + timedelta(minutes=10), set()))
        later = NOW + timedelta(seconds=mr.RETRY_AFTER_S + 1)
        self.assertEqual(mr.due_key(s, later, set()), "morning_report:2026-11-10")


class CollectTest(unittest.TestCase):
    def test_open_chats(self):
        with tempfile.TemporaryDirectory() as d:
            write(Path(d) / "chats-1.json", {"chats": [
                {"chat_id": "a", "title": " Phase 74 ", "cwd": "/p/CCS", "busy": True},
                {"chat_id": "b", "title": "", "cwd": "/p/Autre"}]})
            write(Path(d) / "chats-2.json", {"chats": [{"chat_id": "a", "title": "doublon"}]})
            old = Path(d) / "chats-3.json"
            write(old, {"chats": [{"chat_id": "c", "title": "ancien"}]})
            past = (START - timedelta(days=3)).timestamp()
            os.utime(old, (past, past))
            (Path(d) / "chats-4.json").write_text("illisible")
            chats = mr.open_chats(START, d)
        self.assertEqual(chats, [{"title": "Phase 74", "cwd": "/p/CCS", "busy": True},
                                 {"title": "", "cwd": "/p/Autre", "busy": False}])

    def test_build_report(self):
        in_night = ts(2026, 11, 10, 2, 0)
        before = ts(2026, 11, 9, 12, 0)
        task_list = [
            task("t1", tasks.DONE, finished=in_night, duration=65),
            task("t2", tasks.FAILED, finished=in_night, error="limite"),
            task("t3", tasks.RUNNING, started=in_night),
            task("t4", tasks.DONE, finished=before),
            task("t5", tasks.QUEUED, repeat="daily",
                 extra={"last_run": {"state": tasks.DONE, "finished": in_night, "duration": 30}}),
        ]
        jobs = [
            {"id": "j1", "text": "pytest", "machine": "modal", "state": "done", "created": in_night,
             "ended": in_night},
            {"id": "j2", "text": "gradle", "machine": "lp-home", "state": "failed", "code": 1,
             "created": in_night, "ended": in_night},
            {"id": "j3", "text": "vieux", "state": "done", "created": before, "ended": before},
        ]
        waiting = [mock.Mock(name="s", state="waiting", project="CCS"),
                   mock.Mock(state="idle", project="X")]
        waiting[0].name = "chat-1"
        with mock.patch("ccs_app.sessions.state_label", return_value="attend une permission"):
            r = mr.build_report(START, NOW, projects_dir=Path("/nulle/part"), chats=[],
                                sessions_list=waiting, task_list=task_list, jobs=jobs, answers={})
        self.assertEqual([t.id for t in r.launched], ["t3"])
        self.assertEqual([(t.id, s) for t, s, _ in r.done], [("t1", tasks.DONE), ("t5", tasks.DONE)])
        self.assertEqual(len(r.failed), 2)
        self.assertIn("tâche t2", r.failed[0])
        self.assertIn("limite", r.failed[0])
        self.assertIn("travail distant j2", r.failed[1])
        self.assertIn("code 1", r.failed[1])
        self.assertEqual(len(r.remote), 1)
        self.assertIn("pytest sur modal", r.remote[0])
        self.assertEqual(r.waiting, [("chat-1", "CCS", "attend une permission")])
        self.assertEqual(r.cost.reponses, 0)


class FormatTest(unittest.TestCase):
    def test_empty_report(self):
        r = mr.build_report(START, NOW, projects_dir=Path("/nulle/part"), chats=[], sessions_list=[],
                            task_list=[], jobs=[], answers={})
        text = mr.format_text(r)
        self.assertTrue(text.startswith("Compte rendu de la nuit du"))
        self.assertIn("(20:00 – 07:00)", text)
        for line in ("• aucun chat ouvert", "• rien n'attend", "• aucune tâche cette nuit",
                     "• aucun échec", "• aucune activité de Claude Code"):
            self.assertIn(line, text)
        self.assertNotIn("Travaux distants", text)
        self.assertEqual(mr.subject(r), "CCS : compte rendu du " + mr.weekly_report._date(NOW))

    def test_full_report(self):
        answers = {"/p/CCS": [Answer(ts(2026, 11, 10, 1), "claude-opus-4-5", "/p/CCS",
                                     (1000, 500, 0, 0, 0), 1.5)]}
        r = mr.build_report(START, NOW, projects_dir=Path("/nulle/part"),
                            chats=[{"title": "Phase 74", "cwd": "/p/CCS", "busy": True}],
                            sessions_list=[], task_list=[task("t1", tasks.DONE,
                                                              finished=ts(2026, 11, 10, 2))],
                            jobs=[], answers=answers)
        r.waiting = [("chat-1", "CCS", "attend")]
        r.failed = [f"échec {i}" for i in range(mr.MAX_LINES + 3)]
        text = mr.format_text(r)
        self.assertIn("• Phase 74 (CCS) — travaille", text)
        self.assertIn("• chat-1 (CCS) : attend", text)
        self.assertIn("• finie — t1 : corriger le bug", text)
        self.assertIn("• … et 3 autres", text)
        self.assertIn("1 réponse", text)
        self.assertIn("1 attente, 18 échecs", mr.subject(r))


class SendTest(unittest.TestCase):
    def test_send_ok(self):
        runner = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "envoyé : a → b\n", ""))
        out = mr.send_mail("Sujet", "corps", "x@mawena.cloud", "claude@mawena.cloud", runner=runner)
        self.assertEqual(out, "envoyé : a → b")
        argv = runner.call_args.args[0]
        self.assertEqual(argv[1:], ["envoyer", "claude@mawena.cloud", "x@mawena.cloud", "Sujet"])
        self.assertEqual(runner.call_args.kwargs["input"], "corps")

    def test_send_refused(self):
        runner = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "", "boom\nrefus"))
        with self.assertRaisesRegex(mr.SendError, "code 1.*refus"):
            mr.send_mail("S", "c", "x@y.fr", "a@b.fr", runner=runner)

    def test_send_cannot_start(self):
        runner = mock.Mock(side_effect=subprocess.TimeoutExpired("mailcow", 120))
        with self.assertRaises(mr.SendError):
            mr.send_mail("S", "c", "x@y.fr", "a@b.fr", runner=runner)

    def test_tool_missing(self):
        with mock.patch.object(mr, "mailcow_path", return_value=None), \
                mock.patch("subprocess.run") as real:
            with self.assertRaisesRegex(mr.SendError, "introuvable"):
                mr.send_mail("S", "c", "x@y.fr", "a@b.fr")
            real.assert_not_called()


class CommandTest(unittest.TestCase):
    def parse(self, *argv):
        p = argparse.ArgumentParser()
        mr.add_arguments(p)
        return p.parse_args(list(argv))

    def test_dry_run_does_not_send(self):
        send = mock.Mock()
        for flag in ("--dry-run", "--afficher"):
            code, text = mr.command(self.parse(flag), now=NOW, settings=conf(),
                                    build=lambda a, b: report(), send=send)
            self.assertEqual(code, 0)
            self.assertTrue(text.startswith("Sujet : CCS : compte rendu du"))
            self.assertIn("À : charles.gamligo@mawena.cloud", text)
        send.assert_not_called()

    def test_send_simulated(self):
        send = mock.Mock()
        seen = []
        code, text = mr.command(self.parse("--to", "moi@mawena.cloud"), now=NOW, settings=conf(),
                                build=lambda a, b: seen.append((a, b)) or report(), send=send)
        self.assertEqual((code, text), (0, "Compte rendu envoyé à moi@mawena.cloud."))
        self.assertEqual(seen, [(START, NOW)])
        subj, body, to, sender = send.call_args.args
        self.assertEqual((to, sender), ("moi@mawena.cloud", "claude@mawena.cloud"))
        self.assertIn("Chats actifs", body)

    def test_errors(self):
        send = mock.Mock()
        code, text = mr.command(self.parse("--to", "pas une adresse"), now=NOW, settings=conf(),
                                build=lambda a, b: report(), send=send)
        self.assertEqual(code, 2)
        code, text = mr.command(self.parse(), now=NOW, settings=conf(), build=lambda a, b: report(),
                                send=mock.Mock(side_effect=mr.SendError("refus")))
        self.assertEqual((code, text), (1, "Compte rendu non envoyé : refus"))
        code, _ = mr.command(self.parse(), now=NOW, settings=conf(),
                             build=mock.Mock(side_effect=OSError("x")), send=send)
        self.assertEqual(code, 1)
        send.assert_not_called()


class RunTest(unittest.TestCase):
    def setUp(self):
        mr.clear_jobs()
        self.addCleanup(mr.clear_jobs)

    def test_run_records_on_success(self):
        record, send = mock.Mock(), mock.Mock()
        s = conf(enabled=True, to="a@mawena.cloud")
        self.assertTrue(mr.run(s, NOW, "morning_report:2026-11-10", record,
                               build=lambda a, b: report(), send=send))
        record.assert_called_once()
        self.assertEqual(record.call_args.args[0], "morning_report:2026-11-10")
        self.assertEqual(send.call_args.args[2:], ("a@mawena.cloud", "claude@mawena.cloud"))
        # Envoyé : la clé n'est plus due.
        self.assertIsNone(mr.due_key(s, NOW, {"morning_report:2026-11-10"}))


class SettingsTest(HomeTestCase):
    def load(self, data):
        write(self.store / "settings.json", data)
        return settings.load_settings()

    def test_defaults(self):
        d = settings.DEFAULTS["morning_report"]
        self.assertFalse(d["enabled"])
        self.assertEqual((d["time"], d["to"], d["from"]),
                         ("07:00", "charles.gamligo@mawena.cloud", "claude@mawena.cloud"))

    def test_valid_and_invalid(self):
        s = self.load({"morning_report": {"enabled": True, "time": "06:15", "night_start": "22:00",
                                          "to": "a@mawena.cloud, b@mawena.cloud"}})
        m = s["morning_report"]
        self.assertTrue(m["enabled"])
        self.assertEqual((m["time"], m["night_start"]), ("06:15", "22:00"))
        self.assertEqual(m["to"], "a@mawena.cloud, b@mawena.cloud")
        s = self.load({"morning_report": {"time": "7h", "night_start": "24:00", "to": "personne",
                                          "from": "a@b.fr, c@d.fr"}})
        m, d = s["morning_report"], settings.DEFAULTS["morning_report"]
        self.assertEqual((m["time"], m["night_start"], m["to"], m["from"]),
                         (d["time"], d["night_start"], d["to"], d["from"]))

    def test_emails_ok(self):
        self.assertTrue(settings._emails_ok("a@b.fr"))
        self.assertFalse(settings._emails_ok("a@b.fr,c@d.fr"))
        self.assertTrue(settings._emails_ok("a@b.fr,c@d.fr", several=True))
        for bad in ("", "a@b", "a b@c.fr", None, 3):
            self.assertFalse(settings._emails_ok(bad, several=True))


if __name__ == "__main__":
    unittest.main()
