import Foundation

/**
 * Images jointes à un message de l'utilisateur, relues dans le journal de la conversation par
 * `conversations.images` (`{path, uuid}` → `{images: [{media_type, data}]}`, 5 au plus). Partie
 * logique : lecture de la réponse et rythme des essais (`imageLoader` de `web/chat.js`).
 */
struct ImagesJointes: LisibleJSON {
    /// Une image jointe : son type et ses octets (base64 décodé).
    struct Piece: Equatable {
        var typeMedia: String
        var donnees: Data
    }

    /// Le pont n'en renvoie pas plus ; au-delà, ignorées.
    static let maximum = 5

    var pieces: [Piece] = []

    init(json j: JSON) {
        pieces = Array(j.liste("images").compactMap { ImagesJointes.piece($0) }.prefix(ImagesJointes.maximum))
    }

    /// Une entrée de la liste ; nil si ce n'est pas une image ou si le base64 est vide ou illisible.
    static func piece(_ j: JSON) -> Piece? {
        let type = j.texte("media_type").trimmingCharacters(in: .whitespaces).lowercased()
        guard type.isEmpty || type.hasPrefix("image/") else { return nil }
        let b64 = j.texte("data")
        guard !b64.isEmpty, let d = Data(base64Encoded: b64, options: .ignoreUnknownCharacters), !d.isEmpty else { return nil }
        return Piece(typeMedia: type.isEmpty ? "image/png" : type, donnees: d)
    }

    /// Nombre d'essais : un message qui vient d'être envoyé peut ne pas être encore écrit au journal.
    static func essais(recent: Bool) -> Int { return recent ? 4 : 1 }

    /// Attente avant l'essai `i` (0 pour le premier), en secondes : 1,5 s × i.
    static func attente(avant i: Int) -> Double { return 1.5 * Double(max(0, i)) }

    /// Bulle de ce fil (clé `u…`) et non relue de l'historique (clé `h…`) : elle vient d'être envoyée.
    static func recent(cle: String) -> Bool { return !cle.hasPrefix("h") }
}
