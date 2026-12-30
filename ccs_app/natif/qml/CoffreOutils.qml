import QtQuick

// Textes et appels bornés du coffre (web/coffre.js). Les secrets ne font que passer.
Item {
    id: o
    visible: false
    property var vie: ({ fini: false })
    Component.onDestruction: vie.fini = true
    Component { id: minuteur; Timer { running: true } }
    // Appel au pont avec délai (45 s) ; `suite(reponse, erreur)` n'est appelé qu'une fois.
    function appel(methode, params, suite) {
        let fini = false
        const v = vie, t = minuteur.createObject(o, { interval: 45000 })
        const rendre = (r, e) => { if (fini || v.fini) return; fini = true; t.destroy(); suite(r || {}, e) }
        t.triggered.connect(() => rendre({}, "Pas de réponse du serveur."))
        Api.appel(methode, params, rendre)
    }
    // Appel portant un secret : jamais hors ligne (il resterait dans la file d'attente).
    function secret(methode, params, suite) {
        if (pont.etat !== "pret") { suite({}, "Connexion perdue : réessaie une fois reconnecté."); return }
        appel(methode, params, suite)
    }
    function erreur(code) {
        return ({ maitre: "Mot de passe maître incorrect.", ferme: "Coffre fermé.", court: "Au moins 8 caractères.", differents: "Les deux mots de passe ne sont pas identiques.",
            introuvable: "Demande expirée ou déjà réglée.", existe: "Une entrée porte déjà ce nom.", nom: "Nom invalide (lettres, chiffres, @ . _ -, 64 au plus).",
            valeur: "Valeur vide ou trop longue." })[code] || String(code || "") || "Action impossible."
    }
    readonly property var types: [["motdepasse", "Mot de passe"], ["root", "Root"], ["identifiants", "Identifiants"], ["jeton", "Jeton"], ["note", "Note"]]
    function type(t) { const x = types.find(v => v[0] === t); return x ? x[1] : String(t || "") }
    function action(a) { return ({ ouvert: "Ouvert", ferme: "Fermé", ajoute: "Ajouté", supprime: "Supprimé", utilise: "Utilisé", revele: "Révélé", refuse: "Refusé", echec: "Échec", permanent: "Mode permanent", temporaire: "Mode temporaire" })[a] || String(a || "") }
    function horloge(ms) { const s = Math.max(0, Math.ceil(ms / 1000)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") }
    // Échéance locale d'une heure du pont ; écart non plausible : maintenant + `def`.
    function echeance(ts, def) { const d = typeof ts === "number" ? Math.round(ts * 1000) - Date.now() : null; return d === null || d <= 0 || d > def + 30000 ? Date.now() + def : Date.now() + d }
    function ilya(ts) {
        if (!ts) return ""
        const s = Math.max(0, Date.now() / 1000 - ts)
        if (s < 60) return "à l'instant"
        if (s < 3600) return "il y a " + Math.floor(s / 60) + " min"
        if (s < 86400) return "il y a " + Math.floor(s / 3600) + " h"
        const d = Math.floor(s / 86400)
        return d === 1 ? "hier" : "il y a " + d + " j"
    }
}
