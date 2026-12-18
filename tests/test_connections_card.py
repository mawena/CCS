"""Tableau des connexions du bureau GTK : textes et mise en lignes (sans GTK)."""

import unittest

from ccs_app.gui import connections_card as cc

NOW = 1_000_000.0
BOARD = {"at": NOW - 300, "providers": ["OpenAI"], "alerts": [],
         "machines": [{"id": "vps", "claude": {"state": "ok", "account": "a@b.c", "expires": NOW + 5 * 86400},
                       "codex": {"state": "ok", "refreshed": NOW - 7200}, "keys": {"OpenAI": True}, "profiles": 2},
                      {"id": "pc", "claude": {"state": "dead", "account": "", "expires": None},
                       "codex": {"state": "absent", "refreshed": None}, "keys": {"OpenAI": False}, "profiles": 0}],
         "unreachable": [{"id": "portable", "why": "machine injoignable"}]}


class ConnectionsCardTest(unittest.TestCase):
    def test_textes(self):
        self.assertEqual(cc.ago(NOW - 300, NOW), "il y a 5 min")
        self.assertEqual(cc.ago(None, NOW), "")
        self.assertEqual(cc.expiry(NOW + 5 * 86400, NOW), "expire dans 5 j")
        self.assertEqual(cc.expiry(NOW - 86400 * 2, NOW), "expirée")
        self.assertEqual(cc.state_info("dead"), ("error", "morte"))
        self.assertEqual(cc.state_info("ok")[1], "connecté")

    def test_cellules(self):
        head, rows, away = cc.cells(BOARD, NOW)
        self.assertEqual(head, ["Machine", "Claude", "Codex", "Clé OpenAI"])
        self.assertEqual(rows[0][1], ("ok", "a@b.c · expire dans 5 j"))
        self.assertEqual(rows[0][2], ("ok", "renouvelée il y a 2 h"))
        self.assertEqual(rows[0][3], ("ok", ""))
        self.assertEqual(rows[1][1][0], "dead")
        self.assertEqual(rows[1][3], ("absent", ""))
        self.assertEqual(away, [("portable", "machine injoignable")])


if __name__ == "__main__":
    unittest.main()
