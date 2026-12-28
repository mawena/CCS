"""Pont : projets et conversations, fichiers, feuille de route, analyse et file de tâches.

Les chemins reçus sont absolus et, une fois les liens suivis, sous le dossier personnel de
l'utilisateur ou sous un dossier de projets web du serveur (`EXTRA_ROOTS`, où lnmp range les
sites). Le pont tourne sous l'utilisateur : les droits Unix restent la vraie barrière ; cette
garde évite qu'une page web piégée ou une erreur fasse lire ailleurs.
"""

import asyncio
import base64
import dataclasses
import os
import re
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import (conv_search, conversations, core, costs, file_tree, pause, preview, project_accounts,
               project_list, project_marks, project_rename, roadmap, session_hub, session_marks, sessions, tasks,
               transcripts, trash)
from ..store import Store
from . import rpc

EXTRA_ROOTS = ("/var/www", "/srv")
MAX_LIST = 2000
MAX_CONVERSATIONS = 300
MAX_FOLDERS = 300                 # dépôts git renvoyés par projects.folders
MAX_SEARCH = 100                  # résultats de files.search
SCAN_SECONDS = 3.0                # délai des parcours de disque
MAX_VISITED = 50000               # entrées examinées au plus par files.search
MAX_IMAGE = 5 * 1024 * 1024
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
              ".webp": "image/webp", ".bmp": "image/bmp", ".svg": "image/svg+xml", ".ico": "image/x-icon"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def _home():
    return os.path.realpath(os.environ.get("HOME") or str(Path.home()))


def _under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def allowed_path(path, home=None):
    home = home or _home()
    return _under(path, home) or any(_under(path, r) for r in EXTRA_ROOTS)


def _tilde(p):
    """« ~ » et « ~/x » : le dossier personnel, comme partout ailleurs dans CCS."""
    return os.path.expanduser(p) if isinstance(p, str) and (p == "~" or p.startswith("~/")) else p


def safe_path(p):
    if not isinstance(p, str) or not p or "\0" in p or not os.path.isabs(p):
        raise rpc.RpcError("refuse", "Chemin refusé.")
    real = os.path.realpath(p)
    if not allowed_path(real):
        raise rpc.RpcError("refuse", "Chemin refusé.")
    return Path(real)


TMP_ROOTS = ("/tmp", "/var/tmp", "/dev/shm")
REFUSED_READ = ("Chemin refusé : CCS ne lit que les dossiers autorisés (dossier personnel et "
                "dossiers ajoutés) et tes propres fichiers de /tmp, /var/tmp et /dev/shm.")


def safe_read_path(p):
    """Comme `safe_path`, pour une lecture seule : accepte en plus un fichier de /tmp,
    /var/tmp ou /dev/shm qui appartient à l'utilisateur du serveur (image ou son produit par une
    session, par exemple).
    Jamais un dossier, ni le fichier d'un autre compte ; l'écriture reste limitée à `safe_path`."""
    try:
        return safe_path(p)
    except rpc.RpcError:
        if not isinstance(p, str) or not p or "\0" in p or not os.path.isabs(p):
            raise
        real = os.path.realpath(p)
        try:
            st = os.stat(real)
        except OSError:
            raise rpc.RpcError("refuse", REFUSED_READ) from None
        roots = [os.path.realpath(r) for r in TMP_ROOTS]
        if (any(_under(real, r) and real != r for r in roots)
                and stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()):
            return Path(real)
        raise rpc.RpcError("refuse", REFUSED_READ) from None


def _plain(obj):
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _plain(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, Path):
        return str(obj)
    return obj


def _stamp(path):
    s = file_tree.stamp(path)
    return [s[0], s[1]]


_FOLDER_NAME = re.compile(r"[^/\0]{1,120}")


class DataApi:
    def __init__(self, bridge):
        self.bridge = bridge
        bridge.add_handlers({
            "projects.add": self.project_add, "projects.remove": self.project_remove,
            "projects.rename": self.project_rename,
            "conversations.trash": self.trash, "trash.list": self.trash_list,
            "trash.restore": self.restore,
            "projects.list": self.projects, "conversations.messages": self.messages,
            "conversations.images": self.images,
            "files.list": self.files_list, "files.read": self.files_read,
            "files.write": self.files_write, "roadmap.read": self.roadmap_read,
            "roadmap.toggle": self.roadmap_toggle, "analysis.report": self.analysis,
            "costs.by_project_day": self.costs_by_project_day,
            "tasks.list": self.tasks_list, "tasks.add": self.tasks_add,
            "tasks.cancel": self.tasks_cancel, "projects.folders": self.folders,
            "projects.account": self.project_account, "files.image": self.files_image,
            "files.search": self.files_search, "conversations.rename": self.rename,
            "conversations.cost": self.cost, "roadmap.prompt": self.roadmap_task_prompt,
            "conversations.search_all": self.search_all,
            "projects.mark": self.project_mark, "conversations.mark": self.conversation_mark,
        })

    # ---- projets et conversations ----------------------------------------------------

    async def projects(self, _conn, params):
        selected = params.get("cwd") if isinstance(params.get("cwd"), str) else session_hub.ALL
        query = params.get("query") if isinstance(params.get("query"), str) else ""

        def work():
            convs = conversations.scan()
            found = sessions.list_sessions()
            marks, marked = project_marks.load(), session_marks.load()
            view = session_hub.build(convs, found, selected=selected, query=query,
                                     listing=project_list.load(), marks=marks, session_marked=marked)
            # une conversation marquée reste dans la liste, même au-delà du plafond
            shown = view.conversations[:MAX_CONVERSATIONS] + [
                c for c in view.conversations[MAX_CONVERSATIONS:] if c.session_id in marked]
            return {"entries": _plain(view.entries), "sessions": _plain(view.sessions),
                    "conversations": [{**_plain(c), **marked.get(c.session_id, session_marks.NONE)} for c in shown],
                    "total": view.total, "projects": view.projects,
                    "marks": marks, "colors": list(project_marks.COLORS)}
        return await asyncio.to_thread(work)

    async def project_add(self, _conn, params):
        """Projet ajouté à la liste : `cwd` existant, ou `parent` + `name` créé (avec `git` :
        `git init`). Seulement sous les dossiers permis."""
        name = params.get("name")
        if name is not None:
            if not isinstance(name, str) or not _FOLDER_NAME.fullmatch(name) or name in (".", ".."):
                raise rpc.RpcError("invalide", "Nom de dossier refusé.")
            parent = safe_path(_tilde(params.get("parent")))
            if not parent.exists():
                # « ~/Work », proposé par défaut, manque sur un compte neuf : on le crée.
                try:
                    parent.mkdir(parents=True)
                except OSError as e:
                    raise rpc.RpcError("erreur", f"Création impossible : {e.strerror}.") from None
            if not parent.is_dir():
                raise rpc.RpcError("introuvable", "Dossier parent introuvable.")
            target = safe_path(str(parent / name))
            try:
                target.mkdir()
            except FileExistsError:
                raise rpc.RpcError("invalide", "Ce dossier existe déjà.") from None
            except OSError as e:
                raise rpc.RpcError("erreur", f"Création impossible : {e.strerror}.") from None
            if params.get("git"):
                await asyncio.to_thread(subprocess.run, ["git", "init", "-q", str(target)],
                                        capture_output=True, timeout=30)
        else:
            target = safe_path(_tilde(params.get("cwd")))
            if not target.is_dir():
                raise rpc.RpcError("introuvable", "Dossier introuvable.")
        return {"cwd": await asyncio.to_thread(project_list.add, str(target))}

    async def project_mark(self, _conn, params):
        """Épingler un projet, le marquer important, lui donner une couleur ou une étiquette (absent : inchangé).
        Gardé par CCS : tous les appareils connectés voient la même chose."""
        cwd = params.get("cwd")
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            raise rpc.RpcError("invalide", "Dossier invalide.")
        pinned = params.get("pinned")
        color = params.get("color")
        label = params.get("label")
        if pinned is not None and not isinstance(pinned, bool):
            raise rpc.RpcError("invalide", "Épinglage invalide.")
        important = params.get("important")
        if important is not None and not isinstance(important, bool):
            raise rpc.RpcError("invalide", "Marque « important » invalide.")
        if color is not None and (not isinstance(color, str) or (color and color not in project_marks.COLORS)):
            raise rpc.RpcError("invalide", "Couleur inconnue.")
        if label is not None and (not isinstance(label, str) or len(label) > 200):
            raise rpc.RpcError("invalide", "Étiquette invalide.")
        mark = await asyncio.to_thread(project_marks.set_mark, cwd, pinned=pinned, color=color, label=label,
                                       important=important)
        return {"cwd": os.path.normpath(cwd), "mark": mark}

    async def conversation_mark(self, _conn, params):
        """Épingler une session ou la marquer importante (absent : inchangé)."""
        sid, pinned, important = params.get("session_id"), params.get("pinned"), params.get("important")
        if not session_marks.valid_id(sid):
            raise rpc.RpcError("invalide", "Session invalide.")
        if any(v is not None and not isinstance(v, bool) for v in (pinned, important)):
            raise rpc.RpcError("invalide", "Marque invalide.")
        mark = await asyncio.to_thread(session_marks.set_mark, sid, pinned=pinned, important=important)
        return {"session_id": sid, "mark": {**session_marks.NONE, **mark}}

    async def project_remove(self, _conn, params):
        """Retiré de la liste seulement : le dossier et les conversations restent."""
        cwd = params.get("cwd")
        if not isinstance(cwd, str) or not os.path.isabs(cwd):
            raise rpc.RpcError("invalide", "Dossier invalide.")
        return {"cwd": await asyncio.to_thread(project_list.remove, cwd)}

    def _busy_in(self, root):
        """Chats et terminaux du pont ouverts dans `root` (ou dessous), en français."""
        hubs = getattr(self.bridge, "hubs", {})
        chat, term = hubs.get("chat"), hubs.get("term")
        reasons = []
        n = sum(1 for c in (chat.chats.values() if chat else ())
                if project_rename.under(c.cwd, root) and c.engine.state != "stopped")
        if n:
            reasons.append(f"{n} chat(s) ouvert(s)")
        n = sum(1 for t in (term.terms.values() if term else ())
                if project_rename.under(t.cwd, root) and not t.closed)
        if n:
            reasons.append(f"{n} terminal(aux) ouvert(s)")
        return reasons

    async def project_rename(self, _conn, params):
        """Renomme le dossier du projet `path` en `name` (même parent) et tout ce qui y renvoie
        (dossiers de Claude, mémoire, listes et réglages de CCS) ; refusé si quelque chose
        tourne dedans. Retour arrière complet si une étape échoue."""
        path = safe_path(_tilde(params.get("path")))
        name = params.get("name")
        try:
            name = project_rename.check_name(name)
        except project_rename.RenameError as e:
            raise rpc.RpcError(e.code, str(e)) from None
        old = str(path)
        # le dossier personnel lui-même (parent hors des dossiers permis) n'est pas renommé
        if not allowed_path(os.path.join(os.path.dirname(old), name)):
            raise rpc.RpcError("refuse", "Ce dossier ne peut pas être renommé.")
        busy = self._busy_in(old)
        try:
            new = await asyncio.to_thread(project_rename.rename, old, name, busy)
        except project_rename.RenameError as e:
            raise rpc.RpcError(e.code, str(e)) from None
        return {"cwd": new, "old": old}

    def _running(self, session_id):
        hub = getattr(self.bridge, "hubs", {}).get("chat")
        if hub and any(c.engine.session_id == session_id and c.engine.state != "stopped"
                       for c in hub.chats.values()):
            return True
        return any(s.session_id == session_id for s in sessions.list_sessions())

    async def trash(self, _conn, params):
        """Conversation à la corbeille (30 jours) ; refusé si elle tourne encore."""
        path, session_id = params.get("path"), params.get("session_id")
        if not isinstance(session_id, str) or not session_id or not isinstance(path, str) \
                or not trash.transcript_ok(path, session_id):
            raise rpc.RpcError("refuse", "Ce fichier n'est pas un journal de conversation.")
        if await asyncio.to_thread(self._running, session_id):
            raise rpc.RpcError("occupe", "Cette conversation tourne : arrête-la d'abord.")
        title = params.get("title") if isinstance(params.get("title"), str) else ""
        cwd = params.get("cwd") if isinstance(params.get("cwd"), str) else ""
        try:
            tid = await asyncio.to_thread(trash.put, path, session_id, cwd, title[:200])
        except trash.TrashError as e:
            raise rpc.RpcError("introuvable", str(e)) from None
        return {"trash_id": tid}

    async def trash_list(self, _conn, _params):
        items = await asyncio.to_thread(trash.items)
        return {"items": [{"trash_id": m.get("tid"), "session_id": m.get("id"),
                           "cwd": m.get("cwd"), "title": m.get("title"),
                           "trashed_at": m.get("trashed_at")}
                          for m in items], "days": trash.DAYS}

    async def restore(self, _conn, params):
        try:
            meta = await asyncio.to_thread(trash.restore, params.get("trash_id"))
        except trash.TrashError as e:
            raise rpc.RpcError("invalide", str(e)) from None
        return {"session_id": meta.get("id"), "cwd": meta.get("cwd")}

    async def messages(self, _conn, params):
        path = safe_path(params.get("path"))
        limit = params.get("limit") if isinstance(params.get("limit"), int) else None
        before = params.get("before")
        before = before if isinstance(before, (int, float)) and not isinstance(before, bool) else None
        try:
            msgs = await asyncio.to_thread(preview.read_messages, str(path), limit, before=before)
        except FileNotFoundError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        return {"messages": _plain(msgs)}

    async def images(self, _conn, params):
        """Images jointes à un message de l'utilisateur, relues dans le journal."""
        path, uid = safe_path(params.get("path")), params.get("uuid")
        if not isinstance(uid, str) or not uid or len(uid) > 64:
            raise rpc.RpcError("invalide", "Message inconnu.")
        try:
            imgs = await asyncio.to_thread(preview.read_images, str(path), uid)
        except FileNotFoundError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        return {"images": imgs}

    async def folders(self, _conn, _params):
        """Dépôts git du disque : dossier personnel sur 3 niveaux, /var/www et /srv sur 2."""
        def work():
            deadline = time.monotonic() + SCAN_SECONDS
            found, truncated = [], False
            roots = [(_home(), 3)] + [(r, 2) for r in EXTRA_ROOTS if os.path.isdir(r)]
            for top, depth in roots:
                stack = [(top, 0)]
                while stack:
                    if time.monotonic() > deadline:
                        truncated = True
                        break
                    folder, level = stack.pop()
                    if level and os.path.exists(os.path.join(folder, ".git")):
                        if len(found) >= MAX_FOLDERS:
                            truncated = True
                            break
                        found.append(folder)
                        continue
                    if level >= depth:
                        continue
                    try:
                        with os.scandir(folder) as it:
                            kids = sorted(e.path for e in it if not e.name.startswith(".")
                                          and e.name not in SKIP_DIRS and e.is_dir(follow_symlinks=False))
                    except OSError:
                        continue
                    stack.extend((k, level + 1) for k in reversed(kids))
            return {"folders": [{"path": f, "name": os.path.basename(f)} for f in found],
                    "truncated": truncated}
        return await asyncio.to_thread(work)

    async def project_account(self, _conn, params):
        """Comptes et compte présélectionné pour ce dossier, comme « Nouvelle session » du bureau."""
        cwd = params.get("cwd")
        if isinstance(cwd, str) and cwd.startswith("~"):
            cwd = os.path.normpath(os.path.expanduser(cwd))
        path = str(safe_path(cwd))

        def work():
            profiles = core.list_profiles()
            names = [p.name for p in profiles]
            paused = pause.pause_state(datetime.now(timezone.utc)) is not None
            try:
                assocs = project_accounts.all()
            except OSError:
                assocs = []
            return {"profiles": [{"name": p.name, "email": p.email, "active": bool(p.active)} for p in profiles],
                    "active": next((p.name for p in profiles if p.active), None),
                    "preferred": project_accounts.preferred_profile(path, names, paused, assocs),
                    "hint": project_accounts.hint(path, names, paused, assocs), "paused": paused}
        return await asyncio.to_thread(work)

    async def rename(self, _conn, params):
        """Titre ajouté au journal : seulement `<session_id>.jsonl` sous le dossier des projets
        de Claude Code (liens suivis), jamais un autre fichier du dossier personnel."""
        path, session_id = safe_path(params.get("path")), params.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise rpc.RpcError("invalide", "Conversation inconnue.")
        projects = os.path.realpath(sessions.projects_dir())
        if path.name != f"{session_id}.jsonl" or str(path) == projects or not _under(str(path), projects):
            raise rpc.RpcError("refuse", "Ce fichier n'est pas un journal de conversation.")
        try:
            title = await asyncio.to_thread(conversations.rename, session_id, params.get("title"), None, str(path))
        except ValueError as e:
            raise rpc.RpcError("invalide", f"Titre refusé : {e}.") from None
        except OSError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        return {"title": title}

    async def cost(self, _conn, params):
        path = safe_path(params.get("path"))

        def work():
            c = costs.conversation_cost(str(path))
            return {"short": costs.format_short(c), "text": costs.format_cost(c), "dollars": c.dollars}
        try:
            return await asyncio.to_thread(work)
        except OSError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None

    # ---- fichiers --------------------------------------------------------------------

    async def files_list(self, _conn, params):
        root = safe_path(params.get("root"))
        rel = params.get("rel") if isinstance(params.get("rel"), str) else ""
        folder = safe_path(os.path.join(str(root), rel)) if rel else root
        if not _under(str(folder), str(root)):
            raise rpc.RpcError("refuse", "Chemin refusé.")
        hide_ignored = params.get("hide_ignored") is True

        def work():
            marks = file_tree.git_marks(str(root))
            out = []
            try:
                items = list(os.scandir(folder))
            except OSError:
                raise rpc.RpcError("introuvable", "Dossier illisible.") from None
            for e in items[:MAX_LIST]:
                if e.name == ".git":
                    continue
                relpath = os.path.relpath(e.path, root)
                out.append({"name": e.name, "path": relpath, "dir": e.is_dir(follow_symlinks=False),
                            "mark": marks.get(relpath, "")})
            if hide_ignored and out:    # `hide_ignored` : sans ce que git ignore (bureau)
                probe = {e["path"] + ("/" if e["dir"] else ""): e for e in out}
                hidden = file_tree.ignored(str(root), probe)
                out = [e for p, e in probe.items() if p not in hidden]
            out.sort(key=lambda x: (not x["dir"], x["name"].lower()))
            return {"entries": out, "truncated": len(items) > MAX_LIST}
        return await asyncio.to_thread(work)

    async def files_read(self, _conn, params):
        path = safe_read_path(params.get("path"))

        def work():
            k = file_tree.kind(path)
            if k == "missing":
                raise rpc.RpcError("introuvable", "Fichier introuvable.")
            out = {"kind": k, "stamp": _stamp(path)}
            if k == "text":
                out["text"], out["encoding"] = file_tree.read_text(path)
            return out
        return await asyncio.to_thread(work)

    async def files_image(self, _conn, params):
        path = safe_read_path(params.get("path"))
        mime = IMAGE_MIME.get(path.suffix.lower())

        def work():
            if mime is None or not path.is_file():
                raise rpc.RpcError("invalide", "Ce fichier n'est pas une image.")
            if path.stat().st_size > MAX_IMAGE:
                raise rpc.RpcError("trop_gros", "Image trop grosse pour être affichée (5 Mo au plus).")
            return {"mime": mime, "data": base64.b64encode(path.read_bytes()).decode("ascii")}
        return await asyncio.to_thread(work)

    async def files_search(self, _conn, params):
        root = safe_path(params.get("root"))
        query = params.get("query") if isinstance(params.get("query"), str) else ""
        needle = query.strip().lower()

        def work():
            out, truncated, seen = [], False, 0
            deadline = time.monotonic() + SCAN_SECONDS
            for folder, dirs, files in os.walk(root):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for name, is_dir in [(d, True) for d in dirs] + [(f, False) for f in sorted(files)]:
                    seen += 1
                    if needle in name.lower():
                        if len(out) >= MAX_SEARCH:
                            return {"entries": out, "truncated": True}
                        out.append({"name": name, "dir": is_dir,
                                    "path": os.path.relpath(os.path.join(folder, name), root)})
                if seen > MAX_VISITED or time.monotonic() > deadline:
                    truncated = True
                    break
            return {"entries": out, "truncated": truncated}
        if not needle:
            return {"entries": [], "truncated": False}
        return await asyncio.to_thread(work)

    async def search_all(self, _conn, params):
        """Recherche dans le texte de toutes les conversations (bornée en temps et en nombre)."""
        query = params.get("query") if isinstance(params.get("query"), str) else ""
        if len(query) > 200:
            raise rpc.RpcError("invalide", "Recherche trop longue.")
        limit = params.get("limit")
        limit = min(limit, 200) if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else conv_search.LIMIT
        project = params.get("cwd") if isinstance(params.get("cwd"), str) and params.get("cwd") else None
        return await asyncio.to_thread(conv_search.search_all, query, limit=limit, project=project)

    async def files_write(self, _conn, params):
        path = safe_path(params.get("path"))
        text, stamp = params.get("text"), params.get("stamp")
        if not isinstance(text, str):
            raise rpc.RpcError("invalide", "Texte manquant.")

        def work():
            if path.exists():
                if not isinstance(stamp, list) or _stamp(path) != stamp:
                    raise rpc.RpcError("conflit", "Le fichier a changé depuis son ouverture.")
            file_tree.save(path, text)
            return {"stamp": _stamp(path)}
        return await asyncio.to_thread(work)

    # ---- feuille de route ------------------------------------------------------------

    async def roadmap_read(self, _conn, params):
        cwd = safe_path(params.get("cwd"))

        def work():
            path = roadmap.find(cwd)
            if path is None:
                return {"path": None, "phases": [], "title": ""}
            rm = roadmap.parse(path.read_text(encoding="utf-8", errors="replace"), path)
            done = path.parent / "docs" / "ROADMAP-fait.md"     # archive des phases terminées, si elle existe
            archive = []
            if done.is_file():
                try:
                    old = roadmap.parse(done.read_text(encoding="utf-8", errors="replace"), done)
                    archive = [{"title": p.title, "total": p.total} for p in old.phases]
                except OSError:
                    archive = []
            return {"path": str(path), "title": rm.title, "phases": _plain(rm.phases), "archive": archive}
        return await asyncio.to_thread(work)

    async def roadmap_toggle(self, _conn, params):
        """Coche ou décoche la case `line` de texte `text`. `done` (facultatif) : l'état voulu ;
        si la case y est déjà (autre appareil, double envoi), rien ne change : `changed` faux."""
        path = safe_path(params.get("path"))
        line, text, done = params.get("line"), params.get("text"), params.get("done")
        if not isinstance(line, int) or not isinstance(text, str) or not isinstance(done, (bool, type(None))):
            raise rpc.RpcError("invalide", "Case invalide.")

        def work():
            if done is not None:
                try:
                    content = path.read_bytes().decode("utf-8", errors="surrogateescape")
                except OSError:
                    return None
                task = next((t for p in roadmap.parse(content, path).phases for t in p.tasks
                             if t.line == line), None)
                if task is None or task.text != text:
                    return None
                if task.done == done:
                    return False
            return True if roadmap.toggle(path, line, text) else None
        changed = await asyncio.to_thread(work)
        if changed is None:
            raise rpc.RpcError("conflit", "La feuille de route a changé : relis-la.")
        return {"changed": changed}

    async def roadmap_task_prompt(self, _conn, params):
        """Message qui demande à Claude de faire une tâche (retrouvée par texte et phase)."""
        path = safe_path(params.get("path"))
        text, phase_title = params.get("text"), params.get("phase")

        def work():
            try:
                rm = roadmap.parse(path.read_text(encoding="utf-8", errors="replace"), path)
            except OSError:
                return None
            task = roadmap.locate(rm, text, phase_title)
            phase = next((p for p in rm.phases if p.title == phase_title), None)
            return None if task is None or phase is None else roadmap.task_prompt(task, phase)
        prompt = await asyncio.to_thread(work)
        if prompt is None:
            raise rpc.RpcError("introuvable", "Cette tâche n'existe plus : relis la feuille de route.")
        return {"prompt": prompt}

    # ---- analyse et tâches -----------------------------------------------------------

    async def analysis(self, _conn, params):
        days = params.get("days") if isinstance(params.get("days"), int) else 7
        days = max(1, min(days, 365))

        def work():
            since = time.time() - days * 86400
            rows = transcripts.scan(core.paths().config_dir / "projects", since)
            periods = Store().active_periods(since, time.time())
            report = transcripts.aggregate(rows, periods, days)
            return {**_plain(report), "responses": len(rows)}
        return await asyncio.to_thread(work)

    async def costs_by_project_day(self, _conn, params):
        """Dépenses par projet et par jour, abonnement (équivalent API) et API séparés
        (`costs.by_project_day`) ; `days` : 1 à 365 jours calendaires, 7 par défaut."""
        days = params.get("days")
        days = days if isinstance(days, int) and not isinstance(days, bool) else 7
        days = max(1, min(days, 365))
        # relire les journaux prend plusieurs secondes : résultat gardé 5 min par durée
        # (l'accueil en tire sa courbe des 7 jours à chaque rafraîchissement)
        cache = self.__dict__.setdefault("_costs_cache", {})
        hit = cache.get(days)
        if hit and time.monotonic() - hit[0] < 300 and not params.get("refresh"):
            return hit[1]
        r = await asyncio.to_thread(costs.by_project_day, core.paths().config_dir / "projects", days)
        cache[days] = (time.monotonic(), r)
        return r

    async def tasks_list(self, _conn, _params):
        return {"tasks": _plain(await asyncio.to_thread(tasks.all))}

    async def tasks_add(self, _conn, params):
        cwd = safe_path(params.get("cwd"))
        extra, info = None, params.get("roadmap")
        if isinstance(info, dict) and all(isinstance(info.get(k), str) for k in ("path", "text", "phase")):
            extra = {"roadmap": {"path": str(safe_path(info["path"])), "text": info["text"], "phase": info["phase"]}}
        # répétition : None, "daily" ou une liste de jours (0 = lundi), validée par tasks.normalize_repeat
        repeat = params.get("repeat")
        if not (repeat is None or isinstance(repeat, str)
                or (isinstance(repeat, list) and len(repeat) <= 7
                    and all(isinstance(d, (int, str)) and not isinstance(d, bool) for d in repeat))):
            raise rpc.RpcError("invalide", "répétition invalide")
        try:
            task = await asyncio.to_thread(tasks.add, params.get("message") or "", str(cwd),
                                           params.get("model"), params.get("rights") or tasks.DEFAULT_RIGHTS,
                                           params.get("when") or "quota", None, None, extra, repeat=repeat)
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None
        return {"task": _plain(task)}

    async def tasks_cancel(self, _conn, params):
        try:
            task = await asyncio.to_thread(tasks.cancel, str(params.get("id")))
        except ValueError as e:
            raise rpc.RpcError("invalide", str(e)) from None
        if task is None:
            raise rpc.RpcError("introuvable", "Tâche inconnue.")
        return {"task": _plain(task)}
