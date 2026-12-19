"""Ménage de la mémoire : faux /proc dans un dossier temporaire, aucun vrai arrêt de processus."""

import asyncio
import io
import json
import signal
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ccs_app import menage
from ccs_app.server import bridge, rpc

HZ = 100
UID = 1000
UPTIME = 100000.0   # secondes


def faux_proc(root, pid, argv, comm=None, ppid=100, uid=UID, age_h=3.0, cpu_s=1.0, rss=50000,
              cgroup="0::/user.slice/user-1000.slice/session-3.scope"):
    d = Path(root) / str(pid)
    d.mkdir(parents=True)
    debut = int((UPTIME - age_h * 3600) * HZ)
    comm = comm or Path(argv[0]).name[:15]
    champs = ["S", str(ppid)] + ["0"] * 9 + [str(int(cpu_s * HZ)), "0"] + ["0"] * 6 + [str(debut)]
    (d / "stat").write_text(f"{pid} ({comm}) " + " ".join(champs) + " 0 0\n")
    (d / "comm").write_text(comm + "\n")
    (d / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
    (d / "status").write_text(f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\nVmRSS:\t{rss} kB\n")
    (d / "cgroup").write_text(cgroup + "\n")
    return debut


class MenageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proc = Path(self.tmp.name) / "proc"
        self.proc.mkdir()
        (self.proc / "uptime").write_text(f"{UPTIME} 0\n")
        (self.proc / "meminfo").write_text("MemTotal: 1 kB\nMemAvailable:    2097152 kB\n")
        self.etat = Path(self.tmp.name) / "cpu.json"
        self.journal = Path(self.tmp.name) / "menage.jsonl"
        faux_proc(self.proc, 100, ["claude"], comm="claude", ppid=1, age_h=10)

    def kw(self, now=1000.0):
        return dict(proc=self.proc, uid=UID, now=now, uptime=UPTIME, hz=HZ, moi=[], etat=self.etat)

    def scan(self, **kw):
        return menage.scan(**self.kw(), **kw)

    def test_demon_gradle_inactif_est_oublie(self):
        faux_proc(self.proc, 200, ["java", "-cp", "x", "org.gradle.launcher.daemon.bootstrap.GradleDaemon", "8.5"])
        (p,) = self.scan()
        self.assertEqual((p["pid"], p["genre"], p["oublie"]), (200, "gradle", True))
        self.assertIn("inactif", p["raison"])
        self.assertEqual(p["mem_ko"], 50000)

    def test_recent_ou_actif_laisse_tranquille(self):
        faux_proc(self.proc, 201, ["java", "KotlinCompileDaemon"], age_h=0.5)
        faux_proc(self.proc, 202, ["node", "/x/node_modules/.bin/vite"], age_h=5, cpu_s=15000)
        res = {p["pid"]: p["oublie"] for p in self.scan()}
        self.assertEqual(res, {201: False, 202: False})

    def test_orphelin_hors_demon_oublie_vite(self):
        faux_proc(self.proc, 210, ["python3", "-m", "http.server", "8000"], ppid=1, age_h=0.5)
        faux_proc(self.proc, 211, ["java", "GradleDaemon"], ppid=1, age_h=0.5)   # démon : jamais orphelin
        faux_proc(self.proc, 212, ["python3", "-m", "http.server", "8001"], ppid=100, age_h=0.5)
        res = {p["pid"]: p["oublie"] for p in self.scan()}
        self.assertEqual(res, {210: True, 211: False, 212: False})

    def test_navigateur_somme_ses_enfants_et_ignore_leurs_processus(self):
        faux_proc(self.proc, 220, ["/home/u/.cache/ms-playwright/chromium-1/chrome", "--headless"], rss=1000)
        faux_proc(self.proc, 221, ["/home/u/.cache/ms-playwright/chromium-1/chrome", "--type=renderer"],
                  ppid=220, rss=2000)
        res = self.scan()
        self.assertEqual([(p["pid"], p["genre"], p["mem_ko"]) for p in res], [(220, "navigateur", 3000)])

    def test_jamais_les_proteges_ni_les_autres_utilisateurs_ni_les_services(self):
        faux_proc(self.proc, 300, ["java", "GradleDaemon"], uid=0)
        faux_proc(self.proc, 301, ["java", "GradleDaemon"], uid=1001)
        faux_proc(self.proc, 302, ["/usr/bin/ccs-bridge", "--http.server"], comm="ccs-bridge")
        faux_proc(self.proc, 303, ["uvicorn", "app:app"], ppid=1, cgroup="0::/system.slice/monapp.service")
        faux_proc(self.proc, 304, ["nginx", "uvicorn"], comm="nginx")
        faux_proc(self.proc, 305, ["python3", "-m", "http.server"], cgroup="0::/system.slice/ccs.service",
                  ppid=100)   # sous service, mais descend de claude : éligible
        res = {p["pid"] for p in self.scan()}
        self.assertEqual(res, {305})

    def test_cpu_par_releves(self):
        faux_proc(self.proc, 400, ["node", "vite"], age_h=3, cpu_s=5000)   # moyenne de vie : 46 % (actif)
        self.assertFalse(self.scan()[0]["oublie"])
        # 10 min plus tard, aucun tick de plus : inactif malgré la moyenne depuis le lancement
        (p,) = menage.scan(**self.kw(now=1600.0))
        self.assertTrue(p["oublie"])

    def test_arret_sigterm_puis_sigkill(self):
        deb = faux_proc(self.proc, 500, ["java", "GradleDaemon"])
        item = {"pid": 500, "debut": deb, "nom": "Démon Gradle", "mem_ko": 50000}
        envoyes = []
        res = menage.arreter([item], proc=self.proc, kill=lambda p, s: envoyes.append((p, s)),
                             dormir=lambda s: None, journal=self.journal, attente=1)
        self.assertEqual(envoyes, [(500, signal.SIGTERM), (500, signal.SIGKILL)])
        self.assertEqual(res[0]["resultat"], "tué (SIGKILL)")
        ligne = json.loads(self.journal.read_text().splitlines()[0])
        self.assertEqual((ligne["pid"], ligne["resultat"]), (500, "tué (SIGKILL)"))

    def test_arret_propre_sans_sigkill(self):
        deb = faux_proc(self.proc, 501, ["java", "GradleDaemon"])
        item = {"pid": 501, "debut": deb, "nom": "Démon Gradle", "mem_ko": 1}
        envoyes = []

        def kill(p, s):
            envoyes.append(s)
            (self.proc / str(p) / "stat").unlink()   # le processus disparaît

        res = menage.arreter([item], proc=self.proc, kill=kill, dormir=lambda s: None, journal=self.journal)
        self.assertEqual((envoyes, res[0]["resultat"]), ([signal.SIGTERM], "arrêté"))

    def test_pid_reutilise_pas_tue(self):
        faux_proc(self.proc, 502, ["bash"])
        envoyes = []
        res = menage.arreter([{"pid": 502, "debut": 1, "nom": "x", "mem_ko": 1}], proc=self.proc,
                             kill=lambda p, s: envoyes.append(s), journal=self.journal)
        self.assertEqual((envoyes, res[0]["resultat"]), ([], "déjà fini"))

    def test_stop_ne_vise_que_les_oublies(self):
        faux_proc(self.proc, 600, ["java", "GradleDaemon"])
        faux_proc(self.proc, 601, ["java", "KotlinCompileDaemon"], age_h=0.1)
        envoyes = []
        res = menage.stop([600, 601, 100], kill=lambda p, s: envoyes.append(p), dormir=lambda s: None,
                          journal=self.journal, attente=0, **self.kw())
        self.assertEqual(set(envoyes), {600})
        self.assertEqual([r["pid"] for r in res], [600])

    def test_commande_liste_et_simule(self):
        faux_proc(self.proc, 700, ["java", "GradleDaemon"])
        out = io.StringIO()
        with mock.patch.object(menage, "arreter") as arr:
            self.assertEqual(menage.command(["--arreter", "--sec"], out=out, **self.kw()), 0)
        arr.assert_not_called()
        txt = out.getvalue()
        self.assertIn("Démon Gradle", txt)
        self.assertIn("PID 700", txt)
        self.assertIn("simulation", txt)

    def test_commande_vide_dit_la_ram_libre(self):
        out = io.StringIO()
        menage.command([], out=out, **self.kw())
        self.assertIn("Rien ne traîne : 2.0 Go", out.getvalue())

    def test_auto_desactive_par_defaut(self):
        with mock.patch.object(menage, "stop") as st:
            self.assertEqual(menage.passage_auto({"menage": {"auto": False, "hours": 2}}), [])
            st.assert_not_called()
            menage.passage_auto({"menage": {"auto": True, "hours": 3}})
            st.assert_called_once_with(heures=3)

    def test_methodes_du_pont(self):
        b = bridge.Bridge("alice", None, local=True, start_daemon=False, install_claude=False)
        faux = {"items": [{"pid": 1, "mem_ko": 10}], "total_ko": 10, "libre_ko": 5}
        with mock.patch.object(menage, "resume", return_value=faux), \
                mock.patch.object(menage, "stop", return_value=[{"pid": 1}]) as st:
            self.assertEqual(asyncio.run(b.menage_list(None, {})), faux)
            r = asyncio.run(b.menage_stop(None, {"pids": [1]}))
            st.assert_called_once_with([1])
            self.assertEqual(r["arretes"], [{"pid": 1}])
            with self.assertRaises(rpc.RpcError):
                asyncio.run(b.menage_stop(None, {"pids": ["1; rm"]}))
        self.assertIn("menage.stop", b._handlers)


if __name__ == "__main__":
    unittest.main()
