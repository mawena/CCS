import QtQuick
import QtQuick.Layouts
Rectangle {
    id: t
    property string libelle: ""
    property string valeur: "…"
    property string detail: ""
    property string niveau: ""
    signal ouvrir()
    Layout.fillWidth: true; Layout.preferredWidth: 1; implicitHeight: 122
    radius: 16; color: survol.hovered ? Theme.surface2 : Theme.surface; border.width: 1; border.color: Theme.trait
    Behavior on color { ColorAnimation { duration: Theme.duree } }
    HoverHandler { id: survol; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: t.ouvrir() }
    ColumnLayout {
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 } spacing: 6
        Row {
            spacing: 6
            Rectangle { width: 8; height: 8; radius: 4; color: Theme.etat(t.niveau); anchors.verticalCenter: parent.verticalCenter }
            Texte { text: t.libelle.toUpperCase(); color: Theme.encre2; font.pixelSize: Theme.xs; font.weight: Font.DemiBold; font.letterSpacing: 0.5 }
        }
        Texte { text: t.valeur; font.family: Theme.titre; font.pixelSize: Theme.xl; font.weight: Font.DemiBold; font.letterSpacing: -0.5; Layout.fillWidth: true }
        Texte { text: t.detail; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
    }
}
