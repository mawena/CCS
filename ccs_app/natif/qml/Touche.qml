import QtQuick
// Touche de clavier (<kbd>).
Rectangle {
    property alias text: t.text
    implicitWidth: Math.max(22, t.implicitWidth + 12); implicitHeight: 20; radius: 4; color: Theme.surface2; border.width: 1; border.color: Theme.trait
    Texte { id: t; anchors.centerIn: parent; font.family: Theme.mono; font.pixelSize: 11; color: Theme.encre2 }
}
