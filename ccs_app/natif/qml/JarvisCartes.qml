import QtQuick
import QtQuick.Layouts
ColumnLayout {
    id: p
    readonly property var liste: JSON.parse(jarvis.cartes)
    spacing: 8
    Texte { text: "Cartes"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
    Vide { visible: !p.liste.length; text: "Les listes, liens et travaux lancés s'affichent ici." }
    Repeater {
        model: p.liste
        delegate: Rectangle {
            id: c
            required property var modelData
            Layout.fillWidth: true; implicitHeight: cc.implicitHeight + 24; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait
            ColumnLayout {
                id: cc
                x: 14; y: 12; width: parent.width - 28; spacing: 6
                Texte { text: c.modelData.titre; font.pixelSize: 14; font.weight: Font.DemiBold; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                Texte { visible: text !== ""; text: c.modelData.texte; textFormat: Text.PlainText; font.pixelSize: 13; color: Theme.encre2; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                Bouton { visible: c.modelData.lien !== ""; petit: true; icone: "external-link"; text: "Ouvrir"; onClicked: pont.lien(c.modelData.lien) }
            }
        }
    }
}
