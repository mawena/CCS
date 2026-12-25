"""Synchronisation des connexions entre les machines (réseau maillé, SSH).

Chaque machine garde ses profils dans ~/.claude-accounts/<nom>/ (account.json, oauth.json).
Un jeton OAuth renouvelé sur une machine invalide l'ancien partout ailleurs (rotation) : on
recopie donc partout la version la plus récente de chaque profil, celle dont `expiresAt` est
le plus grand. Le compte actif d'une machine est lu (et mis à jour) dans son fichier de
connexion vivant (~/.claude/.credentials.json), plus récent que sa copie dans le profil.

Une machine dont la connexion Claude est morte (jeton effacé après un refus) ou absente est
reconnectée : avec le même compte si on en connaît un jeton, sinon avec celui de la machine
connectée la plus active (au jeton le plus récent, en pratique le VPS). Les fichiers de connexion des autres fournisseurs
(configuration, clés, connexion Codex) suivent aussi : la version la plus récente gagne.

Le même petit script Python tourne sur chaque machine (ici comme là-bas, par `ssh`) : il ne
dépend pas de CCS, une machine avec une ancienne version suffit. Les jetons et les clés ne sont
jamais affichés ni écrits ailleurs que dans des fichiers 600.
"""

import json
import os
import shlex
import subprocess
import time
from pathlib import Path

CODEX_AUTH = ".codex/auth.json"   # connexion ChatGPT de Codex CLI

# Script lancé par `python3 -c` : `lire` imprime les profils, la connexion vivante et les
# fichiers demandés (JSON sur l'entrée : {"f": [chemins]}) ; `ecrire` lit sur l'entrée ce qu'il
# faut poser et n'écrit que ce qui est plus récent que la copie locale.
AGENT = r'''
import base64, fcntl, json, os, sys, tempfile
from pathlib import Path
home = Path(os.environ.get("HOME") or Path.home())
cfg = Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else home / ".claude"
gjson = cfg / ".claude.json" if os.environ.get("CLAUDE_CONFIG_DIR") else home / ".claude.json"
creds = cfg / ".credentials.json"
store = Path(os.environ.get("CCS_HOME") or home / ".claude-accounts")
def load(p):
    try:
        with open(p) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}
def put(p, data, mtime=None):
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", dir=p.parent)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, 0o600)
    if mtime:
        os.utime(tmp, (mtime, mtime))
    os.replace(tmp, p)
def save(p, d):
    put(p, json.dumps(d, indent=2).encode())
def key(a):
    return f"{a.get('accountUuid')}|{a.get('organizationUuid')}" if a.get("accountUuid") else None
def exp(o):
    return int((o.get("claudeAiOauth") or {}).get("expiresAt") or 0)
def ok(o):
    return bool((o.get("claudeAiOauth") or {}).get("refreshToken"))
def where(rel):
    if not isinstance(rel, str) or not rel or rel.startswith("/") or ".." in Path(rel).parts:
        return None
    return home / rel
inc = json.loads(sys.stdin.read() or "{}")
store.mkdir(mode=0o700, parents=True, exist_ok=True)
lock = open(store / ".lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX)
acct = load(gjson).get("oauthAccount") or {}
live_key = key(acct)
live = load(creds)
tomb_file = store / ".supprimes.json"
tombs = load(tomb_file)
def profiles():
    out = {}
    for d in sorted(p for p in store.iterdir() if p.is_dir() and not p.name.startswith(".")):
        acc = load(d / "account.json")
        if not key(acc):
            continue
        oauth = load(d / "oauth.json")
        active = key(acc) == live_key
        if active and ok(live) and exp(live) > exp(oauth):
            oauth = {**oauth, "claudeAiOauth": live["claudeAiOauth"]}
        out[d.name] = {"account": acc, "oauth": oauth, "active": active,
                       "added": (d / "account.json").stat().st_mtime}
    return out
def buried(name, p):
    t = tombs.get(name) or {}
    return t.get("key") == key(p.get("account") or {}) and t.get("at", 0) >= p.get("added", 0)
def files(rels):
    out = {}
    for rel in rels or []:
        f = where(rel)
        try:
            if f is None or not f.is_file() or f.stat().st_size > 262144:
                continue
            out[rel] = {"m": f.stat().st_mtime, "d": base64.b64encode(f.read_bytes()).decode()}
        except OSError:
            continue
    return out
if sys.argv[1] == "lire":
    l = {"key": live_key, "ok": ok(live), "cfg": cfg.is_dir()}
    if ok(live) and live_key:
        l["account"] = acct
        l["oauth"] = {k: live[k] for k in ("claudeAiOauth", "organizationUuid") if k in live}
    print(json.dumps({"p": profiles(), "s": tombs, "l": l, "f": files(inc.get("f"))}))
else:
    changed = False
    for name, t in (inc.get("s") or {}).items():
        if (tombs.get(name) or {}).get("at", 0) < t.get("at", 0):
            tombs[name] = t
            changed = True
    if changed:
        save(tomb_file, tombs)
    have = profiles()
    done = []
    for name, p in have.items():
        if buried(name, p) and not p["active"]:
            for f in (store / name).iterdir():
                f.unlink()
            (store / name).rmdir()
            done.append("-" + name)
    have = {n: p for n, p in have.items() if not buried(n, p) or p["active"]}
    for name, p in (inc.get("p") or {}).items():
        if buried(name, p):
            continue
        if "/" in name or name.startswith(".") or not key(p.get("account") or {}):
            continue
        cur = have.get(name)
        if cur and key(cur["account"]) != key(p["account"]):
            continue
        if cur and exp(cur["oauth"]) >= exp(p["oauth"]):
            continue
        d = store / name
        save(d / "oauth.json", p["oauth"])
        if not cur:
            save(d / "account.json", p["account"])
        if cur and cur["active"] and ok(live):
            fresh = load(creds)
            if exp(fresh) < exp(p["oauth"]):
                fresh["claudeAiOauth"] = p["oauth"]["claudeAiOauth"]
                save(creds, fresh)
        done.append(name)
    c = inc.get("c") or {}
    if ok(c.get("oauth") or {}) and key(c.get("account") or {}) and not ok(load(creds)):
        fresh = load(creds)
        fresh.update({k: c["oauth"][k] for k in ("claudeAiOauth", "organizationUuid") if k in c["oauth"]})
        save(creds, fresh)
        g = load(gjson)
        g["oauthAccount"] = c["account"]
        save(gjson, g)
        done.append("+" + str(c.get("name") or "compte"))
    for rel, f in (inc.get("f") or {}).items():
        dst = where(rel)
        try:
            if dst is None or (dst.exists() and dst.stat().st_mtime >= f["m"]):
                continue
            put(dst, base64.b64decode(f["d"]), f["m"])
            done.append("~" + rel)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    print(json.dumps(done))
'''


class SyncError(Exception):
    pass


def _expires(profile):
    return int(((profile.get("oauth") or {}).get("claudeAiOauth") or {}).get("expiresAt") or 0)


def _key(profile):
    acc = profile.get("account") or {}
    return f"{acc.get('accountUuid')}|{acc.get('organizationUuid')}"


def _alive(oauth):
    """Jeton utilisable : un jeton de renouvellement est présent (Claude Code l'efface après un refus)."""
    return bool(((oauth or {}).get("claudeAiOauth") or {}).get("refreshToken"))


def tombs_of(views):
    """Suppressions connues de toutes les machines : {profil: {"key", "at"}}, la plus récente."""
    out = {}
    for view in views.values():
        for name, t in (view.get("s") or {}).items():
            if (out.get(name) or {}).get("at", 0) < t.get("at", 0):
                out[name] = t
    return out


def heal(views, tombs, now=None):
    """Un profil actif sur une machine n'est jamais enterré : sa suppression est annulée
    partout (inscription plus récente, sans compte)."""
    now = time.time() if now is None else now
    out = dict(tombs)
    for view in views.values():
        for name, p in (view.get("p") or {}).items():
            t = out.get(name) or {}
            if p.get("active") and t.get("key") == _key(p):
                out[name] = {"key": None, "at": max(now, t.get("at", 0) + 1)}
    return out


def buried(name, p, tombs):
    t = tombs.get(name) or {}
    return t.get("key") == _key(p) and t.get("at", 0) >= p.get("added", 0)


def merge(views, tombs=None):
    """{machine: {"p": profils, "s": suppressions}} → {profil: (machine source, données)} :
    pour chaque profil, la version au jeton le plus récent. Deux comptes différents sous le même
    nom : le premier vu reste, l'autre est ignoré (jamais écrasé). Un profil supprimé (et non
    rajouté depuis) disparaît, sauf s'il est actif quelque part."""
    tombs = tombs_of(views) if tombs is None else tombs
    best = {}
    for machine, view in views.items():
        for name, p in (view.get("p") or {}).items():
            if buried(name, p, tombs) and not p.get("active"):
                continue
            cur = best.get(name)
            if cur is None or (_key(cur[1]) == _key(p) and _expires(p) > _expires(cur[1])):
                best[name] = (machine, p)
    return best


def connections(views, tombs):
    """{machine: compte à y connecter} pour chaque machine dont la connexion Claude est morte ou
    absente (et où Claude Code a déjà servi) : le même compte si on en connaît un jeton, sinon
    celui de la machine connectée au jeton le plus récent (la plus active, en pratique le VPS).
    Le jeton posé est toujours le plus récent connu de ce compte."""
    fresh = {}   # clé de compte → (nom de profil, account, oauth) au jeton le plus récent

    def offer(name, acc, oauth):
        if not (acc or {}).get("accountUuid") or not _alive(oauth):
            return
        k = _key({"account": acc})
        cur = fresh.get(k)
        if cur is None or _expires({"oauth": oauth}) > _expires({"oauth": cur[2]}):
            fresh[k] = (name or (cur[0] if cur else None), acc, oauth)

    for view in views.values():
        for name, p in (view.get("p") or {}).items():
            if p.get("active") or not buried(name, p, tombs):
                offer(name, p.get("account"), p.get("oauth"))
        live = view.get("l") or {}
        if live.get("ok"):
            offer(None, live.get("account"), live.get("oauth"))
    lives = [view["l"] for view in views.values()
             if (view.get("l") or {}).get("ok") and view["l"].get("key") in fresh]
    source = max(lives, key=lambda l: _expires(l))["key"] if lives else None
    out = {}
    for machine, view in views.items():
        live = view.get("l")
        if not live or live.get("ok") or not live.get("cfg"):
            continue
        want = live.get("key") if live.get("key") in fresh else source
        if want in fresh:
            name, acc, oauth = fresh[want]
            out[machine] = {"name": name or acc.get("emailAddress") or "compte",
                            "account": acc, "oauth": oauth}
    return out


def file_plan(views):
    """{machine: {chemin: fichier}} : pour chaque fichier partagé, la version la plus récente
    (date de modification) part vers les machines qui ne l'ont pas ou en ont une plus ancienne
    et différente."""
    best = {}
    for view in views.values():
        for rel, f in (view.get("f") or {}).items():
            if rel not in best or f.get("m", 0) > best[rel].get("m", 0):
                best[rel] = f
    out = {}
    for machine, view in views.items():
        mine = view.get("f") or {}
        for rel, f in best.items():
            cur = mine.get(rel)
            if cur is None or (cur.get("m", 0) < f.get("m", 0) and cur.get("d") != f.get("d")):
                out.setdefault(machine, {})[rel] = f
    return out


def plan(views, now=None):
    """{machine: {"p": profils à poser, "s": suppressions, "c": compte à connecter, "f":
    fichiers}} : ce que chaque machine reçoit."""
    tombs = heal(views, tombs_of(views), now)
    best = merge(views, tombs)
    links = connections(views, tombs)
    files = file_plan(views)
    out = {}
    for machine, view in views.items():
        profiles = view.get("p") or {}
        todo = {}
        for name, (_src, p) in best.items():
            mine = profiles.get(name)
            if mine is None or (_key(mine) == _key(p) and _expires(mine) < _expires(p)):
                todo[name] = {"account": p["account"], "oauth": p["oauth"], "added": p.get("added", 0)}
        dead = any(buried(n, p, tombs) and not p.get("active") for n, p in profiles.items())
        item = {"p": todo, "s": tombs}
        if machine in links:
            item["c"] = links[machine]
        if machine in files:
            item["f"] = files[machine]
        if todo or dead or (view.get("s") or {}) != tombs or len(item) > 2:
            out[machine] = item
    return out


def bury(name, now=None):
    """Note ici la suppression du profil `name` (à appeler avant d'effacer son dossier) : la
    prochaine synchronisation l'efface aussi des autres machines."""
    from .core import load_json, atomic_write_json, paths
    store = paths().store
    acc = load_json(store / name / "account.json")
    if not acc.get("accountUuid"):
        return
    f = store / ".supprimes.json"
    tombs = load_json(f)
    tombs[name] = {"key": f"{acc.get('accountUuid')}|{acc.get('organizationUuid')}",
                   "at": time.time() if now is None else now}
    atomic_write_json(f, tombs)


def shared_files():
    """Fichiers de connexion partagés entre les machines, relatifs au dossier personnel :
    configuration des fournisseurs, leurs clés et la connexion ChatGPT de Codex."""
    from . import providers
    home = Path.home()
    paths = {home / CODEX_AUTH, providers.config_path()}
    try:
        paths.update(Path(p.key_path()) for p in providers.load().values() if p.key_path())
    except Exception:   # configuration illisible : on garde au moins Codex
        pass
    out = set()
    for p in paths:
        try:
            rel = Path(p).relative_to(home)
        except ValueError:
            continue
        if ".." not in rel.parts:
            out.add(str(rel))
    return sorted(out)


def live_path():
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(cfg) if cfg else Path.home() / ".claude") / ".credentials.json"


def local_signature():
    """Empreinte (dates, tailles) des fichiers de connexion de cette machine : quand elle
    change, le démon synchronise tout de suite au lieu d'attendre son tour."""
    from .core import paths
    out = []
    for p in [live_path(), paths().store] + [Path.home() / rel for rel in shared_files()]:
        try:
            st = p.stat()
            out.append((str(p), st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((str(p), None, None))
    return tuple(out)


def _local_runner(action, data=None, timeout=30):
    return subprocess.run(["python3", "-c", AGENT, action], input=data or "", capture_output=True,
                          text=True, timeout=timeout)


def _ssh_runner(machine, overrides):
    from . import distant

    def run(action, data=None, timeout=30):
        cmd = f"python3 -c {shlex.quote(AGENT)} {action}"
        return distant._ssh(machine, overrides, cmd, capture_output=True, text=True,
                            input=data or "", timeout=timeout)
    return run


def runners(only=None):
    """{nom de machine: fonction d'appel} : cette machine et les autres machines en ligne
    joignables en SSH, plus la liste des machines laissées de côté (avec la raison)."""
    from . import distant
    out = {"ici": _local_runner}
    skipped = []
    if os.environ.get("CCS_NO_ACCOUNT_SYNC") == "1":   # tests : jamais les vraies machines
        return out, [("réseau", "synchro coupée (CCS_NO_ACCOUNT_SYNC)")]
    try:
        overrides = distant.load_overrides()
        machines = distant.list_machines(overrides=overrides)
    except distant.DistantError as e:
        return out, [("réseau", str(e))]
    for m in machines:
        if m.local or (only and m.id not in only):
            continue
        if not only and not distant.auto_choice(m.id, overrides):
            skipped.append((m.id, "écartée de CCS"))
        elif not m.online:
            skipped.append((m.id, "hors ligne"))
        elif distant.ssh_port(m, overrides) is None:
            skipped.append((m.id, "pas de SSH"))
        else:
            out[m.id] = _ssh_runner(m, overrides)
    return out, skipped


def _log(res, manual, path_=None):
    """Journal commun : une synchronisation demandée à la main, ou un tour du service qui a
    changé quelque chose (celui de toutes les 3 minutes, sans nouveauté, n'est pas noté)."""
    from . import action_log
    changed = {m: n for m, n in res["recu"].items() if n}
    if not changed and not manual:
        return
    for machine, names in changed.items():
        accounts = [n.lstrip("+-") for n in names if not n.startswith("~")]
        files = sum(n.startswith("~") for n in names)
        what = ", ".join(accounts) + (f", {files} fichier(s) de connexion" if files else "")
        action_log.record("synchro", "connexions reçues", "à jour", machine=machine,
                          detail=what.lstrip(", "), path_=path_)
    if manual:
        for machine, why in res["absentes"]:
            action_log.record("synchro", "synchronisation", "échec", machine=machine, detail=why, path_=path_)
        if not changed:
            action_log.record("synchro", "synchronisation", "déjà à jour",
                              detail=", ".join(res["machines"]), path_=path_)


def sync(only=None, runners_fn=runners, files_fn=shared_files, save_board=None, manual=False):
    """Synchronise les profils, les connexions et les fichiers partagés. Renvoie {"recu":
    {machine: [éléments]}, "absentes": [(machine, raison)]}. Une machine injoignable est
    laissée de côté sans bloquer les autres."""
    if save_board is None:   # tableau des connexions : seulement pour un tour complet et réel
        save_board = not only and runners_fn is runners
    calls, skipped = runners_fn(only)
    try:
        ask = json.dumps({"f": files_fn()})
    except Exception:
        ask = json.dumps({"f": [CODEX_AUTH]})
    views = {}
    for name, run in calls.items():
        try:
            r = run("lire", ask)
            if r.returncode != 0:
                raise SyncError((r.stderr or "").strip().splitlines()[-1:] or ["erreur"])
            views[name] = json.loads(r.stdout)
        except (subprocess.TimeoutExpired, OSError, ValueError, SyncError) as e:
            skipped.append((name, f"injoignable ({type(e).__name__})"))
    received = {}
    for name, todo in plan(views).items():
        try:
            r = calls[name]("ecrire", json.dumps(todo))
            if r.returncode == 0:
                received[name] = json.loads(r.stdout)
            else:
                skipped.append((name, "écriture refusée"))
        except (subprocess.TimeoutExpired, OSError, ValueError):
            skipped.append((name, "écriture interrompue"))
    res = {"machines": sorted(views), "recu": received, "absentes": skipped}
    if runners_fn is runners:
        _log(res, manual)
    if save_board:
        try:
            from . import connections_board
            res["tableau"] = connections_board.board(views, received, skipped,
                                                     connections_board.key_files())
            connections_board.save(res["tableau"])
        except Exception:   # tableau en échec : la synchro, elle, a eu lieu
            pass
    return res


def describe(res):
    lines = [f"Machines lues : {', '.join(res['machines']) or 'aucune'}."]
    for m, names in sorted(res["recu"].items()):
        linked = [n[1:] for n in names if n.startswith("+")]
        got = [n for n in names if not n.startswith(("-", "+", "~"))]
        gone = [n[1:] for n in names if n.startswith("-")]
        files = [n[1:] for n in names if n.startswith("~")]
        if linked:
            lines.append(f"{m} : reconnecté à Claude ({', '.join(linked)}).")
        if got:
            lines.append(f"{m} : {', '.join(got)} mis à jour.")
        if gone:
            lines.append(f"{m} : {', '.join(gone)} supprimé(s).")
        if files:
            lines.append(f"{m} : {len(files)} fichier(s) de connexion reçu(s) ({', '.join(files)}).")
    if not any(res["recu"].values()):
        lines.append("Toutes les connexions étaient déjà à jour partout.")
    for m, why in res["absentes"]:
        lines.append(f"{m} : {why}.")
    return lines
