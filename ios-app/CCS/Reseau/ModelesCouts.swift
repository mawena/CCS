import Foundation

// MARK: graphique des coûts par projet et par jour (phase 77)

/**
 * Réponse de `costs.by_project_day`. `dates` va du plus ancien au plus récent (ISO), `projects` du
 * plus cher au moins cher (les deux parts réunies).
 */
struct CoutsParJour: LisibleJSON, Equatable {
    var days = 0
    var dates: [String] = []
    var projects: [String] = []
    var subscription = PartCouts(json: .vide)
    var api = PartCouts(json: .vide)

    init(json j: JSON) {
        days = j.entier("days")
        dates = j.listeTextes("dates")
        projects = j.listeTextes("projects")
        subscription = PartCouts(json: j["subscription"] ?? .vide)
        api = PartCouts(json: j["api"] ?? .vide)
    }

    func part(_ c: CoteCouts) -> PartCouts { c == .abonnement ? subscription : api }
}

/// Une part : total, par projet, par jour puis projet ; `unknown` : des tarifs inconnus (0 $).
struct PartCouts: LisibleJSON, Equatable {
    var total: Double = 0
    var parProjet: [String: Double] = [:]
    var parJour: [String: [String: Double]] = [:]
    var responses = 0
    var unknown = false

    init(json j: JSON) {
        total = j.double("total")
        parProjet = PartCouts.montants(j["by_project"])
        parJour = (j["by_day"]?.objet ?? [:]).mapValues { PartCouts.montants($0) }
        responses = j.entier("responses")
        unknown = j.bool("unknown")
    }

    private static func montants(_ j: JSON?) -> [String: Double] {
        (j?.objet ?? [:]).compactMapValues { $0.nombre }
    }
}

/// Abonnement (équivalent API) ou API réelle, avec les libellés de `analysis-costs.js`.
enum CoteCouts: String, CaseIterable, Identifiable {
    case abonnement, api

    var id: String { rawValue }

    var libelle: String { self == .abonnement ? "Abonnement (équiv. API)" : "API" }

    var explication: String {
        self == .abonnement
            ? "ce que l'abonnement aurait coûté au tarif de l'API"
            : "dépenses réelles des fournisseurs passés par le proxy"
    }
}

/// Une série du graphique : projet (ou « Autres »), sa couleur (RVB 0xRRGGBB) et son total.
struct SerieCouts: Equatable {
    var nom: String
    var couleur: UInt32
    var total: Double
}

/// Un jour du graphique : valeur de chaque série (dans l'ordre des séries) et total.
struct JourCouts: Equatable {
    var date: String
    var valeurs: [Double]
    var total: Double
}

/// Graphique prêt à dessiner.
struct GraphiqueCouts: Equatable {
    var series: [SerieCouts]
    var jours: [JourCouts]

    var pic: Double { jours.map(\.total).max() ?? 0 }
}

/// Agrégation et format du graphique des coûts, sans interface (testables).
enum Couts {
    /// Couleurs des projets (`COLORS`) et des « Autres » (`OTHER`) de la version web.
    static let couleurs: [UInt32] = [0x3584E4, 0xE66100, 0x2EC27E, 0x9141AC, 0xE5A50A, 0xC01C28]
    static let autres: UInt32 = 0x9A9996
    static let nomAutres = "Autres"

    /**
     * Séries d'une part (`series` de `analysis-costs.js`) : les projets qui ont coûté quelque chose,
     * dans l'ordre de `projects` ; au-delà de six, les cinq premiers puis « Autres ».
     */
    static func graphique(_ r: CoutsParJour, _ cote: CoteCouts) -> GraphiqueCouts {
        let part = r.part(cote)
        let noms = r.projects.filter { (part.parProjet[$0] ?? 0) > 0 }
        let montres = noms.count > couleurs.count ? Array(noms.prefix(couleurs.count - 1)) : noms
        let reste = Array(noms.dropFirst(montres.count))
        let cles = montres + (reste.isEmpty ? [] : [nomAutres])
        let series = cles.enumerated().map { i, k -> SerieCouts in
            let total = (k == nomAutres && !reste.isEmpty)
                ? reste.reduce(0) { $0 + (part.parProjet[$1] ?? 0) }
                : (part.parProjet[k] ?? 0)
            return SerieCouts(nom: k, couleur: i < montres.count ? couleurs[i] : autres, total: total)
        }
        let jours = r.dates.map { d -> JourCouts in
            var valeurs = [Double](repeating: 0, count: cles.count)
            for (p, v) in part.parJour[d] ?? [:] {
                let i = montres.firstIndex(of: p) ?? (reste.isEmpty ? -1 : cles.count - 1)
                if i >= 0 { valeurs[i] += v }
            }
            return JourCouts(date: d, valeurs: valeurs, total: valeurs.reduce(0, +))
        }
        return GraphiqueCouts(series: series, jours: jours)
    }

    /// « 12,34 $ », « 0,0042 $ » sous un centime, « 1 234,50 $ » (`dollars` de la version web).
    static func dollars(_ v: Double) -> String {
        let chiffres = (v > 0 && v < 0.01) ? 4 : 2
        let brut = String(format: "%.\(chiffres)f", locale: Locale(identifier: "en_US_POSIX"), v)
        let signe = brut.hasPrefix("-") ? "-" : ""
        let parties = (signe.isEmpty ? brut : String(brut.dropFirst())).split(separator: ".", omittingEmptySubsequences: false)
        let entier = Array(String(parties[0]))
        let decimales = parties.count > 1 ? String(parties[1]) : ""
        var groupe = ""
        for (i, ch) in entier.enumerated() {
            if i > 0 && (entier.count - i) % 3 == 0 { groupe.append(" ") }
            groupe.append(ch)
        }
        return "\(signe)\(groupe),\(decimales) $"
    }

    /// Note sous le graphique : explication, réponses, tarifs inconnus.
    static func note(_ part: PartCouts, _ cote: CoteCouts) -> String {
        var s = cote.explication
        if part.responses > 0 { s += " · \(part.responses) réponse\(part.responses > 1 ? "s" : "")" }
        if part.unknown { s += " · certains tarifs inconnus (comptés 0 $)" }
        return s
    }

    /// « 07/12 » pour l'axe des jours.
    static func jourCourt(_ iso: String) -> String {
        let p = iso.split(separator: "-")
        return p.count == 3 ? "\(p[2])/\(p[1])" : iso
    }
}
