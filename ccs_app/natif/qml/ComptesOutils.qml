import QtQuick

// Petits calculs de mes pages : mêmes formats que les fichiers web (dom.js, pages-*.js, analysis.js).
QtObject {
    // « il y a 3 min » (dom.js)
    function depuis(ts) {
        if (!ts) return ""
        const s = Math.max(0, Date.now() / 1000 - ts)
        if (s < 60) return "à l'instant"
        if (s < 3600) return "il y a " + Math.floor(s / 60) + " min"
        if (s < 86400) return "il y a " + Math.floor(s / 3600) + " h"
        const d = Math.floor(s / 86400)
        return d === 1 ? "hier" : "il y a " + d + " j"
    }
    // accueil : « 1.25 M » jetons et « 12.30 $ » (pages-openai.js)
    function jetons(n) { return n >= 1e6 ? (n / 1e6).toFixed(2) + " M" : n >= 1e3 ? (n / 1e3).toFixed(1) + " k" : String(n || 0) }
    function dollars(v) { return v === null || v === undefined ? "—" : Number(v).toFixed(2) + " $" }
    // coûts et analyse : « 1 234,50 $ » (pages-couts.js, analysis-costs.js)
    function nombre(v, mini, maxi) { return Number(v).toLocaleString(Qt.locale("fr_FR"), "f", maxi === undefined ? mini : maxi) }
    function montant(v) { if (v === null || v === undefined) return "—"; const n = Number(v) || 0; return nombre(n, n > 0 && n < 0.01 ? 4 : 2) + " $" }
    // « 1.2 G » (analysis.js, quota.js)
    function poids(n) { return n >= 1e9 ? (n / 1e9).toFixed(1) + " G" : n >= 1e6 ? (n / 1e6).toFixed(1) + " M" : n >= 1e3 ? (n / 1e3).toFixed(0) + " k" : String(Math.round(n || 0)) }
    function heure(ts) { return Qt.formatTime(new Date(ts * 1000), "HH:mm") }
    function jourHeure(ts) { return ts ? new Date(ts * 1000).toLocaleString(Qt.locale("fr_FR"), "ddd HH:mm") : "" }
    function dateHeure(ts) { return new Date(ts * 1000).toLocaleString(Qt.locale("fr_FR"), "d MMM yyyy, HH:mm") }
    function dateLongue(ts) { return new Date(ts * 1000).toLocaleString(Qt.locale("fr_FR"), "d MMMM yyyy 'à' HH:mm") }
    function pluriel(n, mot, fin) { return n + " " + mot + (n > 1 ? (fin === undefined ? "s" : fin) : "") }
}
