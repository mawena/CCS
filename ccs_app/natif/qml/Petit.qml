import QtQuick
import QtQuick.Controls.Basic

// Réglage discret sous la saisie : le texte ouvre une petite liste.
Bouton {
    id: b
    property var libelles: []
    property string valeur: ""
    property bool alerte: false
    signal choisi(string v)
    petit: true; genre: "plat"; encre: alerte ? Theme.attente : hovered ? Theme.encre : Theme.encre2
    text: { const x = libelles.find(l => l[0] === valeur); return (x ? x[1] : valeur) + "  ⌄" }
    onClicked: menu.open()
    Popup {
        id: menu
        y: -height - 4; padding: 6; width: 250; height: Math.min(li.contentHeight + 12, 320)
        background: Rectangle { radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
        contentItem: ListView {
            id: li
            model: b.libelles; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            delegate: ItemDelegate { id: d; required property var modelData; width: ListView.view.width; height: 36; onClicked: { menu.close(); b.choisi(modelData[0]) } contentItem: Texte { text: d.modelData[1]; font.pixelSize: 13; font.weight: d.modelData[0] === b.valeur ? Font.DemiBold : Font.Normal } background: Rectangle { radius: 6; color: d.hovered ? Theme.surface2 : "transparent" } }
        }
    }
}
