import QtQuick

// Formats et classements de la page Réseau (repris de web/reseau.js, calcul.js et sante.js).
QtObject {
    readonly property var voies: ({
        self: { label: "Serveur CCS", ton: "self", icone: "check" }, lan: { label: "Réseau local", ton: "lan", icone: "house" },
        direct: { label: "Direct par internet", ton: "direct", icone: "zap" }, relay: { label: "Relais du VPS", ton: "relay", icone: "relay" },
        ricochet: { label: "Par Ricochet", ton: "idle", icone: "activity" }, idle: { label: "En veille", ton: "idle", icone: "activity" },
        offline: { label: "Hors ligne", ton: "offline", icone: "activity" } })
    function voie(p) { return voies[p] || voies.idle }
    function teinte(ton) { return ton === "lan" ? Theme.succes : ton === "relay" ? Theme.attente : ton === "direct" || ton === "self" ? Theme.encre : Theme.discret }
    function icone(d) {
        const os = String(d.os || "").toLowerCase(), n = String(d.name || "").toLowerCase()
        if (os === "ios" || n.includes("iphone") || n.includes("ipad")) return "apple"
        if (os === "android" || n.includes("pixel") || n.includes("phone")) return "smartphone"
        if (os === "macos") return "laptop"
        if (n.startsWith("srv-") || n.includes("vps") || n.includes("cloud") || n.includes("server") || n.includes("serveur")) return "server"
        if (n.startsWith("lp-") || n.includes("laptop") || n.includes("portable")) return "laptop"
        return "monitor"
    }
    function nombre(x, d) { return Number(x || 0).toFixed(d === undefined ? 1 : d).replace(".", ",") }
    function octets(n) {
        const v = Number(n) || 0
        if (v < 1024) return v + " o"
        const u = ["Ko", "Mo", "Go", "To"]; let x = v / 1024, i = 0
        while (x >= 1024 && i < u.length - 1) { x /= 1024; i += 1 }
        return (x < 10 ? String(Math.round(x * 10) / 10).replace(".", ",") : String(Math.round(x))) + " " + u[i]
    }
    function adresse(a) {
        const s = String(a || ""), h = s.startsWith("[") ? s.slice(1, s.indexOf("]")) : s.replace(/:\d+$/, "")
        if (h.includes(":")) return { ip: h, kind: /^(fe80|fc|fd)/i.test(h) ? "lan" : "v6" }
        const p = h.split(".").map(Number)
        if (p.length !== 4 || p.some(x => isNaN(x))) return { ip: h, kind: "public" }
        if (p[0] === 100 && p[1] >= 64 && p[1] < 128) return { ip: h, kind: "mesh" }
        if (p[0] === 10 || (p[0] === 172 && p[1] >= 16 && p[1] < 32) || (p[0] === 192 && p[1] === 168) || (p[0] === 169 && p[1] === 254)) return { ip: h, kind: "lan" }
        return { ip: h, kind: "public" }
    }
    function duree(s) {
        s = Math.max(0, Math.round(s))
        if (s < 60) return s + " s"
        if (s < 3600) return Math.floor(s / 60) + " min " + String(s % 60).padStart(2, "0") + " s"
        return Math.floor(s / 3600) + " h " + String(Math.floor((s % 3600) / 60)).padStart(2, "0")
    }
    function ilya(ts) {
        if (!ts) return ""
        const s = Math.max(0, Date.now() / 1000 - ts)
        if (s < 60) return "à l'instant"
        if (s < 3600) return "il y a " + Math.floor(s / 60) + " min"
        if (s < 86400) return "il y a " + Math.floor(s / 3600) + " h"
        const d = Math.floor(s / 86400)
        return d === 1 ? "hier" : "il y a " + d + " j"
    }
    function chemin(p) { return String(p || "").replace(/^\/home\/[^\/]+/, "~") }
    function ligneTravail(j) {
        const p = [j.machine || "machine à choisir"]
        if (j.started) p.push(duree((j.ended || Date.now() / 1000) - j.started)); else p.push("créé " + ilya(j.created))
        if (j.code !== null && j.code !== undefined) p.push("code " + j.code)
        if (j.cwd) p.push(chemin(j.cwd))
        return p.join(" · ")
    }
    readonly property var etatsTravaux: ({ waiting: "attente", scheduled: "programmé", sending: "envoi", running: "en cours", done: "fini", failed: "échec", stopped: "arrêté" })
    readonly property var actifs: ["waiting", "scheduled", "sending", "running"]
    function machineDe(machines, d, moi) {
        if (moi) return machines.find(m => m.local) || null
        const cles = [d.name, d.host].filter(x => x).map(x => String(x).toLowerCase()), ips = d.ips || []
        return machines.find(m => !m.local && ((m.mesh_ip && ips.includes(m.mesh_ip)) || [m.mesh, m.id, m.host].some(k => k && cles.includes(String(k).toLowerCase())))) || null
    }
    function charges(m) {
        const o = []
        if (m.cores) { const r = Number(m.load || 0) / m.cores; o.push({ nom: "Charge", ratio: r, valeur: nombre(r, 2) + "/cœur", titre: "charge " + nombre(m.load) + " sur " + m.cores + " cœurs" }) }
        if (m.mem_total) o.push({ nom: "Mémoire", ratio: m.mem_used / m.mem_total, valeur: nombre(m.mem_used / 1073741824) + "/" + nombre(m.mem_total / 1073741824, 0) + " Go", titre: "mémoire utilisée" })
        return o
    }
}
