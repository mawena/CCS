import QtQuick
import QtQuick.Controls.Basic
ScrollBar {
    id: b
    implicitWidth: 10; padding: 2; minimumSize: 0.05
    contentItem: Rectangle { implicitWidth: 6; radius: 3; color: b.pressed ? Theme.discret : Theme.traitFort; opacity: b.active || b.hovered ? 1 : 0.5; visible: b.size < 1 }
    background: null
}
