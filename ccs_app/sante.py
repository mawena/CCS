"""Santé du parc (`ccs sante`) : disque et RAM de cette machine, réseau maillé, machines de calcul,
Modal, outils de publication (gh, clé APT). Chaque sonde renvoie un `Check` (même type que
`ccs doctor`) ; le code de sortie est 1 au moindre problème. Les sondes sont injectables.
"""

import os
import shutil
import subprocess

from .doctor import AVERTISSEMENT, ERREUR, OK, Check

DISK_WARN, DISK_ERR = 85, 95         # % de disque plein
RAM_WARN, RAM_ERR = 15, 7            # % de RAM disponible en dessous duquel on prévient


def disk(path="/", usage=shutil.disk_usage):
    u = usage(path)
    pct = round(u.used * 100 / u.total)
    st = ERREUR if pct >= DISK_ERR else AVERTISSEMENT if pct >= DISK_WARN else OK
    return Check("Disque", st, f"{pct} % plein, {u.free // 2**30} Go libres",
                 "docker system prune ; ccs trash vider" if st != OK else None)


def ram(meminfo="/proc/meminfo"):
    try:
        kb = {}
        with open(meminfo, encoding="utf-8") as f:
            for line in f:
                k, _, v = line.partition(":")
                kb[k] = int(v.split()[0])
        free = round(kb["MemAvailable"] * 100 / kb["MemTotal"])
    except (OSError, KeyError, ValueError, IndexError):
        return Check("RAM", AVERTISSEMENT, "lecture de /proc/meminfo impossible")
    st = ERREUR if free <= RAM_ERR else AVERTISSEMENT if free <= RAM_WARN else OK
    return Check("RAM", st, f"{free} % disponible")


def mesh(peers=None):
    if peers is None:
        from . import distant
        peers = distant.mesh_peers()
    if not peers:
        return Check("Réseau maillé", ERREUR, "aucun appareil visible (tailscale arrêté ?)",
                     "tailscale up")
    return Check("Réseau maillé", OK, f"{len(set(peers.values()))} appareil(s) en ligne")


def machines(listing=None):
    """Une ligne par machine de calcul : en ligne ou non, charge par cœur."""
    if listing is None:
        from . import distant
        try:
            listing = distant.list_machines()
        except Exception as e:  # noqa: BLE001 — Ricochet et maillage injoignables
            return [Check("Machines", ERREUR, str(e))]
    out = []
    for m in listing:
        if not m.online:
            out.append(Check(f"Machine {m.name or m.id}", AVERTISSEMENT, "hors ligne"))
        elif m.score > 1.5:
            out.append(Check(f"Machine {m.name or m.id}", AVERTISSEMENT,
                             f"très chargée ({m.load:.1f} sur {m.cores} cœurs)"))
        else:
            out.append(Check(f"Machine {m.name or m.id}", OK, f"en ligne, charge {m.load:.1f}"))
    return out or [Check("Machines", AVERTISSEMENT, "aucune machine connue")]


def modal(which=shutil.which, home=None):
    if not which("modal"):
        return Check("Modal", AVERTISSEMENT, "commande modal absente", "pip install modal")
    cfg = os.path.join(home or os.path.expanduser("~"), ".modal.toml")
    if not os.path.exists(cfg):
        return Check("Modal", ERREUR, "aucun profil (~/.modal.toml)", "modal setup")
    return Check("Modal", OK, "profil présent")


def tools(which=shutil.which, run=subprocess.run):
    out = []
    if not which("gh"):
        return [Check("GitHub (gh)", ERREUR, "gh absent", "sudo apt install gh")]
    try:
        r = run(["gh", "auth", "status"], capture_output=True, text=True, timeout=15)
        ok = r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    out.append(Check("GitHub (gh)", OK if ok else ERREUR, "connecté" if ok else "non connecté",
                     None if ok else "gh auth login"))
    return out


def run_all():
    checks = [disk(), ram(), mesh()] + machines() + [modal()] + tools()
    return checks


def format_text(checks):
    mark = {OK: "✔", AVERTISSEMENT: "▲", ERREUR: "✖"}
    lines = []
    for c in checks:
        lines.append(f"{mark[c.statut]} {c.nom} : {c.detail}")
        if c.commande:
            lines.append(f"    → {c.commande}")
    bad = sum(c.statut != OK for c in checks)
    lines.append("")
    lines.append("Tout va bien." if not bad else f"{bad} point(s) à regarder.")
    return "\n".join(lines)


def command(args, checks=None, out=None):
    out = out or print
    if args:
        out("usage : ccs sante")
        return 2
    checks = run_all() if checks is None else checks
    out(format_text(checks))
    return 1 if any(c.statut != OK for c in checks) else 0
