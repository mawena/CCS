import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// La page de Jarvis (jarvis.mawena.cloud), en natif : voix, conversation, sessions, machines, cartes.
Item {
    id: p
    readonly property bool etroit: width < 1080
    ColumnLayout {
        anchors { fill: parent; margins: 24; leftMargin: 32; rightMargin: 32 } spacing: 16
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: "Jarvis"; font.family: Theme.titre; font.pixelSize: 28; font.weight: Font.Bold; font.letterSpacing: -0.6 } Texte { text: jarvis.texte; font.pixelSize: Theme.sm; color: jarvis.etat === "erreur" ? Theme.erreur : Theme.encre2; Layout.fillWidth: true } }
            Texte { text: "Écouter « Hey Jarvis »"; font.pixelSize: 14; color: Theme.encre2 }
            Interrupteur { checked: jarvis.reveil; onToggled: { jarvis.ecouter(checked); checked = Qt.binding(() => jarvis.reveil) } Accessible.name: "Écouter Hey Jarvis" }
            Bouton { petit: true; text: "Voix"; onClicked: feuilles.ouvrirVoix() }
            Bouton { petit: true; text: "Mémoire"; onClicked: feuilles.ouvrirMemoire() }
            Bouton { petit: true; text: "Comptes"; onClicked: feuilles.ouvrirComptes() }
        }
        GridLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; columns: 2; columnSpacing: 24; rowSpacing: 16
            ColumnLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 6; spacing: 14
                RowLayout {
                    Layout.fillWidth: true; Layout.fillHeight: false; spacing: 20
                    Orbe { taille: p.height < 700 || p.etroit ? 130 : 210 }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 10
                        Texte { text: jarvis.aide; font.pixelSize: Theme.sm; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                        Texte { readonly property var s: JSON.parse(jarvis.sujet); visible: !!s.nom; text: "Session : " + (s.nom || ""); font.pixelSize: 13; color: Theme.encre2; Layout.fillWidth: true }
                        JarvisConfirmations { visible: !p.etroit && nb > 0; Layout.fillWidth: true }
                    }
                }
                JarvisConfirmations { visible: p.etroit && nb > 0; Layout.fillWidth: true }
                JarvisRadio { Layout.fillWidth: true }
                Rectangle { Layout.fillWidth: true; Layout.fillHeight: true; radius: 16; color: Theme.sombre ? "#17171a" : Theme.doux; border.width: 1; border.color: Theme.trait; JarvisFil { anchors { fill: parent; margins: 16 } } }
            }
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: p.etroit ? 5 : 4; clip: true; contentHeight: droite.implicitHeight; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                ColumnLayout { id: droite; width: parent.width - 10; spacing: 20; JarvisSessions { Layout.fillWidth: true; visible: fen.page === "jarvis" } JarvisMachines { Layout.fillWidth: true; visible: fen.page === "jarvis" } JarvisCartes { Layout.fillWidth: true } }
            }
        }
    }
    JarvisFeuilles { id: feuilles }
}
