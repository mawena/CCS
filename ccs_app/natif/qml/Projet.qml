import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Écran Projet : conversations, fichiers, feuille de route, Git (project.js), sur n'importe quelle machine.
ColumnLayout {
    id: p
    property string dossier: ""
    property string machine: ""
    property var marque: ({})
    property var liste: null
    property int combien: 60
    property int onglet: 0
    signal fermer()
    readonly property var ouvertes: pont.discussions.filter(c => c.machine === machine).map(c => c.sessionId)
    spacing: 0
    function lire() { if (!dossier) return; const d = dossier; Api.sur(machine, "projects.list", { cwd: d }, (r, e) => { if (e || d !== dossier) return; liste = (r.conversations || []).filter(c => c.cwd === d); marque = (r.marks || {})[d] || {} }) }
    function marquer(m) { Api.sur(machine, "projects.mark", Object.assign({ cwd: dossier }, m), (r, e) => { if (e) fen.dire(e, "error"); lire(); fen.relireListes() }) }
    onDossierChanged: { liste = null; combien = 60; onglet = 0; lire() }
    Connections { target: fen; function onRelireListes() { p.lire() } }
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 20; spacing: 8
        Bouton { petit: true; genre: "plat"; icone: "arrow-left"; bulle: "Retour aux sessions"; onClicked: p.fermer() }
        ColumnLayout {
            spacing: 2; Layout.fillWidth: true
            Texte { text: Api.base(p.dossier); font.family: Theme.titre; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Texte { text: (p.machine !== pont.machine ? pont.nomMachine(p.machine) + " · " : "") + Api.court(p.dossier); font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
        }
        Bouton { genre: "plat"; icone: "pin"; bulle: p.marque.pinned ? "Ne plus épingler" : "Épingler"; encre: p.marque.pinned ? Theme.encre : Theme.discret; onClicked: p.marquer({ pinned: !p.marque.pinned }) }
        Bouton { genre: "plat"; icone: "star"; bulle: p.marque.important ? "Retirer « Important »" : "Marquer important"; encre: p.marque.important ? Theme.attente : Theme.discret; onClicked: p.marquer({ important: !p.marque.important }) }
        Bouton { text: "Terminal"; icone: "terminal"; onClicked: pont.ouvrirTerminal(p.machine, p.dossier, "", "") }
        Bouton { genre: "primaire"; text: "Nouveau chat"; onClicked: fen.nouvelle(p.dossier, "", p.machine) }
    }
    Onglets { Layout.leftMargin: 20; Layout.bottomMargin: 12; noms: ["Conversations", "Fichiers", "Feuille de route", "Git"]; index: p.onglet; onChoisi: i => p.onglet = i }
    StackLayout {
        currentIndex: p.onglet; Layout.fillWidth: true; Layout.fillHeight: true
        ListView {
            clip: true; model: (p.liste || []).slice(0, p.combien); boundsBehavior: Flickable.StopAtBounds; leftMargin: 14; rightMargin: 14; spacing: 2; ScrollBar.vertical: Barre { }
            delegate: LigneConversation { required property var modelData; width: ListView.view.width - 28; c: modelData; machine: p.machine; avecProjet: false; ouverte: p.ouvertes.includes(modelData.session_id); onChange: { p.lire(); fen.relireListes() } }
            footer: Bouton { visible: !!p.liste && p.liste.length > p.combien; height: visible ? 32 : 0; petit: true; genre: "plat"; text: "Voir plus"; onClicked: p.combien += 60 }
            Texte { anchors.centerIn: parent; visible: !p.liste || p.liste.length === 0; text: p.liste ? "Aucune conversation ici." : "Lecture…"; color: Theme.discret; font.pixelSize: Theme.sm }
        }
        Explorateur { machine: p.machine; racine: p.onglet === 1 ? p.dossier : "" }
        VoletRoute { machine: p.machine; dossier: p.onglet === 2 ? p.dossier : "" }
        VoletGit { machine: p.machine; dossier: p.onglet === 3 ? p.dossier : "" }
    }
}
