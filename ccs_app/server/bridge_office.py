"""Aperçu des documents bureautiques (docx, xlsx, pptx, odt…) pour la visionneuse du web.

`files.office {path, offset}` convertit le document en PDF par LibreOffice
(`soffice --headless --convert-to pdf`), puis le livre morceau par morceau comme `files.download`.
Le chemin passe par `bridge_data.safe_path` ; une seule conversion à la fois, bornée par
`TIMEOUT` secondes (le processus est tué au-delà). Le PDF est gardé dans un cache privé, indexé
par chemin, date et taille du document : on ne reconvertit pas à chaque morceau ni à chaque
ouverture. Sans LibreOffice, l'erreur « indisponible » laisse le web proposer le téléchargement.
"""
import asyncio
import base64
import hashlib
import os
import shutil
import signal
import tempfile
import time
from pathlib import Path

from . import rpc
from .bridge_data import safe_path
from .bridge_files import CHUNK

EXTENSIONS = {"doc", "docx", "docm", "dot", "dotx", "odt", "ott", "rtf", "xls", "xlsx", "xlsm", "ods", "ots",
              "ppt", "pptx", "pps", "ppsx", "odp", "otp", "odg"}
MAX_INPUT = 50 * 1024 * 1024           # document plus gros : pas de conversion
TIMEOUT = 60                           # secondes au plus par conversion
CACHE_TTL = 24 * 3600                  # un PDF non relu depuis un jour est effacé
CACHE_MAX = 50                         # PDF gardés au plus


def _cache():
    folder = Path(tempfile.gettempdir()) / f"ccs-office-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def _office():
    return shutil.which("soffice") or shutil.which("libreoffice")


def _key(path, st):
    raw = f"{path}\0{st.st_mtime_ns}\0{st.st_size}".encode()
    return hashlib.sha256(raw).hexdigest()[:32]


def _prune(folder, keep):
    now = time.time()
    pdfs = sorted(folder.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    for k, p in enumerate(pdfs):
        if p == keep:
            continue
        if k >= CACHE_MAX or now - p.stat().st_mtime > CACHE_TTL:
            p.unlink(missing_ok=True)


class OfficeApi:
    def __init__(self, bridge):
        self.lock = asyncio.Semaphore(1)
        bridge.add_handlers({"files.office": self.office})

    async def office(self, _conn, params):
        path = safe_path(params.get("path"))
        offset = params.get("offset", 0)
        if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise rpc.RpcError("invalide", "Position invalide.")
        if path.suffix.lower().lstrip(".") not in EXTENSIONS:
            raise rpc.RpcError("invalide", "Ce n'est pas un document bureautique.")
        try:
            st = path.stat()
        except OSError:
            raise rpc.RpcError("introuvable", "Fichier introuvable.") from None
        if not path.is_file():
            raise rpc.RpcError("introuvable", "Fichier introuvable.")
        if st.st_size > MAX_INPUT:
            raise rpc.RpcError("trop_gros", "Document trop gros pour l'aperçu (50 Mo au plus).")
        pdf = _cache() / f"{_key(path, st)}.pdf"
        if not pdf.is_file():
            async with self.lock:
                if not pdf.is_file():
                    await self.convert(path, pdf)
        return await asyncio.to_thread(self.chunk, pdf, offset)

    async def convert(self, path, pdf):
        office = _office()
        if not office:
            raise rpc.RpcError("indisponible", "Aperçu indisponible : LibreOffice n'est pas installé sur cette machine.")
        with tempfile.TemporaryDirectory(prefix="conv-", dir=_cache()) as tmp:
            out = Path(tmp) / "out"
            profile = Path(tmp) / "profil"          # profil jetable : pas de verrou partagé avec une session ouverte
            proc = await asyncio.create_subprocess_exec(
                office, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
                "--convert-to", "pdf", "--outdir", str(out), str(path),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            try:
                await asyncio.wait_for(proc.wait(), TIMEOUT)
            except asyncio.TimeoutError:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)     # soffice lance ses propres enfants : tout le groupe
                except ProcessLookupError:
                    pass
                await proc.wait()
                raise rpc.RpcError("delai", f"Conversion trop longue (plus de {TIMEOUT} s) : aperçu indisponible.") from None
            made = out / f"{path.stem}.pdf"
            if proc.returncode != 0 or not made.is_file():
                raise rpc.RpcError("echec", "LibreOffice n'a pas pu convertir ce document.")
            os.replace(made, pdf)
        await asyncio.to_thread(_prune, _cache(), pdf)

    @staticmethod
    def chunk(pdf, offset):
        try:
            size = pdf.stat().st_size
            os.utime(pdf)                           # relu : reste en cache
            with open(pdf, "rb") as f:
                f.seek(offset)
                data = f.read(CHUNK)
        except OSError:
            raise rpc.RpcError("introuvable", "Aperçu illisible.") from None
        return {"size": size, "data": base64.b64encode(data).decode("ascii"),
                "done": offset + len(data) >= size}
