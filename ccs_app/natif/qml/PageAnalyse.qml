import QtQuick
import QtQuick.Layouts

// Analyse (analysis.js) : usage pondéré par projet, modèle, compte et heure, sur 1, 7, 30 ou 90 jours.
// « Tableau de bord du quota » (quota.js) s'ouvre dans la même page.
Page {
    id: p
    property string vue: ""                // "" ou « quota »
    property int jours: 7
    property var r: null
    property var couts: null
    property string echec: ""
    property string echecCouts: ""
    property int numero: 0
    titre: vue === "quota" ? "Quota" : "Analyse"
    actions: Bouton { petit: true; genre: "plat"; icone: p.vue === "quota" ? "arrow-left" : "gauge"; text: p.vue === "quota" ? "Analyse" : "Tableau de bord du quota"; onClicked: { p.vue = p.vue === "quota" ? "" : "quota"; p.contentY = 0; p.lire() } }
    ComptesOutils { id: o }

    function lire() {
        if (vue === "quota") { quota.lire(); return }
        const n = ++numero; r = null; couts = null; echec = ""; echecCouts = ""
        Api.appel("costs.by_project_day", { days: jours }, (x, e) => { if (n !== numero) return; echecCouts = e; if (!e) couts = x })
        Api.appel("analysis.report", { days: jours }, (x, e) => { if (n !== numero) return; echec = e; if (!e) r = x })
    }
    Component.onCompleted: if (!!pont && pont.etat === "pret") lire()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (!!pont && pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    readonly property var heures: r ? r.by_hour || [] : []
    readonly property real picHeure: Math.max(1, ...heures)

    AnalyseQuota { id: quota; visible: p.vue === "quota" }

    ColumnLayout {
        visible: p.vue === ""; Layout.fillWidth: true; spacing: 16
        Onglets { noms: ["24 heures", "7 jours", "30 jours", "90 jours"]; index: [1, 7, 30, 90].indexOf(p.jours); onChoisi: i => { p.jours = [1, 7, 30, 90][i]; p.lire() } }
        ComptesNote { visible: !p.r && !p.echec; text: "Lecture des journaux…" }
        ComptesEtat { visible: p.echec !== ""; texte: p.echec; erreur: true; onReessayer: p.lire() }
        ComptesCarte {
            visible: !!p.r && !p.r.responses
            ComptesNote { text: "Aucune activité sur cette période."; horizontalAlignment: Text.AlignLeft }
            Bouton { visible: p.jours !== 30; petit: true; text: "Essayer 30 jours"; onClicked: { p.jours = 30; p.lire() } }
        }
        ComptesCarte {
            visible: !!p.r && p.r.responses > 0; ecart: 2
            Texte { text: p.r ? o.poids(p.r.total || 0) : ""; font.family: Theme.titre; font.pixelSize: 40; font.weight: Font.DemiBold; Layout.fillWidth: true }
            ComptesNote { text: p.r ? "jetons pondérés · " + p.r.responses + " réponses" : "" }
        }
        AnalyseCouts { visible: !!p.r; rapport: p.couts; echec: p.echecCouts }
        ComptesCarte {
            visible: !!p.r && p.r.responses > 0 && !!p.r.top && p.r.top.length > 0; ecart: 8
            Texte { text: "Gros consommateurs"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Repeater {
                model: p.r && p.r.top || []
                delegate: ColumnLayout {
                    id: tc
                    required property var modelData
                    Layout.fillWidth: true; spacing: 3
                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 8
                        Texte { text: tc.modelData.title; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        Texte { text: tc.modelData.project + " · " + Math.round(tc.modelData.share) + " %"; font.pixelSize: Theme.sm; color: Theme.discret }
                    }
                    Repeater { model: tc.modelData.causes || []; delegate: ComptesNote { required property var modelData; text: "• " + modelData } }
                }
            }
        }
        GridLayout {
            visible: !!p.r && p.r.responses > 0; Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
            columns: Math.max(1, Math.min(3, Math.floor((p.width - 96) / 360)))
            AnalyseParts { titre: "Par projet"; donnees: p.r ? p.r.by_project : ({}); total: p.r ? p.r.total || 0 : 0 }
            AnalyseParts { titre: "Par modèle"; donnees: p.r ? p.r.by_model : ({}); total: p.r ? p.r.total || 0 : 0 }
            AnalyseParts { titre: "Par compte"; donnees: p.r ? p.r.by_account : ({}); total: p.r ? p.r.total || 0 : 0 }
        }
        ComptesCarte {
            visible: !!p.r && p.r.responses > 0
            Texte { text: "Par heure"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Row {
                id: hr
                Layout.fillWidth: true; Layout.preferredHeight: 90; spacing: 2
                Accessible.role: Accessible.Chart; Accessible.name: "Usage par heure de la journée"
                Repeater {
                    model: p.heures
                    delegate: Item {
                        required property var modelData
                        required property int index
                        width: (hr.width - 2 * 23) / 24; height: hr.height
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(1, parent.height * modelData / p.picHeure); radius: 2; color: Theme.accent; opacity: h.hovered ? 1 : 0.85 }
                        HoverHandler { id: h }
                        Bulle { visible: h.hovered; delay: 100; text: index + " h : " + o.poids(modelData) }
                    }
                }
            }
            Rectangle { Layout.fillWidth: true; Layout.topMargin: -10; implicitHeight: 1; color: Theme.trait }
        }
    }
}
