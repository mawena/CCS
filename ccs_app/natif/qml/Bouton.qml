import QtQuick
import QtQuick.Controls.Basic

// Bouton du web : contour fin ; `genre` : "" | primaire | plat | danger. Icône seule si pas de texte.
AbstractButton {
    id: b
    property string genre: ""
    property string icone: ""
    property int tailleIcone: 16
    property bool petit: false
    property bool aGauche: false
    property string bulle: ""
    property color encre: genre === "primaire" ? Theme.accentEncre : genre === "danger" ? "#ffffff" : genre === "plat" ? (hovered ? Theme.encre : Theme.encre2) : Theme.encre
    implicitHeight: petit ? 32 : 44
    implicitWidth: text ? libelle.implicitWidth + (icone ? tailleIcone + 8 : 0) + (petit ? 20 : 32) : implicitHeight
    opacity: enabled ? 1 : 0.5
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    Accessible.name: text || bulle
    Loader { active: parent.hovered && parent.bulle !== ""; sourceComponent: Component { Bulle { visible: true; text: parent.parent.bulle } } }
    Keys.onReturnPressed: click()
    background: Rectangle {
        radius: 8
        color: b.genre === "primaire" ? (b.hovered ? Theme.accentSur : Theme.accent) : b.genre === "danger" ? Theme.erreur
             : b.down ? Theme.surface2 : b.hovered ? Theme.doux : b.genre === "plat" ? "transparent" : Theme.surface
        border.width: b.visualFocus ? 2 : b.genre === "" ? 1 : 0
        border.color: b.visualFocus ? Theme.discret : b.hovered ? Theme.traitFort : Theme.trait
        Behavior on color { ColorAnimation { duration: Theme.duree } }
    }
    contentItem: Item {
        Row {
            id: contenu
            spacing: 8
            anchors.verticalCenter: parent.verticalCenter
            x: b.aGauche ? 12 : (parent.width - width) / 2
            Icone { visible: b.icone !== ""; nom: b.icone; taille: b.tailleIcone; couleur: b.encre; anchors.verticalCenter: parent.verticalCenter }
            Texte {
                id: libelle
                visible: b.text !== ""; text: b.text; color: b.encre; font.pixelSize: b.petit ? 13 : Theme.sm
                font.weight: b.genre === "primaire" ? Font.DemiBold : Font.Medium
                width: Math.min(implicitWidth, b.width - (b.icone ? 24 : 0) - (b.petit ? 12 : 20)); anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
