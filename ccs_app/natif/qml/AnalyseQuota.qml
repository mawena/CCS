import QtQuick
import QtQuick.Layouts

// Tableau de bord du quota (quota.js) : compte actif, alerte avant la limite, usage par jour et par projet.
ColumnLayout {
    id: q
    property var b: null
    property var r: null
    property string echecB: ""
    property string echecR: ""
    property int jours: 7
    property int seuil: 80
    property int numero: 0
    ComptesOutils { id: o }
    Layout.fillWidth: true; spacing: 16

    function niveau(p) { const l = Math.min(seuil, 90); return p >= l ? "danger" : p >= l - 10 ? "warn" : "ok" }
    readonly property string alerte: {
        const x = []
        if (b && b.session && b.session.percent >= seuil) x.push("session à " + Math.round(b.session.percent) + " %")
        if (b && b.week && b.week.percent >= seuil) x.push("semaine (" + b.week.label + ") à " + Math.round(b.week.percent) + " %")
        return x.length ? "Limite proche : " + x.join(", ") + "." : ""
    }
    readonly property var parJour: {
        if (!r) return []
        const out = [], n = new Date()
        for (let i = jours - 1; i >= 0; i--) {
            const cle = Qt.formatDate(new Date(n.getFullYear(), n.getMonth(), n.getDate() - i), "yyyy-MM-dd")
            out.push([cle, Number((r.by_day || {})[cle]) || 0])
        }
        return out
    }
    readonly property real pic: Math.max(1, ...parJour.map(x => x[1]))

    function lireBref() {
        const v = Api.memoire("quota_seuil", 80); seuil = [60, 70, 80, 90].includes(v) ? v : 80
        Api.appel("quota.brief", {}, (x, e) => { echecB = e; b = e ? null : x })
    }
    function lireUsage() {
        const n = ++numero; r = null; echecR = ""
        Api.appel("analysis.report", { days: jours }, (x, e) => { if (n !== numero) return; echecR = e; if (!e) r = x })
    }
    function lire() { lireBref(); lireUsage() }

    ComptesNote { visible: !q.b; text: q.echecB || "Lecture du quota…"; color: q.echecB ? Theme.erreur : Theme.discret }
    Bouton { visible: q.echecB !== ""; petit: true; text: "Réessayer"; onClicked: q.lireBref() }
    Rectangle {
        visible: q.alerte !== "" && !!q.b; Layout.fillWidth: true; implicitHeight: al.implicitHeight + 24; radius: 12
        color: Theme.teinte(Theme.attente, 0.14); border.width: 1; border.color: Theme.teinte(Theme.attente, 0.4)
        Accessible.role: Accessible.AlertMessage; Accessible.name: q.alerte
        Texte { id: al; x: 16; y: 12; width: parent.width - 32; text: q.alerte; wrapMode: Text.Wrap; elide: Text.ElideNone; font.weight: Font.DemiBold }
    }
    ComptesCarte {
        visible: !!q.b; ecart: 14
        RowLayout {
            Layout.fillWidth: true
            Texte { text: q.b && q.b.account ? "Compte actif : " + q.b.account : "Aucun compte actif"; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Bouton { petit: true; genre: "plat"; text: "Alerte à " + q.seuil + " %"
                onClicked: fen.choisir({ titre: "Alerter à partir de", choix: [60, 70, 80, 90].map(t => ({ value: String(t), label: t + " %", primaire: t === q.seuil })) }, v => { Api.retenir("quota_seuil", Number(v)); q.lireBref() }) }
        }
        Repeater {
            model: q.b ? [q.b.session, q.b.week].filter(x => x) : []
            delegate: ComptesJauge { required property var modelData; libelle: modelData.label; pourcent: modelData.percent; detail: modelData.reset || ""; rouge: Math.min(q.seuil, 90); orange: Math.min(q.seuil, 90) - 10 }
        }
        ComptesNote { visible: !!q.b && !q.b.session && !q.b.week; text: "Pas encore de mesure du quota (démon arrêté ?)." }
        ComptesNote { visible: !!q.b && !!q.b.status; text: q.b && q.b.status ? q.b.status.text : ""; color: q.b && q.b.status && q.b.status.kind === "error" ? Theme.erreur : q.b && q.b.status && q.b.status.kind === "warning" ? Theme.attente : Theme.encre2 }
    }
    Onglets { noms: ["7 jours", "30 jours"]; index: q.jours === 30 ? 1 : 0; onChoisi: i => { q.jours = i ? 30 : 7; q.lireUsage() } }
    ComptesNote { visible: !q.r && !q.echecR; text: "Lecture des journaux…" }
    ComptesEtat { visible: q.echecR !== ""; texte: q.echecR; erreur: true; onReessayer: q.lireUsage() }
    ComptesCarte { visible: !!q.r && !q.r.responses; ComptesNote { text: "Aucune activité sur cette période." } }
    GridLayout {
        visible: !!q.r && q.r.responses > 0; Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: q.width >= 900 ? 2 : 1
        ComptesCarte {
            Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            Texte { text: "Par jour"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Row {
                id: barres
                Layout.fillWidth: true; Layout.preferredHeight: 160; spacing: 2
                Accessible.role: Accessible.Chart; Accessible.name: q.parJour.length ? "Usage par jour du " + q.parJour[0][0] + " au " + q.parJour[q.parJour.length - 1][0] : "Usage par jour"
                Repeater {
                    model: q.parJour
                    delegate: Item {
                        required property var modelData
                        width: (barres.width - 2 * (q.parJour.length - 1)) / Math.max(1, q.parJour.length); height: barres.height
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; radius: 2; height: modelData[1] ? Math.max(1, parent.height * modelData[1] / q.pic) : 0; color: modelData[1] === q.pic ? Theme.encre : Theme.traitFort }
                        HoverHandler { id: h }
                        Bulle { visible: h.hovered; delay: 100; text: modelData[0] + " : " + o.poids(modelData[1]) }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Texte { text: q.parJour.length ? q.parJour[0][0].slice(5) : ""; font.pixelSize: 11; color: Theme.discret; Layout.fillWidth: true }
                Texte { text: q.parJour.length ? q.parJour[q.parJour.length - 1][0].slice(5) : ""; font.pixelSize: 11; color: Theme.discret }
            }
            ComptesNote { text: q.r ? o.poids(q.r.total) + " jetons pondérés · " + q.r.responses + " réponses" : "" }
        }
        AnalyseParts { titre: "Par projet"; donnees: q.r ? q.r.by_project : ({}); total: q.r ? q.r.total : 0; combien: 10; valeurs: true }
    }
}
