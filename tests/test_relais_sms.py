import io
import json
import os
import stat
import unittest
import urllib.error
from tempfile import TemporaryDirectory
from unittest import mock

from ccs_app import relais, settings
from ccs_app.alerts import Alert

KEY = "rl_app_" + "a" * 24
SETTINGS = {"relais": {"url": "https://relais.test", "numero": "+22890123456"}}


class FakeResp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"{}"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        h = self.tmp.name
        self.env = mock.patch.dict(os.environ, {"HOME": h, "XDG_CONFIG_HOME": f"{h}/cfg",
                                                "XDG_STATE_HOME": f"{h}/state"})
        self.env.start()
        self.sent = []

        def opener(req, timeout=None):
            self.sent.append(req)
            return FakeResp()
        self.opener = opener

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class CleTest(Base):
    def test_cle_600_et_validation(self):
        with self.assertRaises(ValueError):
            relais.set_key("sk-ant-123456789012345678")
        self.assertFalse(relais.has_key())
        relais.set_key(f"  {KEY}\n")
        self.assertTrue(relais.has_key())
        self.assertEqual(stat.S_IMODE(os.stat(relais.key_path()).st_mode), 0o600)
        relais.clear_key()
        self.assertFalse(relais.has_key())

    def test_statut_ne_contient_jamais_la_cle(self):
        relais.set_key(KEY)
        st = relais.status(SETTINGS)
        self.assertTrue(st["cle"] and st["pret"])
        self.assertNotIn(KEY, json.dumps(st))

    def test_cle_jamais_dans_les_reglages(self):
        self.assertNotIn("cle", settings.DEFAULTS["relais"])
        self.assertNotIn("key", settings.DEFAULTS["relais"])


class EnvoiTest(Base):
    def test_requete(self):
        relais.set_key(KEY)
        ok, _ = relais.envoyer("Bonjour", SETTINGS, self.opener)
        self.assertTrue(ok)
        req = self.sent[0]
        self.assertEqual(req.full_url, "https://relais.test/api/v1/messages")
        self.assertEqual(req.get_header("Authorization"), f"Bearer {KEY}")
        self.assertEqual(json.loads(req.data), {"numero": "+22890123456", "texte": "Bonjour"})

    def test_sans_cle_rien_ne_part(self):
        ok, _ = relais.envoyer("x", SETTINGS, self.opener)
        self.assertFalse(ok)
        self.assertEqual(self.sent, [])

    def test_erreur_http_sans_fuite_de_cle(self):
        relais.set_key(KEY)

        def refuse(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b'{"code":"cle_invalide"}'))
        ok, msg = relais.envoyer("x", SETTINGS, refuse)
        self.assertFalse(ok)
        self.assertIn("refusée", msg)
        self.assertNotIn(KEY, msg)

    def test_reseau_coupe(self):
        relais.set_key(KEY)

        def coupe(req, timeout=None):
            raise urllib.error.URLError("pas de réseau")
        ok, msg = relais.envoyer("x", SETTINGS, coupe)
        self.assertFalse(ok)
        self.assertIn("injoignable", msg)

    def test_essai(self):
        relais.set_key(KEY)
        ok, msg = relais.send_test(SETTINGS, self.opener)
        self.assertTrue(ok)
        self.assertIn("essai", msg)


class AlertesTest(Base):
    def alert(self, key="exhausted:a", urgency=2):
        return Alert(key, "Compte épuisé", "perso a atteint sa limite", urgency)

    def envoyer(self, alert, now=1000.0):
        return relais.send(alert, SETTINGS, self.opener, run=lambda f: f(), now=now)

    def test_inactif_sans_cle(self):
        self.envoyer(self.alert())
        self.assertEqual(self.sent, [])

    def test_seulement_les_urgentes(self):
        relais.set_key(KEY)
        self.envoyer(self.alert("a:1", urgency=1))
        self.assertEqual(self.sent, [])
        self.envoyer(self.alert("a:2", urgency=2))
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Compte épuisé", json.loads(self.sent[0].data)["texte"])

    def test_anti_repetition(self):
        relais.set_key(KEY)
        self.envoyer(self.alert(), now=1000)
        self.envoyer(self.alert(), now=2000)
        self.assertEqual(len(self.sent), 1)
        self.envoyer(self.alert(), now=1000 + relais.REPEAT_S + 1)
        self.assertEqual(len(self.sent), 2)

    def test_plafond_par_heure(self):
        relais.set_key(KEY)
        for i in range(relais.MAX_PER_HOUR + 3):
            self.envoyer(self.alert(f"k:{i}"), now=1000 + i)
        self.assertEqual(len(self.sent), relais.MAX_PER_HOUR)

    def test_jamais_d_exception(self):
        relais.set_key(KEY)
        self.assertIsNone(relais.send(None, SETTINGS))


class CommandeTest(Base):
    def test_cle_et_effacement(self):
        out = []
        self.assertEqual(relais.command(["cle"], read_key=lambda: "mauvaise", out=out.append), 1)
        self.assertEqual(relais.command(["cle"], read_key=lambda: KEY, out=out.append), 0)
        self.assertTrue(relais.has_key())
        self.assertNotIn(KEY, " ".join(out))
        self.assertEqual(relais.command(["cle", "aucune"], out=out.append), 0)
        self.assertFalse(relais.has_key())


if __name__ == "__main__":
    unittest.main()
