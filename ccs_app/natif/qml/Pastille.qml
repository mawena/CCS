import QtQuick
// Sigle d'une machine (« LW ») ; le nom complet au survol.
Rectangle {
    property string nom: ""
    implicitWidth: s.implicitWidth + 8; implicitHeight: 16; radius: 4; color: Theme.surface2; border.width: 1; border.color: Theme.trait
    Texte { id: s; anchors.centerIn: parent; text: Api.sigle(parent.nom); font.pixelSize: 10; font.weight: Font.Bold; color: Theme.encre2 }
    HoverHandler { id: h }
    Bulle { visible: h.hovered; text: parent.nom }
}
