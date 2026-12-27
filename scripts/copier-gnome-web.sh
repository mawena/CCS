#!/bin/bash
# Copie l'interface de GNOME-WEB (projet voisin) dans CCS : l'onglet Réseau → Bureaux la sert
# lui-même et ne relaie vers les machines que les données (docs/architecture.md, « Bureaux »).
set -euo pipefail
source="${1:-$HOME/Work/GNOME-WEB}"
but="$(cd "$(dirname "$0")/.." && pwd)/ccs_app/web/vendor/bureau"
[ -f "$source/web/bureau.js" ] || { echo "GNOME-WEB introuvable : $source" >&2; exit 1; }
rm -rf "$but"
mkdir -p "$but"
cp "$source"/web/{a-propos.html,connexion.html,connexion.js,bureau.html,bureau.js,son.js,style.css,favicon.svg,favicon.ico,apple-touch-icon.png,manifest.webmanifest} "$but/"
sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$source/src/gnome_web/__init__.py" > "$but/VERSION"
echo "Interface de GNOME-WEB $(cat "$but/VERSION") copiée."
