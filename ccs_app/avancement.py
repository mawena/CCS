"""Avancement des sessions : % de la tâche en cours et % du travail global.

Claude l'annonce lui-même dans un chat de CCS en lançant `ccs chat avancement <tâche> [global]
[libellé]` (consigne `HINT`, réglage `chat.progress`). La commande ne fait rien d'autre que
répondre : CCS relit l'appel dans le journal de la conversation (la fin seulement, en cache
tant que le fichier ne change pas). Sans annonce, la dernière liste de tâches (TodoWrite)
donne le % de la tâche : faites / total.
"""

import json
import os
import re
import shlex
import threading

TAIL_BYTES = 512 * 1024
LABEL_MAX = 80
WORDS = ("avancement", "progress")

HINT = (
    "Avancement : ce chat tourne dans CCS, qui affiche l'avancement de ta session. Quand tu "
    "travailles sur une tâche longue (une dizaine d'appels d'outils ou plus), annonce-le en "
    "lançant (outil Bash) `ccs chat avancement <tâche> <global> \"<libellé court>\"` : <tâche> "
    "= % fait de la tâche en cours, <global> = % fait de tout le travail demandé (par exemple "
    "la phase de la feuille de route), des entiers de 0 à 100. Trois fois au plus par tâche : "
    "au début, au milieu et à la fin (100), et de préférence dans la même commande qu'un autre "
    "appel Bash (chaque appel d'outil renvoie tout le contexte au modèle). Une estimation "
    "honnête suffit ; pas pour une simple question ni une petite retouche."
)

_cache = {}
_lock = threading.Lock()


def setting():
    """Réglage `chat.progress` (vrai par défaut)."""
    try:
        from . import settings
        value = (settings.load_settings().get("chat") or {}).get("progress", True)
    except Exception:   # réglages illisibles : la valeur par défaut
        return True
    return value if isinstance(value, bool) else True


def _percent(text):
    m = re.fullmatch(r"(\d{1,3})\s*%?", text or "")
    if not m or int(m.group(1)) > 100:
        return None
    return int(m.group(1))


def parse_args(words):
    """[tâche, global?, libellé…] → {task, overall, label} ; ValueError si <tâche> n'est pas un %."""
    words = list(words or [])
    task = _percent(words[0]) if words else None
    if task is None:
        raise ValueError("pourcentage de la tâche attendu (0 à 100)")
    overall = _percent(words[1]) if len(words) > 1 else None
    rest = words[2:] if overall is not None else words[1:]
    label = " ".join(rest).strip()[:LABEL_MAX]
    return {"task": task, "overall": overall, "label": label}


_OPS = set("();<>|&")


def _words(line):
    """Mots d'une ligne de shell ; opérateurs et redirections (`|`, `;`, `&&`, `>`, `2>&1`)
    deviennent des mots à part, ce qui est entre guillemets reste entier."""
    lex = shlex.shlex(line, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


def _is_op(word):
    return bool(word) and set(word) <= _OPS


def parse_command(command):
    """Commande Bash → l'annonce qu'elle contient (la dernière), ou None."""
    if not isinstance(command, str) or "ccs" not in command:
        return None
    found = None
    for line in command.split("\n"):
        try:
            words = _words(line)
        except ValueError:
            continue
        for i in range(len(words) - 2):
            if os.path.basename(words[i]) == "ccs" and words[i + 1] == "chat" and words[i + 2] in WORDS:
                args = []
                for w in words[i + 3:]:
                    if _is_op(w):
                        break
                    args.append(w)
                if args and args[-1].isdigit() and words[i + 3 + len(args):][:1] and \
                        words[i + 3 + len(args)].startswith((">", "<")) and len(args) > 3:
                    args.pop()                  # `2>&1` : le 2 colle à la redirection
                try:
                    found = parse_args(args)
                except ValueError:
                    pass
    return found


def _todo_progress(inp):
    todos = [t for t in (inp or {}).get("todos") or [] if isinstance(t, dict)]
    if not todos:
        return None
    done = sum(1 for t in todos if t.get("status") == "completed")
    current = next((t for t in todos if t.get("status") == "in_progress"), None)
    label = (current or {}).get("activeForm") or (current or {}).get("content") or ""
    return {"task": round(100 * done / len(todos)), "overall": None,
            "label": str(label)[:LABEL_MAX], "source": "todo"}


def _scan(path):
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(0, size - TAIL_BYTES))
        raw = f.read()
    said = todo = None
    for line in raw.split(b"\n"):
        if b'"tool_use"' not in line or (b"TodoWrite" not in line and b"ccs" not in line):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        content = ((d.get("message") or {}) if isinstance(d, dict) else {}).get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict) or b.get("type") != "tool_use":
                continue
            inp = b.get("input") if isinstance(b.get("input"), dict) else {}
            if b.get("name") == "Bash":
                p = parse_command(inp.get("command"))
                if p:
                    said, todo = dict(p, source="ccs", at=d.get("timestamp")), None
            elif b.get("name") == "TodoWrite":
                todo = _todo_progress(inp)
    if said and todo:                   # liste de tâches plus récente : elle donne la tâche
        return dict(said, task=todo["task"], label=todo["label"] or said["label"])
    return said or todo


def read(path):
    """Avancement de la conversation de ce journal : {task, overall, label, source} ou None."""
    if not path:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    with _lock:
        hit = _cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    try:
        value = _scan(path)
    except OSError:
        return None
    with _lock:
        if len(_cache) > 500:
            _cache.clear()
        _cache[path] = (key, value)
    return value
