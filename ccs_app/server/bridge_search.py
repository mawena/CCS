"""Pont : recherche globale et journal des actions de **cette** machine.

    search.local {query}            {conversations, files, tasks, partial: {…}}
    search.task {kind, id}          texte d'une tâche (« task ») ou d'un travail (« job ») trouvé
    journal.list {type?, machine?, since?, until?, limit?}   {entries, types}

Pour une autre machine : `machines.search`, `machines.search_task` et `machines.journal`.
"""

import asyncio

from .. import action_log, conv_search, conversations, core, global_search
from . import rpc
from .bridge_data import allowed_path


def _query(params):
    query = params.get("query")
    if not isinstance(query, str):
        return ""
    if len(query) > global_search.MAX_QUERY:
        raise rpc.RpcError("invalide", "Recherche trop longue.")
    return query.strip()


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


class SearchApi:
    def __init__(self, bridge=None):
        """Sans pont : appelé directement par le bureau, pour ce PC (`parc.py`)."""
        self.bridge = bridge
        if bridge is None:
            return
        bridge.add_handlers({"search.local": self.local, "search.task": self.task,
                             "journal.list": self.journal})

    async def local(self, _conn, params):
        query = _query(params)
        words = global_search.words_of(query)
        out = {"conversations": [], "files": [], "tasks": [], "partial": {}}
        if not words:
            return out
        convs = await asyncio.to_thread(conversations.scan)

        def files():
            roots = global_search.projects(convs, str(core.paths().home), allowed_path)
            return global_search.search_files(words, roots)

        async def part(key, work):
            # une panne d'un côté ne prive pas des autres résultats
            try:
                r = await asyncio.to_thread(work)
                out[key], out["partial"][key] = r["results"], r["partial"]
            except Exception:  # noqa: BLE001
                out.setdefault("errors", []).append(key)

        await asyncio.gather(
            part("conversations", lambda: conv_search.search_all(
                query, convs=[c for c in convs if not c.archived])),
            part("files", files),
            part("tasks", lambda: global_search.search_tasks(words)))
        return out

    async def task(self, _conn, params):
        kind, ident = params.get("kind"), params.get("id")
        if kind not in ("task", "job") or not isinstance(ident, str):
            raise rpc.RpcError("invalide", "Tâche invalide.")
        found = await asyncio.to_thread(global_search.task_detail, kind, ident)
        if found is None:
            raise rpc.RpcError("introuvable", "Tâche introuvable.")
        return found

    async def journal(self, _conn, params):
        kind, machine = params.get("type") or None, params.get("machine") or None
        if kind is not None and kind not in action_log.TYPES:
            raise rpc.RpcError("invalide", "Type d'action inconnu.")
        if machine is not None and not isinstance(machine, str):
            raise rpc.RpcError("invalide", "Machine invalide.")
        limit = params.get("limit")
        limit = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else action_log.LIMIT
        entries = await asyncio.to_thread(
            action_log.read, types={kind} if kind else None, machine=machine,
            since=_number(params.get("since")), until=_number(params.get("until")), limit=limit)
        return {"entries": entries, "types": action_log.TYPES, "machine": action_log.host()}
