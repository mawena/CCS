import QtQuick
Item {
    property string text: ""
    property int nombre: 0
    width: parent ? parent.width : 0; height: 34
    Texte { id: t; x: 8; anchors.bottom: parent.bottom; anchors.bottomMargin: 6; text: parent.text.toUpperCase(); font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.6; color: Theme.discret }
    Rectangle { visible: parent.nombre > 0; anchors { left: t.right; leftMargin: 8; verticalCenter: t.verticalCenter } width: n.implicitWidth + 12; height: 18; radius: 6; color: Theme.surface2; Texte { id: n; anchors.centerIn: parent; text: parent.parent.nombre; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.encre2 } }
}
