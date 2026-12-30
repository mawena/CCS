import QtQuick
import QtQuick.Layouts

// Commande montrée, sélectionnable à la souris (jamais lancée d'ici).
Rectangle {
    property string text: ""
    Layout.fillWidth: true; Layout.maximumWidth: t.implicitWidth + 16; implicitHeight: t.implicitHeight + 6; radius: 6; color: Theme.surface2
    TextEdit { id: t; x: 8; y: 3; width: parent.width - 16; text: parent.text; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 12 }
}
