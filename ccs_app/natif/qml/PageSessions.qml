import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: p
    property var donnees: null
    property string echec: ""
    property int nProjets: 12
    property int nConv: 20
    property string projet: ""            // dossier ouvert : ses conversations à droite
    property var courant: null            // chat affiché
    property bool liste: true
    readonly property bool etroit: width < 780
    onEtroitChanged: liste = !etroit          // petite fenêtre : le fil d'abord
    onCourantChanged: Qt.callLater(() => { const i = pont.discussions.indexOf(courant); if (i >= 0) onglets.positionViewAtIndex(i, ListView.Contain) })
    readonly property var projets: donnees ? tries((donnees.entries || []).filter(x => x.cwd), donnees.marks || {}) : []
    readonly property var conversations: donnees ? donnees.conversations || [] : []
    readonly property var ouvertes: pont.discussions.map(c => c.sessionId)
    function tries(l, m) { return [...l].sort((a, b) => ((m[b.cwd] || {}).pinned ? 1 : 0) - ((m[a.cwd] || {}).pinned ? 1 : 0)) }
    function afficher(chat) { courant = chat; if (chat) pont.suivre(chat) }
    function lire() {
        const q = cherche.text.trim()
        Api.appel("projects.list", q ? { query: q } : {}, (r, e) => { echec = e; if (!e && q === cherche.text.trim()) donnees = r })
    }
    Component.onCompleted: { if (pont.etat === "pret") lire(); if (!courant) afficher(pont.montre()) }
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections {
        target: pont
        function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") { p.courant = null; p.projet = ""; p.donnees = null } }
        function onOuvert(chat) { p.courant = chat; p.projet = "" }
        function onChatsChange() { if (p.courant && !pont.discussions.includes(p.courant)) p.courant = pont.discussions[0] || null; if (p.courant) pont.suivre(p.courant); else p.afficher(pont.montre()) }
    }
    Timer { id: frappe; interval: 250; onTriggered: { p.nProjets = 12; p.nConv = 20; p.lire() } }
    Timer { interval: 60000; repeat: true; running: p.visible && pont.etat === "pret"; onTriggered: p.lire() }

    RowLayout {
        anchors { fill: parent; margins: 12 } spacing: 12
        // ---- liste -------------------------------------------------------------------------
        Rectangle {
            visible: p.liste; Layout.fillHeight: true; Layout.preferredWidth: 320; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait
            Flickable {
                anchors { fill: parent; margins: 12; rightMargin: 4 } contentHeight: col.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
                Column {
                    id: col
                    width: parent.width - 10; spacing: 8
                    Bouton { width: parent.width; genre: "primaire"; text: "Nouvelle session"; onClicked: fen.nouvelle(p.projet) }
                    Champ { id: cherche; width: parent.width; placeholderText: "Rechercher une conversation"; onTextChanged: frappe.restart() }
                    Entete { visible: pont.discussions.length > 0; text: "En cours"; nombre: pont.discussions.length }
                    Repeater {
                        model: pont.discussions
                        delegate: Element {
                            required property var modelData
                            width: col.width; titre: modelData.titre; detail: modelData.etatTexte || "Au repos"; actif: p.courant === modelData && !p.projet
                            niveau: modelData.etat === "permission" ? "warn" : modelData.etat === "busy" || modelData.etat === "starting" ? "ok" : ""
                            fermable: true; onOuvrir: pont.montrer(modelData); onFermer: confirmer.demander(modelData)
                        }
                    }
                    Entete { text: "Projets"; nombre: p.projets.length }
                    Vide { width: parent.width; visible: !p.donnees; text: p.echec || "Lecture…" }
                    Repeater {
                        model: p.projets.slice(0, p.nProjets)
                        delegate: Item {
                            id: pr
                            required property var modelData
                            readonly property bool maison: modelData.name === "~"
                            width: col.width; height: 54
                            Rectangle { anchors.fill: parent; radius: 8; color: p.projet === pr.modelData.cwd ? Theme.surface2 : ps.hovered ? Theme.doux : "transparent" }
                            HoverHandler { id: ps; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: p.projet = pr.modelData.cwd }
                            Rectangle {
                                x: 8; width: 34; height: 34; radius: 8; anchors.verticalCenter: parent.verticalCenter; color: pr.maison ? Theme.surface2 : Api.teinteProjet(pr.modelData.name)
                                Texte { visible: !pr.maison; anchors.centerIn: parent; text: Api.initiales(pr.modelData.name); color: "#fff"; font.pixelSize: 12; font.weight: Font.Bold }
                                Icone { visible: pr.maison; anchors.centerIn: parent; nom: "house"; couleur: Theme.encre }
                            }
                            Texte { x: 54; y: 8; width: parent.width - 54 - (ps.hovered ? 44 : 8); text: pr.modelData.name; font.weight: Font.DemiBold; elide: /^~?\//.test(text) ? Text.ElideLeft : Text.ElideRight }
                            Row {
                                x: 54; y: 30; spacing: 8
                                Row { spacing: 4; Icone { nom: "message"; taille: 12; anchors.verticalCenter: parent.verticalCenter } Texte { text: pr.modelData.total || 0; font.pixelSize: 12; color: Theme.encre2 } }
                                Row { visible: pr.modelData.open > 0; spacing: 5; Rectangle { width: 7; height: 7; radius: 4; color: Theme.succes; anchors.verticalCenter: parent.verticalCenter } Texte { text: Api.s(pr.modelData.open, "ouverte"); font.pixelSize: 12 } }
                                Icone { visible: !!((p.donnees.marks || {})[pr.modelData.cwd] || {}).pinned; nom: "pin"; taille: 12 }
                                Icone { visible: !!((p.donnees.marks || {})[pr.modelData.cwd] || {}).important; nom: "star"; taille: 12; couleur: Theme.attente }
                            }
                            Bouton { visible: ps.hovered && pr.modelData.exists; petit: true; genre: "plat"; icone: "plus"; tailleIcone: 18; bulle: "Nouveau chat"; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter } onClicked: fen.nouvelle(pr.modelData.cwd) }
                        }
                    }
                    Bouton { visible: p.projets.length > p.nProjets; width: parent.width; petit: true; genre: "plat"; text: "Voir plus de projets (" + (p.projets.length - p.nProjets) + ")"; onClicked: p.nProjets += 30 }
                    Entete { text: "Conversations récentes"; nombre: p.conversations.length }
                    Repeater {
                        model: p.conversations.slice(0, p.nConv)
                        delegate: Element {
                            required property var modelData
                            width: col.width; titre: modelData.title || modelData.first_prompt || "Sans titre"; detail: Api.court(modelData.cwd) + " · " + Api.quand(modelData.updated_at)
                            niveau: p.ouvertes.includes(modelData.session_id) ? "ok" : ""; onOuvrir: pont.ouvrir(modelData.cwd, modelData.session_id, modelData.title || "", "{}")
                        }
                    }
                    Bouton { visible: p.conversations.length > p.nConv; width: parent.width; petit: true; genre: "plat"; text: "Voir plus de conversations (" + (p.conversations.length - p.nConv) + ")"; onClicked: p.nConv += 40 }
                }
            }
        }
        // ---- scène --------------------------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
            ColumnLayout {
                anchors { fill: parent; margins: 1 } spacing: 0
                RowLayout {
                    Layout.fillWidth: true; Layout.fillHeight: false; Layout.preferredHeight: 44; Layout.leftMargin: 6; Layout.rightMargin: 6; spacing: 4
                    Bouton { petit: true; genre: "plat"; icone: "panel-left"; tailleIcone: 18; bulle: p.liste ? "Masquer la liste" : "Afficher la liste"; onClicked: p.liste = !p.liste }
                    ListView {
                        id: onglets
                        Layout.fillWidth: true; Layout.fillHeight: true; orientation: ListView.Horizontal; clip: true; spacing: 2; model: pont.discussions; boundsBehavior: Flickable.StopAtBounds
                        delegate: Item {
                            id: og
                            required property var modelData
                            readonly property bool la: p.courant === modelData && !p.projet
                            width: Math.min(ot.implicitWidth + 62, 220); height: ListView.view.height
                            Rectangle { anchors { fill: parent; topMargin: 6; bottomMargin: 6 } radius: 8; color: og.la ? Theme.surface2 : os.hovered ? Theme.doux : "transparent" }
                            Rectangle { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 7; height: 7; radius: 4; color: Theme.etat(og.modelData.etat === "permission" ? "warn" : og.modelData.etat === "busy" ? "ok" : "") }
                            Texte { id: ot; x: 24; width: parent.width - 54; anchors.verticalCenter: parent.verticalCenter; text: og.modelData.titre; font.pixelSize: 13; color: og.la ? Theme.encre : Theme.encre2; font.weight: og.la ? Font.DemiBold : Font.Normal }
                            HoverHandler { id: os; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: pont.montrer(og.modelData) }
                            TapHandler { acceptedButtons: Qt.MiddleButton; onTapped: confirmer.demander(og.modelData) }
                            Bouton { petit: true; implicitWidth: 24; implicitHeight: 24; genre: "plat"; icone: "x"; tailleIcone: 14; bulle: "Fermer"; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter } onClicked: confirmer.demander(og.modelData) }
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
                Item {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    Repeater {
                        model: pont.discussions
                        delegate: Loader {
                            required property var modelData
                            readonly property bool la: p.courant === modelData && !p.projet
                            property bool vu: false
                            onLaChanged: if (la) vu = true
                            Component.onCompleted: if (la) vu = true
                            anchors.fill: parent; visible: la; active: vu
                            sourceComponent: Component { Chat { chat: modelData; affiche: la } }
                        }
                    }
                    ProjetConversations { anchors.fill: parent; visible: p.projet !== ""; dossier: p.projet; marques: p.donnees ? p.donnees.marks || {} : {}; onFermer: p.projet = ""; onChange: p.lire() }
                    ColumnLayout {
                        visible: !p.courant && !p.projet; anchors.centerIn: parent; spacing: 12
                        Texte { text: "Aucun chat ouvert. Choisis un projet ou une conversation."; color: Theme.discret; font.pixelSize: Theme.sm }
                        Bouton { genre: "primaire"; text: "Nouvelle session"; Layout.alignment: Qt.AlignHCenter; onClicked: fen.nouvelle() }
                    }
                }
            }
        }
    }
    Feuille {
        id: confirmer
        property var chat: null
        function demander(c) { chat = c; if (c.etat === "busy" || c.etat === "permission") open(); else pont.fermer(c) }
        titre: "Fermer ce chat ?"; large: 440
        Texte { text: "Claude travaille encore : son travail en cours sera arrêté. La conversation reste dans la liste."; wrapMode: Text.Wrap; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
        boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: confirmer.close() }, Bouton { genre: "danger"; text: "Fermer le chat"; onClicked: { confirmer.close(); pont.fermer(confirmer.chat) } } ]
    }
}
