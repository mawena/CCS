import io
import json
import os
import stat
import time
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from ccs_app import openai_usage as ou


def _ev(ts, total, inp=0, out=0, rl=None):
    pl = {"type": "token_count",
          "info": {"total_token_usage": {"input_tokens": inp, "cached_input_tokens": 0,
                                         "output_tokens": out, "total_tokens": total}}}
    if rl is not None:
        pl["rate_limits"] = rl
    return json.dumps({"timestamp": ts, "type": "event_msg", "payload": pl})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        h = self.tmp.name
        self.env = mock.patch.dict(os.environ, {"HOME": h, "XDG_CONFIG_HOME": f"{h}/cfg",
                                                "XDG_CACHE_HOME": f"{h}/cache", "CODEX_HOME": f"{h}/codex"})
        self.env.start()
        self.now = datetime(2026, 12, 18, 15, 0)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class CodexUsageTest(Base):
    def test_deltas_par_jour_et_limites(self):
        d = Path(self.tmp.name, "codex/sessions/2026/12/18")
        d.mkdir(parents=True)
        reset = time.time() + 3600
        lines = [_ev("2026-12-17T10:00:00", 1000, 800, 200),
                 _ev("2026-12-18T10:00:00", 3000, 2500, 500,
                     rl={"primary": {"used_percent": 42.0, "window_minutes": 300, "resets_at": reset},
                         "secondary": {"used_percent": 10, "window_minutes": 10080,
                                       "resets_in_seconds": 86400}}),
                 "pas du json", json.dumps({"type": "event_msg", "payload": {"type": "token_count",
                                                                              "info": None}})]
        (d / "rollout-a.jsonl").write_text("\n".join(lines) + "\n")
        u = ou.codex_usage(self.now)
        self.assertEqual(u["month"]["total"], 3000)
        self.assertEqual(u["today"]["total"], 2000)
        self.assertEqual(u["sessions"], 1)
        self.assertEqual([lim["name"] for lim in u["limits"]], ["5 h", "semaine"])
        self.assertEqual(u["limits"][0]["used_pct"], 42.0)

    def test_sans_dossier(self):
        u = ou.codex_usage(self.now)
        self.assertEqual(u["month"]["total"], 0)
        self.assertEqual(u["limits"], [])


class KeyAndCostsTest(Base):
    def test_cle_refusee_non_gardee(self):
        def refuse(_k, _s):
            raise PermissionError("Clé refusée")
        with self.assertRaises(ValueError):
            ou.set_key("sk-admin-" + "x" * 30, fetch=refuse)
        self.assertFalse(ou.has_key())
        with self.assertRaises(ValueError):
            ou.set_key("pas une clé")

    def test_cle_gardee_600_et_couts(self):
        start = datetime(2026, 12, 1).timestamp()
        today = datetime(2026, 12, 18).timestamp()
        days = [[int(start), 1.5], [int(today), 0.25]]
        ou.set_key("sk-admin-" + "x" * 30, fetch=lambda _k, _s: days)
        self.assertTrue(ou.has_key())
        self.assertEqual(stat.S_IMODE(ou.key_path().stat().st_mode), 0o600)
        with mock.patch.object(ou, "datetime", wraps=datetime) as dt:
            dt.now.return_value = self.now
            a = ou.api_costs(self.now)
        self.assertEqual(a["month"], 1.75)
        self.assertEqual(a["today"], 0.25)
        self.assertNotIn("x" * 30, json.dumps(ou.summary(self.now)))
        ou.clear_key()
        self.assertFalse(ou.has_key())

    def test_fetch_pagination_et_refus(self):
        pages = [{"data": [{"start_time": 10, "results": [{"amount": {"value": 1.0}},
                                                          {"amount": {"value": 0.5}}]}],
                  "has_more": True, "next_page": "p2"},
                 {"data": [{"start_time": 20, "results": []}], "has_more": False}]
        seen = []

        def opener(req, timeout):
            seen.append(req.full_url)
            return io.BytesIO(json.dumps(pages[len(seen) - 1]).encode())
        self.assertEqual(ou.fetch_costs("k", 0, opener=opener), [[10, 1.5], [20, 0.0]])
        self.assertIn("page=p2", seen[1])

        def denied(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
        with self.assertRaises(PermissionError):
            ou.fetch_costs("k", 0, opener=denied)


class BudgetAlertsTest(Base):
    def _st(self, spent, limits=()):
        b = ou.load_budget()
        pct = round(100 * spent / b["monthly"], 1) if b["monthly"] else None
        return {"month": "2026-12", "api": {"month": spent},
                "budget": {"monthly": b["monthly"], "pct": pct},
                "codex": {"limits": list(limits)}}

    def test_seuils_une_fois(self):
        ou.set_budget(10)
        self.assertEqual(ou.pending_alerts(self.now, st=self._st(5)), [])
        a = ou.pending_alerts(self.now, st=self._st(8.5))
        self.assertEqual([x.key for x in a], ["openai-budget:2026-12:80"])
        self.assertEqual(ou.pending_alerts(self.now, st=self._st(8.6)), [])
        a = ou.pending_alerts(self.now, st=self._st(12))
        self.assertEqual(a[0].urgency, 2)

    def test_limite_codex(self):
        lim = {"name": "5 h", "used_pct": 95.0, "resets_at": time.time() + 600}
        self.assertEqual(len(ou.pending_alerts(self.now, st=self._st(0, [lim]))), 1)
        self.assertEqual(ou.pending_alerts(self.now, st=self._st(0, [lim])), [])

    def test_commande_budget(self):
        out = []
        self.assertEqual(ou.command(["budget", "25,5"], out=out.append), 0)
        self.assertEqual(ou.load_budget()["monthly"], 25.5)
        self.assertEqual(ou.command(["budget", "abc"], out=out.append), 1)
        self.assertEqual(ou.load_budget()["monthly"], 25.5)
        self.assertEqual(ou.command(["budget", "aucun"], out=out.append), 0)
        self.assertIsNone(ou.load_budget()["monthly"])


if __name__ == "__main__":
    unittest.main()
