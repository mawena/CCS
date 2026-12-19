#!/usr/bin/env python3
"""Change le numéro de version de CCS partout d'un seul geste (`make version V=x.y.z`).

Fichiers mis à jour :
- `ccs_app/__init__.py` (`__version__`) ;
- `windows-app/package.json` (`"version"`) ;
- `android-app/app/build.gradle.kts` (`versionName`, et `versionCode` + 1) ;
- `ios-app/project.yml` (`MARKETING_VERSION`, et `CURRENT_PROJECT_VERSION` + 1) ;
- `debian/changelog` (nouvelle entrée, date croissante pour lintian) ;
- `CHANGELOG.md` : la section « Non publié » devient `## [x.y.z] - date`, une section
  « Non publié » vide reste au-dessus.

Usage : `scripts/version.py 2.23.0 [-m "résumé pour debian/changelog"] [--date AAAA-MM-JJ]
[--sec]`. `--sec` affiche ce qui changerait sans rien écrire. Sans `-m`, le résumé est la
première ligne de la section « Non publié » du CHANGELOG.
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


class ErreurVersion(Exception):
    pass


def _remplacer(texte: str, motif: str, remplacement, nom: str) -> str:
    nouveau, n = re.subn(motif, remplacement, texte, count=1, flags=re.M)
    if n != 1:
        raise ErreurVersion(f"{nom} : motif introuvable ({motif})")
    return nouveau


def actuelle(racine: Path = RACINE) -> str:
    m = re.search(r'__version__ = "([^"]+)"', (racine / "ccs_app/__init__.py").read_text())
    if not m:
        raise ErreurVersion("ccs_app/__init__.py : __version__ introuvable")
    return m.group(1)


def _cle(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def resume_non_publie(changelog: str) -> str:
    """Première puce de la section « Non publié », sans marqueurs markdown."""
    m = re.search(r"^## \[Non publié\]\n(.*?)(?=^## \[)", changelog, flags=re.M | re.S)
    if not m:
        return ""
    for ligne in m.group(1).splitlines():
        if ligne.startswith("- "):
            texte = re.sub(r"[`*]", "", ligne[2:]).strip()
            return texte if len(texte) <= 100 else texte[:99].rstrip() + "…"
    return ""


def _date_debian(changelog: str, jour: dt.date) -> str:
    """Date RFC 2822 du jour, strictement après la dernière entrée (lintian)."""
    m = re.search(r"^ -- .*?  (.+)$", changelog, flags=re.M)
    quand = dt.datetime(jour.year, jour.month, jour.day, 9, tzinfo=dt.timezone.utc)
    if m:
        derniere = email.utils.parsedate_to_datetime(m.group(1))
        if quand <= derniere:
            quand = derniere + dt.timedelta(hours=1)
    return email.utils.format_datetime(quand)


def calculer(nouvelle: str, racine: Path = RACINE, message: str | None = None,
             jour: dt.date | None = None) -> dict[Path, str]:
    """Renvoie {fichier: nouveau contenu} sans rien écrire."""
    if not SEMVER.match(nouvelle):
        raise ErreurVersion(f"version invalide : {nouvelle} (attendu x.y.z)")
    ancienne = actuelle(racine)
    if _cle(nouvelle) <= _cle(ancienne):
        raise ErreurVersion(f"{nouvelle} n'est pas après la version actuelle {ancienne}")
    jour = jour or dt.date.today()
    lire = lambda rel: (racine / rel).read_text(encoding="utf-8")  # noqa: E731
    out: dict[Path, str] = {}

    out[racine / "ccs_app/__init__.py"] = _remplacer(
        lire("ccs_app/__init__.py"), r'__version__ = "[^"]+"', f'__version__ = "{nouvelle}"',
        "ccs_app/__init__.py")
    out[racine / "windows-app/package.json"] = _remplacer(
        lire("windows-app/package.json"), r'^(\s*)"version": "[^"]+"', rf'\g<1>"version": "{nouvelle}"',
        "windows-app/package.json")

    gradle = lire("android-app/app/build.gradle.kts")
    gradle = _remplacer(gradle, r"versionCode = (\d+)",
                        lambda m: f"versionCode = {int(m.group(1)) + 1}", "build.gradle.kts")
    out[racine / "android-app/app/build.gradle.kts"] = _remplacer(
        gradle, r'versionName = "[^"]+"', f'versionName = "{nouvelle}"', "build.gradle.kts")

    ios = lire("ios-app/project.yml")
    ios = _remplacer(ios, r'MARKETING_VERSION: "[^"]+"', f'MARKETING_VERSION: "{nouvelle}"', "project.yml")
    out[racine / "ios-app/project.yml"] = _remplacer(
        ios, r'CURRENT_PROJECT_VERSION: "(\d+)"',
        lambda m: f'CURRENT_PROJECT_VERSION: "{int(m.group(1)) + 1}"', "project.yml")

    changelog = lire("CHANGELOG.md")
    if f"## [{nouvelle}]" in changelog:
        raise ErreurVersion(f"CHANGELOG.md : la section {nouvelle} existe déjà")
    resume = message or resume_non_publie(changelog)
    if not resume:
        raise ErreurVersion("CHANGELOG.md : section « Non publié » vide (ou passe -m)")
    out[racine / "CHANGELOG.md"] = _remplacer(
        changelog, r"^## \[Non publié\]\n",
        f"## [Non publié]\n\n## [{nouvelle}] - {jour.isoformat()}\n", "CHANGELOG.md")

    deb = lire("debian/changelog")
    auteur = re.search(r"^ -- (.*?)  ", deb, flags=re.M)
    signature = auteur.group(1) if auteur else "Charles GAMLIGO"
    entree = (f"ccs ({nouvelle}) noble; urgency=medium\n\n  * {resume}\n\n"
              f" -- {signature}  {_date_debian(deb, jour)}\n\n")
    out[racine / "debian/changelog"] = entree + deb
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("version")
    p.add_argument("-m", "--message", help="résumé pour debian/changelog")
    p.add_argument("--date", type=dt.date.fromisoformat)
    p.add_argument("--sec", action="store_true", help="montrer sans écrire")
    a = p.parse_args(argv)
    try:
        ancienne = actuelle()
        fichiers = calculer(a.version, message=a.message, jour=a.date)
    except ErreurVersion as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1
    for chemin, contenu in fichiers.items():
        if not a.sec:
            chemin.write_text(contenu, encoding="utf-8")
        print(("(à blanc) " if a.sec else "") + str(chemin.relative_to(RACINE)))
    print(f"Version {ancienne} → {a.version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
