import QtQuick
import QtQuick.Layouts

// Ligne d'une liste : point d'état, titre, détail, état à droite.
Item {
    id: l
    property string titre: ""
    property string detail: ""
    property string etat: ""
    property string niveau: ""
    property string icone: ""
    property bool active: false
    property bool dernier: false
    signal ouvrir()
    implicitHeight: detail ? 61 : 48
    Layout.fillWidth: true
    Rectangle { anchors { fill: parent; leftMargin: -8; rightMargin: -8 } radius: 8; color: l.active && survol.hovered ? Theme.doux : "transparent" }
    Rectangle { visible: !l.dernier; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: Theme.trait }
    HoverHandler { id: survol; cursorShape: l.active ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler { enabled: l.active; onTapped: l.ouvrir() }
    RowLayout {
        anchors.fill: parent; spacing: 12
        Rectangle { visible: l.icone === ""; width: 8; height: 8; radius: 4; color: Theme.etat(l.niveau) }
        Icone { visible: l.icone !== ""; nom: l.icone; taille: 18 }
        ColumnLayout {
            spacing: 2; Layout.fillWidth: true
            Texte { text: l.titre; Layout.fillWidth: true }
            Texte { visible: l.detail !== ""; text: l.detail; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
        }
        Texte { visible: l.etat !== ""; text: l.etat; color: Theme.encre2; font.pixelSize: Theme.sm }
        Icone { visible: l.active; nom: "chevron-right"; taille: 16 }
    }
}
