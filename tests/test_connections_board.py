import base64
import json
import unittest

from ccs_app import connections_board as cb

NOW = 1_800_000_000.0
ACC = {"accountUuid": "a", "organizationUuid": "o", "emailAddress": "c@x"}


def live(ok=True, exp_days=None):
    oauth = {"refreshToken": "r"}
    if exp_days is not None:
        oauth["refreshTokenExpiresAt"] = (NOW + exp_days * 86400) * 1000
    l = {"key": "a|o", "ok": ok, "cfg": True}
    if ok:
        l.update(account=ACC, oauth={"claudeAiOauth": oauth})
    return l


def codex(data):
    return {cb.CODEX_AUTH: {"m": NOW - 10, "d": base64.b64encode(json.dumps(data).encode()).decode()}}


class BoardTest(unittest.TestCase):
    def test_states_and_alerts(self):
        views = {
            "ici": {"l": live(exp_days=2), "p": {"perso": {"account": ACC}},
                    "f": {**codex({"tokens": {"refresh_token": "x"}, "last_refresh": "2027-01-01T00:00:00Z"}),
                          ".config/k/gemini": {"m": 1, "d": ""}}},
            "lp-home": {"l": live(ok=False), "p": {"perso": {"account": ACC}}, "f": {}},
            "neuve": {"l": {"key": None, "ok": False, "cfg": False}, "f": {}},
        }
        b = cb.board(views, {}, [("lp-work", "injoignable (TimeoutExpired)"), ("réseau", "x")],
                     {".config/k/gemini": "Gemini"}, now=NOW)
        m = {x["id"]: x for x in b["machines"]}
        self.assertEqual(m["ici"]["claude"]["state"], "ok")
        self.assertEqual(m["ici"]["codex"]["state"], "ok")
        self.assertTrue(m["ici"]["keys"]["Gemini"])
        self.assertFalse(m["lp-home"]["keys"]["Gemini"])
        self.assertEqual(m["lp-home"]["claude"], {"state": "dead", "account": "c@x", "expires": None})
        self.assertEqual(m["neuve"]["claude"]["state"], "absent")
        levels = [(a["level"], a["machine"], a["kind"]) for a in b["alerts"]]
        self.assertEqual(levels[0], ("error", "lp-home", "claude"))
        self.assertIn(("warn", "ici", "claude-exp"), levels)
        self.assertIn(("info", "lp-work", "reach"), levels)
        self.assertEqual(b["unreachable"], [{"id": "lp-work", "why": "injoignable (TimeoutExpired)"}])
        self.assertNotIn("x", json.dumps(m["ici"]["codex"]))   # aucun jeton dans le tableau

    def test_reconnected_and_codex_none(self):
        views = {"lp-home": {"l": live(ok=False), "f": {}}}
        b = cb.board(views, {"lp-home": ["+perso"]}, now=NOW)
        self.assertEqual(b["machines"][0]["claude"]["state"], "ok")
        self.assertEqual([a["kind"] for a in b["alerts"]], ["codex-none"])

    def test_codex_unreadable(self):
        views = {"ici": {"l": live(), "f": {cb.CODEX_AUTH: {"m": 1, "d": "!!"}}}}
        b = cb.board(views, now=NOW)
        self.assertEqual(b["machines"][0]["codex"]["state"], "dead")


if __name__ == "__main__":
    unittest.main()
