import QtQuick
import QtQuick.Layouts

// Machines du réseau maillé vues par Jarvis : présence, liaison et charge.
ColumnLayout {
    id: p
    property var vue: ({ machines: [] })
    property string dernier: ""
    property bool lit: false
    readonly property int enLigne: (vue.machines || []).filter(m => m.en_ligne).length
    spacing: 8
    function lire() { if (lit) return; lit = true; jarvis.demander("machines", '{"v":-1}', (r, e) => { lit = false; if (e) { vue = { machines: [], panne: e }; dernier = ""; return } dernier = r; vue = JSON.parse(r) }) }
    function depuis(vu) { const s = (p.vue.heure || Date.now() / 1000) - vu; if (s < 60) return "vue à l'instant"; const l = s < 3600 ? [s / 60, "min"] : s < 86400 ? [s / 3600, "h"] : [s / 86400, "j"]; return "vue il y a " + Math.floor(l[0]) + " " + l[1] }
    Timer { interval: 5000; repeat: true; triggeredOnStart: true; running: p.visible && fen.active; onTriggered: p.lire() }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Texte { text: "Machines"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
        Texte { text: p.vue.panne ? "hors ligne" : p.dernier ? p.enLigne + " en ligne sur " + p.vue.machines.length : ""; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
        Texte { text: "Annoncer"; font.pixelSize: 13; color: Theme.encre2 }
        Interrupteur { checked: !!p.vue.annoncer; Accessible.name: "Annoncer arrivées et départs"; onToggled: jarvis.demander("machines", JSON.stringify({ annoncer: checked }), (r, e) => { if (e) fen.dire(e, "error"); p.lire() }) }
    }
    Vide { visible: !(p.vue.machines || []).length; text: p.vue.panne || (p.dernier ? "Aucune machine sur le réseau." : "Connexion au réseau…") }
    Repeater {
        model: (p.vue.machines || []).length
        delegate: Rectangle {
            id: m
            required property int index
            readonly property var d: p.vue.machines[index] || ({ charge: {} })
            Layout.fillWidth: true; implicitHeight: mc.implicitHeight + 20; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait; opacity: d.en_ligne ? 1 : 0.65
            ColumnLayout {
                id: mc
                x: 14; y: 10; width: parent.width - 28; spacing: 6
                RowLayout { Layout.fillWidth: true; Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: m.d.en_ligne ? Theme.succes : Theme.discret } Texte { text: m.d.nom || ""; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true } Texte { text: m.d.en_ligne ? "En ligne" : "Hors ligne"; font.pixelSize: 12; color: m.d.en_ligne ? Theme.succes : Theme.discret } }
                Texte { text: [m.d.autre_nom, m.d.type, m.d.adresse, !m.d.en_ligne ? (m.d.vu ? p.depuis(m.d.vu) : "hors ligne") : m.d.ici ? "ce serveur" : m.d.liaison ? ("liaison " + m.d.liaison).replace("liaison par", "par") : "en ligne"].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
                Repeater {
                    model: m.d.charge && m.d.charge.processeur != null ? [["Charge", m.d.charge.processeur], ["Mémoire", m.d.charge.memoire]] : []
                    delegate: RowLayout { id: j; required property var modelData; Layout.fillWidth: true; spacing: 8; Texte { text: j.modelData[0]; font.pixelSize: 12; color: Theme.discret; Layout.preferredWidth: 60 } Rectangle { Layout.fillWidth: true; implicitHeight: 4; radius: 2; color: Theme.surface2; Rectangle { width: parent.width * Math.min(100, j.modelData[1]) / 100; height: 4; radius: 2; color: j.modelData[1] >= 90 ? Theme.erreur : Theme.encre2 } } Texte { text: j.modelData[1] + " %"; font.pixelSize: 12; color: Theme.discret; Layout.preferredWidth: 40; horizontalAlignment: Text.AlignRight } }
                }
            }
        }
    }
}
