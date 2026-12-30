import QtQuick
import QtQuick.Layouts

// Accueil (accueil.js) : sessions, journée, messages et machines sur un seul écran.
Page {
    id: p
    property var reseau: null
    property var brief: null
    property var compte: null
    property string echec: ""
    property string echecBrief: ""
    readonly property var sess: reseau ? reseau.sessions : []
    readonly property var machines: reseau ? reseau.machines : []
    readonly property int attend: sess.filter(x => x.state === "waiting").length
    readonly property int travail: sess.filter(x => x.state === "working").length
    readonly property int enLigne: machines.filter(m => m.online).length
    readonly property var rang: ({ waiting: 0, working: 1, idle: 2, suspended: 3, stopped: 4 })
    readonly property var triees: sess.slice().sort((a, b) => (rang[a.state] !== undefined ? rang[a.state] : 9) - (rang[b.state] !== undefined ? rang[b.state] : 9) || (b.started || 0) - (a.started || 0))
    readonly property var montrees: triees.filter(x => x.state === "waiting" || x.state === "working").concat(triees.filter(x => x.state === "idle").slice(0, 5))
    readonly property int reste: sess.length - montrees.length
    readonly property var manque: brief ? brief.pas_relie || [] : []
    readonly property var jour: !brief ? [] : (brief.rendez_vous || []).map(x => ({ heure: x.journee_entiere ? "Journée" : String(x.debut).slice(11, 16), titre: x.titre, detail: x.lieu || "" }))
        .concat((brief.rappels || []).map(x => ({ heure: String(x.quand).slice(11, 16), titre: x.texte, detail: "Rappel" })))
        .sort((a, b) => a.heure === "Journée" ? -1 : b.heure === "Journée" ? 1 : a.heure.localeCompare(b.heure))
    readonly property var nuit: !brief ? [] : (brief.sessions_terminees || []).map(n => ({ titre: n, etat: "finie", niveau: "ok" }))
        .concat((brief.travaux || []).map(t => ({ titre: t.projet || "Travail planifié", etat: t.etat, niveau: t.etat === "fini" ? "ok" : "error" })))
    readonly property var mails: brief ? brief.messages_a_lire || [] : []
    readonly property int ecartes: brief ? Object.keys(brief.ecartes || {}).reduce((n, k) => n + brief.ecartes[k], 0) : 0
    readonly property bool deux: width - 96 >= 760

    titre: { const h = new Date().getHours(); return h >= 18 || h < 4 ? "Bonsoir" : "Bonjour" }
    dessus: { const j = new Date().toLocaleDateString(Qt.locale("fr_FR"), "dddd d MMMM"); return j.charAt(0).toUpperCase() + j.slice(1) }
    sous: {
        const x = []
        if (reseau) {
            x.push(attend ? Api.s(attend, "session") + (attend > 1 ? " attendent" : " attend") + " ta réponse" : "Aucune session ne t'attend")
            if (travail) x.push(travail + " au travail")
        }
        if (brief && brief.nombre_rendez_vous) x.push(brief.nombre_rendez_vous + " rendez-vous aujourd'hui")
        if (brief && brief.a_lire) x.push(Api.s(brief.a_lire, "message") + " à lire")
        return x.join(" · ") || " "
    }
    actions: [
        Bouton { text: p.width < 700 ? "" : "Actualiser"; bulle: p.width < 700 ? "Actualiser" : ""; icone: "refresh"; onClicked: { p.lire(); p.lireBrief(true) } },
        Bouton { genre: "primaire"; text: "Parler à Jarvis"; icone: "mic"; onClicked: fen.aller("jarvis") }
    ]

    function lire() {
        Api.appel("jarvis.state", {}, (r, e) => { if (e) { if (!reseau) echec = e; return } echec = ""; reseau = r })
        Api.appel("accounts.cards", {}, (r, e) => { if (!e) compte = (r.cards || []).find(x => x.active) || ({}) })
    }
    function lireBrief(frais) {
        Api.appel("jarvis.live", { chemin: "accueil", corps: { frais: frais === true } }, (r, e) => { if (e) { if (!brief) echecBrief = e; return } echecBrief = ""; brief = r })
    }
    function tout() { lire(); lireBrief(false) }
    function charge(m) {
        if (!m.online) return "hors ligne"
        if (m.reachable === false) return "en ligne, sessions illisibles"
        const x = []
        if (typeof m.load === "number" && m.cores) x.push("processeur " + Math.round(m.load / m.cores * 100) + " %")
        if (m.mem_total) x.push("mémoire " + Math.round(m.mem_used / m.mem_total * 100) + " %")
        return x.join(" · ") || "en ligne"
    }
    function expediteur(de) { const m = /^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/.exec(de || ""); return m ? m[1] || m[2] : de || "Inconnu" }
    function ouvrirSession(x) {
        // Une session de terminal tourne déjà ailleurs : la reprendre ici en ouvrirait une seconde.
        if (x.kind !== "chat" || !x.session_id) { fen.aller("sessions"); return }
        fen.ouvrirConversation({ session_id: x.session_id, cwd: x.cwd, title: x.title || x.name, machine: x.local_machine ? "" : x.machine })
    }
    Component.onCompleted: if (pont.etat === "pret") tout()
    onVisibleChanged: if (visible && pont.etat === "pret") tout()
    Connections { target: pont; function onEtatChange() { if (!pont) return; if (pont.etat === "pret") p.tout(); else if (pont.etat === "connexion") { p.reseau = null; p.brief = null; p.compte = null; p.echec = ""; p.echecBrief = "" } } }
    Timer { interval: 60000; repeat: true; running: p.visible && !!pont && pont.etat === "pret"; onTriggered: p.lire() }
    Timer { interval: 300000; repeat: true; running: p.visible && !!pont && pont.etat === "pret"; onTriggered: p.lireBrief(false) }

    component Jour: Rectangle {
        id: lj
        property string titre: ""
        property string detail: ""
        property string etat: ""
        property string niveau: ""
        property string heure: ""
        property bool active: false
        property bool premier: false
        signal ouvrir()
        Layout.fillWidth: true; implicitHeight: detail ? 56 : 44; color: active && sj.hovered ? Theme.doux : "transparent"; radius: 8
        Rectangle { visible: !lj.premier; width: parent.width; height: 1; color: Theme.trait }
        HoverHandler { id: sj; enabled: lj.active; cursorShape: Qt.PointingHandCursor }
        TapHandler { enabled: lj.active; onTapped: lj.ouvrir() }
        RowLayout {
            anchors.fill: parent; spacing: 12
            Texte { visible: lj.heure !== ""; text: lj.heure; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.preferredWidth: 56 }
            Rectangle { visible: lj.heure === ""; width: 8; height: 8; radius: 4; color: lj.niveau === "" ? Theme.traitFort : Theme.etat(lj.niveau) }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 1
                Texte { text: lj.titre; font.weight: Font.Medium; Layout.fillWidth: true }
                Texte { visible: lj.detail !== ""; text: lj.detail; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
            }
            Texte { visible: lj.etat !== ""; text: lj.etat; color: Theme.encre2; font.pixelSize: Theme.sm }
            Icone { visible: lj.active; nom: "chevron-right"; taille: 16 }
        }
    }

    GridLayout {
        Layout.fillWidth: true; columnSpacing: 12; rowSpacing: 12; columns: p.deux ? 4 : 2
        Tuile { libelle: "Sessions"; valeur: !p.reseau ? "…" : p.attend ? p.attend + " à répondre" : p.travail ? p.travail + " au travail" : "Au repos"; detail: p.reseau ? Api.s(p.sess.length, "ouverte") + (p.attend && p.travail ? " · " + p.travail + " au travail" : "") : ""; niveau: p.attend ? "warn" : p.travail ? "ok" : ""; onOuvrir: fen.aller("sessions") }
        Tuile {
            readonly property bool aRelier: !!p.brief && p.manque.indexOf("boîte mail") >= 0 && !p.brief.non_lus
            libelle: "Messages"; valeur: !p.brief ? "…" : aRelier ? "À relier" : p.brief.a_lire ? p.brief.a_lire + " à lire" : "Rien à lire"
            detail: !p.brief ? "" : aRelier ? "dans Jarvis" : (p.brief.non_lus || 0) + " non lu" + (p.brief.non_lus > 1 ? "s" : "")
            niveau: !p.brief || aRelier ? "" : p.brief.a_lire ? "warn" : "ok"
            onOuvrir: p.contentY = Math.max(0, Math.min(blocMessages.mapToItem(p.contentItem, 0, 0).y - 16, p.contentHeight - p.height))
        }
        Tuile { libelle: "Machines"; valeur: p.reseau ? p.enLigne + " en ligne" : "…"; detail: !p.reseau ? "" : p.enLigne < p.machines.length ? (p.machines.length - p.enLigne) + " hors ligne" : "toutes là"; niveau: p.enLigne ? "ok" : ""; onOuvrir: fen.aller("reseau") }
        Tuile {
            readonly property var jauges: p.compte && p.compte.main ? p.compte.main : []
            readonly property real haut: jauges.reduce((n, g) => Math.max(n, g.percent || 0), 0)
            libelle: "Compte Claude"; valeur: !p.compte ? "…" : p.compte.name || "Aucun compte"
            detail: !p.compte ? "" : jauges.map(g => g.label + " " + Math.round(g.percent) + " %").join(" · ") || "voir les comptes"
            niveau: !p.compte ? "" : haut >= 90 ? "error" : !p.compte.name || haut >= 70 ? "warn" : "ok"; onOuvrir: fen.aller("comptes")
        }
    }
    GridLayout {
        Layout.fillWidth: true; columns: p.deux ? 2 : 1; columnSpacing: 16; rowSpacing: 16
        ColumnLayout {
            id: gauche
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 16
            Carte {
                titre: "Sessions"; lien: "Toutes les sessions"; onSuivre: fen.aller("sessions")
                Vide { visible: p.montrees.length === 0; text: p.echec ? "Sessions indisponibles : " + p.echec : p.reseau ? "Aucune session ouverte." : "Lecture…" }
                Bouton { visible: p.echec !== "" && !p.reseau; petit: true; text: "Réessayer"; icone: "refresh"; onClicked: p.lire() }
                Repeater {
                    model: p.montrees
                    delegate: Jour {
                        required property var modelData
                        required property int index
                        premier: index === 0; active: true; titre: modelData.name; etat: modelData.state_label || ""
                        niveau: modelData.state === "waiting" ? "warn" : modelData.state === "working" ? "ok" : ""
                        detail: [modelData.name === modelData.project ? "" : modelData.project, modelData.machine_name, modelData.subagents_running ? Api.s(modelData.subagents_running, "sous-agent") : ""].filter(x => x).join(" · ")
                        onOuvrir: p.ouvrirSession(modelData)
                    }
                }
                Jour { visible: p.reste > 0; active: true; titre: Api.s(p.reste, "autre") + " en veille ou au repos"; onOuvrir: fen.aller("sessions") }
                Repeater { model: p.reseau ? p.reseau.errors || [] : []; delegate: Vide { required property var modelData; text: modelData.machine + " : " + modelData.message; color: Theme.erreur } }
            }
            Carte {
                id: blocMachines
                parent: p.deux ? gauche : droite
                titre: "Machines"; lien: "Réseau"; onSuivre: fen.aller("reseau")
                Vide { visible: p.machines.length === 0; text: p.echec ? "Machines indisponibles." : p.reseau ? "Aucune machine." : "Lecture…" }
                Repeater {
                    model: p.machines
                    delegate: Jour {
                        required property var modelData
                        required property int index
                        readonly property int n: (modelData.running || 0) + (modelData.waiting || 0)
                        premier: index === 0; titre: modelData.name || modelData.id; detail: p.charge(modelData); niveau: modelData.online ? "ok" : ""; etat: n ? Api.s(n, "session") : ""
                    }
                }
            }
        }
        ColumnLayout {
            id: droite
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 16
            Carte {
                titre: "Ta journée"
                Vide { visible: !p.brief; text: p.echecBrief || "Lecture…" }
                Bouton { visible: p.echecBrief !== "" && !p.brief; petit: true; text: "Réessayer"; icone: "refresh"; onClicked: p.lireBrief(true) }
                Repeater { model: p.jour; delegate: Jour { required property var modelData; required property int index; premier: index === 0; heure: modelData.heure; titre: modelData.titre; detail: modelData.detail } }
                Vide { visible: !!p.brief && p.jour.length === 0 && p.manque.indexOf("agenda") < 0; text: "Rien de prévu aujourd'hui." }
                Vide { visible: !!p.brief && p.jour.length === 0 && p.manque.indexOf("agenda") >= 0; text: "Agenda : à relier dans Jarvis, Comptes." }
                Texte { visible: p.nuit.length > 0; text: "Depuis hier soir"; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; color: Theme.discret; topPadding: 10 }
                Repeater { model: p.nuit; delegate: Jour { required property var modelData; required property int index; premier: index === 0; titre: modelData.titre; etat: modelData.etat || ""; niveau: modelData.niveau } }
                Repeater { model: p.brief ? p.brief.erreurs || [] : []; delegate: Vide { required property var modelData; text: modelData; color: Theme.erreur } }
            }
            Carte {
                id: blocMessages
                titre: "Messages à lire"
                Vide { visible: !p.brief; text: p.echecBrief ? "Messages indisponibles." : "Lecture…" }
                Repeater {
                    model: p.mails
                    delegate: Jour {
                        required property var modelData
                        required property int index
                        readonly property bool courriel: modelData.par === "courriel"
                        premier: index === 0
                        titre: courriel ? modelData.sujet || "Sans objet" : modelData.de || ""
                        detail: courriel ? [p.expediteur(modelData.de), modelData.boite].filter(x => x).join(" · ") : (modelData.messages && modelData.messages.length ? modelData.messages[modelData.messages.length - 1].texte : "")
                        etat: courriel ? "Courriel" : modelData.par || ""
                    }
                }
                Vide { visible: !!p.brief && p.mails.length === 0; text: p.manque.indexOf("boîte mail") >= 0 && !p.brief.non_lus ? "Boîte mail : à relier dans Jarvis, Comptes." : "Rien qui demande ton attention." }
                Vide { visible: p.ecartes > 0; text: Api.s(p.ecartes, "message") + " sans urgence " + (p.ecartes > 1 ? "écartés" : "écarté") + "." }
            }
        }
    }
}
