import QtQuick
import QtQuick.Controls.Basic
// Pastille d'une étiquette.
AbstractButton {
    id: e
    implicitHeight: 24; implicitWidth: t.implicitWidth + 20; focusPolicy: Qt.TabFocus
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle { radius: 12; color: e.hovered ? Theme.surface2 : Theme.doux; border.width: e.visualFocus ? 2 : 1; border.color: e.visualFocus ? Theme.discret : Theme.trait }
    contentItem: Texte { id: t; text: e.text; font.pixelSize: 12; font.weight: Font.Medium; color: Theme.encre2; horizontalAlignment: Text.AlignHCenter }
}
