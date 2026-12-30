import QtQuick
import QtQuick.Layouts

// Machine pilotée, « Voir en tant que » (super-administrateur), serveurs CCS enregistrés.
Feuille {
    id: f
    property var sources: []
    property bool ajout: false
    property string echec: ""
    property bool attente: false
    titre: ajout ? "Ajouter un serveur CCS" : "Changer de machine"; large: 560
    function montrer() { ajout = false; echec = ""; sources = JSON.parse(pont.sources()); pont.lireMachines(); open() }
    function detail(m) { if (m.server) return "le serveur, toujours là"; if (!m.online) return "hors ligne"; const x = ["en ligne"]; if (m.shared_by) x.push("partagée par " + m.shared_by); if (m.cores) x.push("charge " + Number(m.load || 0).toFixed(1) + " sur " + m.cores + " cœurs"); if (m.joignable === false) x.push("SSH non activé"); return x.join(" · ") }
    component Partie: Texte { font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.6; color: Theme.discret; Layout.topMargin: 6 }
    component Rang: Rectangle {
        id: r
        property string icone: "monitor"
        property string nom: ""
        property string sous: ""
        property bool actif: false
        property bool permis: true
        signal choisi()
        Layout.fillWidth: true; implicitHeight: 54; radius: 10; opacity: permis ? 1 : 0.5; color: actif ? Theme.surface2 : rh.hovered && permis ? Theme.doux : "transparent"
        HoverHandler { id: rh; cursorShape: r.permis ? Qt.PointingHandCursor : Qt.ArrowCursor }
        TapHandler { onTapped: if (r.permis && !r.actif) { f.close(); r.choisi() } }
        Icone { nom: r.icone; x: 14; taille: 20; anchors.verticalCenter: parent.verticalCenter; couleur: Theme.encre }
        Texte { x: 48; y: 8; width: parent.width - 90; text: r.nom; font.weight: Font.DemiBold; font.pixelSize: 14 }
        Texte { x: 48; y: 28; width: parent.width - 90; text: r.sous; font.pixelSize: 12; color: Theme.discret }
        Icone { visible: r.actif; nom: "check"; taille: 18; anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter } }
    }
    ColumnLayout {
        visible: !f.ajout; Layout.fillWidth: true; spacing: 2
        Partie { visible: utilisateurs.count > 0; text: "VOIR EN TANT QUE" }
        Repeater { id: utilisateurs; model: fen.admin.admin ? fen.admin.users : []; delegate: Rang { required property string modelData; readonly property bool moi: modelData === fen.admin.user; icone: "user"; nom: modelData; sous: moi ? "ton compte" : "voir ses sessions et ses machines"; actif: moi ? pont.enTantQue === "" : pont.enTantQue === modelData; onChoisi: { pont.voirComme(moi ? "" : modelData); fen.dire(moi ? "Retour à ton compte." : "Tu regardes les sessions de " + modelData + ".") } } }
        Partie { text: "MACHINE PILOTÉE" }
        Repeater { model: JSON.parse(pont.machines); delegate: Rang { required property var modelData; icone: modelData.server ? "cloud" : "monitor"; nom: modelData.name; sous: f.detail(modelData); actif: modelData.pilotee; permis: modelData.server || modelData.pilotee || !!modelData.joignable; onChoisi: pont.choisir(pont.source, modelData.id, modelData.id ? modelData.name : "") } }
        Partie { text: "CONNEXION" }
        Repeater { model: f.sources; delegate: Rang { required property var modelData; icone: modelData.local ? "laptop" : "cloud"; nom: modelData.name; sous: modelData.local ? "seulement les sessions de ce PC, sans serveur" : modelData.id; actif: pont.source === modelData.id; onChoisi: pont.choisir(modelData.id, "", "") } }
        Bouton { Layout.topMargin: 10; text: "Ajouter un serveur CCS"; icone: "plus"; onClicked: f.ajout = true }
    }
    ColumnLayout {
        visible: f.ajout; Layout.fillWidth: true; spacing: 10
        Champ { id: adresse; Layout.fillWidth: true; placeholderText: "Adresse : https://ccs.exemple.fr" }
        Champ { id: nom; Layout.fillWidth: true; placeholderText: "Identifiant" }
        Champ { id: mdp; Layout.fillWidth: true; placeholderText: "Mot de passe"; echoMode: TextInput.Password }
        Champ { id: code; Layout.fillWidth: true; placeholderText: "Code à six chiffres"; onAccepted: f.valider() }
        Texte { visible: f.echec !== ""; text: f.echec; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        RowLayout { spacing: 8; Bouton { genre: "plat"; text: "Retour"; onClicked: f.ajout = false } Bouton { genre: "primaire"; text: f.attente ? "Connexion…" : "Ajouter"; enabled: !f.attente; onClicked: f.valider() } }
    }
    function valider() {
        attente = true; echec = ""; const m = mdp.text; mdp.clear()
        pont.ajouterServeur(adresse.text.trim(), nom.text.trim(), m, code.text.trim(), r => { attente = false; r = JSON.parse(r); if (!r.ok) { echec = r.erreur || r.message || "Connexion refusée."; return } code.clear(); const s = JSON.parse(pont.sources()); close(); pont.choisir(s[s.length - 1].id, "", "") })
    }
}
