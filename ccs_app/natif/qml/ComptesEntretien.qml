import QtQuick
import QtQuick.Layouts

// Entretien (home.js) : santé du serveur (Vigie) et bilan de santé, sauvegardes et tâches de nuit.
ColumnLayout {
    id: c
    property bool superAdmin: false
    property real large: 800
    property string accueil: ""
    readonly property string titre: vigie.titreTuile
    readonly property string texte: vigie.texteTuile
    readonly property string niveau: vigie.niveauTuile
    Layout.fillWidth: true; spacing: 12
    function lire() { vigie.lire(false); sauvegardes.lire(); taches.lire() }

    ComptesBloc { titre: "Entretien"; aide: "Santé du serveur, bilan de l'installation, sauvegardes et tâches lancées la nuit." }
    GridLayout {
        Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: c.large >= 900 ? 2 : 1
        ComptesVigie { id: vigie; superAdmin: c.superAdmin; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop }
        ComptesSante { Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop }
        ComptesSauvegardes { id: sauvegardes; superAdmin: c.superAdmin; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop }
        ComptesTaches { id: taches; accueil: c.accueil; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop }
    }
}
