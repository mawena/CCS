import QtQuick
import QtQuick.Layouts

// Commande à lancer soi-même, avec « Copier ».
RowLayout {
    id: c
    property string commande: ""
    Layout.fillWidth: true; spacing: 8
    Rectangle {
        Layout.fillWidth: true; implicitHeight: t.implicitHeight + 14; radius: 8; color: Theme.surface2
        TextEdit { id: t; x: 10; y: 7; width: parent.width - 20; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText; text: c.commande; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 13 }
    }
    Bouton { petit: true; text: "Copier"; bulle: "Copier la commande : " + c.commande; onClicked: fen.copier(c.commande) }
}
