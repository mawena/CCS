import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T

// Fenêtre de dialogue du web : titre, contenu, boutons en bas à droite.
Popup {
    id: f
    property string titre: ""
    default property alias contenu: corps.data
    property alias boutons: bas.data
    property int large: 560
    parent: T.Overlay.overlay; modal: true; focus: true; padding: 0
    anchors.centerIn: parent
    width: Math.min(large, parent ? parent.width - 48 : large)
    height: Math.min(tout.implicitHeight + 48, parent ? parent.height - 48 : 600)
    T.Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.5) }
    background: Rectangle { radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.duree } }
    contentItem: Item {
        ColumnLayout {
            id: tout
            anchors { fill: parent; margins: 24 } spacing: 16
            RowLayout {
                Texte { text: f.titre; font.family: Theme.titre; font.pixelSize: 20; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Bouton { genre: "plat"; icone: "x"; petit: true; bulle: "Fermer"; onClicked: f.close() }
            }
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.rightMargin: -12; implicitHeight: corps.implicitHeight; contentHeight: corps.implicitHeight; clip: true
                boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                ColumnLayout { id: corps; width: parent.width - 12; spacing: 12 }
            }
            Row { id: bas; spacing: 8; Layout.alignment: Qt.AlignRight }
        }
    }
}
