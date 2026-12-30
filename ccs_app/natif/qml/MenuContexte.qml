import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Templates as T

// Menu contextuel du web. `ouvrir([{ label, icone, run, danger, disabled, coche } | null, …])` : à la souris.
Popup {
    id: m
    property var entrees: []
    property point souris: Qt.point(0, 0)
    property int at: -1
    parent: T.Overlay.overlay; padding: 6; focus: true; modal: true; dim: false
    width: 270
    function ouvrir(liste, ou) {
        entrees = liste.filter((x, i) => x !== undefined && !(x === null && (i === 0 || i === liste.length - 1 || liste[i - 1] === null))); at = -1
        const p = ou || souris, h = corps.implicitHeight + 12
        x = Math.max(8, Math.min(p.x, parent.width - width - 8)); y = p.y + h > parent.height - 8 ? Math.max(8, p.y - h) : p.y
        open(); corps.forceActiveFocus()
    }
    function lancer(e) { if (!e || e.disabled) return; close(); e.run() }
    function bouger(d) { let i = at; for (let n = 0; n < entrees.length; n++) { i = (i + d + entrees.length) % entrees.length; if (entrees[i] && !entrees[i].disabled) { at = i; return } } }
    background: Rectangle { radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 90 } }
    contentItem: Flickable {
        contentHeight: corps.implicitHeight; implicitHeight: Math.min(corps.implicitHeight, m.parent ? m.parent.height - 40 : 600); clip: true; boundsBehavior: Flickable.StopAtBounds
        Column {
            id: corps
            width: parent.width; focus: true
            Keys.onPressed: e => {
                if (e.key === Qt.Key_Down) m.bouger(1); else if (e.key === Qt.Key_Up) m.bouger(-1)
                else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) m.lancer(m.entrees[m.at]); else return
                e.accepted = true
            }
            Repeater {
                model: m.entrees
                delegate: Item {
                    id: d
                    required property var modelData
                    required property int index
                    width: corps.width; height: modelData ? 36 : 9; opacity: modelData && modelData.disabled ? 0.45 : 1
                    Rectangle { visible: !d.modelData; y: 4; width: parent.width; height: 1; color: Theme.trait }
                    Rectangle { visible: !!d.modelData; anchors.fill: parent; radius: 8; color: m.at === d.index && !d.modelData.disabled ? Theme.surface2 : "transparent" }
                    Icone { visible: !!(d.modelData && (d.modelData.icone || d.modelData.coche)); nom: d.modelData ? d.modelData.coche ? "check" : d.modelData.icone || "" : ""; taille: 16; x: 10; anchors.verticalCenter: parent.verticalCenter; couleur: tx.color }
                    Texte { id: tx; visible: !!d.modelData; x: d.modelData && (d.modelData.icone || d.modelData.coche !== undefined) ? 34 : 12; width: parent.width - x - 10; anchors.verticalCenter: parent.verticalCenter; text: d.modelData ? d.modelData.label : ""; font.pixelSize: 14; color: d.modelData && d.modelData.danger ? Theme.erreur : Theme.encre }
                    HoverHandler { cursorShape: Qt.PointingHandCursor; onHoveredChanged: if (hovered && d.modelData) m.at = d.index }
                    TapHandler { onTapped: m.lancer(d.modelData) }
                    Accessible.role: Accessible.MenuItem; Accessible.name: modelData ? modelData.label : ""
                }
            }
        }
    }
}
