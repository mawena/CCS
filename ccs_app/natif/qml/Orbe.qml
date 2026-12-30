import QtQuick

// Le cercle de Jarvis : anneaux qui suivent la voix, arcs tournants pendant la conversation.
Item {
    id: o
    property int taille: 220
    readonly property bool vif: ["ecoute", "parle", "action", "connexion"].includes(jarvis.etat)
    readonly property color teinte: jarvis.etat === "erreur" ? Theme.erreur : jarvis.etat === "action" || jarvis.etat === "connexion" ? Theme.attente : vif ? Theme.succes : jarvis.etat === "veille" ? Theme.encre : Theme.encre2
    implicitWidth: taille; implicitHeight: taille; activeFocusOnTab: true
    onTeinteChanged: toile.requestPaint()
    Accessible.role: Accessible.Button; Accessible.name: jarvis.actif ? "Mettre Jarvis en veille" : "Parler à Jarvis"
    Keys.onReturnPressed: jarvis.basculer(); Keys.onSpacePressed: jarvis.basculer()
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: jarvis.basculer() }
    Rectangle { anchors.centerIn: parent; width: o.taille * 0.36; height: width; radius: width / 2; color: Theme.teinte(o.teinte, o.vif ? 0.18 : 0.08); border.width: o.activeFocus ? 2 : 0; border.color: Theme.discret }
    Icone { anchors.centerIn: parent; nom: jarvis.etat === "parle" ? "volume-2" : "mic"; taille: Math.round(o.taille * 0.13); couleur: o.teinte }
    property real lisse: 0
    property real t: 0
    Timer { interval: 40; repeat: true; running: o.visible && (o.vif || jarvis.micOuvert); onTriggered: { o.t += 40; o.lisse += (jarvis.niveau - o.lisse) * 0.3; toile.requestPaint() } onRunningChanged: if (!running) { o.lisse = 0; toile.requestPaint() } }
    Canvas {
        id: toile
        anchors.fill: parent
        onPaint: {
            const c = getContext("2d"), k = width / 480, m = width / 2
            c.reset(); c.strokeStyle = o.teinte
            for (let i = 0; i < 4; i++) {
                c.globalAlpha = Math.max(0.08, (o.vif ? 0.9 : 0.45) - i * 0.18); c.lineWidth = (i ? 2 : 5) * Math.max(k, 0.6)
                c.beginPath(); c.arc(m, m, Math.min(m - 3, (90 + i * 30 + o.lisse * (20 + i * 14) + Math.sin(o.t / 900 + i) * 3) * k), 0, Math.PI * 2); c.stroke()
            }
            if (!o.vif) return
            c.globalAlpha = 1; c.lineWidth = 6 * Math.max(k, 0.5)
            for (let i = 0; i < 3; i++) { const a = o.t / 700 + i * Math.PI * 2 / 3; c.beginPath(); c.arc(m, m, 66 * k, a, a + 1.2); c.stroke() }
        }
    }
}
