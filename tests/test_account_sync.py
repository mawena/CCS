"""Synchro des comptes Claude entre machines : l'agent réel sur deux HOME temporaires."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

from ccs_app import account_sync


def _profile(home, name, uuid, expires, active=False):
    d = Path(home) / ".claude-accounts" / name
    d.mkdir(parents=True, exist_ok=True)
    acc = {"accountUuid": uuid, "organizationUuid": "org", "emailAddress": f"{name}@x"}
    (d / "account.json").write_text(json.dumps(acc))
    oauth = {"claudeAiOauth": {"accessToken": f"a-{name}-{expires}", "refreshToken": "r", "expiresAt": expires}}
    (d / "oauth.json").write_text(json.dumps(oauth))
    if active:
        cfg = Path(home) / ".claude"
        cfg.mkdir(exist_ok=True)
        (cfg / ".credentials.json").write_text(json.dumps(oauth))
        (Path(home) / ".claude.json").write_text(json.dumps({"oauthAccount": acc}))


def _runner(home):
    env = {k: v for k, v in os.environ.items() if k not in ("CCS_HOME", "CLAUDE_CONFIG_DIR")}
    env["HOME"] = str(home)

    def run(action, data=None, timeout=30):
        return subprocess.run(["python3", "-c", account_sync.AGENT, action], input=data,
                              capture_output=True, text=True, timeout=timeout, env=env)
    return run


def _dead_live(home, uuid=None):
    """Connexion vivante effacée par Claude Code après un refus (jeton de renouvellement vide)."""
    cfg = Path(home) / ".claude"
    cfg.mkdir(exist_ok=True)
    (cfg / ".credentials.json").write_text(json.dumps(
        {"claudeAiOauth": {"accessToken": "", "refreshToken": "", "expiresAt": 0}}))
    acc = {"accountUuid": uuid, "organizationUuid": "org"} if uuid else None
    (Path(home) / ".claude.json").write_text(json.dumps({"oauthAccount": acc} if acc else {"numStartups": 3}))


def _live(home):
    creds = json.loads((Path(home) / ".claude" / ".credentials.json").read_text())["claudeAiOauth"]
    acc = json.loads((Path(home) / ".claude.json").read_text()).get("oauthAccount") or {}
    return creds, acc


def _expires(home, name):
    f = Path(home) / ".claude-accounts" / name / "oauth.json"
    return json.loads(f.read_text())["claudeAiOauth"]["expiresAt"]


class AccountSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.a = Path(self.tmp.name) / "a"
        self.b = Path(self.tmp.name) / "b"
        self.a.mkdir()
        self.b.mkdir()
        self.calls = lambda only=None: ({"a": _runner(self.a), "b": _runner(self.b)}, [])

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_profile_and_fresher_token_cross_over(self):
        _profile(self.a, "un", "u1", 100, active=True)
        _profile(self.b, "un", "u1", 200)
        _profile(self.b, "deux", "u2", 50, active=True)
        res = account_sync.sync(runners_fn=self.calls)
        self.assertEqual(res["machines"], ["a", "b"])
        self.assertEqual(_expires(self.a, "un"), 200)          # jeton plus récent reçu
        self.assertEqual(_expires(self.a, "deux"), 50)         # nouveau profil reçu
        creds = json.loads((self.a / ".claude" / ".credentials.json").read_text())
        self.assertEqual(creds["claudeAiOauth"]["expiresAt"], 200)   # actif mis à jour
        again = account_sync.sync(runners_fn=self.calls)
        self.assertFalse(any(again["recu"].values()))

    def test_same_name_other_account_is_not_overwritten(self):
        _profile(self.a, "un", "u1", 100)
        _profile(self.b, "un", "autre", 900)
        account_sync.sync(runners_fn=self.calls)
        self.assertEqual(_expires(self.a, "un"), 100)
        self.assertEqual(_expires(self.b, "un"), 900)

    def test_removal_spreads_but_never_the_active_one(self):
        _profile(self.a, "un", "u1", 100)
        _profile(self.a, "deux", "u2", 100, active=True)
        _profile(self.b, "un", "u1", 100)
        _profile(self.b, "deux", "u2", 100)
        tombs = {"un": {"key": "u1|org", "at": time.time() + 5},
                 "deux": {"key": "u2|org", "at": time.time() + 5}}
        (self.b / ".claude-accounts" / ".supprimes.json").write_text(json.dumps(tombs))
        res = account_sync.sync(runners_fn=self.calls)
        self.assertFalse((self.a / ".claude-accounts" / "un").exists())
        self.assertFalse((self.b / ".claude-accounts" / "un").exists())
        self.assertTrue((self.a / ".claude-accounts" / "deux").exists())   # actif : gardé
        self.assertIn("-un", res["recu"]["a"])

    def test_readded_after_removal_comes_back(self):
        _profile(self.a, "un", "u1", 100)
        tombs = {"un": {"key": "u1|org", "at": time.time() - 3600}}
        (self.b / ".claude-accounts").mkdir(parents=True)
        (self.b / ".claude-accounts" / ".supprimes.json").write_text(json.dumps(tombs))
        account_sync.sync(runners_fn=self.calls)
        self.assertEqual(_expires(self.b, "un"), 100)

    def test_active_profile_is_never_buried_and_dead_login_comes_back(self):
        _profile(self.a, "m3", "u3", 500, active=True)            # machine centrale, connectée
        _profile(self.b, "m3", "u3", 100)
        _dead_live(self.b, "u3")                                    # b : connexion effacée
        tombs = {"m3": {"key": "u3|org", "at": time.time() + 60}}  # suppression plus récente
        (self.b / ".claude-accounts" / ".supprimes.json").write_text(json.dumps(tombs))
        res = account_sync.sync(runners_fn=self.calls, files_fn=lambda: [])
        self.assertEqual(_expires(self.b, "m3"), 500)
        creds, acc = _live(self.b)
        self.assertEqual((creds["refreshToken"], creds["expiresAt"], acc["accountUuid"]), ("r", 500, "u3"))
        self.assertIn("+m3", res["recu"]["b"])
        self.assertTrue((self.a / ".claude-accounts" / "m3").exists())
        for home in (self.a, self.b):   # suppression annulée partout
            t = json.loads((home / ".claude-accounts" / ".supprimes.json").read_text())["m3"]
            self.assertIsNone(t["key"])
        again = account_sync.sync(runners_fn=self.calls, files_fn=lambda: [])
        self.assertFalse(any(again["recu"].values()))

    def test_logged_out_machine_gets_the_connected_account(self):
        _profile(self.a, "un", "u1", 300, active=True)
        _dead_live(self.b)                                          # b : déconnecté, sans compte
        account_sync.sync(runners_fn=self.calls, files_fn=lambda: [])
        creds, acc = _live(self.b)
        self.assertEqual((creds["expiresAt"], acc["accountUuid"]), (300, "u1"))
        self.assertEqual(_expires(self.b, "un"), 300)
        self.assertEqual(json.loads((self.b / ".claude.json").read_text())["numStartups"], 3)

    def test_machine_without_claude_code_is_not_connected(self):
        _profile(self.a, "un", "u1", 300, active=True)
        account_sync.sync(runners_fn=self.calls, files_fn=lambda: [])
        self.assertFalse((self.b / ".claude" / ".credentials.json").exists())
        self.assertEqual(_expires(self.b, "un"), 300)               # le profil, lui, suit

    def test_connected_machine_keeps_its_own_account(self):
        _profile(self.a, "un", "u1", 300, active=True)
        _profile(self.b, "deux", "u2", 100, active=True)
        account_sync.sync(runners_fn=self.calls, files_fn=lambda: [])
        _creds, acc = _live(self.b)
        self.assertEqual(acc["accountUuid"], "u2")

    def test_shared_files_newest_wins(self):
        key = ".config/x/cle"
        for home, text, when in ((self.a, "ancienne", 1000), (self.b, "nouvelle", 2000)):
            f = home / key
            f.parent.mkdir(parents=True)
            f.write_text(text)
            os.utime(f, (when, when))
        codex = self.a / ".codex" / "auth.json"
        codex.parent.mkdir()
        codex.write_text('{"tokens": {}}')
        files = lambda: [key, ".codex/auth.json", "../dehors"]
        res = account_sync.sync(runners_fn=self.calls, files_fn=files)
        self.assertEqual((self.a / key).read_text(), "nouvelle")
        self.assertEqual(int((self.a / key).stat().st_mtime), 2000)
        self.assertEqual((self.a / key).stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.b / ".codex" / "auth.json").read_text(), '{"tokens": {}}')
        self.assertIn("~.codex/auth.json", res["recu"]["b"])
        self.assertTrue(any("fichier(s) de connexion" in l for l in account_sync.describe(res)))
        again = account_sync.sync(runners_fn=self.calls, files_fn=files)
        self.assertFalse(any(again["recu"].values()))

    def test_lp_work_is_left_out_unless_named(self):
        from ccs_app import distant
        machines = [distant.Machine(id="lp-work", online=True), distant.Machine(id="lp-home", online=True)]
        with mock.patch.dict(os.environ, {"CCS_NO_ACCOUNT_SYNC": ""}), \
                mock.patch.object(distant, "load_overrides", return_value=distant.Overrides()), \
                mock.patch.object(distant, "list_machines", return_value=machines), \
                mock.patch.object(distant, "ssh_port", return_value=22):
            calls, skipped = account_sync.runners()
            self.assertEqual(set(calls), {"ici", "lp-home"})
            self.assertEqual(skipped, [("lp-work", "écartée de CCS")])
            self.assertIn("lp-work", account_sync.runners(only=["lp-work"])[0])

    def test_unreachable_machine_is_skipped(self):
        def broken(action, data=None, timeout=30):
            raise subprocess.TimeoutExpired("ssh", timeout)
        _profile(self.a, "un", "u1", 100)
        res = account_sync.sync(runners_fn=lambda only=None: ({"a": _runner(self.a), "x": broken}, []))
        self.assertEqual(res["machines"], ["a"])
        self.assertEqual(res["absentes"][0][0], "x")
        self.assertTrue(account_sync.describe(res))


if __name__ == "__main__":
    unittest.main()
