import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

// La conversation écrite, et la saisie. La liste part du bas, comme celle des chats.
ColumnLayout {
    id: f
    property bool compact: false
    spacing: 10
    function partir() { jarvis.ecrire(champ.text); champ.clear() }
    Item {
        Layout.fillWidth: true; Layout.fillHeight: true
        Texte {
            visible: !liste.count; width: parent.width; color: Theme.discret; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; lineHeight: 1.35
            text: f.compact ? "Parle, ou écris ci-dessous. « Dis-lui de… », « qu'est-ce qu'il a fait ? » : Jarvis sait de quelle session tu parles."
                : "Essaie : « qu'est-ce qui tourne en ce moment ? », « quelles machines sont en ligne ? », « trie mes messages », « fais-moi le brief », « qu'ai-je demain ? », « où en était CCS ? », « trouve-moi un frigo à moins de 100 000 », « cette nuit, lance les tests de Jarvis », « mode travail »."
        }
        ListView {
            id: liste
            anchors.fill: parent; clip: true; spacing: 8; model: jarvis.fil; verticalLayoutDirection: ListView.BottomToTop; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            delegate: Item {
                id: l
                required property string brut
                readonly property var d: JSON.parse(brut)
                readonly property bool moi: d.genre === "moi"
                width: ListView.view.width; height: bulle.height
                Rectangle {
                    id: bulle
                    readonly property int place: l.width - (l.d.genre === "note" ? 12 : Math.min(80, l.width * 0.14))
                    width: l.d.image ? Math.min(260, place) : Math.min(txt.implicitWidth + (l.d.genre === "note" ? 0 : 28), place); height: l.d.image ? img.height + 12 : txt.implicitHeight + (l.d.genre === "note" ? 6 : 18)
                    anchors.right: l.moi ? parent.right : undefined; anchors.rightMargin: 12
                    radius: 12; color: l.d.genre === "note" ? "transparent" : l.moi ? Theme.surface2 : Theme.surface; border.width: l.d.genre === "jarvis" ? 1 : 0; border.color: Theme.trait
                    Texte { id: txt; visible: !l.d.image; x: l.d.genre === "note" ? 0 : 14; y: l.d.genre === "note" ? 3 : 9; width: bulle.width - x * 2; text: l.d.texte; textFormat: Text.PlainText; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: l.d.genre === "note" ? 13 : 15; color: l.d.genre === "note" ? Theme.discret : Theme.encre }
                    Image { id: img; visible: !!l.d.image; x: 6; y: 6; width: parent.width - 12; source: l.d.image || ""; fillMode: Image.PreserveAspectFit }
                }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Champ { id: champ; Layout.fillWidth: true; placeholderText: "Ou écris à Jarvis"; onAccepted: f.partir(); Accessible.name: "Message à Jarvis" }
        Bouton { genre: "primaire"; icone: "send"; bulle: "Envoyer"; enabled: champ.text.trim() !== ""; onClicked: f.partir() }
    }
    Flow {
        Layout.fillWidth: true; spacing: 8
        Bouton { petit: true; icone: "image"; text: "Montrer une photo"; onClicked: choix.open() }
        Bouton { petit: true; icone: "monitor"; text: "Montrer l'écran"; onClicked: jarvis.montrerEcran() }
        Texte { text: "L'image est envoyée à Google (Gemini)."; font.pixelSize: 12; color: Theme.discret; height: 32; verticalAlignment: Text.AlignVCenter }
    }
    FileDialog { id: choix; title: "Montrer une photo à Jarvis"; nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp)"]; onAccepted: jarvis.montrer(selectedFile.toString()) }
}
