import QtQuick
Item {
    id: e
    property string titre: ""
    property string detail: ""
    property string niveau: ""
    property bool actif: false
    property bool fermable: false
    signal ouvrir()
    signal fermer()
    height: 50
    Rectangle { anchors.fill: parent; radius: 8; color: e.actif ? Theme.surface2 : s.hovered ? Theme.doux : "transparent" }
    HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: e.ouvrir() }
    Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: Theme.etat(e.niveau) }
    Texte { x: 28; y: 7; width: parent.width - 28 - (e.fermable && s.hovered ? 38 : 8); text: e.titre.replace(/\s+/g, " "); font.pixelSize: 14; font.weight: e.actif ? Font.DemiBold : Font.Medium }
    Texte { x: 28; y: 27; width: parent.width - 36; text: e.detail; font.pixelSize: 12; color: Theme.discret }
    Bouton { visible: e.fermable && s.hovered; petit: true; genre: "plat"; icone: "x"; bulle: "Fermer"; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter } onClicked: e.fermer() }
    Accessible.role: Accessible.ListItem; Accessible.name: titre
}
