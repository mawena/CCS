"""Carte OpenAI et Codex du bureau GTK : textes, niveaux de jauge, budget (sans GTK)."""

import time
import unittest
from datetime import datetime

from ccs_app.gui import openai_card as oc

S = {"month": "2026-12",
     "codex": {"today": {"total": 183000}, "month": {"total": 4_200_000}, "sessions": 1,
               "limits": [{"name": "5 h", "used_pct": 63.0, "resets_at": None, "window_min": 300},
                          {"name": "semaine", "used_pct": 85.0, "resets_at": 1_800_000_000, "window_min": 10080}]},
     "api": {"key": True, "month": 12.5, "today": 0.4, "at": None},
     "budget": {"monthly": 50.0, "pct": 25.0}}


class OpenAiCardTest(unittest.TestCase):
    def test_jetons_et_dollars(self):
        self.assertEqual(oc.tokens(183000), "183.0 k")
        self.assertEqual(oc.tokens(4_200_000), "4.20 M")
        self.assertEqual(oc.tokens(0), "0")
        self.assertEqual(oc.tokens(None), "0")
        self.assertEqual(oc.dollars(12.5), "12.50 $")
        self.assertEqual(oc.dollars(None), "—")
        self.assertEqual(oc.sessions_text(1), "1 session")
        self.assertEqual(oc.sessions_text(3), "3 sessions")

    def test_niveaux(self):
        self.assertEqual(oc.gauge_level(79.9), "")
        self.assertEqual(oc.gauge_level(80), "warn")
        self.assertEqual(oc.gauge_level(100), "error")
        self.assertEqual(oc.gauge_level(None), "")
        self.assertEqual(oc.gauge_fraction(150), 1.0)
        self.assertEqual(oc.gauge_fraction(None), 0.0)
        self.assertEqual(oc.pct_text(62.6), "63 %")
        self.assertEqual(oc.pct_text(None), "—")

    def test_limites_et_budget(self):
        rows = oc.limit_rows(S["codex"])
        self.assertEqual(rows[0], ("Limite 5 h", 63.0, "", ""))
        self.assertEqual(rows[1][3], "warn")
        self.assertTrue(rows[1][2].startswith("remise à zéro "))
        self.assertEqual(oc.limit_rows({}), [])
        self.assertEqual(oc.budget_row(S), ("Budget du mois", 25.0, "12.50 $ sur 50.00 $", ""))
        self.assertIsNone(oc.budget_row({"api": {}, "budget": {"monthly": None}}))

    def test_quand_et_releve(self):
        ts = datetime(2026, 12, 17, 14, 5).timestamp()   # un jeudi
        self.assertEqual(oc.when(ts), "jeu. 14:05")
        self.assertEqual(oc.when(None), "")
        now = time.time()
        self.assertEqual(oc.releve({"at": now - 300}, now), "Relevé il y a 5 min (toutes les heures).")
        self.assertEqual(oc.releve({}, now), "")

    def test_budget_saisi(self):
        self.assertEqual(oc.parse_budget("50"), (True, 50.0, "Budget enregistré."))
        self.assertEqual(oc.parse_budget("12,5")[1], 12.5)
        self.assertEqual(oc.parse_budget("  "), (True, None, "Budget retiré."))
        self.assertEqual(oc.parse_budget("0"), (True, None, "Budget retiré."))
        self.assertFalse(oc.parse_budget("abc")[0])
        self.assertFalse(oc.parse_budget("-3")[0])
        self.assertFalse(oc.parse_budget("inf")[0])
        self.assertFalse(oc.parse_budget("nan")[0])


if __name__ == "__main__":
    unittest.main()
