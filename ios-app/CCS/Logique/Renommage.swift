import Foundation

/// Renommer un projet (`projects.rename`) : vérification du nom, paramètres et messages d'erreur.
enum Renommage {
    static let max = 120

    /// Message si le nom est refusé, sinon nil (le pont vérifie aussi).
    static func verifier(_ nom: String) -> String? {
        let n = nom.trimmingCharacters(in: .whitespacesAndNewlines)
        if n.isEmpty { return "Donne un nom au dossier." }
        if n.count > max { return "Nom trop long (\(max) caractères au plus)." }
        return Fichiers.nomRefuse(n)
    }

    /// Rien à faire si le nom n'a pas changé.
    static func inchange(_ nom: String, _ ancien: String) -> Bool {
        return nom.trimmingCharacters(in: .whitespacesAndNewlines) == ancien.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func params(_ cwd: String, _ nom: String) -> [String: JSON] {
        return ["path": .chaine(cwd), "name": .chaine(nom.trimmingCharacters(in: .whitespacesAndNewlines))]
    }

    /// Texte à montrer pour une erreur du pont (son message s'il en donne un, déjà en français).
    static func message(_ code: String, _ msg: String?) -> String {
        if let m = msg?.trimmingCharacters(in: .whitespacesAndNewlines), !m.isEmpty { return m }
        switch code {
        case "occupe": return "Ce projet est en cours d'utilisation : ferme ses chats puis réessaie."
        case "invalide": return "Nom refusé : il est vide, déjà pris ou contient « / »."
        case "refuse": return "Ce dossier ne peut pas être renommé."
        case "introuvable": return "Dossier du projet introuvable."
        default: return "Renommage impossible."
        }
    }

    /// Avis de réussite, d'après le nouveau chemin renvoyé.
    static func reussite(_ nouveau: String) -> String {
        return "Projet renommé : \(Fichiers.nom(nouveau))"
    }
}
