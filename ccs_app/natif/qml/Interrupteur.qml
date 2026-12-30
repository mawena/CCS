import QtQuick
import QtQuick.Controls.Basic
Switch {
    id: s
    padding: 0; HoverHandler { cursorShape: Qt.PointingHandCursor }
    indicator: Rectangle { implicitWidth: 40; implicitHeight: 24; radius: 12; color: s.checked ? Theme.encre : Theme.traitFort; border.width: s.visualFocus ? 2 : 0; border.color: Theme.discret; Rectangle { x: s.checked ? 19 : 3; y: 3; width: 18; height: 18; radius: 9; color: s.checked ? Theme.accentEncre : Theme.surface; Behavior on x { NumberAnimation { duration: Theme.duree } } } }
}
