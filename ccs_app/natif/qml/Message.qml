import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Un élément du fil, selon `donnees.genre`. `vue` : le Chat qui l'affiche.
Item {
    id: m
    property var donnees: ({})
    property var chat
    property var vue: null
    property bool lecture: false             // vue d'un sous-agent : ni réponse ni étiquette
    property string selection: ""
    readonly property string genre: donnees.genre || ""
    readonly property string machine: chat ? chat.machine : ""
    readonly property bool parole: genre === "moi" || genre === "claude"
    readonly property bool deToi: genre === "moi"
    readonly property string brut: deToi ? chat.texteDe(donnees.source || "") : donnees.texte || ""
    implicitHeight: charge.item ? charge.item.implicitHeight : 0
    opacity: donnees.avant ? dessus.hovered ? 0.85 : 0.55 : 1
    function suivre(l) { const p = decodeURIComponent(l.replace(/^ccs-\w+:/, "").split("#")[0]); if (l.startsWith("ccs-dl:")) pont.telecharger(machine, p); else vue.voirFichier(p, +l.split("#")[1] || 0, donnees.blocs) }
    function ouvrirFichier(p, ligne) { vue.ouvrirFichier(p, ligne) }
    function agrandir(ou) { vue.agrandir(ou, donnees) }
    function repondre() { chat.citer(deToi ? "moi" : "claude", selection || donnees.source || donnees.texte, selection !== ""); vue.saisir() }
    function menu() {
        if (!parole || lecture) return
        const s = selection
        fen.menu([...(s ? [{ label: "Copier", icone: "copy", run: () => fen.copier(s) }] : []),
            { label: s ? "Répondre en citant ce passage" : "Répondre en citant", icone: "reply", run: () => { selection = s; repondre() } },
            { label: "Copier le message", icone: "copy", run: () => fen.copier(brut) },
            ...(deToi ? [{ label: "Modifier", icone: "pencil", run: () => vue.modifier(brut) }, ...(donnees.uid ? [{ label: "Revenir avant", icone: "rewind", run: () => vue.revenirAvant(donnees.uid) }] : [])] : [{ label: "Lire à voix haute", icone: "volume", run: () => vue.lireVoix(donnees) }]),
            { label: "Étiqueter", icone: "tag", run: () => vue.etiqueter(donnees) }])
    }
    Loader { id: charge; width: parent.width; sourceComponent: ({ moi: moi, claude: claude, outils: outils, agent: agent, shell: shell, usage: usage, note: note, permission: permission, question: question, separateur: separateur })[m.genre] || null }
    HoverHandler { id: dessus }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: m.menu() }

    component Act: Bouton { visible: !m.lecture; opacity: dessus.hovered || visualFocus ? 1 : 0; petit: true; implicitWidth: 28; implicitHeight: 26; genre: "plat"; tailleIcone: 14; anchors.verticalCenter: parent ? parent.verticalCenter : undefined }
    // Heure, puis les actions au survol.
    component Pied: Row {
        id: pi
        spacing: 2; height: 26; layoutDirection: m.deToi ? Qt.RightToLeft : Qt.LeftToRight
        Texte { text: Api.quand(m.donnees.ts); font.pixelSize: 11; color: Theme.discret; anchors.verticalCenter: parent.verticalCenter; rightPadding: 6; leftPadding: m.deToi ? 6 : 0 }
        Act { icone: "reply"; bulle: "Répondre"; onClicked: m.repondre() }
        Act { icone: "copy"; bulle: "Copier"; onClicked: fen.copier(m.brut) }
        Act { visible: m.deToi && !m.lecture; icone: "pencil"; bulle: "Modifier"; onClicked: m.vue.modifier(m.brut) }
        Act { visible: m.deToi && !m.lecture && !!m.donnees.uid; icone: "rewind"; bulle: "Revenir avant"; onClicked: m.vue.revenirAvant(m.donnees.uid) }
        Act { icone: "tag"; bulle: "Étiqueter"; onClicked: m.vue.etiqueter(m.donnees) }
        Act { visible: !m.deToi && !m.lecture; icone: m.vue && m.vue.lueUid === m.donnees.uid && m.donnees.uid ? "square" : "volume"; bulle: icone === "square" ? "Arrêter" : "Lire"; onClicked: m.vue.lireVoix(m.donnees) }
    }
    component Etiquettes: Flow {
        spacing: 6; visible: (m.donnees.tags || []).length > 0
        Repeater { model: m.donnees.tags || []; delegate: Etiquette { required property string modelData; text: modelData; onClicked: m.vue.montrerEtiquette(modelData) } }
    }

    Component {
        id: moi
        Item {
            implicitHeight: bulle.height + 28 + (et.visible ? et.height + 6 : 0) + (envoi.visible ? 30 : 0)
            Rectangle {
                id: bulle
                readonly property int large: Math.min(m.width * 0.82, 580)
                anchors.right: parent.right; width: Math.min(Math.max(tx.implicitWidth + 34, ci.visible ? Math.min(large, 320) : 0, im.visible ? im.implicitWidth + 32 : 0), large); height: corps.implicitHeight + 24; radius: 16
                color: Theme.surface2; border.width: 1; border.color: m.donnees.envoi === "echec" ? Theme.erreur : Theme.trait
                ColumnLayout {
                    id: corps
                    x: 16; y: 12; width: parent.width - 32; spacing: 8
                    Rectangle {
                        id: ci
                        property bool ouvert: false
                        visible: !!m.donnees.cite; Layout.fillWidth: true; implicitHeight: Math.min(cc.implicitHeight, ouvert ? 1e6 : 108) + 14; radius: 8; color: Theme.doux; clip: true
                        Rectangle { width: 3; height: parent.height; color: Theme.traitFort }
                        ColumnLayout {
                            id: cc
                            x: 12; y: 7; width: parent.width - 22; spacing: 4
                            Texte { text: m.donnees.cite ? m.donnees.cite.auteur : ""; font.pixelSize: 12; font.weight: Font.DemiBold; color: Theme.encre2 }
                            Texte { visible: !!m.donnees.cite && !m.donnees.cite.blocs.length; text: m.donnees.cite ? m.donnees.cite.texte : ""; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: 14; color: Theme.encre2; Layout.fillWidth: true }
                            Repeater { model: m.donnees.cite ? m.donnees.cite.blocs : []; delegate: Bloc { required property var modelData; bloc: modelData; message: m; Layout.fillWidth: true } }
                        }
                        TapHandler { onTapped: ci.ouvert = !ci.ouvert }
                    }
                    TextEdit { id: tx; visible: text !== ""; Layout.fillWidth: true; text: m.donnees.texte || ""; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.police; font.pixelSize: Theme.md; onSelectedTextChanged: m.selection = selectedText }
                    Row {
                        id: im
                        visible: m.donnees.images > 0; spacing: 6
                        Component.onCompleted: if (visible && !m.donnees.vues.length && m.donnees.uid) m.chat.chargerImages(m.donnees.uid)
                        Repeater { model: m.donnees.images > 0 ? m.donnees.vues : []; delegate: Rectangle { id: vg; required property string modelData; width: 120; height: 90; radius: 8; color: Theme.surface; clip: true; Image { anchors.fill: parent; source: vg.modelData; sourceSize.width: 360; fillMode: Image.PreserveAspectCrop; mipmap: true } HoverHandler { cursorShape: Qt.PointingHandCursor } TapHandler { onTapped: m.agrandir({ vue: vg.modelData }) } } }
                        Texte { visible: !!m.donnees.vues && !m.donnees.vues.length; text: Api.s(m.donnees.images || 0, "image") + " jointe" + (m.donnees.images > 1 ? "s" : ""); font.pixelSize: 12; color: Theme.discret }
                    }
                }
            }
            Row { id: envoi; visible: !!m.donnees.envoi; anchors { right: parent.right; top: bulle.bottom; topMargin: 4 } spacing: 6; height: 26; Icone { nom: m.donnees.envoi === "echec" ? "triangle-alert" : "upload"; taille: 14; couleur: m.donnees.envoi === "echec" ? Theme.erreur : Theme.discret; anchors.verticalCenter: parent.verticalCenter } Texte { text: m.donnees.envoi === "echec" ? "Non envoyé" : "En attente d'envoi"; font.pixelSize: 12; color: m.donnees.envoi === "echec" ? Theme.erreur : Theme.discret; anchors.verticalCenter: parent.verticalCenter } Bouton { visible: m.donnees.envoi === "echec"; petit: true; implicitHeight: 26; genre: "plat"; icone: "refresh"; tailleIcone: 13; text: "Réessayer"; onClicked: m.chat.renvoyer(m.donnees.uid) } }
            Etiquettes { id: et; anchors { right: parent.right; bottom: pd.top; bottomMargin: 2 } }
            Pied { id: pd; anchors { right: parent.right; bottom: parent.bottom } }
        }
    }
    Component {
        id: claude
        ColumnLayout {
            spacing: 14
            Repeater { model: m.donnees.blocs; delegate: Bloc { required property var modelData; required property int index; bloc: modelData; message: m; Layout.fillWidth: true; Layout.topMargin: modelData.t === "puce" && index > 0 && m.donnees.blocs[index - 1].t === "puce" ? -8 : 0 } }
            Etiquettes { Layout.fillWidth: true }
            Pied { Layout.preferredHeight: 26; Layout.topMargin: -6 }
        }
    }
    Component { id: usage; Texte { text: m.donnees.texte; font.pixelSize: 12; color: Theme.discret } }
    Component {
        id: agent
        Rectangle {
            id: ag
            property bool ouvert: false
            readonly property var d: m.donnees
            implicitHeight: ac.implicitHeight + 20; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait
            ColumnLayout {
                id: ac
                x: 14; y: 10; width: parent.width - 24; spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Rectangle { width: 6; height: 6; radius: 3; color: ag.d.arrete ? Theme.discret : ag.d.fini ? Theme.succes : Theme.discret; SequentialAnimation on opacity { running: !ag.d.fini; loops: Animation.Infinite; alwaysRunToEnd: true; NumberAnimation { to: 0.3; duration: 700 } NumberAnimation { to: 1; duration: 700 } } }
                    Icone { nom: "bot"; taille: 15 }
                    Texte { text: "Sous-agent"; font.pixelSize: 14; font.weight: Font.DemiBold }
                    Texte { text: ag.d.nom || ""; font.pixelSize: 14; Layout.fillWidth: true }
                    Texte { text: ag.d.statut || ""; font.pixelSize: 12; color: Theme.encre2 }
                    Bouton { petit: true; text: "Voir"; onClicked: m.vue.montrerAgent(ag.d.id) }
                }
                Bouton { petit: true; genre: "plat"; aGauche: true; icone: ag.ouvert ? "chevron-down" : "chevron-right"; tailleIcone: 13; text: "Consigne et résultat"; onClicked: ag.ouvert = !ag.ouvert }
                component Sortie: TextEdit { Layout.fillWidth: true; visible: ag.ouvert && text !== ""; readOnly: true; selectByMouse: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; font.family: Theme.mono; font.pixelSize: 12; color: Theme.encre2; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre }
                Sortie { text: ag.ouvert ? ag.d.consigne : ""; color: Theme.encre }
                Rectangle { visible: ag.ouvert; Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                Sortie { text: ag.ouvert && !(ag.d.rapport || []).length ? ag.d.resultat : "" }
                Repeater { model: ag.ouvert ? ag.d.rapport : []; delegate: Bloc { required property var modelData; bloc: modelData; message: m; Layout.fillWidth: true } }
            }
        }
    }
    Component {
        id: shell
        Rectangle {
            id: sh
            property bool ouvert: true
            readonly property var d: m.donnees
            implicitHeight: sc.implicitHeight; radius: 12; color: Theme.surface; border.width: 1; border.color: d.erreur ? Theme.teinte(Theme.erreur, 0.35) : Theme.trait; clip: true
            ColumnLayout {
                id: sc
                width: parent.width; spacing: 0
                RowLayout { spacing: 0; Resume { ouvert: sh.ouvert; nom: "Commande"; icone: "terminal"; cible: "$ " + sh.d.commande; fini: sh.d.fini; erreur: sh.d.erreur; onBasculer: sh.ouvert = !sh.ouvert } Texte { text: sh.d.statut; font.pixelSize: 12; color: Theme.discret; rightPadding: 14 } }
                Flickable {
                    visible: sh.ouvert && sh.d.sortie !== ""; Layout.fillWidth: true; Layout.margins: 12; Layout.topMargin: 4; implicitHeight: Math.min(so.implicitHeight, 320); contentHeight: so.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                    TextEdit { id: so; width: parent.width - 10; text: sh.d.sortie; readOnly: true; selectByMouse: true; textFormat: TextEdit.PlainText; wrapMode: TextEdit.WrapAnywhere; font.family: Theme.mono; font.pixelSize: 12; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre }
                }
                Bouton { visible: !sh.d.fini; petit: true; text: "Arrêter"; encre: Theme.erreur; Layout.leftMargin: 12; Layout.bottomMargin: 10; enabled: !!sh.d.run; onClicked: m.chat.arreterCommande(sh.d.run) }
            }
        }
    }
    Component { id: outils; Outils { outils: m.donnees.outils || []; message: m } }
    Component {
        id: note
        Rectangle {
            readonly property color teinte: m.donnees.niveau === "error" ? Theme.erreur : m.donnees.niveau === "warning" ? Theme.attente : Theme.discret
            implicitHeight: Math.max(nt.implicitHeight, na.height) + 20; radius: 8; color: Theme.teinte(teinte, 0.1)
            Texte { id: nt; x: 14; width: parent.width - 28 - (na.visible ? na.width + 12 : 0); anchors.verticalCenter: parent.verticalCenter; text: m.donnees.texte || ""; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; color: m.donnees.niveau === "info" ? Theme.encre2 : Theme.encre }
            Row { id: na; visible: (m.donnees.actions || []).length > 0; spacing: 8; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter } Repeater { model: m.donnees.actions || []; delegate: Bouton { required property string modelData; petit: true; text: modelData === "compacter" ? "Compacter" : "Nouvelle session"; onClicked: modelData === "compacter" ? m.chat.envoyerTexte("/compact") : fen.nouvelle(m.chat.cwd, "", m.chat.machine) } } }
        }
    }
    Component {
        id: separateur
        Item {
            implicitHeight: 36
            Rectangle { anchors { left: parent.left; right: st.left; rightMargin: 12; verticalCenter: parent.verticalCenter } height: 1; color: Theme.trait }
            Texte { id: st; anchors.centerIn: parent; width: Math.min(implicitWidth, parent.width - 60); text: m.donnees.texte; font.pixelSize: 12; color: Theme.discret }
            Rectangle { anchors { right: parent.right; left: st.right; leftMargin: 12; verticalCenter: parent.verticalCenter } height: 1; color: Theme.trait }
        }
    }
    Component {
        id: permission
        Rectangle {
            implicitHeight: pc.implicitHeight + 32; radius: 12; color: Theme.sombre ? Theme.surface2 : Theme.surface; border.width: 1; border.color: Theme.teinte(Theme.attente, 0.5)
            ColumnLayout {
                id: pc
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 } spacing: 12
                Row { spacing: 8; Rectangle { width: 8; height: 8; radius: 4; color: Theme.attente; anchors.verticalCenter: parent.verticalCenter } Texte { text: (m.donnees.agent ? "Un sous-agent" : "Claude") + " demande : " + m.donnees.nom; font.weight: Font.DemiBold } }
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
