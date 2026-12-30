import QtQuick
import QtQuick.Controls.Basic

// Curseur « Graphite ».
Slider {
    id: c
    implicitWidth: 200; implicitHeight: 32; padding: 0
    background: Rectangle {
        x: 0; y: c.height / 2 - 2; width: c.width; height: 4; radius: 2; color: Theme.surface2
        Rectangle { width: c.visualPosition * parent.width; height: 4; radius: 2; color: Theme.encre2 }
    }
    handle: Rectangle { x: c.visualPosition * (c.width - width); y: c.height / 2 - height / 2; width: 16; height: 16; radius: 8; color: Theme.encre; border.width: c.visualFocus ? 3 : 0; border.color: Theme.discret }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
