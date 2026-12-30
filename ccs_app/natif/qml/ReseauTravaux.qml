import QtQuick
import QtQuick.Layouts

// Commandes lancées sur les machines (web/calcul.js) : liste, journal, arrêt.
ColumnLayout {
    id: t
    property var page: null
    readonly property var enCours: page.travaux.filter(j => f.actifs.includes(j.state))
    readonly property var finis: page.travaux.filter(j => !f.actifs.includes(j.state))
    spacing: 8
    ReseauFormat { id: f }

    function arreter(j) {
        const court = j.state === "running" || j.state === "sending", pg = page
        fen.confirmer({ titre: "Arrêter ce travail ?", corps: court ? "« " + j.text + " » sera arrêtée sur " + (j.machine || "la machine") + "." : "« " + j.text + " » ne sera pas lancée.", bouton: "Arrêter", danger: true },
            () => pg.api.appel("machines.stop", { id: j.id }, (r, e) => { if (e) { fen.dire(e, "error"); return } fen.dire("Travail arrêté."); pg.lireCalcul() }))
    }
    function voir(j) { journal.travail = j; journal.texte = "Chargement…"; journal.open(); journal.lire() }

    Vide { visible: !t.page.travauxLus; text: "Chargement…" }
    RowLayout {
        visible: t.page.echecTravaux !== ""; Layout.fillWidth: true
        ReseauNote { text: t.page.echecTravaux; color: Theme.erreur }
        Bouton { petit: true; text: "Réessayer"; onClicked: t.page.lireCalcul() }
    }
    Vide { visible: t.page.travauxLus && !t.page.echecTravaux && !t.page.travaux.length; text: "Aucune commande lancée pour l'instant." }
    Repeater {
        model: t.page.echecTravaux || !t.page.travaux.length ? [] : [{ titre: "En cours et à venir (" + t.enCours.length + ")", l: t.enCours }, ...(t.finis.length ? [{ titre: "Finis (" + t.finis.length + ")", l: t.finis }] : [])]
        delegate: ColumnLayout {
            id: g
            required property var modelData
            Layout.fillWidth: true; spacing: 8
            Texte { text: g.modelData.titre; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true }
            ReseauNote { visible: !g.modelData.l.length; text: "Rien en cours." }
            Repeater {
                model: g.modelData.l
                delegate: Rectangle {
                    id: l
                    required property var modelData
                    readonly property bool actif: f.actifs.includes(modelData.state)
                    readonly property color teinte: modelData.state === "failed" || (modelData.state === "done" && modelData.code) ? Theme.erreur : modelData.state === "done" ? Theme.succes : modelData.state === "waiting" || modelData.state === "scheduled" ? Theme.attente : Theme.encre2
                    Layout.fillWidth: true; implicitHeight: lc.implicitHeight + 24; radius: 8; color: Theme.surface; border.width: 1; border.color: actif ? Theme.traitFort : Theme.trait
                    ColumnLayout {
                        id: lc
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 } spacing: 6
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            Texte { text: l.modelData.text; font.family: Theme.mono; font.pixelSize: 13; Layout.fillWidth: true }
                            Rectangle { implicitWidth: et.implicitWidth + 16; implicitHeight: 20; radius: 10; color: Theme.teinte(l.teinte, 0.14); border.width: 1; border.color: Theme.teinte(l.teinte, 0.3)
                                Texte { id: et; anchors.centerIn: parent; text: f.etatsTravaux[l.modelData.state] || l.modelData.state; font.pixelSize: 12; font.weight: Font.DemiBold; color: l.teinte } }
                        }
                        ReseauNote { text: f.ligneTravail(l.modelData); font.pixelSize: 13 }
                        ReseauNote { visible: !!l.modelData.why; text: l.modelData.why || ""; color: Theme.attente; font.pixelSize: 13 }
                        RowLayout {
                            spacing: 8
                            Bouton { petit: true; text: "Journal"; onClicked: t.voir(l.modelData) }
                            Bouton { visible: l.actif; petit: true; genre: "danger"; text: "Arrêter"; onClicked: t.arreter(l.modelData) }
                        }
                    }
                }
            }
        }
    }
    Feuille {
        id: journal
        property var travail: ({})
        property string texte: ""
        readonly property var frais: t.page.travaux.find(x => x.id === travail.id) || null
        titre: "Journal"; large: 640
        function lire() {
            const id = travail.id
            page.api.appel("machines.log", { id: id, tail: 20000 }, (r, e) => { if (travail.id === id) texte = e ? e : r.text || "Pas encore de journal." })
        }
        Timer { interval: 3000; running: journal.visible; repeat: true; onTriggered: journal.lire() }
        Texte { text: journal.travail.text || ""; font.family: Theme.mono; font.pixelSize: 14; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; Layout.fillWidth: true }
        ReseauNote { text: journal.frais ? (f.etatsTravaux[journal.frais.state] || journal.frais.state) + " · " + f.ligneTravail(journal.frais) : journal.travail.id !== undefined ? f.ligneTravail(journal.travail) : "" }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(jt.implicitHeight + 24, 360); radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.trait; clip: true
            Flickable {
                id: df
                anchors { fill: parent; margins: 12 } contentHeight: jt.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                property bool auBout: true
                onMovementEnded: auBout = contentY >= contentHeight - height - 24
                onContentHeightChanged: if (auBout) contentY = Math.max(0, contentHeight - height)
                TextEdit { id: jt; width: df.width; text: journal.texte; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre; font.family: Theme.mono; font.pixelSize: 12 }
            }
        }
        boutons: [ Bouton { text: "Fermer"; onClicked: journal.close() } ]
    }
}
