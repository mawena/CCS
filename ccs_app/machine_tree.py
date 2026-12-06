"""Arbre des machines de la page Sessions de l'appli de bureau (pendant de
`web/sessions-tree.js`) : chaque nœud, chaque onglet et chaque adresse de projet dit sur quelle
machine il vit, pour garder ouverts côte à côte des chats de plusieurs machines. L'appli de
bureau pilote toujours ce poste (`LOCAL`) ; les serveurs CCS appairés ont chacun leur connexion.
Logique pure (sans GTK), testée par `tests/test_machine_tree.py`.

État gardé dans `~/.claude-accounts/sessions-tree.json` : nœuds dépliés (`open`) et machines
rattachées (`attached` : des onglets y étaient ouverts ; reconnectées au lancement)."""

import json
from dataclasses import dataclass

LOCAL = ""                    # ce poste, la machine pilotée
LOCAL_NAME = "Ce poste"
PROJECT_PREFIX = "projet/"
FILE_NAME = "sessions-tree.json"
STATES = {"offline": "injoignable", "auth": "appairage à refaire"}


@dataclass(frozen=True)
class Machine:
    id: str          # LOCAL ou nom du serveur appairé
    name: str
    server: bool     # serveur CCS (☁) ou ce poste (🖥)


# ---- clés d'onglet et adresses de projet ---------------------------------------------------

def tab_key(machine, rid):
    """Clé d'onglet : l'identifiant brut ici, « m~<machine>~<id> » ailleurs (deux machines
    peuvent donner le même identifiant de chat)."""
    return rid if machine == LOCAL else f"m~{machine}~{rid}"


def split_key(key):
    """(machine, identifiant) d'une clé d'onglet."""
    if isinstance(key, str) and key.startswith("m~"):
        i = key.find("~", 2)
        if i >= 2:
            return key[2:i], key[i + 1:]
    return LOCAL, key


def project_sub(machine, cwd):
    """Adresse d'un projet : « projet/<chemin> » ici, « projet~<machine>/<chemin> » ailleurs."""
    return f"{PROJECT_PREFIX}{cwd}" if machine == LOCAL else f"projet~{machine}/{cwd}"


def parse_project(sub):
    """(machine, chemin) d'une adresse de projet, None si ce n'en est pas une."""
    if not isinstance(sub, str):
        return None
    if sub.startswith(PROJECT_PREFIX):
        return LOCAL, sub[len(PROJECT_PREFIX):]
    if sub.startswith("projet~"):
        i = sub.find("/", 7)
        if i > 7:
            return sub[7:i], sub[i + 1:]
    return None


# ---- racines et état des nœuds -------------------------------------------------------------

def roots(server_names):
    """Racines de l'arbre : ce poste d'abord, puis chaque serveur appairé (sans doublon)."""
    out, seen = [Machine(LOCAL, LOCAL_NAME, False)], {LOCAL}
    for name in server_names or ():
        if name and name not in seen:
            seen.add(name)
            out.append(Machine(name, name, True))
    return out


def status(machine, conn_state=None, live=0, tabs=0):
    """(texte d'état, hors ligne ?) d'un nœud : « machine pilotée », « le serveur »,
    « injoignable »… suivi de « N en cours » et « N ouverts »."""
    offline = machine.id != LOCAL and conn_state in STATES
    if offline:
        text = STATES[conn_state]
    elif machine.id == LOCAL:
        text = "machine pilotée"
    else:
        text = "le serveur" if conn_state is None else "connecté"
    if live and not offline:
        text += f" · {live} en cours"
    if tabs:
        text += f" · {tabs} ouvert{'s' if tabs > 1 else ''}"
    return text, offline


def tabs_by_machine(remotes):
    """Nombre d'onglets par machine, d'après la machine de chaque onglet (None : ce poste)."""
    counts = {}
    for r in remotes:
        m = r or LOCAL
        counts[m] = counts.get(m, 0) + 1
    return counts


def empty():
    return {"open": {}, "attached": []}


def clean(data):
    """État lu, réduit à ce qu'on attend (fichier abîmé ou d'une autre version)."""
    if not isinstance(data, dict):
        return empty()
    raw = data.get("open")
    opened = {k: bool(v) for k, v in raw.items() if isinstance(k, str)} if isinstance(raw, dict) else {}
    attached = data.get("attached")
    attached = [x for x in attached if isinstance(x, str)] if isinstance(attached, list) else []
    return {"open": opened, "attached": list(dict.fromkeys(attached))}


def path():
    from . import core
    return core.paths().store / FILE_NAME


def load(file=None):
    try:
        with open(file or path(), encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return empty()


def save(tree, file=None):
    from .core import atomic_write_json
    try:
        atomic_write_json(file or path(), clean(tree))
    except OSError:
        pass                  # dossier en lecture seule : l'état reste pour la session


def is_open(tree, machine):
    """Déplié par défaut : ce poste seulement."""
    return bool(tree["open"][machine]) if machine in tree["open"] else machine == LOCAL


def toggle(tree, machine):
    tree["open"][machine] = not is_open(tree, machine)
    return tree["open"][machine]


def attach(tree, machine):
    """Rattache une machine où un onglet s'ouvre ; vrai si l'état change."""
    if machine == LOCAL or machine in tree["attached"]:
        return False
    tree["attached"].append(machine)
    return True


def sync_attached(tree, counts):
    """Rattache les machines qui ont des onglets, détache celles qui n'en ont plus ; vrai si
    l'état change."""
    want = [m for m in tree["attached"] if counts.get(m)]
    want += [m for m in counts if m != LOCAL and counts[m] and m not in want]
    if want == tree["attached"]:
        return False
    tree["attached"] = want
    return True


def to_restore(tree, known):
    """Serveurs à reconnecter au lancement : rattachés ou dépliés, et toujours appairés."""
    wanted = list(tree["attached"]) + [m for m, v in tree["open"].items() if v]
    return [m for m in dict.fromkeys(wanted) if m != LOCAL and m in known]
