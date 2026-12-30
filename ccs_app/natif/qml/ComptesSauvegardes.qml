import QtQuick
import QtQuick.Layouts

// Sauvegardes chiffrées de CCS. Les phrases de passe sont vidées dès l'envoi et jamais gardées.
ComptesCarte {
    id: c
    property bool superAdmin: false
    property var r: null
    property string echec: ""
    property string erreur: ""
    property bool refuse: false
    property bool occupe: false
    property string ouverte: ""          // sauvegarde dont on demande la phrase de passe
    property string msg: ""
    visible: superAdmin && !refuse
    ComptesOutils { id: o }
    function taille(n) { return n < 1024 ? n + " o" : n < 1048576 ? (n / 1024).toFixed(1) + " Ko" : (n / 1048576).toFixed(1) + " Mo" }
    function lire() {
        if (!superAdmin) return
        Api.appel("entretien.sauvegardes", {}, (v, e) => {
            if (e && /refus|réservé/i.test(e)) { refuse = true; return }
            refuse = false; echec = e; if (!e) r = v
        })
    }
    function faire() {
        erreur = ""
        if (p1.text.length < 8) { erreur = "La phrase de passe doit faire 8 caractères au moins."; p1.forceActiveFocus(); return }
        if (p1.text !== p2.text) { erreur = "Les deux phrases de passe sont différentes."; p2.forceActiveFocus(); return }
        const phrase = p1.text; p1.text = ""; p2.text = ""; occupe = true
        Api.appel("entretien.sauvegarder", { phrase: phrase }, (v, e) => {
            occupe = false
            if (e) { erreur = e; return }
            r = v; fen.dire("Sauvegarde faite : " + v.profils.length + " compte(s), " + v.fichiers.length + " fichier(s) de réglages.")
        })
    }
    function supprimer(s) {
        fen.confirmer({ titre: "Supprimer cette sauvegarde ?", corps: s.nom, bouton: "Supprimer", danger: true },
            () => Api.appel("entretien.supprimer", { nom: s.nom }, (v, e) => { if (e) fen.dire(e, "error"); else { r = v; fen.dire("Sauvegarde supprimée.") } }))
    }
    function ouvrir(nom, phrase) {
        msg = ""; occupe = true
        Api.appel("entretien.restaurer", { nom: nom, phrase: phrase }, (v, e) => {
            occupe = false
            if (e) { msg = e; return }
            const corps = ["Comptes : " + (v.profils.join(", ") || "aucun") + ".", "Réglages : " + (v.fichiers.join(", ") || "aucun") + ".",
                v.ecrase.length ? "Seront remplacés : " + v.ecrase.join(", ") + "." : "Rien d'existant ne sera remplacé."].join(" ")
            fen.confirmer({ titre: "Restaurer cette sauvegarde ?", corps: corps, bouton: "Restaurer", danger: v.ecrase.length > 0 },
                () => Api.appel("entretien.restaurer", { nom: nom, phrase: phrase, confirmer: true }, (x, e2) => { if (e2) msg = e2; else { ouverte = ""; fen.dire("Sauvegarde restaurée.") } }))
        })
    }
    Texte { text: "Sauvegarde de CCS"; font.weight: Font.DemiBold; Layout.fillWidth: true }
    ComptesNote { text: "Comptes Claude et réglages, chiffrés par une phrase de passe. Sans elle, la sauvegarde ne se relit pas : garde-la en lieu sûr." }
    Champ { id: p1; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: "Phrase de passe (8 car. min.)"; Accessible.name: placeholderText }
    RowLayout {
        Layout.fillWidth: true; spacing: 8
        Champ { id: p2; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: "Confirmation"; Accessible.name: "Confirmation"; onAccepted: c.faire() }
        Bouton { petit: true; text: "Sauvegarder maintenant"; enabled: !c.occupe; onClicked: c.faire() }
    }
    ComptesNote { visible: c.erreur !== ""; text: c.erreur; color: Theme.erreur }
    ComptesEtat { visible: c.echec !== ""; texte: c.echec; erreur: true; onReessayer: c.lire() }
    ComptesNote { visible: !!c.r && !(c.r.sauvegardes || []).length; text: "Aucune sauvegarde pour l'instant. Choisis une phrase de passe et lance la première." }
    Repeater {
        model: c.r ? c.r.sauvegardes || [] : []
        delegate: ColumnLayout {
            id: s
            required property var modelData
            Layout.fillWidth: true; spacing: 6
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Texte { text: o.dateHeure(s.modelData.at); font.pixelSize: Theme.sm; font.weight: Font.DemiBold }
                Texte { text: "· " + c.taille(s.modelData.taille) + " · " + o.depuis(s.modelData.at); font.pixelSize: Theme.sm; color: Theme.discret; Layout.fillWidth: true }
                Bouton { petit: true; text: "Restaurer"; onClicked: { c.msg = ""; c.ouverte = s.modelData.nom } }
                Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Supprimer"; bulle: ""; Accessible.name: "Supprimer " + s.modelData.nom; onClicked: c.supprimer(s.modelData) }
            }
            ColumnLayout {
                visible: c.ouverte === s.modelData.nom; Layout.fillWidth: true; spacing: 6
                onVisibleChanged: if (visible) phrase.forceActiveFocus(); else phrase.text = ""
                function aller() { const t = phrase.text; phrase.text = ""; if (t) c.ouvrir(s.modelData.nom, t) }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Champ { id: phrase; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: "Phrase de passe de cette sauvegarde"; Accessible.name: placeholderText; onAccepted: parent.parent.aller() }
                    Bouton { petit: true; text: "Ouvrir"; enabled: !c.occupe; onClicked: parent.parent.aller() }
                    Bouton { petit: true; genre: "plat"; text: "Annuler"; onClicked: c.ouverte = "" }
                }
                ComptesNote { visible: c.msg !== ""; text: c.msg; color: Theme.erreur }
            }
        }
    }
    ComptesNote { visible: !!(c.r && c.r.dossier); text: c.r && c.r.dossier ? "Dossier : " + c.r.dossier + " (les 20 plus récentes sont gardées)." : "" }
}
