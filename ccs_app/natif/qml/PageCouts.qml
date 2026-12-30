import QtQuick
import QtQuick.Layouts

// Coûts du mois (pages-couts.js) : tous les postes, montants fixes, alertes urgentes par SMS.
// Réservé au super-administrateur ; la clé de Relais reste sur le serveur.
Page {
    id: p
    property var releve: null
    property var relais: null
    property string echec: ""
    ComptesOutils { id: o }
    titre: "Coûts du mois"; sous: "Abonnements, Modal, API et Codemagic au même endroit."
    actions: Bouton { id: act; visible: !!p.releve; petit: true; text: "Actualiser"; onClicked: p.lire(true) }
    ListModel { id: abos }

    function lire(force) {
        act.enabled = false
        Api.appel("couts.mois", { refresh: !!force }, (d, e) => {
            if (e) { act.enabled = true; echec = /refus|réservé/i.test(e) ? "Réservé au super-administrateur." : e; releve = null; return }
            Api.appel("relais.etat", {}, (r, e2) => {
                act.enabled = true
                if (e2) { echec = e2; releve = null; return }
                echec = ""; relais = r; releve = d; remplir()
                if (force) fen.dire("Coûts à jour.")
            })
        })
    }
    function remplir() {
        abos.clear()
        for (const x of releve.postes.filter(x => x.id.startsWith("abo"))) abos.append({ nom: String(x.nom || ""), montant: String(x.montant ?? ""), devise: String(x.devise || "") })
        const poste = id => { const x = releve.postes.find(y => y.id === id); return x && x.usd !== null && x.usd !== undefined ? String(x.usd) : "" }
        cm.text = poste("codemagic"); an.text = poste("anthropic")
        url.text = relais.url || ""; num.text = relais.numero || ""
    }
    function nombre(t) { return Number(String(t).replace(",", ".")) }
    function appel(m, params, dit, suite) {
        Api.appel(m, params, (r, e) => { if (e) { fen.dire(e, "error"); return } if (dit) fen.dire(dit); if (suite) suite(r) })
    }
    function enregistrer() {
        const lignes = []
        for (let i = 0; i < abos.count; i++) {
            const a = abos.get(i)
            if (a.nom.trim() || a.montant) lignes.push({ nom: a.nom.trim(), montant: nombre(a.montant), devise: a.devise.trim().toUpperCase() || "USD" })
        }
        if (lignes.some(x => isNaN(x.montant)) || isNaN(nombre(cm.text || 0)) || isNaN(nombre(an.text || 0))) { fen.dire("Montant invalide.", "error"); return }
        appel("couts.config", { abonnements: lignes, codemagic: nombre(cm.text || 0), anthropic_api: nombre(an.text || 0) }, "Montants enregistrés.", () => p.lire())
    }
    Component.onCompleted: if (!!pont && pont.etat === "pret") lire()
    onVisibleChanged: if (visible && !!pont && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (!!pont && pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.releve = null } }

    ComptesNote { visible: !p.releve && !p.echec; text: "Relevé des coûts…" }
    ComptesEtat { visible: !p.releve && p.echec !== ""; texte: p.echec; erreur: true; onReessayer: p.lire() }

    ComptesCarte {
        visible: !!p.releve; ecart: 4
        ComptesNote { text: p.releve ? "Total de " + p.releve.mois : "" }
        Texte { text: p.releve ? o.montant(p.releve.total) : ""; font.family: Theme.titre; font.pixelSize: 40; font.weight: Font.DemiBold; Layout.fillWidth: true }
        ComptesNote { text: p.releve && p.releve.at ? "Relevé " + o.depuis(p.releve.at) + " · toutes les heures" : "Relevé en cours…" }
    }
    GridLayout {
        visible: !!p.releve; Layout.fillWidth: true; columnSpacing: 16; rowSpacing: 16
        columns: p.width - 96 >= 900 ? 2 : 1
        // ---- postes --------------------------------------------------------------------
        ComptesCarte {
            Layout.preferredWidth: 1.4; Layout.alignment: Qt.AlignTop
            Texte { text: "Par poste"; font.weight: Font.DemiBold; Layout.fillWidth: true }
            ComptesNote { visible: !!p.releve && !p.releve.postes.filter(x => !x.indicatif).some(x => x.usd !== null && x.usd !== undefined); color: Theme.encre2; text: "Rien de chiffré pour l'instant : ajoute tes abonnements ci-dessous, ou attends le premier relevé de Modal et d'OpenAI." }
            ComptesNote { visible: !!p.releve && !p.releve.postes.length; text: "Aucun poste." }
            Repeater {
                model: p.releve ? p.releve.postes : []
                delegate: CoutsPoste { required property var modelData; poste: modelData }
            }
            ComptesNote { text: "Limite de dépense de Modal : non exposée par la CLI (à lire sur modal.com/settings). Les dépenses Modal sont celles facturées après crédits." }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 16
            // ---- montants saisis ----------------------------------------------------------
            ComptesCarte {
                Texte { text: "Montants à saisir"; font.weight: Font.DemiBold; Layout.fillWidth: true }
                ComptesNote { text: "Abonnements (par mois) puis ce que Codemagic et l'API Anthropic ne donnent pas automatiquement (en dollars, ce mois-ci)." }
                Repeater {
                    model: abos
                    delegate: RowLayout {
                        id: ab
                        required property int index
                        required property string nom
                        required property string montant
                        required property string devise
                        Layout.fillWidth: true; spacing: 8
                        Champ { Layout.fillWidth: true; implicitHeight: 36; text: ab.nom; maximumLength: 60; placeholderText: "Claude Max, ChatGPT Plus…"; Accessible.name: "Nom de l'abonnement"; onTextEdited: abos.setProperty(ab.index, "nom", text) }
                        Champ { implicitWidth: 100; implicitHeight: 36; text: ab.montant; placeholderText: "Par mois"; Accessible.name: "Montant mensuel"; onTextEdited: abos.setProperty(ab.index, "montant", text) }
                        Champ { implicitWidth: 66; implicitHeight: 36; text: ab.devise; maximumLength: 5; placeholderText: "EUR"; Accessible.name: "Devise"; onTextEdited: abos.setProperty(ab.index, "devise", text) }
                        Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Retirer"; Accessible.name: "Retirer cet abonnement"; onClicked: abos.remove(ab.index) }
                    }
                }
                Bouton { petit: true; text: "Ajouter un abonnement"; onClicked: abos.append({ nom: "", montant: "", devise: "EUR" }) }
                ComptesNote { text: "Codemagic ce mois ($)" }
                Champ { id: cm; Layout.fillWidth: true; implicitHeight: 36; Accessible.name: "Codemagic du mois en dollars" }
                ComptesNote { text: "API Anthropic ce mois ($)" }
                Champ { id: an; Layout.fillWidth: true; implicitHeight: 36; Accessible.name: "API Anthropic du mois en dollars" }
                Bouton { genre: "primaire"; petit: true; text: "Enregistrer"; onClicked: p.enregistrer() }
            }
            // ---- alertes par SMS ---------------------------------------------------------
            ComptesCarte {
                id: sms
                function ranger(r) { if (r) { p.relais = r; url.text = r.url || ""; num.text = r.numero || "" } }
                function garder() {
                    const k = cle.text; cle.text = ""
                    if (!k.trim()) { fen.dire("Colle d'abord la clé.", "error"); return }
                    p.appel("relais.cle", { key: k }, "Clé enregistrée.", sms.ranger)
                }
                RowLayout { Layout.fillWidth: true; Texte { text: "Alertes urgentes par SMS"; font.weight: Font.DemiBold; Layout.fillWidth: true } ComptesPilule { texte: p.relais && p.relais.pret ? "Actif" : "Inactif"; genre: p.relais && p.relais.pret ? "done" : "" } }
                ComptesNote { text: "Seules les alertes urgentes partent par SMS, via ta passerelle Relais, au plus une fois chacune. Sans clé enregistrée, rien n'est envoyé." }
                ComptesNote { text: "Adresse de Relais" }
                Champ { id: url; Layout.fillWidth: true; implicitHeight: 36; Accessible.name: "Adresse de Relais" }
                ComptesNote { text: "Numéro à prévenir" }
                Champ { id: num; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "+228 90 12 34 56"; Accessible.name: "Numéro à prévenir" }
                Bouton { petit: true; text: "Enregistrer"; onClicked: p.appel("relais.config", { url: url.text.trim(), numero: num.text.trim() }, "Réglages enregistrés.", sms.ranger) }
                ComptesNote { text: p.relais && p.relais.cle ? "Clé d'appli : enregistrée" : "Clé d'appli : absente" }
                Champ { id: cle; Layout.fillWidth: true; implicitHeight: 36; echoMode: TextInput.Password; placeholderText: p.relais && p.relais.cle ? "Nouvelle clé (rl_app_…)" : "rl_app_…"; Accessible.name: "Clé d'appli Relais"; onAccepted: sms.garder() }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Bouton { petit: true; text: p.relais && p.relais.cle ? "Remplacer la clé" : "Enregistrer la clé"; onClicked: sms.garder() }
                    Bouton { visible: !!(p.relais && p.relais.cle); petit: true; genre: "plat"; encre: Theme.erreur; text: "Effacer"; onClicked: p.appel("relais.cle", { key: "" }, "Clé effacée.", sms.ranger) }
                    Bouton { visible: !!(p.relais && p.relais.pret); petit: true; genre: "plat"; text: "Envoyer un SMS d'essai"; onClicked: p.appel("relais.essai", {}, "", r => fen.dire(r.message, r.ok ? "info" : "error")) }
                }
            }
        }
    }
}
