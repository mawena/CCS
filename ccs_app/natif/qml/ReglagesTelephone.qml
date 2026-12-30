import QtQuick
import QtQuick.Layouts

// Téléphone (ntfy) : interrupteur, serveur, canal secret, QR code, événements, essai d'envoi.
ReglagesGroupe {
    id: c
    property var reglages: null
    property var qr: null
    property string resultat: ""
    signal relire()
    titre: "Téléphone (notifications ntfy)"
    aide: "Reçois sur ton téléphone « attend ta réponse », tâche finie, bascule. Installe l'application ntfy, puis scanne le QR code."
    readonly property var lignes: [
        ["phone.enabled", "Envoyer les notifications", "bool", ""],
        ["phone.server", "Serveur ntfy", "text", "https://ntfy.sh par défaut"],
        ["phone.topic", "Canal secret", "text", "Celui qui le connaît peut lire tes notifications : ne le partage pas."],
        ["phone.events.waiting", "Une session attend ma réponse", "bool", ""],
        ["phone.events.task", "Une tâche se termine", "bool", ""],
        ["phone.events.switch", "Bascule de compte", "bool", ""],
        ["phone.events.exhausted", "Tous les comptes sont épuisés", "bool", ""],
        ["phone.mode", "Me prévenir", [["tout", "De tout ce qui est coché"], ["questions", "Seulement quand Claude pose une question"], ["long", "Questions et longs travaux finis"]], "« Questions » : ni fin de réponse ni tâche finie. « Longs travaux » : une fin de réponse seulement après la durée ci-dessous."],
        ["phone.long_min", "Un long travail dure au moins (minutes)", "number", ""],
        ["phone.show_content", "Montrer la commande", "bool", "La notification d'autorisation affiche la commande exacte (sinon : le type et le projet seulement)."]]
    function nouveauCanal() {
        fen.confirmer({ titre: "Créer un nouveau canal ?", bouton: "Créer le canal", corps: "L'ancien canal ne recevra plus rien : il faudra se réabonner au nouveau (QR code) sur chaque téléphone." },
            () => Api.appel("phone.renew", {}, (v, e) => { if (e) { resultat = e; return } qr = null; fen.dire("Nouveau canal créé."); relire() }))
    }
    function montrerQr() { resultat = ""; Api.appel("phone.qr", {}, (v, e) => { if (e) { qr = null; resultat = e } else qr = v }) }
    function essayer() { resultat = ""; Api.appel("phone.test", {}, (v, e) => { if (e) resultat = e; else if (v.ok) fen.dire(v.message); else resultat = v.message }) }

    Repeater { model: c.lignes; delegate: ReglagesLigne { required property var modelData; reglages: c.reglages; chemin: modelData[0]; libelle: modelData[1]; genre: modelData[2]; aide: modelData[3] } }
    Flow {
        Layout.fillWidth: true; spacing: 8
        Bouton { petit: true; text: "Créer un nouveau canal"; onClicked: c.nouveauCanal() }
        Bouton { petit: true; text: "Afficher le QR code"; onClicked: c.montrerQr() }
        Bouton { petit: true; genre: "primaire"; text: "Envoyer un essai"; onClicked: c.essayer() }
    }
    ComptesNote { visible: c.resultat !== ""; text: c.resultat; color: Theme.erreur }
    ColumnLayout {
        visible: !!c.qr; Layout.fillWidth: true; spacing: 8
        Rectangle {
            Layout.preferredWidth: 236; Layout.preferredHeight: 236; radius: 12; color: "#ffffff"
            Image { anchors { fill: parent; margins: 8 } source: c.qr ? c.qr.image : ""; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(440, 440); Accessible.name: "QR code d'abonnement ntfy" }
        }
        ComptesNote { text: "Scanne-le avec l'application ntfy (ou ouvre ce lien) :" }
        TextEdit { Layout.fillWidth: true; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText; text: c.qr ? c.qr.url : ""; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 13 }
    }
}
