import QtQuick
import QtQuick.Layouts

// Sous-onglet Bureaux (web/bureaux.js) : choix de la machine. L'affichage du bureau est fait ailleurs.
ColumnLayout {
    id: b
    property var api: appels
    ReseauAppel { id: appels }
    spacing: 16
    signal ouvrirBureau(string nom)
    property bool lecture: true
    property string echec: ""
    property var prets: []
    property var sans: []
    property var eteints: []
    readonly property string installer: "curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- gnome-web-desktop"

    function classer(etat, bureaux) {
        const out = { prets: [], sans: [], eteints: [] }
        for (const d of [etat.self, ...(etat.peers || [])]) {
            if (!d || d.os !== "linux" || !/^[a-z0-9][a-z0-9-]{0,62}$/.test(d.name)) continue
            if (!d.online) out.eteints.push(d)
            else if (bureaux[d.name]) out.prets.push(Object.assign({}, d, { bureau: bureaux[d.name] }))
            else out.sans.push(d)
        }
        return out
    }
    function lire() {
        lecture = true; echec = ""
        appels.appel("network.status", {}, (etat, e) => {
            if (e) { lecture = false; echec = e; return }
            appels.http("GET", "/api/bureaux", null, (r, e2) => {
                lecture = false
                if (e2) { echec = e2; return }
                const c = classer(etat, r.bureaux || {})
                prets = c.prets; sans = c.sans; eteints = c.eteints
            })
        })
    }
    Component.onCompleted: lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") b.lire() } }

    Vide { visible: b.lecture; text: "Recherche des bureaux…" }
    Carte {
        visible: !b.lecture && b.echec !== ""
        ReseauNote { text: b.echec; color: Theme.erreur }
        Bouton { petit: true; text: "Réessayer"; onClicked: b.lire() }
    }
    ColumnLayout {
        visible: !b.lecture && !b.echec; Layout.fillWidth: true; spacing: 12
        RowLayout {
            Layout.fillWidth: true
            ReseauTitre { icone: "monitor"; text: "Bureaux des machines"; Layout.bottomMargin: 0 }
            Bouton { petit: true; genre: "plat"; text: "Actualiser"; onClicked: b.lire() }
        }
        ReseauNote { visible: !b.prets.length; text: "Aucune machine allumée n'a encore GNOME-WEB." }
        GridLayout {
            id: grille
            readonly property int n: Math.max(1, Math.floor((b.width + 12) / 292))
            readonly property real large: (b.width - (n - 1) * 12) / n
            Layout.fillWidth: true; columns: n; columnSpacing: 12; rowSpacing: 12
            Repeater {
                model: b.prets
                delegate: Rectangle {
                    id: c
                    required property var modelData
                    Layout.preferredWidth: grille.large; Layout.maximumWidth: grille.large; implicitHeight: 100; radius: 12
                    color: s.hovered ? Theme.surface2 : Theme.surface; border.width: activeFocus ? 2 : 1; border.color: activeFocus ? Theme.discret : Theme.trait
                    activeFocusOnTab: true
                    Accessible.role: Accessible.Button; Accessible.name: "Ouvrir le bureau de " + modelData.name
                    Keys.onReturnPressed: b.ouvrirBureau(modelData.name)
                    HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: b.ouvrirBureau(c.modelData.name) }
                    RowLayout {
                        anchors { fill: parent; margins: 16 } spacing: 12
                        Icone { nom: "monitor"; taille: 24; couleur: Theme.encre }
                        ColumnLayout {
                            spacing: 2; Layout.fillWidth: true
                            Texte { text: c.modelData.name; font.weight: Font.DemiBold; Layout.fillWidth: true }
                            Texte { text: c.modelData.bureau.systeme || ""; font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true }
                            Texte { text: c.modelData.bureau.ecran_reel ? "Bureau séparé ou écran de la machine" : "Bureau séparé"; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                        }
                        Texte { text: "Ouvrir"; font.pixelSize: Theme.sm; font.weight: Font.DemiBold }
                    }
                }
            }
        }
        Carte {
            visible: b.sans.length > 0
            Texte { text: "À équiper"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.bottomMargin: 6 }
            ReseauNote { text: "Sans bureau web : " + b.sans.map(d => d.name).join(", ") + ". À lancer dans un terminal de la machine :"; Layout.bottomMargin: 8 }
            ReseauCode { texte: b.installer; dit: "Commande copiée." }
        }
        ReseauNote { visible: b.eteints.length > 0; text: "Hors ligne : " + b.eteints.map(d => d.name).join(", ") + "." }
    }
}
