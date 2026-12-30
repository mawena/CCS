import QtQuick
import QtQuick.Layouts

// Actions demandées par Jarvis : rien ne se fait sans ce « Confirmer ».
ColumnLayout {
    readonly property alias nb: rep.count
    spacing: 8; visible: nb > 0
    Repeater {
        id: rep
        model: JSON.parse(jarvis.confirmations)
        delegate: Rectangle {
            id: q
            required property var modelData
            Layout.fillWidth: true; implicitHeight: qc.implicitHeight + 28; radius: 12; color: Theme.teinte(Theme.attente, 0.12); border.width: 1; border.color: Theme.teinte(Theme.attente, 0.5)
            Accessible.role: Accessible.AlertMessage; Accessible.name: modelData.question
            ColumnLayout {
                id: qc
                x: 14; y: 14; width: parent.width - 28; spacing: 12
                Texte { text: q.modelData.question; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; Layout.fillWidth: true }
                Row { spacing: 8; Bouton { petit: true; genre: "primaire"; text: "Confirmer"; onClicked: jarvis.confirmer(q.modelData.id, true) } Bouton { petit: true; text: "Annuler"; onClicked: jarvis.confirmer(q.modelData.id, false) } }
            }
        }
    }
}
