import QtQuick
import QtQuick.Layouts

// Comptes (home.js), de haut en bas : synthèse, comptes Claude, OpenAI et Codex, relais par clés API,
// machines et connexions, entretien. Rafraîchi chaque minute.
Page {
    id: p
    property var st: null
    property var r: null
    property string echec: ""
    property var semaine: []                     // équivalent API de l'usage Claude, 7 jours
    // synchro, OpenAI, connexions, entretien : réservés au super-administrateur (refusés sinon par le serveur)
    readonly property bool superAdmin: !!pont && pont.source === "local" || !!(fen.admin && fen.admin.admin)
    readonly property var actif: r ? r.cards.find(c => c.active) || null : null
    titre: "Comptes"
    sous: {
        if (!r) return echec ? "" : "Lecture…"
        const best = r.best && r.best.name ? "Meilleur compte : " + r.best.name + " (" + r.best.reason + ")" : ""
        return [r.updated_at ? "Mis à jour " + o.depuis(r.updated_at) : "", best].filter(x => x).join(" · ")
    }
    actions: [
        Bouton { id: bs; visible: p.superAdmin; genre: "plat"; petit: true; text: "Synchroniser les machines"; bulle: "Recopier les connexions (Claude, fournisseurs, Codex) sur toutes les machines et reconnecter celles qui sont déconnectées"; onClicked: p.synchroniser() },
        Bouton { id: ba; petit: true; text: "Actualiser"; onClicked: p.actualiser() }]

    ComptesOutils { id: o }

    function lire() {
        Api.appel("accounts.state", {}, (s, e1) => Api.appel("accounts.cards", {}, (c, e2) => {
            echec = e1 || e2
            if (echec) return
            st = s; r = c
            connexions.lire(); openai.lire()
            Api.appel("costs.by_project_day", { days: 7 }, (x, e) => {
                if (e) return
                const byDay = x.subscription && x.subscription.by_day || {}
                semaine = (x.dates || []).map(d => Object.values(byDay[d] || {}).reduce((a, b) => a + b, 0))
            })
        }))
    }
    function toutLire() { lire(); relais.lire(); entretien.lire() }
    function actualiser() {
        ba.enabled = false
        Api.appel("accounts.refresh", {}, (v, e) => {
            ba.enabled = true
            if (e) { fen.dire(e, "error", { label: "Réessayer", run: () => p.actualiser() }); return }
            fen.dire("Actualisation demandée : les chiffres arrivent dans quelques secondes.")
            apres.restart()
        })
    }
    function synchroniser() {
        bs.enabled = false
        Api.appel("accounts.sync", {}, (res, e) => {
            bs.enabled = true
            if (e) { fen.dire(e, "error", { label: "Réessayer", run: () => p.synchroniser() }); return }
            const lignes = (res.lines || []).filter(l => !l.startsWith("Machines lues"))
            const change = lignes.filter(l => !/injoignable|hors ligne|pas de SSH|synchro coupée|déjà à jour/.test(l))
            fen.dire(change.length ? change.join(" ") : "Connexions déjà à jour sur toutes les machines.")
            lire()
        })
    }
    Timer { id: apres; interval: 4000; onTriggered: { p.lire(); fen.dire("Comptes actualisés.") } }
    Timer { interval: 60000; repeat: true; running: p.visible && !!pont && pont.etat === "pret"; onTriggered: p.lire() }
    Component.onCompleted: if (!!pont && pont.etat === "pret") toutLire()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") toutLire()
    onSuperAdminChanged: if (visible && !!pont && pont.etat === "pret") toutLire()
    Connections {
        target: pont
        function onEtatChange() { if (!!pont && pont.etat === "pret") p.toutLire(); else if (pont.etat === "connexion") { p.r = null; p.st = null; p.semaine = [] } }
        function onEvenement(nom, d) { if (nom === "reconnected") p.toutLire() }
    }
    function voir(bloc) { if (bloc.visible) contentY = Math.max(0, Math.min(bloc.mapToItem(contentItem, 0, 0).y - 16, contentHeight - height)) }

    // ---- synthèse ------------------------------------------------------------------------
    GridLayout {
        Layout.fillWidth: true; columnSpacing: 12; rowSpacing: 12
        columns: Math.max(2, Math.floor((p.width - 96) / 200))
        ComptesTuile {
            readonly property var pic: p.actif && p.actif.main.length ? Math.max(...p.actif.main.map(g => g.percent || 0)) : null
            libelle: "Claude"; visible: !!p.st
            valeur: p.st && p.st.active || "Aucun compte"
            detail: p.actif && p.actif.main.length ? p.actif.main.map(g => g.label + " " + Math.round(g.percent) + " %").join(" · ") : p.st && p.st.active ? "compte actif" : "ajoute un compte ci-dessous"
            genre: p.st && p.st.active ? (pic === null ? "" : pic >= 90 ? "error" : pic >= 70 ? "warn" : "ok") : "warn"
            tendance: p.semaine
            readonly property real total: p.semaine.reduce((a, b) => a + b, 0)
            infoTendance: "7 derniers jours : " + o.dollars(total) + " éq. API (dernier point : aujourd'hui)"
            courtTendance: "7 j : " + o.dollars(total)
            onOuvrir: p.voir(blocClaude)
        }
        ComptesTuile { libelle: "Codex"; visible: !!openai.r; valeur: openai.codexValeur; detail: openai.codexDetail; genre: openai.codexGenre; tendance: openai.codexJours; infoTendance: "7 derniers jours : " + o.jetons(openai.codexTotal) + " jetons (dernier point : aujourd'hui)"; courtTendance: "7 j : " + o.jetons(openai.codexTotal); onOuvrir: p.voir(openai) }
        ComptesTuile { libelle: "API OpenAI"; visible: !!openai.r; valeur: openai.apiValeur; detail: openai.apiDetail; genre: openai.apiGenre; tendance: openai.apiJours; infoTendance: "7 derniers jours : " + o.dollars(openai.apiTotal) + " (dernier point : aujourd'hui)"; courtTendance: "7 j : " + o.dollars(openai.apiTotal); onOuvrir: p.voir(openai) }
        ComptesTuile { libelle: "Connexions"; visible: connexions.lu; valeur: connexions.valeur; detail: connexions.detail; genre: connexions.genre; onOuvrir: p.voir(connexions) }
        ComptesTuile { libelle: "Serveur"; visible: entretien.titre !== ""; valeur: entretien.titre; detail: entretien.texte; genre: entretien.niveau; onOuvrir: p.voir(entretien) }
        ComptesTuile {
            id: pause
            Layout.columnSpan: parent.columns >= 6 ? 1 : 2
            visible: !!p.st; cliquable: false; libelle: "Bascule automatique"
            property string duree: ""
            readonly property var choix: p.st && p.st.pause_choices || []
            readonly property string decision: p.r && p.r.auto_switch && p.r.auto_switch.decision && p.r.auto_switch.decision.reason || ""
            valeur: p.st && p.st.pause ? "En pause" : "Active"
            detail: p.st && p.st.pause ? p.st.pause.label : (decision || "bascule et orchestrateur actifs")
            genre: p.st && p.st.pause ? "warn" : "ok"
            function regler(c, dit) { Api.appel("pause.set", { choice: c }, (v, e) => { fen.dire(e || dit, e ? "error" : "info"); p.lire() }) }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Choix { visible: !(p.st && p.st.pause); Layout.fillWidth: true; implicitHeight: 34; implicitWidth: 100; elements: pause.choix; valeur: pause.duree || (pause.choix.length ? pause.choix[0][0] : ""); onChoisi: v => pause.duree = v }
                Bouton { petit: true; text: p.st && p.st.pause ? "Reprendre" : "Pause"; onClicked: { if (p.st.pause) pause.regler("off", "Pause levée."); else pause.regler(pause.duree || pause.choix[0][0], "Bascule et orchestrateur en pause.") } }
            }
        }
    }

    // ---- comptes Claude -------------------------------------------------------------------
    ComptesClaude { id: blocClaude; page: p }
    ComptesOpenai { id: openai; visible: p.superAdmin && !!r; superAdmin: p.superAdmin }
    ComptesRelais { id: relais; large: p.width - 96 }
    ComptesConnexions { id: connexions; superAdmin: p.superAdmin; visible: p.superAdmin && lu }
    ComptesEntretien { id: entretien; superAdmin: p.superAdmin; large: p.width - 96; accueil: p.st && p.st.home || pont.maison }
}
