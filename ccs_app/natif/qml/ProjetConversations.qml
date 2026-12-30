import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Écran Projet : conversations, fichiers, feuille de route, Git.
ColumnLayout {
    id: p
    property string dossier: ""
    property var marques: ({})
    property var liste: []
    property var route: null
    property var git: null
    property int onglet: 0
    signal fermer()
    signal change()
    readonly property var marque: marques[dossier] || {}
    spacing: 0
    function lire() {
        if (!dossier) return
        const d = dossier
        if (onglet === 0) Api.appel("projects.list", { cwd: d }, (r, e) => { if (!e && d === dossier) liste = (r.conversations || []).filter(c => c.cwd === d) })
        if (onglet === 2) Api.appel("roadmap.read", { cwd: d }, (r, e) => { if (d === dossier) route = e ? { erreur: e } : r })
        if (onglet === 3) Api.appel("git.status", { cwd: d }, (r, e) => { if (d === dossier) git = e ? { erreur: e } : r })
    }
    onDossierChanged: { liste = []; route = null; git = null; onglet = 0; lire() }
    onOngletChanged: lire()
    RowLayout {
        Layout.fillWidth: true; Layout.margins: 20; spacing: 8
        ColumnLayout {
            spacing: 2; Layout.fillWidth: true
            Texte { text: Api.base(p.dossier); font.family: Theme.titre; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Texte { text: Api.court(p.dossier); font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
        }
        Bouton { genre: "plat"; icone: "pin"; bulle: p.marque.pinned ? "Ne plus épingler" : "Épingler"; encre: p.marque.pinned ? Theme.encre : Theme.discret; onClicked: Api.appel("projects.mark", { cwd: p.dossier, pinned: !p.marque.pinned }, (r, e) => { if (e) fen.dire(e, "error"); p.change() }) }
        Bouton { genre: "plat"; icone: "star"; bulle: p.marque.important ? "Retirer « Important »" : "Marquer important"; encre: p.marque.important ? Theme.attente : Theme.discret; onClicked: Api.appel("projects.mark", { cwd: p.dossier, important: !p.marque.important }, (r, e) => { if (e) fen.dire(e, "error"); p.change() }) }
        Bouton { genre: "primaire"; text: "Nouveau chat"; onClicked: fen.nouvelle(p.dossier) }
        Bouton { genre: "plat"; icone: "x"; bulle: "Fermer"; onClicked: p.fermer() }
    }
    Onglets { Layout.leftMargin: 20; Layout.bottomMargin: 12; noms: ["Conversations", "Fichiers", "Feuille de route", "Git"]; index: p.onglet; onChoisi: i => p.onglet = i }
    StackLayout {
        currentIndex: p.onglet; Layout.fillWidth: true; Layout.fillHeight: true
        ListView {
            clip: true; model: p.liste; boundsBehavior: Flickable.StopAtBounds; leftMargin: 20; rightMargin: 20; ScrollBar.vertical: Barre { }
            delegate: Ligne { required property var modelData; width: ListView.view.width - 40; active: true; titre: (modelData.title || modelData.first_prompt || "Sans titre").replace(/\s+/g, " "); detail: Api.s(modelData.prompts || 0, "message") + (modelData.git_branch ? " · " + modelData.git_branch : ""); etat: Api.quand(modelData.updated_at); icone: "message"; onOuvrir: pont.ouvrir(modelData.cwd, modelData.session_id, modelData.title || "", "{}") }
            Texte { anchors.centerIn: parent; visible: p.liste.length === 0; text: "Aucune conversation ici."; color: Theme.discret; font.pixelSize: Theme.sm }
        }
        Explorateur { racine: p.onglet === 1 ? p.dossier : "" }
        Flickable {
            contentHeight: cr.implicitHeight + 40; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            ColumnLayout {
                id: cr
                x: 20; width: parent.width - 40; spacing: 12
                Vide { visible: !p.route || !!p.route.erreur || !p.route.path; text: !p.route ? "Lecture…" : p.route.erreur || "Pas de ROADMAP.md dans ce projet." }
                Repeater {
                    model: p.route && p.route.phases ? [...p.route.phases].reverse() : []
                    delegate: Carte {
                        id: ph
                        required property var modelData
                        titre: modelData.title
                        Repeater {
                            model: ph.modelData.tasks
                            delegate: RowLayout {
                                id: ta
                                required property var modelData
                                Layout.fillWidth: true; Layout.leftMargin: (modelData.depth || 0) * 20; Layout.topMargin: 6; spacing: 10
                                Icone { nom: ta.modelData.done ? "circle-check" : "circle"; taille: 16; couleur: ta.modelData.done ? Theme.succes : Theme.discret; Layout.alignment: Qt.AlignTop }
                                Texte { text: ta.modelData.text; wrapMode: Text.Wrap; font.pixelSize: 14; color: ta.modelData.done ? Theme.discret : Theme.encre; Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }
        }
        Flickable {
            contentHeight: cg.implicitHeight + 40; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            ColumnLayout {
                id: cg
                x: 20; width: parent.width - 40; spacing: 12
                Vide { visible: !p.git || !!p.git.erreur || !p.git.repo; text: !p.git ? "Lecture…" : p.git.erreur || "Ce dossier n'est pas un dépôt Git." }
                Carte {
                    visible: !!(p.git && p.git.repo); titre: p.git && p.git.branch ? p.git.branch.name || "Sans branche" : ""
                    Vide { text: !p.git || !p.git.branch ? "" : [p.git.branch.upstream || "pas de branche distante", p.git.branch.ahead ? p.git.branch.ahead + " à envoyer" : "", p.git.branch.behind ? p.git.branch.behind + " à récupérer" : "", p.git.files.length ? Api.s(p.git.files.length, "fichier") + " à valider" : "rien à valider"].filter(x => x).join(" · ") }
                    Repeater { model: p.git && p.git.files ? p.git.files : []; delegate: Ligne { required property var modelData; required property int index; titre: modelData.path || modelData.name || ""; icone: "file"; etat: modelData.status || modelData.mark || modelData.state || ""; dernier: index === p.git.files.length - 1 } }
                }
            }
        }
    }
}
