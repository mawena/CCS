import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: fen
    width: 1360; height: 860; minimumWidth: 860; minimumHeight: 560
    visible: true; title: (attente ? "(" + attente + ") " : "") + (pages.find(p => p[0] === page) || ["", "", ""])[2] + " · CCS"
    color: Theme.fond
    property string page: "accueil"
    property bool repli: false
    property int attente: 0
    property var quota: null
    readonly property var pages: [
        ["accueil", "house", "Accueil"], ["sessions", "messages", "Sessions"], ["recherche", "search", "Recherche"],
        ["reseau", "globe", "Réseau"], ["fichiers", "folder", "Fichiers"], ["comptes", "users", "Comptes"],
        ["projets", "git-branch", "Projets"], ["journal", "activity", "Journal"], ["reglages", "settings", "Réglages"]]

    function aller(nom) { page = nom }
    function ouvrirConversation(c) { page = "sessions"; pont.ouvrir(c.cwd, c.session_id || "", c.title || "", "{}") }
    function nouvelle(dossier, texte) { page = "sessions"; feuilleNouvelle.demander(dossier || "", texte || "") }
    function dire(texte, niveau) { avis.montrer(texte, niveau || "info") }

    Component.onCompleted: {
        Theme.choix = pont.pref("theme", "auto"); repli = pont.pref("repli", "") === "1"
        const g = pont.pref("taille", "").split("x"); if (g.length === 2) { width = +g[0]; height = +g[1] }
        page = pont.pref("page", "accueil")
    }
    onPageChanged: pont.garder("page", page)
    onClosing: pont.garder("taille", width + "x" + height)

    function lireQuota() { Api.appel("quota.brief", {}, (r, e) => { quota = e ? null : r }) }
    function compter() { let n = 0; for (const c of pont.discussions) if (c.etat === "permission") n++; attente = n }
    Timer { interval: 60000; running: true; repeat: true; onTriggered: fen.lireQuota() }
    Timer { id: bientot; interval: 300; onTriggered: fen.compter() }
    Timer { interval: 20000; running: pont.etat === "pret"; repeat: true; onTriggered: pont.synchroniser() }
    Connections {
        target: pont
        function onEtatChange() { if (pont.etat === "pret") fen.lireQuota() }
        function onChatsChange() { bientot.restart() }
        function onEvenement(nom, d) { if (nom === "chat.event") bientot.restart() }
        function onToast(texte, niveau) { avis.montrer(texte, niveau) }
        function onOuvert(chat) { fen.page = "sessions" }
    }
    Shortcut { sequence: "Ctrl+K"; onActivated: fen.page = "recherche" }
    Shortcut { sequence: "Ctrl+N"; onActivated: fen.nouvelle() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: fen.close() }
    Shortcut { sequence: "F11"; onActivated: fen.visibility = fen.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen }

    RowLayout {
        anchors.fill: parent; spacing: 0
        // ---- barre latérale -------------------------------------------------------------
        Rectangle {
            Layout.fillHeight: true; Layout.preferredWidth: fen.repli ? 68 : 248
            Behavior on Layout.preferredWidth { NumberAnimation { duration: Theme.duree; easing.type: Easing.OutCubic } }
            color: Theme.sombre ? "#1c1c1f" : Theme.surface; clip: true
            Rectangle { anchors { right: parent.right; top: parent.top; bottom: parent.bottom } width: 1; color: Theme.trait }
            ColumnLayout {
                anchors { fill: parent; margins: 12 } spacing: 12
                RowLayout {
                    Layout.fillWidth: true; Layout.preferredHeight: 48; spacing: 8
                    Image { visible: !fen.repli; source: logo; sourceSize: Qt.size(56, 56); Layout.preferredWidth: 28; Layout.preferredHeight: 28; Layout.leftMargin: 4 }
                    Texte { visible: !fen.repli; text: "CCS"; font.family: Theme.titre; font.pixelSize: 22; font.weight: Font.Bold; font.letterSpacing: -0.6; Layout.fillWidth: true }
                    Bouton { genre: "plat"; icone: "panel-left"; tailleIcone: 18; bulle: fen.repli ? "Déplier le menu" : "Réduire le menu"; onClicked: { fen.repli = !fen.repli; pont.garder("repli", fen.repli ? "1" : "") } }
                }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 40; radius: 8; color: Theme.surface; border.width: 1; border.color: Theme.trait
                    HoverHandler { id: sr; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: fen.page = "recherche" }
                    Icone { nom: "search"; taille: 16; x: fen.repli ? 14 : 12; anchors.verticalCenter: parent.verticalCenter }
                    Texte { visible: !fen.repli; x: 36; anchors.verticalCenter: parent.verticalCenter; text: "Rechercher…"; font.pixelSize: Theme.sm; color: sr.hovered ? Theme.encre : Theme.encre2 }
                    Rectangle {
                        visible: !fen.repli; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } width: 54; height: 20; radius: 4; color: Theme.surface2; border.width: 1; border.color: Theme.trait
                        Texte { anchors.centerIn: parent; text: "Ctrl K"; font.family: Theme.mono; font.pixelSize: 11; color: Theme.encre2 }
                    }
                }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 2; model: fen.pages; boundsBehavior: Flickable.StopAtBounds
                    delegate: Item {
                        id: nav
                        required property var modelData
                        readonly property bool actif: fen.page === modelData[0]
                        width: ListView.view.width; height: 42
                        Rectangle { anchors.fill: parent; radius: 8; color: nav.actif ? Theme.surface2 : ns.hovered ? Theme.doux : "transparent" }
                        Rectangle { visible: nav.actif; x: 0; y: 9; width: 3; height: 24; radius: 2; color: Theme.encre }
                        Icone { nom: nav.modelData[1]; taille: 20; x: 12; anchors.verticalCenter: parent.verticalCenter; couleur: nav.actif || ns.hovered ? Theme.encre : Theme.encre2 }
                        Texte { visible: !fen.repli; x: 44; anchors.verticalCenter: parent.verticalCenter; text: nav.modelData[2]; color: nav.actif || ns.hovered ? Theme.encre : Theme.encre2; font.weight: nav.actif ? Font.DemiBold : Font.Normal }
                        Rectangle {
                            visible: nav.modelData[0] === "sessions" && fen.attente > 0; anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            width: Math.max(20, nb.implicitWidth + 12); height: 20; radius: 10; color: Theme.attente
                            Texte { id: nb; anchors.centerIn: parent; text: fen.attente; color: Theme.sombre ? "#111113" : "#ffffff"; font.pixelSize: 12; font.weight: Font.Bold }
                        }
                        HoverHandler { id: ns; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: fen.page = nav.modelData[0] }
                        Accessible.role: Accessible.PageTab; Accessible.name: modelData[2]
                        ToolTip.visible: fen.repli && ns.hovered; ToolTip.text: modelData[2]
                    }
                }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
                Bouton {
                    Layout.fillWidth: true; implicitHeight: 40; genre: "plat"; aGauche: true; icone: pont.source === "local" || pont.machine ? "monitor" : "cloud"
                    text: fen.repli ? "" : pont.sourceNom; bulle: "Changer de machine"; onClicked: feuilleMachines.montrer()
                }
                Column {
                    visible: fen.quota !== null; Layout.fillWidth: true; spacing: 6; bottomPadding: 6
                    Repeater {
                        model: fen.quota ? [["5 h", fen.quota.session], ["Sem.", fen.quota.week]].filter(x => x[1]) : []
                        delegate: Item {
                            id: q
                            required property var modelData
                            readonly property real pct: Math.round(modelData[1].percent)
                            readonly property color teinte: pct >= 95 ? Theme.erreur : pct >= 80 ? Theme.attente : Theme.succes
                            width: parent.width; height: 34
                            Anneau { x: 12; anchors.verticalCenter: parent.verticalCenter; part: q.pct / 100; couleur: q.teinte }
                            Column {
                                visible: !fen.repli; x: 46; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 100
                                Texte { text: q.modelData[0]; font.pixelSize: 12; font.weight: Font.Medium }
                                Texte { text: String(q.modelData[1].reset || "").replace(/^réinitialisation\s*/, ""); font.pixelSize: 11; color: Theme.discret; width: parent.width }
                            }
                            Texte { visible: !fen.repli; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: q.pct + " %"; font.pixelSize: 12; font.weight: Font.DemiBold; color: q.pct >= 80 ? q.teinte : Theme.encre }
                        }
                    }
                    TapHandler { onTapped: fen.page = "comptes" }
                }
            }
        }
        // ---- contenu -----------------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
            Rectangle {
                visible: pont.etat === "coupe" || pont.etat === "refuse"; Layout.fillWidth: true; Layout.preferredHeight: 40
                color: Theme.teinte(pont.etat === "refuse" ? Theme.erreur : Theme.attente, 0.16)
                Texte { anchors.centerIn: parent; font.pixelSize: Theme.sm; text: pont.etat === "refuse" ? pont.sourceNom + " refuse l'accès : ajoute de nouveau ce serveur (menu des machines)." : "Connexion à " + pont.sourceNom + " perdue : reconnexion…" }
            }
            Item {
                Layout.fillWidth: true; Layout.fillHeight: true
                Repeater {
                    model: fen.pages
                    delegate: Loader {
                        required property var modelData
                        readonly property bool la: fen.page === modelData[0]
                        property bool vu: false
                        onLaChanged: if (la) vu = true
                        Component.onCompleted: if (la) vu = true
                        anchors.fill: parent; visible: la; active: vu
                        source: vu ? "Page" + modelData[0].charAt(0).toUpperCase() + modelData[0].slice(1) + ".qml" : ""
                    }
                }
            }
        }
    }
    NouvelleSession { id: feuilleNouvelle }
    Machines { id: feuilleMachines }
    Rectangle {
        id: avis
        property string texte: ""; property string niveau: "info"
        function montrer(t, n) { texte = t; niveau = n; opacity = 1; fin.restart() }
        z: 100; opacity: 0; visible: opacity > 0
        anchors { bottom: parent.bottom; horizontalCenter: parent.horizontalCenter; bottomMargin: 28 }
        width: Math.min(at.implicitWidth + 52, fen.width - 80); height: at.implicitHeight + 24; radius: 12; color: Theme.surface2; border.width: 1; border.color: Theme.traitFort
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Rectangle { x: 16; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: avis.niveau === "error" ? Theme.erreur : avis.niveau === "warning" ? Theme.attente : Theme.succes }
        Texte { id: at; x: 34; anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, fen.width - 132); text: avis.texte; font.pixelSize: Theme.sm; wrapMode: Text.Wrap }
        Timer { id: fin; interval: avis.niveau === "error" ? 7000 : 3500; onTriggered: avis.opacity = 0 }
        TapHandler { onTapped: avis.opacity = 0 }
    }
}
