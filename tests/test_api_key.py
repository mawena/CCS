import io
import json
import os
import stat
import urllib.error

from ccs_app import api_key, limit_resume, providers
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
        self.assertNotIn("fallback", s)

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

    def test_remove(self):
        api_key.save(KEY)
        s = api_key.remove()
        self.assertFalse(s["configured"])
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
        r = api_key.test(urlopen=urlopen)
        self.assertEqual(r, {"ok": True, "text": "La clé marche."})
        self.assertEqual(seen["key"], KEY)
        self.assertEqual(seen["body"]["max_tokens"], 1)

    def test_test_errors_are_readable(self):
        self.assertFalse(api_key.test(urlopen=lambda *a, **k: None)["ok"])  # pas de clé
        api_key.save(KEY)

        def fail(code, msg):
            def urlopen(req, timeout):
                body = io.BytesIO(json.dumps({"error": {"message": msg}}).encode())
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, body)
            return urlopen
        self.assertIn("refusée", api_key.test(urlopen=fail(401, "invalid x-api-key"))["text"])
        self.assertIn("Crédit", api_key.test(urlopen=fail(400, "Your credit balance is too low"))["text"])

        def down(req, timeout):
            raise urllib.error.URLError("hors ligne")
        r = api_key.test(urlopen=down)
        self.assertFalse(r["ok"])
        self.assertNotIn(KEY, r["text"])

    def test_workspace_header_and_settings(self):
        s = api_key.save(KEY, workspace="wrkspc_01AbC")
        self.assertEqual(s["workspace"], "wrkspc_01AbC")
        seen = {}

        def urlopen(req, timeout):
            seen["ws"] = req.get_header("Anthropic-workspace-id")
            return FakeResp(b"{}")
        self.assertTrue(api_key.test(urlopen=urlopen)["ok"])
        self.assertEqual(seen["ws"], "wrkspc_01AbC")
        env = providers.settings(providers.get("api"))["env"]
        self.assertEqual(env["ANTHROPIC_CUSTOM_HEADERS"], "anthropic-workspace-id: wrkspc_01AbC")
        self.assertEqual(api_key.save("", workspace="")["workspace"], "")   # effacé, clé gardée
        self.assertTrue(api_key.state()["configured"])
        with self.assertRaises(ValueError):
            api_key.save("", workspace="pas bon !")

    def test_workspace_error_is_explained(self):
        api_key.save(KEY)

        def urlopen(req, timeout):
            body = io.BytesIO(json.dumps({"error": {"message":
                "This API key is not scoped to a workspace, so this request must include "
                "the anthropic-workspace-id header"}}).encode())
            raise urllib.error.HTTPError(req.full_url, 400, "x", {}, body)
        self.assertIn("Workspace ID", api_key.test(urlopen=urlopen)["text"])

    def test_several_profiles(self):
        self.assertEqual(api_key.names(), ["api"])
        s2 = api_key.create()
        self.assertEqual(s2["name"], "api-2")
        self.assertFalse(s2["configured"])
        self.assertEqual(api_key.create()["name"], "api-3")
        self.assertEqual(api_key.names(), ["api", "api-2", "api-3"])
        api_key.save(KEY, "api-2")
        self.assertTrue(api_key.state("api-2")["configured"])
        self.assertFalse(api_key.state("api")["configured"])
        self.assertTrue(providers.get("api-2").native)
        self.assertEqual(limit_resume.resolve_fallback("api"), "api-2")   # le premier prêt
        self.assertIsNone(api_key.remove("api-2"))
        self.assertEqual(api_key.names(), ["api", "api-3"])
        self.assertEqual(limit_resume.resolve_fallback("api"), "api")
        with self.assertRaises(ValueError):
            api_key.state("deepseek")
