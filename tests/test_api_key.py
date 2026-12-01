import io
import json
import os
import stat
import urllib.error

from ccs_app import api_key, settings
from tests.helpers import HomeTestCase

KEY = "sk-ant-api03-" + "x" * 30 + "abcd"


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ApiKeyTest(HomeTestCase):
    def setUp(self):
        super().setUp()
        os.environ.pop("XDG_CONFIG_HOME", None)
        self.path = self.home / ".config" / "anthropic" / "cle"

    def test_empty_state(self):
        s = api_key.state()
        self.assertFalse(s["configured"])
        self.assertEqual(s["hint"], "")
        self.assertIsNone(s["problem"])
        self.assertFalse(s["fallback"])

    def test_save_masks_and_protects(self):
        s = api_key.save("  " + KEY + "\n")
        self.assertTrue(s["configured"])
        self.assertEqual(s["hint"], "…abcd")
        self.assertNotIn(KEY, json.dumps(s))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(self.path.read_text().strip(), KEY)

    def test_save_rejects_bad_keys(self):
        for bad in ("", "sk-or-abc" + "x" * 20, "sk-ant-court", "sk-ant-" + "x" * 10 + " y" * 10):
            with self.assertRaises(ValueError):
                api_key.save(bad)
        self.assertFalse(self.path.exists())

    def test_fallback_and_remove(self):
        api_key.save(KEY)
        self.assertTrue(api_key.set_fallback(True)["fallback"])
        self.assertEqual(settings.load_settings()["limit_resume"]["fallback"], "api")
        s = api_key.remove()
        self.assertFalse(s["configured"])
        self.assertFalse(s["fallback"])
        self.assertFalse(self.path.exists())
        api_key.remove()  # deux fois : sans erreur

    def test_problem_when_readable_by_others(self):
        api_key.save(KEY)
        os.chmod(self.path, 0o644)
        s = api_key.state()
        self.assertFalse(s["configured"])
        self.assertTrue(s["problem"])

    def test_test_ok_sends_key_in_header(self):
        api_key.save(KEY)
        seen = {}

        def urlopen(req, timeout):
            seen["key"] = req.get_header("X-api-key")
            seen["body"] = json.loads(req.data)
            return FakeResp(b"{}")
        r = api_key.test(urlopen)
        self.assertEqual(r, {"ok": True, "text": "La clé marche."})
        self.assertEqual(seen["key"], KEY)
        self.assertEqual(seen["body"]["max_tokens"], 1)

    def test_test_errors_are_readable(self):
        self.assertFalse(api_key.test(lambda *a, **k: None)["ok"])  # pas de clé
        api_key.save(KEY)

        def fail(code, msg):
            def urlopen(req, timeout):
                body = io.BytesIO(json.dumps({"error": {"message": msg}}).encode())
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, body)
            return urlopen
        self.assertIn("refusée", api_key.test(fail(401, "invalid x-api-key"))["text"])
        self.assertIn("Crédit", api_key.test(fail(400, "Your credit balance is too low"))["text"])

        def down(req, timeout):
            raise urllib.error.URLError("hors ligne")
        r = api_key.test(down)
        self.assertFalse(r["ok"])
        self.assertNotIn(KEY, r["text"])
