"""Capture d'écran par le portail du système : lui seul montre la fenêtre de choix, l'application ne
voit que l'image acceptée."""

import secrets

from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusMessage

SERVICE, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"


class Capture(QObject):
    def __init__(self, done, failed, parent=None):
        super().__init__(parent)
        self.done, self.failed = done, failed

    def demander(self):
        bus = QDBusConnection.sessionBus()
        token = "ccs" + secrets.token_hex(6)
        sender = bus.baseService().lstrip(":").replace(".", "_")
        self.request = f"{PATH}/request/{sender}/{token}"
        bus.connect(SERVICE, self.request, "org.freedesktop.portal.Request", "Response", self._answer)
        call = QDBusMessage.createMethodCall(SERVICE, PATH, "org.freedesktop.portal.Screenshot", "Screenshot")
        call.setArguments(["", {"interactive": True, "handle_token": token}])
        reply = bus.call(call)
        if reply.type() == QDBusMessage.MessageType.ErrorMessage:
            self.failed("Capture d'écran impossible : ce bureau ne la propose pas.")

    @pyqtSlot(QDBusMessage)
    def _answer(self, message):
        args = message.arguments()
        if len(args) > 1 and args[0] == 0 and args[1].get("uri"):
            self.done(str(args[1]["uri"]))
