import QtQuick
import QtQuick.Layouts

// Carte du réseau : le serveur CCS au centre, une ligne par liaison (repère 640 × 300 du SVG web).
ColumnLayout {
    id: p
    property var etat: null
    readonly property var pairs: etat ? etat.peers || [] : []
    readonly property var points: {
        const n = Math.max(pairs.length, 1), rx = Math.min(250, 120 + n * 18)
        return pairs.map((d, i) => { const a = -Math.PI / 2 + 2 * Math.PI * i / n; return { d: d, x: 320 + rx * Math.cos(a), y: 150 + 105 * Math.sin(a) } })
    }
    property real phase: 0
    spacing: 8
    ReseauFormat { id: f }
    onPointsChanged: toile.requestPaint()
    Timer { interval: 100; repeat: true; running: p.visible && p.pairs.some(d => d.path === "relay"); onTriggered: { p.phase = (p.phase + 1.2) % 14; toile.requestPaint() } }
    Item {
        id: zone
        readonly property real k: Math.min(width / 640, 340 / 300)
        readonly property real dx: (width - 640 * k) / 2
        Layout.fillWidth: true; Layout.preferredHeight: 300 * k
        Accessible.role: Accessible.Graphic; Accessible.name: "Carte du réseau : le serveur CCS au centre, une ligne par liaison"
        Canvas {
            id: toile
            anchors.fill: parent
            onPaint: {
                const c = getContext("2d"), k = zone.k
                c.reset()
                c.lineWidth = 2.5 * k; c.lineCap = "round"
                for (const q of p.points) {
                    const ton = f.voie(q.d.path).ton, eteint = ton === "idle" || ton === "offline"
                    c.strokeStyle = f.teinte(ton); c.globalAlpha = eteint ? 0.5 : 0.85
                    const x0 = zone.dx + 320 * k, y0 = 150 * k, x1 = zone.dx + q.x * k, y1 = q.y * k
                    const plein = ton === "relay" ? 8 : eteint ? 2 : 0, vide = ton === "relay" ? 6 : 7
                    c.beginPath()
                    if (!plein) { c.moveTo(x0, y0); c.lineTo(x1, y1) }
                    else {
                        const l = Math.hypot(x1 - x0, y1 - y0), ux = (x1 - x0) / l, uy = (y1 - y0) / l, pas = (plein + vide) * k
                        for (let t = (ton === "relay" ? p.phase * k : 0) - pas; t < l; t += pas) {
                            const a = Math.max(0, t), b = Math.min(l, t + plein * k)
                            if (b > a) { c.moveTo(x0 + ux * a, y0 + uy * a); c.lineTo(x0 + ux * b, y0 + uy * b) }
                        }
                    }
                    c.stroke()
                }
            }
            Connections { target: Theme; function onSombreChanged() { toile.requestPaint() } }
            onWidthChanged: requestPaint()
        }
        Repeater {
            model: [...p.points, ...(p.etat && p.etat.self ? [{ d: p.etat.self, x: 320, y: 150, moi: true }] : [])]
            delegate: Item {
                id: n
                required property var modelData
                readonly property bool principal: modelData.moi === true
                readonly property real r: (principal ? 30 : 22) * zone.k
                x: zone.dx + modelData.x * zone.k; y: modelData.y * zone.k
                opacity: principal || modelData.d.online ? 1 : 0.45
                Rectangle { x: -n.r; y: -n.r; width: 2 * n.r; height: width; radius: n.r; color: n.principal ? Theme.accent : Theme.surface; border.width: n.principal ? 0 : 1.5; border.color: Theme.trait }
                Icone { x: -width / 2; y: -height / 2; nom: f.icone(n.modelData.d); taille: Math.round((n.principal ? 26 : 20) * zone.k); couleur: n.principal ? Theme.accentEncre : Theme.encre }
                Texte { x: -width / 2; y: (n.principal ? 46 : 38) * zone.k - height + 4; text: n.modelData.d.name; font.pixelSize: 13; font.weight: Font.Medium; style: Text.Outline; styleColor: Theme.fond; elide: Text.ElideNone }
            }
        }
    }
    Flow {
        Layout.fillWidth: true; spacing: 16
        Repeater {
            model: ["lan", "direct", "relay", "offline"]
            delegate: Row {
                required property string modelData
                spacing: 6
                Rectangle { width: 18; height: 3; radius: 2; color: f.teinte(f.voie(parent.modelData).ton); anchors.verticalCenter: parent.verticalCenter }
                Texte { text: f.voie(parent.modelData).label; font.pixelSize: 12; color: Theme.encre2 }
            }
        }
    }
}
