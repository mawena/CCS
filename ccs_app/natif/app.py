"""Démarrage de l'application native : `ccs-natif` (ou `claude-accounts natif`)."""

import json
import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def svg(shapes, color, width=1.75):
    from xml.sax.saxutils import quoteattr
    body = "".join(f"<{tag} " + " ".join(f"{k}={quoteattr(str(v))}" for k, v in attrs.items()) + "/>"
                   for tag, attrs in shapes)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def main(argv=None, pont=None, ready=None):
    """`pont`, `ready(app, moteur, pont)` : pour les essais (scripts/natif-essai.py)."""
    argv = sys.argv if argv is None else argv
    try:
        from PyQt6.QtCore import QSize, Qt, QTimer, QUrl
        from PyQt6.QtGui import QFont, QGuiApplication, QIcon, QImage, QPainter
        from PyQt6.QtQml import QQmlApplicationEngine
        from PyQt6.QtQuick import QQuickImageProvider
        from PyQt6.QtSvg import QSvgRenderer
    except ImportError as e:
        print(f"ccs-natif : Qt 6 manque ({e}). Installe le paquet ccs-natif.", file=sys.stderr)
        return 1
    try:
        from . import entree, raccourcis
        from .assistant import Assistant
        from .bureau import Bureau
        from .pont import Pont
        from .terminal import VueTerminal
        from .voix import Voix
    except ImportError as e:
        print(f"ccs-natif : un module manque ({e}). Installe le paquet ccs-natif.", file=sys.stderr)
        return 1
    from PyQt6.QtQml import qmlRegisterType
    entree.enregistrer()
    qmlRegisterType(VueTerminal, "CCS.Natif", 1, 0, "VueTerminal")

    icons = json.loads((HERE / "icones.json").read_text(encoding="utf-8"))

    class Icons(QQuickImageProvider):
        """image://ico/<nom>/<couleur sans #> : icônes au trait du web, à la couleur du thème."""

        def __init__(self):
            super().__init__(QQuickImageProvider.ImageType.Image)

        def requestImage(self, ident, wanted):
            name, _, color = ident.partition("/")
            size = wanted if wanted.isValid() and wanted.width() > 0 else QSize(24, 24)
            img = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(Qt.GlobalColor.transparent)
            shapes = icons.get(name)
            if shapes:
                painter = QPainter(img)
                QSvgRenderer(svg(shapes, f"#{color or '888888'}").encode()).render(painter)
                painter.end()
            return img, size

    class Pictures(QQuickImageProvider):
        """image://ccs/<clé> : images jointes ou lues sur une machine (medias.py)."""

        def __init__(self, store):
            super().__init__(QQuickImageProvider.ImageType.Image)
            self.store = store

        def requestImage(self, ident, wanted):
            img = QImage.fromData(self.store.images.get(ident, b""))
            size = img.size()
            if wanted.width() > 0 and not img.isNull() and img.width() > wanted.width():
                img = img.scaledToWidth(wanted.width(), Qt.TransformationMode.SmoothTransformation)
            return img, size

    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QGuiApplication(argv)
    app.setApplicationName("CCS")
    app.setOrganizationName("ccs")
    app.setDesktopFileName("io.ccs.Natif")
    app.setWindowIcon(QIcon.fromTheme("io.ccs.ClaudeAccounts"))
    font = QFont("Inter")
    font.setPixelSize(15)
    app.setFont(font)
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    beat = QTimer(interval=500)          # laisse Python traiter Ctrl+C
    beat.timeout.connect(lambda: None)
    beat.start()

    pont = pont() if pont else Pont()
    engine = QQmlApplicationEngine()
    engine.addImageProvider("ico", Icons())
    engine.addImageProvider("ccs", Pictures(pont.medias))
    engine.rootContext().setContextProperty("pont", pont)
    jarvis, voix, bureau = Assistant(pont), Voix(pont), Bureau(pont)
    engine.rootContext().setContextProperty("jarvis", jarvis)
    engine.rootContext().setContextProperty("voix", voix)
    engine.rootContext().setContextProperty("bureau", bureau)
    engine.rootContext().setContextProperty("logo", QUrl.fromLocalFile(logo()))
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Fenetre.qml")))
    if not engine.rootObjects():
        return 1
    keys = raccourcis.Raccourcis(pont, engine.rootObjects()[0])
    engine.rootObjects()[0].installEventFilter(keys)
    QTimer.singleShot(0, pont.demarrer)
    if ready:
        ready(app, engine, pont)
    code = app.exec()
    voix.arreter()
    jarvis.stop()
    pont.stop()
    del engine                           # l'interface disparaît avant le pont qu'elle utilise
    return code


def logo():
    for path in (HERE.parent.parent / "data" / "io.ccs.ClaudeAccounts.svg",
                 Path("/usr/share/icons/hicolor/scalable/apps/io.ccs.ClaudeAccounts.svg")):
        if path.exists():
            return os.fspath(path)
    return ""


if __name__ == "__main__":
    sys.exit(main())
