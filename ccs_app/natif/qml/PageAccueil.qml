import QtQuick
import QtQuick.Layouts

Page {
    id: p
    property var reseau: null
    property var brief: null
    property var quota: null
    property string echec: ""
    readonly property var sess: reseau ? reseau.sessions : []
    readonly property int attend: sess.filter(x => x.state === "waiting").length
    readonly property int travail: sess.filter(x => x.state === "working").length
    readonly property var enLigne: reseau ? reseau.machines.filter(m => m.online) : []
    readonly property var rang: ({ waiting: 0, working: 1, idle: 2, suspended: 3, stopped: 4 })
    readonly property var montrees: [...sess].sort((a, b) => (rang[a.state] ?? 9) - (rang[b.state] ?? 9) || (b.started || 0) - (a.started || 0)).filter(x => x.state !== "suspended" && x.state !== "stopped").slice(0, 8)
    titre: { const h = new Date().getHours(); return h >= 18 || h < 4 ? "Bonsoir" : "Bonjour" }
    dessus: { const j = new Date().toLocaleDateString(Qt.locale("fr_FR"), "dddd d MMMM"); return j.charAt(0).toUpperCase() + j.slice(1) }
    sous: {
        if (!reseau) return " "
        const x = [attend ? Api.s(attend, "session") + (attend > 1 ? " attendent" : " attend") + " ta réponse" : "Aucune session ne t'attend"]
        if (travail) x.push(travail + " au travail")
        return x.join(" · ")
    }
    actions: [ Bouton { text: "Actualiser"; icone: "refresh"; onClicked: p.lire() }, Bouton { genre: "primaire"; text: "Nouvelle session"; icone: "plus"; onClicked: fen.nouvelle() } ]
    function lire() {
        Api.appel("jarvis.state", {}, (r, e) => { echec = e; if (!e) reseau = r })
        Api.appel("quota.brief", {}, (r, e) => { if (!e) quota = r })
    }
    function charge(m) {
        if (!m.online) return "hors ligne"
        if (m.reachable === false) return "en ligne, sessions illisibles"
        const x = []; if (m.cores && m.load !== null) x.push("processeur " + Math.round(m.load / m.cores * 100) + " %"); if (m.mem_total) x.push("mémoire " + Math.round(m.mem_used / m.mem_total * 100) + " %")
        return x.join(" · ") || "en ligne"
    }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") { p.reseau = null; p.echec = "" } } }
    Timer { interval: 60000; repeat: true; running: p.visible && pont.etat === "pret"; onTriggered: p.lire() }

    RowLayout {
        Layout.fillWidth: true; spacing: 12
        Tuile { libelle: "Sessions"; valeur: !p.reseau ? "…" : p.attend ? p.attend + " à répondre" : p.travail ? p.travail + " au travail" : "Au repos"; detail: p.reseau ? Api.s(p.sess.length, "ouverte") + (p.attend && p.travail ? " · " + p.travail + " au travail" : "") : ""; niveau: p.attend ? "warn" : p.travail ? "ok" : ""; onOuvrir: fen.aller("sessions") }
        Tuile { libelle: "Machines"; valeur: p.reseau ? p.enLigne.length + " en ligne" : "…"; detail: p.reseau ? (p.reseau.machines.length - p.enLigne.length) + " hors ligne" : ""; niveau: p.enLigne.length ? "ok" : ""; onOuvrir: fen.aller("reseau") }
        Tuile { libelle: "Compte Claude"; valeur: p.quota ? p.quota.account || "Aucun" : "…"; detail: p.quota ? [p.quota.session ? "Session " + Math.round(p.quota.session.percent) + " %" : "", p.quota.week ? "Semaine " + Math.round(p.quota.week.percent) + " %" : ""].filter(x => x).join(" · ") : ""; niveau: p.quota ? "ok" : ""; onOuvrir: fen.aller("comptes") }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 16
        Carte {
            titre: "Sessions"; lien: "Toutes les sessions"; onSuivre: fen.aller("sessions"); Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            Vide { visible: p.montrees.length === 0; text: p.echec ? "Sessions indisponibles : " + p.echec : p.reseau ? "Rien en cours." : "Lecture…" }
            Repeater {
                model: p.montrees
                delegate: Ligne {
                    required property var modelData
                    required property int index
                    active: true; titre: modelData.name; niveau: ({ waiting: "warn", working: "ok" })[modelData.state] || ""; etat: modelData.state_label
                    dernier: index === p.montrees.length - 1
                    detail: [modelData.name === modelData.project ? "" : modelData.project, modelData.machine_name].filter(x => x).join(" · ")
                    onOuvrir: modelData.kind === "chat" && modelData.session_id && modelData.local_machine ? fen.ouvrirConversation(modelData) : fen.aller("sessions")
                }
            }
        }
        Carte {
            titre: "Machines"; lien: "Réseau"; onSuivre: fen.aller("reseau"); Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
            Repeater {
                model: p.reseau ? p.reseau.machines : []
                delegate: Ligne { required property var modelData; required property int index; titre: modelData.name; niveau: modelData.online ? "ok" : ""; detail: p.charge(modelData); dernier: index === p.reseau.machines.length - 1 }
            }
        }
    }
}
