"""Voix ElevenLabs pour la lecture à voix haute des applis : `voice.status`, `voice.speak`.

La clé ElevenLabs reste sur la machine du pont (variable `CCS_ELEVENLABS_KEY`, sinon fichier
`~/.config/elevenlabs/cle`) : elle n'entre jamais dans les applis. La synthèse se fait à la
demande seulement (bouton « lire »), avec le modèle `eleven_flash_v2_5` (rapide, un demi-crédit
par caractère). Si le quota du mois tombe sous `MIN_CREDITS`, `voice.speak` refuse (code
`quota`) et l'appli revient à la voix du téléphone.

- `voice.status {}` → `{available, remaining, enough}` ;
- `voice.speak {text, offset}` → `{size, data (base64), done, mime}` : le MP3, livré par
  morceaux comme `files.download`, gardé dans un cache privé indexé par le texte et la voix.
  Erreurs : `indisponible` (pas de clé), `quota`, `echec` (ElevenLabs injoignable).
"""
import asyncio
import base64
import hashlib
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import rpc
from .bridge_files import CHUNK

API = "https://api.elevenlabs.io/v1"
MODEL = "eleven_flash_v2_5"
DEFAULT_VOICE = "EXAVITQu4vr4xnSDxMaL"   # Sarah : voix multilingue, naturelle en français
MIN_CREDITS = 5000                       # sous ce reste mensuel : voix du téléphone
CREDITS_PER_CHAR = 0.5                   # modèles flash : un demi-crédit par caractère
MAX_TEXT = 5000                          # caractères au plus par lecture
QUOTA_TTL = 600                          # le reste du quota est relu toutes les 10 minutes
CACHE_TTL = 24 * 3600
CACHE_MAX = 40
TIMEOUT = 30


EDGE_VOICE = os.environ.get("CCS_EDGE_VOICE", "fr-FR-VivienneMultilingualNeural")


def _edge():
    """Le module edge_tts (voix neuronales Microsoft, sans clé ni quota), livré dans `_vendor`."""
    vendor = str(Path(__file__).resolve().parent.parent / "_vendor")
    if vendor not in sys.path:
        sys.path.append(vendor)
    import edge_tts
    return edge_tts


def edge_ok():
    if os.environ.get("CCS_EDGE", "1") == "0":
        return False
    try:
        _edge()
        return True
    except ImportError:
        return False


def _config():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "elevenlabs"


def _read(path):
    try:
        return path.read_text().strip() or None
    except OSError:
        return None


def api_key():
    return os.environ.get("CCS_ELEVENLABS_KEY", "").strip() or _read(_config() / "cle")


def voice_id():
    return os.environ.get("CCS_ELEVENLABS_VOICE", "").strip() or _read(_config() / "voix") or DEFAULT_VOICE


def _http(method, url, key, body=None):
    """Appel HTTP bloquant (remplacé dans les tests) : renvoie les octets de la réponse."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"xi-api-key": key, "Content-Type": "application/json",
                                          "Accept": "audio/mpeg" if body is not None else "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 — URL fixe en https
        return r.read()


def _cache():
    folder = Path(tempfile.gettempdir()) / f"ccs-voix-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def _prune(folder, keep):
    now = time.time()
    files = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for k, p in enumerate(files):
        if p != keep and (k >= CACHE_MAX or now - p.stat().st_mtime > CACHE_TTL):
            p.unlink(missing_ok=True)


class VoiceApi:
    def __init__(self, bridge):
        self.bridge = bridge
        self.lock = asyncio.Semaphore(1)
        self._remaining = None
        self._checked = 0.0
        bridge.add_handlers({"voice.status": self.status, "voice.speak": self.speak})

    async def remaining(self, key, fresh=False):
        """Crédits restants du mois (None si ElevenLabs ne répond pas)."""
        if not fresh and self._remaining is not None and time.monotonic() - self._checked < QUOTA_TTL:
            return self._remaining
        try:
            raw = await asyncio.to_thread(_http, "GET", f"{API}/user/subscription", key)
            sub = json.loads(raw)
            left = max(0, int(sub.get("character_limit", 0)) - int(sub.get("character_count", 0)))
        except (OSError, ValueError, TypeError, AttributeError, urllib.error.URLError):
            return None
        self._remaining, self._checked = left, time.monotonic()
        return left

    async def status(self, _conn, _params):
        if edge_ok():       # voix neuronale gratuite : toujours assez
            return {"available": True, "remaining": None, "enough": True, "engine": "edge"}
        key = api_key()
        if not key:
            return {"available": False, "remaining": None, "enough": False}
        left = await self.remaining(key)
        return {"available": left is not None, "remaining": left,
                "enough": left is not None and left >= MIN_CREDITS}

    async def speak(self, _conn, params):
        text = params.get("text")
        if not isinstance(text, str) or not text.strip():
            raise rpc.RpcError("bad_request", "texte à lire manquant")
        text = text.strip()[:MAX_TEXT]
        offset = params.get("offset", 0)
        if not isinstance(offset, int) or offset < 0:
            raise rpc.RpcError("bad_request", "offset invalide")
        key = api_key()
        use_edge = params.get("engine") != "elevenlabs" and edge_ok()
        if not use_edge and not key:
            raise rpc.RpcError("indisponible", "aucune voix configurée sur ce pont")

        def path_for(model, voice):
            return _cache() / (hashlib.sha256(f"{model}\0{voice}\0{text}".encode()).hexdigest()[:32] + ".mp3")

        target = path_for("edge", EDGE_VOICE) if use_edge else path_for(MODEL, voice_id())
        if not target.exists():
            async with self.lock:
                if not target.exists():
                    try:
                        if use_edge:
                            await self.produce_edge(text, target)
                        else:
                            await self.produce(key, voice_id(), text, target)
                    except rpc.RpcError:
                        if not (use_edge and key):
                            raise
                        target = path_for(MODEL, voice_id())     # edge-tts en panne : ElevenLabs
                        if not target.exists():
                            await self.produce(key, voice_id(), text, target)
        return await asyncio.to_thread(self.chunk, target, offset)

    async def produce_edge(self, text, target):
        part = target.with_suffix(".part")
        try:
            comm = _edge().Communicate(text, EDGE_VOICE)
            await asyncio.wait_for(comm.save(str(part)), TIMEOUT)
        except Exception:  # noqa: BLE001 — réseau, service Microsoft, délai : repli sur la suite
            part.unlink(missing_ok=True)
            raise rpc.RpcError("echec", "voix neuronale injoignable") from None
        if not part.exists() or part.stat().st_size == 0:
            part.unlink(missing_ok=True)
            raise rpc.RpcError("echec", "voix neuronale : réponse vide")
        os.replace(part, target)
        _prune(target.parent, target)

    async def produce(self, key, voice, text, target):
        left = await self.remaining(key)
        if left is None:
            raise rpc.RpcError("echec", "ElevenLabs injoignable")
        if left - len(text) * CREDITS_PER_CHAR < MIN_CREDITS:
            raise rpc.RpcError("quota", f"quota ElevenLabs presque épuisé ({left} crédits)")
        body = {"text": text, "model_id": MODEL, "language_code": "fr"}
        url = f"{API}/text-to-speech/{voice}?output_format=mp3_44100_64"
        try:
            audio = await asyncio.to_thread(_http, "POST", url, key, body)
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 429):
                self._remaining = None
            raise rpc.RpcError("quota" if e.code in (402, 429) else "echec", f"ElevenLabs : erreur {e.code}") from None
        except (OSError, urllib.error.URLError):
            raise rpc.RpcError("echec", "ElevenLabs injoignable") from None
        if not audio:
            raise rpc.RpcError("echec", "ElevenLabs : réponse vide")
        self._remaining = max(0, left - int(len(text) * CREDITS_PER_CHAR))
        part = target.with_suffix(".part")
        part.write_bytes(audio)
        os.replace(part, target)
        _prune(target.parent, target)

    @staticmethod
    def chunk(target, offset):
        try:
            size = target.stat().st_size
            with open(target, "rb") as f:
                f.seek(offset)
                data = f.read(CHUNK)
            os.utime(target)
        except OSError:
            raise rpc.RpcError("echec", "lecture du son impossible") from None
        return {"size": size, "data": base64.b64encode(data).decode(), "done": offset + len(data) >= size,
                "mime": "audio/mpeg"}
