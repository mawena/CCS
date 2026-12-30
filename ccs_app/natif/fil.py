"""Fil d'un chat : événements du pont → liste de messages à afficher (sans Qt, donc testable).

Même logique que `web/chat.js` : le texte arrive par morceaux, les outils qui se suivent se
rangent dans un groupe, le travail d'un sous-agent va dans son propre fil, les autorisations
disparaissent une fois réglées sur n'importe quel appareil."""

import difflib
import json
from urllib.parse import unquote

from .. import chat_quote
from . import rendu

TOOLS = {"Read": "Lecture", "Edit": "Modification", "MultiEdit": "Modification", "Write": "Écriture",
         "Bash": "Commande", "Grep": "Recherche", "Glob": "Fichiers", "WebFetch": "Page web",
         "WebSearch": "Recherche web", "Task": "Sous-agent", "Agent": "Sous-agent", "TodoWrite": "Tâches",
         "Skill": "Skill", "AskUserQuestion": "Question"}
ICONS = {"Read": "file-text", "Edit": "file-pen", "MultiEdit": "file-pen", "Write": "file-pen",
         "Bash": "terminal", "Grep": "search", "Glob": "folder-search", "WebFetch": "globe",
         "WebSearch": "globe", "Task": "bot", "Agent": "bot", "TodoWrite": "list-checks", "Skill": "sparkles"}
AGENTS = ("Task", "Agent")                # outils qui lancent un sous-agent
STATES = {"busy": "travaille…", "starting": "Démarrage…", "permission": "Attend ta réponse",
          "suspended": "En veille"}
MAX_TEXT = 20000          # sortie d'outil affichée ; au-delà, le début suffit
MAX_DIFF = 400
COMPACT_KEEP = 0.2        # part du contexte gardée après `/compact` (comme chat-context.js)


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
    if name in AGENTS:
        return a.get("description") or _first(a.get("prompt"))
    if name == "Skill":
        return a.get("skill") or ""
    return _first(next((v for v in a.values() if isinstance(v, str) and v.strip()), ""))


def _lines(text):
    out = text.split("\n") if isinstance(text, str) and text else []
    return out[:-1] if out and out[-1] == "" else out


def line_diff(before, after):
    """Lignes {signe, texte} : « - » retirée, « + » ajoutée, « » de contexte."""
    a, b, out = _lines(before), _lines(after), []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out += [{"signe": " ", "texte": x} for x in a[i1:i2]]
        else:
            out += [{"signe": "-", "texte": x} for x in a[i1:i2]] + [{"signe": "+", "texte": x} for x in b[j1:j2]]
    return out


def parse_unified(text):
    """Diff unifié du pont → mêmes lignes ; « @ » pour un en-tête de bloc."""
    out = []
    for raw in str(text or "").split("\n"):
        if raw.startswith(("--- ", "+++ ")):
            continue
        if raw.startswith("@@"):
            out.append({"signe": "@", "texte": raw})
        elif raw[:1] in ("+", "-", " "):
            out.append({"signe": raw[0], "texte": raw[1:]})
    return out


def count_lines(diff):
    return {"plus": sum(x["signe"] == "+" for x in diff), "moins": sum(x["signe"] == "-" for x in diff)}


def detail(name, args):
    """Contenu déplié d'un outil : lignes d'un diff pour une modification, texte sinon."""
    a = args if isinstance(args, dict) else {}
    if name == "Edit":
        return "", line_diff(a.get("old_string"), a.get("new_string"))
    if name == "MultiEdit":
        out = []
        for n, e in enumerate(a.get("edits") if isinstance(a.get("edits"), list) else []):
            if n:
                out.append({"signe": "@", "texte": f"modification {n + 1}"})
            if isinstance(e, dict):
                out += line_diff(e.get("old_string"), e.get("new_string"))
        return "", out
    if name == "Write":
        return "", line_diff("", a.get("content"))
    if name == "Bash":
        return str(a.get("command") or "")[:MAX_TEXT], []
    return json.dumps(a, ensure_ascii=False, indent=2)[:MAX_TEXT] if a else "", []


def tokens(value):
    """12 345 → « 12 k », 1 234 567 → « 1,2 M »."""
    n = max(0, int(value or 0))
    if n >= 1e6:
        return f"{n / 1e6:.1f}".replace(".", ",") + " M"
    return f"{round(n / 1000)} k" if n >= 1000 else str(n)


def usage_summary(u):
    """« 36 k lus · 15 k écrits · 403 produits · 0,04 $ »."""
    if not isinstance(u, dict) or not u:
        return ""
    parts = [f"{tokens(u['cache_read'])} lus"] if u.get("cache_read") else []
    written = (u.get("cache_write") or 0) + (u.get("input") or 0)
    if written:
        parts.append(f"{tokens(written)} écrits")
    parts.append(f"{tokens(u.get('output'))} produits")
    if u.get("cost_usd"):
        parts.append(f"{u['cost_usd']:.2f}".replace(".", ",") + " $")
    return " · ".join(parts)


def slash(text):
    """Commande de Claude Code (`/clear`, `/compact`…) : reconnue seulement seule, en tête."""
    t = (text or "").lstrip()
    return len(t) > 1 and t[0] == "/" and t[1].isalpha() and t[1].isascii()


class Fil:
    """`on(op, index)` : "insert", "change", "remove" ou "reset"."""

    def __init__(self, on=lambda *_: None, cwd="", agent=None):
        self.on, self.ctx = on, rendu.Contexte(cwd)
        self.agent_fil = agent            # sous-agent → Fil de sa vue (fourni par la discussion)
        self.tags, self.context_cfg = {}, {}
        self.clear()

    def clear(self):
        self.items, self.seq = [], 0
        self.texts, self.tools, self.perms = {}, {}, {}
        self.agents, self.shells, self.early, self.shell_notes = {}, {}, {}, []
        self.dirty, self.own = set(), set()
        self.state, self.session_id = "starting", None
        self.context, self.todos, self.models = None, [], []
        self.options, self.expired, self.heavy = {}, None, False
        self.last_reply = None            # dernière réponse du tour en cours (lecture à voix haute)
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

    def notice(self, text, level="info", actions=()):
        return self.add({"genre": "note", "texte": text, "niveau": level, "actions": list(actions)})

    def _user(self, text, ts, images, uid):
        quote = chat_quote.split(text)
        return {"genre": "moi", "source": text, "texte": quote.body if quote else text, "ts": ts,
                "cite": {"auteur": chat_quote.SHOWN[quote.author], "texte": quote.text,
                         "blocs": rendu.blocks(quote.text, self.ctx) if quote.author == chat_quote.CLAUDE else []}
                if quote else None,
                "images": images or 0, "vues": [], "uid": uid, "tags": self._tags(uid), "envoi": ""}

    def user(self, text, ts=None, images=0, uid=""):
        return self.add(self._user(text, ts, images, uid))

    def render(self, text):
        return rendu.blocks(text, self.ctx)

    def set_files(self, files):
        """Fichiers du projet connus : les chemins cités deviennent des liens."""
        self.ctx = rendu.Contexte(self.ctx.cwd, files)
        for i, item in enumerate(self.items):
            if item["genre"] == "claude":
                blocs = self.render(item["texte"])
                if blocs != item["blocs"]:
                    item["blocs"] = blocs
                    self.on("change", i)

    # ---- étiquettes -----------------------------------------------------------------------------

    def _tags(self, mid):
        return (self.tags.get(mid) or {}).get("tags") or []

    def set_tags(self, tags):
        self.tags = dict(tags or {})
        for i, item in enumerate(self.items):
            if item["genre"] in ("moi", "claude") and item["tags"] != self._tags(item["uid"]):
                item["tags"] = self._tags(item["uid"])
                self.on("change", i)

    def apply_tag(self, mid, entry):
        self.set_tags({**{k: v for k, v in self.tags.items() if k != mid}, **({mid: entry} if entry else {})})

    # ---- texte de Claude ----------------------------------------------------------------------

    def _text(self, mid, text, final, ts):
        item = self.texts.get(mid)
        if item is None:
            item = self.add({"genre": "claude", "texte": text, "blocs": [], "ts": ts, "uid": mid or "",
                             "tags": self._tags(mid)})
            self.texts[mid] = item
        item["texte"] = text
        self.last_reply = item
        self.dirty.add(mid)
        if final:
            self.flush()

    def flush(self):
        """Redessine les textes reçus depuis le dernier passage (appelé à intervalle régulier)."""
        for mid in list(self.dirty):
            item = self.texts.get(mid)
            if item is not None:
                item["blocs"] = self.render(item["texte"])
                self._changed(item)
        self.dirty.clear()

    # ---- outils -------------------------------------------------------------------------------

    @staticmethod
    def _tool(name, args, result="", error=False, done=False, where=None):
        body, diff = detail(name, args)
        a = args if isinstance(args, dict) else {}
        return {"nom": TOOLS.get(name, name), "icone": ICONS.get(name, "wrench"),
                "cible": target(name, args) if where is None else where, "corps": body, "diff": diff[:MAX_DIFF],
                "coupe": max(0, len(diff) - MAX_DIFF), "compte": count_lines(diff) if diff else None,
                "fichier": a.get("file_path") or "" if name in ("Edit", "MultiEdit", "Write", "Read") else "",
                "resultat": (result or "")[:MAX_TEXT], "erreur": bool(error), "fini": bool(done)}

    def _add_tool(self, tool):
        last = self.items[-1] if self.items else None
        if last is not None and last["genre"] == "outils":
            last["outils"].append(tool)
            self.on("change", len(self.items) - 1)
            return last
        return self.add({"genre": "outils", "outils": [tool]})

    # ---- sous-agents ----------------------------------------------------------------------------

    def make_agent(self, tid, args, restored=False):
        """Sous-agent : sa carte (pas encore dans le fil) et son propre fil, en lecture seule."""
        a = args if isinstance(args, dict) else {}
        background = bool(a.get("run_in_background"))
        card = {"genre": "agent", "id": tid, "statut": "en arrière-plan…" if background else "au travail…",
                "nom": str(a.get("description") or a.get("subagent_type") or "Sous-agent")[:60], "fini": False,
                "arrete": False, "consigne": str(a.get("prompt") or json.dumps(a, ensure_ascii=False, indent=2))[:MAX_TEXT],
                "resultat": "", "rapport": []}
        self.agents[tid] = {"carte": card, "fond": background, "repris": restored, "lu": False, "vus": set(),
                            "fil": self.agent_fil(tid) if self.agent_fil else Fil(cwd=self.ctx.cwd)}
        return self.agents[tid]

    def restore_agents(self, items):
        """Sous-agents connus du pont (`agents` de chat.attach) dont le lancement n'est plus dans le fil."""
        for a in items if isinstance(items, list) else []:
            if not a.get("tool_id"):
                continue
            if a["tool_id"] not in self.agents:
                self.make_agent(a["tool_id"], {"description": a.get("description"), "subagent_type": a.get("type"),
                                               "run_in_background": a.get("background")}, True)
            if a.get("state") and a["state"] != "running":
                self.agent_done(a["tool_id"], True, a["state"] == "stopped")

    def agent_done(self, tid, told=False, stopped=False):
        a = self.agents.get(tid)
        # en arrière-plan il rend la main tout de suite : son résultat immédiat ne compte pas
        if a is None or a["carte"]["fini"] or (a["fond"] and not told and not stopped):
            return
        a["carte"].update(fini=True, arrete=stopped, statut="arrêté" if stopped else "terminé")
        self._changed(a["carte"])

    def agent_event(self, agent, ev, ts=None):
        kind = ev.get("type")
        key = (kind, ev.get("tool_id")) if kind == "ToolUse" else \
            (kind, ev.get("msg_id"), ev.get("text")) if kind == "AssistantText" else None
        if key:
            if key in agent["vus"]:
                return
            agent["vus"].add(key)
        if kind in ("ToolUse", "ToolResult", "AssistantText"):
            agent["fil"].receive({"event": {k: v for k, v in ev.items() if k != "parent_id"}, "ts": ts})

    def agent_log(self, tid, events):
        """Étapes relues dans sa transcription : elles remplacent ce qui était déjà arrivé par le fil."""
        a = self.agents.get(tid)
        if a is None or not events:
            return
        a["fil"].clear()
        a["vus"].clear()
        for ev in events:
            self.agent_event(a, ev)

    # ---- commandes `!` ----------------------------------------------------------------------------

    def shell(self, command):
        return self.add({"genre": "shell", "commande": command, "run": "", "statut": "en cours…", "sortie": "",
                         "fini": False, "erreur": False})

    def shell_started(self, card, run):
        card["run"] = run
        self.shells[run] = card
        self._changed(card)
        if run in self.early:
            self.shell_done(self.early.pop(run))

    def shell_done(self, d):
        card = self.shells.pop(d.get("run_id"), None)
        if card is None:
            self.early[d.get("run_id")] = d
            return
        self.shell_end(card, d)

    def shell_end(self, card, d):
        shown = str(d.get("output") or "") + ("\n[sortie tronquée]" if d.get("truncated") else "")
        code = d.get("code")
        card.update(sortie=shown or "(aucune sortie)", fini=True, erreur=code != 0,
                    statut="terminé" if code == 0 else f"code {code}")
        self._changed(card)
        self.shell_notes.append(f"J'ai lancé `{card['commande']}` dans le dossier du projet (code {code}) :\n"
                                f"```\n{shown}\n```\n\n")

    # ---- événements ---------------------------------------------------------------------------

    def receive(self, item):
        """Rend le type de l'événement appliqué, ou None s'il était déjà connu."""
        seq = item.get("seq") or 0
        if seq:
            if seq <= self.seq:
                return None
            self.seq = seq
        ev, ts = item.get("event") or {}, item.get("ts")
        agent = self.agents.get(ev.get("parent_id"))
        if agent is not None:                # travail d'un sous-agent : dans sa vue
            self.agent_event(agent, ev, ts)
            return ev.get("type")
        if ev.get("parent_id"):              # sous-agent lancé avant l'ouverture du chat : pas dans le fil
            return ev.get("type")
        handler = getattr(self, f"_on_{ev.get('type')}", None)
        if handler:
            handler(ev, ts)
        return ev.get("type")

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
        self._text(ev.get("msg_id"), ev.get("text", ""), True, ts)

    def _on_ToolUse(self, ev, _ts):
        name, tid = ev.get("name"), ev.get("tool_id")
        if name == "TodoWrite":
            return
        if name in AGENTS:
            agent = self.agents.get(tid) or self.make_agent(tid, ev.get("input"))
            if self._index(agent["carte"]) < 0:
                self.add(agent["carte"])
            return
        tool = self._tool(name, ev.get("input"))
        self.tools[tid] = (self._add_tool(tool), tool)

    def _on_ToolResult(self, ev, _ts):
        tid, text = ev.get("tool_id"), str(ev.get("text") or "")[:MAX_TEXT]
        if tid in self.agents:
            self.agents[tid]["carte"]["resultat"] = text
            self.agent_done(tid)
            self._changed(self.agents[tid]["carte"])
            return
        box, tool = self.tools.get(tid, (None, None))
        if tool is not None:
            tool.update(resultat=text, erreur=bool(ev.get("is_error")), fini=True)
            self._changed(box)

    def _on_TaskNotice(self, ev, _ts):
        tid, text = ev.get("tool_id"), str(ev.get("summary") or "").strip()
        box, tool = self.tools.get(tid, (None, None))
        if tool is not None:
            tool["fini"] = True
            self._changed(box)
        self.agent_done(tid, True)
        if text and tid in self.agents:      # compte rendu : dans la carte du sous-agent
            self.agents[tid]["carte"]["rapport"] = self.render(text)
            self._changed(self.agents[tid]["carte"])
        elif text:
            self.notice(chat_quote.one_line(text, 160))

    def _on_Todos(self, ev, _ts):
        self.todos = [{"texte": (t.get("activeForm") if t.get("status") == "in_progress" else None)
                       or t.get("content") or "", "etat": t.get("status") or "pending"}
                      for t in ev.get("items") or [] if isinstance(t, dict)]

    def _on_PermissionRequest(self, ev, _ts):
        rid, args = ev.get("request_id"), ev.get("input") or {}
        if rid in self.perms:                # rappelée à la fin d'un tour : elle redescend
            self.drop(self.perms.pop(rid))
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
        card["agent"] = bool(ev.get("agent_id"))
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

    def _on_TagsChanged(self, ev, _ts):
        if ev.get("session_id") == self.session_id:
            self.apply_tag(ev.get("msg_id"), ev.get("entry"))

    def _on_TurnResult(self, ev, _ts):
        self.flush()
        self.expired = None
        usage = ev.get("usage") or {}
        if ev.get("ok") and not ev.get("interrupted") and usage_summary(usage):
            self.add({"genre": "usage", "texte": usage_summary(usage)})
        if usage.get("context"):
            self.context = {**(self.context or {}), "total": usage["context"]}
        if ev.get("interrupted"):
            self.notice("Arrêté.")
            self.stop_agents()
        elif ev.get("is_limit"):
            self.notice("Limite d'usage atteinte : "
                        + (ev.get("text") or "attends la fin de la période ou change de compte."), "warning")
        elif not ev.get("ok"):
            self.notice(ev.get("text") or "Claude n'a pas pu finir sa réponse.", "error")
        for rid, card in list(self.perms.items()):
            if ev.get("interrupted") or not card["agent"]:       # un sous-agent de fond attend toujours
                self.drop(self.perms.pop(rid))

    def stop_agents(self):
        for tid in list(self.agents):
            self.agent_done(tid, stopped=True)

    def _on_Compacted(self, _ev, _ts):
        self.notice("Conversation compactée.")

    def _on_ConversationReset(self, ev, _ts):
        self.todos, self.context = [], None
        for item in self.items:              # Claude ne voit plus ce qui est au-dessus : grisé
            item["avant"] = True
        self.on("reset", 0)
        self.add({"genre": "separateur", "texte":
                  "Sujet terminé : Claude a effacé la conversation — il ne voit plus les messages au-dessus"
                  if ev.get("trigger") == "ccs_auto" else
                  "Nouvelle conversation — Claude ne voit plus les messages au-dessus"})

    def _on_Notice(self, ev, _ts):
        self.notice(ev.get("text") or "", ev.get("kind") if ev.get("kind") in ("warning", "error") else "info")

    def _on_Retrying(self, ev, _ts):
        self.notice(f"Nouvel essai ({ev.get('attempt')}) dans {round(ev.get('delay_s') or 0)} s…", "warning")

    def _on_CacheExpired(self, ev, _ts):
        self.expired = {"context": ev.get("context") or 0}
        self.notice(ev.get("text") or "Cache expiré.", "warning", ["compacter", "nouvelle"])

    def _on_OptionRefused(self, ev, _ts):
        self.notice(f"Réglage refusé ({ev.get('what')}) : {ev.get('error')}", "warning")

    def _on_UnhandledRequest(self, ev, _ts):
        self.notice(f"Demande non prise en charge : {ev.get('subtype')}", "warning")

    def _on_StateChanged(self, ev, _ts):
        new = ev.get("state") or self.state
        if new in ("busy", "starting") and self.state not in ("busy", "starting", "permission"):
            self.last_reply = None
        self.state = new

    def _on_ContextUsage(self, ev, _ts):
        self.context = {"pct": ev.get("percentage"), "total": ev.get("total")}
        total, limit = ev.get("total") or 0, self.context_cfg.get("threshold_tokens") or 0
        over = bool(not ev.get("auto_compact") and self.context_cfg.get("enabled") and limit and total >= limit)
        if over and not self.heavy:          # franchissement du seuil vers le haut : une seule alerte
            gain = total - int(total * COMPACT_KEEP)
            self.notice(f"Contexte lourd : {total:,} jetons. Compacter libérerait environ {gain:,} jetons (estimation)."
                        .replace(",", " "), "warning", ["compacter"])
        self.heavy = over

    def _on_ProcessExited(self, ev, _ts):
        self.stop_agents()
        if not ev.get("requested") and ev.get("code"):
            self.notice(f"{self.who()} s'est arrêté (code {ev['code']}).", "error")

    def who(self):
        names = (self.options.get("provider"), self.options.get("engine"))
        return "Codex" if "codex" in names else "L'IA locale" if "direct" in names else "Claude"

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
                    self.add({"genre": "claude", "texte": text, "blocs": self.render(text), "ts": m.get("ts"),
                              "uid": m.get("msg_id") or "", "tags": self._tags(m.get("msg_id"))})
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

    # ---- lecture du fil ---------------------------------------------------------------------------

    def sent(self):
        """Messages de l'utilisateur, du plus récent au plus ancien, sans doublon qui se suit (↑ / ↓)."""
        out = []
        for item in reversed(self.items):
            text = chat_quote.source_text(item["source"]).strip() if item["genre"] == "moi" else ""
            if text and (not out or out[-1] != text):
                out.append(text)
        return out

    def find(self, query):
        """Index des éléments du fil qui contiennent `query` (sans accents ni majuscules)."""
        needle = fold(query).strip()
        return [i for i, item in enumerate(self.items) if needle and needle in fold(_words(item))]

    def medias(self):
        """Galerie : images, sons, vidéos et fichiers cités, dans l'ordre du fil et sans doublon."""
        out, seen = [], set()

        def put(kind, where, name, line=0):
            key = where.get("path") or where.get("url") or where.get("vue")
            if key and key not in seen:
                seen.add(key)
                out.append({"genre": kind, "ou": where, "nom": name or rendu.basename(key), "ligne": line})
        for item in self.items:
            for vue in item.get("vues") or []:
                put("image", {"vue": vue}, "Image jointe")
            for b in item.get("blocs") or []:
                if b["t"] == "image":
                    put("image", b["ou"], b["alt"])
                elif b["t"] == "media":
                    put(b["genre"], b["ou"], b["titre"])
                elif self.ctx.files:
                    for m in rendu.FILE_LINK.finditer(json.dumps(b, ensure_ascii=False)):
                        path = unquote(m[1])
                        put(file_kind(path), {"path": f"{self.ctx.cwd}/{path}"}, rendu.basename(path), int(m[2]))
        return out


def file_kind(path):
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    return "image" if ext in ("png", "jpg", "jpeg", "gif", "webp", "svg") else rendu.media_kind(path) or "fichier"


def fold(text):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(text)) if not unicodedata.combining(c)).lower()


def _words(item):
    kind = item["genre"]
    if kind == "outils":
        return "\n".join(f"{t['nom']} {t['cible']}\n{t['corps']}\n{t['resultat']}\n"
                         + "\n".join(x["texte"] for x in t["diff"]) for t in item["outils"])
    if kind == "moi":
        return item["source"]
    return "\n".join(str(item.get(k) or "") for k in ("nom", "texte", "commande", "sortie", "consigne", "resultat"))


def status(state, who="Claude"):
    text = STATES.get(state, "")
    return f"{who} {text}" if state == "busy" else text
