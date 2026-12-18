import Foundation

// MARK: tableau des connexions (accueil, phase 104)

/**
 * Réponse de `connections.board` (super-administrateur seulement ; format : `connections_board.py`).
 * `board` vaut nil tant qu'aucun relevé n'est arrivé.
 */
struct ReponseConnexions: LisibleJSON, Equatable {
    var board: TableauConnexions?

    init(json j: JSON) {
        if let b = j["board"], b.objet != nil { board = TableauConnexions(json: b) } else { board = nil }
    }
}

struct TableauConnexions: Equatable {
    /// Date du relevé (secondes epoch).
    var at: Double?
    var machines: [MachineConnexions]
    var unreachable: [MachineInjoignable]
    /// Libellés des fournisseurs de clés (colonnes « Clé X »).
    var providers: [String]
    var alerts: [AlerteConnexion]

    init(json j: JSON) {
        at = j.doubleOuNul("at")
        machines = j.liste("machines").map { MachineConnexions(json: $0) }
        unreachable = j.liste("unreachable").map { MachineInjoignable(json: $0) }
        providers = j.listeTextes("providers")
        alerts = j.liste("alerts").map { AlerteConnexion(json: $0) }
    }
}

struct MachineConnexions: Equatable, Identifiable {
    var id: String
    /// `ok`, `dead` ou `absent`.
    var claudeEtat: String
    var claudeCompte: String
    /// Fin de validité de la connexion Claude (secondes epoch).
    var claudeExpire: Double?
    var codexEtat: String
    var codexRenouvelee: Double?
    /// Clé d'API par fournisseur (libellé → présente).
    var cles: [String: Bool]
    var profils: Int

    init(json j: JSON) {
        id = j.texte("id")
        let c = j["claude"] ?? .vide
        claudeEtat = c["state"]?.chaine ?? "absent"
        claudeCompte = c.texte("account")
        claudeExpire = c.doubleOuNul("expires")
        let x = j["codex"] ?? .vide
        codexEtat = x["state"]?.chaine ?? "absent"
        codexRenouvelee = x.doubleOuNul("refreshed")
        cles = (j["keys"]?.objet ?? [:]).mapValues { $0.booleen ?? false }
        profils = j.entier("profiles")
    }
}

struct MachineInjoignable: Equatable, Identifiable {
    var id: String
    var why: String

    init(json j: JSON) {
        id = j.texte("id")
        why = j.texte("why")
    }
}

/// `level` : `error`, `warn` ou `info`.
struct AlerteConnexion: Equatable, Identifiable {
    var level: String
    var machine: String
    var kind: String
    var text: String

    var id: String { "\(level)|\(machine)|\(kind)|\(text)" }

    init(json j: JSON) {
        level = j["level"]?.chaine ?? "info"
        machine = j.texte("machine")
        kind = j.texte("kind")
        text = j.texte("text")
    }
}
