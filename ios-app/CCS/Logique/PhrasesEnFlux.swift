import Foundation

/**
 * Phrases d'une réponse qui s'écrit, pour les lire dès qu'elles sont complètes (conversation
 * vocale). Même découpage que `phrases.js` (web) et `PhrasesEnFlux.kt` (Android).
 *
 * Une phrase finit à la fin d'une ligne, ou à un « . ! ? … » suivi d'un blanc : ni « 2.31 », ni les
 * adresses, ni « M. Dupont » ne sont coupés. Les blocs de code (```ccs compris) sont sautés.
 * Chaque phrase n'est rendue qu'une fois : ni le message entier qui remplace le flux partiel, ni
 * un rejeu ne la font relire. Sans UIKit ni voix : testé dans `PhrasesEnFluxTests`.
 */
struct PhrasesEnFlux {
    private var textes: [String: String] = [:]       // message -> texte partiel en cours
    private var dites: [String: [String]] = [:]      // message -> phrases déjà rendues
    private var ordre: [String] = []                 // messages partiels, dans l'ordre d'arrivée

    mutating func morceau(_ id: String, _ delta: String) -> [String] {
        if textes[id] == nil { ordre.append(id) }
        let texte = (textes[id] ?? "") + delta
        textes[id] = texte
        return neuves(id, PhrasesEnFlux.phrases(texte, fini: false))
    }

    /// Le texte entier d'un bloc du message : il remplace ce qui s'écrivait.
    mutating func complet(_ id: String, _ texte: String) -> [String] {
        textes[id] = nil
        ordre.removeAll { $0 == id }
        return neuves(id, PhrasesEnFlux.phrases(texte, fini: true))
    }

    /// Fin du tour : ce qui restait sans message entier.
    mutating func reste() -> [String] {
        var out: [String] = []
        for id in ordre { out += complet(id, textes[id] ?? "") }
        return out
    }

    private mutating func neuves(_ id: String, _ liste: [String]) -> [String] {
        var deja = dites[id] ?? []
        var out: [String] = []
        var j = 0
        for p in liste {
            if let k = deja[j...].firstIndex(of: p) { j = k + 1; continue }
            deja.append(p)
            out.append(p)
            j = deja.count
        }
        dites[id] = deja
        return out
    }

    // MARK: découpage

    private static let abreviations: Set<String> = ["m", "mm", "mme", "mlle", "dr", "pr", "me", "st", "ste",
                                                    "p", "cf", "ex", "env", "n", "vol", "fig", "art", "chap",
                                                    "bd", "av", "vs"]

    /// Les phrases complètes d'un texte en Markdown ; `fini` : plus rien ne viendra après.
    static func phrases(_ markdown: String, fini: Bool = true) -> [String] {
        let lignes = markdown.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: "\n")
        var out: [String] = []
        var cloture = ""
        for (n, brute) in lignes.enumerated() {
            let ouverte = !fini && n == lignes.count - 1
            var t = brute.trimmingCharacters(in: .whitespaces)
            if !cloture.isEmpty {
                if t.hasPrefix(cloture) { cloture = "" }
                continue
            }
            if let r = t.range(of: "^(`{3,}|~{3,})", options: .regularExpression) {
                cloture = String(t[r])
                continue
            }
            if correspond(t, "^([-*_])(\\s*\\1){2,}$") || correspond(t, "^\\|?\\s*:?-+:?\\s*(\\|\\s*:?-+:?\\s*)*\\|?$") { continue }
            if t.hasPrefix("|") {                              // ligne de tableau : entière ou rien
                if !ouverte {
                    out.append(t.split(separator: "|")
                        .map { $0.trimmingCharacters(in: .whitespaces) }
                        .filter { !$0.isEmpty }
                        .joined(separator: ", "))
                }
                continue
            }
            t = remplacer(t, "^#{1,6}\\s+", "")
            t = remplacer(t, "^(>\\s?)+", "")
            t = remplacer(t, "^([-*+]|\\d{1,3}[.)])\\s+(\\[[ xX]\\]\\s+)?", "")
            // le blanc final compte tant que la ligne s'écrit
            if !ouverte { t = t.trimmingCharacters(in: .whitespaces) }
            out += couper(Array(t), ouverte: ouverte)
        }
        return out.map(nette).filter { !$0.isEmpty }
    }

    /// Coupe une ligne en phrases ; `ouverte` : la ligne s'écrit encore, sa fin n'est pas rendue.
    private static func couper(_ ligne: [Character], ouverte: Bool) -> [String] {
        let fins: Set<Character> = [".", "!", "?", "…"]
        let fermantsPermis: Set<Character> = [")", "]", "\"", "'", "”", "*", "_"]
        var out: [String] = []
        var debut = 0
        var code = false
        var crochets = 0
        var i = 0
        while i < ligne.count {
            let c = ligne[i]
            if c == "`" { code.toggle() }
            else if !code && c == "[" { crochets += 1 }
            else if !code && c == "]" && crochets > 0 { crochets -= 1 }
            if code || crochets > 0 || !fins.contains(c) { i += 1; continue }
            var j = i + 1
            while j < ligne.count && fins.contains(ligne[j]) { j += 1 }
            let seul = c == "." && j == i + 1
            let finPoints = j
            while j < ligne.count && fermantsPermis.contains(ligne[j]) { j += 1 }
            if j < ligne.count && ligne[j] == "»" { j += 1 }
            else if j + 1 < ligne.count && ligne[j].isWhitespace && ligne[j + 1] == "»" { j += 2 }
            if j >= ligne.count || !ligne[j].isWhitespace { i = max(j, finPoints); continue }
            var k = j
            while k < ligne.count && ligne[k].isWhitespace { k += 1 }
            i = j
            if k >= ligne.count { continue }                   // la suite dira si la phrase est finie
            if c == "." && ligne[k].isLowercase { continue }   // « etc. et », « env. trois »
            if seul {
                var d = finPoints - 1
                while d > 0 && ligne[d - 1].isLetter { d -= 1 }
                let mot = String(ligne[d..<(finPoints - 1)])
                if abreviations.contains(mot.lowercased()) || (mot.count == 1 && mot.first?.isUppercase == true) { continue }
            }
            out.append(String(ligne[debut..<j]))
            debut = k
        }
        if !ouverte && debut < ligne.count { out.append(String(ligne[debut...])) }
        return out
    }

    /// Une phrase débarrassée du Markdown ; "" s'il n'y reste rien à dire.
    private static func nette(_ phrase: String) -> String {
        var t = remplacer(phrase, "!\\[([^\\]]*)\\]\\([^)]*\\)", "$1")
        t = remplacer(t, "\\[([^\\]]*)\\]\\([^)]*\\)", "$1")
        t = remplacer(t, "<?https?://[^\\s)\\]>]*[^\\s)\\]>.,;:!?»\"']>?", "lien")
        t = remplacer(t, "`|\\*|~~", "")
        t = remplacer(t, "(^|[^\\p{L}\\p{N}])_{1,2}([^_]+?)_{1,2}(?![\\p{L}\\p{N}])", "$1$2")
        t = remplacer(t, "\\s+", " ").trimmingCharacters(in: .whitespaces)
        return t.contains { $0.isLetter || $0.isNumber } ? t : ""
    }

    private static func correspond(_ s: String, _ motif: String) -> Bool {
        return s.range(of: motif, options: .regularExpression) != nil
    }

    private static func remplacer(_ s: String, _ motif: String, _ par: String) -> String {
        return s.replacingOccurrences(of: motif, with: par, options: .regularExpression)
    }
}
