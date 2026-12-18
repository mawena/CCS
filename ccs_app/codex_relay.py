"""Secours automatique Claude → Codex (phase 103) : textes de passage entre les deux moteurs.

Un fil Claude ne se reprend pas chez Codex (journaux incompatibles). Quand Claude atteint sa
limite sans compte libre et que « codex » est le premier maillon prêt de la chaîne de secours, le
pont ouvre un nouveau fil Codex et lui envoie `handover()` : le contexte récent de la conversation
Claude, puis la consigne de continuer. Quand un compte Claude se libère, la conversation Claude
d'origine est rouverte et son prochain message commence par `back()` : ce que Codex a fait entre
temps (tiré des événements du pont, `digest()`).
"""

HANDOVER_CHARS = 16000      # contexte Claude transmis à Codex
MESSAGE_CHARS = 2500        # un message long est raccourci (début et fin)
DIGEST_CHARS = 8000         # échanges Codex rapportés à Claude

SHOWN_HANDOVER = "Reprise sur Codex avec le contexte de la conversation Claude."


def _cut(text, limit=MESSAGE_CHARS):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half].rstrip() + "\n[…]\n" + text[-half:].lstrip()


def _join(lines, budget):
    """Garde les dernières lignes qui tiennent dans `budget` caractères (les plus récentes)."""
    out, size = [], 0
    for line in reversed(lines):
        if size + len(line) > budget and out:
            out.append("[… début de la conversation omis …]")
            break
        out.append(line)
        size += len(line) + 2
    return "\n\n".join(reversed(out))


def _get(obj, key):
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def handover(messages, cwd=""):
    """Premier message du fil Codex. `messages` : sortie de `preview.read_messages` (`Message` ou
    dicts : `role` user, assistant, tool, note ; `text` ; `tool` avec name et target)."""
    lines = []
    for m in messages or ():
        role, text = _get(m, "role"), _get(m, "text") or ""
        if role == "user" and text.strip():
            lines.append("Charles : " + _cut(text))
        elif role == "assistant" and text.strip():
            lines.append("Claude : " + _cut(text))
        elif role == "tool":
            tool = _get(m, "tool")
            name, target = _get(tool, "name") or "", _get(tool, "target") or ""
            if name:
                lines.append(f"(outil {name}{' ' + target if target else ''})")
    context = _join(lines, HANDOVER_CHARS) or "(conversation vide)"
    where = f" dans {cwd}" if cwd else ""
    return ("Tu reprends une conversation menée jusqu'ici par Claude (Claude Code)" + where +
            ". Claude a atteint sa limite d'usage : continue la tâche en cours là où elle s'est "
            "arrêtée, sans refaire ce qui est déjà fait. Les fichiers du projet sont dans l'état "
            "où Claude les a laissés. Si la tâche était finie, résume brièvement où on en est et "
            "attends la suite.\n\n--- Conversation précédente (la plus récente en bas) ---\n\n"
            + context + "\n\n--- Fin ---")


def digest(items, since_seq):
    """Échanges du fil Codex depuis le passage : messages de Charles et réponses de Codex, tirés
    du tampon du pont (`{"seq", "event": {type, …}}`)."""
    lines = []
    for item in items or ():
        if not isinstance(item, dict) or (item.get("seq") or 0) <= since_seq:
            continue
        ev = item.get("event") or {}
        kind, text = ev.get("type"), ev.get("text") or ""
        if kind == "UserSent" and text.strip() and text != SHOWN_HANDOVER:
            lines.append("Charles : " + _cut(text))
        elif kind == "AssistantText" and not ev.get("parent_id") and text.strip():
            lines.append("Codex : " + _cut(text))
        elif kind == "ToolUse" and not ev.get("parent_id") and ev.get("name"):
            lines.append(f"(outil {ev['name']})")
    return _join(lines, DIGEST_CHARS)


def back(digest_text):
    """Préfixe du premier message renvoyé à Claude après le secours."""
    body = digest_text or "(rien d'autre que la reprise)"
    return ("[Pendant ta limite d'usage, la conversation a continué sur Codex (ChatGPT). Ce qui "
            "s'est passé, pour reprendre le fil — les fichiers ont pu changer :]\n\n" + body +
            "\n\n[Fin du passage sur Codex. Message de Charles :]\n\n")
