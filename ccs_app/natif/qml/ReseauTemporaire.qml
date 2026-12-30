import QtQuick
import QtQuick.Layouts

// Sous-onglet Temporaire (web/temporaire.js) : une machine entre dans le réseau tant que la page est ouverte.
ColumnLayout {
    id: t
    spacing: 16
    ReseauAppel { id: appels }
    property var acces: null                     // { id, name, ligne }
    property var lu: ({ state: "waiting" })
    property string fin: ""
    property bool occupe: false
    readonly property string origine: /^https?:/.test(pont.source) ? pont.source.replace(/\/+$/, "") : ""

    function creer() {
        const n = nom.text.trim()
        if (n && !/^[a-z0-9][a-z0-9-]{0,62}$/.test(n)) { fen.dire("Nom : lettres minuscules, chiffres et tirets.", "error"); return }
        if (!origine) { fen.dire("Choisis un serveur CCS : la commande en a besoin.", "error"); return }
        occupe = true
        const v = appels.vie, A = Api
        A.appel("network.temp_start", n ? { name: n } : {}, (r, e) => {
            if (v.fini) { if (!e) A.appel("network.temp_stop", { id: r.id }); return }     // page quittée entre-temps
            occupe = false
            if (e) { fen.dire(e, "error"); return }
            fin = ""
            lu = { state: "waiting", name: r.name }
            acces = { id: r.id, name: r.name, ligne: "curl -fsSL " + origine + "/temporaire.sh | sudo sh -s -- " + r.key + " " + r.name }
        })
    }
    function accueil(message) { acces = null; fin = message || ""; lu = { state: "waiting" } }
    function verifier() {
        if (!acces) return
        const id = acces.id
        appels.appel("network.temp_state", { id: id }, (e, err) => {
            if (err || !acces || acces.id !== id) return          // coupure : nouvel essai
            if (e.state === "expired") accueil("Commande expirée sans avoir servi : crée-en une autre.")
            else if (e.state === "ended") accueil("Accès terminé : la machine a quitté le réseau.")
            else lu = e
        })
    }
    function quitter() {
        const nomM = lu.name || acces.name, attente = lu.state === "waiting"
        const faire = () => {
            if (!acces) return
            occupe = true
            appels.appel("network.temp_stop", { id: acces.id }, (r, e) => { occupe = false; if (e) fen.dire(e, "error"); else accueil(attente ? "" : nomM + " a quitté le réseau.") })
        }
        if (attente) faire(); else fen.confirmer({ titre: "Retirer " + nomM + " du réseau ?", danger: true, bouton: "Retirer", corps: "La machine perd l'accès tout de suite." }, faire)
    }
    Timer { interval: 3000; running: !!t.acces; repeat: true; onTriggered: t.verifier() }
    Connections { target: pont; function onEvenement(n, d) { if (n === "reconnected") t.verifier() } }
    Component.onDestruction: if (acces) Api.appel("network.temp_stop", { id: acces.id })

    Carte {
        ReseauTitre { icone: "plug"; text: "Accès temporaire" }
        ColumnLayout {
            visible: !t.acces; Layout.fillWidth: true; spacing: 10
            Texte { visible: t.fin !== ""; text: t.fin; font.weight: Font.Medium; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Texte { text: "Ajoute une machine Linux au réseau maillé le temps que cette page reste ouverte. Rien n'est installé dessus."; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                Champ { id: nom; Layout.fillWidth: true; placeholderText: "nom (facultatif) : pc-salon"; maximumLength: 63; onAccepted: t.creer(); Accessible.name: "Nom de la machine" }
                Bouton { genre: "primaire"; icone: "key"; text: "Créer la commande"; enabled: !t.occupe; onClicked: t.creer() }
            }
            ReseauNote { text: "La machine pourra joindre tous tes appareils du réseau : fais-le seulement sur une machine de confiance. Elle ne reçoit pas tes comptes." }
        }
        ColumnLayout {
            visible: !!t.acces; Layout.fillWidth: true; spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Texte { text: t.lu.name || (t.acces ? t.acces.name : ""); font.weight: Font.DemiBold; Layout.fillWidth: true }
                ReseauEtat { texte: t.lu.state === "online" ? "Connectée" : t.lu.state === "offline" ? "Ne répond plus" : "En attente"; niveau: t.lu.state === "online" ? "ok" : t.lu.state === "waiting" ? "warn" : "danger" }
            }
            Texte { visible: t.lu.state === "waiting"; text: "Colle cette ligne dans un terminal de la machine (valable 10 minutes, une seule machine) :"; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            ReseauCode { visible: t.lu.state === "waiting"; texte: t.acces ? t.acces.ligne : "" }
            RowLayout {
                visible: t.lu.state !== "waiting"; spacing: 6
                Texte { text: t.lu.ip || "—"; font.family: Theme.mono }
                Bouton { visible: !!t.lu.ip; petit: true; genre: "plat"; icone: "copy"; tailleIcone: 15; bulle: "Copier l'adresse"; onClicked: { pont.copier(t.lu.ip); fen.dire("Copié.") } }
            }
            ReseauNote { text: "Garde cette page ouverte : la quitter retire la machine du réseau." }
            Bouton { petit: true; icone: "trash"; encre: Theme.erreur; text: t.lu.state === "waiting" ? "Annuler" : "Retirer maintenant"; enabled: !t.occupe; onClicked: t.quitter() }
        }
    }
}
