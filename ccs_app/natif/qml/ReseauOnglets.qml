import QtQuick

// Sous-onglets de la page Réseau, avec icônes ; flèches gauche/droite au clavier.
Flow {
    id: o
    property var onglets: []                 // [[clé, titre, icône], …]
    property string actuel: ""
    signal choisi(string cle)
    spacing: 2
    function voisin(d) { const i = onglets.findIndex(x => x[0] === actuel), n = onglets.length; choisi(onglets[(i + d + n) % n][0]) }
    Rectangle {
        implicitWidth: r.implicitWidth + 8; implicitHeight: 48; radius: 10; color: Theme.surface2; border.width: 1; border.color: Theme.trait
        Row {
            id: r
            x: 4; y: 4; spacing: 2
            Repeater {
                model: o.onglets
                delegate: Rectangle {
                    id: g
                    required property var modelData
                    readonly property bool la: modelData[0] === o.actuel
                    width: c.implicitWidth + 24; height: 40; radius: 8; color: la ? Theme.surface : "transparent"; border.width: la || activeFocus ? 1 : 0; border.color: activeFocus ? Theme.discret : Theme.trait
                    activeFocusOnTab: la
                    Accessible.role: Accessible.PageTab; Accessible.name: modelData[1]
                    Keys.onLeftPressed: o.voisin(-1)
                    Keys.onRightPressed: o.voisin(1)
                    Row {
                        id: c
                        anchors.centerIn: parent; spacing: 6
                        Icone { nom: g.modelData[2]; taille: 16; anchors.verticalCenter: parent.verticalCenter; couleur: g.la || s.hovered ? Theme.encre : Theme.encre2 }
                        Texte { text: g.modelData[1]; font.pixelSize: Theme.sm; font.weight: Font.Medium; color: g.la || s.hovered ? Theme.encre : Theme.encre2; anchors.verticalCenter: parent.verticalCenter }
                    }
                    HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { g.forceActiveFocus(); o.choisi(g.modelData[0]) } }
                }
            }
        }
    }
}
