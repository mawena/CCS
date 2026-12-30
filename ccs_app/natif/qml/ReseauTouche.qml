import QtQuick
import QtQuick.Controls.Basic

// Touche de clavier (« kbd-key »).
AbstractButton {
    id: t
    property string nom: ""
    property bool enfoncee: false
    implicitHeight: 44; implicitWidth: 76; hoverEnabled: true; focusPolicy: Qt.TabFocus
    Accessible.name: nom || text
    Keys.onReturnPressed: click()
    HoverHandler { id: h; cursorShape: Qt.PointingHandCursor }
    background: Rectangle { y: t.down ? 1 : 0; radius: 6; color: t.enfoncee ? Theme.surface2 : t.hovered ? Theme.doux : Theme.surface; border.width: t.visualFocus ? 2 : 1; border.color: t.enfoncee || t.visualFocus ? Theme.traitFort : Theme.trait }
    contentItem: Texte { text: t.text; font.family: Theme.mono; font.pixelSize: Theme.sm; horizontalAlignment: Text.AlignHCenter }
    Loader { active: h.hovered && t.nom !== "" && t.nom !== t.text; sourceComponent: Bulle { visible: true; text: t.nom } }
}
