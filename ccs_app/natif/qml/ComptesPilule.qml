import QtQuick

// Pastille d'état du web : « done » vert, « waiting » orange, « failed » rouge, sinon neutre.
Rectangle {
    property string texte: ""
    property string genre: ""
    property string bulle: ""
    readonly property color teinte: genre === "done" ? Theme.succes : genre === "waiting" ? Theme.attente : genre === "failed" ? Theme.erreur : Theme.encre2
    implicitWidth: t.implicitWidth + 16; implicitHeight: 22; radius: 11
    color: genre === "done" || genre === "waiting" || genre === "failed" ? Theme.teinte(teinte, 0.14) : Theme.surface2
    Texte { id: t; anchors.centerIn: parent; text: parent.texte; font.pixelSize: Theme.xs; font.weight: Font.DemiBold; color: parent.teinte }
    HoverHandler { id: h }
    Loader { active: h.hovered && parent.bulle !== ""; sourceComponent: Component { Bulle { visible: true; text: parent.parent.bulle } } }
}
