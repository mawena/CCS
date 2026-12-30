import QtQuick
import QtQuick.Layouts

// Dépenses par projet et par jour (analysis-costs.js) : barres empilées, abonnement ou API.
ComptesCarte {
    id: c
    property var rapport: null
    property string echec: ""
    property string cote: "subscription"
    ComptesOutils { id: o }
    readonly property var couleurs: ["#6366f1", "#f59e0b", "#10b981", "#ec4899", "#06b6d4", "#ef4444"]
    readonly property string autres: "#9a9996"
    readonly property var part: rapport ? rapport[cote] || ({}) : ({})
    // Projets de la part choisie, du plus cher au moins cher ; au-delà de six : « Autres ».
    readonly property var serie: {
        if (!rapport) return { cles: [], couleur: {}, jours: [], pic: 0 }
        const depense = part.by_project || {}
        const noms = (rapport.projects || []).filter(p => depense[p] > 0)
        const montres = noms.length > couleurs.length ? noms.slice(0, couleurs.length - 1) : noms
        const couleur = {}; montres.forEach((p, i) => couleur[p] = couleurs[i])
        const reste = noms.filter(p => couleur[p] === undefined)
        const cles = [...montres, ...(reste.length ? ["Autres"] : [])]
        if (reste.length) couleur["Autres"] = autres
        const jours = (rapport.dates || []).map(date => {
            const jour = (part.by_day || {})[date] || {}, v = {}
            cles.forEach(k => v[k] = 0)
            for (const [p, x] of Object.entries(jour)) { const k = couleur[p] !== undefined ? p : "Autres"; if (v[k] !== undefined) v[k] += x }
            return { date: date, v: v, total: Object.values(v).reduce((a, b) => a + b, 0) }
        })
        return { cles: cles, couleur: couleur, jours: jours, pic: Math.max(0, ...jours.map(d => d.total)) }
    }
    readonly property int pas: Math.ceil(serie.jours.length / 8)
    function court(iso) { const x = iso.split("-"); return Number(x[2]) + "/" + Number(x[1]) }
    function montantDe(k) {
        const p = part.by_project || {}
        if (k !== "Autres") return p[k]
        return Object.entries(p).filter(x => serie.couleur[x[0]] === undefined || x[0] === "Autres").reduce((a, x) => a + x[1], 0)
    }

    RowLayout {
        Layout.fillWidth: true; spacing: 12
        Texte { text: "Dépenses par projet et par jour"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
        Onglets { noms: ["Abonnement (équiv. API)", "API"]; index: c.cote === "api" ? 1 : 0; onChoisi: i => c.cote = i ? "api" : "subscription" }
    }
    ComptesNote { visible: !c.rapport; text: c.echec ? "Coûts indisponibles : " + c.echec : "Calcul des coûts…" }
    RowLayout {
        visible: !!c.rapport; Layout.fillWidth: true; spacing: 8
        Texte { text: o.montant(c.part.total); font.family: Theme.titre; font.pixelSize: Theme.xxl; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignBottom }
        ComptesNote {
            Layout.alignment: Qt.AlignBottom; bottomPadding: 6
            text: (c.cote === "subscription" ? "ce que l'abonnement aurait coûté au tarif de l'API" : "dépenses réelles des fournisseurs passés par le proxy")
                  + " · " + (c.part.responses || 0) + " réponses" + (c.part.unknown ? " · certains tarifs inconnus (comptés 0 $)" : "")
        }
    }
    ComptesNote { visible: !!c.rapport && !(c.part.total > 0); text: "Aucune dépense sur cette période." }
    Item {
        visible: !!c.rapport && c.part.total > 0
        Layout.fillWidth: true; implicitHeight: 240
        Accessible.role: Accessible.Chart; Accessible.name: "Dépenses par jour, maximum " + o.montant(c.serie.pic)
        readonly property real zone: height - 18 - 22
        id: graphe
        Rectangle { y: 18; width: parent.width; height: 1; color: Theme.trait; visible: c.serie.pic > 0 }
        Rectangle { y: parent.height - 22; width: parent.width; height: 1; color: Theme.traitFort }
        Texte { anchors.right: parent.right; y: 0; text: o.montant(c.serie.pic); font.pixelSize: 11; color: Theme.discret }
        Repeater {
            model: c.serie.jours
            delegate: Item {
                id: col
                required property var modelData
                required property int index
                width: graphe.width / Math.max(1, c.serie.jours.length); height: graphe.height; x: index * width
                Column {
                    anchors { bottom: parent.bottom; bottomMargin: 22; horizontalCenter: parent.horizontalCenter }
                    Repeater {
                        model: c.serie.cles.slice().reverse()
                        delegate: Rectangle {
                            required property var modelData
                            readonly property real v: col.modelData.v[modelData] || 0
                            visible: v > 0
                            width: Math.max(1, Math.min(48, col.width * 0.72)); height: c.serie.pic > 0 ? Math.max(0.5, v * graphe.zone / c.serie.pic) : 0
                            color: c.serie.couleur[modelData]
                        }
                    }
                }
                Texte { visible: col.index % c.pas === 0 || col.index === c.serie.jours.length - 1; anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter } text: c.court(col.modelData.date); font.pixelSize: 11; color: Theme.discret; elide: Text.ElideNone }
                HoverHandler { id: h }
                Bulle { visible: h.hovered; delay: 100; text: [col.modelData.date + " : " + o.montant(col.modelData.total), ...c.serie.cles.filter(k => col.modelData.v[k] > 0).map(k => k + " : " + o.montant(col.modelData.v[k]))].join("\n") }
            }
        }
    }
    Flow {
        visible: !!c.rapport; Layout.fillWidth: true; spacing: 16
        Repeater {
            model: c.serie.cles
            delegate: Row {
                required property var modelData
                spacing: 6
                Rectangle { width: 10; height: 10; radius: 3; color: c.serie.couleur[modelData]; anchors.verticalCenter: parent.verticalCenter }
                Texte { text: modelData; font.pixelSize: Theme.sm; width: Math.min(implicitWidth, 240) }
                Texte { text: o.montant(c.montantDe(modelData)); font.pixelSize: Theme.sm; color: Theme.discret }
            }
        }
    }
}
