import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Sessions Claude en direct : état, sous-agents, demandes en attente, et boutons.
ColumnLayout {
    id: p
    property var vue: ({ sessions: [] })
    property string dernier: ""
    property string info: ""
    property var lus: ({})
    property bool lit: false
    readonly property var ordre: ({ waiting: 0, working: 1 })
    readonly property var liste: [...(vue.sessions || [])].sort((a, b) => (ordre[a.etat] ?? 2) - (ordre[b.etat] ?? 2))
    spacing: 8
    function lire() {
        if (lit) return
        lit = true
        jarvis.demander("sessions", '{"v":-1}', (r, e) => { lit = false; if (e) { vue = Object.assign({}, vue, { panne: e }); dernier = ""; return } if (r !== dernier) { dernier = r; vue = JSON.parse(r) } })
    }
    function piloter(s, action, plus, suite) {
        info = ""
        jarvis.demander("piloter", JSON.stringify(Object.assign({ action: action, session: s.id, machine: s.machine }, plus || {})), (r, e) => { if (e) { info = s.nom + " : " + e; return } if (suite) suite(JSON.parse(r)); lire() })
    }
    function ouvrir(s, titre, texte) { const l = Object.assign({}, lus); if (texte) l[s.id] = { titre: titre, texte: texte }; else delete l[s.id]; lus = l }
    Timer { interval: 3000; repeat: true; triggeredOnStart: true; running: p.visible && fen.active; onTriggered: p.lire() }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Texte { text: "Sessions"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold }
        Texte { text: p.vue.panne ? "hors ligne" : p.vue.direct ? "en direct" : "relu souvent"; font.pixelSize: 12; color: p.vue.panne ? Theme.erreur : Theme.discret; Layout.fillWidth: true }
        Texte { text: "Annoncer"; font.pixelSize: 13; color: Theme.encre2 }
        Bouton { readonly property var modes: ({ rien: "rien", attentes: "les questions", tout: "tout" }); petit: true; text: modes[p.vue.mode] || "les questions"; onClicked: fen.menu(Object.keys(modes).map(m => ({ label: "Annoncer " + modes[m], run: () => jarvis.demander("piloter", JSON.stringify({ action: "mode", mode: m }), (r, e) => { if (e) p.info = e; p.lire() }) })), this) }
    }
    Texte { visible: p.info !== ""; text: p.info; font.pixelSize: 13; color: Theme.encre2; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
    Vide { visible: !p.liste.length; text: p.vue.panne || (p.dernier ? "Aucune session ouverte." : "Connexion à CCS…") }
    Repeater {
        model: p.liste.length
        delegate: Rectangle {
            id: s
            required property int index
            readonly property var d: p.liste[index] || ({ attend: [], agents: [] })
            readonly property var lu: p.lus[d.id]
            Layout.fillWidth: true; implicitHeight: sc.implicitHeight + 24; radius: 12; color: Theme.surface; border.width: 1; border.color: d.etat === "waiting" ? Theme.attente : Theme.trait
            ColumnLayout {
                id: sc
                x: 14; y: 12; width: parent.width - 28; spacing: 8
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Rectangle { implicitWidth: 8; implicitHeight: 8; radius: 4; color: s.d.etat === "waiting" ? Theme.attente : s.d.etat === "working" ? Theme.succes : Theme.discret }
                    ColumnLayout { spacing: 1; Layout.fillWidth: true; Texte { text: s.d.nom || ""; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true } Texte { text: [s.d.projet !== s.d.nom && s.d.projet, s.d.machine_nom && s.d.machine, s.d.etat_dit].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } }
                }
                ColumnLayout {
                    visible: s.d.etat === "working" && s.d.avancement != null; spacing: 4; Layout.fillWidth: true
                    Rectangle { Layout.fillWidth: true; implicitHeight: 4; radius: 2; color: Theme.surface2; Rectangle { width: parent.width * Math.min(100, s.d.avancement || 0) / 100; height: 4; radius: 2; color: Theme.encre } }
                    Texte { text: (s.d.avancement || 0) + " % " + (s.d.tache || ""); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
                }
                Repeater { model: s.d.attend; delegate: JarvisDemande { required property var modelData; d: modelData; Layout.fillWidth: true; onRepondu: plus => p.piloter(s.d, "repondre", Object.assign({ request_id: modelData.request_id }, plus)) } }
                Repeater {
                    model: s.d.agents
                    delegate: RowLayout {
                        id: a
                        required property var modelData
                        Layout.fillWidth: true; Layout.leftMargin: 12; spacing: 6
                        ColumnLayout { spacing: 0; Layout.fillWidth: true; Texte { text: a.modelData.nom; font.pixelSize: 13; font.weight: Font.Medium; Layout.fillWidth: true } Texte { text: a.modelData.derniere || Api.s(a.modelData.etapes || 0, "étape"); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } }
                        Bouton { petit: true; genre: "plat"; text: "Voir"; onClicked: p.piloter(s.d, "agent", { tool_id: a.modelData.tool_id }, r => p.ouvrir(s.d, a.modelData.nom, r.journal.join("\n") || "Rien encore.")) }
                        JarvisDoux { genre: "plat"; mot: "Arrêter"; onFaire: p.piloter(s.d, "arreter_agent", { tool_id: a.modelData.tool_id }) }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    Bouton { petit: true; text: s.lu ? "Fermer" : "Lire"; onClicked: s.lu ? p.ouvrir(s.d) : p.piloter(s.d, "lire", {}, r => p.ouvrir(s.d, "Dernière réponse", r.texte || "Pas encore de réponse.")) }
                    Bouton { visible: !!s.d.pilotable && s.d.etat === "working"; petit: true; text: "Interrompre"; onClicked: p.piloter(s.d, "interrompre") }
                    JarvisDoux { mot: "Arrêter"; onFaire: p.piloter(s.d, "arreter") }
                }
                ColumnLayout {
                    visible: !!s.lu; Layout.fillWidth: true; spacing: 8
                    Texte { text: s.lu ? s.lu.titre : ""; font.pixelSize: 12; color: Theme.discret }
                    ScrollView { Layout.fillWidth: true; Layout.preferredHeight: Math.min(260, lt.implicitHeight); contentWidth: availableWidth; Texte { id: lt; width: parent.width; text: s.lu ? s.lu.texte : ""; textFormat: Text.PlainText; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: 14 } }
                    RowLayout {
                        visible: !!s.d.pilotable; Layout.fillWidth: true
                        function partir() { const t = ec.text.trim(); if (t) p.piloter(s.d, "ecrire", { text: t }, () => { ec.clear(); p.ouvrir(s.d); p.info = "Envoyé à " + s.d.nom + "." }) }
                        id: ecrire
                        Champ { id: ec; Layout.fillWidth: true; placeholderText: "Écrire à Claude"; onAccepted: ecrire.partir() }
                        Bouton { icone: "send"; bulle: "Envoyer"; onClicked: ecrire.partir() }
                    }
                }
            }
        }
    }
}
