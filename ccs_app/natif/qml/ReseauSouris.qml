import QtQuick
import QtQuick.Layouts

// Sous-onglet Souris (web/souris.js) : pavé tactile, boutons, sensibilité.
ColumnLayout {
    id: s
    spacing: 16
    property real sensibilite: 1.2
    property var geste: null                     // { t0, max, bouge, glisser, sx, sy }
    property var doigts: ({})
    property int nDoigts: 0
    property real dx: 0
    property real dy: 0
    property double dernier: 0
    readonly property bool glisse: !!geste && geste.glisser === true
    property bool tenu: false

    function borner(v, a, b) { return Math.min(b, Math.max(a, v)) }
    function accelerer(d) { return d * sensibilite * (1 + Math.min(Math.abs(d), 24) / 16) }
    function envoyer(ev) { cible.envoyer([ev]) }
    // Déplacements regroupés : au plus un « move » toutes les 24 ms, le reste fractionnaire attend.
    function vider() {
        attente.stop()
        const x = Math.trunc(dx), y = Math.trunc(dy)
        if (!x && !y) return
        dx -= x; dy -= y; dernier = Date.now()
        envoyer({ t: "move", dx: x, dy: y })
    }
    function ajouter(x, y) {
        dx += x; dy += y
        if (attente.running) return
        const reste = 24 - (Date.now() - dernier)
        if (reste <= 0) vider(); else { attente.interval = reste; attente.start() }
    }
    function clic(bouton, n) { vider(); envoyer({ t: "click", button: bouton, count: n || 1 }) }
    function crans(px) { const n = Math.trunc(px / 24); return [n, px - n * 24] }

    function poser(points) {
        for (const p of points) { if (doigts[p.pointId] === undefined) nDoigts += 1; doigts[p.pointId] = { x: p.x, y: p.y, x0: p.x, y0: p.y } }
        if (!geste) { geste = { t0: Date.now(), max: nDoigts, bouge: false, glisser: false, sx: 0, sy: 0 }; long_.restart() }
        else geste.max = Math.max(geste.max, nDoigts)
        if (nDoigts > 1) long_.stop()
    }
    function bouger(points) {
        for (const p of points) {
            const d = doigts[p.pointId]
            if (!d || !geste) continue
            const ddx = p.x - d.x, ddy = p.y - d.y
            d.x = p.x; d.y = p.y
            if (Math.hypot(d.x - d.x0, d.y - d.y0) > 8) { geste.bouge = true; long_.stop() }
            if (nDoigts >= 2) {
                geste.sx -= ddx / nDoigts; geste.sy -= ddy / nDoigts
                const x = crans(geste.sx), y = crans(geste.sy)
                if (x[0] || y[0]) { geste.sx = x[1]; geste.sy = y[1]; envoyer({ t: "scroll", dx: borner(x[0], -50, 50), dy: borner(y[0], -50, 50) }) }
            } else if (geste.max === 1 || geste.glisser) ajouter(accelerer(ddx), accelerer(ddy))
        }
    }
    function lever(points, annule) {
        let leve = false
        for (const p of points) if (doigts[p.pointId] !== undefined) { delete doigts[p.pointId]; nDoigts -= 1; leve = true }
        if (!leve || !geste || nDoigts > 0) return
        long_.stop()
        const g = geste
        geste = null
        vider()
        if (g.glisser) { tenu = false; envoyer({ t: "button", button: "left", down: false }); return }
        if (annule || g.bouge) return
        const duree = Date.now() - g.t0
        if (g.max >= 2 && duree < 350) clic("right")
        else if (g.max === 1 && duree < 250) clic("left")
    }
    Component.onCompleted: { const v = parseFloat(Api.memoire("ccs.souris.sensibilite", 1.2)); sensibilite = isFinite(v) ? borner(v, 0.5, 3) : 1.2 }
    Component.onDestruction: if (tenu) envoyer({ t: "button", button: "left", down: false })
    Timer { id: attente; onTriggered: s.vider() }
    Timer {
        id: long_
        interval: 450
        onTriggered: { if (!s.geste || s.geste.bouge || s.nDoigts !== 1) return; s.geste.glisser = true; s.tenu = true; s.envoyer({ t: "button", button: "left", down: true }) }
    }

    Carte {
        ReseauTitre { icone: "mouse"; text: "Souris" }
        ReseauCible { id: cible; genre: "mouse"; Layout.bottomMargin: 12 }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 8; enabled: cible.cible !== ""; opacity: enabled ? 1 : 0.45
            Rectangle {
                id: pave
                Layout.fillWidth: true; Layout.preferredHeight: 360; radius: 16; color: Theme.surface2
                border.width: s.tenu || activeFocus ? 2 : 1; border.color: s.tenu ? Theme.accent : Theme.traitFort
                activeFocusOnTab: true
                Accessible.role: Accessible.Pane; Accessible.name: "Pavé tactile : glisser pour déplacer, toucher pour cliquer, deux doigts pour défiler ou clic droit"
                MultiPointTouchArea {
                    anchors.fill: parent
                    onPressed: l => { pave.forceActiveFocus(); s.poser(l) }
                    onUpdated: l => s.bouger(l)
                    onReleased: l => s.lever(l, false)
                    onCanceled: l => s.lever(l, true)
                    onGestureStarted: g => g.grab()          // la page ne doit pas défiler sous le doigt
                }
                MouseArea {                                 // molette d'une vraie souris : un cran par geste
                    anchors.fill: parent; acceptedButtons: Qt.NoButton; cursorShape: Qt.CrossCursor
                    onWheel: w => { const y = -Math.sign(w.angleDelta.y), x = -Math.sign(w.angleDelta.x); if (x || y) s.envoyer({ t: "scroll", dx: x, dy: y }); w.accepted = true }
                }
                Texte { anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16 } text: "Glisser · toucher = clic · 2 doigts = défiler / clic droit · appui long = glisser-déposer"; font.pixelSize: 12; color: Theme.encre2; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 6
                Bouton { Layout.fillWidth: true; Layout.preferredWidth: 10; implicitHeight: 56; text: "Gauche"; onClicked: s.clic("left"); Accessible.name: "Clic gauche" }
                Bouton { Layout.fillWidth: true; Layout.preferredWidth: 6; implicitHeight: 56; text: "Milieu"; onClicked: s.clic("middle"); Accessible.name: "Clic milieu" }
                Bouton { Layout.fillWidth: true; Layout.preferredWidth: 10; implicitHeight: 56; text: "Droit"; onClicked: s.clic("right"); Accessible.name: "Clic droit" }
            }
            RowLayout {
                Layout.fillWidth: true; Layout.topMargin: 4; spacing: 10
                Texte { text: "Sensibilité"; font.pixelSize: Theme.sm }
                ReseauCurseur { Layout.fillWidth: true; from: 0.5; to: 3; stepSize: 0.1; value: s.sensibilite; Accessible.name: "Sensibilité"; onMoved: { s.sensibilite = value; Api.retenir("ccs.souris.sensibilite", value) } }
                Texte { text: "×" + s.sensibilite.toFixed(1); color: Theme.encre2; font.pixelSize: Theme.sm; Layout.preferredWidth: 40 }
                Bouton { petit: true; text: "Double-clic"; onClicked: s.clic("left", 2) }
            }
        }
    }
}
