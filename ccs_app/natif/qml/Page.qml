import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Page à défilement, sur toute la largeur (jamais de colonne étroite centrée).
Flickable {
    id: p
    default property alias contenu: corps.data
    property string titre: ""
    property string sous: ""
    property string dessus: ""            // petite ligne au-dessus du titre
    property alias actions: zone.data
    contentHeight: corps.implicitHeight + 72; contentWidth: width
    boundsBehavior: Flickable.StopAtBounds; clip: true
    ScrollBar.vertical: Barre { }
    ColumnLayout {
        id: corps
        x: 48; y: 32; width: p.width - 96; spacing: 24
        RowLayout {
            visible: p.titre !== ""; Layout.fillWidth: true; spacing: 8
            ColumnLayout {
                spacing: 4; Layout.fillWidth: true
                Texte { visible: p.dessus !== ""; text: p.dessus; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
                Texte { text: p.titre; font.family: Theme.titre; font.pixelSize: Theme.xxl; font.weight: Font.DemiBold; font.letterSpacing: -0.7; Layout.fillWidth: true }
                Texte { visible: p.sous !== ""; text: p.sous; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
            }
            Row { id: zone; spacing: 8; Layout.alignment: Qt.AlignBottom }
        }
    }
}
