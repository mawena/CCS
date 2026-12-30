import QtQuick
import QtQuick.Layouts

// Première configuration guidée (premiers-pas.js) : étapes relues sur la machine toutes les 5 s.
// Une seule est ouverte, celle qui reste à faire.
ColumnLayout {
    id: c
    property var d: null
    property string vu: ""
    property var ouverte: null             // étape choisie à la main ; sinon, celle qui reste à faire
    property string echec: ""
    signal quitter()
    Layout.fillWidth: true; spacing: 12
    readonly property string active: ouverte !== null ? ouverte : d ? d.courante || "" : ""
    readonly property int faites: d ? d.etapes.filter(e => e.etat === "fait").length : 0
    readonly property string avancement: !d ? "" : !d.reste ? (faites === d.etapes.length ? "Tout est prêt." : "Tout ce qui est nécessaire est prêt.")
        : faites + " étape" + (faites > 1 ? "s" : "") + " sur " + d.etapes.length + " prête" + (faites > 1 ? "s" : "") + "."

    function afficher(r, force) {
        const cle = JSON.stringify(r)
        if (cle === vu && !force) return
        // étape réglée pendant qu'on la regardait : la suivante s'ouvre
        if (d && d.courante !== r.courante && !force) ouverte = null
        vu = cle; d = r
    }
    function relire(premier) {
        Api.appel("setup.state", premier ? { opened: true } : {}, (r, e) => {
            if (e) { if (premier) echec = e; return }
            echec = ""; afficher(r, false)
        })
    }
    function passer(id, oui) {
        Api.appel("setup.skip", { step: id, skipped: oui }, (r, e) => { if (e) { fen.dire(e, "error"); return } ouverte = null; afficher(r, true) })
    }
    function terminer() { Api.appel("setup.done", {}, (r, e) => { if (e) { fen.dire(e, "error"); return } quitter(); fen.aller("accueil") }) }
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") { ouverte = null; relire(true) }
    Timer { interval: 5000; repeat: true; running: c.visible && !!pont && pont.etat === "pret" && !!c.d; onTriggered: c.relire(false) }

    ComptesNote { visible: !c.d && !c.echec; text: "Vérification de la machine…" }
    ComptesEtat { visible: !c.d && c.echec !== ""; texte: c.echec; erreur: true; onReessayer: c.relire(true) }
    ComptesNote { visible: !!c.d; text: c.avancement }
    Rectangle {
        visible: !!c.d; Layout.fillWidth: true; implicitHeight: 8; radius: 4; color: Theme.doux
        Rectangle { width: parent.width * (c.d && c.d.etapes.length ? (c.d.etapes.length - c.d.reste) / c.d.etapes.length : 0); height: 8; radius: 4; color: Theme.accent }
        Accessible.role: Accessible.ProgressBar; Accessible.name: "Avancement"
    }
    Repeater {
        model: c.d ? c.d.etapes : []
        delegate: ReglagesEtape {
            required property var modelData
            required property int index
            etape: modelData; numero: index + 1; ouverte: modelData.id === c.active; border.color: ouverte ? Theme.traitFort : Theme.trait
            onBasculer: c.ouverte = ouverte ? "" : modelData.id
            onPasser: oui => c.passer(modelData.id, oui)
        }
    }
    RowLayout {
        visible: !!c.d; spacing: 12
        Bouton { genre: c.d && c.d.reste ? "" : "primaire"; text: c.d && c.d.reste ? "Finir plus tard" : "Terminer"; onClicked: c.terminer() }
        ComptesNote { visible: !!c.d && c.d.reste > 0; text: "Tu retrouveras l'assistant dans les Réglages." }
    }
}
