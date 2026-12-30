import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Un élément du fil, selon `donnees.genre`.
Item {
    id: m
    property var donnees: ({})
    property var chat
    readonly property string genre: donnees.genre || ""
    implicitHeight: charge.item ? charge.item.implicitHeight : 0
    Loader { id: charge; width: parent.width; sourceComponent: ({ moi: moi, claude: claude, outils: outils, note: note, permission: permission, question: question, separateur: separateur })[m.genre] || null }
    HoverHandler { id: dessus }

    Component {
        id: moi
        Item {
            implicitHeight: bulle.height + 20
            Rectangle {
                id: bulle
                anchors.right: parent.right; width: Math.min(tx.implicitWidth + 34, Math.min(parent.width * 0.82, 580)); height: tx.contentHeight + (im.visible ? 22 : 0) + 24; radius: 16
                color: Theme.surface2; border.width: 1; border.color: m.donnees.echec ? Theme.erreur : Theme.trait
                TextEdit { id: tx; x: 16; y: 12; width: parent.width - 32; text: m.donnees.texte; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.police; font.pixelSize: Theme.md }
                Texte { id: im; visible: m.donnees.images > 0; x: 16; anchors { bottom: parent.bottom; bottomMargin: 10 } text: Api.s(m.donnees.images, "image") + " jointe" + (m.donnees.images > 1 ? "s" : ""); font.pixelSize: 12; color: Theme.discret }
            }
            Texte { anchors { right: parent.right; bottom: parent.bottom } text: m.donnees.echec ? "non envoyé" : Api.quand(m.donnees.ts); font.pixelSize: 11; color: m.donnees.echec ? Theme.erreur : Theme.discret }
        }
    }
    Component {
        id: claude
        ColumnLayout {
            spacing: 14
            Repeater { model: m.donnees.blocs; delegate: Bloc { required property var modelData; required property int index; bloc: modelData; Layout.fillWidth: true; Layout.topMargin: modelData.t === "puce" && index > 0 && m.donnees.blocs[index - 1].t === "puce" ? -8 : 0 } }
            Row {
                spacing: 8; Layout.preferredHeight: 22
                Texte { text: Api.quand(m.donnees.ts); font.pixelSize: 11; color: Theme.discret; anchors.verticalCenter: parent.verticalCenter }
                Bouton { opacity: dessus.hovered ? 1 : 0; petit: true; implicitWidth: 24; implicitHeight: 22; genre: "plat"; icone: "copy"; tailleIcone: 13; bulle: "Copier"; onClicked: { pont.copier(m.donnees.texte); fen.dire("Copié.") } }
            }
        }
    }
    Component { id: outils; Outils { outils: m.donnees.outils || [] } }
    Component {
        id: note
        Rectangle {
            readonly property color teinte: m.donnees.niveau === "error" ? Theme.erreur : m.donnees.niveau === "warning" ? Theme.attente : Theme.discret
            implicitHeight: nt.implicitHeight + 20; radius: 8; color: Theme.teinte(teinte, 0.1)
            Texte { id: nt; x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter; text: m.donnees.texte || ""; wrapMode: Text.Wrap; font.pixelSize: Theme.sm; color: m.donnees.niveau === "info" ? Theme.encre2 : Theme.encre }
        }
    }
    Component {
        id: separateur
        Item { implicitHeight: 24; Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 1; color: Theme.trait } Rectangle { anchors.centerIn: parent; width: st.implicitWidth + 20; height: 20; color: Theme.surface; Texte { id: st; anchors.centerIn: parent; text: m.donnees.texte; font.pixelSize: 12; color: Theme.discret } } }
    }
    Component {
        id: permission
        Rectangle {
            implicitHeight: pc.implicitHeight + 32; radius: 12; color: Theme.sombre ? Theme.surface2 : Theme.surface; border.width: 1; border.color: Theme.teinte(Theme.attente, 0.5)
            ColumnLayout {
                id: pc
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 } spacing: 12
                Row { spacing: 8; Rectangle { width: 8; height: 8; radius: 4; color: Theme.attente; anchors.verticalCenter: parent.verticalCenter } Texte { text: "Claude demande : " + m.donnees.nom; font.weight: Font.DemiBold } }
                Rectangle { Layout.fillWidth: true; implicitHeight: Math.min(pt.implicitHeight + 24, 260); radius: 8; color: Theme.fond; border.width: 1; border.color: Theme.trait; clip: true; Flickable { anchors { fill: parent; margins: 12 } contentHeight: pt.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds; TextEdit { id: pt; width: parent.width; text: m.donnees.cible; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; color: Theme.encre; font.family: Theme.mono; font.pixelSize: 13; selectionColor: Theme.traitFort } } }
                Texte { visible: !!m.donnees.detail; text: m.donnees.detail || ""; wrapMode: Text.Wrap; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
                Row {
                    spacing: 8
                    Bouton { genre: "primaire"; text: "Autoriser"; onClicked: m.chat.repondre(m.donnees.id, "allow", "") }
                    Bouton { text: "Toujours"; onClicked: m.chat.repondre(m.donnees.id, "always", "") }
                    Bouton { text: "Refuser"; encre: Theme.erreur; onClicked: m.chat.repondre(m.donnees.id, "deny", motif.text) }
                }
                Champ { id: motif; Layout.fillWidth: true; placeholderText: "Motif du refus (facultatif)" }
            }
        }
    }
    Component {
        id: question
        Rectangle {
            id: qr
            property var choix: ({})
            property var libre: ({})
            implicitHeight: qc.implicitHeight + 32; radius: 12; color: Theme.sombre ? Theme.surface2 : Theme.surface; border.width: 1; border.color: Theme.teinte(Theme.attente, 0.5)
            function prendre(q, label) { const c = Object.assign({}, choix), k = q.question, l = c[k] || []; c[k] = q.multi ? (l.includes(label) ? l.filter(x => x !== label) : [...l, label]) : [label]; choix = c }
            function repondre() { const r = {}; for (const q of m.donnees.questions) { const l = choix[q.question] || [], t = (libre[q.question] || "").trim(); r[q.question] = t || (q.multi ? l : l[0] || "") } m.chat.repondreQuestions(m.donnees.id, JSON.stringify(r)) }
            ColumnLayout {
                id: qc
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 } spacing: 12
                Row { spacing: 8; Rectangle { width: 8; height: 8; radius: 4; color: Theme.attente; anchors.verticalCenter: parent.verticalCenter } Texte { text: "Claude te pose une question"; font.weight: Font.DemiBold } }
                Repeater {
                    model: m.donnees.questions
                    delegate: ColumnLayout {
                        id: qd
                        required property var modelData
                        Layout.fillWidth: true; spacing: 6
                        Texte { text: qd.modelData.question; wrapMode: Text.Wrap; font.weight: Font.Medium; Layout.fillWidth: true }
                        Repeater {
                            model: qd.modelData.options
                            delegate: Rectangle {
                                id: qo
                                required property var modelData
                                readonly property bool pris: (qr.choix[qd.modelData.question] || []).includes(modelData.label)
                                Layout.fillWidth: true; implicitHeight: qot.implicitHeight + 20; radius: 8; color: pris ? Theme.surface2 : qs.hovered ? Theme.doux : "transparent"; border.width: 1; border.color: pris ? Theme.encre : Theme.trait
                                Icone { x: 12; anchors.verticalCenter: parent.verticalCenter; nom: qo.pris ? "circle-check" : "circle"; couleur: qo.pris ? Theme.encre : Theme.discret }
                                ColumnLayout { id: qot; anchors { left: parent.left; right: parent.right; leftMargin: 42; rightMargin: 12; verticalCenter: parent.verticalCenter } spacing: 2; Texte { text: qo.modelData.label; font.pixelSize: 14; font.weight: Font.Medium; wrapMode: Text.Wrap; Layout.fillWidth: true } Texte { visible: qo.modelData.detail !== ""; text: qo.modelData.detail; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; Layout.fillWidth: true } }
                                HoverHandler { id: qs; cursorShape: Qt.PointingHandCursor }
                                TapHandler { onTapped: qr.prendre(qd.modelData, qo.modelData.label) }
                            }
                        }
                        Champ { Layout.fillWidth: true; placeholderText: "Autre réponse (facultatif)"; onTextChanged: { const l = Object.assign({}, qr.libre); l[qd.modelData.question] = text; qr.libre = l } onAccepted: qr.repondre() }
                    }
                }
                Bouton { genre: "primaire"; text: "Répondre"; onClicked: qr.repondre() }
            }
        }
    }
}
