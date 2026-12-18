import Foundation

// MARK: OpenAI et Codex (accueil, phase 105)

/**
 * Résumé renvoyé par `openai.usage`, `openai.key` et `openai.budget` (super-administrateur
 * seulement). Décodage tolérant : tout champ absent prend sa valeur par défaut.
 */
struct ResumeOpenai: LisibleJSON, Equatable {
    var month: String
    var codex: UsageCodex
    var api: UsageApiOpenai
    var budget: BudgetOpenai

    init(json j: JSON) {
        month = j.texte("month")
        codex = UsageCodex(json: j["codex"] ?? .vide)
        api = UsageApiOpenai(json: j["api"] ?? .vide)
        budget = BudgetOpenai(json: j["budget"] ?? .vide)
    }
}

struct JetonsCodex: Equatable {
    var input: Int
    var cached: Int
    var output: Int
    var total: Int

    init(json j: JSON) {
        input = j.entier("input")
        cached = j.entier("cached")
        output = j.entier("output")
        total = j.entier("total")
    }
}

struct UsageCodex: Equatable {
    var today: JetonsCodex
    var month: JetonsCodex
    var sessions: Int
    var limits: [LimiteCodex]
    var plan: String?
    var at: Double?

    init(json j: JSON) {
        today = JetonsCodex(json: j["today"] ?? .vide)
        month = JetonsCodex(json: j["month"] ?? .vide)
        sessions = j.entier("sessions")
        limits = j.liste("limits").map { LimiteCodex(json: $0) }
        plan = j.texteOuNul("plan")
        at = j.doubleOuNul("at")
    }
}

/// `usedPct` en pourcentage (0 à 100) ; `resetsAt` en secondes epoch.
struct LimiteCodex: Equatable, Identifiable {
    var name: String
    var usedPct: Double?
    var resetsAt: Double?
    var windowMin: Int?

    var id: String { name }

    init(json j: JSON) {
        name = j.texte("name")
        usedPct = j.doubleOuNul("used_pct")
        resetsAt = j.doubleOuNul("resets_at")
        windowMin = j.entierOuNul("window_min")
    }
}

/// `key` : une clé d'administration est enregistrée sur le serveur (jamais renvoyée).
struct UsageApiOpenai: Equatable {
    var key: Bool
    var month: Double?
    var today: Double?
    var error: String?
    var at: Double?

    init(json j: JSON) {
        key = j.bool("key")
        month = j.doubleOuNul("month")
        today = j.doubleOuNul("today")
        error = j.texteOuNul("error")
        at = j.doubleOuNul("at")
    }
}

struct BudgetOpenai: Equatable {
    var monthly: Double?
    var pct: Double?
    var alertPcts: [Int]

    init(json j: JSON) {
        monthly = j.doubleOuNul("monthly")
        pct = j.doubleOuNul("pct")
        alertPcts = j.liste("alert_pcts").compactMap { $0.nombre.map { Int($0) } }
    }
}
