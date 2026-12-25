"""Recherche globale (phase 110) sur **cette** machine : conversations (`conv_search`), fichiers
des projets (noms, puis contenu) et résultats des tâches. Les autres machines sont interrogées une
par une par le pont (`machines.search`).

Tout est borné : temps, nombre de résultats, taille et nombre des fichiers lus. Les projets sont
les dossiers des conversations et ceux ajoutés à la main. Dans un dépôt git la liste des fichiers
vient de git (`.gitignore` respecté) ; ailleurs, les motifs simples des `.gitignore` sont suivis.
Le contenu des fichiers sensibles (`.env`, clés, jetons, identifiants, coffre) n'est jamais lu,
et toute ligne montrée passe par `redact`.
"""

import fnmatch
import os
import stat
import subprocess
import time

from . import conv_search, conversations, distant_jobs, project_list, redact, task_runner, tasks

MIN_QUERY = conv_search.MIN_QUERY
MAX_QUERY = 200
MAX_PROJECTS = 40
MAX_FILES = 20000            # fichiers listés par projet
MAX_NAMES = 40               # résultats par nom
MAX_CONTENT = 40             # résultats par contenu
PER_FILE = 3
MAX_FILE_BYTES = 512 * 1024
MAX_TASKS = 20
TAIL_BYTES = 200_000         # fin des journaux de tâches
MAX_DETAIL_LINES = 300
FILES_SECONDS = 5.0
NAMES_SHARE = 0.4            # part du temps réservée au parcours des noms
TASKS_SECONDS = 2.0
GIT_TIMEOUT = 3

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".gradle", ".dart_tool",
             "target", "Pods", "DerivedData", ".cache", ".next"}
SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".kube", ".docker", ".azure", ".password-store", "secrets",
               ".secrets", ".claude-accounts", ".codex", ".modal"}
SECRET_PATHS = (".config/ccs", ".config/rclone", ".config/gcloud", ".config/gh", ".config/hostinger",
                ".config/mailcow", ".config/ricochet", ".local/state/ccs")
SECRET_NAMES = {".netrc", ".npmrc", ".pypirc", ".git-credentials", ".htpasswd", ".pgpass", ".my.cnf",
                "auth.json", "credentials", ".credentials.json", "wp-config.php", "key.properties",
                "local.properties", "google-services.json", "googleservice-info.plist",
                ".modal.toml", "authorized_keys"}
SECRET_EXTS = {".pem", ".key", ".p12", ".pfx", ".p8", ".jks", ".keystore", ".kdbx", ".gpg", ".asc",
               ".vault", ".tfstate", ".tfvars", ".ovpn", ".ppk", ".mobileprovision", ".env", ".secret"}
SECRET_WORDS = ("credential", "secret", "password", "passwd", "token", "jeton", "coffre", "apikey",
                "api-key", "api_key", "mdp", "service-account", "serviceaccount", "id_rsa",
                "id_ed25519", "id_ecdsa", "id_dsa")
# du code ou de la documentation qui *parle* de jetons reste cherchable (ses lignes sont masquées)
CODE_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".swift", ".kt", ".java", ".go",
             ".rs", ".c", ".h", ".cpp", ".dart", ".php", ".rb", ".md", ".html", ".css", ".vue"}
BINARY_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".xz", ".zst",
               ".tar", ".deb", ".apk", ".ipa", ".so", ".o", ".a", ".class", ".jar", ".pyc", ".woff",
               ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".webm", ".ogg", ".wav", ".db", ".sqlite",
               ".bin", ".exe", ".dll"}


def words_of(query):
    words = conversations.fold(query or "").split()
    return words if len("".join(words)) >= MIN_QUERY else []


def sensitive(path):
    """Vrai si le contenu de ce fichier ne doit jamais être lu ni montré."""
    path = str(path).replace(os.sep, "/")
    parts = [p.lower() for p in path.split("/") if p]
    if not parts:
        return True
    name, dirs = parts[-1], parts[:-1]
    joined = "/" + "/".join(dirs) + "/"
    if any(d in SECRET_DIRS for d in dirs) or any(f"/{p}/" in joined for p in SECRET_PATHS):
        return True
    ext = os.path.splitext(name)[1]
    if name in SECRET_NAMES or name.startswith(".env") or ext in SECRET_EXTS:
        return True
    return ext not in CODE_EXTS and any(w in name for w in SECRET_WORDS)


def projects(convs, home, allowed=None):
    """Dossiers de projets à parcourir, les plus récents d'abord. Jamais le dossier personnel
    entier, la racine ni un dossier de secrets ; un dossier contenu dans un autre déjà retenu
    n'est pas parcouru deux fois."""
    added, removed = project_list.load()
    cwds = list(dict.fromkeys([c.cwd for c in convs if c.cwd]))
    out = []
    home = os.path.realpath(home)
    for cwd in sorted(added, key=added.get, reverse=True) + cwds:
        if cwd in removed and cwd not in added:
            continue
        real = os.path.realpath(cwd)
        if (real == home or home.startswith(real.rstrip("/") + "/") or not os.path.isdir(real)
                or (allowed is not None and not allowed(real)) or sensitive(real + "/x")):
            continue
        if any(real == p or real.startswith(p + "/") for p in out):
            continue
        out = [p for p in out if not p.startswith(real + "/")]
        out.append(real)
        if len(out) >= MAX_PROJECTS:
            break
    return out


def _git_files(root):
    try:
        r = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard"], capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p]


def _ignore_rules(folder, base):
    rules = []
    try:
        with open(os.path.join(folder, ".gitignore"), encoding="utf-8", errors="replace") as f:
            for raw in f.read(64 * 1024).splitlines():
                pat = raw.strip()
                if pat and not pat.startswith(("#", "!")):
                    rules.append((base, pat.rstrip("/"), pat.endswith("/")))
    except OSError:
        pass
    return rules


def _is_ignored(rel, is_dir, rules):
    for base, pat, only_dir in rules:
        if only_dir and not is_dir:
            continue
        if base and not rel.startswith(base + "/"):
            continue
        local = rel[len(base) + 1:] if base else rel
        target = local if "/" in pat else local.rsplit("/", 1)[-1]
        if fnmatch.fnmatch(target, pat.removeprefix("**/").lstrip("/")):
            return True
    return False


def _walk_files(root, deadline):
    """Parcours sans git : les `.gitignore` rencontrés sont suivis (motifs simples)."""
    rules, count = [], 0
    for folder, dirs, files in os.walk(root):
        base = os.path.relpath(folder, root).replace(os.sep, "/")
        base = "" if base == "." else base
        rules += _ignore_rules(folder, base)
        rel = (lambda n: f"{base}/{n}" if base else n)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not _is_ignored(rel(d), True, rules))
        for name in sorted(files):
            if _is_ignored(rel(name), False, rules):
                continue
            yield rel(name)
            count += 1
        if count >= MAX_FILES or time.monotonic() > deadline:
            return


def list_files(root, deadline):
    """Chemins relatifs des fichiers d'un projet, sans les dossiers générés."""
    found = _git_files(root)
    if found is None:
        found = _walk_files(root, deadline)
    out = []
    for rel in found:
        if not any(part in SKIP_DIRS for part in rel.split("/")[:-1]):
            out.append(rel)
            if len(out) >= MAX_FILES:
                break
    return out


def _read_text(root, rel):
    """Texte d'un fichier ordinaire du projet, ou None (lien, binaire, trop gros, sensible)."""
    path = os.path.join(root, rel)
    if os.path.splitext(rel)[1].lower() in BINARY_EXTS or sensitive(path):
        return None
    real = os.path.realpath(path)
    if not real.startswith(root.rstrip("/") + "/") or sensitive(real):
        return None
    try:
        fd = os.open(real, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_FILE_BYTES:
                return None
            data = f.read(MAX_FILE_BYTES + 1)
    except OSError:
        return None
    if b"\0" in data[:8192] or b"PRIVATE KEY-----" in data:
        return None
    return data.decode("utf-8", "replace")


def _fold_fast(text):
    return text.lower() if text.isascii() else conversations.fold(text)


def matching_lines(text, words, limit):
    """[(numéro de ligne, extrait, marques)] des lignes qui contiennent tous les mots, secrets
    masqués avant la comparaison (on ne peut donc pas les deviner en les cherchant)."""
    folded = _fold_fast(text)
    if not all(w in folded for w in words):
        return []
    out = []
    for number, raw in enumerate(text.splitlines(), 1):
        if len(raw) > 4000 or not all(w in _fold_fast(raw) for w in words):
            continue
        cut = conv_search.excerpt(redact.mask(raw).strip(), words)
        if cut:
            out.append((number, cut[0], cut[1]))
            if len(out) >= limit:
                break
    return out


def search_files(words, roots, seconds=FILES_SECONDS, clock=time.monotonic):
    """{"results": [{root, path, name, line?, excerpt?, marks?, match}], "partial"} : d'abord les
    noms (chemin relatif contenant tous les mots), puis le contenu."""
    start = clock()
    deadline = start + seconds
    names, listed, partial = [], [], False
    for root in roots:
        if clock() > start + seconds * NAMES_SHARE:
            partial = True
            break
        files = list_files(root, start + seconds * NAMES_SHARE)
        listed.append((root, files))
        partial = partial or len(files) >= MAX_FILES
        for rel in files:
            if all(w in _fold_fast(rel) for w in words):
                if len(names) >= MAX_NAMES:
                    partial = True
                    break
                names.append({"root": root, "path": rel, "name": rel.rsplit("/", 1)[-1], "match": "name"})
    content = []
    for root, files in listed:
        if len(content) >= MAX_CONTENT:
            partial = True
            break
        for rel in files:
            if clock() > deadline or len(content) >= MAX_CONTENT:
                partial = True
                break
            text = _read_text(root, rel)
            if text is None:
                continue
            for number, excerpt, marks in matching_lines(text, words, min(PER_FILE, MAX_CONTENT - len(content))):
                content.append({"root": root, "path": rel, "name": rel.rsplit("/", 1)[-1], "line": number,
                                "excerpt": excerpt, "marks": marks, "match": "content"})
    return {"results": names + content, "partial": partial}


def _tail(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(f.tell() - TAIL_BYTES, 0))
            return f.read(TAIL_BYTES).decode("utf-8", "replace")
    except OSError:
        return ""


def _task_text(task):
    """(titre, texte) d'une tâche de nuit : message, erreur, note puis journal lisible."""
    journal = [task_runner.readable(line) for line in _tail(tasks.journal_path(task.id)).splitlines()]
    parts = [task.message, task.error or "", task.note or "", *journal]
    return task.message.strip().split("\n")[0], "\n".join(p for p in parts if p)


def _job_text(job):
    parts = [job.get("text"), job.get("why"), distant_jobs.read_log(job["id"], TAIL_BYTES)]
    return job.get("text") or job["id"], "\n".join(str(p) for p in parts if p)


def _entries():
    """(type, id, état, date, dossier, session, fonction texte) des tâches et travaux."""
    for t in tasks.all():
        yield ("task", t.id, t.state, t.finished or t.started or t.created, t.cwd,
               t.session_id, lambda t=t: _task_text(t))
    for j in distant_jobs.list_jobs():
        yield ("job", j["id"], j.get("state"), j.get("ended") or j.get("created"), j.get("cwd"),
               None, lambda j=j: _job_text(j))


def search_tasks(words, seconds=TASKS_SECONDS, clock=time.monotonic):
    deadline = clock() + seconds
    out, partial = [], False
    for kind, ident, state, at, cwd, session, read in sorted(_entries(), key=lambda e: e[3] or 0, reverse=True):
        if len(out) >= MAX_TASKS or clock() > deadline:
            partial = True
            break
        title, text = read()
        title = redact.clip(title, 120)
        hit = {"kind": kind, "id": ident, "title": title, "state": state, "at": at, "cwd": cwd,
               "session_id": session}
        lines = matching_lines(text, words, 1)
        if lines:
            hit["excerpt"], hit["marks"] = lines[0][1], lines[0][2]
        elif not all(w in _fold_fast(title + " " + str(cwd)) for w in words):
            continue
        out.append(hit)
    return {"results": out, "partial": partial}


def task_detail(kind, ident):
    """Texte d'une tâche ou d'un travail trouvé, secrets masqués ; None s'il n'existe plus."""
    for k, i, state, at, cwd, session, read in _entries():
        if k == kind and i == ident:
            title, text = read()
            lines = text.splitlines()[-MAX_DETAIL_LINES:]
            return {"kind": k, "id": i, "title": redact.clip(title, 120), "state": state, "at": at,
                    "cwd": cwd, "session_id": session,
                    "lines": [redact.mask(line[:2000]) for line in lines]}
    return None
