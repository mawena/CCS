"""Entretien depuis l'accueil : santé de la machine par Vigie et sauvegardes de CCS.

Vigie (projet de Charles, binaire `vigie`) : `vigie etat --json` renvoie la liste des sondes
({cle, categorie, nom, niveau ok|attention|critique, valeur, detail}). Le résultat est gardé
une minute ; sans Vigie installé, `vigie()` le dit au lieu d'échouer.

Sauvegardes : celles de `backup` (comptes et réglages, chiffrées par gpg), rangées dans
`~/.local/share/ccs/sauvegardes` (700, fichiers en 600). La phrase de passe vient de
l'interface et passe à gpg par un tube ; elle n'est jamais écrite ni journalisée.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import backup

VIGIE_TTL = 60
NIVEAUX = ("critique", "attention", "ok")
NOM_RE = re.compile(r"^ccs-sauvegarde-[0-9A-Za-z_.-]+\.gpg$")
PHRASE_MIN = 8
GARDER = 20  # sauvegardes gardées dans le dossier, les plus anciennes partent

_cache: dict = {}


class EntretienError(Exception):
    pass


# --------------------------------------------------------------------------
# Vigie
# --------------------------------------------------------------------------

def _vigie_bin():
    return shutil.which("vigie") or next(
        (str(p) for p in (Path.home() / ".local/bin/vigie", Path("/usr/bin/vigie")) if p.is_file()), None)


def vigie(refresh: bool = False, run=subprocess.run) -> dict:
    """État des sondes de Vigie : {installe, at, niveau, compte, sondes} ; problèmes d'abord."""
    hit = _cache.get("vigie")
    if hit and not refresh and time.monotonic() - hit[0] < VIGIE_TTL:
        return hit[1]
    binaire = _vigie_bin()
    if not binaire:
        out = {"installe": False, "at": time.time(), "sondes": [], "compte": {}, "niveau": ""}
    else:
        try:
            r = run([binaire, "etat", "--json"], capture_output=True, text=True, timeout=30)
            sondes = json.loads(r.stdout or "[]")
            if not isinstance(sondes, list):
                raise ValueError("réponse inattendue")
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            return {"installe": True, "erreur": f"Vigie n'a pas répondu : {e}", "at": time.time(),
                    "sondes": [], "compte": {}, "niveau": ""}
        propres = []
        for s in sondes:
            if not isinstance(s, dict):
                continue
            niveau = s.get("niveau") if s.get("niveau") in NIVEAUX else "attention"
            propres.append({k: str(s.get(k) or "") for k in ("cle", "categorie", "nom", "valeur", "detail")}
                           | {"niveau": niveau})
        propres.sort(key=lambda s: NIVEAUX.index(s["niveau"]))
        compte = {n: sum(1 for s in propres if s["niveau"] == n) for n in NIVEAUX}
        niveau = next((n for n in NIVEAUX if compte[n]), "ok")
        out = {"installe": True, "at": time.time(), "sondes": propres, "compte": compte, "niveau": niveau}
    _cache["vigie"] = (time.monotonic(), out)
    return out


# --------------------------------------------------------------------------
# Sauvegardes
# --------------------------------------------------------------------------

def dossier() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    d = base / "ccs" / "sauvegardes"
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def lister() -> dict:
    d = dossier()
    items = []
    for p in sorted(d.glob("ccs-sauvegarde-*.gpg"), key=lambda p: (p.stat().st_mtime, p.name), reverse=True):
        st = p.stat()
        items.append({"nom": p.name, "taille": st.st_size, "at": st.st_mtime})
    return {"dossier": str(d), "sauvegardes": items}


def _phrase(phrase) -> str:
    if not isinstance(phrase, str) or len(phrase) < PHRASE_MIN:
        raise EntretienError(f"Phrase de passe : {PHRASE_MIN} caractères au moins.")
    return phrase


def _chemin(nom) -> Path:
    if not isinstance(nom, str) or not NOM_RE.match(nom):
        raise EntretienError("Nom de sauvegarde invalide.")
    p = dossier() / nom
    if not p.is_file():
        raise EntretienError(f"« {nom} » est introuvable.")
    return p


def sauvegarder(phrase, now=None) -> dict:
    """Crée une sauvegarde datée (heure comprise) ; garde les GARDER plus récentes."""
    phrase = _phrase(phrase)
    d = dossier()
    nom = time.strftime("ccs-sauvegarde-%Y-%m-%d-%H%M%S", time.localtime(now)) + backup.SUFFIX
    try:
        contenu = backup.create(d / nom, now=now, passphrase=phrase)
    except backup.BackupError as e:
        raise EntretienError(str(e)) from None
    anciennes = sorted(d.glob("ccs-sauvegarde-*.gpg"), key=lambda p: (p.stat().st_mtime, p.name), reverse=True)[GARDER:]
    for p in anciennes:
        p.unlink(missing_ok=True)
    return {"nom": nom, "profils": contenu.profiles, "fichiers": contenu.files, **lister()}


def restaurer(nom, phrase, confirmer: bool = False) -> dict:
    """Déchiffre `nom`. Sans `confirmer` : dit ce qui serait écrasé, sans rien écrire.
    Avec : restaure les comptes et réglages (pas les raccourcis du bureau)."""
    chemin = _chemin(nom)
    phrase = _phrase(phrase)
    try:
        b = backup.open_backup(chemin, passphrase=phrase)
        c = b.contents
        if not confirmer:
            return {"fait": False, "cree": c.created, "profils": c.profiles, "fichiers": c.files,
                    "ecrase": b.conflicts()}
        r = b.restore(assume_yes=True, with_shortcuts=False)
    except backup.BackupError as e:
        raise EntretienError(str(e)) from None
    return {"fait": True, "profils": r.profiles, "fichiers": r.files, "ecrase": r.overwritten}


def supprimer(nom) -> dict:
    _chemin(nom).unlink()
    return lister()
