import QtQuick
import QtQuick.Layouts

// Une ligne du tableau des projets : nom et phase, branche, dernier tag, état, « Publier ».
Item {
    id: l
    property var projet: ({})
    property bool large: true
    signal publier()
    Layout.fillWidth: true; implicitHeight: g.implicitHeight + 20
    Rectangle { anchors.fill: parent; color: h.hovered ? Theme.doux : "transparent" }
    Rectangle { width: parent.width; height: 1; color: Theme.trait }
    HoverHandler { id: h }
    readonly property var dep: ({ deploye: ["Déployé", "done"], en_retard: ["En retard", "waiting"], sans_paquet: ["Sans paquet", ""] })[projet.deploiement] || ["Sans paquet", ""]
    GridLayout {
        id: g
        x: 14; y: 10; width: parent.width - 28; columnSpacing: 12; rowSpacing: 6
        columns: l.large ? 5 : 2
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 100; spacing: 2; Layout.columnSpan: l.large ? 1 : 2
            Texte { text: l.projet.nom || ""; font.pixelSize: Theme.sm; font.weight: Font.DemiBold; Layout.fillWidth: true }
            Texte { visible: !!l.projet.phase; text: l.projet.phase || ""; font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
        }
        Texte { text: l.projet.branche || "?"; font.family: Theme.mono; font.pixelSize: 13; Layout.preferredWidth: 130; Layout.maximumWidth: 130 }
        Texte { text: l.projet.tag ? l.projet.tag + " · " + l.projet.date_tag : "aucun"; font.pixelSize: Theme.sm; color: l.projet.tag ? Theme.encre : Theme.discret; Layout.preferredWidth: 170; Layout.maximumWidth: 170 }
        Flow {
            Layout.preferredWidth: l.large ? 320 : 100; Layout.maximumWidth: l.large ? 320 : 100000; Layout.fillWidth: !l.large; spacing: 4
            ComptesPilule { visible: !!l.projet.a_publier; texte: "À publier"; genre: "waiting"; bulle: "La section « Non publié » du CHANGELOG n'est pas vide." }
            ComptesPilule { texte: l.dep[0]; genre: l.dep[1]; bulle: l.projet.version_installee ? "Paquet installé : " + l.projet.version_installee : "Aucun paquet installé sur ce serveur" }
            ComptesPilule { visible: l.projet.modifies > 0; texte: (l.projet.modifies || 0) + " modifié" + (l.projet.modifies > 1 ? "s" : ""); genre: "failed"; bulle: "Fichiers modifiés non commités" }
            ComptesPilule { visible: l.projet.non_pousses > 0; texte: (l.projet.non_pousses || 0) + " à pousser"; genre: "waiting"; bulle: "Commits non poussés" }
            ComptesPilule { visible: !l.projet.recette && !!l.projet.a_publier; texte: "Sans recette"; bulle: "Pas de .ccs/release.toml : git flow, CHANGELOG et release GitHub seulement" }
        }
        Item {
            Layout.preferredWidth: 100; Layout.maximumWidth: 100; Layout.fillHeight: true; implicitHeight: 32
            Bouton { anchors { right: parent.right; verticalCenter: parent.verticalCenter } petit: true; icone: "tag"; tailleIcone: 14; text: "Publier"; genre: l.projet.a_publier ? "primaire" : "plat"; Accessible.name: "Publier " + l.projet.nom; onClicked: l.publier() }
        }
    }
}
