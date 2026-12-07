import Foundation

// MARK: liens publics de partage d'une conversation (phase 78)

/// Réponse de `share.create` : jeton, adresse publique et expiration (Unix).
struct LienCree: LisibleJSON, Equatable {
    var token = ""
    var url = ""
    var expires: Double = 0

    init(json j: JSON) {
        token = j.texte("token")
        url = j.texte("url")
        expires = j.double("expires")
    }
}

/// Un lien actif de `share.list`.
struct LienPartage: LisibleJSON, Equatable, Identifiable {
    var token = ""
    var conversation = ""
    var title = ""
    var created: Double = 0
    var expires: Double = 0
    var url = ""

    var id: String { token }

    init(json j: JSON) {
        token = j.texte("token")
        conversation = j.texte("conversation")
        title = j.texte("title")
        created = j.double("created")
        expires = j.double("expires")
        url = j.texte("url")
    }
}

/// Réponse de `share.list`.
struct ListeLiens: LisibleJSON, Equatable {
    var shares: [LienPartage] = []

    init(json j: JSON) {
        shares = j.liste("shares").map { LienPartage(json: $0) }
    }
}

/// Réponse de `share.revoke`.
struct LienRevoque: LisibleJSON, Equatable {
    var revoked = false

    init(json j: JSON) {
        revoked = j.bool("revoked")
    }
}

/// Durées et libellés des liens de partage, sans interface (testables).
enum LiensPartage {
    /// Durées proposées, en heures (24 h par défaut).
    static let durees: [(heures: Int, libelle: String)] = [(1, "1 h"), (24, "24 h"), (168, "7 jours")]
    static let dureeDefaut = 24

    /// « Expire le 7 décembre 2026 à 14:05 » (heure locale).
    static func expiration(_ ts: Double, fuseau: TimeZone = .current) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = fuseau
        f.dateFormat = "d MMMM yyyy 'à' HH:mm"
        return "Expire le " + f.string(from: Date(timeIntervalSince1970: ts))
    }

    /// Titre affiché d'un lien.
    static func titre(_ l: LienPartage) -> String {
        l.title.trimmingCharacters(in: .whitespaces).isEmpty ? "Sans titre" : l.title
    }

    /// Liens encore valides, celui qui expire le plus tôt en premier.
    static func actifs(_ l: [LienPartage], maintenant: Double = Date().timeIntervalSince1970) -> [LienPartage] {
        l.filter { $0.expires <= 0 || $0.expires > maintenant }.sorted { $0.expires < $1.expires }
    }
}
