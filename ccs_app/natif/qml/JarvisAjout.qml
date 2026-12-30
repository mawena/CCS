import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Formulaire d'un compte à relier. Les secrets sont vidés dès l'envoi et ne reviennent jamais.
ColumnLayout {
    id: a
    property string titre: ""
    property string info: ""
    property string lien: ""
    property string type: ""
    property string bouton: "Ajouter"
    property var champs: []            // [nom, libellé, exemple, secret, obligatoire]
    property bool occupe: false
    signal relie(string reponse)
    spacing: 8; Layout.fillWidth: true; Layout.topMargin: 12
    function partir() {
        const d = { type: type }
        for (let i = 0; i < champs.length; i++) { const v = rep.itemAt(i).valeur().trim(); if (!v && champs[i][4]) { etat.text = champs[i][1] + " : à remplir."; return } if (v) d[champs[i][0]] = v }
        for (let i = 0; i < champs.length; i++) if (champs[i][3]) rep.itemAt(i).vider()
        occupe = true; etat.text = "Essai de connexion…"
        jarvis.demander("comptes/ajouter", JSON.stringify(d), (r, e) => { occupe = false; etat.text = e || "Relié."; if (!e) { for (let i = 0; i < champs.length; i++) rep.itemAt(i).vider(); relie(r) } })
    }
    Texte { text: a.titre; font.pixelSize: 15; font.weight: Font.DemiBold }
    Texte { text: a.info; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
    Repeater {
        id: rep
        model: a.champs
        delegate: ColumnLayout {
            id: c
            required property var modelData
            function valeur() { return ch.text }
            function vider() { ch.clear() }
            Layout.fillWidth: true; spacing: 4
            Texte { text: c.modelData[1]; font.pixelSize: 13; color: Theme.encre2 }
            Champ { id: ch; Layout.fillWidth: true; placeholderText: c.modelData[2] || ""; echoMode: c.modelData[3] ? TextInput.Password : TextInput.Normal; inputMethodHints: c.modelData[3] ? Qt.ImhSensitiveData | Qt.ImhNoPredictiveText : Qt.ImhNone; onAccepted: a.partir(); Accessible.name: c.modelData[1] }
        }
    }
    RowLayout { Layout.fillWidth: true; spacing: 8; Bouton { petit: true; genre: "primaire"; text: a.bouton; enabled: !a.occupe; onClicked: a.partir() } Bouton { visible: a.lien !== ""; petit: true; genre: "plat"; icone: "external-link"; text: "Créer un mot de passe"; onClicked: pont.lien(a.lien) } Texte { id: etat; font.pixelSize: 13; color: Theme.encre2; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } }
}
