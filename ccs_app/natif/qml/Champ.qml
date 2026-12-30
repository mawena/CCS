import QtQuick
import QtQuick.Controls.Basic
TextField {
    id: c
    implicitHeight: 44; leftPadding: 14; rightPadding: 14
    color: Theme.encre; placeholderTextColor: Theme.discret; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre
    font.family: Theme.police; font.pixelSize: Theme.sm
    selectByMouse: true
    background: Rectangle { radius: 8; color: Theme.surface2; border.width: 1; border.color: c.activeFocus ? Theme.traitFort : Theme.trait }
}
