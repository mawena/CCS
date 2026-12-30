import QtQuick
import QtQuick.Layouts

// Choix de la machine pilotée : ce PC, un serveur CCS, ou une machine jointe par ce serveur.
Feuille {
    id: f
    titre: "Machine pilotée"
    property var liste: []
    property var autres: []
    property bool ajout: false
    function montrer() {
        ajout = false; liste = JSON.parse(pont.sources()); autres = []; open()
        if (pont.source !== "local" && !pont.machine) Api.appel("machines.list", {}, (r, e) => { if (!e) autres = (r.machines || []).filter(m => !m.local && m.tunnel !== false) })
    }
    function prendre(s, m, n) { close(); pont.choisir(s, m || "", n || "") }
    ColumnLayout {
        visible: !f.ajout; Layout.fillWidth: true; spacing: 0
        Repeater {
            model: f.liste
            delegate: Ligne {
                required property var modelData
                active: true; titre: modelData.name; icone: modelData.local ? "monitor" : "cloud"
                etat: pont.source === modelData.id && !pont.machine ? "affichée" : ""; onOuvrir: f.prendre(modelData.id)
            }
        }
        Texte { visible: f.autres.length > 0; text: "PAR CE SERVEUR"; topPadding: 16; bottomPadding: 6; font.pixelSize: Theme.xs; font.weight: Font.DemiBold; color: Theme.encre2 }
        Repeater {
            model: f.autres
            delegate: Ligne {
                required property var modelData
                active: modelData.online; titre: modelData.name; icone: "laptop"; detail: modelData.online ? "en ligne" : "hors ligne"
                onOuvrir: f.prendre(pont.source, modelData.id, modelData.name)
            }
        }
        Bouton { Layout.topMargin: 16; text: "Ajouter un serveur CCS"; icone: "plus"; onClicked: f.ajout = true }
    }
    ColumnLayout {
        visible: f.ajout; Layout.fillWidth: true; spacing: 10
        Champ { id: url; Layout.fillWidth: true; placeholderText: "Adresse, par exemple https://ccs.exemple.fr" }
        Champ { id: nom; Layout.fillWidth: true; placeholderText: "Identifiant" }
        Champ { id: mdp; Layout.fillWidth: true; placeholderText: "Mot de passe"; echoMode: TextInput.Password }
        Champ { id: code; Layout.fillWidth: true; placeholderText: "Code à 6 chiffres"; inputMethodHints: Qt.ImhDigitsOnly; maximumLength: 6 }
        Texte { id: err; visible: text !== ""; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Bouton {
            id: aller; genre: "primaire"; text: enabled ? "Ajouter" : "Connexion…"
            onClicked: { enabled = false; err.text = ""; pont.ajouterServeur(url.text, nom.text, mdp.text, code.text, brut => {
                const r = JSON.parse(brut); aller.enabled = true; mdp.clear(); code.clear()
                if (r.ok) { f.ajout = false; f.liste = JSON.parse(pont.sources()) } else err.text = r.erreur || r.message || "Connexion refusée." }) }
        }
    }
}
