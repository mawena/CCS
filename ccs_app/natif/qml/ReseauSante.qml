import QtQuick
import QtQuick.Layouts

// Sous-onglet Santé (web/sante.js) : bilan du parc, ménage de la mémoire, moteur local.
ColumnLayout {
    id: s
    property var api: appels
    ReseauAppel { id: appels }
    spacing: 16
    property var checks: null
    property string echec: ""
    property bool lecture: false
    readonly property int mauvais: checks ? checks.filter(c => c.statut !== "ok").length : 0
    function lire() {
        lecture = true; echec = ""; checks = null
        appels.appel("sante.run", {}, (r, e) => { lecture = false; if (e) echec = e; else checks = r.checks || [] })
    }
    Component.onCompleted: lire()
    Connections { target: pont; function onSourceChange() { s.checks = null } function onEtatChange() { if (pont.etat === "pret" && !s.lecture) s.lire() } }

    RowLayout {
        Layout.fillWidth: true
        Texte { text: "Santé du parc"; font.family: Theme.titre; font.pixelSize: Theme.xl; font.weight: Font.DemiBold; Layout.fillWidth: true }
        Bouton { petit: true; text: "Actualiser"; enabled: !s.lecture; onClicked: s.lire() }
    }
    Vide { visible: s.lecture; text: "Vérification du parc…" }
    RowLayout {
        visible: s.echec !== ""; Layout.fillWidth: true
        ReseauNote { text: s.echec || "Vérification impossible."; color: Theme.erreur }
        Bouton { petit: true; text: "Réessayer"; onClicked: s.lire() }
    }
    Texte { visible: !!s.checks; text: !s.mauvais ? "Tout va bien." : s.mauvais + " point" + (s.mauvais > 1 ? "s" : "") + " à regarder."; font.weight: Font.DemiBold; color: s.mauvais ? Theme.attente : Theme.succes }
    Carte {
        visible: !!s.checks && s.checks.length > 0; pleine: true
        Repeater {
            model: s.checks || []
            delegate: ColumnLayout {
                id: l
                required property var modelData
                required property int index
                readonly property var st: ({ ok: ["Bon", "circle-check", Theme.succes], avertissement: ["À regarder", "triangle-alert", Theme.attente], erreur: ["Problème", "circle-x", Theme.erreur] })[modelData.statut] || ["À regarder", "triangle-alert", Theme.attente]
                Layout.fillWidth: true; spacing: 0
                Rectangle { visible: l.index > 0; Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                RowLayout {
                    Layout.fillWidth: true; Layout.topMargin: 12; Layout.bottomMargin: 12; spacing: 12
                    Icone { nom: l.st[1]; couleur: l.st[2]; taille: 18; Layout.alignment: Qt.AlignTop }
                    ColumnLayout {
                        spacing: 2; Layout.fillWidth: true
                        Texte { text: l.modelData.nom; font.weight: Font.Medium; Layout.fillWidth: true; Accessible.name: text + " : " + l.st[0] }
                        ReseauNote { text: l.modelData.detail || "" }
                        ReseauCommande { visible: !!l.modelData.commande; text: l.modelData.commande || "" }
                    }
                }
            }
        }
    }
    ReseauMenage { Layout.fillWidth: true }
    ReseauMoteur { Layout.fillWidth: true }
}
