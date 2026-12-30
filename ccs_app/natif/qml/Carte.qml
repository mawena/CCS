import QtQuick
import QtQuick.Layouts

// Carte du web : titre à gauche, lien à droite, contenu dessous.
Rectangle {
    id: carte
    property string titre: ""
    property string lien: ""
    property bool pleine: false
    signal suivre()
    default property alias contenu: corps.data
    implicitHeight: corps.implicitHeight + 32
    Layout.fillWidth: true
    radius: 12; color: pleine ? Theme.surface : "transparent"
    border.width: 1; border.color: Theme.trait
    ColumnLayout {
        id: corps
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
        spacing: 0
        RowLayout {
            visible: carte.titre !== ""
            Layout.fillWidth: true; Layout.bottomMargin: 8
            Texte { text: carte.titre; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Texte {
                visible: carte.lien !== ""; text: carte.lien; font.pixelSize: Theme.sm; font.underline: true
                TapHandler { onTapped: carte.suivre() }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
        }
    }
}
