"""Release en un clic : `ccs release [<dossier>] [--version x.y.z] [--sec]`.

Enchaîne, pour un projet en git flow, les étapes qu'on faisait à la main : version, CHANGELOG,
tests, paquets, fusion de `release/x.y.z` dans `main` et `develop`, tag annoté, push, `gh release
create`, dépôt APT, déploiement. Chaque étape est journalisée ; on s'arrête à la première erreur
avec un message clair. Rien n'est jamais détruit : on ne supprime que ce que cette exécution a créé
(son worktree temporaire et sa branche `release/x.y.z` tant qu'elle n'est pas fusionnée).

Recette facultative du projet : `.ccs/release.toml` (voir `Recette`). Sans recette : git flow +
CHANGELOG + `gh release` sans fichier.

Construction dans un worktree détaché (`git worktree add --detach`) : le `dist/` et les fichiers
du dépôt principal ne bougent pas pendant les tests et la construction. Seule la fusion dans
`develop` touche le dépôt principal (arbre vérifié propre, fusion sans conflit possible car la
branche de release part du bout de `develop`).
"""

import datetime as dt
import glob
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RECETTE = Path(".ccs") / "release.toml"
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
NON_PUBLIE = re.compile(r"^##[ \t]+\[?(?:Non publié|Unreleased)\]?[ \t]*$", re.M | re.I)
ENTETE = re.compile(r"^##[ \t]+\[", re.M)
SOUS_TITRE = re.compile(r"^###[ \t]+(.+?)[ \t]*$", re.M)
SEULEMENT_CORRECTIFS = {"corrigé", "corrigés", "sécurité", "fixed", "security"}
DEPOT_APT = Path.home() / "Work" / "perso" / "Depot" / "depot.py"


class ErreurRelease(Exception):
    """Étape impossible : le message dit quoi faire."""


# --------------------------------------------------------------------------
# Recette, CHANGELOG, versions (fonctions pures)
# --------------------------------------------------------------------------

@dataclass
class Recette:
    nom: str
    version: str = ""            # commande qui change la version ({version})
    tests: str = ""
    construire: str = ""
    fichiers: list = field(default_factory=list)
    apt: bool = False
    deployer: str = ""
    presente: bool = False       # un fichier .ccs/release.toml existe


def lire_recette(dossier):
    """Recette du projet ; sans fichier, valeurs par défaut (nom = nom du dossier)."""
    dossier = Path(dossier)
    fichier = dossier / RECETTE
    donnees = {}
    if fichier.is_file():
        try:
            donnees = tomllib.loads(fichier.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise ErreurRelease(f"{RECETTE} illisible : {e}")
    fichiers = donnees.get("fichiers", [])
    if isinstance(fichiers, str):
        fichiers = [fichiers]
    return Recette(
        nom=str(donnees.get("nom") or dossier.resolve().name),
        version=str(donnees.get("version") or ""), tests=str(donnees.get("tests") or ""),
        construire=str(donnees.get("construire") or ""), fichiers=[str(f) for f in fichiers],
        apt=bool(donnees.get("apt", False)), deployer=str(donnees.get("deployer") or ""),
        presente=fichier.is_file())


def section_non_publie(texte):
    """Corps de la section « Non publié » du CHANGELOG ('' si absente)."""
    m = NON_PUBLIE.search(texte)
    if not m:
        return ""
    suite = texte[m.end():]
    fin = ENTETE.search(suite)
    return (suite[:fin.start()] if fin else suite).strip("\n")


def section_non_vide(texte):
    """Vrai s'il y a autre chose que des titres dans « Non publié » (= une release à faire)."""
    return any(ligne.strip() and not ligne.lstrip().startswith("#")
               for ligne in section_non_publie(texte).splitlines())


def section_version(texte, version):
    """Notes de la version `version` (corps de sa section `## [x.y.z]`), '' si absente."""
    m = re.search(rf"^##[ \t]+\[{re.escape(version)}\][^\n]*$", texte, re.M)
    if not m:
        return ""
    suite = texte[m.end():]
    fin = ENTETE.search(suite)
    return (suite[:fin.start()] if fin else suite).strip("\n")


def analyser(version):
    m = SEMVER.match(version or "")
    return tuple(int(x) for x in m.groups()) if m else None


def proposer_version(derniere, texte):
    """SemVer proposé d'après « Non publié » : BREAKING/Incompatible → majeure ; seulement
    « Corrigé » → correctif ; sinon mineure. Sans tag, 0.1.0."""
    base = analyser((derniere or "").lstrip("v"))
    if base is None:
        return "0.1.0"
    corps = section_non_publie(texte)
    titres = {t.lower() for t in SOUS_TITRE.findall(corps)}
    if re.search(r"BREAKING|incompatible", corps, re.I):
        return f"{base[0] + 1}.0.0"
    if titres and titres <= SEULEMENT_CORRECTIFS:
        return f"{base[0]}.{base[1]}.{base[2] + 1}"
    return f"{base[0]}.{base[1] + 1}.0"


def publier_changelog(texte, version, date):
    """« Non publié » devient `## [version] - date`, une section « Non publié » vide reste au-dessus."""
    m = NON_PUBLIE.search(texte)
    if not m:
        raise ErreurRelease("CHANGELOG.md : pas de section « Non publié ».")
    return texte[:m.start()] + f"## [Non publié]\n\n## [{version}] - {date}" + texte[m.end():]


# --------------------------------------------------------------------------
# Exécution des commandes
# --------------------------------------------------------------------------

def lancer(argv, cwd, journal, env=None):
    """Lance une commande en relayant sa sortie ligne à ligne au journal ; renvoie (code, sortie)."""
    journal("$ " + " ".join(shlex.quote(a) for a in argv))
    try:
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, errors="replace")
    except OSError as e:
        journal(f"  impossible de lancer {argv[0]} : {e}")
        return 127, ""
    lignes = []
    for ligne in p.stdout:
        ligne = ligne.rstrip("\n")
        lignes.append(ligne)
        journal("  " + ligne)
    return p.wait(), "\n".join(lignes)


@dataclass
class Resultat:
    ok: bool = False
    version: str = ""
    etapes: list = field(default_factory=list)     # (id, "ok" | "echec" | "plan")
    erreur: str = ""


class Release:
    def __init__(self, dossier, version=None, sec=False, journal=print, lanceur=None, depot=None):
        self.dossier = Path(dossier).resolve()
        self.version_demandee = version
        self.sec = sec
        self.journal = journal
        self.lanceur = lanceur or lancer
        self.depot = Path(depot) if depot else DEPOT_APT
        self.recette = lire_recette(self.dossier)
        self.version = ""
        self.tmp = None           # dossier temporaire (worktree + notes)
        self.worktree = None
        self.branche = None
        self.fusionne = False     # vrai dès que main ou develop a été modifié

    # -- outils ------------------------------------------------------------
    def sh(self, argv, cwd=None, verifier=True, silencieux=False):
        code, sortie = self.lanceur(argv, str(cwd or self.dossier), (lambda _l: None) if silencieux else self.journal)
        if verifier and code != 0:
            raise ErreurRelease(f"« {' '.join(argv[:3])} » a échoué (code {code}).")
        return sortie.strip()

    def git(self, *args, cwd=None, verifier=True):
        return self.sh(["git", *args], cwd=cwd, verifier=verifier, silencieux=True)

    def lourd(self, commande, cwd):
        """Commande de la recette : toujours sous nice -n 10."""
        self.sh(["nice", "-n", "10", "sh", "-c", commande], cwd=cwd)

    def sous(self, commande):
        return commande.replace("{version}", self.version)

    # -- plan ----------------------------------------------------------------
    def etapes(self):
        r = self.recette
        e = [("verifier", "Vérifier l'arbre, la branche develop et origin"),
             ("version", "Choisir et valider la version"),
             ("worktree", "Créer le worktree détaché et la branche release/{v}"),
             ("changelog", "Changer la version et publier le CHANGELOG" + (" (" + r.version + ")" if r.version else ""))]
        if r.tests:
            e.append(("tests", f"Tests : {r.tests}"))
        if r.construire:
            e.append(("construire", f"Construction : {r.construire}"))
        e += [("main", "Fusionner release/{v} dans main et poser le tag annoté v{v}"),
              ("develop", "Fusionner release/{v} dans develop"),
              ("pousser", "Pousser main, develop puis le tag, et vérifier le tag distant"),
              ("gh", "gh release create v{v}" + (f" avec {', '.join(r.fichiers)}" if r.fichiers else " (sans fichier)"))]
        if r.apt:
            e.append(("apt", f"Dépôt APT : depot.py synchroniser {r.nom}"))
        if r.deployer:
            e.append(("deployer", f"Déployer : {r.deployer}"))
        e.append(("nettoyer", "Retirer le worktree temporaire"))
        return e

    # -- exécution -------------------------------------------------------------
    def executer(self):
        res = Resultat()
        courante = "?"
        self.journal(f"Release de {self.recette.nom} ({self.dossier})"
                     + ("  [à blanc : rien ne sera modifié]" if self.sec else ""))
        if not (self.dossier / ".git").exists():
            res.erreur = f"{self.dossier} n'est pas un dépôt git."
            self.journal("ERREUR : " + res.erreur)
            return res
        try:
            self.version = self._version_prevue()
            res.version = self.version
            if self.sec:
                self._plan(res)
                res.ok = True
                return res
            for ident, titre in self.etapes():
                courante = ident
                if ident == "version":
                    self._valider_version()
                self.journal(f"== {titre.replace('{v}', self.version)}")
                getattr(self, "_" + ident)()
                res.etapes.append((ident, "ok"))
            res.ok = True
            self.journal(f"Release {self.version} terminée.")
        except ErreurRelease as e:
            res.erreur = str(e)
            res.etapes.append((courante, "echec"))
            self.journal(f"ERREUR : {e}")
            self._apres_echec()
        finally:
            self._nettoyer_tmp()
        return res

    def _version_prevue(self):
        if self.version_demandee:
            if analyser(self.version_demandee) is None:
                raise ErreurRelease(f"Version « {self.version_demandee} » invalide : attendu x.y.z.")
            return self.version_demandee
        texte = self._lire_changelog()
        return proposer_version(self._dernier_tag(), texte)

    def _lire_changelog(self, base=None):
        f = Path(base or self.dossier) / "CHANGELOG.md"
        try:
            return f.read_text(encoding="utf-8")
        except OSError:
            raise ErreurRelease("CHANGELOG.md introuvable : une release a besoin d'une section « Non publié ».")

    def _dernier_tag(self):
        sortie = self.git("tag", "--list", "v[0-9]*", "--sort=-v:refname", verifier=False)
        return sortie.splitlines()[0] if sortie else ""

    def _plan(self, res):
        self.journal(f"Version : {self.version} (dernier tag : {self._dernier_tag() or 'aucun'})")
        for ident, titre in self.etapes():
            self.journal(f"- {titre.replace('{v}', self.version)}")
            res.etapes.append((ident, "plan"))
        for avert in self._avertissements():
            self.journal("Attention : " + avert)

    def _avertissements(self):
        """Contrôles locaux et sans réseau, pour le mode à blanc."""
        a = []
        if self.git("status", "--porcelain", verifier=False):
            a.append("l'arbre n'est pas propre.")
        branche = self.git("branch", "--show-current", verifier=False)
        if branche != "develop":
            a.append(f"on est sur « {branche or 'HEAD détaché'} », pas sur develop.")
        try:
            if not section_non_vide(self._lire_changelog()):
                a.append("la section « Non publié » du CHANGELOG est vide.")
        except ErreurRelease as e:
            a.append(str(e))
        return a

    # -- étapes ------------------------------------------------------------------
    def _verifier(self):
        if self.git("status", "--porcelain"):
            raise ErreurRelease("L'arbre de travail n'est pas propre : valide ou range les changements d'abord.")
        branche = self.git("branch", "--show-current")
        if branche != "develop":
            raise ErreurRelease(f"Il faut être sur develop (actuellement : {branche or 'HEAD détaché'}).")
        if not self.git("remote", "get-url", "origin", verifier=False):
            raise ErreurRelease("Pas de dépôt « origin » : crée-le (gh repo create) puis pousse.")
        self.sh(["git", "fetch", "origin", "--tags", "--prune"], silencieux=True)
        local = self.git("rev-parse", "develop")
        distant = self.git("rev-parse", "--verify", "-q", "origin/develop", verifier=False)
        if not distant:
            raise ErreurRelease("origin/develop n'existe pas : pousse develop d'abord.")
        if local != distant:
            if self._est_ancetre(distant, local):
                raise ErreurRelease("develop a des commits non poussés : fais `git push origin develop`.")
            raise ErreurRelease("develop n'est pas à jour avec origin/develop : fais `git pull`.")
        if not self.git("rev-parse", "--verify", "-q", "origin/main", verifier=False):
            raise ErreurRelease("origin/main n'existe pas : le git flow attend une branche main.")
        main_loc = self.git("rev-parse", "--verify", "-q", "main", verifier=False)
        if main_loc and main_loc != self.git("rev-parse", "origin/main"):
            raise ErreurRelease("main local diffère de origin/main : mets-le d'accord d'abord.")
        if not section_non_vide(self._lire_changelog()):
            raise ErreurRelease("La section « Non publié » du CHANGELOG est vide : rien à publier.")
        self.journal("Arbre propre, develop à jour avec origin.")

    def _est_ancetre(self, a, b):
        code, _ = self.lanceur(["git", "merge-base", "--is-ancestor", a, b], str(self.dossier), lambda _l: None)
        return code == 0

    def _valider_version(self):
        v = self.version
        nouveau, ancien = analyser(v), analyser(self._dernier_tag().lstrip("v"))
        if ancien is not None and nouveau <= ancien:
            raise ErreurRelease(f"La version {v} n'est pas supérieure au dernier tag ({self._dernier_tag()}).")
        if self.git("tag", "--list", f"v{v}", verifier=False):
            raise ErreurRelease(f"Le tag v{v} existe déjà.")
        if self.git("ls-remote", "--tags", "origin", f"refs/tags/v{v}", verifier=False):
            raise ErreurRelease(f"Le tag v{v} existe déjà sur origin.")

    def _version(self):
        self.journal(f"Version retenue : {self.version}")

    def _worktree(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ccs-release-"))
        self.worktree = self.tmp / "arbre"
        self.branche = f"release/{self.version}"
        if self.git("rev-parse", "--verify", "-q", self.branche, verifier=False):
            raise ErreurRelease(f"La branche {self.branche} existe déjà : finis-la ou supprime-la toi-même.")
        sha = self.git("rev-parse", "develop")
        if not sha:
            raise ErreurRelease("SHA de develop introuvable.")
        self.sh(["git", "worktree", "add", "--detach", str(self.worktree), sha], silencieux=True)
        self.git("checkout", "-b", self.branche, cwd=self.worktree)

    def _changelog(self):
        """Change la version (commande de la recette) puis publie le CHANGELOG, dans le worktree."""
        w = self.worktree
        if self.recette.version:
            self.sh(["sh", "-c", self.sous(self.recette.version)], cwd=w)
        texte = self._lire_changelog(w)
        if not section_version(texte, self.version):
            (w / "CHANGELOG.md").write_text(
                publier_changelog(texte, self.version, dt.date.today().isoformat()), encoding="utf-8")
        if not section_version(self._lire_changelog(w), self.version):
            raise ErreurRelease(f"CHANGELOG.md : la section [{self.version}] n'a pas pu être créée.")
        self.git("add", "-A", cwd=w)
        self.git("commit", "-q", "-m", f"Version {self.version}", cwd=w)

    def _construire(self):
        self.lourd(self.sous(self.recette.construire), self.worktree)

    def _tests(self):
        self.lourd(self.sous(self.recette.tests), self.worktree)

    def _main(self):
        w = self.worktree
        if self.git("rev-parse", "--verify", "-q", "main", verifier=False):
            self.git("checkout", "main", cwd=w)
        else:
            self.git("checkout", "-b", "main", "origin/main", cwd=w)
        self.fusionne = True
        self.git("merge", "--no-ff", self.branche, "-m", f"Fusion de la release {self.version}", cwd=w)
        self.git("tag", "-a", f"v{self.version}", "-m", f"{self.recette.nom} {self.version}", cwd=w)

    def _develop(self):
        # develop est l'arbre du dépôt principal (vérifié propre et à jour) : la fusion est sans conflit.
        self.git("merge", "--no-ff", self.branche, "-m", f"Fusion de la release {self.version}")

    def _pousser(self):
        for branche in ("main", "develop"):
            sha = self.git("rev-parse", "--verify", branche)
            if not sha:                        # un refspec vide a déjà supprimé develop une fois
                raise ErreurRelease(f"SHA de {branche} vide : push annulé.")
            self.sh(["git", "push", "origin", branche])
        tag = f"v{self.version}"
        if not self.git("rev-parse", "--verify", "-q", f"refs/tags/{tag}", verifier=False):
            raise ErreurRelease(f"Le tag {tag} n'existe pas en local : push annulé.")
        self.sh(["git", "push", "origin", f"refs/tags/{tag}"])
        if not self.git("ls-remote", "--tags", "origin", f"refs/tags/{tag}", verifier=False):
            raise ErreurRelease(f"Le tag {tag} n'est pas arrivé sur origin : pas de gh release.")
        self.journal(f"Tag {tag} présent sur origin.")
        self.git("branch", "-d", self.branche, verifier=False)

    def _gh(self):
        notes = section_version(self._lire_changelog(self.worktree), self.version)
        if not notes.strip():
            notes = f"{self.recette.nom} {self.version}"
        fichier_notes = self.tmp / "notes.md"
        fichier_notes.write_text(notes + "\n", encoding="utf-8")
        joints = []
        for motif in self.recette.fichiers:
            trouves = sorted(glob.glob(str(self.worktree / motif)))
            if not trouves:
                raise ErreurRelease(f"Aucun fichier ne correspond à « {motif} » : release GitHub non créée "
                                    f"(le tag v{self.version} est déjà poussé).")
            joints += trouves
        self.sh(["gh", "release", "create", f"v{self.version}", "-t", f"{self.recette.nom} {self.version}",
                 "-F", str(fichier_notes), *joints])

    def _apt(self):
        self.sh([sys.executable, str(self.depot), "synchroniser", self.recette.nom])

    def _deployer(self):
        self.sh(["sh", "-c", self.sous(self.recette.deployer)])

    def _nettoyer(self):
        self._nettoyer_tmp()

    def _nettoyer_tmp(self):
        if self.worktree and self.worktree.exists():
            self.git("worktree", "remove", "--force", str(self.worktree), verifier=False)
        if self.tmp and self.tmp.exists():
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.worktree = None
        self.git("worktree", "prune", verifier=False)

    def _apres_echec(self):
        """Ne détruit que ce que cette exécution a créé et qui n'est pas encore fusionné."""
        if self.fusionne:
            self.journal("Des fusions locales ont déjà eu lieu : rien n'est défait. Vérifie `git log` et "
                         "pousse à la main (git push origin main develop v" + self.version + ") ou "
                         "annule toi-même.")
            return
        self._nettoyer_tmp()
        if self.branche and self.git("rev-parse", "--verify", "-q", self.branche, verifier=False):
            self.git("branch", "-D", self.branche, verifier=False)
            self.journal(f"Branche temporaire {self.branche} retirée (jamais poussée).")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def command(argv, lanceur=None, depot=None, out=print):
    import argparse
    p = argparse.ArgumentParser(prog="ccs release", description="Release en un clic (git flow, CHANGELOG, "
                                "tests, paquets, gh release, APT, déploiement).")
    p.add_argument("dossier", nargs="?", default=".", help="dossier du projet (défaut : courant)")
    p.add_argument("--version", help="numéro x.y.z (défaut : proposé d'après le CHANGELOG)")
    p.add_argument("--sec", action="store_true", help="à blanc : affiche le plan, ne fait rien")
    p.add_argument("--etat", help=argparse.SUPPRESS)      # fichier JSON d'état (lancé par la page Projets)
    a = p.parse_args(argv)
    try:
        r = Release(a.dossier, a.version, a.sec, out, lanceur, depot)
    except ErreurRelease as e:
        out(f"ERREUR : {e}")
        return 1
    _etat(a.etat, {"etat": "en cours", "pid": os.getpid(), "dossier": str(r.dossier)})
    res = r.executer()
    _etat(a.etat, {"etat": "fini" if res.ok else "echec", "pid": os.getpid(), "dossier": str(r.dossier),
                   "version": res.version, "erreur": res.erreur})
    return 0 if res.ok else 1


def _etat(fichier, donnees):
    if not fichier:
        return
    import json
    try:
        tmp = fichier + ".tmp"
        Path(tmp).write_text(json.dumps(donnees), encoding="utf-8")
        os.replace(tmp, fichier)
    except OSError:
        pass
