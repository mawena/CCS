import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Une action de Claude, ou un groupe replié quand plusieurs se suivent.
Rectangle {
    id: o
    property var outils: []
    property var message: null
    property bool ouvert: false
    readonly property bool groupe: outils.length > 1
    readonly property var dernier: outils[outils.length - 1] || ({})
    implicitHeight: co.implicitHeight; radius: 12; color: Theme.surface; border.width: 1; border.color: outils.some(x => x.erreur) ? Theme.teinte(Theme.erreur, 0.35) : Theme.trait; clip: true
    ColumnLayout {
        id: co
        width: parent.width; spacing: 0
        Resume { visible: o.groupe; ouvert: o.ouvert; nom: o.outils.length + " actions"; icone: "layout-grid"; cible: "· " + o.dernier.nom + " " + o.dernier.cible; fini: o.outils.every(x => x.fini); erreur: o.dernier.erreur; onBasculer: o.ouvert = !o.ouvert }
        Repeater {
            model: o.groupe && !o.ouvert ? [] : o.outils
            delegate: ColumnLayout {
                id: u
                required property var modelData
                property bool ouvert: false
                Layout.fillWidth: true; Layout.leftMargin: o.groupe ? 8 : 0; Layout.rightMargin: o.groupe ? 8 : 0; spacing: 0
                Resume { ouvert: u.ouvert; nom: u.modelData.nom; icone: u.modelData.icone; cible: u.modelData.cible; compte: u.modelData.compte; fini: u.modelData.fini; erreur: u.modelData.erreur; onBasculer: u.ouvert = !u.ouvert }
                Rectangle {
                    visible: u.ouvert; Layout.fillWidth: true; implicitHeight: Math.min(tt.implicitHeight + 24, 340); color: Theme.fond; radius: 8; Layout.bottomMargin: 8; clip: true
                    Flickable {
                        anchors { fill: parent; margins: 12 } contentHeight: tt.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                        Column {
                            id: tt
                            width: parent.width; spacing: 8
                            component Sortie: TextEdit { width: tt.width; readOnly: true; selectByMouse: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; font.family: Theme.mono; font.pixelSize: 12; color: Theme.encre2; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre }
                            Sortie { visible: text !== ""; text: u.ouvert ? u.modelData.corps : ""; color: Theme.encre }
                            Diff { visible: u.modelData.diff.length > 0; width: tt.width; lignes: u.ouvert ? u.modelData.diff : [] }
                            Texte { visible: !!u.modelData.coupe; text: "… " + Api.s(u.modelData.coupe || 0, "ligne") + " de plus : ouvre le fichier."; font.pixelSize: 12; color: Theme.discret }
                            Bouton { visible: u.modelData.fichier !== "" && !!o.message; petit: true; text: "Ouvrir le fichier"; onClicked: o.message.ouvrirFichier(u.modelData.fichier, 0) }
                            Sortie { visible: text !== ""; text: u.ouvert ? u.modelData.resultat : ""; color: u.modelData.erreur ? Theme.erreur : Theme.encre2 }
                        }
                    }
                }
            }
        }
    }
}
