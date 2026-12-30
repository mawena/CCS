import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T

// Sous-onglet Pilotage (web/pilotage.js) : clavier et souris d'un PC en même temps. Ctrl+Alt+Q rend la main.
ColumnLayout {
    id: p
    spacing: 16
    property var capture: moteur.item
    property bool complet: true
    property real vitesse: 1
    property string vers: ""
    readonly property bool actif: !!capture && capture.actif
    readonly property bool possible: !!capture && capture.completPossible
    readonly property string nomCible: cible.machine ? cible.machine.label || cible.machine.device : ""
    readonly property string titre: actif ? "Vous pilotez " + nomCible : !capture ? "Capture indisponible dans cette version" : nomCible ? "Cliquer pour piloter " + nomCible : "Aucun PC à piloter"
    readonly property string aide: !capture ? "Mettez ccs-natif à jour." : actif ? (capture.verrou ? "Toutes les touches partent vers ce PC. Ctrl + Alt + Q pour quitter." : "Ctrl + Alt + Q ou Échap pour quitter.")
        : complet && possible ? "Plein écran, toutes les touches capturées, même Super et Alt+Tab. Ctrl + Alt + Q pour quitter." : "Clavier et souris ensemble. Ctrl + Alt + Q ou Échap pour quitter."

    function demarrer() {
        if (!capture || actif || !cible.cible) return
        vers = cible.cible
        capture.demarrer(fen, !!(cible.machine && cible.machine.raw), complet && possible, vitesse)
    }
    Component.onCompleted: {
        complet = Api.memoire("ccs.pilotage.complet", "oui") !== "non"
        const v = parseFloat(Api.memoire("ccs.pilotage.vitesse", 1)); vitesse = isFinite(v) ? Math.min(3, Math.max(0.5, v)) : 1
    }
    Component.onDestruction: if (capture) capture.arreter()
    onVisibleChanged: if (!visible && capture) capture.arreter()
    Loader { id: moteur; source: "ReseauCapture.qml"; visible: false }
    Connections {
        target: p.capture
        ignoreUnknownSignals: true
        function onEnvoi(events) { cible.envoyer(JSON.parse(events), p.vers) }
        function onEchec(texte) { fen.dire("Capture impossible : " + texte, "error") }
    }

    Carte {
        ReseauTitre { icone: "keyboard"; text: "Clavier et souris" }
        ReseauCible {
            id: cible
            Layout.bottomMargin: 12
            // Le PC visé a disparu ou changé pendant la capture : ne jamais envoyer les frappes ailleurs.
            onChangee: c => { if (p.actif && c !== p.vers) { p.capture.arreter(); fen.dire("Pilotage arrêté : le PC n'est plus annoncé.", "error") } }
        }
        ReseauNote { visible: !!cible.machine && !cible.machine.raw; text: "Ce PC a une version de CCS plus ancienne : Super seul et les touches maintenues n'y passent pas. Mettez-y ccs-desktop à jour." }
        Rectangle {
            id: surface
            Layout.fillWidth: true; Layout.preferredHeight: Math.max(260, Math.min(560, fen.height * 0.48)); radius: 16; color: Theme.surface2
            border.width: p.actif || activeFocus ? 2 : 1; border.color: p.actif ? Theme.accent : Theme.traitFort
            enabled: cible.cible !== "" && !!p.capture; opacity: enabled ? 1 : 0.45
            activeFocusOnTab: true
            Accessible.role: Accessible.Button; Accessible.name: "Piloter le PC : clavier et souris. Ctrl+Alt+Q pour quitter"
            Keys.onReturnPressed: p.demarrer()
            Keys.onSpacePressed: p.demarrer()
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { surface.forceActiveFocus(); p.demarrer() } }
            ColumnLayout {
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 16 } spacing: 8
                Icone { nom: "keyboard"; taille: 28; Layout.alignment: Qt.AlignHCenter }
                Texte { text: p.titre; font.pixelSize: 18; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                Texte { text: p.aide; font.pixelSize: Theme.sm; color: Theme.encre2; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 12; spacing: 12
            Interrupteur { checked: p.complet && p.possible; enabled: p.possible && !p.actif; onToggled: { p.complet = checked; Api.retenir("ccs.pilotage.complet", checked ? "oui" : "non") } }
            ColumnLayout {
                spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 10
                Texte { text: "Capture complète"; font.weight: Font.DemiBold; font.pixelSize: Theme.sm }
                ReseauNote { text: !p.capture || p.possible ? "Plein écran : Super, Alt+Tab et Échap partent aussi vers le PC" : "Indisponible sous Wayland : le bureau garde Super et Alt+Tab" }
            }
            Texte { text: "Vitesse"; font.pixelSize: Theme.sm }
            ReseauCurseur { Layout.fillWidth: true; Layout.preferredWidth: 10; from: 0.5; to: 3; stepSize: 0.1; value: p.vitesse; Accessible.name: "Vitesse du pointeur"; onMoved: { p.vitesse = value; if (p.capture) p.capture.vitesse = value; Api.retenir("ccs.pilotage.vitesse", value) } }
            Texte { text: "×" + p.vitesse.toFixed(1); color: Theme.encre2; font.pixelSize: Theme.sm; Layout.preferredWidth: 40 }
        }
    }
    // Capture complète : la surface occupe tout l'écran, comme sur le web.
    Rectangle {
        parent: T.Overlay.overlay; anchors.fill: parent; z: 1000; color: Theme.fond
        visible: p.actif && p.capture.pleinEcran
        ColumnLayout {
            anchors.centerIn: parent; width: parent.width - 64; spacing: 8
            Icone { nom: "keyboard"; taille: 28; Layout.alignment: Qt.AlignHCenter }
            Texte { text: p.titre; font.pixelSize: 18; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
            Texte { text: p.aide; color: Theme.encre2; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
        }
    }
}
