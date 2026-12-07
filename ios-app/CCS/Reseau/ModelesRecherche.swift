import Foundation

// MARK: recherche dans toutes les conversations (phase 76)

/**
 * Réponse de `conversations.search_all` : conversations où les mots apparaissent, les plus récentes
 * d'abord. `partial` : la recherche s'est arrêtée avant la fin (trop de journaux).
 */
struct ResultatsRecherche: LisibleJSON, Equatable {
    var results: [ResultatRecherche] = []
    var count = 0
    var partial = false
    var scanned = 0

    init(json j: JSON) {
        results = j.liste("results").map { ResultatRecherche(json: $0) }
        count = j.entier("count")
        partial = j.bool("partial")
        scanned = j.entier("scanned")
    }
}

/// Une conversation trouvée : de quoi l'ouvrir (`path`, `session_id`, `cwd`) et ses extraits.
struct ResultatRecherche: LisibleJSON, Equatable, Identifiable {
    var sessionId = ""
    var cwd = ""
    var title = ""
    var path = ""
    var misAJour: Double = 0
    var hits: [Extrait] = []

    var id: String { path.isEmpty ? sessionId : path }

    init(json j: JSON) {
        sessionId = j.texte("session_id")
        cwd = j.texte("cwd")
        title = j.texte("title")
        path = j.texte("path")
        misAJour = j.double("updated_at")
        hits = j.liste("hits").map { Extrait(json: $0) }
    }
}

/**
 * Un message qui contient les mots. `marks` : passages à surligner, `[début, fin]` en points de code
 * (indices Python) dans `excerpt`. `at` : horodatage Unix du message, s'il est connu.
 */
struct Extrait: LisibleJSON, Equatable {
    var role = ""
    var excerpt = ""
    var marks: [[Int]] = []
    var msgId = ""
    var at: Double?

    init(json j: JSON) {
        role = j.texte("role")
        excerpt = j.texte("excerpt")
        marks = j.liste("marks").map { m in (m.tableau ?? []).compactMap { $0.nombre.map { Int($0) } } }
        msgId = j.texte("msg_id")
        at = j.doubleOuNul("at")
    }
}

/// Période du filtre par date, appliqué par l'appli sur `updated_at`.
enum PeriodeRecherche: String, CaseIterable, Identifiable {
    case aujourdhui, semaine, mois, tout

    var id: String { rawValue }

    var libelle: String {
        switch self {
        case .aujourdhui: return "Aujourd'hui"
        case .semaine: return "7 jours"
        case .mois: return "30 jours"
        case .tout: return "Tout"
        }
    }
}

/// Logique de la recherche dans toutes les conversations, sans interface (testable).
enum RechercheGlobale {
    /// Longueur minimale (`MIN_QUERY` du serveur) et maximale (`search_all` refuse au-delà).
    static let min = 2
    static let max = 200

    /// Horodatage Unix à partir duquel une conversation passe le filtre, nil pour « Tout ».
    static func depuis(_ p: PeriodeRecherche, maintenant: Double, fuseau: TimeZone = .current) -> Double? {
        switch p {
        case .aujourdhui:
            var cal = Calendar(identifier: .gregorian)
            cal.timeZone = fuseau
            return cal.startOfDay(for: Date(timeIntervalSince1970: maintenant)).timeIntervalSince1970
        case .semaine: return maintenant - 7 * 86400
        case .mois: return maintenant - 30 * 86400
        case .tout: return nil
        }
    }

    /// Résultats mis à jour pendant la période choisie.
    static func filtrer(_ r: [ResultatRecherche], _ p: PeriodeRecherche,
                        maintenant: Double = Date().timeIntervalSince1970,
                        fuseau: TimeZone = .current) -> [ResultatRecherche] {
        guard let seuil = depuis(p, maintenant: maintenant, fuseau: fuseau) else { return r }
        return r.filter { $0.misAJour >= seuil }
    }

    /**
     * Découpe `texte` en morceaux (texte, surligné) d'après les marques (comme `highlight` de
     * `search-all.js`). Les indices sont en points de code (scalaires Unicode) ; une marque invalide
     * (qui recule, vide ou qui dépasse) est ignorée.
     */
    static func morceaux(_ texte: String, _ marks: [[Int]]) -> [(texte: String, surligne: Bool)] {
        let points = Array(texte.unicodeScalars)
        func bout(_ a: Int, _ b: Int) -> String {
            var s = String.UnicodeScalarView()
            s.append(contentsOf: points[a..<b])
            return String(s)
        }
        var out: [(texte: String, surligne: Bool)] = []
        var at = 0
        for m in marks {
            guard m.count == 2 else { continue }
            let s = m[0], e = m[1]
            if s < at || e <= s || e > points.count { continue }
            if s > at { out.append((bout(at, s), false)) }
            out.append((bout(s, e), true))
            at = e
        }
        if at < points.count { out.append((bout(at, points.count), false)) }
        return out
    }

    /// « Vous » ou « Claude ».
    static func role(_ r: String) -> String { r == "user" ? "Vous" : "Claude" }

    /// « 3 messages trouvés dans 2 conversations », plus la mention d'une recherche partielle.
    static func note(_ r: ResultatsRecherche, montres: [ResultatRecherche]? = nil) -> String {
        let l = montres ?? r.results
        let n = l.reduce(0) { $0 + $1.hits.count }
        let c = l.count
        let base = "\(n) message\(n > 1 ? "s" : "") trouvé\(n > 1 ? "s" : "") dans \(c) conversation\(c > 1 ? "s" : "")"
        return r.partial ? base + " · recherche arrêtée avant la fin (précisez les mots)" : base
    }

    /// Message quand rien n'est montré : requête trop courte ou aucun résultat.
    static func vide(_ requete: String, _ r: ResultatsRecherche?) -> String {
        if requete.trimmingCharacters(in: .whitespacesAndNewlines).count < Self.min { return "Tapez au moins deux lettres." }
        if r?.partial == true { return "Rien trouvé dans les conversations les plus récentes." }
        return "Rien trouvé."
    }
}
