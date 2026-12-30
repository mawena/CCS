import QtQuick
import QtQuick.Controls.Basic
// Champ de plusieurs lignes, au style de Champ.
ScrollView {
    id: z
    property alias text: t.text
    property alias placeholderText: t.placeholderText
    property alias zone: t
    function clear() { t.clear() }
    TextArea { id: t; wrapMode: TextArea.Wrap; textFormat: TextEdit.PlainText; color: Theme.encre; placeholderTextColor: Theme.discret; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; selectByMouse: true; font.family: Theme.police; font.pixelSize: Theme.sm; padding: 12; background: null }
    background: Rectangle { radius: 8; color: Theme.surface2; border.width: 1; border.color: t.activeFocus ? Theme.traitFort : Theme.trait }
}
