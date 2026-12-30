"""Une connexion à Gemini Live, ouverte depuis ce PC avec un jeton éphémère donné par Jarvis."""

import asyncio
import json
import threading

URL = ("wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta."
       "GenerativeService.BidiGenerateContentConstrained")
READY_S = 10


class Direct:
    """`told(quoi, valeur)` depuis le fil de connexion : « pret », « message » (objet), « refus »
    (texte, jamais prête) ou « fin » (code). Plus rien après `fermer`."""

    def __init__(self, token, model, setup, handle, told):
        self.token, self.told = token, told
        self.first = {"setup": {**setup, "model": f"models/{model}",
                                "sessionResumption": {"handle": handle} if handle else {}}}
        self.loop = self.queue = None
        self.closed, self.early = False, []
        self.lock = threading.Lock()
        threading.Thread(target=lambda: asyncio.run(self._run()), daemon=True, name="gemini").start()

    def envoyer(self, message):
        with self.lock:
            if self.queue is None:
                self.early.append(message)
            else:
                self._put(message)

    def fermer(self):
        self.closed = True
        self.envoyer(None)

    def _put(self, message):
        try:
            self.loop.call_soon_threadsafe(self.queue.put_nowait, message)
        except RuntimeError:             # connexion déjà finie
            pass

    def _say(self, what, value=None):
        if not self.closed:
            self.told(what, value)

    async def _run(self):
        import aiohttp
        queue = asyncio.Queue()
        with self.lock:
            self.loop, self.queue = asyncio.get_running_loop(), queue
            for m in self.early:
                queue.put_nowait(m)
        ready = False
        try:
            async with aiohttp.ClientSession() as http:
                async with http.ws_connect(URL, params={"access_token": self.token}, max_msg_size=0,
                                           timeout=aiohttp.ClientWSTimeout(ws_close=3)
                                           if hasattr(aiohttp, "ClientWSTimeout") else 3) as ws:
                    await ws.send_json(self.first)
                    async with asyncio.timeout(READY_S):
                        while True:
                            m = await self._next(ws)
                            if m is None:
                                self._say("refus", refusal(ws.close_code, self.reason))
                                return
                            if "setupComplete" in m:
                                break
                    ready = True
                    self._say("pret")
                    sender = asyncio.create_task(self._send(ws, queue))
                    try:
                        while (m := await self._next(ws)) is not None:
                            self._say("message", m)
                    finally:
                        sender.cancel()
                    self._say("fin", ws.close_code or 0)
        except TimeoutError:
            self._say("refus", "Gemini ne répond pas : réessaie.")
        except (aiohttp.ClientError, OSError, ValueError) as e:
            # le message d'aiohttp peut contenir l'adresse, donc le jeton : seul le genre est dit
            self._say("fin" if ready else "refus", 1006 if ready else f"Gemini est injoignable ({type(e).__name__}).")

    reason = ""

    async def _next(self, ws):
        """Message suivant, ou None à la fermeture."""
        import aiohttp
        while True:
            m = await ws.receive()
            if m.type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                d = json.loads(m.data)
                if isinstance(d, dict):
                    return d
            elif m.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.CLOSED,
                            aiohttp.WSMsgType.ERROR):
                self.reason = m.extra or ""
                return None

    async def _send(self, ws, queue):
        while (m := await queue.get()) is not None:
            await ws.send_json(m)
        await ws.close()


def refusal(code, reason=""):
    if "quota" in str(reason).lower() or code == 1011:
        return "Quota gratuit de Gemini épuisé ou service saturé : réessaie plus tard."
    return f"Gemini a fermé la connexion ({code or 'sans code'})."
