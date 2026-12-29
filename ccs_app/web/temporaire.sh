#!/bin/sh
# Accès temporaire au réseau maillé de CCS (page Réseau → Temporaire).
#
#   curl -fsSL https://ccs.mawena.cloud/temporaire.sh | sudo sh -s -- <clé> <nom>
#
# Rien n'est installé : le client tourne depuis un dossier temporaire, avec une identité gardée en
# mémoire. Tout disparaît quand la page se ferme, avec Ctrl+C, ou à l'extinction de la machine.
# Sans root, la machine est joignable par les autres mais ne peut pas les joindre.
set -eu
umask 077

SERVEUR="https://network.mawena.cloud"
PAQUETS="https://pkgs.tailscale.com/stable"
DOSSIER=""
DEMON=""

dire() { printf '%s\n' "$*"; }
echec() { printf 'Erreur : %s\n' "$*" >&2; exit 1; }

lire() {    # adresse → sortie standard
    if command -v curl >/dev/null 2>&1; then curl -fsSL --proto '=https' "$1"
    elif command -v wget >/dev/null 2>&1; then wget -qO- "$1"
    else echec "curl ou wget est nécessaire."; fi
}

client() { "$DOSSIER/tailscale" --socket="$DOSSIER/prise" "$@"; }

etat() { client status --json --peers=false 2>/dev/null | sed -n 's/.*"BackendState": *"\([A-Za-z]*\)".*/\1/p' | head -n 1; }

ranger() {
    trap - EXIT INT TERM HUP
    if [ -n "$DEMON" ] && kill -0 "$DEMON" 2>/dev/null; then
        # la sortie du réseau ne doit jamais bloquer le ménage
        client logout >/dev/null 2>&1 & sortie=$!
        i=0
        while kill -0 "$sortie" 2>/dev/null && [ "$i" -lt 5 ]; do sleep 1; i=$((i + 1)); done
        kill "$sortie" 2>/dev/null || :
        kill "$DEMON" 2>/dev/null || :
        i=0
        while kill -0 "$DEMON" 2>/dev/null && [ "$i" -lt 10 ]; do sleep 1; i=$((i + 1)); done
        kill -9 "$DEMON" 2>/dev/null || :
    fi
    [ -z "$DOSSIER" ] || rm -rf "$DOSSIER"
}

principal() {
    [ "$#" -eq 2 ] || echec "copie la commande entière depuis la page de CCS."
    cle=$1 nom=$2
    case $nom in ''|-*|*[!a-z0-9-]*) echec "nom de machine invalide." ;; esac
    [ "$(uname -s)" = Linux ] || echec "cette commande ne marche que sous Linux."
    case $(uname -m) in
        x86_64|amd64) arch=amd64 ;;
        aarch64|arm64) arch=arm64 ;;
        armv6l|armv7l) arch=arm ;;
        i386|i686) arch=386 ;;
        riscv64) arch=riscv64 ;;
        *) echec "processeur non pris en charge : $(uname -m)." ;;
    esac

    tun="--tun=userspace-networking"
    if [ "$(id -u)" -eq 0 ] && [ -z "${CCS_SANS_TUN:-}" ]; then
        [ ! -e /sys/class/net/tailscale0 ] || echec "Tailscale tourne déjà sur cette machine : je n'y touche pas."
        [ -e /dev/net/tun ] || modprobe tun 2>/dev/null || :
        if [ -e /dev/net/tun ]; then tun="--tun=tailscale0"; fi
    fi

    trap ranger EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP
    DOSSIER=$(mktemp -d "${TMPDIR:-/tmp}/ccs-temporaire.XXXXXX")

    dire "Téléchargement du client…"
    archive=$(lire "$PAQUETS/?mode=json" | sed -n "s/.*\"$arch\": *\"\(tailscale_[0-9.]*_$arch\.tgz\)\".*/\1/p" | head -n 1)
    [ -n "$archive" ] || echec "version du client introuvable."
    lire "$PAQUETS/$archive" > "$DOSSIER/client.tgz"
    attendu=$(lire "$PAQUETS/$archive.sha256" | cut -c1-64)
    obtenu=$(sha256sum "$DOSSIER/client.tgz" | cut -c1-64)
    [ "$attendu" = "$obtenu" ] || echec "téléchargement abîmé, relance la commande."
    tar -xzf "$DOSSIER/client.tgz" -C "$DOSSIER" --strip-components=1 --no-same-owner
    rm -f "$DOSSIER/client.tgz"
    "$DOSSIER/tailscale" version >/dev/null 2>&1 \
        || echec "le dossier temporaire interdit les programmes : relance avec TMPDIR=/var/tmp."

    "$DOSSIER/tailscaled" --state=mem: --statedir="$DOSSIER/donnees" --socket="$DOSSIER/prise" --port=0 \
        --no-logs-no-support "$tun" >"$DOSSIER/journal" 2>&1 &
    DEMON=$!
    i=0
    while [ ! -S "$DOSSIER/prise" ]; do
        kill -0 "$DEMON" 2>/dev/null || { tail -n 5 "$DOSSIER/journal" >&2; echec "le client ne démarre pas."; }
        i=$((i + 1)); [ "$i" -lt 20 ] || echec "le client ne répond pas."
        sleep 1
    done

    printf '%s' "$cle" > "$DOSSIER/cle"
    client up --login-server="$SERVEUR" --auth-key="file:$DOSSIER/cle" --hostname="$nom" \
        --accept-dns=false --timeout=60s || echec "connexion refusée : crée une nouvelle commande dans la page."
    rm -f "$DOSSIER/cle"

    dire ""
    dire "Connectée : $nom, $(client ip -4)"
    [ "$tun" = "--tun=tailscale0" ] || dire "Sans root : les autres machines la joignent, mais elle ne les joint pas."
    dire "Garde ce terminal et la page de CCS ouverts. Ctrl+C pour quitter le réseau."

    # Retirée par la page : le client perd son inscription. Deux lectures de suite, par prudence.
    absent=0
    while [ "$absent" -lt 2 ]; do
        sleep 3
        kill -0 "$DEMON" 2>/dev/null || break
        case $(etat) in NeedsLogin|NoState|Stopped) absent=$((absent + 1)) ;; *) absent=0 ;; esac
    done
    dire "Accès terminé : la machine a quitté le réseau, rien n'est resté installé."
}

principal "$@"
