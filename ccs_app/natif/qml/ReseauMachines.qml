import QtQuick
import QtQuick.Layouts

// Sous-onglet Réseau (web/reseau.js et calcul.js) : bandeau, carte, appareils, travaux, lancement, ajout, secours.
ColumnLayout {
    id: m
    property var api: appels
    ReseauAppel { id: appels }
    spacing: 16
    signal voirBureau(string nom)
    property var st: null
    property string echec: ""
    property var machines: []
    property var travaux: []
    property string echecTravaux: ""
    property bool travauxLus: false
    property var reglages: null
    property string echecRelais: ""
    property string message: ""
    property bool configure: true
    property string maison: ""
    property var pings: ({})
    property var occupes: ({})
    property int menus: 0                       // listes ouvertes : pas de redessin sous le doigt
    property var fiches: []
    property string vu: ""
    readonly property bool peutAjouter: !!(reglages && reglages.relay && reglages.token_set && reglages.operator_set)
    ReseauFormat { id: f }

    function lireEtat() { appels.appel("network.status", {}, (r, e) => { if (e) { echec = e; return } echec = ""; st = r; ranger() }) }
    function lireCalcul() {
        appels.appel("machines.list", {}, (r, e) => {
            if (e) { machines = []; message = e || "Machines injoignables." }
            else { machines = r.machines || []; message = r.message || ""; configure = r.configured !== false }
            ranger()
        })
        appels.appel("machines.jobs", {}, (r, e) => { echecTravaux = e; travauxLus = true; if (!e) travaux = r.jobs || [] })
    }
    function lireRelais(suite) {
        appels.appel("machines.settings", {}, (r, e) => { echecRelais = e; if (!e) reglages = r; if (suite) suite() })
    }
    function lireMaison() {
        const repli = () => {
            const deduire = () => { const x = /^(\/home\/[^\/]+|\/root)(?=\/|$)/.exec(reglages ? reglages.path || "" : ""); if (!maison && x) maison = x[0] }
            if (reglages) deduire(); else lireRelais(deduire)
        }
        if (!pont.machine) appels.appel("files.roots", {}, (r, e) => { if (!e) maison = r.home || ""; if (!maison) repli() })
        else repli()
    }
    function ranger() {
        if (!st || menus > 0) return
        const tous = [...(st.self ? [{ d: st.self, moi: true }] : []), ...(st.peers || []).map(d => ({ d: d, moi: false }))]
        const connus = new Set(tous.map(x => x.d.name))
        for (const n of st.nodes || []) if (!connus.has(n.name)) tous.push({ d: { name: n.name, host: n.host, ips: n.ips, online: n.online, path: n.online ? "idle" : "offline" }, moi: false })
        const pris = new Set()
        const out = tous.map(x => { const c = f.machineDe(machines, x.d, x.moi); if (c) pris.add(c.id); return Object.assign({}, x.d, { moi: x.moi, machine: c }) })
        for (const c of machines) {
            if (pris.has(c.id) || c.local) continue
            out.push({ name: c.name || c.id, host: c.id, online: c.online, path: c.online ? "ricochet" : "offline", machine: c, sansMaille: true, moi: false })
        }
        const cle = JSON.stringify(out)
        if (cle !== vu) { vu = cle; fiches = out }
    }
    onMenusChanged: if (menus === 0) ranger()
    function tout() { lireEtat(); lireCalcul() }

    Component.onCompleted: { lireEtat(); lireCalcul(); lireRelais(lireMaison) }
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") m.tout() } function onSourceChange() { m.st = null; m.vu = ""; m.fiches = [] } }
    Timer { interval: 10000; running: true; repeat: true; onTriggered: m.lireEtat() }
    Timer { interval: 5000; running: true; repeat: true; onTriggered: m.lireCalcul() }

    ReseauNote { visible: pont.machine !== ""; text: "Réseau et calcul vus depuis le serveur CCS (pas depuis la machine pilotée)." }
    // ---- bandeau ------------------------------------------------------------------------
    Carte {
        pleine: true
        Vide { visible: !m.st && !m.echec; text: "Chargement…" }
        RowLayout {
            visible: !m.st && m.echec !== ""; Layout.fillWidth: true
            ReseauNote { text: m.echec || "Réseau injoignable."; color: Theme.erreur }
            Bouton { petit: true; text: "Réessayer"; onClicked: m.lireEtat() }
        }
        ColumnLayout {
            id: tete
            visible: !!m.st; Layout.fillWidth: true; spacing: 16
            readonly property var pairs: m.st ? m.st.peers || [] : []
            readonly property int total: pairs.length + (m.st && m.st.self ? 1 : 0)
            readonly property int enLigne: pairs.filter(d => d.online).length + (m.st && m.st.self ? 1 : 0)
            function compte(c) { return pairs.filter(d => d.path === c).length }
            RowLayout {
                Layout.fillWidth: true; spacing: 16
                Rectangle { implicitWidth: 48; implicitHeight: 48; radius: 12; color: Theme.surface2; Icone { anchors.centerIn: parent; nom: "globe"; taille: 30; couleur: Theme.encre } }
                ColumnLayout {
                    spacing: 2; Layout.fillWidth: true
                    Texte { text: "Réseau"; font.family: Theme.titre; font.pixelSize: Theme.xl; font.weight: Font.DemiBold; Layout.fillWidth: true }
                    Texte { text: m.st ? String(m.st.url || "").replace(/^https:\/\//, "") + " · *." + m.st.domain : ""; font.family: Theme.mono; font.pixelSize: 13; color: Theme.encre2; Layout.fillWidth: true }
                }
                ReseauEtat {
                    texte: !m.st ? "" : !m.st.installed ? "Pas encore dans le réseau" : m.st.state === "Running" ? "Connecté" : m.st.state || "Arrêté"
                    niveau: m.st && m.st.state === "Running" ? "ok" : "danger"
                }
            }
            GridLayout {
                Layout.fillWidth: true; columns: m.width < 640 ? 2 : 4; columnSpacing: 12; rowSpacing: 12; 
                Repeater {
                    model: [["network", tete.enLigne + "/" + tete.total, "en ligne"], ["house", tete.compte("lan"), "en local"], ["zap", tete.compte("direct"), "en direct"], ["relay", tete.compte("relay"), "par relais"]]
                    delegate: Rectangle {
                        id: s
                        required property var modelData
                        Layout.fillWidth: true; Layout.preferredWidth: 1; implicitHeight: 64; radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.trait
                        Rectangle { x: 12; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 32; radius: 6; color: Theme.surface; border.width: 1; border.color: Theme.trait; Icone { anchors.centerIn: parent; nom: s.modelData[0]; taille: 18 } }
                        Column {
                            x: 52; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 60
                            Texte { text: s.modelData[1]; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
                            Texte { text: s.modelData[2]; font.pixelSize: 12; color: Theme.encre2; width: parent.width }
                        }
                    }
                }
            }
            Rectangle {
                visible: !!(m.st && m.st.error); Layout.fillWidth: true; implicitHeight: err.implicitHeight + 16; radius: 8; color: Theme.teinte(Theme.erreur, 0.1); border.width: 1; border.color: Theme.teinte(Theme.erreur, 0.3)
                Texte { id: err; x: 12; y: 8; width: parent.width - 24; text: m.st && m.st.error || ""; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone }
            }
        }
    }
    Carte {
        visible: !!(m.st && (m.st.self || (m.st.peers || []).length))
        ReseauPlan { Layout.fillWidth: true; etat: m.st }
    }
    // ---- appareils ------------------------------------------------------------------------
    ColumnLayout {
        Layout.fillWidth: true; spacing: 12
        ReseauTitre { icone: "network"; text: "Appareils" }
        ReseauNote { visible: !!m.st && !m.fiches.length; text: "Aucun appareil pour l'instant : ajoute le premier ci-dessous." }
        GridLayout {
            id: grille
            readonly property int n: Math.max(1, Math.floor((m.width + 12) / 302))
            readonly property real large: (m.width - (n - 1) * 12) / n
            Layout.fillWidth: true; columns: n; columnSpacing: 12; rowSpacing: 12
            Repeater {
                model: m.fiches
                delegate: ReseauAppareil {
                    required property var modelData
                    d: modelData; page: m
                    Layout.preferredWidth: grille.large; Layout.maximumWidth: grille.large; Layout.fillHeight: true
                }
            }
        }
    }
    Carte {
        ReseauTitre { icone: "cpu"; text: "Travaux" }
        ReseauTravaux { page: m; Layout.fillWidth: true }
    }
    Carte {
        ReseauTitre { icone: "play"; text: "Lancer une commande" }
        ReseauLancer { page: m; Layout.fillWidth: true }
    }
    Carte {
        ReseauTitre { icone: "plus"; text: "Ajouter un appareil" }
        ReseauAjouter { page: m; Layout.fillWidth: true }
    }
    ReseauSecours { page: m }
}
