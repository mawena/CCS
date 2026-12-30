import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T

// Demande d'ouverture du coffre ou de valeur (`coffre.ask`), au premier plan (CoffreWatch du web).
Item {
    id: v
    property var demande: null
    property bool envoi: false
    property string souci: ""
    property string reste: ""
    property int gen: 0
    CoffreOutils { id: o }

    function lireDemande(d) {
        const t = x => typeof x === "string" ? x.trim() : ""
        const id = d ? t(d.id) : ""
        if (!id) return null
        const valeur = d.type === "valeur" && t(d.nom) !== ""
        return { id: id, noms: Array.isArray(d.noms) ? d.noms.map(t).filter(x => x) : [], valeur: valeur, nom: t(d.nom), source: t(d.source), entree: t(d.entree), note: t(d.note),
            commande: t(d.commande) || "Une commande", jusque: o.echeance(d.expires_at !== undefined && d.expires_at !== null ? d.expires_at : d.expire_a, 300000) }
    }
    function montrer(a) {
        // une autre demande ne reprend jamais ce qui était tapé pour la précédente
        champ.text = ""; ident.text = ""
        demande = a; souci = ""; envoi = false; compter()
        feuille.open(); champ.forceActiveFocus()
        const w = v.Window.window
        if (w) { w.raise(); w.requestActivate(); w.alert(0) }
    }
    function fermer() { champ.text = ""; ident.text = ""; demande = null; envoi = false; feuille.close() }
    function raz() { gen += 1; fermer() }
    function relire() {
        const g = gen
        Api.appel("coffre.status", {}, (r, e) => {
            if (e || g !== gen) return
            const a = lireDemande(r.demande)
            if (a && (!demande || demande.id !== a.id)) montrer(a)
            else if (!a && demande && !envoi) fermer()
        })
    }
    function compter() {
        if (!demande) return
        const ms = demande.jusque - Date.now()
        if (ms <= 0) { fermer(); return }
        reste = "Expire dans " + o.horloge(ms)
    }
    function repondre(refus) {
        const a = demande
        if (!a || envoi) return
        const saisi = champ.text
        champ.text = ""
        if (!refus && !saisi) { souci = a.valeur ? "Saisis la valeur." : "Saisis le mot de passe maître."; return }
        const g = gen
        const suite = (r, e) => {
            if (g !== gen || demande !== a) return
            envoi = false
            if (e) { souci = e; return }
            if (r.ok === false) { souci = o.erreur(r.error); return }
            if (!refus) fen.dire(a.valeur ? "Rangé dans le coffre." : "Coffre ouvert.")
            fermer()
        }
        envoi = true; souci = ""
        if (refus) o.secret("coffre.refuser", { id: a.id }, suite)
        else if (a.valeur) o.secret("coffre.fournir", { id: a.id, valeur: saisi, identifiant: ident.text.trim() }, suite)
        else o.secret("coffre.ouvrir", { maitre: saisi, id: a.id }, suite)
    }

    Component.onCompleted: if (pont.etat === "pret" && !pont.machine) relire()
    Connections {
        target: pont
        function onEtatChange() { if (pont.etat === "pret" && !pont.machine) v.relire() }
        function onSourceChange() { v.raz() }
        function onEvenement(nom, d) {
            if (nom === "coffre.ask") { const a = v.lireDemande(JSON.parse(d)); if (a) v.montrer(a) }
            else if (nom === "coffre.resolved") { if (v.demande && String(JSON.parse(d).id || "").trim() === v.demande.id) v.fermer() }
            else if (nom === "reconnected" || nom === "machines.ready") v.relire()
        }
    }
    Timer { interval: 1000; repeat: true; running: !!v.demande; onTriggered: v.compter() }

    Popup {
        id: feuille
        parent: T.Overlay.overlay; anchors.centerIn: parent; z: 40
        modal: true; focus: true; closePolicy: Popup.NoAutoClose; padding: 24
        width: parent ? Math.min(480, parent.width - 48) : 480
        T.Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.5) }
        background: Rectangle { radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Layout.fillWidth: true; spacing: 12
                Rectangle { implicitWidth: 36; implicitHeight: 36; radius: 18; color: Theme.surface2; Layout.alignment: Qt.AlignTop; Icone { anchors.centerIn: parent; nom: "lock"; couleur: Theme.encre } }
                Texte {
                    text: !v.demande ? "" : v.demande.valeur ? "Valeur de « " + v.demande.nom + " » demandée" : v.demande.commande + " demande : " + (v.demande.noms.join(", ") || "le coffre")
                    font.weight: Font.DemiBold; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true
                }
            }
            Rectangle {
                visible: !!(v.demande && v.demande.valeur); Layout.fillWidth: true; implicitHeight: Math.min(cmd.implicitHeight + 24, 120); radius: 8; color: Theme.surface2; clip: true
                Texte { id: cmd; x: 12; y: 12; width: parent.width - 24; text: v.demande ? v.demande.commande : ""; font.family: Theme.mono; font.pixelSize: 13; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
            }
            Texte {
                visible: !!(v.demande && v.demande.valeur); Layout.fillWidth: true; font.pixelSize: Theme.sm; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone
                text: !v.demande ? "" : (v.demande.source.startsWith("cli:") ? "Demande venue de " + v.demande.source.slice(4) + ". " : "") + (v.demande.note ? "Motif : " + v.demande.note + ". " : "")
                    + "La valeur sera rangée dans le coffre (" + o.type(v.demande.entree) + ") et les commandes qui la demandent s'en serviront."
            }
            Texte { text: v.reste; font.pixelSize: Theme.sm; color: Theme.encre2 }
            CoffreSecret {
                id: champ; Layout.fillWidth: true; enabled: !v.envoi
                placeholderText: v.demande && v.demande.valeur ? "Valeur de « " + v.demande.nom + " »" : "Mot de passe maître"
                Accessible.name: placeholderText
                onAccepted: v.repondre(false)
            }
            Champ { id: ident; visible: !!(v.demande && v.demande.valeur); Layout.fillWidth: true; enabled: !v.envoi; placeholderText: "Identifiant (facultatif)"; onAccepted: v.repondre(false) }
            Texte { visible: v.souci !== ""; text: v.souci; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            RowLayout {
                Layout.alignment: Qt.AlignRight; spacing: 8
                Bouton { text: "Refuser"; enabled: !v.envoi; onClicked: v.repondre(true) }
                Bouton { genre: "primaire"; text: v.demande && v.demande.valeur ? "Ranger" : "Ouvrir"; enabled: !v.envoi; onClicked: v.repondre(false) }
            }
        }
    }
}
