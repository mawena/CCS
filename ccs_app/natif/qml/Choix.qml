import QtQuick
import QtQuick.Controls.Basic

// Liste déroulante « Graphite ». `elements` : [[valeur, libellé], …].
ComboBox {
    id: c
    property var elements: []
    property string valeur: ""
    signal choisi(string v)
    model: elements.map(x => x[1])
    currentIndex: Math.max(0, elements.findIndex(x => x[0] === valeur))
    onActivated: i => { valeur = elements[i][0]; choisi(valeur) }
    implicitHeight: 44; implicitWidth: 180
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    contentItem: Texte { text: c.displayText; font.pixelSize: Theme.sm; leftPadding: 14; rightPadding: 30 }
    indicator: Icone { nom: "chevron-down"; taille: 16; x: c.width - 28; anchors.verticalCenter: parent.verticalCenter }
    background: Rectangle { radius: 8; color: Theme.surface; border.width: 1; border.color: c.activeFocus || c.hovered ? Theme.traitFort : Theme.trait }
    delegate: ItemDelegate {
        id: d
        required property int index
        required property string modelData
        width: ListView.view.width; height: 38
        contentItem: Texte { text: d.modelData; font.pixelSize: Theme.sm; font.weight: d.index === c.currentIndex ? Font.DemiBold : Font.Normal }
        background: Rectangle { radius: 6; color: d.highlighted || d.hovered ? Theme.surface2 : "transparent" }
        highlighted: c.highlightedIndex === index
    }
    popup: Popup {
        y: c.height + 4; width: Math.max(c.width, 220); padding: 6; height: Math.min(contentItem.implicitHeight + 12, 320)
        contentItem: ListView { clip: true; implicitHeight: contentHeight; model: c.popup.visible ? c.delegateModel : null; currentIndex: c.highlightedIndex; ScrollBar.vertical: Barre { } }
        background: Rectangle { radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
    }
}
