import QtQuick
import QtQuick.Layouts

// Ligne de commande à copier (« net-code »).
Rectangle {
    id: c
    property string texte: ""
    property string dit: "Copié."
    Layout.fillWidth: true; implicitHeight: l.implicitHeight + 20; radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.trait
    RowLayout {
        id: l
        anchors { fill: parent; leftMargin: 12; rightMargin: 8; topMargin: 10; bottomMargin: 10 } spacing: 8
        Texte { text: c.texte; font.family: Theme.mono; font.pixelSize: 12; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; Layout.fillWidth: true }
        Bouton { petit: true; genre: "plat"; icone: "copy"; bulle: "Copier"; Layout.alignment: Qt.AlignTop; onClicked: { pont.copier(c.texte); fen.dire(c.dit) } }
    }
}
