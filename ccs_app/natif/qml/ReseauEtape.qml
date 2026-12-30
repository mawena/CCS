import QtQuick
import QtQuick.Layouts

// Étape numérotée d'un mode d'emploi.
RowLayout {
    property int numero: 1
    property alias text: t.text
    spacing: 10; Layout.fillWidth: true
    Rectangle { implicitWidth: 24; implicitHeight: 24; radius: 12; color: Theme.surface2; Layout.alignment: Qt.AlignTop; Texte { anchors.centerIn: parent; text: parent.parent.numero; font.pixelSize: 12; font.weight: Font.DemiBold } }
    Texte { id: t; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; Layout.fillWidth: true }
}
