"""Fil d'un chat : événements du pont → liste de messages à afficher (sans Qt, donc testable).

Même logique que `web/chat.js` : le texte arrive par morceaux, les outils qui se suivent se
rangent dans un groupe, les autorisations disparaissent une fois réglées sur n'importe quel appareil."""

import json

from . import rendu

TOOLS = {"Read": "Lecture", "Edit": "Modification", "MultiEdit": "Modification", "Write": "Écriture",
         "Bash": "Commande", "Grep": "Recherche", "Glob": "Fichiers", "WebFetch": "Page web",
         "WebSearch": "Recherche web", "Task": "Sous-agent", "Agent": "Sous-agent", "TodoWrite": "Tâches",
         "Skill": "Skill", "AskUserQuestion": "Question"}
ICONS = {"Read": "file-text", "Edit": "file-pen", "MultiEdit": "file-pen", "Write": "file-pen",
         "Bash": "terminal", "Grep": "search", "Glob": "folder-search", "WebFetch": "globe",
         "WebSearch": "globe", "Task": "bot", "Agent": "bot", "TodoWrite": "list-checks", "Skill": "sparkles"}
STATES = {"busy": "travaille…", "starting": "Démarrage…", "permission": "Attend ta réponse",
          "suspended": "En veille"}
MAX_TEXT = 20000          # sortie d'outil affichée ; au-delà, le début suffit


def _first(value):
    return value.split("\n")[0] if isinstance(value, str) else ""


def target(name, args):
    a = args if isinstance(args, dict) else {}
    if name == "Bash":
        return _first(a.get("command"))
    if name in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit"):
        return a.get("file_path") or a.get("notebook_path") or ""
    if name in ("Grep", "Glob"):
        return str(a.get("pattern") or "") + (f" dans {a['path']}" if a.get("path") else "")
    if name == "WebFetch":
        return a.get("url") or ""
    if name == "WebSearch":
        return a.get("query") or ""
    if name in ("Task", "Agent"):
        return a.get("description") or _first(a.get("prompt"))
    if name == "Skill":
        return a.get("skill") or ""
    return _first(next((v for v in a.values() if isinstance(v, str) and v.strip()), ""))


def detail(name, args):
    """Contenu déplié d'un outil : lignes {signe, texte} pour une modification, texte sinon."""
    a = args if isinstance(args, dict) else {}
    edits = a.get("edits") if isinstance(a.get("edits"), list) else [a]
    if name in ("Edit", "MultiEdit"):
        out = []
        for e in edits:
            if not isinstance(e, dict):
                continue
            out += [{"signe": "-", "texte": x} for x in str(e.get("old_string") or "").split("\n")]
            out += [{"signe": "+", "texte": x} for x in str(e.get("new_string") or "").split("\n")]
        return "", out[:400]
    if name == "Write":
        return "", [{"signe": "+", "texte": x} for x in str(a.get("content") or "").split("\n")][:400]
    if name == "Bash":
        return str(a.get("command") or "")[:MAX_TEXT], []
    return json.dumps(a, ensure_ascii=False, indent=2)[:MAX_TEXT] if a else "", []


class Fil:
    """`on(op, index)` : "insert", "change", "remove" ou "reset"."""

    def __init__(self, on=lambda *_: None):
        self.on = on
        self.clear()

    def clear(self):
        self.items, self.seq = [], 0
        self.texts, self.tools, self.perms = {}, {}, {}
        self.dirty, self.own = set(), set()
        self.state, self.session_id = "starting", None
        self.context, self.todos, self.models = None, [], []
        self.options = {}
        self.on("reset", 0)

    # ---- liste ------------------------------------------------------------------------------

    def _index(self, item):
        return next((i for i in range(len(self.items) - 1, -1, -1) if self.items[i] is item), -1)

    def _changed(self, item):
        i = self._index(item)
        if i >= 0:
            self.on("change", i)

    def add(self, item, at=None):
        at = len(self.items) if at is None else at
        self.items.insert(at, item)
        self.on("insert", at)
        return item

    def drop(self, item):
        i = self._index(item)
        if i >= 0:
            del self.items[i]
            self.on("remove", i)

    def notice(self, text, level="info"):
        return self.add({"genre": "note", "texte": text, "niveau": level})

    def user(self, text, ts=None, images=0, uid=""):
        return self.add({"genre": "moi", "texte": text, "ts": ts, "images": images or 0, "uid": uid})

    # ---- texte de Claude ----------------------------------------------------------------------

    def _text(self, mid, text, final, ts):
        item = self.texts.get(mid)
        if item is None:
            item = self.add({"genre": "claude", "texte": text, "blocs": [], "ts": ts})
            self.texts[mid] = item
        item["texte"] = text
        self.dirty.add(mid)
        if final:
            self.flush()

    def flush(self):
        """Redessine les textes reçus depuis le dernier passage (appelé à intervalle régulier)."""
        for mid in list(self.dirty):
            item = self.texts.get(mid)
            if item is not None:
                item["blocs"] = rendu.blocks(item["texte"])
                self._changed(item)
        self.dirty.clear()

    # ---- outils -------------------------------------------------------------------------------

    @staticmethod
    def _tool(name, args, result="", error=False, done=False, where=None):
        body, diff = detail(name, args)
        return {"nom": TOOLS.get(name, name), "icone": ICONS.get(name, "wrench"),
                "cible": target(name, args) if where is None else where, "corps": body, "diff": diff,
                "resultat": (result or "")[:MAX_TEXT], "erreur": bool(error), "fini": bool(done)}

    def _add_tool(self, tool, at=None):
        near = len(self.items) - 1 if at is None else at - 1
        last = self.items[near] if 0 <= near < len(self.items) else None
        if last is not None and last["genre"] == "outils":
            last["outils"].append(tool)
            self.on("change", near)
            return last
        return self.add({"genre": "outils", "outils": [tool]}, at)

    # ---- événements ---------------------------------------------------------------------------

    def receive(self, item):
        """Rend le type de l'événement appliqué, ou None s'il était déjà connu."""
        seq = item.get("seq") or 0
        if seq:
            if seq <= self.seq:
                return None
            self.seq = seq
        ev, ts = item.get("event") or {}, item.get("ts")
        kind = ev.get("type")
        if ev.get("parent_id") and kind in ("TextDelta", "AssistantText", "ToolUse", "ToolResult"):
            return kind                       # travail d'un sous-agent : sa carte suffit
        handler = getattr(self, f"_on_{kind}", None)
        if handler:
            handler(ev, ts)
        return kind

    def _on_Init(self, ev, _ts):
        self.session_id = ev.get("session_id") or self.session_id

    def _on_Hello(self, ev, _ts):
        self.models = [[m[0], (m[1] if len(m) > 1 else "") or m[0]] if isinstance(m, (list, tuple)) else [m, m]
                       for m in ev.get("models") or [] if m]

    def _on_Status(self, ev, _ts):
        mode = ev.get("permission_mode")
        if mode:
            self.options["rights"] = "manual" if mode == "default" else mode

    def _on_LocalCommand(self, ev, _ts):
        if ev.get("text"):
            self.notice(ev["text"])

    def _on_TextDelta(self, ev, ts):
        known = self.texts.get(ev["msg_id"])
        self._text(ev["msg_id"], (known["texte"] if known else "") + ev.get("text", ""), False, ts)

    def _on_AssistantText(self, ev, ts):
        self._text(ev["msg_id"], ev.get("text", ""), True, ts)

    def _on_ToolUse(self, ev, _ts):
        if ev.get("name") == "TodoWrite":
            return
        tool = self._tool(ev.get("name"), ev.get("input"))
        self.tools[ev.get("tool_id")] = (self._add_tool(tool), tool)

    def _on_ToolResult(self, ev, _ts):
        box, tool = self.tools.get(ev.get("tool_id"), (None, None))
        if tool is None:
            return
        tool.update(resultat=str(ev.get("text") or "")[:MAX_TEXT], erreur=bool(ev.get("is_error")), fini=True)
        self._changed(box)

    def _on_TaskNotice(self, ev, _ts):
        box, tool = self.tools.get(ev.get("tool_id"), (None, None))
        if tool is not None:
            tool.update(fini=True, resultat=str(ev.get("summary") or tool["resultat"])[:MAX_TEXT])
            self._changed(box)

    def _on_Todos(self, ev, _ts):
        self.todos = [{"texte": (t.get("activeForm") if t.get("status") == "in_progress" else None)
                       or t.get("content") or "", "etat": t.get("status") or "pending"}
                      for t in ev.get("items") or [] if isinstance(t, dict)]

    def _on_PermissionRequest(self, ev, _ts):
        rid, args = ev.get("request_id"), ev.get("input") or {}
        if ev.get("tool_name") == "AskUserQuestion":
            card = {"genre": "question", "id": rid, "questions": [
                {"question": q.get("question") or "", "multi": bool(q.get("multiSelect")),
                 "options": [{"label": o.get("label") or "", "detail": o.get("description") or ""}
                             for o in q.get("options") or []]} for q in args.get("questions") or []]}
        else:
            card = {"genre": "permission", "id": rid, "nom": ev.get("display_name") or ev.get("tool_name") or "",
                    "cible": (args.get("command") if ev.get("tool_name") == "Bash" else None)
                    or target(ev.get("tool_name"), args) or json.dumps(args, ensure_ascii=False, indent=2),
                    "detail": ev.get("description") or ""}
        self.perms[rid] = self.add(card)

    def _on_PermissionSettled(self, ev, _ts):
        card = self.perms.pop(ev.get("request_id"), None)
        if card is not None:
            self.drop(card)

    def _on_UserSent(self, ev, ts):
        if ev.get("nonce") and ev["nonce"] in self.own:
            self.own.discard(ev["nonce"])
            return
        self.user(ev.get("text") or "", ts, ev.get("images") or 0, ev.get("uuid") or "")

    def _on_TurnResult(self, ev, _ts):
        self.flush()
        usage = ev.get("usage") or {}
        if usage.get("context"):
            self.context = {**(self.context or {}), "total": usage["context"]}
        if ev.get("interrupted"):
            self.notice("Arrêté.")
        elif ev.get("is_limit"):
            self.notice("Limite d'usage atteinte : "
                        + (ev.get("text") or "attends la fin de la période ou change de compte."), "warning")
        elif not ev.get("ok"):
            self.notice(ev.get("text") or "Claude n'a pas pu finir sa réponse.", "error")
        for card in list(self.perms.values()):
            self.drop(card)
        self.perms.clear()

    def _on_Compacted(self, _ev, _ts):
        self.notice("Conversation compactée.")

    def _on_ConversationReset(self, _ev, _ts):
        self.todos, self.context = [], None
        self.add({"genre": "separateur", "texte": "Nouvelle conversation"})

    def _on_Notice(self, ev, _ts):
        self.notice(ev.get("text") or "", ev.get("kind") if ev.get("kind") in ("warning", "error") else "info")

    def _on_Retrying(self, ev, _ts):
        self.notice(f"Nouvel essai ({ev.get('attempt')}) dans {round(ev.get('delay_s') or 0)} s…", "warning")

    def _on_CacheExpired(self, ev, _ts):
        self.notice(ev.get("text") or "Cache expiré.", "warning")

    def _on_OptionRefused(self, ev, _ts):
        self.notice(f"Réglage refusé ({ev.get('what')}) : {ev.get('error')}", "warning")

    def _on_UnhandledRequest(self, ev, _ts):
        self.notice(f"Demande non prise en charge : {ev.get('subtype')}", "warning")

    def _on_StateChanged(self, ev, _ts):
        self.state = ev.get("state") or self.state

    def _on_ContextUsage(self, ev, _ts):
        self.context = {"pct": ev.get("percentage"), "total": ev.get("total")}

    def _on_ProcessExited(self, ev, _ts):
        if not ev.get("requested") and ev.get("code"):
            self.notice(f"Claude s'est arrêté (code {ev['code']}).", "error")

    # ---- conversation reprise -------------------------------------------------------------------

    def history(self, messages):
        """Messages du journal, placés au-dessus de ce qui est déjà affiché."""
        old, self.items = self.items, []
        silent, self.on = self.on, lambda *_: None
        try:
            for m in messages:
                role, text = m.get("role"), m.get("text") or ""
                if role == "user":
                    self.user(text, m.get("ts"), m.get("images") or 0, m.get("uuid") or "")
                elif role == "assistant":
                    self.add({"genre": "claude", "texte": text, "blocs": rendu.blocks(text), "ts": m.get("ts")})
                elif role == "tool" and m.get("tool"):
                    t = m["tool"]
                    self._add_tool(self._tool(t.get("name") or "", {}, t.get("result"), t.get("is_error"), True,
                                              t.get("target") or ""))
                elif text:
                    self.notice(text)
        finally:
            self.on = silent
        self.items += old
        self.on("reset", 0)


def status(state, who="Claude"):
    text = STATES.get(state, "")
    return f"{who} {text}" if state == "busy" else text
