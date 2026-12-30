import QtQuick
import QtQuick.Layouts

// Une vérification du bilan de santé, avec la commande qui corrige.
ColumnLayout {
    id: v
    property var verif: ({})
    Layout.fillWidth: true; spacing: 4
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Icone { nom: v.verif.statut === "erreur" ? "circle-x" : v.verif.statut === "avertissement" ? "triangle-alert" : v.verif.statut === "ok" ? "circle-check" : "dot"; taille: 16; couleur: v.verif.statut === "erreur" ? Theme.erreur : v.verif.statut === "avertissement" ? Theme.attente : Theme.succes }
        Texte { text: v.verif.nom || ""; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true }
    }
    ComptesNote { text: v.verif.detail || "" }
    ComptesCommande { visible: !!v.verif.commande; commande: v.verif.commande || "" }
}
