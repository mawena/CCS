import Foundation

// MARK: chaîne de secours quand Claude est plein (accueil)

/**
 * État de la chaîne de secours (`fallback.state`, `fallback.set`, `fallback.clear`, `fallback.key`,
 * `fallback.reset`) :
 * les fournisseurs essayés dans l'ordre quand tous les comptes Claude sont pleins.
 */
struct EtatSecours: LisibleJSON, Equatable {
    var enabled = false
    var chain: [MaillonSecours] = []
    var choices: [ChoixSecours] = []
    /// Ordre recommandé de la chaîne (noms), vide si le serveur ne le donne pas.
    var recommended: [String] = []

    init(json j: JSON) {
        enabled = j.bool("enabled")
        chain = j.liste("chain").map { MaillonSecours(json: $0) }
        choices = j.liste("choices").map { ChoixSecours(json: $0) }
        recommended = j.liste("recommended").compactMap { $0.chaine }
    }

    /// Entrées de la chaîne, dans l'ordre (ce qu'attend `fallback.set`).
    var liens: [String] { chain.map(\.link) }

    /// Vrai si la chaîne n'est pas dans l'ordre recommandé (et que le serveur en donne un).
    var horsOrdreRecommande: Bool { !recommended.isEmpty && liens != recommended }

    /// Choix pas encore présents dans la chaîne.
    var ajoutables: [ChoixSecours] {
        let pris = Set(chain.flatMap { [$0.link, $0.name] })
        return choices.filter { !pris.contains($0.name) }
    }
}

/**
 * Un maillon. `link` est l'entrée de la chaîne (renvoyée à `fallback.set`), `name` le fournisseur
 * résolu (pour `fallback.clear` et `fallback.key`). `state` : `pret`, `epuise` (jusqu'à `until`,
 * horodatage Unix) ou `sans_cle`.
 */
struct MaillonSecours: LisibleJSON, Equatable, Identifiable {
    var link = ""
    var name = ""
    var label = ""
    var free = false
    var state = ""
    var until: Double?
    /// Page où créer la clé du fournisseur (ou nil).
    var keyUrl: String?

    var id: String { link }
    var titre: String { label.isEmpty ? name : label }
    /// `keyUrl` en URL https, nil sinon.
    var lienCle: URL? { Secours.lienHttps(keyUrl) }

    init(json j: JSON) {
        link = j.texte("link")
        name = j.texte("name")
        label = j.texte("label")
        free = j.bool("free")
        state = j.texte("state")
        until = j.doubleOuNul("until")
        keyUrl = j.texteOuNul("key_url")
    }

    /// « prêt », « épuisé jusqu'à HH:MM » (heure locale) ou « sans clé ».
    func etat(fuseau: TimeZone = .current) -> String {
        switch state {
        case "pret": return "prêt"
        case "sans_cle": return "sans clé"
        case "epuise":
            guard let u = until else { return "épuisé" }
            let f = DateFormatter()
            f.locale = Locale(identifier: "fr_FR")
            f.timeZone = fuseau
            f.dateFormat = "HH:mm"
            return "épuisé jusqu'à " + f.string(from: Date(timeIntervalSince1970: u))
        default: return state
        }
    }
}

/// Fournisseur qu'on peut ajouter à la chaîne.
struct ChoixSecours: LisibleJSON, Equatable, Identifiable {
    var name = ""
    var label = ""
    var free = false
    /// Page où créer la clé du fournisseur (ou nil).
    var keyUrl: String?

    var id: String { name }
    /// `keyUrl` en URL https, nil sinon.
    var lienCle: URL? { Secours.lienHttps(keyUrl) }

    init(json j: JSON) {
        name = j.texte("name")
        label = j.texte("label")
        free = j.bool("free")
        keyUrl = j.texteOuNul("key_url")
    }
}

/// Réordonnancement et libellés de la chaîne de secours, sans interface (testables).
enum Secours {
    /// « gratuit » ou « facturé ».
    static func cout(_ gratuit: Bool) -> String { gratuit ? "gratuit" : "facturé" }

    /// Badge du chat qui tourne sur un secours (`fallback` de l'état du chat), nil sinon.
    static func badge(_ nom: String?, gratuit: Bool) -> String? {
        guard let n = nom, !n.isEmpty else { return nil }
        return "Secours : \(n) (\(cout(gratuit)))"
    }

    /// URL https valide, nil sinon (vide, absente ou autre schéma).
    static func lienHttps(_ texte: String?) -> URL? {
        guard let t = texte?.trimmingCharacters(in: .whitespacesAndNewlines), !t.isEmpty,
              let u = URL(string: t), u.scheme?.lowercased() == "https", u.host != nil else { return nil }
        return u
    }

    /// La chaîne avec l'entrée `i` déplacée de `pas` (-1 : monter, +1 : descendre) ; inchangée au bord.
    static func deplacer(_ liens: [String], _ i: Int, _ pas: Int) -> [String] {
        let j = i + pas
        guard liens.indices.contains(i), liens.indices.contains(j) else { return liens }
        var l = liens
        l.swapAt(i, j)
        return l
    }

    /// La chaîne sans l'entrée `i`.
    static func retirer(_ liens: [String], _ i: Int) -> [String] {
        guard liens.indices.contains(i) else { return liens }
        var l = liens
        l.remove(at: i)
        return l
    }
}
