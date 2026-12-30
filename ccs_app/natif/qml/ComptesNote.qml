import QtQuick
import QtQuick.Layouts

// Texte discret sur plusieurs lignes (« subtle » du web).
Texte {
    color: Theme.discret; font.pixelSize: Theme.sm
    wrapMode: Text.Wrap; elide: Text.ElideNone
    Layout.fillWidth: true
}
