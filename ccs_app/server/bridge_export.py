"""Export d'une conversation pour le web et les applis : `conversations.export`.

`{path, format, offset}` : `path` est le journal de la conversation (comme pour
`conversations.messages`), `format` « md » (Markdown de `preview.to_markdown`, coût compris)
ou « pdf » (`conv_export.to_pdf` : LibreOffice s'il est là, PDF texte minimal sinon). Le
fichier est produit une fois, gardé dans un cache privé indexé par journal, date, taille et
format, puis livré morceau par morceau comme `files.download` : `{name, mime, size, data
(base64), done}`. Une seule production à la fois.
"""
import asyncio
import base64
import hashlib
import os
import tempfile
import time
from pathlib import Path

from .. import conv_export, conversations, costs, preview
from . import rpc
from .bridge_data import safe_path
from .bridge_files import CHUNK
from .bridge_office import _office

FORMATS = {"md": "text/markdown", "pdf": "application/pdf"}
MAX_MARKDOWN = 50 * 1024 * 1024      # Markdown plus gros : pas d'export
MAX_PDF_SOURCE = 10 * 1024 * 1024    # Markdown plus gros : pas de PDF (des milliers de pages)
CACHE_TTL = 3600                     # un export non relu depuis une heure est effacé
CACHE_MAX = 30                       # exports gardés au plus


def _cache():
    folder = Path(tempfile.gettempdir()) / f"ccs-export-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def _prune(folder, keep):
    now = time.time()
    files = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for k, p in enumerate(files):
        if p == keep:
            continue
        if k >= CACHE_MAX or now - p.stat().st_mtime > CACHE_TTL:
            p.unlink(missing_ok=True)


def _key(path, fmt, conv):
    try:
        st = path.stat()
        stamp = f"{st.st_mtime_ns}\0{st.st_size}"
    except OSError:                                  # journal archivé : sa date suffit
        stamp = f"archive\0{getattr(conv, 'updated_at', '')}"
    return hashlib.sha256(f"{path}\0{fmt}\0{stamp}".encode()).hexdigest()[:32]


def _cost(conv):
    try:
        return costs.format_cost(conversations.cost_for_path(conv.path))
    except Exception:  # noqa: BLE001 — le coût est un plus : on l'omet
        return None


def build(conv, fmt, office=None):
    """Octets du fichier exporté. RpcError « trop_gros » au-delà des limites."""
    md = preview.markdown_for(conv, cost=_cost(conv))
    data = md.encode("utf-8")
    if len(data) > MAX_MARKDOWN:
        raise rpc.RpcError("trop_gros", "Conversation trop longue pour être exportée (50 Mo de texte au plus).")
    if fmt == "md":
        return data
    if len(data) > MAX_PDF_SOURCE:
        raise rpc.RpcError("trop_gros", "Conversation trop longue pour le PDF (10 Mo de texte au plus) : "
                                        "exporte-la en Markdown.")
    title = getattr(conv, "title", "") or "Conversation"
    return conv_export.to_pdf(md, title, office)


class ExportApi:
    def __init__(self, bridge):
        self.lock = asyncio.Semaphore(1)
        bridge.add_handlers({"conversations.export": self.export})

    async def export(self, _conn, params):
        path = safe_path(params.get("path"))
        fmt = params.get("format", "md")
        offset = params.get("offset", 0)
        if fmt not in FORMATS:
            raise rpc.RpcError("invalide", "Format inconnu : « md » ou « pdf ».")
        if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise rpc.RpcError("invalide", "Position invalide.")
        if path.suffix != ".jsonl":
            raise rpc.RpcError("invalide", "Ce n'est pas une conversation.")
        try:
            conv = await asyncio.to_thread(conversations.from_journal, path)
        except OSError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        name = preview.suggested_filename(conv)[:-3] + "." + fmt
        target = _cache() / f"{_key(path, fmt, conv)}.{fmt}"
        if not target.is_file():
            async with self.lock:
                if not target.is_file():
                    await asyncio.to_thread(self.produce, conv, fmt, target)
        out = await asyncio.to_thread(self.chunk, target, offset)
        return {"name": name, "mime": FORMATS[fmt], **out}

    @staticmethod
    def produce(conv, fmt, target):
        try:
            data = build(conv, fmt, _office() if fmt == "pdf" else None)
        except FileNotFoundError:
            raise rpc.RpcError("introuvable", "Conversation introuvable.") from None
        except OSError as e:
            raise rpc.RpcError("echec", f"Export impossible : {e.strerror or e}.") from None
        part = target.with_name(target.name + ".part")
        part.write_bytes(data)
        os.replace(part, target)
        _prune(target.parent, target)

    @staticmethod
    def chunk(target, offset):
        try:
            size = target.stat().st_size
            os.utime(target)                         # relu : reste en cache
            with open(target, "rb") as f:
                f.seek(offset)
                data = f.read(CHUNK)
        except OSError:
            raise rpc.RpcError("introuvable", "Export illisible : recommence.") from None
        return {"size": size, "data": base64.b64encode(data).decode("ascii"), "done": offset + len(data) >= size}
