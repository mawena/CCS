"""Terminal natif : pseudo-terminal du pont, émulé par pyte et dessiné par Qt (ni xterm.js ni VTE)."""

import time

import pyte
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal, pyqtSlot, QObject
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication
from PyQt6.QtQuick import QQuickPaintedItem

HISTORY = 5000
PRIVATE = 5                                  # pyte range les modes privés décalés de 5 bits
ALT = {1049 << PRIVATE, 1047 << PRIVATE, 47 << PRIVATE}
CURSOR_KEYS, PASTE = 1 << PRIVATE, 2004 << PRIVATE
NAMES = ("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
DARK = ("#2b2b30", "#e5685c", "#4caf7a", "#d9a03f", "#6f9be8", "#b889e0", "#4fb3bf", "#d0d0d6",
        "#6b6b75", "#f08a80", "#74cc9b", "#ecc06c", "#97b8f2", "#cfaaf0", "#7fd0d9", "#ffffff")
LIGHT = ("#1e1e22", "#b3261e", "#22703f", "#8a5300", "#2456b3", "#7b3fb0", "#0f6b78", "#5a5a63",
         "#71717a", "#c0392b", "#2f7d4f", "#a66a00", "#3a6fd0", "#9457c9", "#1c8492", "#3f3f46")


class Ecran(pyte.HistoryScreen):
    """HistoryScreen, avec l'écran secondaire (vim, less, htop) que pyte ne connaît pas."""

    def __init__(self, cols, rows):
        self._kept = None
        super().__init__(cols, rows, history=HISTORY, ratio=0.5)

    def set_mode(self, *modes, **kwargs):
        before = set(self.mode)
        super().set_mode(*modes, **kwargs)
        if self._kept is None and ALT & (self.mode - before):
            self._kept = ({y: dict(line) for y, line in self.buffer.items()}, self.cursor.x, self.cursor.y)
            self.erase_in_display(2)
            self.cursor_position()

    def reset_mode(self, *modes, **kwargs):
        before = set(self.mode)
        super().reset_mode(*modes, **kwargs)
        if self._kept is not None and ALT & (before - self.mode):
            lines, x, y = self._kept
            self._kept = None
            self.buffer.clear()
            for row, line in lines.items():
                if row < self.lines:
                    self.buffer[row].update(line)
            self.cursor.x, self.cursor.y = min(x, self.columns - 1), min(y, self.lines - 1)
            self.dirty.update(range(self.lines))

    @property
    def alternate(self):
        return self._kept is not None

    def report_device_status(self, mode=0, **kwargs):       # kwargs : variantes privées (« CSI ? 6 n »)
        if not kwargs.get("private"):
            super().report_device_status(mode)

    def report_device_attributes(self, mode=0, **kwargs):
        if not kwargs.get("private"):
            super().report_device_attributes(mode)


KEYS = {Qt.Key.Key_Up: "A", Qt.Key.Key_Down: "B", Qt.Key.Key_Right: "C", Qt.Key.Key_Left: "D",
        Qt.Key.Key_Home: "H", Qt.Key.Key_End: "F"}
TILDE = {Qt.Key.Key_Insert: 2, Qt.Key.Key_Delete: 3, Qt.Key.Key_PageUp: 5, Qt.Key.Key_PageDown: 6,
         Qt.Key.Key_F5: 15, Qt.Key.Key_F6: 17, Qt.Key.Key_F7: 18, Qt.Key.Key_F8: 19, Qt.Key.Key_F9: 20,
         Qt.Key.Key_F10: 21, Qt.Key.Key_F12: 24}
FN = {Qt.Key.Key_F1: "P", Qt.Key.Key_F2: "Q", Qt.Key.Key_F3: "R", Qt.Key.Key_F4: "S"}


def encode(key, mods, text, application=False):
    """Touche Qt → octets attendus par un terminal xterm ; "" si elle ne donne rien."""
    M = Qt.KeyboardModifier
    ctrl, alt, shift = bool(mods & M.ControlModifier), bool(mods & M.AltModifier), bool(mods & M.ShiftModifier)
    level = 1 + shift + 2 * alt + 4 * ctrl
    if key in KEYS:
        if level > 1:
            return f"\x1b[1;{level}{KEYS[key]}"
        return ("\x1bO" if application else "\x1b[") + KEYS[key]
    if key in TILDE:
        return f"\x1b[{TILDE[key]}" + (f";{level}" if level > 1 else "") + "~"
    if key in FN:
        return f"\x1b[1;{level}{FN[key]}" if level > 1 else "\x1bO" + FN[key]
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
        out = "\n" if shift else "\r"
    elif key == Qt.Key.Key_Backspace:
        out = "\x08" if ctrl else "\x7f"
    elif key == Qt.Key.Key_Backtab:
        return "\x1b[Z"
    elif key == Qt.Key.Key_Tab:
        out = "\t"
    elif key == Qt.Key.Key_Escape:
        out = "\x1b"
    elif ctrl and Qt.Key.Key_At <= key <= Qt.Key.Key_Underscore:
        out = chr(key - 64)
    elif ctrl and key == Qt.Key.Key_Space:
        out = "\x00"
    else:
        out = text
    return "\x1b" + out if alt and out else out


class Terminal(QObject):
    """Onglet terminal : mêmes propriétés qu'une discussion, pour la barre et la liste."""

    change = pyqtSignal()
    dessine = pyqtSignal()
    erreur = pyqtSignal(str)

    def __init__(self, pont, lien, cwd, title, term_id="", ident=""):
        super().__init__(pont)
        self.pont, self.lien, self._cwd, self._title = pont, lien, cwd, title
        self.term_id, self._id = term_id, ident
        self.command, self.path, self.infos = None, None, {}
        self.exited = self.gone = self.followed = False
        self.active_at = time.time()
        self.warned = 0
        self.screen = Ecran(80, 24)
        self.screen.write_process_input = self.saisir
        self.stream = pyte.Stream(self.screen)
        self.timer = QTimer(self, interval=16, singleShot=True)
        self.timer.timeout.connect(self.dessine)

    genre = pyqtProperty(str, lambda s: "term", constant=True)
    chatId = pyqtProperty(str, lambda s: s._id, constant=True)
    cle = pyqtProperty(str, lambda s: f"{s.lien.machine}~{s._id}", constant=True)
    machine = pyqtProperty(str, lambda s: s.lien.machine, constant=True)
    machineNom = pyqtProperty(str, lambda s: s.lien.nom, constant=True)
    cwd = pyqtProperty(str, lambda s: s._cwd, constant=True)
    sessionId = pyqtProperty(str, lambda s: "", constant=True)
    chemin = pyqtProperty(str, lambda s: "", constant=True)
    activite = pyqtProperty(float, lambda s: s.active_at, constant=True)
    titre = pyqtProperty(str, lambda s: s._title, notify=change)
    etat = pyqtProperty(str, lambda s: "stopped" if s.exited else "term", notify=change)
    etatTexte = pyqtProperty(str, lambda s: "Terminé" if s.exited else "Terminal", notify=change)
    infosTexte = pyqtProperty(str, lambda s: "{}", constant=True)

    def ask(self, method, callback=None, **params):
        self.pont.ask_on(self.lien, method, callback, **params)

    @pyqtSlot(str)
    def renommer(self, title):
        self._title = title.strip() or self._title
        self.change.emit()

    def attach(self, again=False):
        if not self.term_id:
            def opened(r, err):
                if err is not None:
                    self._write(f"Terminal impossible : {getattr(err, 'message', err)}\r\n")
                    self.exited = True
                    self.change.emit()
                    return
                self.term_id = str(r["term_id"])
                self.tailler(self.screen.columns, self.screen.lines, force=True)
            extra = {"command": self.command, "name": self._title} if self.command else {}
            self.ask("term.open", opened, cwd=self._cwd, cols=self.screen.columns, rows=self.screen.lines, **extra)
            return

        def got(r, err):
            if err is not None:
                if getattr(err, "code", "") == "introuvable":
                    self.disparu()
                return
            if again:
                self.screen.reset()
            self._write(r.get("output") or "")
            self.tailler(self.screen.columns, self.screen.lines, force=True)
        self.ask("term.attach", got, term_id=self.term_id)

    def recevoir(self, name, data):
        if name == "term.output":
            self._write(data.get("data") or "")
        elif name == "term.exit":
            self._write(f"\r\n[terminé, code {data.get('code')}]\r\n")
            self.exited = True
            self.change.emit()

    def disparu(self):
        """Le pont ne connaît plus ce terminal (il a redémarré) : dit une fois."""
        if not self.exited:
            self.exited = True
            self._write("\r\n[terminal fermé]\r\n")
            self.change.emit()

    def _write(self, text):
        if self.screen.history.position < self.screen.history.size:
            while self.screen.history.position < self.screen.history.size:
                before = self.screen.history.position
                self.screen.next_page()
                if self.screen.history.position == before:
                    break
        try:
            self.stream.feed(text)
        except Exception as e:               # séquence que pyte ne sait pas lire : le reste continue
            print(f"terminal : {e!r}")
            self.stream = pyte.Stream(self.screen)
        if not self.timer.isActive():
            self.timer.start()

    @pyqtSlot(str)
    def saisir(self, data):
        if not self.term_id or self.exited or not data:
            return

        def done(_r, err):
            if err is not None and time.time() - self.warned > 4:
                self.warned = time.time()
                self.erreur.emit(f"La saisie n'est pas partie : {getattr(err, 'message', err)}")
        self.ask("term.input", done, term_id=self.term_id, data=data)

    def tailler(self, cols, rows, force=False):
        same = (cols, rows) == (self.screen.columns, self.screen.lines)
        if not same:
            self.screen.resize(rows, cols)
        if self.term_id and not self.exited and (force or not same):
            self.ask("term.resize", term_id=self.term_id, cols=cols, rows=rows)

    @pyqtSlot(str)
    def coller(self, text):
        text = text.replace("\r\n", "\r").replace("\n", "\r")
        if PASTE in self.screen.mode:
            text = "\x1b[200~" + text.replace("\x1b", "") + "\x1b[201~"
        self.saisir(text)


class VueTerminal(QQuickPaintedItem):
    """Dessin, clavier, sélection et défilement d'un `Terminal`."""

    changee = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton)
        self.setFlag(self.Flag.ItemAcceptsInputMethod, True)
        self.setAntialiasing(False)
        self._term, self._dark, self._size = None, True, 13.0
        self._from = self._to = None
        self._blink = True
        self.beat = QTimer(self, interval=550)
        self.beat.timeout.connect(self._tick)
        self._metrics()
        self.widthChanged.connect(self._fit)
        self.heightChanged.connect(self._fit)

    def _metrics(self):
        self.font = QFont("JetBrains Mono")
        self.font.setStyleHint(QFont.StyleHint.Monospace)
        self.font.setPixelSize(round(self._size))
        m = QFontMetricsF(self.font)
        self.cw, self.ch, self.asc = m.horizontalAdvance("M"), round(m.height() * 1.05), m.ascent()

    @pyqtProperty(QObject, notify=changee)
    def terminal(self):
        return self._term

    @terminal.setter
    def terminal(self, term):
        if term is self._term:
            return
        self._term = term
        if term is not None:
            term.dessine.connect(self.update)
            self._fit()
        self.changee.emit()

    @pyqtProperty(bool, notify=changee)
    def sombre(self):
        return self._dark

    @sombre.setter
    def sombre(self, value):
        self._dark = value
        self.update()

    @pyqtProperty(float, notify=changee)
    def taille(self):
        return self._size

    @taille.setter
    def taille(self, value):
        self._size = min(24.0, max(9.0, value))
        self._metrics()
        self._fit()
        self.changee.emit()

    def _fit(self):
        if self._term is not None and self.width() > 60 and self.height() > 40 and self.isVisible():
            self._term.tailler(max(20, int(self.width() / self.cw)), max(4, int(self.height() / self.ch)))
            self.update()

    def itemChange(self, change, value):
        super().itemChange(change, value)
        if change == self.ItemChange.ItemVisibleHasChanged and self.isVisible():
            QTimer.singleShot(0, self._fit)

    def _tick(self):
        self._blink = not self._blink
        self.update()

    def focusInEvent(self, event):
        self._blink = True
        self.beat.start()
        self.update()

    def focusOutEvent(self, event):
        self.beat.stop()
        self.update()

    # ---- dessin -------------------------------------------------------------------------------
    def _color(self, name, bold, default):
        if name == "default":
            return default
        palette = DARK if self._dark else LIGHT
        bright = name.startswith("bright")
        base = name[6:] if bright else name
        base = "brown" if base == "yellow" else base
        if base in NAMES:
            return QColor(palette[NAMES.index(base) + (8 if bright else 0)])
        return QColor("#" + name) if len(name) == 6 else default

    def paint(self, painter):
        back, fore = (QColor("#161618"), QColor("#ececee")) if self._dark else (QColor("#ffffff"), QColor("#18181b"))
        painter.fillRect(QRectF(0, 0, self.width(), self.height()), back)
        if self._term is None:
            return
        screen, cw, ch = self._term.screen, self.cw, self.ch
        chosen = self._span()
        for y in range(screen.lines):
            line, x, top = screen.buffer[y], 0, y * ch
            while x < screen.columns:
                c = line[x]
                look, end, text = c[1:], x, []
                while end < screen.columns and line[end][1:] == look:
                    text.append(line[end].data)
                    end += 1
                fg, bg = self._color(c.fg, c.bold, fore), self._color(c.bg, False, back)
                if c.reverse:
                    fg, bg = bg, fg
                if bg != back:
                    painter.fillRect(QRectF(x * cw, top, (end - x) * cw + 0.5, ch), bg)
                if "".join(text).strip() or c.underscore or c.strikethrough:
                    font = QFont(self.font)
                    font.setBold(c.bold)
                    font.setItalic(c.italics)
                    font.setUnderline(c.underscore)
                    font.setStrikeOut(c.strikethrough)
                    painter.setFont(font)
                    painter.setPen(fg)
                    run = "".join(text)
                    if run.isascii() and len(run) == end - x:
                        painter.drawText(QPointF(x * cw, top + self.asc + 1), run)
                    else:                    # caractères larges, traits de cadre : chacun à sa place
                        for i, char in enumerate(text):
                            if char.strip():
                                painter.drawText(QPointF((x + i) * cw, top + self.asc + 1), char)
                x = end
            if chosen:
                (y1, x1), (y2, x2) = chosen
                if y1 <= y <= y2:
                    a, b = (x1 if y == y1 else 0), (x2 if y == y2 else screen.columns)
                    tint = QColor(fore)
                    tint.setAlpha(56)
                    painter.fillRect(QRectF(a * cw, top, (b - a) * cw, ch), tint)
        if not screen.cursor.hidden and not self._term.exited:
            at = QRectF(screen.cursor.x * cw, screen.cursor.y * ch, cw, ch)
            if not self.hasActiveFocus():
                painter.setPen(fore)
                painter.drawRect(at.adjusted(0.5, 0.5, -0.5, -0.5))
            elif self._blink:
                painter.fillRect(at, fore)
                painter.setPen(back)
                painter.setFont(self.font)
                painter.drawText(QPointF(at.x(), at.y() + self.asc + 1), screen.buffer[screen.cursor.y][min(screen.cursor.x, screen.columns - 1)].data)

    # ---- clavier --------------------------------------------------------------------------------
    def keyPressEvent(self, event):
        if self._term is None:
            return
        M, mods, key = Qt.KeyboardModifier, event.modifiers(), event.key()
        ctrl, shift = bool(mods & M.ControlModifier), bool(mods & M.ShiftModifier)
        if ctrl and key == Qt.Key.Key_C and (shift or self._span()):
            self.copier()
            return
        if (ctrl and shift and key == Qt.Key.Key_V) or (shift and key == Qt.Key.Key_Insert):
            self.coller()
            return
        if ctrl and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.taille = self._size + 1
            return
        if ctrl and key == Qt.Key.Key_Minus:
            self.taille = self._size - 1
            return
        if shift and not ctrl and key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
            self.defiler(1 if key == Qt.Key.Key_PageUp else -1)
            return
        data = encode(key, mods, event.text(), CURSOR_KEYS in self._term.screen.mode)
        if data:
            self._from = self._to = None
            self._blink = True
            self._term.saisir(data)
            event.accept()

    def inputMethodEvent(self, event):       # accents composés (^ + e)
        if self._term is not None and event.commitString():
            self._term.saisir(event.commitString())
        event.accept()

    def inputMethodQuery(self, query):
        if query == Qt.InputMethodQuery.ImEnabled:
            return True
        return super().inputMethodQuery(query)

    # ---- souris -----------------------------------------------------------------------------------
    def _cell(self, event):
        p, s = event.position(), self._term.screen
        return (min(max(int(p.y() / self.ch), 0), s.lines - 1), min(max(round(p.x() / self.cw), 0), s.columns))

    def _span(self):
        if self._from is None or self._to is None or self._from == self._to:
            return None
        return tuple(sorted((self._from, self._to)))

    def mousePressEvent(self, event):
        self.forceActiveFocus()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._term.coller(QGuiApplication.clipboard().text(QGuiApplication.clipboard().Mode.Selection))
            return
        self._from, self._to = self._cell(event), None
        self.update()

    def mouseMoveEvent(self, event):
        self._to = self._cell(event)
        self.update()

    def mouseReleaseEvent(self, event):
        if self._span():
            QGuiApplication.clipboard().setText(self._text(), QGuiApplication.clipboard().Mode.Selection)

    def mouseDoubleClickEvent(self, event):
        y, x = self._cell(event)
        line = self._term.screen.display[y]
        a = b = min(x, len(line) - 1)
        while a > 0 and not line[a - 1].isspace():
            a -= 1
        while b < len(line) and not line[b].isspace():
            b += 1
        self._from, self._to = (y, a), (y, b)
        self.update()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if not steps or self._term is None:
            return
        if self._term.screen.alternate:      # less, vim, htop : la molette fait défiler le programme
            self._term.saisir(encode(Qt.Key.Key_Up if steps > 0 else Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier,
                                     "", CURSOR_KEYS in self._term.screen.mode) * 3)
        else:
            self.defiler(1 if steps > 0 else -1)
        event.accept()

    def defiler(self, sens):
        self._term.screen.prev_page() if sens > 0 else self._term.screen.next_page()
        self.update()

    # ---- menu --------------------------------------------------------------------------------------
    def _text(self):
        span = self._span()
        if not span:
            return ""
        (y1, x1), (y2, x2) = span
        rows = self._term.screen.display
        out = [rows[y][x1 if y == y1 else 0:x2 if y == y2 else None].rstrip() for y in range(y1, y2 + 1)]
        return "\n".join(out)

    @pyqtSlot(result=bool)
    def aSelection(self):
        return self._span() is not None

    @pyqtSlot()
    def copier(self):
        if self._span():
            QGuiApplication.clipboard().setText(self._text())

    @pyqtSlot()
    def coller(self):
        self._term.coller(QGuiApplication.clipboard().text())

    @pyqtSlot()
    def toutSelectionner(self):
        self._from, self._to = (0, 0), (self._term.screen.lines - 1, self._term.screen.columns)
        self.update()

    @pyqtSlot()
    def effacer(self):
        self._term.screen.history.top.clear()
        self._term.saisir("\x0c")


