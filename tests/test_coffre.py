"""Coffre-fort (stockage) : chiffrement Scrypt + AES-GCM, mot de passe maître, journal, et
`ccs coffre` avec un faux pont. Scrypt réduit (n=16) ; aucun vrai pont ni processus."""

import contextlib
import io
import json
import os
import shutil
import socket
import sys
import threading
import stat
import tempfile
import unittest
from pathlib import Path

from ccs_app import coffre

N = 16
MAITRE = "Maitre-Tres-Secret-1"
SECRET = "valeur-ultra-secrete-99"


class CoffreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ccs-coffre-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = self.tmp / "coffre.vault"
        self.journal = self.tmp / "coffre.journal"

    def test_mode_permanent_ouvre_sans_mot_de_passe(self):
        cle = self.tmp / "coffre.key"
        c = coffre.Coffre.creer(MAITRE, n=N, path=self.path)
        c.ajouter("api", "jeton", SECRET)
        with self.assertRaises(coffre.CoffreError):          # pas encore permanent
            coffre.Coffre.ouvrir_auto(self.path, cle_path=cle)
        c.activer_permanent(cle_path=cle)
        self.assertEqual(stat.S_IMODE(os.stat(cle).st_mode), 0o600)
        self.assertNotIn(SECRET.encode(), self.path.read_bytes())
        c2 = coffre.Coffre.ouvrir_auto(self.path, cle_path=cle)
        self.assertTrue(c2.permanent)
        self.assertEqual(bytes(c2.valeur("api")), SECRET.encode())
        c2.ajouter("autre", "jeton", "x")                    # l'écriture garde le mode permanent
        self.assertTrue(coffre.Coffre.ouvrir_auto(self.path, cle_path=cle).permanent)
        self.assertEqual(len(coffre.Coffre.ouvrir(MAITRE, self.path)), 2)   # maître toujours valable
        c2.changer("Nouveau-Maitre-99")                      # clé changée : mode permanent conservé
        self.assertEqual(len(coffre.Coffre.ouvrir_auto(self.path, cle_path=cle)), 2)
        c2.desactiver_permanent(cle_path=cle)
        self.assertFalse(cle.exists())
        with self.assertRaises(coffre.CoffreError):
            coffre.Coffre.ouvrir_auto(self.path, cle_path=cle)
        self.assertEqual(len(coffre.Coffre.ouvrir("Nouveau-Maitre-99", self.path)), 2)

    def test_creer_ouvrir_chiffre(self):
        self.assertFalse(coffre.initialise(self.path))
        c = coffre.Coffre.creer(MAITRE, n=N, path=self.path)
        self.assertTrue(c.ajouter("api", "jeton", SECRET, identifiant="moi", note="n"))
        self.assertFalse(c.ajouter("api", "jeton", SECRET + "2", identifiant="moi"))  # remplacée
        self.assertTrue(coffre.initialise(self.path))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        raw = self.path.read_bytes()
        self.assertNotIn(SECRET.encode(), raw)
        self.assertNotIn(b"api", raw)
        doc = json.loads(raw)
        self.assertEqual(set(doc), {"v", "sel", "n", "nonce", "data"})
        self.assertEqual(doc["n"], N)
        self.assertNotIn(SECRET, repr(c))
        c.fermer()
        c2 = coffre.Coffre.ouvrir(MAITRE, path=self.path)
        self.assertEqual(bytes(c2.valeur("api")), (SECRET + "2").encode())
        e = c2.lister()[0]
        self.assertNotIn("valeur", e)
        self.assertEqual((e["nom"], e["type"], e["identifiant"]), ("api", "jeton", "moi"))
        with self.assertRaises(coffre.CoffreError) as cm:
            c2.valeur("autre")
        self.assertEqual(cm.exception.code, "inconnu")
        self.assertTrue(c2.supprimer("api"))
        self.assertFalse(c2.supprimer("api"))

    def test_erreurs(self):
        with self.assertRaises(coffre.CoffreError) as cm:
            coffre.Coffre.creer("court", n=N, path=self.path)
        self.assertEqual(cm.exception.code, "court")
        c = coffre.Coffre.creer(MAITRE, n=N, path=self.path)
        for args, code in ((("a b", "jeton", "x"), "nom"), (("a", "autre", "x"), "type"),
                           (("a", "jeton", ""), "valeur")):
            with self.assertRaises(coffre.CoffreError) as cm:
                c.ajouter(*args)
            self.assertEqual(cm.exception.code, code)
        with self.assertRaises(coffre.CoffreError) as cm:
            coffre.Coffre.creer(MAITRE, n=N, path=self.path)
        self.assertEqual(cm.exception.code, "existe")
        with self.assertRaises(coffre.CoffreError) as cm:
            coffre.Coffre.ouvrir("Mauvais-maitre-0", path=self.path)
        self.assertEqual(cm.exception.code, "maitre")
        self.assertNotIn("Mauvais", str(cm.exception))
        with self.assertRaises(coffre.CoffreError) as cm:
            coffre.Coffre.ouvrir(MAITRE, path=self.tmp / "absent")
        self.assertEqual(cm.exception.code, "absent")
        self.path.write_text("pas du json")
        with self.assertRaises(coffre.CoffreError) as cm:
            coffre.Coffre.ouvrir(MAITRE, path=self.path)
        self.assertEqual(cm.exception.code, "illisible")

    def test_changer_et_fermer(self):
        c = coffre.Coffre.creer(MAITRE, n=N, path=self.path)
        c.ajouter("root", "root", SECRET)
        sel = c.sel
        self.assertTrue(c.verifie(MAITRE))
        self.assertFalse(c.verifie("autre-maitre-123"))
        c.changer("Nouveau-Maitre-22")
        self.assertNotEqual(c.sel, sel)
        with self.assertRaises(coffre.CoffreError):
            coffre.Coffre.ouvrir(MAITRE, path=self.path)
        c2 = coffre.Coffre.ouvrir("Nouveau-Maitre-22", path=self.path)
        val = c2.valeur("root")
        self.assertEqual(bytes(val), SECRET.encode())
        coffre.wipe(val)
        self.assertEqual(bytes(val), bytes(len(SECRET)))
        c2.marquer("root")
        self.assertEqual(c2.lister()[0]["usages"], 1)
        c2.fermer()
        self.assertEqual(len(c2), 0)
        with self.assertRaises(TypeError):
            import pickle
            pickle.dumps(c2)

    def test_journal(self):
        for i in range(coffre.JOURNAL_MAX + 5):
            coffre.journaliser("api", "utilise", f"cmd {i}", "cli", at=i, path=self.journal)
        rows = coffre.lire_journal(3, self.journal)
        self.assertEqual([r["at"] for r in rows], [504, 503, 502])
        self.assertEqual(set(rows[0]), {"at", "nom", "action", "commande", "source"})
        self.assertEqual(len(coffre.lire_journal(0, self.journal)), coffre.JOURNAL_MAX)
        self.assertEqual(stat.S_IMODE(os.stat(self.journal).st_mode), 0o600)
        # ne lève jamais
        coffre.journaliser("x", "ouvert", path=self.tmp / "absent" / "x" / "j")


class FakeProc:
    def __init__(self, cmd, env=None, stdin=None):
        self.cmd, self.env = cmd, env
        self.stdin = io.BytesIO() if stdin is not None else None
        if self.stdin is not None:
            self.stdin.close = lambda: setattr(self, "fed", self.stdin.getvalue())

    def wait(self):
        return 3


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.procs = []

    def req(self, op, **fields):
        self.calls.append((op, dict(fields)))
        return self.replies.get(op, {"ok": True})

    def popen(self, cmd, env=None, stdin=None):
        p = FakeProc(cmd, env, stdin)
        self.procs.append(p)
        return p

    def run_cmd(self, argv, **kw):
        out, err = io.StringIO(), io.StringIO()
        kw.setdefault("req", self.req)
        kw.setdefault("ensure", lambda: True)
        kw.setdefault("popen", self.popen)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = coffre.command(argv, **kw)
        return code, out.getvalue(), err.getvalue()

    def test_etat_lister_fermer(self):
        self.replies = {"status": {"initialise": True, "ouvert": True, "restant": 1800, "nb": 2,
                                   "demande": None},
                        "list": {"entrees": [{"nom": "api", "type": "jeton", "identifiant": "moi",
                                              "utilise": None}]},
                        "lock": {"ok": True, "had": True}}
        code, out, _ = self.run_cmd([])
        self.assertEqual(code, 0)
        self.assertIn("ouvert : encore 30 min, 2 entrées", out)
        code, out, _ = self.run_cmd(["lister"])
        self.assertIn("api", out)
        self.assertIn("(moi)", out)
        self.assertEqual(self.run_cmd(["fermer"])[1].strip(), "Coffre fermé.")
        self.replies["list"] = {"error": "ferme", "entrees": []}
        code, _, err = self.run_cmd(["lister"])
        self.assertEqual(code, 1)
        self.assertIn("fermé", err)

    def test_demander(self):
        self.replies = {"demander": {"ok": True, "existe": False}}
        code, out, _ = self.run_cmd(["demander", "wifi", "--note", "box"])
        self.assertEqual(code, 0)
        self.assertIn("rangée", out)
        op, champs = self.calls[-1]
        self.assertEqual((op, champs["nom"], champs["type"], champs["note"]),
                         ("demander", "wifi", "motdepasse", "box"))
        self.assertNotIn("valeur", champs)
        self.assertIn("ccs coffre demander wifi", champs["commande"])
        self.replies = {"demander": {"ok": False, "error": "refuse"}}
        code, _, err = self.run_cmd(["demander", "wifi"])
        self.assertEqual(code, 1)
        self.assertIn("refusée", err)
        for argv in (["demander"], ["demander", "a", "valeur"], ["demander", "root@vps"]):
            self.assertEqual(self.run_cmd(argv)[0], 2)

    def test_etat_permanent(self):
        self.assertEqual(coffre.status_text({"initialise": True, "ouvert": True, "permanent": True,
                                             "restant": None, "nb": 3}),
                         "Coffre ouvert en permanence : 3 entrées.")

    def test_sans_pont(self):
        def down(op, **_):
            raise FileNotFoundError("x")
        code, _, err = self.run_cmd(["etat"], req=down)
        self.assertEqual(code, 2)
        self.assertIn("ne répond pas", err)
        code, _, _ = self.run_cmd(["lancer", "--env", "T=api", "--", "true"], ensure=lambda: False)
        self.assertEqual(code, 2)

    def test_ajouter_supprimer(self):
        self.replies = {"add": {"ok": True}, "delete": {"ok": False, "error": "inconnu"}}
        code, out, _ = self.run_cmd(["ajouter", "api", "--type", "jeton", "--identifiant", "moi"],
                                    read_value=lambda: SECRET)
        self.assertEqual(code, 0)
        op, fields = self.calls[-1]
        self.assertEqual(op, "add")
        self.assertEqual(fields, {"nom": "api", "type": "jeton", "identifiant": "moi", "note": None,
                                  "valeur": SECRET})
        self.assertNotIn(SECRET, out)
        # la valeur ne passe jamais en argument
        self.assertEqual(self.run_cmd(["ajouter", "api", SECRET], read_value=lambda: "x")[0], 2)
        self.assertEqual(self.run_cmd(["ajouter", "a b"], read_value=lambda: "x")[0], 2)
        self.assertEqual(self.run_cmd(["ajouter", "api", "--type", "zz"], read_value=lambda: "x")[0], 2)
        self.assertEqual(self.run_cmd(["ajouter", "api"], read_value=lambda: "")[0], 1)
        code, _, err = self.run_cmd(["supprimer", "api"])
        self.assertEqual(code, 1)
        self.assertIn("inconnue", err)

    def test_lancer(self):
        got = {}

        def fetch(noms, commande, **kw):
            got["noms"], got["commande"] = noms, commande
            return {"api": bytearray(b"tok"), "pw": bytearray(b"mdp")}, None
        code, _, _ = self.run_cmd(["lancer", "--env", "TOKEN=api", "--stdin", "pw", "--",
                                   "curl", "-H", "x y"], fetch_fn=fetch)
        self.assertEqual(code, 3)
        self.assertEqual(got, {"noms": ["api", "pw"], "commande": "curl -H 'x y'"})
        p = self.procs[0]
        self.assertEqual(p.cmd, ["curl", "-H", "x y"])
        self.assertEqual(p.env[b"TOKEN"], b"tok")
        self.assertEqual(p.fed, b"mdp")

    def test_lancer_refus_et_erreurs(self):
        code, _, err = self.run_cmd(["lancer", "--env", "T=api", "--", "true"],
                                    fetch_fn=lambda n, c, **kw: (None, "refuse"))
        self.assertEqual(code, 1)
        self.assertIn("refusée", err)
        self.assertEqual(self.procs, [])
        for argv in (["lancer", "--", "true"], ["lancer", "--env", "T=api"],
                     ["lancer", "--env", "1T=api", "--", "true"], ["lancer", "--zz", "a", "--", "x"]):
            self.assertEqual(self.run_cmd(argv, fetch_fn=lambda n, c, **kw: self.fail("fetch"))[0], 2)

        def missing(cmd, env=None, stdin=None):
            raise FileNotFoundError(cmd[0])
        vals = {"api": bytearray(b"tok")}
        code, _, _ = self.run_cmd(["lancer", "--env", "T=api", "--", "absente"],
                                  fetch_fn=lambda n, c, **kw: (vals, None), popen=missing)
        self.assertEqual(code, 127)
        self.assertEqual(bytes(vals["api"]), bytes(3))   # effacée

    def test_lancer_depuis(self):
        got = {}

        def fetch_d(machine, noms, commande, source, **kw):
            got.update(machine=machine, noms=noms, source=source)
            return {"api": bytearray(b"tok")}, None
        code, _, _ = self.run_cmd(["lancer", "--depuis", "vps", "--env", "T=api", "--", "env"],
                                  ensure=lambda: self.fail("pont local"), fetch_distant_fn=fetch_d)
        self.assertEqual(code, 3)
        self.assertEqual((got["machine"], got["noms"]), ("vps", ["api"]))
        self.assertTrue(got["source"].startswith("cli:"))
        self.assertEqual(self.procs[0].env[b"T"], b"tok")

        def down(*a, **k):
            raise OSError("ssh")
        code, _, err = self.run_cmd(["lancer", "--depuis", "vps", "--env", "T=api", "--", "env"],
                                    fetch_distant_fn=down)
        self.assertEqual(code, 2)
        self.assertIn("vps injoignable", err)

    def test_remplir(self):
        class FakeCdp:
            def __init__(s, champs):
                s.champs, s.focus, s.saisi, s.js, s.ferme = champs, None, {}, [], False

            def evaluate(s, expr):
                s.js.append(expr)
                sel = json.loads(expr.split("querySelector(")[1].split("); if")[0])
                s.focus = sel if sel in s.champs else None
                return s.focus is not None

            def call(s, method, params):
                self.assertEqual(method, "Input.insertText")
                s.saisi[s.focus] = params["text"]

            def close(s):
                s.ferme = True
        self.replies = {"list": {"entrees": [{"nom": "site", "type": "motdepasse",
                                              "identifiant": "moi", "utilise": None}]}}
        secret = bytearray(b"s3cret")
        cdp = FakeCdp({"#u", coffre.CHAMP_MOTDEPASSE})
        got = {}

        def fetch(noms, commande, **kw):
            got["commande"] = commande
            return {"site": secret}, None
        code, out, err = self.run_cmd(
            ["remplir", "site", "--cdp", "9222", "--champ-identifiant", "#u"], fetch_fn=fetch,
            page_fn=lambda port, onglet: (cdp, "https://ex.org/login?x=1"))
        self.assertEqual(code, 0, err)
        self.assertEqual(cdp.saisi, {"#u": "moi", coffre.CHAMP_MOTDEPASSE: "s3cret"})
        self.assertFalse(any("s3cret" in j for j in cdp.js))
        self.assertNotIn("s3cret", out + err)
        self.assertEqual(secret, bytearray(len(secret)))  # effacé
        self.assertTrue(cdp.ferme)
        self.assertTrue(got["commande"].startswith("remplir https://ex.org/login"))
        # Pas de champ de mot de passe : échec
        cdp2 = FakeCdp(set())
        code, _, err = self.run_cmd(["remplir", "site", "--cdp", "9222"],
                                    fetch_fn=lambda n, c, **kw: ({"site": bytearray(b"x")}, None),
                                    page_fn=lambda port, onglet: (cdp2, "u"))
        self.assertEqual(code, 1)
        self.assertIn("aucun champ", err)
        # Arguments manquants
        code, _, _ = self.run_cmd(["remplir", "site"])
        self.assertEqual(code, 2)

    def test_journal_cli(self):
        tmp = Path(tempfile.mkdtemp(prefix="ccs-coffre-j-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        j = tmp / "j"
        coffre.journaliser("api", "utilise", "curl x", "cli", at=0, path=j)
        code, out, _ = self.run_cmd(["journal", "5"], journal_path_=j)
        self.assertEqual(code, 0)
        self.assertIn("utilise", out)
        self.assertIn("[cli] curl x", out)


if __name__ == "__main__":
    unittest.main()


class RelaisTest(unittest.TestCase):
    """`fetch_distant` par le vrai relais (lancé en local à la place de SSH) vers un faux coffre."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccs-relais-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "ccs"))
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(os.path.join(self.tmp, "ccs", "coffre.sock"))
        self.srv.listen(1)
        self.addCleanup(self.srv.close)
        self.req = None

        def serve():
            c, _ = self.srv.accept()
            with c:
                buf = b""
                while b"\n" not in buf:
                    buf += c.recv(4096)
                self.req = json.loads(buf.split(b"\n")[0])
                c.sendall(json.dumps({"ok": True, "noms": ["a", "b"], "tailles": [3, 0]}).encode()
                          + b"\nxyz")
        threading.Thread(target=serve, daemon=True).start()

    def popen(self, argv, **kw):
        import subprocess
        env = dict(os.environ, XDG_RUNTIME_DIR=self.tmp)
        return subprocess.Popen(argv, env=env, **kw)

    def test_fetch_distant(self):
        vals, code = coffre.fetch_distant("vps", ["a", "b"], "apt update", source="root:lp",
                                          popen=self.popen, timeout=10,
                                          argv=[sys.executable, "-c", coffre.RELAIS])
        self.assertIsNone(code)
        self.assertEqual({k: bytes(v) for k, v in vals.items()}, {"a": b"xyz", "b": b""})
        self.assertEqual(self.req, {"op": "get", "noms": ["a", "b"], "commande": "apt update",
                                    "source": "root:lp"})

    def test_relais_sans_coffre(self):
        os.unlink(os.path.join(self.tmp, "ccs", "coffre.sock"))
        relais = coffre.RELAIS.replace('"/run/user/%d" % uid, "/tmp/ccs-%d" % uid', "")
        self.assertNotEqual(relais, coffre.RELAIS)        # pas le vrai coffre de la machine
        vals, code = coffre.fetch_distant("vps", ["a"], "x", popen=self.popen, timeout=10,
                                          argv=[sys.executable, "-c", relais])
        self.assertEqual((vals, code), (None, "injoignable"))
