"""Moteur local (Atelier) : client OpenAI, détection, usages avec repli, commande, réglages."""

import io
import json
import os
import stat
import threading
import time
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tempfile import TemporaryDirectory
from unittest import mock

from ccs_app import moteur_local as ml
from ccs_app import settings


class Faux(BaseHTTPRequestHandler):
    reponse = "feat: ajoute le moteur local"
    code = 200
    requetes = []

    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        Faux.requetes.append(("GET", self.path, self.headers.get("Authorization")))
        self._send({"data": [{"id": "qwen"}, {"id": "llama"}]}, Faux.code)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Faux.requetes.append(("POST", self.path, self.headers.get("Authorization"), body))
        self._send({"choices": [{"message": {"content": Faux.reponse}}]}, Faux.code)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        h = self.tmp.name
        env = mock.patch.dict(os.environ, {"HOME": h, "XDG_CONFIG_HOME": f"{h}/cfg", "CCS_HOME": f"{h}/store"})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)
        Faux.reponse, Faux.code, Faux.requetes = "feat: ajoute le moteur local", 200, []
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Faux)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/v1"
        ml.oublier_cache()
        self.addCleanup(ml.oublier_cache)

    def cfg(self, actif=True, url=None):
        return {"moteur_local": {"actif": actif, "url": url or self.url, "modele": "qwen"}}


class TestClient(Base):
    def test_defauts_coupes(self):
        self.assertFalse(settings.DEFAULTS["moteur_local"]["actif"])
        self.assertIsNone(ml.message_commit("diff", cfg={}))

    def test_sonder_et_cache(self):
        s = ml.sonder(self.cfg())
        self.assertTrue(s["joignable"])
        self.assertEqual(s["modeles"], ["qwen", "llama"])
        n = len(Faux.requetes)
        ml.sonder(self.cfg())
        self.assertEqual(len(Faux.requetes), n)          # cache
        ml.sonder(self.cfg(), force=True)
        self.assertEqual(len(Faux.requetes), n + 1)

    def test_injoignable(self):
        c = self.cfg(url="http://127.0.0.1:1/v1")
        t0 = time.monotonic()
        s = ml.sonder(c)
        self.assertFalse(s["joignable"])
        self.assertLess(time.monotonic() - t0, ml.PROBE_TIMEOUT_S + 1)
        self.assertFalse(ml.utilisable(c))
        self.assertIsNone(ml.secours(c))

    def test_completer_corps_et_cle(self):
        ml.set_key("secret")
        self.assertEqual(stat.S_IMODE(ml.key_path().stat().st_mode), 0o600)
        self.assertEqual(ml.completer("salut", 33, cfg=self.cfg()), "feat: ajoute le moteur local")
        post = [r for r in Faux.requetes if r[0] == "POST"][0]
        self.assertEqual(post[1], "/v1/chat/completions")
        self.assertEqual(post[2], "Bearer secret")
        self.assertEqual(post[3]["model"], "qwen")
        self.assertEqual(post[3]["max_tokens"], 33)

    def test_cle_jamais_renvoyee(self):
        ml.set_key("secret")
        e = ml.etat(self.cfg())
        self.assertTrue(e["cle"])
        self.assertNotIn("secret", json.dumps(e))
        ml.set_key("")
        self.assertFalse(ml.has_key())
        with self.assertRaises(ValueError):
            ml.set_key("a b")

    def test_reponse_vide_ou_erreur(self):
        Faux.reponse = "  "
        with self.assertRaises(ml.MoteurError):
            ml.completer("x", cfg=self.cfg())
        Faux.code = 500
        r = ml.essai("x", self.cfg())
        self.assertFalse(r["ok"])

    def test_essai(self):
        r = ml.essai("bonjour", self.cfg(actif=False))   # l'essai marche même coupé
        self.assertTrue(r["ok"])
        self.assertIsNotNone(r["latence_ms"])


class TestUsages(Base):
    def test_message_commit(self):
        self.assertEqual(ml.message_commit("+ a\n- b", self.cfg()), "feat: ajoute le moteur local")
        self.assertIsNone(ml.message_commit("+ a", self.cfg(actif=False)))
        self.assertIsNone(ml.message_commit("", self.cfg()))

    def test_repli_si_echec(self):
        Faux.reponse = ""
        self.assertIsNone(ml.message_commit("+ a", self.cfg()))
        self.assertIsNone(ml.resumer("texte", self.cfg()))

    def test_resumer_et_secours(self):
        Faux.reponse = "Il reste les tests."
        self.assertEqual(ml.resumer("long texte", self.cfg()), "Il reste les tests.")
        self.assertIn("moteur local", ml.secours(self.cfg()))
        self.assertIsNone(ml.secours(self.cfg(actif=False)))

    def test_proposer_commit_non_bloquant(self):
        c = self.cfg()
        with mock.patch("ccs_app.git_repo.run", return_value=b"+ ligne\n"):
            self.assertEqual(ml.proposer_commit("/x", "chore: 1 fichier", c), "chore: 1 fichier")
            for _ in range(60):                      # le moteur répond en arrière-plan
                time.sleep(0.05)
                if ml.proposer_commit("/x", "chore: 1 fichier", c) != "chore: 1 fichier":
                    break
            self.assertEqual(ml.proposer_commit("/x", "chore: 1 fichier", c), "feat: ajoute le moteur local")
        self.assertEqual(ml.proposer_commit("/x", "base", self.cfg(actif=False)), "base")

    def test_alerte_epuisee(self):
        from ccs_app import alerts, autoswitch
        d = autoswitch.Decision("exhausted", None, "tous les comptes sont presque épuisés", "perso", None)
        with mock.patch.object(ml, "secours", return_value="Le moteur local est là."):
            a = alerts.decision_alert(d, datetime.now())
        self.assertIn("Le moteur local est là.", str(a))


class TestCommandeEtReglages(Base):
    def test_commande(self):
        out, err = io.StringIO(), io.StringIO()
        self.assertEqual(ml.command(["etat"], out, err, self.cfg()), 0)
        self.assertIn("Joignable", out.getvalue())
        out = io.StringIO()
        self.assertEqual(ml.command(["essai", "salut"], out, err, self.cfg()), 0)
        self.assertIn("feat:", out.getvalue())
        out = io.StringIO()
        self.assertEqual(ml.command([], out, err, self.cfg(url="http://127.0.0.1:1/v1")), 1)
        self.assertIn("sudo atelier install", out.getvalue())
        self.assertEqual(ml.command(["zut"], out, err, self.cfg()), 2)

    def test_reglages_valides(self):
        bad = []
        s = settings._clean({"moteur_local": {"actif": True, "url": "ftp://x", "modele": "qwen2.5:7b"}},
                            settings.DEFAULTS, "", bad)
        self.assertIn("moteur_local.url", bad)
        self.assertNotIn("moteur_local.modele", bad)
        self.assertTrue(s["moteur_local"]["actif"])
        bad = []
        settings._clean({"moteur_local": {"url": "http://100.64.0.1:8080/v1"}}, settings.DEFAULTS, "", bad)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
