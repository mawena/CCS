import Foundation

/**
 * Visionneuse plein écran (`web/viewer.js`, comme l'appli Android) : la façon de montrer un
 * fichier d'après son nom (image, vidéo, son, PDF, texte ou simple fiche), et la galerie des
 * images d'une conversation.
 */
enum Visionneuse {
    /// Au-delà, pas d'aperçu : la fiche propose seulement Enregistrer et Partager (comme le web).
    static let maxVue: Int64 = 100 * 1024 * 1024

    enum Vue: Equatable {
        case image, video, son, pdf, texte, fichier

        var libelle: String {
            switch self {
            case .image: return "Image"
            case .video: return "Vidéo"
            case .son: return "Son"
            case .pdf: return "PDF"
            case .texte: return "Texte"
            case .fichier: return "Fichier"
            }
        }
    }

    private static let images: Set<String> = ["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "ico", "avif", "heic", "heif", "tif", "tiff"]
    private static let videos: Set<String> = ["mp4", "m4v", "webm", "mov", "mkv", "3gp"]
    private static let sons: Set<String> = ["mp3", "ogg", "oga", "opus", "wav", "m4a", "aac", "flac"]

    /// Type de vue d'après le nom (extension, puis nom connu : Makefile, .env…).
    static func vue(_ chemin: String) -> Vue {
        let nom = Fichiers.nom(chemin)
        let ext = Fichiers.extensionDe(nom)
        if images.contains(ext) { return .image }
        if videos.contains(ext) { return .video }
        if sons.contains(ext) { return .son }
        if ext == "pdf" { return .pdf }
        switch Fichiers.genre(nom) {
        case .texte, .code, .config: return .texte
        default: return .fichier
        }
    }

    /// Le lecteur natif (AVKit) ou PDFKit lit un fichier local : il faut le télécharger d'abord.
    static func telechargeAvant(_ v: Vue) -> Bool {
        return v == .video || v == .son || v == .pdf
    }

    /// Trop gros pour l'aperçu (taille inconnue : on essaie).
    static func tropGros(_ taille: Int64?) -> Bool {
        guard let t = taille else { return false }
        return t > maxVue
    }

    private static let cloture = try! NSRegularExpression(pattern: "^[ \\t]*(```|~~~).*?^[ \\t]*\\1[ \\t]*$",
                                                          options: [.anchorsMatchLines, .dotMatchesLineSeparators])
    private static let imageMd = try! NSRegularExpression(pattern: "!\\[[^\\]]*\\]\\(\\s*<?([^)\\s>]+)>?(?:\\s+\"[^\"]*\")?\\s*\\)")

    /**
     * Sources des images Markdown `![alt](src)` des messages, dans l'ordre du fil, sans doublon ni
     * son ou vidéo (ceux-là ont leur lecteur) ; les blocs de code sont ignorés.
     */
    static func imagesDesTextes(_ textes: [String]) -> [String] {
        var vues: [String] = []
        var deja = Set<String>()
        for t in textes where t.contains("![") {
            let tout = NSRange(t.startIndex..., in: t)
            let sans = cloture.stringByReplacingMatches(in: t, range: tout, withTemplate: "")
            for m in imageMd.matches(in: sans, range: NSRange(sans.startIndex..., in: sans)) {
                guard let r = Range(m.range(at: 1), in: sans) else { continue }
                let src = String(sans[r])
                if Riche.media(src) == nil && deja.insert(src).inserted {
                    vues.append(src)
                }
            }
        }
        return vues
    }

    /// Textes des messages (les tiens et ceux de Claude) du fil, dans l'ordre.
    static func textesDuFil(_ lignes: [LigneFil]) -> [String] {
        return lignes.compactMap { l in
            guard case .seul(let e, _) = l else { return nil }
            switch e {
            case .toi(let m): return m.texte
            case .claude(let m): return m.texte
            default: return nil
            }
        }
    }

    /// La galerie à faire défiler et la page de départ ; une image absente de la liste reste seule.
    static func galerie(_ images: [String], _ touchee: String) -> (images: [String], depart: Int) {
        guard let i = images.firstIndex(of: touchee) else { return ([touchee], 0) }
        return (images, i)
    }
}
