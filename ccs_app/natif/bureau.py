"""Notifications du bureau (service org.freedesktop.Notifications), sans dépendre de GTK."""

from PyQt6.QtCore import QMetaType, QObject, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusArgument, QDBusConnection, QDBusMessage

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"


class Bureau(QObject):
    """`bureau` en QML : une notification par sujet, la nouvelle remplace l'ancienne."""

    ouvrir = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ids, self.bus = {}, None

    def _bus(self):
        if self.bus is None:
            bus = QDBusConnection.sessionBus()
            if not bus.isConnected():
                raise OSError("pas de bus de session")
            bus.connect(NAME, PATH, NAME, "ActionInvoked", self._clicked)
            self.bus = bus
        return self.bus

    @pyqtSlot(str, str, str)
    def notifier(self, key, title, text):
        try:
            bus = self._bus()
        except OSError:
            return
        old = QDBusArgument()
        old.add(self.ids.get(key, 0), QMetaType.Type.UInt.value)
        actions = QDBusArgument()
        actions.beginArray(QMetaType(QMetaType.Type.QString.value))
        for word in ("default", "Ouvrir"):
            actions.add(word)
        actions.endArray()
        call = QDBusMessage.createMethodCall(NAME, PATH, NAME, "Notify")
        plain = text.replace("&", "&amp;").replace("<", "&lt;")
        call.setArguments(["CCS", old, "io.ccs.ClaudeAccounts", title, plain, actions,
                           {"desktop-entry": "io.ccs.Natif"}, -1])
        reply = bus.call(call, timeout=1000)
        if reply.type() == QDBusMessage.MessageType.ReplyMessage and reply.arguments():
            self.ids[key] = reply.arguments()[0]

    @pyqtSlot(QDBusMessage)
    def _clicked(self, message):
        args = message.arguments()
        for key, ident in self.ids.items():
            if args and args[0] == ident:
                self.ouvrir.emit(key)
                return
