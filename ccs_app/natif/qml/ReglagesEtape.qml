import QtQuick
import QtQuick.Layouts

// Une étape de la première configuration : en-tête cliquable, corps quand elle est ouverte.
ComptesCarte {
    id: c
    property var etape: ({})
    property int numero: 1
    property bool ouverte: false
    property string code: ""
    property string erreur: ""
    signal basculer()
    signal passer(bool oui)
    readonly property var etats: ({ fait: ["circle-check", "Prêt"], a_faire: ["circle", "À faire"], attente: ["circle-dot", "En attente de ton accord"], passee: ["circle", "Passée"] })
    readonly property var st: etats[etape.etat] || etats.a_faire
    readonly property bool outils: etape.id === "outils" || etape.id === "bureau"
    function terminal(titre, commande) { pont.ouvrirTerminal(pont.machine, "~", titre, commande ? JSON.stringify(commande) : "") }
    function claude() {
        const n = nom.text.trim() || "perso"
        erreur = /^[A-Za-z0-9_-]{1,32}$/.test(n) ? "" : "Nom : lettres, chiffres, - et _ seulement."
        if (!erreur) terminal(n, "ccs add")
    }
    Item {
        Layout.fillWidth: true; implicitHeight: tete.implicitHeight
        activeFocusOnTab: true; Keys.onReturnPressed: c.basculer()
        Accessible.role: Accessible.Button; Accessible.name: c.numero + ". " + c.etape.titre
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: c.basculer() }
        RowLayout {
            id: tete
            width: parent.width; spacing: 12
            Icone { nom: c.st[0]; taille: 20; couleur: c.etape.etat === "fait" ? Theme.succes : c.etape.etat === "attente" ? Theme.attente : Theme.encre2 }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Texte { text: c.numero + ". " + c.etape.titre; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ComptesNote { text: c.etape.detail || "" }
            }
            Texte { text: c.etape.facultative && c.etape.etat === "a_faire" ? "Facultatif" : c.st[1]; font.pixelSize: Theme.sm; color: Theme.encre2 }
        }
    }
    ColumnLayout {
        visible: c.ouverte; Layout.fillWidth: true; Layout.leftMargin: 32; spacing: 10
        ComptesNote { visible: c.etape.id === "compte"; text: "Un terminal s'ouvre : suis le lien de connexion, puis colle le code affiché par le site." }
        GridLayout {
            visible: c.etape.id === "compte"; Layout.fillWidth: true; columns: c.width >= 700 ? 2 : 1; columnSpacing: 12; rowSpacing: 12
            ComptesCarte {
                Layout.preferredWidth: 1; Layout.fillHeight: true
                Texte { text: "Claude"; font.weight: Font.DemiBold }
                ComptesNote { text: "Abonnement Pro, Max ou Team. Donne-lui un nom court." }
                RowLayout { Layout.fillWidth: true; spacing: 8
                    Champ { id: nom; Layout.fillWidth: true; implicitHeight: 36; maximumLength: 32; placeholderText: "perso"; Accessible.name: "Nom du compte Claude"; onAccepted: c.claude() }
                    Bouton { petit: true; genre: "primaire"; text: "Se connecter"; onClicked: c.claude() } }
                ComptesNote { visible: c.erreur !== ""; text: c.erreur; color: Theme.erreur }
            }
            ComptesCarte {
                Layout.preferredWidth: 1; Layout.fillHeight: true
                Texte { text: "Codex"; font.weight: Font.DemiBold }
                ComptesNote { text: "Abonnement ChatGPT. Le terminal affiche un lien et un code." }
                Bouton { petit: true; text: "Se connecter"; onClicked: c.terminal("Codex", "codex login") }
                Item { Layout.fillHeight: true }
            }
        }
        ColumnLayout {
            visible: c.etape.id === "reseau" && !!c.etape.code; spacing: 2
            ComptesNote { text: "Code à comparer" }
            Texte { text: c.etape.code || ""; font.family: Theme.mono; font.pixelSize: Theme.xl; font.weight: Font.DemiBold }
        }
        Repeater {
            model: c.outils || c.etape.id === "reseau" ? c.etape.commandes || [] : []
            delegate: ColumnLayout {
                required property var modelData
                Layout.fillWidth: true; spacing: 4
                Texte { visible: !!modelData.nom; text: modelData.nom || ""; font.pixelSize: Theme.sm; font.weight: Font.DemiBold }
                ComptesNote { visible: !!modelData.detail; text: modelData.detail || "" }
                ComptesCommande { visible: !!modelData.commande; commande: modelData.commande || "" }
            }
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Bouton { visible: (c.outils || c.etape.id === "reseau") && (c.etape.commandes || []).length > 0; petit: true; icone: "terminal"; text: "Ouvrir un terminal ici"; onClicked: c.terminal("Terminal", "") }
            Bouton { visible: c.etape.id === "reseau" && c.etape.etat === "fait"; petit: true; text: "Voir le réseau"; onClicked: fen.aller("reseau") }
            Bouton { visible: !c.outils && c.etape.id !== "compte" && c.etape.id !== "reseau"; petit: true; genre: "primaire"; text: "Ouvrir les sessions"; onClicked: fen.aller("sessions") }
            Bouton { visible: !!c.etape.facultative && c.etape.etat !== "fait"; petit: true; genre: "plat"; text: c.etape.etat === "passee" ? "Reprendre cette étape" : "Passer cette étape"; onClicked: c.passer(c.etape.etat !== "passee") }
        }
    }
}
