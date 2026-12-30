import QtQuick
import QtQuick.Layouts

// Market (market.js) : comparer les annonces de Facebook et des sites de Lomé, alertes bonnes affaires.
Page {
    id: p
    property var alertes: null
    property string echec: ""
    property var ouvertes: ({})
    property var resultats: null
    property bool cherche: false
    property string echecRecherche: ""
    property string tri: "prix"
    property bool formulaire: false
    ComptesOutils { id: o }
    titre: "Market"
    readonly property var sites: ({ facebook: "Facebook", coinafrique: "CoinAfrique", assigame: "Assigamé", togogoo: "Togo Goo",
        assivito: "Assivito", achetia: "Achetia", nicelia: "Nicelia", lkm: "LKM Boutique", blokode: "Shop Blokode" })
    readonly property int colonnes: Math.max(1, Math.floor((width - 96 + 12) / 290))
    function prix(n) { return Number(n).toLocaleString(Qt.locale("fr_FR"), "f", 0).replace(/[\u202f\u00a0]/g, " ") + " F" }
    function trier(items) {
        const cher = x => x.price === null || x.price === undefined ? Infinity : x.price
        const l = [...items]
        if (tri === "site") return l.sort((a, b) => a.site.localeCompare(b.site, "fr") || cher(a) - cher(b))
        if (tri === "prix-desc") return l.sort((a, b) => (b.price ?? -1) - (a.price ?? -1))
        return l.sort((a, b) => cher(a) - cher(b))
    }
    function charger() { Api.appel("market.alerts", {}, (d, e) => { echec = e; if (!e) alertes = d }) }
    function agir(m, params, dit) { Api.appel(m, params, (r, e) => { if (e) fen.dire(e, "error"); else { fen.dire(dit); charger() } }) }
    function lancer() {
        if (!mots.text.trim() || cherche) return
        cherche = true; resultats = null; echecRecherche = ""
        Api.appel("market.search", { query: mots.text, max: max.text || null }, (r, e) => { cherche = false; echecRecherche = e; if (!e) resultats = r })
    }
    function ouvrirFormulaire() {
        if (!formulaire) { q.text = mots.text; auMoins.text = ""; sans.text = ""; plafond.text = max.text; fb.checked = true; formulaire = true }
        q.forceActiveFocus()
    }
    function creer() {
        if (!q.text.trim() || creation.envoi) return
        const liste = v => v.split(",").map(t => t.trim()).filter(x => x)
        creation.envoi = true
        const choisis = Object.keys(sites).filter(s => s !== "coinafrique" && (s !== "facebook" || fb.checked))
        Api.appel("market.alert_add", { query: q.text, any: liste(auMoins.text), none: liste(sans.text), max: plafond.text || null, sites: choisis }, (a, e) => {
            creation.envoi = false
            if (e) { fen.dire(e, "error"); return }
            fen.dire(a.hits.length ? "Alerte créée : " + a.hits.length + " annonce" + (a.hits.length > 1 ? "s" : "") + " déjà en ligne." : "Alerte créée.")
            formulaire = false; charger()
        })
    }
    Component.onCompleted: if (!!pont && pont.etat === "pret") charger()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") charger()
    Connections { target: pont; function onEtatChange() { if (!!pont && pont.etat === "pret") p.charger(); else if (pont.etat === "connexion") { p.alertes = null; p.resultats = null } } }

    // ---- alertes ------------------------------------------------------------------------
    ColumnLayout {
        Layout.fillWidth: true; spacing: 12
        ComptesBloc { titre: "Alertes"; Bouton { petit: true; icone: "plus"; text: "Nouvelle alerte"; onClicked: p.ouvrirFormulaire() } }
        ComptesCarte {
            id: creation
            property bool envoi: false
            visible: p.formulaire
            GridLayout {
                Layout.fillWidth: true; columns: p.width - 96 >= 800 ? 2 : 1; columnSpacing: 16; rowSpacing: 10
                ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                    Texte { text: "Mots obligatoires"; font.pixelSize: Theme.sm }
                    Champ { id: q; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "macbook"; onAccepted: p.creer() }
                    ComptesNote { text: "Tous présents dans le titre."; font.pixelSize: Theme.xs } }
                ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                    Texte { text: "Au moins un de"; font.pixelSize: Theme.sm }
                    Champ { id: auMoins; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "m1, m2, m3"; onAccepted: p.creer() }
                    ComptesNote { text: "Séparés par des virgules."; font.pixelSize: Theme.xs } }
                ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                    Texte { text: "Sans"; font.pixelSize: Theme.sm }
                    Champ { id: sans; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "coque, chargeur"; onAccepted: p.creer() }
                    ComptesNote { text: "Écarte les accessoires."; font.pixelSize: Theme.xs } }
                ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                    Texte { text: "Prix maximum (F)"; font.pixelSize: Theme.sm }
                    Champ { id: plafond; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "200000"; validator: IntValidator { bottom: 1 } onAccepted: p.creer() }
                    ComptesNote { text: "Facultatif."; font.pixelSize: Theme.xs } }
            }
            RowLayout { spacing: 10; Interrupteur { id: fb; checked: true; Accessible.name: "Chercher aussi sur Facebook, une fois par jour" } Texte { text: "Chercher aussi sur Facebook, une fois par jour"; font.pixelSize: Theme.sm } }
            Row { spacing: 8; Bouton { petit: true; genre: "primaire"; text: "Créer l'alerte"; enabled: !creation.envoi; onClicked: p.creer() } Bouton { petit: true; genre: "plat"; text: "Annuler"; onClicked: p.formulaire = false } }
        }
        ComptesEtat { visible: p.echec !== ""; texte: p.echec; erreur: true; onReessayer: p.charger() }
        ComptesNote { visible: !p.alertes && !p.echec; text: "Chargement…" }
        ComptesCarte {
            visible: !!(p.alertes && p.alertes.facebook_paused)
            RowLayout { Layout.fillWidth: true; spacing: 8
                Icone { nom: "triangle-alert"; taille: 16; couleur: Theme.attente; Layout.alignment: Qt.AlignTop }
                ComptesNote { color: Theme.encre; text: "Facebook est en pause : rouvre ta session sur navi.mawena.cloud, puis demande « ccs market login » dans une session Market. Les autres sites continuent." } }
        }
        ComptesCarte { visible: !!p.alertes && !p.alertes.alerts.length; ComptesNote { text: "Aucune alerte. Enregistre une recherche : CCS la relance chaque jour et te prévient d'une nouvelle annonce ou d'une baisse de prix." } }
        Repeater {
            model: p.alertes ? p.alertes.alerts : []
            delegate: ComptesCarte {
                id: al
                required property var modelData
                readonly property bool ouverte: !!p.ouvertes[modelData.id]
                readonly property int signales: modelData.hits.filter(h => h.kind).length
                readonly property var criteres: [modelData.any.length ? "au moins : " + modelData.any.join(", ") : "", modelData.none.length ? "sans : " + modelData.none.join(", ") : "",
                    modelData.min ? "dès " + p.prix(modelData.min) : "", modelData.max ? "jusqu'à " + p.prix(modelData.max) : ""].filter(x => x)
                readonly property real vu: Math.max(0, ...Object.values(modelData.last || {}))
                Item {
                    Layout.fillWidth: true; implicitHeight: 28
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: { const v = Object.assign({}, p.ouvertes); v[al.modelData.id] = !v[al.modelData.id]; p.ouvertes = v } }
                    RowLayout {
                        anchors.fill: parent; spacing: 8
                        Icone { nom: al.ouverte ? "chevron-down" : "chevron-right"; taille: 16 }
                        Texte { text: al.modelData.query; font.weight: Font.DemiBold }
                        Texte { text: al.criteres.join(" · "); font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
                        ComptesPilule { visible: !al.modelData.active; texte: "En pause"; genre: "waiting" }
                        ComptesPilule { visible: al.signales > 0; texte: al.signales + " signalée" + (al.signales > 1 ? "s" : ""); genre: "done" }
                        ComptesPilule { texte: al.modelData.hits.length + " annonce" + (al.modelData.hits.length > 1 ? "s" : "") }
                    }
                }
                ComptesNote { visible: al.ouverte; text: al.modelData.sites.map(s => p.sites[s] || s).join(", ") + ". " + (al.vu ? "Dernier passage " + o.depuis(al.vu) + "." : "Pas encore relancée.") + (al.modelData.sites.includes("facebook") && !al.modelData.last.facebook ? " Facebook sera lu au prochain passage du jour." : "") }
                ComptesNote { visible: al.ouverte && text !== ""; text: Object.values(al.modelData.errors || {}).join(" ; "); color: Theme.attente }
                ComptesNote { visible: al.ouverte && !al.modelData.hits.length; text: "Rien pour l'instant." }
                GridLayout {
                    visible: al.ouverte && al.modelData.hits.length > 0; Layout.fillWidth: true; columns: p.colonnes; columnSpacing: 12; rowSpacing: 12
                    Repeater { model: al.ouverte ? al.modelData.hits : []; delegate: MarketFiche { required property var modelData; annonce: modelData; Layout.preferredWidth: 1; Layout.fillHeight: true } }
                }
                Flow {
                    visible: al.ouverte; Layout.fillWidth: true; spacing: 8
                    Bouton { petit: true; genre: "plat"; text: al.modelData.active ? "Mettre en pause" : "Reprendre"; onClicked: p.agir("market.alert_set", { id: al.modelData.id, active: !al.modelData.active }, al.modelData.active ? "Alerte en pause." : "Alerte reprise.") }
                    Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Supprimer"
                        onClicked: { const a = al.modelData; fen.confirmer({ titre: "Supprimer l'alerte « " + a.query + " » ?", bouton: "Supprimer", danger: true }, () => p.agir("market.alert_remove", { id: a.id }, "Alerte supprimée.")) } }
                }
            }
        }
    }

    // ---- comparateur ----------------------------------------------------------------------
    ColumnLayout {
        Layout.fillWidth: true; spacing: 12
        ComptesBloc { titre: "Comparer les annonces" }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Champ { id: mots; Layout.fillWidth: true; placeholderText: "macbook m1"; Accessible.name: "Article cherché"; onAccepted: p.lancer() }
            Champ { id: max; implicitWidth: 200; placeholderText: "Prix maximum (F)"; Accessible.name: "Prix maximum en francs CFA"; validator: IntValidator { bottom: 1 } onAccepted: p.lancer() }
            Bouton { genre: "primaire"; icone: "search"; text: "Comparer"; enabled: !p.cherche; onClicked: p.lancer() }
        }
        ComptesNote { visible: p.cherche; text: "Recherche sur Facebook et les sites de Lomé, environ 20 secondes…" }
        ComptesEtat { visible: p.echecRecherche !== ""; texte: p.echecRecherche; erreur: true; onReessayer: p.lancer() }
        Repeater { model: p.resultats ? p.resultats.errors : []; delegate: ComptesNote { required property var modelData; text: modelData; color: Theme.attente } }
        ComptesCarte { visible: !!p.resultats && !p.resultats.items.length; ComptesNote { text: "Aucune annonce. Essaie des mots plus courts, ou crée une alerte." } }
        RowLayout {
            visible: !!p.resultats && p.resultats.items.length > 0; Layout.fillWidth: true
            ComptesNote { text: p.resultats ? p.resultats.items.length + " article" + (p.resultats.items.length > 1 ? "s" : "") : "" }
            Onglets { noms: ["Moins cher", "Plus cher", "Par site"]; index: ["prix", "prix-desc", "site"].indexOf(p.tri); onChoisi: i => p.tri = ["prix", "prix-desc", "site"][i] }
        }
        GridLayout {
            visible: !!p.resultats && p.resultats.items.length > 0; Layout.fillWidth: true; columns: p.colonnes; columnSpacing: 12; rowSpacing: 12
            Repeater { model: p.resultats ? p.trier(p.resultats.items) : []; delegate: MarketFiche { required property var modelData; annonce: modelData; Layout.preferredWidth: 1; Layout.fillHeight: true; Layout.alignment: Qt.AlignTop } }
        }
    }
}
