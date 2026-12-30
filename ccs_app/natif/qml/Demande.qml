import QtQuick
import QtQuick.Layouts

// Confirmation, saisie d'un texte ou choix (confirmSheet, promptSheet et choiceSheet du web).
// Par `fen.confirmer`, `fen.demander` et `fen.choisir`.
Feuille {
    id: d
    property var o: ({})
    property string mode: "confirme"
    property var suite: null
    property string echec: ""
    property bool attente: false
    titre: o.titre || ""; large: 460
    function poser(genre, options, cb) { mode = genre; o = options; suite = cb; echec = ""; attente = false; champ.text = options.valeur || ""; champ.echoMode = options.secret ? 2 : 0; open(); if (genre === "texte") { champ.forceActiveFocus(); champ.selectAll() } else if (genre === "confirme") oui.forceActiveFocus() }
    // `verifier(texte, (erreur, valeur) => …)` : la feuille reste ouverte tant que c'est refusé.
    function valider() {
        if (attente) return
        if (mode === "confirme") { close(); suite(); return }
        const v = champ.text
        if (!o.verifier) { close(); suite(v); return }
        attente = true; o.verifier(v, (err, r) => { attente = false; if (err) { echec = err; return } close(); suite(r === undefined ? v : r) })
    }
    onClosed: champ.text = ""
    Texte { visible: !!d.o.corps; text: d.o.corps || ""; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: Theme.sm; color: Theme.encre2; Layout.fillWidth: true }
    Texte { visible: d.mode === "texte" && !!d.o.libelle; text: d.o.libelle || ""; font.pixelSize: Theme.sm; color: Theme.encre2 }
    Champ { id: champ; visible: d.mode === "texte"; Layout.fillWidth: true; placeholderText: d.o.exemple || ""; maximumLength: d.o.max || 4000; onAccepted: d.valider() }
    Flow {
        visible: d.mode === "choix"; Layout.fillWidth: true; spacing: 8
        Repeater { model: d.mode === "choix" ? d.o.choix : []; delegate: Bouton { required property var modelData; text: modelData.label; genre: modelData.primaire ? "primaire" : modelData.danger ? "danger" : ""; onClicked: { d.close(); d.suite(modelData.value) } } }
    }
    Texte { visible: d.echec !== ""; text: d.echec; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
    boutons: [ Bouton { genre: "plat"; text: "Annuler"; onClicked: d.close() }, Bouton { id: oui; visible: d.mode !== "choix"; enabled: !d.attente; genre: d.o.danger ? "danger" : "primaire"; text: d.attente ? "Un instant…" : d.o.bouton || "Confirmer"; onClicked: d.valider() } ]
}
