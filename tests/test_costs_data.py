"""Coûts par jour du bureau (phase 77.2) : séries du graphique, sans GTK."""

import unittest

from ccs_app.gui import costs_data as cd

REPORT = {
    "days": 3, "dates": ["2026-12-05", "2026-12-06", "2026-12-07"], "projects": ["CCS", "Sonde"],
    "subscription": {"total": 6.0, "by_project": {"CCS": 5.0, "Sonde": 1.0},
                     "by_day": {"2026-12-05": {"CCS": 2.0}, "2026-12-07": {"CCS": 3.0, "Sonde": 1.0}},
                     "responses": 10, "unknown": False},
    "api": {"total": 0.5, "by_project": {"Sonde": 0.5},
            "by_day": {"2026-12-06": {"Sonde": 0.5}}, "responses": 2, "unknown": True},
}


class CostsDataTest(unittest.TestCase):
    def test_dollars(self):
        self.assertEqual(cd.dollars(1234.5), "1 234,50 $")
        self.assertEqual(cd.dollars(0.0042), "0,0042 $")
        self.assertEqual(cd.dollars(None), "0,00 $")
        self.assertEqual(cd.dollars("x"), "0,00 $")

    def test_short_date(self):
        self.assertEqual(cd.short_date("2026-12-07"), "7/12")
        self.assertEqual(cd.short_date("bizarre"), "bizarre")

    def test_choices(self):
        self.assertEqual(cd.project_choices(REPORT),
                         [("", "Tous les projets"), ("CCS", "CCS"), ("Sonde", "Sonde")])
        self.assertEqual(cd.project_choices(None), [("", "Tous les projets")])

    def test_series_all(self):
        days = cd.daily_series(REPORT)
        self.assertEqual([d["label"] for d in days], ["5/12", "6/12", "7/12"])
        self.assertEqual([(d["subscription"], d["api"]) for d in days],
                         [(2.0, 0.0), (0.0, 0.5), (4.0, 0.0)])
        self.assertEqual(days[2]["total"], 4.0)

    def test_series_project(self):
        days = cd.daily_series(REPORT, "Sonde")
        self.assertEqual([d["total"] for d in days], [0.0, 0.5, 1.0])
        self.assertEqual(cd.daily_series({}), [])

    def test_totals(self):
        t = cd.totals(REPORT)
        self.assertEqual((t["subscription"], t["api"], t["total"]), (6.0, 0.5, 6.5))
        self.assertEqual(t["responses"], 12)
        self.assertTrue(t["unknown"])
        t = cd.totals(REPORT, "CCS")
        self.assertEqual((t["subscription"], t["api"], t["total"]), (5.0, 0.0, 5.0))

    def test_label_step(self):
        self.assertEqual(cd.label_step(7), 1)
        self.assertEqual(cd.label_step(30), 4)
        self.assertEqual(cd.label_step(0), 1)

    def test_tooltip(self):
        day = cd.daily_series(REPORT)[1]
        self.assertEqual(cd.day_tooltip(day), "2026-12-06 : 0,50 $\nAPI : 0,50 $")

    def test_day_index(self):
        self.assertEqual(cd.day_index(0, 300, 3), 0)
        self.assertEqual(cd.day_index(299, 300, 3), 2)
        self.assertEqual(cd.day_index(150, 300, 3), 1)
        self.assertIsNone(cd.day_index(300, 300, 3))
        self.assertIsNone(cd.day_index(-1, 300, 3))
        self.assertIsNone(cd.day_index(10, 300, 0))


if __name__ == "__main__":
    unittest.main()
