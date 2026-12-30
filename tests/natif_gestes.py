"""Gestes à la souris dans l'application native, avec un pont muet (lancé par test_natif)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PyQt6.QtCore import (Q_ARG, QEvent, QEventLoop, QMetaObject, QPointF, QSettings,  # noqa: E402
                          Qt, QTimer)  # noqa: E402
from PyQt6.QtGui import QMouseEvent  # noqa: E402

from ccs_app.natif import app, pont  # noqa: E402

CHOIX = '```ccs\n{"type":"choix","titre":"T","options":["Oui"]}\n```\n\nVoir `ccs_app/x.py`.'


class Muet(pont.Pont):
    def demarrer(self):
        pass


def ready(application, engine, bridge):
    win = engine.rootObjects()[0]
    win.resize(1300, 800)
    chats = {}
    for name in "ABCD":
        chats[name] = bridge._add(name, "/tmp", "Onglet " + name, None, None, {})
        chats[name].followed = True
    chats["A"].receive({"event": {"type": "AssistantText", "msg_id": "m", "text": CHOIX}})
    win.setProperty("page", "sessions")
    bridge.chatsChange.emit()
    bridge.montrer(chats["A"])
    errors = []

    def wait(ms=150):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def items(root=None):
        for it in (root or win.contentItem()).childItems():
            yield it
            yield from items(it)

    def tabs():
        """Onglets de la barre, de gauche à droite : (nom, centre)."""
        found = []
        for it in items():
            data = it.property("modelData")
            if it.property("dehors") is not None and data in chats.values() and it.isVisible():
                found.append((it.mapToScene(QPointF(it.width() / 2 - 10, it.height() / 2)), it.width(), data.titre[-1]))
        return sorted(found, key=lambda f: f[0].x())

    def order():
        return "".join(t[2] for t in tabs())

    def where(name):
        return next(t[0] for t in tabs() if t[2] == name)

    def mouse(kind, pos, button=Qt.MouseButton.LeftButton, down=True):
        held = Qt.MouseButton.LeftButton if down else Qt.MouseButton.NoButton
        application.sendEvent(win, QMouseEvent(kind, pos, win.mapToGlobal(pos), button, held,
                                               Qt.KeyboardModifier.NoModifier))

    def press(pos):
        mouse(QEvent.Type.MouseMove, pos, Qt.MouseButton.NoButton, down=False)
        mouse(QEvent.Type.MouseButtonPress, pos)

    def drag(start, end, during=None):
        press(start)
        for i in range(1, 9):
            mouse(QEvent.Type.MouseMove, start + (end - start) * (i / 8), Qt.MouseButton.NoButton)
            if i == 4 and during:
                during()
        mouse(QEvent.Type.MouseButtonRelease, end, down=False)
        wait()

    def click(pos):
        press(pos)
        mouse(QEvent.Type.MouseButtonRelease, pos, down=False)
        wait()

    def expect(what, got, wanted):
        if got != wanted:
            errors.append(f"{what} : {got!r} au lieu de {wanted!r}")

    def run():
        expect("départ", order(), "ABCD")
        drag(where("A"), where("C") + QPointF(60, 0))
        expect("A après C", order(), "BCAD")
        drag(where("D"), where("B") - QPointF(40, 0))
        expect("D avant B", order(), "DBCA")

        def busy():                                   # un chat change pendant le geste
            chats["B"].receive({"event": {"type": "StateChanged", "state": "busy"}})
            bridge.remue.emit()
            wait(400)
        drag(where("D"), where("A") + QPointF(110, 0), busy)
        expect("lâché après le dernier, pendant une réponse", order(), "BCAD")
        click(where("C"))
        shown = next(i for i in items() if i.property("vusOnglets") is not None)
        expect("clic", shown.property("courant").titre, "Onglet C")
        drag(where("B"), QPointF(1200, 400))
        pair = shown.property("paire")
        pair = pair.toVariant() if hasattr(pair, "toVariant") else pair
        expect("vue partagée", [c.titre[-1] for c in pair or []], ["C", "B"])
        shown.setProperty("paire", None)
        click(where("A"))
        wait(300)
        button = next((i for i in items() if i.property("text") == "Oui" and i.property("genre") is not None
                       and i.isVisible()), None)
        if button is None:
            errors.append("bouton de choix absent")
        else:
            click(button.mapToScene(QPointF(button.width() / 2, button.height() / 2)))
            shown_spec = [i for i in items() if i.property("parti") is not None and i.property("spec") is not None]
            expect("choix envoyé", [i.property("parti") for i in shown_spec], [True])
        view = next(i for i in items() if i.property("chat") == chats["A"] and i.metaObject().indexOfMethod(
            "voirFichier(QVariant,QVariant,QVariant)") >= 0)
        QMetaObject.invokeMethod(view, "voirFichier", Q_ARG("QVariant", "a.py"), Q_ARG("QVariant", 1),
                                 Q_ARG("QVariant", [{"html": "ccs-file:a.py#1"}]))
        wait()
        print("ok" if not errors else "; ".join(errors))
        application.quit()

    def guarded():
        try:
            run()
        except Exception as e:  # noqa: BLE001 - une erreur doit finir l'essai, pas le figer
            print("; ".join([*errors, repr(e)]))
            application.quit()
    QTimer.singleShot(700, guarded)


prefs = QSettings(os.path.join(os.environ["HOME"], "essai.ini"), QSettings.Format.IniFormat)
sys.exit(app.main(["essai"], pont=lambda: Muet(settings=prefs), ready=ready))
