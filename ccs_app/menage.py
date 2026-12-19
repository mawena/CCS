"""Ménage de la mémoire (`ccs menage`) : repère les processus lancés par des sessions Claude et
oubliés (serveurs de dev, démons Gradle et Kotlin, navigateurs de test, émulateurs, node de tests)
et les arrête proprement pour rendre la RAM.

Sûreté d'abord : ne sont jamais touchés les processus d'un autre utilisateur (root compris), les
services de production (nginx, php-fpm, mysql, docker, libvirt, ccs-bridge, ccs-serveur…) ni rien
qui tourne sous un service systemd, sauf s'il descend d'un processus claude ou ccs. Tout passe
par /proc, lu à travers `proc` pour que les tests utilisent un faux /proc.
"""

import json
import os
import re
import signal
import sys
import time
from pathlib import Path

from . import core

SEUIL_HEURES = 2.0        # un processus actif depuis plus de 2 h sans CPU est « oublié »
ORPHELIN_MIN_S = 600      # un orphelin n'est jugé qu'après 10 min (pas un lancement en cours)
FENETRE_CPU_S = 300       # mesure du CPU : au moins 5 min d'écart entre deux relevés
RENOUVELLE_S = 900        # relevé de référence renouvelé au bout de 15 min
CPU_INACTIF = 0.02        # sous 2 % d'un cœur, le processus dort
ATTENTE_ARRET_S = 10      # SIGTERM, puis SIGKILL après 10 s
PROC = Path("/proc")

# Jamais touchés, quel que soit leur âge (nom du processus ou de l'exécutable).
PROTEGES = {"nginx", "php-fpm", "php-fpm8.3", "php-fpm8.2", "mysqld", "mariadbd", "mysql", "mariadb",
            "dockerd", "docker", "docker-proxy", "containerd", "containerd-shim", "libvirtd", "virtlogd",
            "virtqemud", "ccs-bridge", "ccs-serveur", "ccs-auth", "systemd", "sshd", "tailscaled"}
PROTEGES_MOTIFS = ("ccs-bridge", "ccs-serveur", "ccs-auth", "ccs serve")
ANCETRES_OK = ("claude", "ccs")   # un service dont le processus descend de ceux-là reste éligible

# genre : (libellé, démon ?) : un démon se détache seul, il n'est donc jamais « orphelin ».
_GENRES = {
    "gradle": ("Démon Gradle", True),
    "kotlin": ("Démon Kotlin", True),
    "navigateur": ("Navigateur de test", False),
    "emulateur": ("Émulateur Android", False),
    "serveur-dev": ("Serveur de développement", False),
    "tests-node": ("Tests node", False),
}
_DEV = re.compile(r"(^|[/\s])(vite|next dev|nuxt dev|webpack(-dev-server)? serve|"
                  r"npm run dev|npm start|yarn dev|pnpm dev|flask run|uvicorn|http\.server|"
                  r"live-server|ng serve|astro dev|parcel serve|http-server)(\s|$)")
_TESTS = re.compile(r"\b(jest|vitest|mocha|playwright test|karma|cypress)\b")


def _lire(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return b""


def _texte(path):
    return _lire(path).decode("utf-8", "replace")


def _genre(argv, comm):
    """Genre du processus d'après sa ligne de commande, ou None s'il n'est pas concerné."""
    ligne = " ".join(argv)
    base = os.path.basename(argv[0]) if argv else comm
    if "GradleDaemon" in ligne:
        return "gradle"
    if "KotlinCompileDaemon" in ligne:
        return "kotlin"
    if base.startswith(("qemu-system", "emulator")) or comm.startswith("qemu-system"):
        return "emulateur"
    if "--type=" not in ligne and ("ms-playwright" in ligne or (
            "--headless" in ligne and re.search(r"chrom|headless_shell", base))):
        return "navigateur"
    if "node" in base and _TESTS.search(ligne):
        return "tests-node"
    if (("node" in base) or base.startswith(("python", "uvicorn", "flask", "npm", "npx"))) and _DEV.search(ligne):
        return "serveur-dev"
    return None


def _protege(argv, comm):
    base = os.path.basename(argv[0]) if argv else ""
    if comm in PROTEGES or base in PROTEGES:
        return True
    ligne = " ".join(argv)
    return any(m in ligne for m in PROTEGES_MOTIFS)


def _stat(proc, pid):
    """(ppid, ticks CPU, début en ticks) de /proc/<pid>/stat, ou None."""
    raw = _texte(Path(proc) / str(pid) / "stat")
    fin = raw.rfind(")")
    if fin < 0:
        return None
    champs = raw[fin + 2:].split()
    try:
        return int(champs[1]), int(champs[11]) + int(champs[12]), int(champs[19])
    except (IndexError, ValueError):
        return None


def _champ_status(proc, pid, nom):
    for ligne in _texte(Path(proc) / str(pid) / "status").splitlines():
        if ligne.startswith(nom + ":"):
            try:
                return int(ligne.split()[1])
            except (IndexError, ValueError):
                return None
    return None


def _rss_ko(proc, pid):
    return _champ_status(proc, pid, "VmRSS") or 0


def _uid(proc, pid):
    return _champ_status(proc, pid, "Uid")


def _service(proc, pid):
    """Vrai si le processus vit dans un service systemd (hors session de l'utilisateur)."""
    for ligne in _texte(Path(proc) / str(pid) / "cgroup").splitlines():
        for part in ligne.rsplit(":", 1)[-1].split("/"):
            if part.endswith(".service") and not part.startswith("user@"):
                return True
    return False


def _argv(proc, pid):
    return [a for a in _texte(Path(proc) / str(pid) / "cmdline").split("\0") if a]


def _table(proc):
    """{pid: {ppid, ticks, debut, comm, argv}} de tous les processus lisibles."""
    out = {}
    for p in Path(proc).iterdir():
        if not p.name.isdigit():
            continue
        pid = int(p.name)
        st = _stat(proc, pid)
        if st is None:
            continue
        out[pid] = {"ppid": st[0], "ticks": st[1], "debut": st[2],
                    "comm": _texte(p / "comm").strip(), "argv": _argv(proc, pid)}
    return out


def _lignee(table, pid):
    """pid et ses ancêtres, du plus proche au plus lointain."""
    vus, cur = [], pid
    while cur in table and cur not in vus:
        vus.append(cur)
        cur = table[cur]["ppid"]
    return vus


def _descendants(table, pid):
    enfants = {}
    for p, info in table.items():
        enfants.setdefault(info["ppid"], []).append(p)
    out, pile = [], list(enfants.get(pid, []))
    while pile:
        p = pile.pop()
        out.append(p)
        pile.extend(enfants.get(p, []))
    return out


def _descend_de_claude(table, pid):
    for p in _lignee(table, pid)[1:]:
        info = table[p]
        base = os.path.basename(info["argv"][0]) if info["argv"] else info["comm"]
        if info["comm"] in ANCETRES_OK or base in ANCETRES_OK:
            return True
    return False


def journal_chemin():
    return core.ccs_dir("state") / "menage.jsonl"


def _cpu_inactif(cle, ticks, now, hz, age_s, releves):
    """Vrai si le processus n'a pas de CPU notable. Mesure entre deux relevés espacés d'au moins
    5 min ; sans relevé assez ancien, repli sur la moyenne depuis le lancement."""
    ref = releves.get(cle)
    if ref and now - ref[1] >= FENETRE_CPU_S:
        taux = (ticks - ref[0]) / hz / max(now - ref[1], 1)
        if now - ref[1] >= RENOUVELLE_S:
            releves[cle] = [ticks, now]
        return taux < CPU_INACTIF
    if ref is None:
        releves[cle] = [ticks, now]
    return age_s > 0 and (ticks / hz) / age_s < CPU_INACTIF


def scan(proc=PROC, uid=None, now=None, uptime=None, hz=None, heures=SEUIL_HEURES, etat=None, moi=None):
    """Processus candidats : liste de dicts {pid, nom, genre, mem_ko, age_s, oublie, raison}.
    `oublie` vaut vrai pour ceux qu'il faut arrêter. `etat` : fichier des relevés CPU (None :
    défaut, False : ne rien écrire)."""
    proc = Path(proc)
    uid = os.getuid() if uid is None else uid
    now = time.time() if now is None else now
    hz = hz or os.sysconf("SC_CLK_TCK")
    if uptime is None:
        try:
            uptime = float(_lire(proc / "uptime").split()[0])
        except (IndexError, ValueError):
            uptime = 0.0
    table = _table(proc)
    moi = set(_lignee(table, os.getpid())) if moi is None else set(moi)
    chemin = (core.ccs_dir("state") / "menage-cpu.json") if etat is None else etat
    releves = core.load_json(chemin).get("releves", {}) if chemin else {}
    vivants, out = set(), []
    for pid, info in sorted(table.items()):
        argv, comm = info["argv"], info["comm"]
        genre = _genre(argv, comm)
        if not genre or pid in moi or _protege(argv, comm) or _uid(proc, pid) != uid:
            continue
        parent = table.get(info["ppid"])
        # Un processus d'un navigateur ou émulateur dont le parent est du même genre fait partie de son arbre.
        if genre in ("navigateur", "emulateur") and parent and _genre(parent["argv"], parent["comm"]) == genre:
            continue
        if _service(proc, pid) and not _descend_de_claude(table, pid):
            continue
        age_s = max(uptime - info["debut"] / hz, 0)
        cle = f"{pid}:{info['debut']}"
        vivants.add(cle)
        inactif = _cpu_inactif(cle, info["ticks"], now, hz, age_s, releves)
        mem = _rss_ko(proc, pid) + sum(_rss_ko(proc, d) for d in _descendants(table, pid))
        raison, oublie = "", False
        orphelin = info["ppid"] <= 1 or (parent or {}).get("comm") == "systemd"
        if age_s >= heures * 3600 and inactif:
            oublie, raison = True, f"inactif depuis plus de {heures:g} h"
        elif orphelin and not _GENRES[genre][1] and age_s >= ORPHELIN_MIN_S:
            oublie, raison = True, "session Claude terminée (processus orphelin)"
        out.append({"pid": pid, "debut": info["debut"], "nom": _GENRES[genre][0], "genre": genre,
                    "commande": " ".join(argv)[:160], "mem_ko": mem, "age_s": int(age_s),
                    "oublie": oublie, "raison": raison})
    if chemin:
        try:
            core.atomic_write_json(chemin, {"releves": {k: v for k, v in releves.items() if k in vivants}})
        except OSError:
            pass
    return out


def oublies(**kw):
    return [p for p in scan(**kw) if p["oublie"]]


def memoire_libre_ko(proc=PROC):
    for ligne in _texte(Path(proc) / "meminfo").splitlines():
        if ligne.startswith("MemAvailable:"):
            try:
                return int(ligne.split()[1])
            except (IndexError, ValueError):
                return 0
    return 0


def _journaliser(entree, chemin=None):
    chemin = Path(chemin or journal_chemin())
    try:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with open(chemin, "a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _vivant(proc, pid, debut):
    st = _stat(proc, pid)
    return st is not None and st[2] == debut


def arreter(items, proc=PROC, kill=os.kill, dormir=time.sleep, journal=None, attente=ATTENTE_ARRET_S,
            maintenant=time.time):
    """Arrête proprement chaque processus de `items` : SIGTERM, puis SIGKILL après `attente` s.
    Vérifie que le PID est toujours le même processus. Renvoie [{pid, nom, mem_ko, resultat}]."""
    table = _table(proc)
    res = []
    for it in items:
        pid, debut = it["pid"], it.get("debut")
        base = {"pid": pid, "nom": it["nom"], "mem_ko": it["mem_ko"]}
        if debut is not None and not _vivant(proc, pid, debut):
            res.append(dict(base, resultat="déjà fini"))
            continue
        enfants = _descendants(table, pid)
        try:
            kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            res.append(dict(base, resultat="déjà fini"))
            continue
        except PermissionError:
            res.append(dict(base, resultat="refusé"))
            continue
        fin = "arrêté"
        for _ in range(max(int(attente * 2), 1)):
            if debut is not None and not _vivant(proc, pid, debut):
                break
            dormir(0.5)
        else:
            if debut is None or _vivant(proc, pid, debut):
                fin = "tué (SIGKILL)"
                for p in [pid] + enfants:
                    try:
                        kill(p, signal.SIGKILL)
                    except OSError:
                        pass
        res.append(dict(base, resultat=fin))
        _journaliser({"ts": int(maintenant()), "pid": pid, "nom": it["nom"], "genre": it.get("genre"),
                      "commande": it.get("commande", ""), "mem_ko": it["mem_ko"],
                      "raison": it.get("raison", ""), "resultat": fin}, journal)
    return res


_CLES_SCAN = ("proc", "uid", "now", "uptime", "hz", "heures", "etat", "moi")


def stop(pids=None, **kw):
    """Arrête les oubliés (tous, ou ceux de `pids`). Seuls les processus que `scan` juge oubliés
    sont visés : un PID quelconque n'est jamais tué."""
    scan_kw = {k: kw[k] for k in _CLES_SCAN if k in kw}
    arret_kw = {k: v for k, v in kw.items() if k not in _CLES_SCAN or k == "proc"}
    cibles = oublies(**scan_kw)
    if pids is not None:
        voulus = {int(p) for p in pids}
        cibles = [c for c in cibles if c["pid"] in voulus]
    return arreter(cibles, **arret_kw)


def resume(**kw):
    """État pour le pont : processus oubliés, mémoire libérable et mémoire disponible (ko)."""
    items = oublies(**kw)
    return {"items": items, "total_ko": sum(i["mem_ko"] for i in items),
            "libre_ko": memoire_libre_ko(kw.get("proc", PROC))}


def passage_auto(settings, **kw):
    """Passage périodique du service : arrête les oubliés si `menage.auto` est actif."""
    cfg = settings.get("menage", {})
    if not cfg.get("auto"):
        return []
    return stop(heures=cfg.get("hours", SEUIL_HEURES), **kw)


def _mem(ko):
    return f"{ko / 1024:.0f} Mo" if ko < 1024 * 1024 else f"{ko / 1024 / 1024:.1f} Go"


def _age(s):
    if s >= 86400:
        return f"{s // 86400} j {s % 86400 // 3600} h"
    return f"{s // 3600} h {s % 3600 // 60:02d}" if s >= 3600 else f"{s // 60} min"


def command(args, out=None, **kw):
    """`ccs menage [--arreter] [--sec] [--tout] [--heures N]` : liste ou arrête les oubliés."""
    out = out or sys.stdout
    args = list(args)
    if args and args[0] in ("-h", "--help", "aide"):
        print("usage : ccs menage [--arreter] [--sec] [--tout] [--heures N]\n"
              "  (sans option) liste les processus oubliés : nom, PID, mémoire, âge, raison\n"
              "  --arreter     les arrête proprement (SIGTERM, puis SIGKILL après 10 s)\n"
              "  --sec         simule : montre ce qui serait arrêté, sans rien arrêter\n"
              "  --tout        liste aussi les processus repérés mais pas encore oubliés\n"
              "  --heures N    seuil d'inactivité (défaut 2)", file=out)
        return 0
    heures, arret, sec, tout = SEUIL_HEURES, False, False, False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--arreter":
            arret = True
        elif a == "--sec":
            sec = True
        elif a == "--tout":
            tout = True
        elif a == "--heures" and i + 1 < len(args):
            try:
                heures = float(args[i + 1])
            except ValueError:
                print("ccs menage : --heures attend un nombre.", file=sys.stderr)
                return 2
            i += 1
        else:
            print(f"ccs menage : option inconnue « {a} » (voir ccs menage aide).", file=sys.stderr)
            return 2
        i += 1
    trouves = scan(heures=heures, **kw)
    liste = trouves if tout else [p for p in trouves if p["oublie"]]
    if not liste:
        print(f"Rien ne traîne : {_mem(memoire_libre_ko(kw.get('proc', PROC)))} disponibles.", file=out)
        return 0
    for p in liste:
        etat = p["raison"] if p["oublie"] else "actif, laissé tranquille"
        print(f"{p['nom']:<26} PID {p['pid']:<8} {_mem(p['mem_ko']):>8}  {_age(p['age_s']):>9}  {etat}", file=out)
    cibles = [p for p in liste if p["oublie"]]
    total = sum(p["mem_ko"] for p in cibles)
    if not arret or sec:
        suite = (" (simulation : rien n'a été arrêté)" if sec and arret else
                 " Lancez « ccs menage --arreter » pour les arrêter." if cibles else "")
        print(f"{len(cibles)} oublié(s), {_mem(total)} à rendre.{suite}", file=out)
        return 0
    res = arreter(cibles, **({"proc": kw["proc"]} if "proc" in kw else {}))
    for r in res:
        print(f"{r['nom']} (PID {r['pid']}) : {r['resultat']}", file=out)
    print(f"{_mem(sum(r['mem_ko'] for r in res))} rendus.", file=out)
    return 0
