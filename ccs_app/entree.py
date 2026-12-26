"""Clavier et souris à distance (phase 69) : un téléphone, le web ou un autre PC du réseau maillé
sert de clavier et de souris pour ce PC Linux.

Le service utilisateur `ccs-entree` (`ccs input agent`) s'annonce au pont toutes les 30 s
(`input.announce`) et applique les événements `input` qui le visent : il crée un périphérique
virtuel « CCS clavier-souris » par uinput (ioctl bruts, sans dépendance) et y écrit des
événements evdev. Le texte suit la disposition du clavier du système (localectl ou
/etc/default/keyboard) : code de touche et modificateurs de chaque caractère lus dans
libxkbcommon (ctypes), sinon dans des tables fr et us écrites ici. Un caractère introuvable est
ignoré et signalé au journal.

Droits : /dev/uinput doit être accessible en écriture (règle udev du paquet : groupe input).
Sans ce droit, l'agent attend, sans s'annoncer, et le dit au journal. Protocole : `docs/entree.md`.
"""

import asyncio
import ctypes
import ctypes.util
import fcntl
import grp
import logging
import os
import platform
import re
import signal
import struct
import subprocess
import time
import unicodedata

log = logging.getLogger("ccs.entree")

SERVICE = "ccs-entree.service"
DEVICE_NAME = "CCS clavier-souris"
UINPUT = "/dev/uinput"
ANNOUNCE_EVERY = 30
POLL_S = 2
WAIT_S = 10                  # droit sur uinput ou serveur absent : nouvel essai
FRAME_GAP_S = 0.003          # pause entre deux trames : certaines applis perdent des touches sinon
IDLE_RELEASE_S = 5           # pilotage muet (onglet fermé, réseau coupé) : tout est relâché
MAX_PENDING = 64             # envois en attente au plus (au-delà : ignorés)

# ---- evdev (linux/input-event-codes.h) ------------------------------------------------------

EV_SYN, EV_KEY, EV_REL = 0x00, 0x01, 0x02
SYN_REPORT = 0
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0x00, 0x01, 0x06, 0x08
BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}

KEY_ESC, KEY_MINUS, KEY_EQUAL, KEY_BACKSPACE, KEY_TAB = 1, 12, 13, 14, 15
KEY_LEFTBRACE, KEY_RIGHTBRACE, KEY_ENTER, KEY_LEFTCTRL = 26, 27, 28, 29
KEY_SEMICOLON, KEY_APOSTROPHE, KEY_GRAVE, KEY_LEFTSHIFT, KEY_BACKSLASH = 39, 40, 41, 42, 43
KEY_COMMA, KEY_DOT, KEY_SLASH, KEY_LEFTALT, KEY_SPACE = 51, 52, 53, 56, 57
KEY_102ND, KEY_RIGHTALT, KEY_LEFTMETA = 86, 100, 125
# lettres et chiffres, par leur position QWERTY (KEY_Q = 16…)
_ROWS = {16: "qwertyuiop", 30: "asdfghjkl", 44: "zxcvbnm"}
KEY_LETTER = {c: start + i for start, row in _ROWS.items() for i, c in enumerate(row)}
KEY_DIGIT = {c: 2 + i for i, c in enumerate("1234567890")}

NAMED_KEYS = {
    "Enter": KEY_ENTER, "Backspace": KEY_BACKSPACE, "Tab": KEY_TAB, "Escape": KEY_ESC,
    "Delete": 111, "Insert": 110, "Home": 102, "End": 107, "PageUp": 104, "PageDown": 109,
    "ArrowUp": 103, "ArrowDown": 108, "ArrowLeft": 105, "ArrowRight": 106, " ": KEY_SPACE,
    "AudioVolumeMute": 113, "AudioVolumeDown": 114, "AudioVolumeUp": 115,
    **{f"F{i}": 58 + i for i in range(1, 11)}, "F11": 87, "F12": 88}
MOD_KEYS = {"ctrl": KEY_LEFTCTRL, "shift": KEY_LEFTSHIFT, "alt": KEY_LEFTALT,
            "meta": KEY_LEFTMETA, "altgr": KEY_RIGHTALT}

# touches mortes (keysyms X11) pour composer les lettres accentuées absentes de la disposition
DEAD = {"\u0300": 0xfe50, "\u0301": 0xfe51, "\u0302": 0xfe52, "\u0303": 0xfe53,
        "\u0308": 0xfe57, "\u0327": 0xfe5b}

# ---- dispositions intégrées (repli sans libxkbcommon) ---------------------------------------


def _table(rows):
    """{caractère: (code, mods)} depuis des lignes (premier code, niveau 0, Maj, AltGr)."""
    chars, dead = {}, {}
    for start, *levels in rows:
        for mods, text in zip(((), ("shift",), ("altgr",)), levels):
            for i, c in enumerate(text or ""):
                if c != "\0":
                    chars.setdefault(c, (start + i, mods))
    return chars, dead


US = _table([
    (2, "1234567890-=", "!@#$%^&*()_+"), (16, "qwertyuiop[]", "QWERTYUIOP{}"),
    (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'), (43, "\\zxcvbnm,./", "|ZXCVBNM<>?"),
    (57, " ")])
FR = _table([
    (2, "&é\"'(-è_çà)=", "1234567890°+", "\0~#{[|`\\^@]}"),
    (16, "azertyuiop", "AZERTYUIOP", "\0\0€"), (27, "$", "£", "¤"),
    (30, "qsdfghjklmù²", "QSDFGHJKLM%"), (43, "*wxcvbn,;:!", "µWXCVBN?./§"),
    (57, " "), (86, "<", ">")])
FR[1].update({0xfe52: (KEY_LEFTBRACE, ()), 0xfe57: (KEY_LEFTBRACE, ("shift",))})
BUILTIN = {"us": US, "fr": FR}


# ---- disposition du système et libxkbcommon --------------------------------------------------

def system_layout(run=subprocess.run, path="/etc/default/keyboard"):
    """(disposition, variante) du système : localectl, sinon /etc/default/keyboard ; ("us", "")."""
    values = {}
    try:
        r = run(["localectl", "status"], capture_output=True, text=True, timeout=5)
        for line in (r.stdout or "").splitlines():
            key, _, value = line.strip().partition(":")
            values[key.strip()] = value.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    layout, variant = values.get("X11 Layout", ""), values.get("X11 Variant", "")
    if not layout:
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    m = re.match(r'\s*(XKBLAYOUT|XKBVARIANT)\s*=\s*"?([^"\n]*)"?', line)
                    if m:
                        values[m.group(1)] = m.group(2).strip()
        except OSError:
            pass
        layout, variant = values.get("XKBLAYOUT", ""), values.get("XKBVARIANT", "")
    # plusieurs dispositions (« fr,us ») : la première, celle de la session au démarrage
    return (layout.split(",")[0].strip() or "us"), variant.split(",")[0].strip()


class _RuleNames(ctypes.Structure):
    _fields_ = [(n, ctypes.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]


def xkb_table(layout, variant="", lib=None):
    """{caractère: (code evdev, mods)} et {touche morte: (code, mods)} d'après libxkbcommon ;
    None si la bibliothèque ou la disposition manque."""
    path = lib or ctypes.util.find_library("xkbcommon")
    if not path:
        return None
    try:
        x = ctypes.CDLL(path)
        x.xkb_context_new.restype = ctypes.c_void_p
        x.xkb_context_new.argtypes = [ctypes.c_int]
        x.xkb_keymap_new_from_names.restype = ctypes.c_void_p
        x.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RuleNames), ctypes.c_int]
        for fn in ("xkb_keymap_min_keycode", "xkb_keymap_max_keycode"):
            getattr(x, fn).restype = ctypes.c_uint32
            getattr(x, fn).argtypes = [ctypes.c_void_p]
        x.xkb_keymap_num_levels_for_key.restype = ctypes.c_uint32
        x.xkb_keymap_num_levels_for_key.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        x.xkb_keymap_key_get_syms_by_level.restype = ctypes.c_int
        x.xkb_keymap_key_get_syms_by_level.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32))]
        x.xkb_keymap_key_get_mods_for_level.restype = ctypes.c_size_t
        x.xkb_keymap_key_get_mods_for_level.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t]
        x.xkb_keymap_mod_get_index.restype = ctypes.c_uint32
        x.xkb_keymap_mod_get_index.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        x.xkb_keysym_to_utf32.restype = ctypes.c_uint32
        x.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint32]
        x.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
        x.xkb_context_unref.argtypes = [ctypes.c_void_p]
    except (OSError, AttributeError):
        return None                      # libxkbcommon trop ancienne (< 1.0)
    ctx = x.xkb_context_new(0)
    if not ctx:
        return None
    names = _RuleNames(b"evdev", b"pc105", layout.encode(), variant.encode(), None)
    keymap = x.xkb_keymap_new_from_names(ctx, ctypes.byref(names), 0)
    if not keymap:
        x.xkb_context_unref(ctx)
        return None
    try:
        bits = {}
        for name, mod in ((b"Shift", "shift"), (b"Mod5", "altgr")):
            idx = x.xkb_keymap_mod_get_index(keymap, name)
            if idx != 0xffffffff:
                bits[1 << idx] = mod
        best = {}                        # caractère ou touche morte → (rang, code, mods)
        masks = (ctypes.c_uint32 * 8)()
        syms = ctypes.POINTER(ctypes.c_uint32)()
        for kc in range(max(8, x.xkb_keymap_min_keycode(keymap)),
                        min(255 + 8, x.xkb_keymap_max_keycode(keymap)) + 1):
            code = kc - 8
            for level in range(x.xkb_keymap_num_levels_for_key(keymap, kc, 0)):
                if x.xkb_keymap_key_get_syms_by_level(keymap, kc, 0, level, ctypes.byref(syms)) != 1:
                    continue
                sym = syms[0]
                mods = None
                for i in range(x.xkb_keymap_key_get_mods_for_level(keymap, kc, 0, level, masks, 8)):
                    m = masks[i]
                    if m & ~sum(bits) == 0:          # seulement Maj et AltGr (ni Verr. Num, ni Ctrl)
                        cand = tuple(bits[b] for b in sorted(bits) if m & b)
                        if mods is None or len(cand) < len(mods):
                            mods = cand
                if mods is None:
                    continue
                if 0xfe50 <= sym <= 0xfe5b:
                    key = sym
                else:
                    u = x.xkb_keysym_to_utf32(sym)
                    if not u or u < 0x20 or u == 0x7f:
                        continue
                    key = chr(u)
                rank = (len(mods), code)
                if key not in best or rank < best[key][0]:
                    best[key] = (rank, code, mods)
        chars = {k: (c, m) for k, (_r, c, m) in best.items() if isinstance(k, str)}
        dead = {k: (c, m) for k, (_r, c, m) in best.items() if isinstance(k, int)}
        return (chars, dead) if chars else None
    finally:
        x.xkb_keymap_unref(keymap)
        x.xkb_context_unref(ctx)


class Keymap:
    """Caractère → touches à presser, selon une disposition."""

    def __init__(self, chars, dead=None, layout="us", source="intégrée"):
        self.chars, self.dead = chars, dead or {}
        self.layout, self.source = layout, source

    @classmethod
    def load(cls, layout=None, variant=None, run=subprocess.run, xkb=xkb_table):
        if layout is None:
            layout, variant = system_layout(run)
        table = xkb(layout, variant or "")
        if table:
            return cls(*table, layout=layout + (f"({variant})" if variant else ""), source="libxkbcommon")
        base = BUILTIN.get(layout) or BUILTIN["us"]
        name = layout if layout in BUILTIN else "us"
        if name != layout:
            log.warning("disposition %s inconnue sans libxkbcommon : tables us", layout)
        return cls(*base, layout=name, source="intégrée")

    def strokes(self, ch):
        """[(code, mods), …] pour taper `ch` ; [] s'il est introuvable."""
        if ch in self.chars:
            return [self.chars[ch]]
        if ch == "\n":
            return [(KEY_ENTER, ())]
        if ch == "\t":
            return [(KEY_TAB, ())]
        decomposed = unicodedata.normalize("NFD", ch)
        if len(decomposed) == 2 and decomposed[1] in DEAD:
            dead = self.dead.get(DEAD[decomposed[1]])
            base = self.chars.get(decomposed[0])
            if dead and base:
                return [dead, base]
        return []


# ---- traduction des événements du protocole en trames evdev -----------------------------------

def _press(code, mods=()):
    """Trames : modificateurs enfoncés, touche enfoncée puis relâchée, modificateurs relâchés."""
    mods = [MOD_KEYS[m] for m in mods]
    frames = [[(EV_KEY, m, 1) for m in mods]] if mods else []
    frames += [[(EV_KEY, code, 1)], [(EV_KEY, code, 0)]]
    if mods:
        frames.append([(EV_KEY, m, 0) for m in reversed(mods)])
    return frames


class Translator:
    """Événements du protocole (`docs/entree.md`) → trames d'événements evdev (type, code,
    valeur) ; chaque trame est suivie d'un SYN_REPORT à l'écriture."""

    def __init__(self, keymap):
        self.keymap = keymap
        self.held = set()                # boutons et touches enfoncés
        self.watched = False             # pilotage en cours : `alive` attendu, sinon on relâche

    def key_code(self, key):
        """(code, mods de la disposition) d'un nom de touche ; None si inconnu."""
        if key in NAMED_KEYS:
            return NAMED_KEYS[key], ()
        if isinstance(key, str) and len(key) == 1:
            strokes = self.keymap.strokes(key) or self.keymap.strokes(key.lower())
            if len(strokes) == 1:
                return strokes[0]
            if key.lower() in KEY_LETTER:
                return KEY_LETTER[key.lower()], ()
            if key in KEY_DIGIT:
                return KEY_DIGIT[key], ()
        return None

    def frames(self, ev):
        t = ev.get("t")
        if t == "text":
            out = []
            for ch in ev["text"]:
                strokes = self.keymap.strokes(ch)
                if not strokes:
                    log.warning("caractère introuvable dans la disposition %s : %r (ignoré)",
                                self.keymap.layout, ch)
                for code, mods in strokes:
                    out += _press(code, mods)
            return out
        if t == "key":
            found = self.key_code(ev["key"])
            if found is None:
                log.warning("touche inconnue : %r (ignorée)", ev["key"])
                return []
            code, mods = found
            # Ctrl+Maj+… : les modificateurs demandés, plus ceux du caractère (Maj, AltGr)
            wanted = [m for m in ("ctrl", "shift", "alt", "meta") if m in ev.get("mods", ())]
            return _press(code, wanted + [m for m in mods if m not in wanted])
        if t == "alive":
            self.watched = True
            return []
        if t == "code":
            from .server import bridge_input
            code = bridge_input.CODES[ev["code"]]
            self.watched = True
            (self.held.add if ev["down"] else self.held.discard)(code)
            return [[(EV_KEY, code, 1 if ev["down"] else 0)]]
        if t == "move":
            frame = [(EV_REL, r, v) for r, v in ((REL_X, ev["dx"]), (REL_Y, ev["dy"])) if v]
            return [frame] if frame else []
        if t == "click":
            code = BTN[ev["button"]]
            return [[(EV_KEY, code, 1)], [(EV_KEY, code, 0)]] * ev["count"]
        if t == "button":
            code = BTN[ev["button"]]
            (self.held.add if ev["down"] else self.held.discard)(code)
            return [[(EV_KEY, code, 1 if ev["down"] else 0)]]
        if t == "scroll":
            # dy > 0 : vers le bas (comme deltaY du navigateur) ; REL_WHEEL > 0 : vers le haut
            frame = [(EV_REL, r, v) for r, v in ((REL_WHEEL, -ev["dy"]), (REL_HWHEEL, ev["dx"])) if v]
            return [frame] if frame else []
        return []

    def release_all(self):
        frames = [[(EV_KEY, code, 0)] for code in sorted(self.held)]
        self.held.clear()
        self.watched = False
        return frames


class Injector:
    """Valide puis applique des événements : `writer(frames)` les écrit (uinput, ou faux en test)."""

    def __init__(self, translator, writer, sleep=time.sleep, gap=FRAME_GAP_S):
        self.translator, self.writer = translator, writer
        self.sleep, self.gap = sleep, gap

    def apply(self, events):
        from .server import bridge_input, rpc
        for raw in events or ():
            try:
                ev = bridge_input.clean_event(raw)
            except rpc.RpcError as e:
                log.warning("événement ignoré : %s", e.message)
                continue
            for frame in self.translator.frames(ev):
                self.writer([frame])
                if self.gap:
                    self.sleep(self.gap)

    @property
    def watched(self):
        return self.translator.watched

    def release_all(self):
        frames = self.translator.release_all()
        if frames:
            self.writer(frames)


# ---- uinput (ioctl bruts) ---------------------------------------------------------------------

def _ioc(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("U") << 8) | nr


UI_DEV_CREATE = _ioc(0, 1, 0)
UI_DEV_DESTROY = _ioc(0, 2, 0)
SETUP_FMT = "HHHH80sI"                                  # struct uinput_setup
UI_DEV_SETUP = _ioc(1, 3, struct.calcsize(SETUP_FMT))
UI_SET_EVBIT = _ioc(1, 100, 4)
UI_SET_KEYBIT = _ioc(1, 101, 4)
UI_SET_RELBIT = _ioc(1, 102, 4)
EVENT_FMT = "llHHi"                                     # struct input_event (timeval, type, code, value)
BUS_VIRTUAL = 0x06


def pack_frames(frames):
    """Octets à écrire dans /dev/uinput : chaque trame suivie d'un SYN_REPORT."""
    out = bytearray()
    for frame in frames:
        for typ, code, value in frame:
            out += struct.pack(EVENT_FMT, 0, 0, typ, code, value)
        out += struct.pack(EVENT_FMT, 0, 0, EV_SYN, SYN_REPORT, 0)
    return bytes(out)


class Uinput:
    """Périphérique virtuel « CCS clavier-souris » : clavier complet, souris relative, molettes."""

    def __init__(self, path=UINPUT, name=DEVICE_NAME, ioctl=fcntl.ioctl, settle=0.3):
        self.fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        self._ioctl = ioctl
        try:
            for ev in (EV_SYN, EV_KEY, EV_REL):
                ioctl(self.fd, UI_SET_EVBIT, ev)
            for code in list(range(1, 256)) + sorted(BTN.values()):
                ioctl(self.fd, UI_SET_KEYBIT, code)
            for rel in (REL_X, REL_Y, REL_HWHEEL, REL_WHEEL):
                ioctl(self.fd, UI_SET_RELBIT, rel)
            ioctl(self.fd, UI_DEV_SETUP, struct.pack(SETUP_FMT, BUS_VIRTUAL, 0x1209, 0xcc5e, 1,
                                                     name.encode()[:79], 0))
            ioctl(self.fd, UI_DEV_CREATE)
        except OSError:
            os.close(self.fd)
            raise
        time.sleep(settle)               # le temps que la session découvre le périphérique

    def write(self, frames):
        os.write(self.fd, pack_frames(frames))

    def close(self):
        if self.fd is None:
            return
        try:
            self._ioctl(self.fd, UI_DEV_DESTROY)
        except OSError:
            pass
        os.close(self.fd)
        self.fd = None


# ---- droits ------------------------------------------------------------------------------------

class EntreeError(Exception):
    pass


GROUP_HINT = ("paquet ccs 1.34.1 ou plus récent (accès donné à l'utilisateur connecté au poste), "
              "ou ajoute ton compte au groupe input (sudo usermod -aG input $USER) puis ouvre une "
              "nouvelle session")


def uinput_access(path=UINPUT, access=os.access, exists=os.path.exists):
    """(utilisable, explication)."""
    if not exists(path):
        return False, (f"{path} absent : module uinput non chargé (sudo modprobe uinput ; le paquet "
                       "le charge au démarrage par /usr/lib/modules-load.d/ccs-uinput.conf)")
    if not access(path, os.R_OK | os.W_OK):
        try:
            members = grp.getgrnam("input")
            mine = members.gr_gid in os.getgroups()
            listed = (os.environ.get("USER") or "") in members.gr_mem
        except KeyError:
            mine = listed = False
        if listed and not mine:
            return False, (f"pas le droit d'écrire dans {path} : ton compte est dans le groupe input "
                           "mais cette session ne le sait pas encore, ouvre une nouvelle session")
        return False, f"pas le droit d'écrire dans {path} : {GROUP_HINT}"
    return True, "accessible"


# ---- agent (service ccs-entree) ---------------------------------------------------------------

class Agent:
    def __init__(self, transport, name, label, injector, clock=time.monotonic):
        self.transport = transport
        self.name, self.label = name, label
        self.injector = injector
        self.clock = clock
        self.client = None
        self.queue = asyncio.Queue(MAX_PENDING)
        self._worker = None
        self._lost = False               # envoi ignoré : un relâchement a pu se perdre
        self._stop = asyncio.Event()

    def on_event(self, event, data):
        if event != "input" or data.get("target") != self.name:
            return
        try:
            self.queue.put_nowait(data.get("events") or [])
        except asyncio.QueueFull:
            self._lost = True
            log.warning("trop d'envois en attente : envoi ignoré")

    async def work(self):
        while True:
            wait = IDLE_RELEASE_S if self.injector.watched else None
            try:
                events = await asyncio.wait_for(self.queue.get(), wait)
            except asyncio.TimeoutError:
                events = None
            try:
                if events is not None:
                    await asyncio.to_thread(self.injector.apply, events)
                if events is None or (self._lost and self.queue.empty()):
                    self._lost = False
                    await asyncio.to_thread(self.injector.release_all)
            except OSError as e:
                log.warning("écriture uinput : %s", e)

    async def announce(self):
        await self.client.call("input.announce", device=self.name, label=self.label,
                               system="linux", keyboard=True, mouse=True, raw=True)

    async def run(self):
        from .remote.client import BridgeClient
        self.client = BridgeClient(self.transport)
        self.client.on_event = self.on_event
        self._worker = asyncio.ensure_future(self.work())
        await self.client.connect()
        last = -1e9
        try:
            while not self._stop.is_set():
                if self.clock() - last >= ANNOUNCE_EVERY and self.client.online:
                    try:
                        await self.announce()
                        last = self.clock()
                    except Exception as e:  # noqa: BLE001 — pont coupé : on réessaie
                        log.warning("annonce : %s", e)
                        last = self.clock() - ANNOUNCE_EVERY + 5
                try:
                    await asyncio.wait_for(self._stop.wait(), POLL_S)
                except asyncio.TimeoutError:
                    pass
        finally:
            await self.shutdown()

    async def shutdown(self):
        if self._worker:
            self._worker.cancel()
        try:
            self.injector.release_all()
        except OSError:
            pass
        if self.client:
            try:
                if self.client.online:
                    await self.client.call("input.forget", device=self.name)
            except Exception:  # noqa: BLE001
                pass
            await self.client.close()

    def stop(self):
        self._stop.set()


def _identity():
    from . import audio, network
    try:
        return audio.identity(network.status())[0]
    except (audio.AudioError, network.NetworkError) as e:
        raise EntreeError(str(e)) from None


def wait_ready(sleep=time.sleep):
    """Attend le droit sur /dev/uinput et un serveur appairé ; renvoie la liaison au serveur.

    Le service part au démarrage du PC, avant l'ouverture de la session de bureau qui donne le droit
    (`uaccess`), et parfois avant l'ajout du serveur. Chaque raison n'est dite qu'une fois."""
    from . import audio
    told = None
    while True:
        ok, why = uinput_access()
        if ok:
            try:
                return audio.server_transport()
            except audio.AudioError as e:
                why = str(e)
        if why != told:
            log.warning("clavier et souris à distance en attente : %s", why)
            told = why
        sleep(WAIT_S)


def run_agent():
    """`ccs input agent` : tourne jusqu'à SIGTERM/SIGINT."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    transport = wait_ready()
    name = _identity()
    keymap = Keymap.load()
    log.info("disposition %s (%s)", keymap.layout, keymap.source)
    try:
        device = Uinput()
    except OSError as e:
        log.error("création du périphérique uinput impossible : %s (%s)", e, GROUP_HINT)
        return False
    agent = Agent(transport, name, platform.node() or name, Injector(Translator(keymap), device.write))

    async def main():
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, agent.stop)
        await agent.run()
    try:
        asyncio.run(main())
    finally:
        device.close()
    return True


def service(action, run=subprocess.run):
    """systemctl --user enable --now / disable --now ccs-entree."""
    argv = ["systemctl", "--user", *(["enable", "--now"] if action == "on" else ["disable", "--now"]),
            SERVICE]
    try:
        r = run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or "").strip()


def check(run=subprocess.run, access=None, status=None, keymap=None):
    """`ccs input status` : ce qui manque pour que ce PC soit piloté à distance."""
    from . import audio, network
    ok, why = access() if access else uinput_access()
    lines = [f"Accès à {UINPUT} : {why}"]
    km = keymap or Keymap.load(run=run)
    lines.append(f"Disposition : {km.layout} ({'libxkbcommon' if km.source == 'libxkbcommon' else 'tables intégrées'})")
    try:
        name, ip = audio.identity(status if status is not None else network.status())
        lines.append(f"Réseau maillé : {name} ({ip})")
    except (audio.AudioError, network.NetworkError) as e:
        lines.append(f"Réseau maillé : {e}")
    try:
        r = run(["systemctl", "--user", "is-active", SERVICE], capture_output=True, text=True, timeout=10)
        state = (r.stdout or "").strip() or "inconnu"
    except (OSError, subprocess.SubprocessError):
        state = "inconnu"
    lines.append(f"Service {SERVICE} : {state}")
    return lines


def describe(listing, me=None):
    devices = (listing or {}).get("devices") or []
    if not devices:
        return ["Aucun PC annoncé (service ccs-entree actif sur le PC à piloter ?)."]
    out = []
    for d in devices:
        what = " + ".join(w for w, k in (("clavier", "keyboard"), ("souris", "mouse")) if d.get(k))
        mark = " (ce PC)" if d["device"] == me else ""
        out.append(f"{d['label']} [{d['device']}]{mark} : {what or 'rien'}, {d.get('system')}, "
                   f"vu il y a {d.get('age', 0):.0f} s")
    return out
