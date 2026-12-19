import json
import os
import subprocess
import threading
import time
import unittest
from datetime import datetime
from tempfile import TemporaryDirectory
from unittest import mock

from ccs_app import couts, settings

NOW = datetime(2026, 12, 19, 12, 0)
SUMMARY = {"metered_cost": "25.56", "billed_cost": "3.5", "adjustments": {"credits": "-24.22"}}


def done(payload=None, code=0):
    return subprocess.CompletedProcess([], code, json.dumps(payload or SUMMARY), "")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        h = self.tmp.name
        self.env = mock.patch.dict(os.environ, {"HOME": h, "XDG_CONFIG_HOME": f"{h}/cfg",
                                                "XDG_CACHE_HOME": f"{h}/cache", "XDG_STATE_HOME": f"{h}/state"})
        self.env.start()
        couts.reset()

    def tearDown(self):
        couts.reset()
        self.env.stop()
        self.tmp.cleanup()

    def fetchers(self, **over):
        f = {"modal": lambda: [couts.modal_profile("a", lambda p: done())],
             "openai": lambda: {"cle": True, "montant": 6.5, "erreur": None},
             "equivalent": lambda: 120.0}
        f.update(over)
        return f

    def mois(self, cfg=None, fetchers=None, wait=10):
        s = {"couts": dict(settings.DEFAULTS["couts"], **(cfg or {}))}
        return couts.mois(NOW, settings=s, wait=wait, fetchers=fetchers or self.fetchers())


class ModalTest(Base):
    def test_profils_sans_jetons(self):
        p = f"{self.tmp.name}/m.toml"
        with open(p, "w") as f:
            f.write('[un]\ntoken_secret="SECRET"\n[deux]\nactive=true\n')
        self.assertEqual(couts.modal_profiles(p), ["un", "deux"])

    def test_resume(self):
        r = couts.modal_profile("a", lambda p: done())
        self.assertEqual((r["depense"], r["consomme"], r["credits"], r["erreur"]), (3.5, 25.56, -24.22, None))

    def test_echec_sans_sortie_de_la_cli(self):
        r = couts.modal_profile("a", lambda p: subprocess.CompletedProcess([], 1, "", "token ak-SECRET refusé"))
        self.assertIsNone(r["depense"])
        self.assertNotIn("SECRET", json.dumps(r))

    def test_cli_absente_et_delai(self):
        def absent(p):
            raise FileNotFoundError
        self.assertIn("absente", couts.modal_profile("a", absent)["erreur"])

        def lent(p):
            raise subprocess.TimeoutExpired("modal", 1)
        self.assertIn("à temps", couts.modal_profile("a", lent)["erreur"])


class MoisTest(Base):
    def test_agregat_total_et_parts(self):
        st = self.mois({"abonnements": [{"nom": "Claude Max", "montant": 100, "devise": "USD"},
                                        {"nom": "ChatGPT", "montant": 20, "devise": "EUR"}],
                        "codemagic": 10})
        par = {p["id"]: p for p in st["postes"]}
        self.assertAlmostEqual(par["abo1"]["usd"], 21.6)
        self.assertAlmostEqual(st["total"], 100 + 21.6 + 3.5 + 6.5 + 10)
        parts = sum(p["part"] for p in st["postes"] if p["part"] is not None)
        self.assertAlmostEqual(parts, 100, delta=0.6)
        self.assertTrue(par["equivalent"]["indicatif"])
        self.assertIsNone(par["equivalent"]["part"])
        self.assertEqual(par["anthropic"]["etat"], "non_configure")

    def test_etats_vides_utiles(self):
        st = self.mois(fetchers=self.fetchers(modal=lambda: [],
                                              openai=lambda: {"cle": False, "montant": None, "erreur": None}))
        par = {p["id"]: p for p in st["postes"]}
        self.assertEqual(st["total"], 0)
        self.assertEqual(par["modal"]["etat"], "vide")
        self.assertEqual(par["openai"]["etat"], "non_configure")
        self.assertIn("console.anthropic.com", par["anthropic"]["detail"])

    def test_devise_inconnue_signalee(self):
        st = self.mois({"abonnements": [{"nom": "X", "montant": 5, "devise": "XOF"}]})
        p = st["postes"][0]
        self.assertEqual(p["etat"], "erreur")
        self.assertIsNone(p["usd"])

    def test_source_en_panne_ne_bloque_pas_les_autres(self):
        def casse():
            raise RuntimeError("boum")
        st = self.mois(fetchers=self.fetchers(openai=casse))
        par = {p["id"]: p for p in st["postes"]}
        self.assertEqual(par["openai"]["etat"], "attente")
        self.assertEqual(par["modal:a"]["usd"], 3.5)

    def test_ne_bloque_jamais_longtemps(self):
        stop = threading.Event()
        t0 = time.time()
        st = self.mois(fetchers=self.fetchers(modal=lambda: stop.wait(5) or []), wait=0.2)
        self.assertLess(time.time() - t0, 2)
        self.assertTrue(st["en_cours"])
        self.assertEqual({p["id"]: p for p in st["postes"]}["modal"]["etat"], "attente")
        stop.set()
        couts._thread.join(5)

    def test_cache_memoire_et_disque(self):
        appels = []

        def openai():
            appels.append(1)
            return {"cle": True, "montant": 1, "erreur": None}
        self.mois(fetchers=self.fetchers(openai=openai))
        self.mois(fetchers=self.fetchers(openai=openai))
        self.assertEqual(len(appels), 1)
        couts._memo.clear()  # redémarrage : relu depuis le fichier
        st = self.mois(fetchers=self.fetchers(openai=openai))
        self.assertEqual(len(appels), 1)
        self.assertEqual({p["id"]: p for p in st["postes"]}["openai"]["usd"], 1)

    def test_aucun_jeton_dans_le_cache(self):
        self.mois()
        self.assertNotIn("token", open(couts.cache_path()).read())


class ConfigTest(Base):
    def test_enregistrement(self):
        c = couts.save_config({"abonnements": [{"nom": " Claude  Max ", "montant": 90, "devise": "usd"}],
                               "codemagic": 12.5})
        self.assertEqual(c["abonnements"], [{"nom": "Claude Max", "montant": 90.0, "devise": "USD"}])
        self.assertEqual(settings.load_settings()["couts"]["codemagic"], 12.5)

    def test_refus(self):
        for bad in ({"abonnements": [{"nom": "", "montant": 1}]}, {"abonnements": "x"},
                    {"abonnements": [{"nom": "a", "montant": 1, "devise": "ZZZ"}]}, {"codemagic": -1},
                    {"anthropic_api": True}):
            with self.assertRaises(ValueError):
                couts.save_config(bad)


class ReglagesTest(Base):
    def test_validation_relais_et_taux(self):
        s = settings.load_settings()
        s["relais"] = {"url": "ftp://x", "numero": "abc"}
        s["couts"]["taux"] = {"EUR": -1, "XOF": 0.0017}
        settings.save_settings(s)
        out = settings.load_settings()
        self.assertEqual(out["relais"]["url"], settings.DEFAULTS["relais"]["url"])
        self.assertEqual(out["relais"]["numero"], "")
        self.assertEqual(out["couts"]["taux"], {"XOF": 0.0017})


class CommandeTest(Base):
    def test_texte_et_usage(self):
        st = self.mois({"codemagic": 4})
        text = couts.format_text(st)
        self.assertIn("Codemagic : 4.00 $", text)
        lines = []
        self.assertEqual(couts.command(["zzz"], out=lines.append), 2)
        with mock.patch.object(couts, "mois", return_value=st):
            self.assertEqual(couts.command([], out=lines.append), 0)


if __name__ == "__main__":
    unittest.main()
