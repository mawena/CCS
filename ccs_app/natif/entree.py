"""Capture du clavier et de la souris pour le sous-onglet Pilotage (équivalent de web/pilotage.js).

Qt n'a ni verrouillage du pointeur ni verrou clavier : un filtre d'événements sur la fenêtre avale
tout (avant les raccourcis de CCS), le pointeur est caché et ramené au centre (X11), et la capture
complète demande le plein écran et la saisie exclusive du clavier. Sous Wayland, le bureau refuse ces
deux dernières choses : le pointeur reste borné à l'écran et Super, Alt+Tab restent au bureau.
Ctrl+Alt+Q rend la main dans tous les cas."""

import json

from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QCursor, QGuiApplication, QPointingDevice, QWindow
from PyQt6.QtQml import qmlRegisterType
from PyQt6.QtQuick import QQuickWindow  # noqa: F401 : pour que la fenêtre QML arrive avec son type

from ..server.bridge_input import CODES

NOMS = {code: nom for nom, code in CODES.items()}            # code evdev → KeyboardEvent.code
ALIVE_MS, MOVE_MS = 1000, 16
BOUTONS = {Qt.MouseButton.LeftButton: "left", Qt.MouseButton.MiddleButton: "middle", Qt.MouseButton.RightButton: "right"}
K = Qt.Key
TOUCHES = {K.Key_Escape: "Escape", K.Key_Tab: "Tab", K.Key_Backtab: "Tab", K.Key_Return: "Enter", K.Key_Enter: "Enter",
           K.Key_Backspace: "Backspace", K.Key_Delete: "Delete", K.Key_Insert: "Insert", K.Key_Home: "Home",
           K.Key_End: "End", K.Key_PageUp: "PageUp", K.Key_PageDown: "PageDown", K.Key_Up: "ArrowUp",
           K.Key_Down: "ArrowDown", K.Key_Left: "ArrowLeft", K.Key_Right: "ArrowRight",
           K.Key_VolumeUp: "AudioVolumeUp", K.Key_VolumeDown: "AudioVolumeDown", K.Key_VolumeMute: "AudioVolumeMute",
           **{K(K.Key_F1.value + i): f"F{i + 1}" for i in range(12)}}


def code_physique(scancode):
    """Code XKB (evdev + 8, sous X11 comme sous Wayland) → nom web de la touche, ou ""."""
    return NOMS.get(scancode - 8, "")


def depuis_touche(key, mods, text):
    """Touche pour un PC sans appuis réels : {t: text} ou {t: key}, ou None."""
    M = Qt.KeyboardModifier
    noms = [n for bit, n in ((M.ControlModifier, "ctrl"), (M.ShiftModifier, "shift"), (M.AltModifier, "alt"),
                             (M.MetaModifier, "meta")) if mods & bit]
    name = TOUCHES.get(Qt.Key(key)) if key in Qt.Key else None
    if name:
        return {"t": "key", "key": name, "mods": noms}
    if not {"ctrl", "alt", "meta"} & set(noms):
        return {"t": "text", "text": text} if text and text.isprintable() else None
    if 32 <= key < 127 and (chr(key).isalnum() or key == 32):
        return {"t": "key", "key": chr(key).lower(), "mods": noms}
    return None


def est_sortie(key, mods, scancode):
    """Ctrl+Alt+Q, avec le Q de la disposition locale ; à défaut de lettre, la position."""
    M = Qt.KeyboardModifier
    if not (mods & M.ControlModifier and mods & M.AltModifier):
        return False
    if K.Key_A.value <= key <= K.Key_Z.value:
        return key == K.Key_Q.value
    return code_physique(scancode) in ("KeyQ", "KeyA")


def crans(delta, reste=0):
    """Molette → (crans, reste) : grands pas d'une vraie molette, petits pas d'un pavé cumulés."""
    if not delta:
        return 0, reste
    signe = 1 if delta > 0 else -1
    if abs(delta) >= 50:
        return signe * min(50, max(1, round(abs(delta) / 120))), 0
    total = reste + delta
    n = int(total / 40)
    return n, total - n * 40


class Capture(QObject):
    change = pyqtSignal()
    envoi = pyqtSignal(str)                  # liste d'événements `input.send`, en JSON
    echec = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._window, self._raw, self._plein, self._verrou = None, False, False, False
        self._speed, self._avant, self._last, self._saut = 1.0, None, None, False
        self._codes, self._boutons = [], []
        self._dx = self._dy = self._resteX = self._resteY = 0.0
        self._alive = QTimer(self, interval=ALIVE_MS)
        self._alive.timeout.connect(lambda: self._send({"t": "alive"}))
        self._move = QTimer(self, interval=MOVE_MS, singleShot=True)
        self._move.timeout.connect(self._flush)

    wayland = staticmethod(lambda: QGuiApplication.platformName().startswith("wayland"))
    actif = pyqtProperty(bool, lambda s: s._window is not None, notify=change)
    verrou = pyqtProperty(bool, lambda s: s._verrou, notify=change)
    pleinEcran = pyqtProperty(bool, lambda s: s._plein, notify=change)
    completPossible = pyqtProperty(bool, lambda s: not s.wayland(), constant=True)

    def _set_speed(self, value):
        self._speed = min(3.0, max(0.5, value))

    vitesse = pyqtProperty(float, lambda s: s._speed, _set_speed)

    # ---- début et fin ----------------------------------------------------------------------------
    @pyqtSlot(QObject, bool, bool, float)
    def demarrer(self, window, raw, complet, vitesse):
        if self._window is not None:
            return
        if not isinstance(window, QWindow):
            self.echec.emit("fenêtre introuvable")
            return
        self._window, self._raw, self._plein = window, raw, complet
        self._set_speed(vitesse)
        self._last, self._saut = None, False
        window.installEventFilter(self)          # posé après les raccourcis : il passe avant eux
        QGuiApplication.setOverrideCursor(QCursor(Qt.CursorShape.BlankCursor))
        if complet:
            self._avant = window.visibility()
            window.showFullScreen()
            self._verrou = window.setKeyboardGrabEnabled(True) and not self.wayland()
            window.setMouseGrabEnabled(True)
        self._recentrer()
        if raw:
            self._alive.start()
        self.change.emit()

    @pyqtSlot()
    def arreter(self):
        window = self._window
        if window is None:
            return
        self._alive.stop()
        self._move.stop()
        relache = [{"t": "code", "code": c, "down": False} for c in reversed(self._codes)]
        relache += [{"t": "button", "button": b, "down": False} for b in self._boutons]
        if relache:
            self._send(*relache)
        self._codes, self._boutons = [], []
        self._dx = self._dy = self._resteX = self._resteY = 0.0
        self._window = None
        window.removeEventFilter(self)
        QGuiApplication.restoreOverrideCursor()
        if self._plein:
            window.setKeyboardGrabEnabled(False)
            window.setMouseGrabEnabled(False)
            window.setVisibility(self._avant)
        self._plein = self._verrou = False
        self.change.emit()

    # ---- envoi -----------------------------------------------------------------------------------
    def _send(self, *events):
        self.envoi.emit(json.dumps(events, ensure_ascii=False))

    def _flush(self):
        x, y = int(self._dx), int(self._dy)
        if x or y:
            self._dx -= x
            self._dy -= y
            self._send({"t": "move", "dx": max(-2000, min(2000, x)), "dy": max(-2000, min(2000, y))})

    def _recentrer(self):
        if self.wayland():
            return
        centre = QPoint(self._window.width() // 2, self._window.height() // 2)
        QCursor.setPos(self._window.mapToGlobal(centre))
        self._saut = True

    # ---- événements de la fenêtre ----------------------------------------------------------------
    def eventFilter(self, _obj, event):
        if self._window is None:
            return False
        kind, T = event.type(), QEvent.Type
        if kind == T.ShortcutOverride:
            event.accept()
        elif kind in (T.KeyPress, T.KeyRelease):
            self._key(event, kind == T.KeyPress)
        elif kind == T.MouseMove:
            self._moved(event.position())
        elif kind in (T.MouseButtonPress, T.MouseButtonDblClick, T.MouseButtonRelease):
            self._button(event.button(), kind != T.MouseButtonRelease)
        elif kind == T.Wheel:
            self._wheel(event)
        elif kind in (T.FocusOut, T.WindowDeactivate, T.Hide, T.Close):
            self.arreter()
            return False
        elif kind == T.ContextMenu:
            pass
        else:
            return False
        event.accept()
        return True

    def _key(self, event, down):
        key, mods, scancode = event.key(), event.modifiers(), event.nativeScanCode()
        if down and (est_sortie(key, mods, scancode) or (key == K.Key_Escape.value and not self._verrou)):
            self.arreter()
            return
        if not self._raw:
            found = depuis_touche(key, mods, event.text()) if down else None
            if found:
                self._send(found)
            return
        code = code_physique(scancode)
        # la répétition est faite par le PC piloté ; jamais de relâchement d'un appui non envoyé
        if event.isAutoRepeat() or not code or (code in self._codes) == down:
            return
        self._codes.append(code) if down else self._codes.remove(code)
        self._send({"t": "code", "code": code, "down": down})

    def _moved(self, pos):
        centre = QPointF(self._window.width() // 2, self._window.height() // 2)
        # après un retour au centre, le premier mouvement parti de là se mesure depuis le centre
        if self._saut:
            avant = (min(self._window.width(), self._window.height()) / 8 if self._last is None
                     else (pos - self._last).manhattanLength())
            if (pos - centre).manhattanLength() < avant:
                self._last, self._saut = centre, False
        if self._last is not None:
            d = pos - self._last
            self._dx += d.x() * self._speed
            self._dy += d.y() * self._speed
            if not self._move.isActive():
                self._move.start()
        self._last = pos
        if not self._saut and (pos - centre).manhattanLength() > min(self._window.width(), self._window.height()) / 4:
            self._recentrer()

    def _button(self, button, down):
        name = BOUTONS.get(button)
        if not name or (name in self._boutons) == down:
            return
        self._flush()
        self._boutons.append(name) if down else self._boutons.remove(name)
        self._send({"t": "button", "button": name, "down": down})

    def _wheel(self, event):
        device = event.pointingDevice()
        pad = device is not None and device.type() == QPointingDevice.DeviceType.TouchPad
        delta = event.pixelDelta() if pad and not event.pixelDelta().isNull() else event.angleDelta()
        dx, self._resteX = crans(-delta.x(), self._resteX)
        dy, self._resteY = crans(-delta.y(), self._resteY)
        if dx or dy:
            self._send({"t": "scroll", "dx": dx, "dy": dy})


_enregistre = False


def enregistrer():
    """Rend le type `Capture` visible du QML (`import CCS.Entree 1.0`) ; avant le chargement."""
    global _enregistre
    if not _enregistre:
        qmlRegisterType(Capture, "CCS.Entree", 1, 0, "Capture")
        _enregistre = True
