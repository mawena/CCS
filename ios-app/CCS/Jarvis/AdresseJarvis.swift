import Foundation

/// Quelles adresses restent dans la page de Jarvis (la sienne, et Portier pour la connexion).
enum AdresseJarvis {
    static func valide(_ texte: String?) -> URL? {
        guard let t = texte, let u = URL(string: t), u.scheme?.lowercased() == "https", u.host != nil else { return nil }
        return u
    }

    /// Même hôte, ou même domaine parent (jarvis.exemple.fr et portier.exemple.fr), en https.
    static func dansLaPage(_ url: URL?, jarvis: URL) -> Bool {
        guard let u = url, u.scheme?.lowercased() == "https",
              let h = u.host?.lowercased(), let j = jarvis.host?.lowercased() else { return false }
        if h == j { return true }
        let parent = j.split(separator: ".").dropFirst()
        return parent.count >= 2 && h.hasSuffix("." + parent.joined(separator: "."))
    }
}
