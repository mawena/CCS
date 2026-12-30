import QtQuick
import QtQuick.Layouts

// Moteur local (Atelier), section de Santé ; cachée si le serveur ne la connaît pas ou la refuse.
Carte {
    id: m
    property var api: appels
    ReseauAppel { id: appels }
    property var etat: null
    property var reglages: ({})
    property bool lecture: false
    property bool essai: false
    property string sortie: ""
    property bool rate: false
    visible: etat !== null; pleine: true
    function valeur(chemin) { return chemin.split(".").reduce((x, k) => x ? x[k] : undefined, reglages) }
    function lire(dit) {
        lecture = true
        appels.appel("moteur_local.etat", {}, (r, e) => {
            if (e) { lecture = false; if (dit) fen.dire(e, "error"); return }
            appels.appel("settings.get", {}, (s, e2) => { lecture = false; reglages = e2 ? {} : s.settings || {}; etat = r })
        })
    }
    function garder(chemin, v, champ) {
        appels.appel("settings.set", { path: chemin, value: v }, (r, e) => {
            if (e) { erreur.text = e; return }
            erreur.text = ""; fen.dire("Enregistré.")
        })
    }
    function essayer() {
        essai = true; sortie = ""
        appels.appel("moteur_local.essai", { texte: texte.text }, (r, e) => {
            essai = false
            if (e) { fen.dire(e || "Essai impossible.", "error"); return }
            rate = !r.ok; sortie = r.ok ? r.reponse + "\n(" + r.latence_ms + " ms)" : "Échec : " + r.erreur
        })
    }
    Component.onCompleted: lire(false)
    Connections { target: pont; function onSourceChange() { m.etat = null } }

    RowLayout {
        Layout.fillWidth: true; Layout.bottomMargin: 8
        Texte { text: "Moteur local (Atelier)"; font.family: Theme.titre; font.pixelSize: Theme.lg; font.weight: Font.DemiBold; Layout.fillWidth: true }
        Bouton { petit: true; text: "Actualiser"; enabled: !m.lecture; onClicked: m.lire(true) }
    }
    ColumnLayout {
        Layout.fillWidth: true; spacing: 10
        Texte {
            text: !m.etat ? "" : !m.etat.joignable ? "Injoignable" : "Joignable" + [m.etat.modele ? "modèle " + m.etat.modele : "", m.etat.latence_ms !== null && m.etat.latence_ms !== undefined ? m.etat.latence_ms + " ms" : ""].filter(x => x).map((x, i) => (i ? " · " : " · ") + x).join("")
            color: m.etat && m.etat.joignable ? Theme.succes : Theme.erreur; font.weight: Font.DemiBold
        }
        ColumnLayout {
            visible: !!m.etat && !m.etat.joignable; Layout.fillWidth: true; spacing: 6
            ReseauNote { text: m.etat ? m.etat.erreur || "Aucune réponse." : "" }
            Texte { text: "Atelier sert des modèles open source derrière une API compatible OpenAI. Pour l'installer sur cette machine :"; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            ReseauCommande { text: "sudo atelier install" }
            ReseauCommande { text: "atelier model pull <modèle>" }
            ReseauNote { text: "Puis renseigne l'adresse ci-dessous si ce n'est pas celle par défaut." }
        }
        RowLayout {
            spacing: 10
            Interrupteur {
                checked: !!m.valeur("moteur_local.actif")
                onToggled: { const v = checked; appels.appel("settings.set", { path: "moteur_local.actif", value: v }, (r, e) => { if (e) { erreur.text = e; checked = !v } else { erreur.text = ""; fen.dire("Enregistré.") } }) }
            }
            Texte { text: "Utiliser le moteur local"; font.pixelSize: Theme.sm }
        }
        ReseauNote { text: "Pour les petites tâches seulement : message de commit, résumé d'une fiche, secours quand les comptes sont épuisés. Jamais pour Claude Code." }
        Texte { text: "Adresse de l'API"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
        Champ { Layout.fillWidth: true; text: m.valeur("moteur_local.url") || ""; onEditingFinished: if (text !== (m.valeur("moteur_local.url") || "")) m.garder("moteur_local.url", text) }
        Texte { text: "Modèle"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
        Champ { Layout.fillWidth: true; text: m.valeur("moteur_local.modele") || ""; onEditingFinished: if (text !== (m.valeur("moteur_local.modele") || "")) m.garder("moteur_local.modele", text) }
        ReseauNote { id: erreur; visible: text !== ""; color: Theme.erreur }
        ReseauNote { text: m.etat && m.etat.cle ? "Une clé d'API est enregistrée sur le serveur." : "Sans clé d'API. Si Atelier en exige une, mets-la dans ~/.config/ccs/moteur-local-cle (droits 600)." }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Champ { id: texte; Layout.fillWidth: true; placeholderText: "Texte d'essai (facultatif)" }
            Bouton { petit: true; text: "Essayer"; enabled: !m.essai && !!m.etat && m.etat.joignable; onClicked: m.essayer() }
        }
        ReseauCommande { visible: m.sortie !== ""; text: m.sortie }
    }
}
