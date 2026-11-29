"""Recherche dans le texte de toutes les conversations (~/.claude/projects/*/*.jsonl).

`conversations.search` ne regarde que les titres et les demandes gardées dans l'index ; ici
chaque message (demandes et réponses de Claude, pas les sorties d'outils) est relu. Chaque mot
doit apparaître dans le même message, sans tenir compte des accents ni de la casse. Les
conversations sont lues de la plus récente à la plus ancienne, avec un temps et un nombre de
résultats bornés : au-delà, la réponse est marquée partielle.
"""

import json
import time
import unicodedata

from . import conversations

LIMIT = 50              # messages trouvés au plus
PER_CONV = 3            # messages gardés au plus par conversation
SECONDS = 4.0           # temps de lecture au plus
CONTEXT = 70            # caractères gardés de part et d'autre du premier mot trouvé
MIN_QUERY = 2
MAX_LINE = 2_000_000    # ligne plus longue (image en base64…) : ignorée


def _fold_map(text):
    """Texte replié (sans accents ni casse) et, pour chacun de ses caractères, sa position dans
    le texte d'origine : les extraits et les surlignages tombent juste même si « ß » devient « ss »."""
    out, where = [], []
    for i, ch in enumerate(text):
        f = "".join(c for c in unicodedata.normalize("NFKD", ch.casefold()) if not unicodedata.combining(c))
        out.append(f)
        where.extend([i] * len(f))
    return "".join(out), where


def message_text(d):
    """(rôle, texte) d'une ligne de journal, ou None : demandes tapées (sans contexte injecté) et
    réponses de Claude ; les résultats d'outils et les messages de sous-agents ne comptent pas."""
    kind = d.get("type")
    if d.get("isSidechain") or d.get("isMeta"):
        return None
    if kind == "user":
        text = conversations.prompt_text(d)
        return ("user", text) if text else None
    if kind == "assistant":
        content = (d.get("message") or {}).get("content")
        if isinstance(content, str):
            parts = [content]
        else:
            parts = [c.get("text") for c in content or [] if isinstance(c, dict) and c.get("type") == "text"]
        text = "\n".join(p for p in parts if isinstance(p, str) and p.strip()).strip()
        return ("assistant", text) if text else None
    return None


def message_id(d):
    """Identifiant du message tel que le fil web le connaît (chat.js jumpTo) : l'uuid de la ligne
    pour une demande, l'identifiant de la réponse (message.id) pour Claude."""
    if d.get("type") == "assistant":
        return str((d.get("message") or {}).get("id") or "")
    return str(d.get("uuid") or "")


def excerpt(text, words):
    """(extrait, [[début, fin]…]) : le passage autour du premier mot trouvé, d'une ligne, et la
    place de chaque mot dans cet extrait. None si un mot manque."""
    folded, where = _fold_map(text)
    found = []
    for w in words:
        at = folded.find(w)
        if at < 0:
            return None
        found.append(at)
    first = min(found)
    lo = max(0, where[first] - CONTEXT)
    hi = min(len(text), where[first] + CONTEXT * 2)
    piece = text[lo:hi]
    # une ligne : les blancs deviennent des espaces (même longueur, les positions restent justes)
    piece = "".join(" " if c.isspace() else c for c in piece)
    lead = "…" if lo > 0 else ""
    tail = "…" if hi < len(text) else ""
    marks = []
    pf, pw = _fold_map(piece)
    for w in words:
        start = 0
        while True:
            at = pf.find(w, start)
            if at < 0:
                break
            end = pw[at + len(w) - 1] + 1
            marks.append([pw[at] + len(lead), end + len(lead)])
            start = at + len(w)
    marks.sort()
    merged = []
    for s, e in marks:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return lead + piece + tail, merged


def _search_file(path, words, room):
    hits = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if len(line) > MAX_LINE:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                m = message_text(d)
                if not m:
                    continue
                cut = excerpt(m[1], words)
                if cut:
                    hits.append({"role": m[0], "excerpt": cut[0], "marks": cut[1], "msg_id": message_id(d),
                                 "at": conversations._ts(d.get("timestamp"))})
    except OSError:
        return []
    # les derniers messages d'abord : ce qu'on cherche est le plus souvent récent
    return hits[::-1][:room]


def search_all(query, convs=None, limit=LIMIT, seconds=SECONDS, project=None, clock=time.monotonic):
    """{"results": [{session_id, cwd, title, path, updated_at, hits: […]}], "count", "partial",
    "scanned"} ; `hits` : rôle, extrait, marques [début, fin], msg_id et heure du message."""
    words = conversations.fold(query or "").split()
    if len("".join(words)) < MIN_QUERY:
        return {"results": [], "count": 0, "partial": False, "scanned": 0}
    if convs is None:
        convs = conversations.scan(archived=False)
    deadline = clock() + max(0.1, float(seconds))
    out, count, scanned, partial = [], 0, 0, False
    for c in convs:
        if project and c.cwd != project:
            continue
        if count >= limit or clock() > deadline:
            partial = True
            break
        scanned += 1
        hits = _search_file(c.path, words, min(PER_CONV, limit - count))
        if hits:
            count += len(hits)
            out.append({"session_id": c.session_id, "cwd": c.cwd, "title": c.title, "path": c.path,
                        "updated_at": c.updated_at, "hits": hits})
    return {"results": out, "count": count, "partial": partial, "scanned": scanned}
