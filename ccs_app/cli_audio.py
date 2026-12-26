"""Commande `ccs audio` : son partagé sur le réseau maillé (extrait de cli.py)."""

import re
import sys


def cmd_audio(args):
    """Son partagé sur le réseau maillé : appareils, envois, agent de cette machine."""
    from . import audio, network
    action = args.action or "lister"
    try:
        if action in ("agent", "recevoir"):
            if action == "recevoir":
                if audio.load_config()["active"]:
                    print("Le son partagé est déjà actif (service ccs-audio) : cette machine reçoit "
                          "déjà. `ccs audio disable` d'abord pour essayer au premier plan.",
                          file=sys.stderr)
                    return 1
                print("Cette machine est annoncée et joue ce qu'on lui envoie (Ctrl+C pour arrêter).")
            audio.run_agent(service=action == "agent")
            return 0
        if action in ("activer", "desactiver"):
            cfg = audio.load_config()
            cfg["active"] = action == "activer"
            if getattr(args, "nom", None):
                cfg["label"] = args.nom
            audio.save_config(cfg)
            if cfg["active"]:
                missing = audio.missing_tools()
                if missing:
                    print("Manque : " + ", ".join(missing) + " (sudo apt install gstreamer1.0-tools "
                          "gstreamer1.0-plugins-good gstreamer1.0-pulseaudio pulseaudio-utils)",
                          file=sys.stderr)
                    return 1
            ok, err = audio.apply_service(cfg["active"])
            print(("Son partagé activé : cette machine est annoncée, les autres appareils "
                   "apparaissent dans ses sorties son." if cfg["active"] else "Son partagé désactivé."
                   + (" Les lecteurs de ce PC restent pilotables (`ccs network control off` pour les couper)."
                      if audio.players_wanted() else ""))
                  if ok else f"Service {audio.SERVICE} : {err}")
            return 0 if ok else 1
        if action == "etat":
            print("\n".join(audio.check()))
            return 0
        if action in ("lecteurs", "piloter") and not getattr(args, "appareil", None):
            return _audio_local_players(audio, args, action)
        try:
            me = audio.identity(network.status())[0]
        except (audio.AudioError, network.NetworkError):
            me = None
        if action in ("lecteurs", "piloter"):
            return _audio_remote_players(audio, args, action, me)
        if action == "lister":
            print("\n".join(audio.describe(audio.call("audio.list"), me)))
        elif action == "envoyer":
            devices = audio.call("audio.list").get("devices") or []
            src = audio.resolve(devices, args.source, me)
            dst = audio.resolve(devices, args.sortie, me)
            r = audio.call("audio.send", source=src, target=dst)
            print(f"Flux {r['stream']} : {src} → {dst} ({r['ip']}:{r['port']}).")
        elif action == "arreter":
            what = args.quoi
            if what and re.fullmatch(r"a\d+", what):
                r = audio.call("audio.stop", stream=what)
            else:
                devices = audio.call("audio.list").get("devices") or []
                target = audio.resolve(devices, what, me) if what else me
                if not target:
                    print("Précise l'appareil ou le flux à arrêter.", file=sys.stderr)
                    return 1
                r = audio.call("audio.stop", device=target)
            print("Arrêté : " + (", ".join(r.get("stopped") or []) or "aucun flux en cours") + ".")
        return 0
    except audio.AudioError as e:
        print(e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def _audio_local_players(audio, args, action):
    """`ccs audio players|control` sur cette machine : D-Bus direct, sans le pont."""
    mpris = audio.Mpris()
    players = mpris.players()
    if action == "lecteurs":
        print("\n".join(audio.describe_players(players)))
        return 0
    who, command, value = audio.parse_control(args.mots)
    for p in audio.pick_players(players, who):
        mpris.control(p["id"], command, value, p)
        print(f"{p['name']} : {command}" + (f" {value}" if value is not None else "") + ".")
    return 0


def _audio_remote_players(audio, args, action, me):
    """Les mêmes commandes sur un appareil du réseau maillé, par le pont (`audio.players`,
    `audio.control`) : son agent `ccs audio` exécute."""
    every = args.appareil.strip().lower() in audio.ALL_PLAYERS
    devices = audio.call("audio.list").get("devices") or []
    device = None if every else audio.resolve(devices, args.appareil, me)
    if action == "lecteurs":
        known = audio.call("audio.players", **({"device": device} if device else {})).get("devices") or []
        if not known:
            print("Aucun appareil ne rapporte de lecteurs (agent `ccs audio` lancé sur la machine ?).")
        for d in known:
            print(f"{d['label']} ({d['device']}) :")
            print("\n".join("  " + line for line in audio.describe_players(d.get("players") or [])))
        return 0
    if device is None:
        print("Précise un seul appareil pour piloter ses lecteurs.", file=sys.stderr)
        return 1
    info = next(d for d in devices if d["device"] == device)
    if info.get("players") is None:
        raise audio.AudioError(f"{info['label']} ne rapporte pas de lecteurs (agent Linux à jour ?).")
    who, command, value = audio.parse_control(args.mots)
    for p in audio.pick_players(info["players"], who):
        params = {"device": device, "player": p["id"], "command": command}
        if value is not None:
            params["value"] = value
        audio.call("audio.control", **params)
        print(f"{info['label']}, {p['name']} : {command}" + (f" {value}" if value is not None else "") + ".")
    return 0
