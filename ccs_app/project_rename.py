"""Renommer un projet : son dossier sur le disque et tout ce qui y renvoie.

Il n'y a pas de libellé de projet dans CCS : le nom affiché est celui du dossier
(`sessions.project_name`). Renommer un projet, c'est donc renommer son dossier, dans le même
parent, puis remettre d'accord tout ce qui garde son chemin :

- les dossiers de Claude Code `~/.claude/projects/<chemin encodé>` (journaux, sous-agents,
  mémoire), du projet et de ses sous-dossiers ;
- `conversations-moves.json` : les lignes des journaux gardent l'ancien `cwd`, ce fichier dit à
  CCS dans quel dossier chaque journal déplacé vit désormais (même mécanisme que
  `conversations.relocate`) ;
- les fichiers de CCS qui gardent un chemin : liste des projets, comptes par projet, budgets,
  onglets de terminal, file de tâches, index de l'archive (et ses fichiers) ;
- l'entrée du projet dans `~/.claude.json` (réglages et confiance de Claude Code) ;
- les worktrees git liés (`git worktree repair`), sans bloquer si git échoue.

Chaque étape renvoie de quoi s'annuler : si l'une échoue, les précédentes sont défaites dans
l'ordre inverse et rien ne reste à moitié fait. Refusé si quelque chose tourne dans le projet
(session ou terminal Claude, processus dont le dossier courant est dedans).
"""

import json
import os
import re
import subprocess
import tempfile
from contextlib import nullcontext
from pathlib import Path

from . import (archive, budget, core, project_accounts, project_list, project_marks, sessions,
               tasks, terminal_store)

NAME = re.compile(r"[^/\0]{1,120}")
PATH_KEYS = {"cwd", "path", "dir", "root", "folder", "project"}


class RenameError(Exception):
    """Refus ou échec, message en français prêt à montrer ; `code` pour le pont."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ---- chemins --------------------------------------------------------------------------------

def under(path, root):
    """`path` est `root` ou dedans."""
    return isinstance(path, str) and (path == root or path.startswith(root.rstrip("/") + "/"))


def remap(path, old, new):
    """`path` avec le préfixe `old` remplacé par `new` ; inchangé s'il n'est pas sous `old`."""
    if not under(path, old):
        return path
    return new + path[len(old):]


def check_name(name):
    """Nom de dossier valide (sans « / », ni « . » ni « .. »), espaces du bord retirés."""
    if not isinstance(name, str):
        raise RenameError("invalide", "Nom de dossier refusé.")
    name = name.strip()
    if not name:
        raise RenameError("invalide", "Donne un nom au dossier.")
    if not NAME.fullmatch(name) or name in (".", ".."):
        raise RenameError("invalide", "Nom de dossier refusé : pas de « / », ni « . » ou « .. ».")
    return name


def target_of(old, name):
    """(ancien, nouveau) chemins absolus normalisés ; le nouveau dans le même parent."""
    if not isinstance(old, str) or not os.path.isabs(old):
        raise RenameError("invalide", "Dossier invalide.")
    old = os.path.normpath(old)
    if old == "/":
        raise RenameError("refuse", "Ce dossier ne peut pas être renommé.")
    return old, os.path.join(os.path.dirname(old), check_name(name))


# ---- ce qui tourne dans le projet --------------------------------------------------------------

def processes_in(root, proc="/proc"):
    """[(pid, nom)] des processus de l'utilisateur dont le dossier courant est sous `root`
    (ce processus-ci exclu). Ceux qu'on ne peut pas lire sont ignorés."""
    out, me = [], os.getpid()
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit()]
    except OSError:
        return out
    for pid in pids:
        if int(pid) == me:
            continue
        try:
            cwd = os.readlink(os.path.join(proc, pid, "cwd"))
        except OSError:
            continue
        if under(cwd, root):
            try:
                with open(os.path.join(proc, pid, "comm")) as fh:
                    comm = fh.read().strip()
            except OSError:
                comm = "?"
            out.append((int(pid), comm))
    return out


def occupants(root, proc="/proc"):
    """Raisons de refuser, en français : sessions Claude et processus dans le projet."""
    reasons = []
    try:
        found = sessions.list_sessions()
    except OSError:
        found = []
    claude = {s.pid for s in found if under(getattr(s, "cwd", None), root)}
    if claude:
        reasons.append(f"{len(claude)} session(s) Claude Code")
    others = [comm for pid, comm in processes_in(root, proc) if pid not in claude]
    if others:
        names = ", ".join(sorted(set(others))[:4])
        reasons.append(f"{len(others)} processus ({names})")
    return reasons


def refuse_busy(reasons):
    if reasons:
        raise RenameError("occupe", "Ce projet est en cours d'utilisation : " + " ; ".join(reasons)
                          + ". Ferme-les puis réessaie.")


# ---- écritures annulables -------------------------------------------------------------------

def _write_bytes(path, data, mode=0o600):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def _rewrite(path, fn, lock=None, compact=False):
    """Réécrit le JSON de `path` par `fn(data)` (sous `lock` si donné). Fichier absent,
    illisible ou inchangé : rien. Renvoie l'annulation (octets d'origine remis) ou None."""
    path = Path(path)
    with lock() if lock else nullcontext():
        try:
            before = path.read_bytes()
            mode = path.stat().st_mode & 0o777
            data = json.loads(before)
        except (OSError, ValueError):
            return None
        after = fn(json.loads(before))
        if after == data:
            return None
        text = json.dumps(after, separators=(",", ":")) if compact else json.dumps(after, indent=2)
        _write_bytes(path, text.encode(), mode)

    def undo():
        with lock() if lock else nullcontext():
            _write_bytes(path, before, mode)
    return undo


def _deep(obj, old, new):
    """Chemins remplacés dans une donnée JSON : clés qui sont des chemins absolus, et valeurs
    des champs de chemin (`cwd`, `path`…). Le texte libre (messages, titres) n'est pas touché."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            k2 = remap(k, old, new) if isinstance(k, str) and k.startswith("/") else k
            if isinstance(v, str) and k in PATH_KEYS:
                v2 = remap(v, old, new)
            else:
                v2 = _deep(v, old, new)
            out[k2] = v2
        return out
    if isinstance(obj, list):
        return [_deep(v, old, new) for v in obj]
    return obj


def _rename(src, dst):
    """os.rename qui refuse d'écraser ; renvoie l'annulation."""
    if os.path.lexists(dst):
        raise RenameError("invalide", f"« {dst} » existe déjà.")
    os.rename(src, dst)
    return lambda: os.rename(dst, src)


# ---- étapes ---------------------------------------------------------------------------------

def _claude_dirs(old, moves):
    """[(dossier Claude, dossier du projet qu'il représente)] pour le projet et ses
    sous-dossiers. L'encodage perd des caractères (« /a/b-c » et « /a/b/c » donnent le même
    nom) : le vrai dossier est lu dans un journal ; sans journal, seul le nom exact compte."""
    root, slug = sessions.projects_dir(), sessions.project_slug(old)
    if not root.is_dir():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if not d.is_dir() or not (d.name == slug or d.name.startswith(slug + "-")):
            continue
        cwd = next((c for c in (sessions._cwd_of(j, moves) for j in sorted(d.glob("*.jsonl"))) if c), None)
        if cwd is None and d.name == slug:
            cwd = old
        # un journal relié ailleurs (conversations-moves) ne trahit pas le nom : ignoré
        if cwd and under(cwd, old) and sessions.project_slug(cwd) == d.name:
            out.append((d, cwd))
    return out


def _move_claude_dirs(old, new, undos):
    """Dossiers Claude renommés, `conversations-moves.json` tenu à jour. {ancien slug: nouveau}."""
    moves = core.load_json(sessions.moves_path())
    moves = moves if isinstance(moves, dict) else {}
    plan = []
    for d, cwd in _claude_dirs(old, moves):
        dest = d.with_name(sessions.project_slug(remap(cwd, old, new)))
        if dest != d:
            if os.path.lexists(dest):
                raise RenameError("invalide", f"Le dossier de Claude « {dest.name} » existe déjà : "
                                  "renommage refusé pour ne rien mélanger.")
            plan.append((d, dest))
    slugs, new_moves = {}, {}
    for d, dest in plan:
        for j in d.glob("*.jsonl"):
            cwd = sessions._cwd_of(j, moves)
            if under(cwd, old):
                new_moves[str(dest / j.name)] = remap(cwd, old, new)
    for d, dest in plan:
        undos.append(_rename(d, dest))
        slugs[d.name] = dest.name

    def fix(data):
        data = data if isinstance(data, dict) else {}
        out = {}
        for k, v in data.items():
            p = Path(k)
            if p.parent.name in slugs and p.parent.parent == sessions.projects_dir():
                k = str(p.parent.with_name(slugs[p.parent.name]) / p.name)
            out[k] = remap(v, old, new) if isinstance(v, str) else v
        out.update(new_moves)
        return out
    if plan or moves:
        mp = sessions.moves_path()
        if not mp.exists() and new_moves:
            mp.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            core.atomic_write_json(mp, {})
            undos.append(lambda: mp.unlink(missing_ok=True))
        u = _rewrite(mp, fix)
        if u:
            undos.append(u)
    return slugs


def _move_archive(old, new, slugs, undos):
    """Index de l'archive : `cwd`, `slug` et clés ; fichiers .gz déplacés avec."""
    index = archive.load_index()
    changed, moved = {}, []
    for key, item in index.items():
        cwd = item.get("cwd")
        if not isinstance(item, dict) or not under(cwd, old):
            changed[key] = item
            continue
        slug = slugs.get(item.get("slug")) or sessions.project_slug(remap(cwd, old, new))
        item2 = dict(item, cwd=remap(cwd, old, new), slug=slug)
        if item.get("slug") and slug != item["slug"]:
            for name in (f"{item.get('id')}.jsonl.gz", f"{item.get('id')}.dir.tar.gz"):
                src = archive.archive_dir() / item["slug"] / name
                if src.exists():
                    moved.append((src, archive.archive_dir() / slug / name))
        changed[f"{slug}/{item.get('id')}"] = item2
    if changed == index:
        return
    for src, dst in moved:
        made = not dst.parent.exists()
        dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        undos.append(_rename(src, dst))
        if made:
            undos.append(lambda p=dst.parent: p.rmdir() if p.exists() and not any(p.iterdir()) else None)
    try:
        before = archive.index_path().read_bytes()
    except OSError:
        before = None
    archive.save_index(changed)

    def undo():
        if before is not None:
            _write_bytes(archive.index_path(), before)
        archive._memo["stamp"] = None
    undos.append(undo)


def _git_repair(new):
    """Worktrees git liés remis d'accord avec le nouveau chemin ; un échec ne bloque rien."""
    if not os.path.exists(os.path.join(new, ".git")):
        return
    try:
        subprocess.run(["git", "-C", new, "worktree", "repair"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass


def rename(old, name, busy=(), proc="/proc"):
    """Renomme le projet `old` en `name` (même parent). `busy` : raisons de refuser déjà
    trouvées par l'appelant (chats, terminaux du pont). Renvoie le nouveau chemin."""
    old, new = target_of(old, name)
    if new == old:
        return new
    if not os.path.isdir(old) or os.path.islink(old):
        raise RenameError("introuvable", "Dossier du projet introuvable.")
    if os.path.lexists(new):
        raise RenameError("invalide", f"Un dossier « {os.path.basename(new)} » existe déjà à côté.")
    refuse_busy(list(busy) + occupants(old, proc))

    undos = []
    try:
        try:
            undos.append(_rename(old, new))
        except OSError as e:
            raise RenameError("erreur", f"Renommage impossible : {e.strerror}.") from None
        slugs = _move_claude_dirs(old, new, undos)
        deep = lambda d: _deep(d, old, new)  # noqa: E731
        for path, lock in ((project_list.path(), None), (project_accounts.path(), project_accounts._locked),
                           (budget.path(), budget._locked), (terminal_store.path(), None),
                           (tasks.path(), tasks._locked), (project_marks.path(), None)):
            u = _rewrite(path, deep, lock)
            if u:
                undos.append(u)
        _move_archive(old, new, slugs, undos)

        def claude_json(data):
            projects = data.get("projects") if isinstance(data, dict) else None
            if isinstance(projects, dict):
                data["projects"] = {remap(k, old, new): v for k, v in projects.items()}
            return data
        u = _rewrite(core.paths().global_json, claude_json, compact=False)
        if u:
            undos.append(u)
    except BaseException as e:
        for undo in reversed(undos):
            try:
                undo()
            except OSError:
                pass  # on défait le plus possible
        if isinstance(e, RenameError):
            raise
        if isinstance(e, OSError):
            raise RenameError("erreur", f"Renommage annulé : {e.strerror or e}.") from None
        raise
    _git_repair(new)
    return new
