import QtQuick
import QtQuick.Layouts

// Ajouter un appareil : PC Linux (lien Ricochet ou clé jetable), Android, iPhone.
ColumnLayout {
    id: a
    property var page: null
    property string onglet: "pc"
    property string ligne: ""                    // ligne d'inscription par clé jetable
    property var lien: null                      // réponse de machines.add
    property bool occupe: false
    property string echec: ""
    readonly property bool serveur: !!(page.st && page.st.server)
    spacing: 12

    function creerCle() {
        const n = nom.text.trim()
        if (n && !/^[a-z0-9][a-z0-9-]{0,62}$/.test(n)) { fen.dire("Nom : lettres minuscules, chiffres et tirets.", "error"); return }
        occupe = true
        page.api.appel("network.key", n ? { name: n } : {}, (r, e) => { occupe = false; if (e) { fen.dire(e, "error"); return } ligne = "sudo sh -c '" + r.linux.join(" && ") + "'" })
    }
    function creerLien() {
        echec = ""; lien = null
        const id = ident.text.trim(), user = compte.text.trim()
        if (!/^[A-Za-z0-9_\-]{1,64}$/.test(id)) { echec = "Identifiant : lettres, chiffres, - et _."; return }
        if (!/^[a-z_][a-z0-9_\-]{0,31}$/.test(user)) { echec = "Indique ton compte sur ce PC."; return }
        const params = { machine: id, user: user }
        if (affiche.text.trim()) params.name = affiche.text.trim()
        if (complet.checked) params.full = true
        occupe = true
        page.api.appel("machines.add", params, (r, e) => { occupe = false; if (e) { echec = e; return } ident.text = ""; affiche.text = ""; lien = r; page.lireCalcul() })
    }
    function valider() {
        const k = cle.text.trim()
        if (!k || occupe) return
        occupe = true
        page.api.appel("network.register", { key: k }, (r, e) => { occupe = false; if (e) { fen.dire(e, "error"); return } fen.dire(r.name + " ajouté au réseau."); cle.text = ""; page.lireEtat() })
    }

    Vide { visible: !a.page.st; text: "Chargement…" }
    ReseauNote { visible: !!a.page.st && !a.serveur; text: "Les appareils s'ajoutent depuis le serveur du réseau (le VPS)." }
    Onglets {
        visible: a.serveur
        noms: ["PC Linux", "Android", "iPhone"]; index: ["pc", "android", "iphone"].indexOf(a.onglet)
        onChoisi: i => a.onglet = ["pc", "android", "iphone"][i]
    }
    // ---- PC avec le jeton opérateur de Ricochet --------------------------------------
    ColumnLayout {
        visible: a.serveur && a.onglet === "pc" && a.page.peutAjouter; Layout.fillWidth: true; spacing: 6
        Texte { text: "Identifiant"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
        Champ { id: ident; Layout.fillWidth: true; placeholderText: "pc-salon"; maximumLength: 64 }
        ReseauNote { text: "lettres, chiffres, - et _" }
        Texte { text: "Ton compte sur ce PC"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
        Champ { id: compte; Layout.fillWidth: true; placeholderText: "charles"; maximumLength: 32 }
        ReseauNote { text: "terminal, fichiers et travaux tournent sous ce compte" }
        Texte { text: "Nom affiché (facultatif)"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
        Champ { id: affiche; Layout.fillWidth: true; placeholderText: "PC du salon"; maximumLength: 100 }
        RowLayout { spacing: 10; Interrupteur { id: complet } Texte { text: "Installer aussi CCS et Claude Code"; font.pixelSize: Theme.sm } }
        ReseauNote { text: "pour ouvrir des sessions entières sur ce PC" }
        ReseauNote { visible: a.echec !== ""; text: a.echec; color: Theme.erreur }
        Bouton { genre: "primaire"; text: "Créer le lien"; enabled: !a.occupe; Layout.alignment: Qt.AlignRight; onClicked: a.creerLien() }
        ColumnLayout {
            visible: !!a.lien; Layout.fillWidth: true; spacing: 8
            Texte { text: a.lien ? "Colle cette commande dans un terminal de « " + a.lien.id + " » (Ubuntu ou Debian). Le lien ne sert qu'une fois, pendant " + Math.round((a.lien.expires_s || 900) / 60) + " min." : ""; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            ReseauCode { texte: a.lien ? a.lien.command : "" }
            ReseauNote { text: a.lien ? "Elle installe le serveur SSH et l'agent Ricochet (secours), autorise la clé de ce serveur" + (a.lien.mesh ? " et inscrit la machine au réseau maillé" : "") + (a.lien.full ? ", puis installe CCS et Claude Code" : "") + " ; elle apparaît ensuite ici, avec sa charge et ses outils." : "" }
        }
    }
    // ---- PC par clé jetable -----------------------------------------------------------
    ColumnLayout {
        visible: a.serveur && a.onglet === "pc" && !a.page.peutAjouter; Layout.fillWidth: true; spacing: 8
        ReseauEtape { numero: 1; text: "Choisis un nom pour la machine, puis crée la ligne." }
        ReseauEtape { numero: 2; text: "Colle-la sur le PC : elle installe le client et l'inscrit." }
        ReseauEtape { numero: 3; text: "Il apparaît ici en quelques secondes, avec son chemin." }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Champ { id: nom; Layout.fillWidth: true; placeholderText: "nom (facultatif) : pc-salon"; maximumLength: 63; onAccepted: a.creerCle() }
            Bouton { genre: "primaire"; icone: "key"; text: "Créer la ligne d'inscription"; enabled: !a.occupe; onClicked: a.creerCle() }
        }
        ReseauNote { visible: a.ligne !== ""; text: "Sur le PC, colle dans un terminal (clé valable 15 min, une seule machine) :" }
        ReseauCode { visible: a.ligne !== ""; texte: a.ligne }
    }
    // ---- téléphones -------------------------------------------------------------------
    ColumnLayout {
        visible: a.serveur && a.onglet !== "pc"; Layout.fillWidth: true; spacing: 8
        ReseauEtape { numero: 1; text: "Installe l'appli Tailscale (" + (a.onglet === "iphone" ? "App Store" : "Play Store") + ")." }
        ReseauEtape { numero: 2; text: a.onglet === "iphone" ? "Réglages de l'appli → Comptes → « Utiliser un serveur personnalisé » :" : "Écran de connexion → menu ⋮ → « Changer de serveur » :" }
        Bouton { petit: true; genre: "plat"; icone: "copy"; text: a.page.st ? a.page.st.url : ""; Layout.leftMargin: 34; onClicked: { pont.copier(a.page.st.url); fen.dire("Copié.") } }
        ReseauEtape { numero: 3; text: "Connecte-toi : une page affiche une clé « hskey-authreq-… ». Copie-la ici :" }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Champ { id: cle; Layout.fillWidth: true; placeholderText: "hskey-authreq-… ou le lien affiché"; onAccepted: a.valider() }
            Bouton { genre: "primaire"; icone: "check"; text: "Valider l'appareil"; enabled: !a.occupe; onClicked: a.valider() }
        }
    }
}
