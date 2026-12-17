"""Tableau de bord du quota : niveaux, alertes, dépenses, commande."""

import unittest
from datetime import datetime, timedelta, timezone

from ccs_app import core, forecast, quota_view

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def account(name, session, weekly, error=None, active=False):
    reset = NOW + timedelta(days=2)
    return forecast.AccountState(name, active, [core.Limit("session", "Session", session, reset),
                                                core.Limit("weekly_all", "Semaine", weekly, reset)],
                                 NOW.timestamp(), error)


DATA = {"projects": ["A", "B"], "subscription": {"by_project": {"A": 10.0, "B": 2.0}},
        "api": {"by_project": {"A": 0.5}}}


class QuotaTest(unittest.TestCase):
    def test_levels(self):
        self.assertEqual([quota_view.level(p) for p in (10, 80, 95)], ["ok", "attention", "critique"])

    def test_alerts_ordered_and_blocking_error(self):
        rows = quota_view.account_rows([account("a", 85, 10), account("b", 96, 10),
                                        account("c", 1, 1, error="token refusé")], NOW)
        al = quota_view.alerts(rows)
        self.assertTrue(al[0].startswith("c : compte inutilisable"))
        self.assertTrue(al[1].startswith("b : limite presque atteinte"))
        self.assertTrue(al[2].startswith("a : à surveiller"))

    def test_spend_rows_top_and_totals(self):
        top, sub, api = quota_view.spend_rows(DATA, top=1)
        self.assertEqual(top, [("A", 10.0, 0.5)])
        self.assertEqual((sub, api), (12.0, 0.5))

    def test_command_output_and_usage(self):
        out = []
        self.assertEqual(quota_view.command([], accounts=[account("a", 10, 10, active=True)],
                                            projects_dir="/nonexistent", now=NOW.timestamp(), out=out.append), 0)
        self.assertIn("a (actif) : session 10 %", "\n".join(out))
        for bad in (["0"], ["x"], ["1", "2"], ["91"]):
            self.assertEqual(quota_view.command(bad, accounts=[], out=lambda _t: None), 2)

    def test_no_accounts_message(self):
        rows = []
        text = quota_view.format_text(rows, DATA, 7, NOW)
        self.assertIn("Aucun compte relevé", text)


if __name__ == "__main__":
    unittest.main()
