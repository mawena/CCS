import QtQuick
import QtQuick.Layouts

// Une liste de la mémoire de Jarvis : chaque ligne s'efface.
ColumnLayout {
    id: g
    property string titre: ""
    property string vide: ""
    property var liste: []
    signal effacer(string id)
    spacing: 6; Layout.fillWidth: true; Layout.topMargin: 8
    Texte { text: g.titre; font.pixelSize: 15; font.weight: Font.DemiBold }
    Vide { visible: !g.liste.length; text: g.vide }
    Repeater {
        model: g.liste
        delegate: RowLayout {
            id: l
            required property var modelData
            readonly property string detail: modelData.nom ? modelData.texte : modelData.quand ? modelData.quand + (modelData.repeter ? ", chaque " + modelData.repeter : "") : ""
            Layout.fillWidth: true; spacing: 8
            ColumnLayout { spacing: 1; Layout.fillWidth: true; Texte { text: l.modelData.nom || l.modelData.texte; textFormat: Text.PlainText; font.pixelSize: 14; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } Texte { visible: text !== ""; text: l.detail; textFormat: Text.PlainText; font.pixelSize: 12; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } }
            JarvisDoux { genre: "plat"; mot: "Effacer"; onFaire: g.effacer(l.modelData.id) }
        }
    }
}
