pragma Singleton
import QtQuick

// Appels au pont : Api.appel("quota.brief", {}, (reponse, erreur) => …).
QtObject {
    function appel(methode, params, suite) {
        pont.appeler(methode, JSON.stringify(params || {}), (r, e) => { if (suite) suite(JSON.parse(r), e) })
    }
    function s(n, mot) { return n + " " + mot + (n > 1 ? "s" : "") }
    function base(chemin) { return String(chemin || "").split("/").filter(x => x).pop() || String(chemin || "") }
    function court(chemin) { const m = pont.maison; return String(chemin || "").startsWith(m + "/") ? "~" + chemin.slice(m.length) : String(chemin || "") }
    function quand(ts) {
        if (!ts) return ""
        const d = new Date(ts * 1000), n = new Date()
        const jour = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
        const ecart = Math.round((jour(n) - jour(d)) / 86400000), hm = Qt.formatTime(d, "HH:mm")
        if (ecart === 0) return hm
        if (ecart === 1) return "hier " + hm
        return d.toLocaleDateString(Qt.locale("fr_FR"), "d MMM") + " " + hm
    }
    function octets(n) { const u = ["o", "Ko", "Mo", "Go", "To"]; let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++ } return (i ? n.toFixed(1).replace(".", ",") : Math.round(n)) + " " + u[i] }
    function jetons(n) { return n >= 1e6 ? (n / 1e6).toFixed(1).replace(".", ",") + " M" : n >= 1000 ? Math.round(n / 1000) + " k" : String(n || 0) }
    // Pastille d'un projet : initiales sur une teinte tirée du nom (même calcul que le web).
    function teinteProjet(nom) { let h = 0; for (const c of nom) h = (Math.imul(h, 31) + c.codePointAt(0)) >>> 0; return Qt.hsla((h % 360) / 360, 0.55, 0.42, 1) }
    function initiales(nom) {
        const mots = nom.replace(/[^A-Za-zÀ-ÿ0-9]+/g, " ").trim().split(" ").filter(x => x)
        if (mots.length > 1) return (mots[0][0] + mots[1][0]).toUpperCase()
        const m = mots[0] || "?", maj = m.slice(1).match(/[A-ZÀ-Þ]/)
        return (maj ? m[0] + maj[0] : m.slice(0, 2)).toUpperCase()
    }
}
