"""Clavier et souris à distance (`input.*`) : registre des PC qui acceptent des ordres de clavier
et de souris, et relais de ces ordres. Toujours traité sur ce serveur, comme `audio.*`.

Chaque PC (service `ccs-entree`, voir `ccs_app/entree.py`) s'annonce toutes les 30 s
(`input.announce`) et il est oublié 90 s après sa dernière annonce ; `input.forget` le retire
tout de suite. `input.send {target, events}` valide les événements (200 au plus) puis pousse
l'événement `input` `{target, events}` : seul l'appareil `target` l'applique (uinput).
Protocole complet : `docs/entree.md`.
"""

import re
import time

from . import rpc

ANNOUNCE_EVERY = 30
FORGET_AFTER = 90
MAX_DEVICES = 64
MAX_EVENTS = 200
MAX_TEXT = 2000
MAX_MOVE = 2000
MAX_SCROLL = 50
SYSTEMS = ("linux", "macos", "windows", "autre")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
MODS = ("ctrl", "shift", "alt", "meta")
BUTTONS = ("left", "right", "middle")
# noms de touches à la manière de KeyboardEvent.key (plus une lettre ou un chiffre seul, et " ")
KEYS = frozenset(
    ["Enter", "Backspace", "Tab", "Escape", "Delete", "Insert", "Home", "End", "PageUp",
     "PageDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "AudioVolumeUp",
     "AudioVolumeDown", "AudioVolumeMute", " "] + [f"F{i}" for i in range(1, 13)])

# touches physiques (KeyboardEvent.code) → code evdev, pour les appuis et relâchements réels
CODES = {
    "Escape": 1, "Minus": 12, "Equal": 13, "Backspace": 14, "Tab": 15, "BracketLeft": 26,
    "BracketRight": 27, "Enter": 28, "ControlLeft": 29, "Semicolon": 39, "Quote": 40,
    "Backquote": 41, "ShiftLeft": 42, "Backslash": 43, "Comma": 51, "Period": 52, "Slash": 53,
    "ShiftRight": 54, "NumpadMultiply": 55, "AltLeft": 56, "Space": 57, "CapsLock": 58,
    "NumLock": 69, "ScrollLock": 70, "Numpad7": 71, "Numpad8": 72, "Numpad9": 73,
    "NumpadSubtract": 74, "Numpad4": 75, "Numpad5": 76, "Numpad6": 77, "NumpadAdd": 78,
    "Numpad1": 79, "Numpad2": 80, "Numpad3": 81, "Numpad0": 82, "NumpadDecimal": 83,
    "IntlBackslash": 86, "F11": 87, "F12": 88, "IntlRo": 89, "NumpadEnter": 96,
    "ControlRight": 97, "NumpadDivide": 98, "PrintScreen": 99, "AltRight": 100, "Home": 102,
    "ArrowUp": 103, "PageUp": 104, "ArrowLeft": 105, "ArrowRight": 106, "End": 107,
    "ArrowDown": 108, "PageDown": 109, "Insert": 110, "Delete": 111, "AudioVolumeMute": 113,
    "AudioVolumeDown": 114, "AudioVolumeUp": 115, "NumpadEqual": 117, "Pause": 119,
    "NumpadComma": 121, "IntlYen": 124, "MetaLeft": 125, "MetaRight": 126, "ContextMenu": 127,
    "MediaTrackNext": 163, "MediaPlayPause": 164, "MediaTrackPrevious": 165, "MediaStop": 166,
    **{f"F{i}": 58 + i for i in range(1, 11)}, **{f"F{i}": 170 + i for i in range(13, 25)},
    **{f"Digit{c}": 2 + i for i, c in enumerate("1234567890")},
    **{f"Key{c}": start + i for start, row in ((16, "QWERTYUIOP"), (30, "ASDFGHJKL"), (44, "ZXCVBNM"))
       for i, c in enumerate(row)}}


def _invalid(text):
    return rpc.RpcError("invalide", text)


def _device_name(params, key):
    name = params.get(key)
    if not isinstance(name, str) or not NAME_RE.match(name.strip()):
        raise _invalid(f"Nom d'appareil invalide ({key}) : lettres, chiffres, points et tirets.")
    return name.strip()


def _int(v, bound, what):
    if isinstance(v, bool) or not isinstance(v, int) or not -bound <= v <= bound:
        raise _invalid(f"{what} invalide (entier de -{bound} à {bound}).")
    return v


def valid_key(key):
    return isinstance(key, str) and (key in KEYS or (len(key) == 1 and key.isalnum()))


def clean_event(ev):
    """Un événement validé et réduit à ses champs utiles ; RpcError s'il est invalide."""
    if not isinstance(ev, dict):
        raise _invalid("Événement invalide (objet attendu).")
    t = ev.get("t")
    if t == "text":
        text = ev.get("text")
        if not isinstance(text, str) or not text or len(text) > MAX_TEXT:
            raise _invalid(f"Texte invalide (1 à {MAX_TEXT} caractères).")
        return {"t": "text", "text": text}
    if t == "key":
        key = ev.get("key")
        if not valid_key(key):
            raise _invalid("Touche inconnue.")
        mods = ev.get("mods") or []
        if not isinstance(mods, list) or any(m not in MODS for m in mods):
            raise _invalid("Modificateurs invalides (ctrl, shift, alt, meta).")
        return {"t": "key", "key": key, "mods": [m for m in MODS if m in mods]}
    if t == "move":
        return {"t": "move", "dx": _int(ev.get("dx", 0), MAX_MOVE, "Déplacement"),
                "dy": _int(ev.get("dy", 0), MAX_MOVE, "Déplacement")}
    if t == "click":
        button = ev.get("button", "left")
        count = ev.get("count", 1)
        if button not in BUTTONS:
            raise _invalid("Bouton invalide (left, right, middle).")
        if count not in (1, 2) or isinstance(count, bool):
            raise _invalid("Nombre de clics invalide (1 ou 2).")
        return {"t": "click", "button": button, "count": count}
    if t == "button":
        button = ev.get("button", "left")
        if button not in BUTTONS:
            raise _invalid("Bouton invalide (left, right, middle).")
        if not isinstance(ev.get("down"), bool):
            raise _invalid("État du bouton invalide (down : true ou false).")
        return {"t": "button", "button": button, "down": ev["down"]}
    if t == "code":
        code = ev.get("code")
        if not isinstance(code, str) or code not in CODES:
            raise _invalid("Touche physique inconnue.")
        if not isinstance(ev.get("down"), bool):
            raise _invalid("État de la touche invalide (down : true ou false).")
        return {"t": "code", "code": code, "down": ev["down"]}
    if t == "alive":
        return {"t": "alive"}
    if t == "scroll":
        return {"t": "scroll", "dx": _int(ev.get("dx", 0), MAX_SCROLL, "Défilement"),
                "dy": _int(ev.get("dy", 0), MAX_SCROLL, "Défilement")}
    raise _invalid("Type d'événement inconnu (text, key, code, move, click, button, scroll, alive).")


def clean_events(events):
    if not isinstance(events, list) or not events:
        raise _invalid("Événements manquants (liste attendue).")
    if len(events) > MAX_EVENTS:
        raise _invalid(f"Trop d'événements ({MAX_EVENTS} au plus par envoi).")
    return [clean_event(e) for e in events]


class InputApi:
    def __init__(self, bridge, clock=time.time):
        self.bridge = bridge
        self.clock = clock
        self.devices = {}            # nom → annonce (+ "seen")
        bridge.add_handlers({
            "input.announce": self.announce, "input.forget": self.forget,
            "input.list": self.list, "input.send": self.send})
        hooks = getattr(bridge, "tick_hooks", None)
        if hooks is not None:
            hooks.append(self.sweep)

    def _alive(self):
        now = self.clock()
        return {n: d for n, d in self.devices.items() if now - d["seen"] <= FORGET_AFTER}

    def _public(self, d):
        return {k: d[k] for k in ("device", "label", "system", "keyboard", "mouse", "raw")} | \
            {"age": round(self.clock() - d["seen"], 1)}

    async def sweep(self):
        """Oublie les PC muets depuis 90 s."""
        self.devices = self._alive()

    async def announce(self, _conn, params):
        device = _device_name(params, "device")
        label = params.get("label") or device
        if not isinstance(label, str):
            raise _invalid("Nom affiché invalide.")
        system = params.get("system") or "autre"
        if system not in SYSTEMS:
            system = "autre"
        if device not in self.devices and len(self._alive()) >= MAX_DEVICES:
            raise _invalid("Trop d'appareils annoncés.")
        self.devices[device] = {
            "device": device, "label": label.strip()[:60] or device, "system": system,
            "keyboard": bool(params.get("keyboard", True)), "mouse": bool(params.get("mouse", True)),
            "raw": bool(params.get("raw", False)),      # accepte les appuis réels (`code`, `alive`)
            "seen": self.clock()}
        return {"ok": True, "every": ANNOUNCE_EVERY, "forget_after": FORGET_AFTER}

    async def forget(self, _conn, params):
        self.devices.pop(_device_name(params, "device"), None)
        return {"ok": True}

    async def list(self, _conn, _params):
        await self.sweep()
        return {"devices": sorted((self._public(d) for d in self.devices.values()),
                                  key=lambda d: d["label"].lower())}

    async def send(self, _conn, params):
        await self.sweep()
        target = _device_name(params, "target")
        events = clean_events(params.get("events"))
        if target not in self.devices:
            raise rpc.RpcError("introuvable", f"{target} n'est pas annoncé (service ccs-entree "
                                              "actif et réseau maillé connecté ?).")
        await self.bridge.broadcast("input", {"target": target, "events": events})
        return {"ok": True}
