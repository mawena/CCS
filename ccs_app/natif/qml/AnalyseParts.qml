import QtQuick
import QtQuick.Layouts

// « Par projet / modèle / compte » : barres en part du total (les plus lourdes d'abord).
ComptesCarte {
    id: c
    property string titre: ""
    property var donnees: ({})
    property real total: 0
    property int combien: 8
    property bool valeurs: false           // Quota : valeur plutôt que pourcentage
    ComptesOutils { id: o }
    ecart: 6
    Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
    Texte { text: c.titre; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
    Repeater {
        model: Object.entries(c.donnees || {}).sort((a, b) => b[1] - a[1]).slice(0, c.combien)
        delegate: RowLayout {
            id: l
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            Texte { text: l.modelData[0]; font.pixelSize: Theme.sm; Layout.preferredWidth: c.width * 0.3; Layout.maximumWidth: c.width * 0.3; HoverHandler { id: h } Bulle { visible: h.hovered; text: l.modelData[0] } }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: 8; radius: 4; color: Theme.doux
                Rectangle { width: parent.width * (c.total ? l.modelData[1] / c.total : 0); height: 8; radius: 4; color: Theme.accent }
            }
            Texte { text: c.valeurs ? o.poids(l.modelData[1]) : (c.total ? (100 * l.modelData[1] / c.total).toFixed(1) : "0") + " %"; font.pixelSize: Theme.sm; color: Theme.discret; horizontalAlignment: Text.AlignRight; Layout.preferredWidth: 56 }
        }
    }
}
