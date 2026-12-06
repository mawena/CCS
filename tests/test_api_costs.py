"""Dépenses des services OpenAI (Venice…) : prix, coût, journal, résumé, commandes."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import api_costs, openai_proxy as op, providers
from tests.helpers import HomeTestCase


class CostTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "d.jsonl"
        api_costs._today.clear()
        self.addCleanup(api_costs._today.clear)

    def test_catalog_and_cost(self):
        table = api_costs._parse_catalog({"data": [
            {"id": "a", "model_spec": {"pricing": {"input": {"usd": 1}, "output": {"usd": 2},
                                                   "cache_input": {"usd": 0.1}}}},
            {"id": "b", "pricing": {"input": 0.5, "output": 1}},
            {"id": "c"}]})
        self.assertEqual(table, {"a": (1.0, 2.0, 0.1), "b": (0.5, 1.0, 0.5)})
        usage = {"input_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000, "output_tokens": 500_000}
        self.assertAlmostEqual(api_costs.cost(usage, table["a"]), 1 + 0.1 + 1)
        self.assertEqual(api_costs.cost(usage, None), 0.0)

    def test_usage_counts_cached_tokens(self):
        u = op._usage({"prompt_tokens": 100, "completion_tokens": 5,
                       "prompt_tokens_details": {"cached_tokens": 80}})
        self.assertEqual(u, {"input_tokens": 20, "output_tokens": 5, "cache_read_input_tokens": 80})

    def test_cache_key_stable_per_session(self):
        a = op.cache_key({"metadata": {"user_id": "s1"}, "system": "x"})
        self.assertEqual(a, op.cache_key({"metadata": {"user_id": "s1"}, "system": "y"}))
        self.assertNotEqual(a, op.cache_key({"metadata": {"user_id": "s2"}}))
        self.assertTrue(a.startswith("ccs-"))

    def test_record_spent_today_and_summary(self):
        with mock.patch.object(api_costs, "prices", return_value=api_costs.KNOWN_PRICES):
            usd = api_costs.record("venice", "u", "deepseek-v4-flash-0731", "s1",
                                   {"input_tokens": 1_000_000, "output_tokens": 0}, self.log)
            api_costs.record("venice", "u", "deepseek-v4-flash-0731", "s2",
                             {"input_tokens": 0, "cache_read_input_tokens": 1_000_000}, self.log)
        self.assertAlmostEqual(usd, 0.13)
        self.assertAlmostEqual(api_costs.spent_today("venice", self.log), 0.158)
        api_costs._today.clear()                       # relu depuis le fichier
        self.assertAlmostEqual(api_costs.spent_today("venice", self.log), 0.158)
        text = api_costs.summary(1, self.log)
        self.assertIn("2 appels", text)
        self.assertIn("cache 50 %", text)
        self.assertIn("Sessions les plus chères", text)
        self.assertIn("Aucune", api_costs.summary(1, Path(self.tmp.name) / "vide.jsonl"))


class BudgetCommandTest(HomeTestCase):
    def test_budget_and_depenses(self):
        out = io.StringIO()
        self.assertEqual(providers.command(["budget", "venice"], out), 0)
        self.assertIn("3.00 $ par jour", out.getvalue())
        self.assertEqual(providers.command(["budget", "venice", "0"], io.StringIO()), 0)
        self.assertIsNone(providers.get("venice").daily_budget)
        providers.command(["budget", "venice", "1,5"], io.StringIO())
        self.assertEqual(providers.get("venice").daily_budget, 1.5)
        self.assertEqual(json.loads(providers.config_path().read_text())["venice"]["daily_budget"], 1.5)
        out = io.StringIO()
        self.assertEqual(providers.command(["depenses", "7"], out), 0)
        self.assertIn("Aucune dépense", out.getvalue())
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(providers.command(["budget", "venice", "abc"], io.StringIO()), 2)


if __name__ == "__main__":
    unittest.main()


class SessionCostTest(unittest.TestCase):
    def test_session_totals(self):
        import tempfile, pathlib
        from ccs_app import api_costs
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "j.jsonl"
            api_costs._sessions.clear()
            api_costs._prices["http://x"] = (__import__("time").time(), {"m": (1.0, 2.0, 0.1)})
            api_costs.record("v", "http://x", "m", "s1", {"input_tokens": 1000000}, path=p)
            api_costs.record("v", "http://x", "m", "s2", {"output_tokens": 1000000}, path=p)
            self.assertAlmostEqual(api_costs.spent_session("v", "s1", path=p), 1.0)
            by, today = api_costs.totals(path=p)
            self.assertAlmostEqual(by["s2"], 2.0)
            self.assertAlmostEqual(today, 3.0)


class BalanceTest(unittest.TestCase):
    def _prov(self, d, url):
        import os
        from ccs_app.providers import Provider
        key = os.path.join(d, "k")
        with open(key, "w") as f:
            f.write("sk")
        os.chmod(key, 0o600)
        return Provider("x", "X", url, key_file=key)

    def test_venice_and_openrouter(self):
        import tempfile
        from unittest import mock
        from ccs_app import api_costs
        answers = {"https://api.venice.ai/api/v1/api_keys/rate_limits": {"data": {"balances": {"USD": 6.6}}},
                   "https://openrouter.ai/api/v1/credits": {"data": {"total_credits": 10, "total_usage": 2.5}}}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(api_costs, "_get_json", side_effect=lambda u, k, t: answers[u]):
            self.assertAlmostEqual(api_costs.balance(self._prov(d, "https://api.venice.ai/api/v1")), 6.6)
            self.assertAlmostEqual(api_costs.balance(self._prov(d, "https://openrouter.ai/api")), 7.5)
            self.assertIsNone(api_costs.balance(self._prov(d, "https://api.anthropic.com")))

    def test_unreadable(self):
        import tempfile
        from unittest import mock
        from ccs_app import api_costs
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(api_costs, "_get_json", side_effect=OSError("réseau")):
            self.assertIsNone(api_costs.balance(self._prov(d, "https://api.venice.ai/api/v1")))
