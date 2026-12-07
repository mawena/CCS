
from ccs_app import free_quota
from tests.helpers import HomeTestCase

NOW = 1_800_000_000.0   # horodatage fixe (UTC)


class FreeQuotaTest(HomeTestCase):
    def test_mark_clear_and_expiry(self):
        self.assertIsNone(free_quota.exhausted_until("groq", NOW))
        until = free_quota.mark("groq", reason="429", now=NOW)
        self.assertEqual(until, free_quota.next_midnight_utc(NOW) + free_quota.MARGIN_S)
        self.assertEqual(free_quota.exhausted_until("groq", NOW), until)
        self.assertIsNone(free_quota.exhausted_until("groq", until + 1))
        self.assertIsNone(free_quota.exhausted_until("gemini", NOW))
        free_quota.mark("gemini", until=NOW + 100, now=NOW)
        free_quota.clear("groq")
        self.assertIsNone(free_quota.exhausted_until("groq", NOW))
        self.assertEqual(free_quota.exhausted_until("gemini", NOW), NOW + 100)
        free_quota.clear()
        self.assertIsNone(free_quota.exhausted_until("gemini", NOW))

    def test_mark_past_until_falls_back_to_midnight(self):
        until = free_quota.mark("groq", until=NOW - 5, now=NOW)
        self.assertGreater(until, NOW)

    def test_corrupt_state_is_ignored(self):
        free_quota.path().parent.mkdir(parents=True, exist_ok=True)
        free_quota.path().write_text("pas du json")
        self.assertIsNone(free_quota.exhausted_until("groq", NOW))
        free_quota.mark("groq", now=NOW)
        self.assertIsNotNone(free_quota.exhausted_until("groq", NOW))

    def test_duration(self):
        self.assertAlmostEqual(free_quota._duration("2m59.56s"), 179.56)
        self.assertEqual(free_quota._duration("30"), 30)
        self.assertEqual(free_quota._duration("1h2m"), 3720)
        self.assertAlmostEqual(free_quota._duration("500ms"), 0.5)
        self.assertIsNone(free_quota._duration(""))
        self.assertIsNone(free_quota._duration("bientôt"))

    def test_classify_groq_daily_requests(self):
        headers = {"X-RateLimit-Remaining-Requests": "0", "x-ratelimit-reset-requests": "2m0s"}
        self.assertEqual(free_quota.classify(429, headers, "Rate limit reached", NOW),
                         (True, NOW + 120 + free_quota.MARGIN_S))

    def test_classify_gemini_per_day(self):
        body = {"error": {"status": "RESOURCE_EXHAUSTED",
                          "message": "Quota exceeded for GenerateRequestsPerDayPerProjectPerModel"}}
        day, until = free_quota.classify(429, {}, body, NOW)
        self.assertTrue(day)
        self.assertGreater(until, NOW)
        self.assertLessEqual(until, NOW + 86400 + free_quota.MARGIN_S)
        # minuit heure du Pacifique = 08:00 UTC
        self.assertEqual((until - free_quota.MARGIN_S) % 86400, free_quota.PACIFIC_S)

    def test_classify_per_minute_and_others(self):
        self.assertEqual(free_quota.classify(429, {"x-ratelimit-remaining-requests": "12"},
                                             "tokens per minute", NOW), (False, None))
        self.assertEqual(free_quota.classify(413, {}, "Request too large: TPM limit 8000", NOW),
                         (True, None))
        self.assertIsNone(free_quota.classify(413, {}, "body too large", NOW))
        self.assertIsNone(free_quota.classify(500, {}, "quota", NOW))

    def test_text_helpers(self):
        self.assertTrue(free_quota.is_quota_error("API Error: 429 Too Many Requests"))
        self.assertTrue(free_quota.is_quota_error(f"{free_quota.EXHAUSTED_TEXT} chez Groq"))
        self.assertFalse(free_quota.is_quota_error("Overloaded"))
        self.assertFalse(free_quota.is_quota_error(None))
        self.assertEqual(free_quota.until_from_text("limit 30 RPM", NOW), NOW + 120)
        self.assertIsNone(free_quota.until_from_text("free-models-per-day", NOW))

    def test_is_free(self):
        self.assertTrue(free_quota.is_free("groq"))
        self.assertTrue(free_quota.is_free("openrouter-free"))
        self.assertFalse(free_quota.is_free("openrouter"))
        self.assertFalse(free_quota.is_free("inconnu"))
        self.assertFalse(free_quota.is_free(""))
