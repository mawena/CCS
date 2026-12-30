"""Raccourcis clavier de la fenêtre, captés avant le champ de saisie et le terminal (comme le web)."""

from PyQt6.QtCore import QEvent, QObject, Qt

K, M = Qt.Key, Qt.KeyboardModifier
CTRL, ALT, SHIFT = M.ControlModifier, M.AltModifier, M.ShiftModifier

TOUCHES = {
    (K.Key_K, CTRL): "palette", (K.Key_N, CTRL): "nouvelle", (K.Key_W, CTRL): "fermer",
    (K.Key_Q, CTRL): "quitter", (K.Key_F11, M.NoModifier): "plein", (K.Key_F, CTRL): "chercher",
    (K.Key_Left, ALT): "precedent", (K.Key_Right, ALT): "suivant",
    (K.Key_Tab, CTRL): "suivant", (K.Key_Backtab, CTRL | SHIFT): "precedent",
    (K.Key_Escape, CTRL): "saisie",
}
# Le terminal garde ces touches : elles y ont un sens (effacer une ligne, un mot, chercher…).
AU_TERMINAL = {"palette", "nouvelle", "fermer", "quitter", "chercher"}


class Raccourcis(QObject):
    def __init__(self, pont, window):
        super().__init__(window)
        self.pont, self.window = pont, window

    def nom(self, event):
        mods = event.modifiers() & (CTRL | ALT | SHIFT | M.MetaModifier)
        key = Qt.Key(event.key()) if event.key() in Qt.Key else None
        found = TOUCHES.get((key, mods))
        focus = self.window.activeFocusItem()
        kind = focus.metaObject().className() if focus is not None else ""
        if found:
            return None if "VueTerminal" in kind and found in AU_TERMINAL else found
        # « / » : sur beaucoup de claviers (AZERTY) il se tape avec Maj, d'où la lecture du texte
        if key == K.Key_Slash or event.text() == "/":
            if mods & CTRL:
                return "aide"
            typing = "TextInput" in kind or "TextEdit" in kind or "TextField" in kind or "TextArea" in kind
            return "barre" if not typing and "VueTerminal" not in kind and not mods & ALT else None
        return None

    def eventFilter(self, _obj, event):
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            return False
        name = self.nom(event)
        if not name:
            return False
        event.accept()
        if kind == QEvent.Type.KeyPress:
            self.pont.raccourci.emit(name)
        return True
