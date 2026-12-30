import QtQuick
import QtQuick.Layouts

// Secours Ricochet (réglages du relais), replié en bas de la page.
Carte {
    id: s
    property var page: null
    property bool ouvert: false
    property string echec: ""
    property bool occupe: false

    function enregistrer() {
        const r = page.reglages
        echec = ""
        const params = {}
        if (adresse.text.trim() !== (r.relay || "")) params.relay = adresse.text.trim()
        if (jeton.text) params.token = jeton.text
        jeton.text = ""
        if (!Object.keys(params).length) { fen.dire("Rien à changer."); return }
        occupe = true
        page.api.appel("machines.configure", params, (v, e) => {
            occupe = false
            delete params.token
            if (e) { echec = e; return }
            fen.dire("Enregistré.")
            page.lireRelais(() => page.lireCalcul())
        })
    }
    Connections { target: s.page; function onReglagesChanged() { if (!adresse.activeFocus) adresse.text = s.page.reglages ? s.page.reglages.relay || "" : "" } }

    Item {
        Layout.fillWidth: true; implicitHeight: 32
        activeFocusOnTab: true
        Accessible.role: Accessible.Button; Accessible.name: "Secours Ricochet"
        Keys.onReturnPressed: s.ouvert = !s.ouvert
        Keys.onSpacePressed: s.ouvert = !s.ouvert
        RowLayout { anchors.fill: parent; spacing: 8
            ReseauTitre { icone: "life-buoy"; text: "Secours Ricochet"; Layout.bottomMargin: 0 }
            Icone { nom: s.ouvert ? "chevron-up" : "chevron-down"; taille: 16 } }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: s.ouvert = !s.ouvert }
    }
    ColumnLayout {
        visible: s.ouvert; Layout.fillWidth: true; Layout.topMargin: 8; spacing: 8
        RowLayout {
            visible: s.page.echecRelais !== ""; Layout.fillWidth: true
            ReseauNote { text: s.page.echecRelais; color: Theme.erreur }
            Bouton { petit: true; text: "Réessayer"; onClicked: s.page.lireRelais() }
        }
        Vide { visible: !s.page.reglages && !s.page.echecRelais; text: "Chargement…" }
        ColumnLayout {
            visible: !!s.page.reglages && !s.page.echecRelais; Layout.fillWidth: true; spacing: 8
            ReseauNote { visible: s.page.message !== ""; text: s.page.message; color: s.page.configure ? Theme.erreur : Theme.discret }
            ReseauNote { text: "Le réseau maillé passe d'abord ; Ricochet prend le relais quand il ne joint pas une machine." }
            Texte { text: "Adresse du relais"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            Champ { id: adresse; Layout.fillWidth: true; placeholderText: "https://ricochet.exemple"; onAccepted: s.enregistrer() }
            Texte { text: "Jeton"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            Champ { id: jeton; Layout.fillWidth: true; echoMode: TextInput.Password; placeholderText: s.page.reglages && s.page.reglages.token_set ? "laisser vide pour le garder" : "jeton du relais"; onAccepted: s.enregistrer(); Accessible.name: "Jeton" }
            ReseauNote { text: s.page.reglages && s.page.reglages.token_set ? "Jeton enregistré." : "Aucun jeton."; color: s.page.reglages && s.page.reglages.token_set ? Theme.succes : Theme.discret }
            ReseauNote { visible: s.echec !== ""; text: s.echec; color: Theme.erreur }
            ReseauNote { text: s.page.reglages ? "Fichier : " + String(s.page.reglages.path || "").replace(/^\/home\/[^\/]+/, "~") + " · limite par défaut : " + (s.page.reglages.default_limit === undefined || s.page.reglages.default_limit === null ? 2 : s.page.reglages.default_limit) + " travaux à la fois par machine." : "" }
            Bouton { genre: "primaire"; text: "Enregistrer"; enabled: !s.occupe; Layout.alignment: Qt.AlignRight; onClicked: s.enregistrer() }
        }
    }
    onVisibleChanged: if (!visible) jeton.text = ""
}
