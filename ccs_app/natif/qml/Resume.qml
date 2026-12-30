import QtQuick
import QtQuick.Layouts
Item {
    id: r
    property string nom: ""
    property string icone: ""
    property string cible: ""
    property bool ouvert: false
    property bool fini: false
    property var compte: null                // { plus, moins } d'une modification
    property bool erreur: false
    signal basculer()
    Layout.fillWidth: true; implicitHeight: 40
    Rectangle { anchors.fill: parent; color: s.hovered ? Theme.doux : "transparent"; radius: 12 }
    HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: r.basculer() }
    RowLayout {
        anchors { fill: parent; leftMargin: 14; rightMargin: 12 } spacing: 8
        Rectangle { width: 6; height: 6; radius: 3; color: r.erreur ? Theme.erreur : r.fini ? Theme.succes : Theme.discret; SequentialAnimation on opacity { running: !r.fini && r.visible; loops: Animation.Infinite; alwaysRunToEnd: true; NumberAnimation { to: 0.3; duration: 700 } NumberAnimation { to: 1; duration: 700 } } }
        Icone { nom: r.icone; taille: 15; couleur: Theme.discret }
        Texte { text: r.nom; font.pixelSize: 13; font.weight: Font.DemiBold }
        Texte { text: r.cible; font.pixelSize: 13; font.family: Theme.mono; color: Theme.discret; elide: r.compte ? Text.ElideLeft : Text.ElideRight; Layout.fillWidth: true }
        Texte { visible: !!r.compte; text: r.compte ? "+" + r.compte.plus : ""; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.succes }
        Texte { visible: !!r.compte; text: r.compte ? "−" + r.compte.moins : ""; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.erreur }
        Icone { nom: r.ouvert ? "chevron-down" : "chevron-right"; taille: 14; couleur: Theme.discret }
    }
}
