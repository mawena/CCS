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
    property var modeles: []           // modèles de chat, gardés par le serveur
    function resume(t) { return [Api.court(t.cwd), t.machine, t.account, t.options && t.options.model].filter(x => x).join(" · ") }
    function lancer(t) { Api.sur("", "templates.start", { id: t.id }, (r, e) => { if (e) { erreur.text = e; return } f.close(); pont.montrerChat(r.machine || "", r.chat_id); fen.dire(r.sent ? "« " + t.name + " » lancé, message envoyé." : "« " + t.name + " » lancé.") }) }
    // `suite(dossier)` : celui tapé, ou celui du chat Market
    function dossierChoisi(suite) {
        if (market.checked) { Api.sur(machine, "market.workspace", {}, (r, e) => { if (e) erreur.text = e; else suite(r.cwd) }); return }
        const d = chemin.text.trim(); if (!d) { erreur.text = "Choisis ou tape un dossier."; return }
        suite(d)
    }
    function choix() { return { model: modele.valeur, effort: autre ? "" : effort.valeur, rights: droits.valeur || form.default_rights, provider: autre ? service.name : "" } }
    function garder() { dossierChoisi(d => { gm.d = { cwd: d, machine: machine, account: compte.valeur && compte.valeur !== actif ? compte.valeur : "", options: choix() }; gn.clear(); gt.clear(); ge.text = ""; gm.open(); gn.forceActiveFocus() }) }
    readonly property var service: services.find(s => s.name === fournisseur.valeur) || null
    readonly property bool autre: service !== null && service.name !== "claude"
    function demander(dossier, premier, ou) {
        machine = ou; dossiers = []; profils = []; services = []; texte = premier; chemin.text = Api.court(dossier); erreur.text = ""; fournisseur.valeur = "claude"; modele.valeur = ""; effort.valeur = ""; market.checked = false; open()
        Api.sur("", "templates.list", {}, (r, e) => { modeles = e ? [] : r.templates || [] })
        Api.sur(machine, "chat.providers", {}, (r, e) => { if (e) { erreur.text = e; return } if (r.form) { form = r.form; droits.valeur = form.default_rights } services = r.providers || [] })
        Api.sur(machine, "projects.folders", {}, (r, e) => { if (!e) dossiers = (r.folders || []).map(x => x.path) })
        lireCompte(); if (!dossier) chemin.forceActiveFocus()
    }
    function lireCompte() {
        Api.sur(machine, "projects.account", { cwd: chemin.text.trim() || "~" }, (r, e) => { if (e) return; profils = r.profiles || []; actif = r.active || ""; compte.valeur = r.preferred || actif })
    }
    function ouvrir() {
        if (service && service.problem) { erreur.text = service.problem; return }
        dossierChoisi(d => ouvrirDans(d))
    }
    function ouvrirDans(d) {
        const o = Object.assign(choix(), { texte: texte })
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
    ColumnLayout {
        visible: f.modeles.length > 0; Layout.fillWidth: true; spacing: 6
        Libelle { text: "Depuis un modèle" }
        Repeater {
            model: f.modeles
            delegate: Rectangle {
                id: mo
                required property var modelData
                Layout.fillWidth: true; implicitHeight: 40; radius: 8; color: moh.hovered ? Theme.surface2 : Theme.doux
                HoverHandler { id: moh; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: f.lancer(mo.modelData) }
                Accessible.role: Accessible.Button; Accessible.name: modelData.name
                RowLayout { anchors { fill: parent; leftMargin: 12; rightMargin: 12 } spacing: 10; Texte { text: mo.modelData.name; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.maximumWidth: mo.width * 0.45 } Texte { text: f.resume(mo.modelData); font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true } }
            }
        }
    }
    RowLayout { Layout.fillWidth: true; spacing: 10; Interrupteur { id: market; Accessible.name: "Market" } Texte { text: "Market (Facebook, CoinAfrique, boutiques de Lomé)"; font.pixelSize: Theme.sm; Layout.fillWidth: true } }
    Libelle { visible: !market.checked; text: "Dossier" }
    Champ { visible: !market.checked; id: chemin; Layout.fillWidth: true; placeholderText: "~/Repo/projet"; onAccepted: f.ouvrir(); onEditingFinished: f.lireCompte() }
    ListView {
        visible: !market.checked; Layout.fillWidth: true; Layout.preferredHeight: Math.min(contentHeight, 190); clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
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
    Feuille {
        id: gm
        property var d: ({ cwd: "" })
        titre: "Enregistrer comme modèle"; large: 480
        function valider() {
            if (!gn.text.trim()) { ge.text = "Donne un nom au modèle."; gn.forceActiveFocus(); return }
            Api.sur("", "templates.save", { template: Object.assign({}, d, { name: gn.text.trim(), message: gt.text }) }, (r, e) => { if (e) { ge.text = e; return } gm.close(); fen.dire("Modèle « " + r.template.name + " » enregistré."); f.modeles = r.templates || f.modeles })
        }
        Texte { text: f.resume(gm.d); font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true }
        Libelle { text: "Nom" }
        Champ { id: gn; Layout.fillWidth: true; maximumLength: 80; placeholderText: "Point du matin"; onAccepted: gm.valider() }
        Libelle { text: "Message de départ" }
        ZoneTexte { id: gt; Layout.fillWidth: true; Layout.preferredHeight: 110; placeholderText: "Facultatif : envoyé à Claude dès l'ouverture" }
        Texte { id: ge; visible: text !== ""; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: gm.close() }, Bouton { genre: "primaire"; text: "Enregistrer"; onClicked: gm.valider() } ]
    }
    boutons: [ Bouton { genre: "plat"; text: "Enregistrer comme modèle"; onClicked: f.garder() }, Bouton { genre: "plat"; text: "Annuler"; onClicked: f.close() }, Bouton { text: "Terminal"; icone: "terminal"; onClicked: { f.close(); pont.ouvrirTerminal(f.machine, chemin.text.trim() || "~", "", "") } }, Bouton { genre: "primaire"; text: "Ouvrir un chat"; onClicked: f.ouvrir() } ]
}
