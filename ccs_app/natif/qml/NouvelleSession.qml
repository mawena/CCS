import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// « Nouvelle session » : dossier, compte, fournisseur, modèle, effort, droits (listes données par le pont).
Feuille {
    id: f
    titre: "Nouvelle session"; large: 620
    property string texte: ""
    property string machine: ""
    property var form: ({ models: [["", "Par défaut"]], efforts: [["", "Par défaut"]], rights: [], default_rights: "manual", dangerous: [] })
    property var services: []
    property var dossiers: []
    property var profils: []
    property string actif: ""
    readonly property var service: services.find(s => s.name === fournisseur.valeur) || null
    readonly property bool autre: service !== null && service.name !== "claude"
    function demander(dossier, premier, ou) {
        machine = ou; dossiers = []; profils = []; services = []; texte = premier; chemin.text = Api.court(dossier); erreur.text = ""; fournisseur.valeur = "claude"; modele.valeur = ""; effort.valeur = ""; open()
        Api.sur(machine, "chat.providers", {}, (r, e) => { if (e) { erreur.text = e; return } if (r.form) { form = r.form; droits.valeur = form.default_rights } services = r.providers || [] })
        Api.sur(machine, "projects.folders", {}, (r, e) => { if (!e) dossiers = (r.folders || []).map(x => x.path) })
        lireCompte(); if (!dossier) chemin.forceActiveFocus()
    }
    function lireCompte() {
        Api.sur(machine, "projects.account", { cwd: chemin.text.trim() || "~" }, (r, e) => { if (e) return; profils = r.profiles || []; actif = r.active || ""; compte.valeur = r.preferred || actif })
    }
    function ouvrir() {
        const d = chemin.text.trim(); if (!d) { erreur.text = "Choisis ou tape un dossier."; return }
        if (service && service.problem) { erreur.text = service.problem; return }
        const o = { model: modele.valeur, effort: autre ? "" : effort.valeur, rights: droits.valeur || form.default_rights, provider: autre ? service.name : "", texte: texte }
        const go = () => { f.close(); pont.ouvrirSur(machine, d, "", "", JSON.stringify(o)) }
        if (profils.length > 1 && compte.valeur && compte.valeur !== actif) Api.sur(machine, "accounts.switch", { name: compte.valeur }, (r, e) => { if (e || !r.ok) erreur.text = e || "La bascule de compte a échoué : rien n'est ouvert."; else go() })
        else go()
    }
    component Libelle: Texte { font.pixelSize: Theme.sm; font.weight: Font.Medium; color: Theme.encre2 }
    RowLayout {
        visible: machinesPossibles.length > 1; Layout.fillWidth: true; spacing: 12
        readonly property var machinesPossibles: JSON.parse(pont.machines).filter(m => m.pilotee || m.server || m.joignable)
        Libelle { text: "Machine" }
        Choix { Layout.fillWidth: true; elements: parent.machinesPossibles.map(m => [m.id, m.name]); valeur: f.machine; onChoisi: v => f.demander("", f.texte, v) }
    }
    Libelle { text: "Dossier" }
    Champ { id: chemin; Layout.fillWidth: true; placeholderText: "~/Repo/projet"; onAccepted: f.ouvrir(); onEditingFinished: f.lireCompte() }
    ListView {
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(contentHeight, 190); clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
        model: { const q = chemin.text.trim().toLowerCase(); return f.dossiers.filter(d => !q || Api.court(d).toLowerCase().includes(q)).slice(0, 40) }
        delegate: Item {
            id: dd
            required property string modelData
            width: ListView.view.width; height: 38
            Rectangle { anchors.fill: parent; radius: 6; color: hs.hovered ? Theme.surface2 : "transparent" }
            Icone { x: 10; nom: "folder"; taille: 16; anchors.verticalCenter: parent.verticalCenter }
            Texte { x: 36; width: parent.width - 46; anchors.verticalCenter: parent.verticalCenter; text: Api.court(dd.modelData); font.pixelSize: Theme.sm }
            HoverHandler { id: hs; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { chemin.text = Api.court(dd.modelData); f.lireCompte() } }
        }
    }
    GridLayout {
        Layout.fillWidth: true; columns: 2; columnSpacing: 12; rowSpacing: 12
        ColumnLayout { visible: f.profils.length > 1; Layout.columnSpan: 2; spacing: 6; Libelle { text: "Compte Claude" } Choix { id: compte; Layout.fillWidth: true; elements: f.profils.map(p => [p.name, p.name + " — " + p.email + (p.active ? " (actif)" : "")]) } }
        ColumnLayout { spacing: 6; Layout.preferredWidth: 1; Layout.fillWidth: true; Libelle { text: "Fournisseur" } Choix { id: fournisseur; Layout.fillWidth: true; valeur: "claude"; elements: f.services.length ? f.services.map(s => [s.name, s.label]) : [["claude", "Claude"]]; onChoisi: modele.valeur = "" } }
        ColumnLayout { spacing: 6; Layout.preferredWidth: 1; Layout.fillWidth: true; Libelle { text: "Modèle" } Choix { id: modele; Layout.fillWidth: true; elements: f.autre ? (f.service.models.length ? f.service.models : [["", "Par défaut"]]) : f.form.models } }
        ColumnLayout { visible: !f.autre; spacing: 6; Layout.preferredWidth: 1; Layout.fillWidth: true; Libelle { text: "Effort" } Choix { id: effort; Layout.fillWidth: true; elements: f.form.efforts } }
        ColumnLayout { spacing: 6; Layout.preferredWidth: 1; Layout.fillWidth: true; Libelle { text: "Droits" } Choix { id: droits; Layout.fillWidth: true; elements: f.form.rights } }
    }
    Texte { visible: f.form.dangerous.includes(droits.valeur); text: "Claude pourra tout faire sans rien demander."; color: Theme.attente; font.pixelSize: Theme.sm; Layout.fillWidth: true }
    Texte { visible: f.profils.length > 1 && compte.valeur !== f.actif; text: "La bascule s'applique à toutes les sessions ouvertes."; color: Theme.attente; font.pixelSize: Theme.sm; Layout.fillWidth: true }
    Texte { id: erreur; visible: text !== ""; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; Layout.fillWidth: true }
    boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: f.close() }, Bouton { text: "Terminal"; icone: "terminal"; onClicked: { f.close(); pont.ouvrirTerminal(f.machine, chemin.text.trim() || "~", "", "") } }, Bouton { genre: "primaire"; text: "Ouvrir un chat"; onClicked: f.ouvrir() } ]
}
