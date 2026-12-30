import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

Item {
    id: c
    property var chat
    property bool affiche: false
    property bool premier: false             // volet courant (vue partagée)
    signal choisi()
    property var images: []
    readonly property var reglages: JSON.parse(chat.options)
    readonly property var taches: JSON.parse(chat.taches)
    readonly property var contexte: JSON.parse(chat.contexte)
    readonly property bool occupe: ["busy", "permission", "starting"].includes(chat.etat)
    readonly property int colonne: 760
    readonly property var listeDroits: [["manual", "Demander"], ["acceptEdits", "Modifications acceptées"], ["plan", "Plan"], ["bypassPermissions", "Tout autoriser"]]
    readonly property var listeEfforts: [["", "Effort par défaut"], ["low", "Faible"], ["medium", "Moyen"], ["high", "Élevé"], ["xhigh", "Très élevé"], ["max", "Max"]]
    function envoyer() { if (!saisie.text.trim() && !images.length) return; chat.envoyer(saisie.text, JSON.stringify(images.map(i => ({ media_type: i.type, data: i.data })))); saisie.clear(); images = []; fil.positionViewAtBeginning() }
    onPremierChanged: if (premier && affiche) saisie.forceActiveFocus()
    onAfficheChanged: if (affiche && premier) saisie.forceActiveFocus()
    Component.onCompleted: { saisie.text = pont.pref("brouillon/" + chat.sessionId, ""); if (affiche && premier) saisie.forceActiveFocus() }
    Component.onDestruction: if (chat && chat.sessionId) pont.garder("brouillon/" + chat.sessionId, saisie.text)

    TapHandler { onPressedChanged: if (pressed) c.choisi() }
    Connections { target: fen; enabled: c.premier && c.affiche; function onRaccourci(nom) { if (nom === "saisie" || nom === "barre") saisie.forceActiveFocus() } }
    ColumnLayout {
        anchors.fill: parent; spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.preferredHeight: 56; Layout.leftMargin: 16; Layout.rightMargin: 12; spacing: 8
            ColumnLayout {
                spacing: 2; Layout.fillWidth: true
                Texte { text: c.chat.titre; font.family: Theme.titre; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Texte { text: Api.court(c.chat.cwd); font.family: Theme.mono; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
            }
            Rectangle {
                visible: c.chat.etatTexte !== ""; implicitWidth: et.implicitWidth + 32; implicitHeight: 24; radius: 8
                readonly property color teinte: c.chat.etat === "permission" ? Theme.attente : c.occupe ? Theme.succes : Theme.discret
                color: Theme.teinte(teinte, 0.14)
                Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: parent.teinte; SequentialAnimation on opacity { running: c.occupe && c.affiche; loops: Animation.Infinite; NumberAnimation { to: 0.35; duration: 1000 } NumberAnimation { to: 1; duration: 1000 } } }
                Texte { id: et; x: 22; anchors.verticalCenter: parent.verticalCenter; text: c.chat.etatTexte; font.pixelSize: 12; font.weight: Font.Medium }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
        ColumnLayout {
            visible: c.taches.length > 0 && c.taches.some(t => t.etat !== "completed"); Layout.fillWidth: true; Layout.margins: 12; Layout.leftMargin: 16; spacing: 4
            Repeater {
                model: c.taches.slice(0, 8)
                delegate: RowLayout { id: tt; required property var modelData; spacing: 8; Icone { nom: tt.modelData.etat === "completed" ? "circle-check" : tt.modelData.etat === "in_progress" ? "circle-play" : "circle"; taille: 14; couleur: tt.modelData.etat === "completed" ? Theme.succes : tt.modelData.etat === "in_progress" ? Theme.encre : Theme.discret } Texte { text: tt.modelData.texte; font.pixelSize: 13; color: tt.modelData.etat === "in_progress" ? Theme.encre : Theme.discret; Layout.fillWidth: true } }
            }
        }
        // ---- fil : l'index 0 est le message le plus récent, en bas ------------------------------
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            ListView {
                id: fil
                anchors.fill: parent; clip: true; model: c.chat.messages; verticalLayoutDirection: ListView.BottomToTop; boundsBehavior: Flickable.StopAtBounds
                spacing: 24; cacheBuffer: 1200; ScrollBar.vertical: Barre { }
                header: Item { width: 1; height: 24 }
                footer: Item { width: 1; height: 24 }
                delegate: Item {
                    id: di
                    required property string brut
                    width: ListView.view.width; height: me.implicitHeight
                    Message { id: me; donnees: JSON.parse(di.brut); chat: c.chat; width: Math.min(c.colonne, di.width - 48); x: Math.max(24, (di.width - width) / 2) }
                }
            }
            Texte { anchors.centerIn: parent; visible: fil.count === 0; text: "Écris ton premier message."; color: Theme.discret; font.pixelSize: Theme.sm }
            Bouton { visible: !fil.atYEnd; icone: "arrow-down"; bulle: "Aller en bas"; petit: true; anchors { bottom: parent.bottom; bottomMargin: 10; horizontalCenter: parent.horizontalCenter } onClicked: fil.positionViewAtBeginning() }
        }
        // ---- saisie --------------------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: false; Layout.preferredWidth: Math.min(c.colonne, c.width - 48); Layout.alignment: Qt.AlignHCenter; Layout.bottomMargin: 10; spacing: 4
            Rectangle {
                visible: c.chat.etat === "stopped"; Layout.fillWidth: true; implicitHeight: 48; radius: 12; color: Theme.teinte(Theme.attente, 0.12)
                RowLayout { anchors { fill: parent; leftMargin: 14; rightMargin: 8 } Texte { text: "Ce chat s'est arrêté."; font.pixelSize: Theme.sm; Layout.fillWidth: true } Bouton { petit: true; text: "Reprendre"; visible: c.chat.sessionId !== ""; onClicked: pont.ouvrirSur(c.chat.machine, c.chat.cwd, c.chat.sessionId, c.chat.titre, c.chat.options) } }
            }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: sa.implicitHeight; radius: 16; color: Theme.sombre ? Theme.surface2 : Theme.surface; border.width: 1; border.color: saisie.activeFocus ? Theme.traitFort : Theme.trait
                DropArea { anchors.fill: parent; onDropped: d => { for (const u of d.urls) c.joindre(String(u)) } }
                ColumnLayout {
                    id: sa
                    anchors { left: parent.left; right: parent.right } spacing: 0
                    Row {
                        visible: c.images.length > 0; spacing: 8; leftPadding: 14; topPadding: 12
                        Repeater { model: c.images; delegate: Rectangle { id: vi; required property var modelData; required property int index; width: 64; height: 64; radius: 8; color: Theme.surface2; clip: true; Image { anchors.fill: parent; source: vi.modelData.url; fillMode: Image.PreserveAspectCrop } Bouton { petit: true; implicitWidth: 22; implicitHeight: 22; icone: "x"; tailleIcone: 12; bulle: "Retirer"; anchors { right: parent.right; top: parent.top; margins: 2 } onClicked: c.images = c.images.filter((_, i) => i !== vi.index) } } }
                    }
                    ScrollView {
                        Layout.fillWidth: true; Layout.preferredHeight: Math.min(220, Math.max(52, saisie.implicitHeight))
                        TextArea {
                            id: saisie
                            placeholderText: "Message à Claude…"; wrapMode: TextArea.Wrap; color: Theme.encre; placeholderTextColor: Theme.discret; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; selectByMouse: true
                            font.family: Theme.police; font.pixelSize: Theme.md; topPadding: 14; bottomPadding: 8; leftPadding: 16; rightPadding: 16; background: null; textFormat: TextEdit.PlainText
                            Keys.onPressed: e => {
                                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & (Qt.ShiftModifier | Qt.ControlModifier))) { c.envoyer(); e.accepted = true }
                                else if (e.key === Qt.Key_Escape && c.occupe) { c.chat.arreter(); e.accepted = true }
                                else if (e.key === Qt.Key_Backtab) { const o = ["manual", "acceptEdits", "plan"]; c.chat.regler("rights", o[(o.indexOf(c.reglages.rights) + 1) % 3]); e.accepted = true }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true; Layout.margins: 8; Layout.topMargin: 2; spacing: 4
                        Bouton { petit: true; implicitWidth: 36; implicitHeight: 36; genre: "plat"; icone: "paperclip"; tailleIcone: 18; bulle: "Joindre une image"; onClicked: choixImage.open() }
                        Item { Layout.fillWidth: true }
                        Bouton { visible: c.occupe; implicitWidth: 36; implicitHeight: 36; petit: true; genre: "primaire"; icone: "stop"; bulle: "Arrêter (Échap)"; onClicked: c.chat.arreter() }
                        Bouton { visible: !c.occupe || saisie.text.trim() !== ""; implicitWidth: 36; implicitHeight: 36; petit: true; genre: "primaire"; icone: "arrow-up"; tailleIcone: 18; enabled: saisie.text.trim() !== "" || c.images.length > 0; bulle: "Envoyer (Entrée)"; onClicked: c.envoyer() }
                    }
                }
            }
            Flow {
                Layout.fillWidth: true; spacing: 2
                Petit { libelles: [["", "Modèle par défaut"], ...JSON.parse(c.chat.modeles).filter(m => m[0])]; valeur: c.reglages.model || ""; onChoisi: v => c.chat.regler("model", v) }
                Petit { libelles: c.listeEfforts; valeur: c.reglages.effort || ""; onChoisi: v => c.chat.regler("effort", v) }
                Petit { libelles: c.listeDroits; valeur: c.reglages.rights || "manual"; alerte: valeur === "bypassPermissions"; onChoisi: v => c.chat.regler("rights", v) }
                Texte { visible: !!c.contexte && (c.contexte.pct || c.contexte.total); text: c.contexte ? "Contexte " + [c.contexte.pct ? c.contexte.pct + " %" : "", c.contexte.total ? Api.jetons(c.contexte.total) : ""].filter(x => x).join(" · ") : ""; font.pixelSize: 12; height: 30; verticalAlignment: Text.AlignVCenter; leftPadding: 6; color: c.contexte && c.contexte.total > 140000 ? Theme.attente : Theme.discret; rightPadding: 6 }
            }
        }
    }
    function joindre(url) { const r = JSON.parse(pont.lireImage(url)); if (r.erreur) fen.dire(r.erreur, "error"); else images = [...images, r] }
    FileDialog { id: choixImage; title: "Joindre une image"; fileMode: FileDialog.OpenFiles; nameFilters: ["Images (*.png *.jpg *.jpeg *.gif *.webp)"]; onAccepted: { for (const u of selectedFiles) c.joindre(String(u)) } }
}
