import QtQuick
import QtQuick.Layouts

// Tuile de synthèse du web (.kpi) : pastille d'état, valeur, détail et courbe des 7 jours.
Rectangle {
    id: t
    property string libelle: ""
    property string valeur: "—"
    property string detail: ""
    property string genre: ""             // ok | warn | error | ""
    property var tendance: []
    property string infoTendance: ""
    property string courtTendance: ""
    property bool cliquable: true
    readonly property bool courbe: tendance.length > 1 && tendance.some(v => v > 0)
    default property alias contenu: bas.data
    signal ouvrir()
    Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 1
    implicitHeight: col.implicitHeight + 28; implicitWidth: 100
    radius: 16; color: Theme.surface; border.width: 1; border.color: cliquable && s.hovered ? Theme.traitFort : Theme.trait
    HoverHandler { id: s; cursorShape: t.cliquable ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler { enabled: t.cliquable; onTapped: t.ouvrir() }
    Accessible.role: cliquable ? Accessible.Button : Accessible.Grouping
    Accessible.name: libelle + " : " + valeur + (detail ? ", " + detail : "")
    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
        spacing: 6
        RowLayout {
            spacing: 8; Layout.fillWidth: true
            Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: t.genre === "ok" ? Theme.succes : t.genre === "warn" ? Theme.attente : t.genre === "error" ? Theme.erreur : Theme.traitFort }
            Texte { text: t.libelle; font.pixelSize: Theme.xs; font.weight: Font.DemiBold; color: Theme.encre2; Layout.fillWidth: true }
        }
        Texte { text: t.valeur; font.family: Theme.titre; font.pixelSize: 22; font.weight: Font.DemiBold; font.letterSpacing: -0.4; Layout.fillWidth: true }
        ComptesNote { visible: t.detail !== ""; text: t.detail; maximumLineCount: 2; elide: Text.ElideRight }
        RowLayout {
            visible: t.courbe; spacing: 8; Layout.fillWidth: true; Layout.topMargin: 4
            Canvas {
                id: c
                Layout.fillWidth: true; implicitHeight: 28
                property var v: t.tendance
                property color encre: Theme.encre
                onVChanged: requestPaint()
                onEncreChanged: requestPaint()
                onWidthChanged: requestPaint()
                onPaint: {
                    const x = getContext("2d"); x.reset()
                    if (!t.courbe) return
                    const max = Math.max(...v, 0), w = width, h = height
                    const pts = v.map((n, i) => [3 + i * (w - 6) / (v.length - 1), h - 3 - (max ? n / max : 0) * (h - 6)])
                    x.beginPath(); x.moveTo(pts[0][0], h); for (const p of pts) x.lineTo(p[0], p[1]); x.lineTo(pts[pts.length - 1][0], h); x.closePath()
                    x.fillStyle = Theme.sombre ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.05)"; x.fill()
                    x.beginPath(); x.moveTo(pts[0][0], pts[0][1]); for (const p of pts) x.lineTo(p[0], p[1])
                    x.strokeStyle = Theme.encre2; x.lineWidth = 1.5; x.lineJoin = "round"; x.lineCap = "round"; x.stroke()
                    const l = pts[pts.length - 1]; x.beginPath(); x.arc(l[0], l[1], 2.5, 0, 2 * Math.PI); x.fillStyle = Theme.encre; x.fill()
                }
            }
            Texte { text: t.courtTendance; font.pixelSize: Theme.xs; color: Theme.discret }
            HoverHandler { id: ht }
            Bulle { visible: ht.hovered && t.infoTendance !== ""; text: t.infoTendance }
        }
        ColumnLayout { id: bas; spacing: 6; Layout.fillWidth: true; visible: children.length > 0 }
    }
}
