"""Vue d'ensemble des projets git de Charles (page « Projets ») et lancement des releases.

Lecture seule pour la liste : aucun `git fetch` (pas de réseau), des `git status`/`for-each-ref`
locaux, une seule lecture de `dpkg-query` pour tous les paquets, résultat gardé 60 s.

Les releases tournent dans un processus détaché (`ccs release … --etat fichier`), avec son journal
dans `~/.local/state/ccs/releases/` : redémarrer le pont (installer ccs-serveur, par exemple) ne
tue donc pas une release en cours, et la page retrouve le journal en la rouvrant.
"""

import json
import os
import re
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import core, release

RACINES = ("Work/perso", "Work/pro", "Work/Mawena")
TTL = 60
_cache = {"t": 0.0, "cle": None, "donnees": None}
EN_COURS = re.compile(r"^##(?!#).*\(en cours\)", re.M | re.I)


def racines(home=None):
    home = Path(home) if home else core.paths().home
    return [home / r for r in RACINES]


def depots(home=None):
    """Dossiers contenant un dépôt git, dans les trois racines (un niveau)."""
    trouves = []
    for racine in racines(home):
        try:
            enfants = sorted(racine.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        trouves += [p for p in enfants if p.is_dir() and (p / ".git").exists()]
    return trouves


def _git(dossier, *args):
    try:
        r = subprocess.run(["git", "-C", str(dossier), *args], capture_output=True, text=True,
                           timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def paquets_installes():
    """{nom: version} de tous les paquets dpkg (une seule commande)."""
    try:
        r = subprocess.run(["dpkg-query", "-W", "-f", "${Package} ${Version}\\n"], capture_output=True,
                           text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for ligne in r.stdout.splitlines():
        nom, _, version = ligne.partition(" ")
        if nom and version:
            out[nom] = version
    return out


def version_amont(version):
    """« 1:2.22.0-1 » → « 2.22.0 »."""
    return version.split(":", 1)[-1].rsplit("-", 1)[0] if "-" in version else version.split(":", 1)[-1]


def etat_deploiement(nom, tag, paquets, alias=()):
    """« deploye » (paquet à la version du dernier tag), « en retard » ou « sans paquet »."""
    for candidat in (nom, nom.lower(), *alias):
        if candidat in paquets:
            if tag and version_amont(paquets[candidat]) == tag.lstrip("v"):
                return "deploye", paquets[candidat]
            return "en_retard", paquets[candidat]
    return "sans_paquet", ""


def _lire(chemin):
    try:
        return Path(chemin).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def fiche(dossier, paquets):
    """Une ligne du tableau pour un dépôt (jamais d'exception : un dépôt cassé ne bloque pas la liste)."""
    dossier = Path(dossier)
    statut = _git(dossier, "status", "--porcelain=v2", "--branch")
    branche, ahead, amont, modifies = "", 0, False, 0
    for ligne in statut.splitlines():
        if ligne.startswith("# branch.head "):
            branche = ligne.split(" ", 2)[2]
        elif ligne.startswith("# branch.upstream "):
            amont = True
        elif ligne.startswith("# branch.ab "):
            m = re.match(r"# branch\.ab \+(\d+) -(\d+)", ligne)
            ahead = int(m.group(1)) if m else 0
        elif not ligne.startswith("#") and ligne.strip():
            modifies += 1
    tag, date = "", ""
    ref = _git(dossier, "for-each-ref", "--sort=-v:refname", "--count=1", "--format=%(refname:short)|%(creatordate:short)",
               "refs/tags/v[0-9]*").strip()
    if ref:
        tag, _, date = ref.partition("|")
    try:
        recette = release.lire_recette(dossier)
        nom, avec_recette = recette.nom, recette.presente
    except release.ErreurRelease:
        nom, avec_recette = dossier.name, True
    non_publie = release.section_non_vide(_lire(dossier / "CHANGELOG.md"))
    phase = ""
    m = EN_COURS.search(_lire(dossier / "ROADMAP.md"))
    if m:
        phase = re.sub(r"^#+\s*|\s*\(en cours\)\s*$", "", m.group(0), flags=re.I).strip()
    deploiement, installee = etat_deploiement(nom, tag, paquets, (dossier.name, dossier.name.lower()))
    return {"nom": dossier.name, "chemin": str(dossier), "branche": branche, "modifies": modifies,
            "non_pousses": ahead, "sans_amont": not amont, "tag": tag, "date_tag": date,
            "a_publier": non_publie, "phase": phase, "deploiement": deploiement,
            "version_installee": installee, "recette": avec_recette, "nom_paquet": nom}


def lister(home=None, force=False, paquets=None):
    """Tous les projets, 60 s de cache (clé : les racines, pour les tests)."""
    cle = str(home)
    if not force and _cache["donnees"] is not None and _cache["cle"] == cle and time.time() - _cache["t"] < TTL:
        return _cache["donnees"]
    paquets = paquets_installes() if paquets is None else paquets
    dossiers = depots(home)
    with ThreadPoolExecutor(max_workers=4) as pool:
        lignes = list(pool.map(lambda d: fiche(d, paquets), dossiers))
    donnees = {"projets": lignes, "t": time.time()}
    _cache.update(t=time.time(), cle=cle, donnees=donnees)
    return donnees


# --------------------------------------------------------------------------
# Releases lancées depuis la page
# --------------------------------------------------------------------------

def dossier_journaux():
    d = core.ccs_dir("state") / "releases"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _vivant(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def projet_connu(chemin, home=None):
    """Le chemin doit être l'un des dépôts listés : le pont ne lance rien ailleurs."""
    try:
        reel = Path(chemin).resolve()
    except (OSError, ValueError):
        return None
    return next((d for d in depots(home) if d.resolve() == reel), None)


def plan(chemin, version=None, home=None):
    """Mode à blanc : le plan, la version proposée et les avertissements (rien n'est modifié)."""
    dossier = projet_connu(chemin, home)
    if not dossier:
        raise ValueError("Projet inconnu.")
    lignes = []
    r = release.Release(dossier, version or None, True, lignes.append)
    res = r.executer()
    return {"ok": res.ok, "version": res.version, "erreur": res.erreur, "journal": lignes,
            "etapes": [{"id": i, "titre": t.replace("{v}", res.version)} for i, t in r.etapes()]}


def en_cours():
    """Release en cours (état + identifiant), ou None. Une seule à la fois : machine partagée."""
    for f in sorted(dossier_journaux().glob("*.json")):
        try:
            etat = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if etat.get("etat") == "en cours" and _vivant(etat.get("pid")):
            return {**etat, "id": f.stem}
    return None


def lancer(chemin, version=None, home=None):
    dossier = projet_connu(chemin, home)
    if not dossier:
        raise ValueError("Projet inconnu.")
    deja = en_cours()
    if deja:
        raise ValueError(f"Une release est déjà en cours ({Path(deja['dossier']).name}) : attends la fin.")
    ident = f"{int(time.time())}-{uuid.uuid4().hex[:6]}"
    base = dossier_journaux() / ident
    etat = str(base) + ".json"
    argv = [sys.executable, "-c", "import sys; from ccs_app import release; sys.exit(release.command(sys.argv[1:]))",
            str(dossier), "--etat", etat] + (["--version", version] if version else [])
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent.parent), PYTHONUNBUFFERED="1")
    journal = open(str(base) + ".log", "wb")
    p = subprocess.Popen(argv, stdout=journal, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True, env=env, cwd=str(dossier))
    journal.close()
    Path(etat).write_text(json.dumps({"etat": "en cours", "pid": p.pid, "dossier": str(dossier)}), encoding="utf-8")
    return {"id": ident}


def suivre(ident, offset=0):
    """Journal depuis l'octet `offset` + état : {lignes, offset, etat, erreur}."""
    if not re.fullmatch(r"[0-9]+-[0-9a-f]{6}", str(ident)):
        raise ValueError("Identifiant invalide.")
    base = dossier_journaux() / ident
    try:
        with open(str(base) + ".log", "rb") as f:
            f.seek(int(offset or 0))
            brut = f.read()
            fin = f.tell()
    except OSError:
        raise ValueError("Journal introuvable.")
    try:
        etat = json.loads(Path(str(base) + ".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        etat = {}
    statut = etat.get("etat", "inconnu")
    if statut == "en cours" and not _vivant(etat.get("pid")):
        statut = "echec"          # processus disparu sans écrire son état
    if statut != "en cours":
        _cache["donnees"] = None      # la liste doit montrer le nouveau tag
    return {"lignes": brut.decode("utf-8", "replace").splitlines(), "offset": fin, "etat": statut,
            "erreur": etat.get("erreur", ""), "version": etat.get("version", "")}
