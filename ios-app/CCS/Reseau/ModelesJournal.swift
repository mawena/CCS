import Foundation

/// Une action du journal commun (`action_log.py`) : secrets masqués par le serveur à l'écriture.
struct ActionJournal: LisibleJSON, Equatable {
    var at: Double = 0
    var type = ""
    var action = ""
    var result = ""
    var machine = ""
    var name: String?
    var command: String?
    var detail: String?

    init(json j: JSON) {
        at = j.double("at")
        type = j.texte("type")
        action = j.texte("action")
        result = j.texte("result")
        machine = j.texte("machine")
        name = j.texteOuNul("name")
        command = j.texteOuNul("command")
        detail = j.texteOuNul("detail")
    }
}

/// Réponse de `machines.journal`.
struct ReponseJournal: LisibleJSON {
    var entries: [ActionJournal] = []
    init(json j: JSON) { entries = j.liste("entries").map { ActionJournal(json: $0) } }
}

/// Logique de l'écran Journal, sans interface (mêmes règles que `journal.js`).
enum Journal {
    static let limite = 300
    static let types: [(cle: String, nom: String)] = [
        ("compte", "Bascule de compte"), ("synchro", "Synchronisation"), ("root", "Commande root"),
        ("coffre", "Coffre"), ("tache", "Tâche déléguée"),
    ]

    enum Ton { case neutre, attente, echec }

    /// Couleur réservée aux états : échec ou refus, attente ; le reste neutre.
    static func ton(_ resultat: String) -> Ton {
        if resultat.hasPrefix("échec") || resultat.hasPrefix("refusé") { return .echec }
        if ["en attente", "arrêté", "annulée"].contains(where: { resultat.hasPrefix($0) }) { return .attente }
        return .neutre
    }

    static func nomType(_ cle: String) -> String { return types.first { $0.cle == cle }?.nom ?? cle }

    static func titre(_ e: ActionJournal) -> String {
        return [e.action, e.name ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private static func texte(_ at: Double, _ format: String, _ fuseau: TimeZone) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = fuseau
        f.dateFormat = format
        return f.string(from: Date(timeIntervalSince1970: at))
    }

    static func heure(_ at: Double, fuseau: TimeZone = .current) -> String { return texte(at, "HH:mm", fuseau) }

    /// Actions de toutes les machines, les plus récentes d'abord, rangées par jour.
    static func parJour(_ reponses: [[ActionJournal]], machine: String? = nil,
                        fuseau: TimeZone = .current) -> [(jour: String, actions: [ActionJournal])] {
        let triees = reponses.flatMap { $0 }
            .filter { $0.at > 0 && (machine == nil || $0.machine == machine) }
            .sorted { $0.at > $1.at }
        var out: [(jour: String, actions: [ActionJournal])] = []
        for e in triees.prefix(limite) {
            let jour = texte(e.at, "EEEE d MMMM yyyy", fuseau)
            if out.last?.jour == jour { out[out.count - 1].actions.append(e) } else { out.append((jour: jour, actions: [e])) }
        }
        return out
    }

    /// Machines présentes dans les réponses, pour le filtre.
    static func machines(_ reponses: [[ActionJournal]]) -> [String] {
        return Set(reponses.flatMap { $0 }.map { $0.machine }.filter { !$0.isEmpty }).sorted()
    }
}
