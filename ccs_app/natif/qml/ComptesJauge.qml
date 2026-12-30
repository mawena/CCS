import QtQuick
import QtQuick.Layouts

// Jauge : libellé, pourcentage, barre, détail. Couleur d'alerte à partir de `orange` puis `rouge`.
ColumnLayout {
    id: j
    property string libelle: ""
    property var pourcent: null
    property string detail: ""
    property color couleur: Theme.accent
    property real orange: 70
    property real rouge: 90
    readonly property real part: Math.max(0, Math.min(100, Math.round(pourcent || 0)))
    Layout.fillWidth: true; spacing: 6
    RowLayout {
        Layout.fillWidth: true
        Texte { text: j.libelle; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
        Texte { text: j.pourcent === null || j.pourcent === undefined ? "—" : j.part + " %"; font.pixelSize: Theme.sm; font.weight: Font.DemiBold }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 8; radius: 4; color: Theme.doux
        Rectangle { width: parent.width * j.part / 100; height: 8; radius: 4; color: j.part >= j.rouge ? Theme.erreur : j.part >= j.orange ? Theme.attente : j.couleur }
        Accessible.role: Accessible.ProgressBar; Accessible.name: j.libelle + " : " + j.part + " %"
    }
    ComptesNote { visible: j.detail !== ""; text: j.detail; font.pixelSize: Theme.xs }
}
