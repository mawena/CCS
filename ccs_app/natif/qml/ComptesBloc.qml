import QtQuick
import QtQuick.Layouts

// En-tête d'un bloc : titre, explication, actions à droite (home-head du web).
RowLayout {
    id: b
    property string titre: ""
    property string aide: ""
    default property alias actions: zone.data
    Layout.fillWidth: true; spacing: 16
    ColumnLayout {
        spacing: 2; Layout.fillWidth: true
        Texte { text: b.titre; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
        ComptesNote { visible: b.aide !== ""; text: b.aide }
    }
    Row { id: zone; spacing: 8; Layout.alignment: Qt.AlignTop }
}
