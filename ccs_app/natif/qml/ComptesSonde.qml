import QtQuick
import QtQuick.Layouts

RowLayout {
    id: s
    property var sonde: ({})
    Layout.fillWidth: true; spacing: 8
    Icone { nom: s.sonde.niveau === "critique" ? "circle-x" : s.sonde.niveau === "attention" ? "triangle-alert" : s.sonde.niveau === "ok" ? "circle-check" : "dot"; taille: 16; couleur: s.sonde.niveau === "critique" ? Theme.erreur : s.sonde.niveau === "attention" ? Theme.attente : Theme.succes; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2 }
    ColumnLayout {
        spacing: 1; Layout.fillWidth: true
        RowLayout {
            Layout.fillWidth: true; spacing: 6
            Texte { text: s.sonde.nom || ""; font.pixelSize: Theme.sm; font.weight: Font.DemiBold }
            Texte { text: "· " + (s.sonde.categorie || ""); font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
            Texte { text: s.sonde.valeur || ""; font.pixelSize: Theme.sm }
        }
        ComptesNote { visible: !!s.sonde.detail; text: s.sonde.detail || ""; font.pixelSize: Theme.xs }
    }
}
