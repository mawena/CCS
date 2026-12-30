"""Charge toutes les pages de l'application native avec un pont muet (lancé par test_natif)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PyQt6.QtCore import QSettings, QTimer  # noqa: E402

from ccs_app.natif import app, pont  # noqa: E402

PAGES = ("accueil", "sessions", "recherche", "reseau", "fichiers", "jarvis", "comptes", "analyse", "couts", "projets",
         "market", "coffre", "journal", "reglages")


class Muet(pont.Pont):
    def demarrer(self):
        pass


def ready(application, engine, bridge):
    win = engine.rootObjects()[0]
    chat = bridge._add("c", "/tmp", "Essai", None, None, {})
    chat.followed = True
    chat.receive({"event": {"type": "AssistantText", "msg_id": "m", "text": "# T\n\n- a\n\n```\nx\n```\n\n|a|\n|-|\n|1|"}})
    chat.receive({"event": {"type": "ToolUse", "tool_id": "t", "name": "Bash", "input": {"command": "ls"}}})
    chat.receive({"event": {"type": "PermissionRequest", "request_id": "r", "tool_name": "Bash", "input": {}}})
    bridge.chatsChange.emit()
    bridge.montrer(chat)
    pages = list(PAGES)

    def suivante():
        if pages:
            win.setProperty("page", pages.pop(0))
        else:
            timer.stop()
            print("ok" if chat.model.rowCount() == 3 else f"fil : {chat.model.rowCount()}")
            application.quit()
    timer = QTimer(application, interval=120)
    timer.timeout.connect(suivante)
    timer.start()


prefs = QSettings(os.path.join(os.environ["HOME"], "essai.ini"), QSettings.Format.IniFormat)
sys.exit(app.main(["essai"], pont=lambda: Muet(settings=prefs), ready=ready))
