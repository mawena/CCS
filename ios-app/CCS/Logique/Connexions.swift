import Foundation

/// Gravité d'un état affiché dans le tableau des connexions (le visuel en tire la couleur).
enum NiveauConnexion: Equatable {
    case bon, erreur, neutre
}

/// Libellés du tableau des connexions : mêmes mots que `pages-connections.js` (version web).
enum Connexions {
    static func niveau(_ etat: String) -> NiveauConnexion {
        switch etat {
        case "ok": return .bon
        case "dead": return .erreur
        default: return .neutre
        }
    }

    static func libelle(_ etat: String) -> String {
        switch etat {
        case "ok": return "connecté"
        case "dead": return "morte"
        case "absent": return "absent"
        case "unreachable": return "injoignable"
        default: return etat.isEmpty ? "?" : etat
        }
    }

    /// « expire dans 12 j », « expire aujourd'hui », « expirée » ; vide sans date.
    static func expire(_ ts: Double?, maintenant: Double = Date().timeIntervalSince1970) -> String {
        guard let t = ts, t > 0 else { return "" }
        let j = Int(((t - maintenant) / 86400).rounded())
        if j < 0 { return "expirée" }
        return j == 0 ? "expire aujourd'hui" : "expire dans \(j) j"
    }

    /// Compte et expiration de Claude, séparés par « · ».
    static func detailClaude(_ m: MachineConnexions, maintenant: Double = Date().timeIntervalSince1970) -> String {
        return [m.claudeCompte, expire(m.claudeExpire, maintenant: maintenant)].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// « renouvelée il y a 2 h » quand Codex est connecté et que la date est connue.
    static func detailCodex(_ m: MachineConnexions, maintenant: Double = Date().timeIntervalSince1970) -> String {
        guard m.codexEtat == "ok", let r = m.codexRenouvelee, r > 0 else { return "" }
        return "renouvelée " + Format.ilYA(r, maintenant: maintenant)
    }

    /// Phrase lue par VoiceOver pour toute la carte d'une machine.
    static func description(_ m: MachineConnexions, fournisseurs: [String], maintenant: Double = Date().timeIntervalSince1970) -> String {
        let claude = ["Claude \(libelle(m.claudeEtat))", detailClaude(m, maintenant: maintenant)].filter { !$0.isEmpty }.joined(separator: ", ")
        let codex = ["Codex \(libelle(m.codexEtat))", detailCodex(m, maintenant: maintenant)].filter { !$0.isEmpty }.joined(separator: ", ")
        let cles = fournisseurs.map { "clé \($0) " + (m.cles[$0] == true ? "présente" : "absente") }
        return (["Machine \(m.id)", claude, codex] + cles).joined(separator: ". ")
    }
}
