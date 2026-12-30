import QtQuick
Rectangle {
    id: o
    property var noms: []
    property int index: 0
    signal choisi(int i)
    implicitWidth: r.implicitWidth + 6; implicitHeight: 42; radius: 8; color: Theme.doux
    Row {
        id: r
        x: 3; y: 3; spacing: 2
        Repeater {
            model: o.noms
            delegate: Rectangle {
                id: g
                required property string modelData
                required property int index
                readonly property bool la: index === o.index
                width: gt.implicitWidth + 24; height: 36; radius: 8; color: la ? Theme.surface : "transparent"; border.width: la ? 1 : 0; border.color: Theme.trait
                Texte { id: gt; anchors.centerIn: parent; text: g.modelData; font.pixelSize: Theme.sm; font.weight: Font.Medium; color: g.la || gs.hovered ? Theme.encre : Theme.encre2 }
                HoverHandler { id: gs; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: o.choisi(g.index) }
            }
        }
    }
}
