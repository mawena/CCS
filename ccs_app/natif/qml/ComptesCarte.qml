import QtQuick
import QtQuick.Layouts

// Carte du web : fond de surface, contour fin ; `barre` : liseré de couleur à gauche (compte).
Rectangle {
    id: c
    property color barre: "transparent"
    property bool actif: false
    property bool pointille: false
    property int marge: 16
    property int ecart: 10
    default property alias contenu: corps.data
    implicitHeight: corps.implicitHeight + 2 * marge
    implicitWidth: 100
    Layout.fillWidth: true
    radius: 16; color: pointille ? "transparent" : Theme.surface
    border.width: actif ? 2 : 1
    border.color: actif ? barre : pointille ? Theme.traitFort : Theme.trait
    Rectangle { visible: c.barre.a > 0; x: 0; y: 16; width: 4; height: c.height - 32; radius: 2; color: c.barre }
    ColumnLayout {
        id: corps
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: c.marge }
        spacing: c.ecart
    }
}
