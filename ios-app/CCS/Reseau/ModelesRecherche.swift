import Foundation

// MARK: recherche dans toutes les conversations (phase 76)

/**
 * Réponse de `conversations.search_all` : conversations où les mots apparaissent, les plus récentes
 * d'abord. `partial` : la recherche s'est arrêtée avant la fin (trop de journaux).
 */
struct ResultatsRecherche: LisibleJSON, Equatable {
    var results: [ResultatRecherche] = []
    var count = 0
    var partial = false
    var scanned = 0

    init(json j: JSON) {
        results = j.liste("results").map { ResultatRecherche(json: $0) }
        count = j.entier("count")
        partial = j.bool("partial")
        scanned = j.entier("scanned")
    }
}

/// Une conversation trouvée : de quoi l'ouvrir (`path`, `session_id`, `cwd`) et ses extraits.
struct ResultatRecherche: LisibleJSON, Equatable, Identifiable {
    var sessionId = ""
    var cwd = ""
    var title = ""
    var path = ""
    var misAJour: Double = 0
    var hits: [Extrait] = []

    var id: String { path.isEmpty ? sessionId : path }

    init(json j: JSON) {
        sessionId = j.texte("session_id")
        cwd = j.texte("cwd")
        title = j.texte("title")
        path = j.texte("path")
        misAJour = j.double("updated_at")
        hits = j.liste("hits").map { Extrait(json: $0) }
    }
}

/**
 * Un message qui contient les mots. `marks` : passages à surligner, `[début, fin]` en points de code
 * (indices Python) dans `excerpt`. `at` : horodatage Unix du message, s'il est connu.
 */
struct Extrait: LisibleJSON, Equatable {
    var role = ""
    var excerpt = ""
    var marks: [[Int]] = []
    var msgId = ""
    var at: Double?

    init(json j: JSON) {
        role = j.texte("role")
        excerpt = j.texte("excerpt")
        marks = j.liste("marks").map { m in (m.tableau ?? []).compactMap { $0.nombre.map { Int($0) } } }
        msgId = j.texte("msg_id")
        at = j.doubleOuNul("at")
    }
}

/// Un fichier trouvé par `machines.search` : par son nom (`line` absent) ou à une ligne.
struct FichierTrouve: LisibleJSON, Equatable {
    var root = ""
    var path = ""
    var name = ""
    var line: Int?
    var excerpt = ""
    var marks: [[Int]] = []

    var chemin: String { "\(root)/\(path)" }

    init(json j: JSON) {
        root = j.texte("root")
        path = j.texte("path")
        name = j.texte("name")
        line = j.entierOuNul("line")
        excerpt = j.texte("excerpt")
        marks = Extrait(json: j).marks
    }
}

/// Une tâche (`task`) ou un travail distant (`job`) dont le texte contient les mots.
struct TacheTrouvee: LisibleJSON, Equatable, Identifiable {
    var kind = ""
    var ident = ""
    var title = ""
    var state = ""
    var at: Double?
    var cwd = ""
    var excerpt = ""
    var marks: [[Int]] = []

    var id: String { "\(kind)-\(ident)" }

    init(json j: JSON) {
        kind = j.texte("kind")
        ident = j.texte("id")
        title = j.texte("title")
        state = j.texte("state")
        at = j.doubleOuNul("at")
        cwd = j.texte("cwd")
        excerpt = j.texte("excerpt")
        marks = Extrait(json: j).marks
    }
}

/// Réponse de `machines.search` : ce qu'une machine a trouvé.
struct ResultatsMachine: LisibleJSON, Equatable {
    var conversations: [ResultatRecherche] = []
    var files: [FichierTrouve] = []
    var tasks: [TacheTrouvee] = []
    var partielle = false

    init(json j: JSON) {
        conversations = j.liste("conversations").map { ResultatRecherche(json: $0) }
        files = j.liste("files").map { FichierTrouve(json: $0) }
        tasks = j.liste("tasks").map { TacheTrouvee(json: $0) }
        partielle = (j["partial"]?.objet ?? [:]).values.contains { $0.booleen == true }
    }

    /// Les lignes trouvées de chaque fichier, dans l'ordre reçu.
    var fichiers: [(chemin: String, lignes: [FichierTrouve])] {
        var ordre: [String] = []
        var par: [String: [FichierTrouve]] = [:]
        for f in files {
            if par[f.chemin] == nil { ordre.append(f.chemin) }
            par[f.chemin, default: []].append(f)
        }
        return ordre.map { (chemin: $0, lignes: par[$0] ?? []) }
    }

    func nombre(_ t: TypeResultat) -> Int {
        switch t {
        case .tout: return conversations.count + fichiers.count + tasks.count
        case .conversations: return conversations.count
        case .fichiers: return fichiers.count
        case .taches: return tasks.count
        }
    }

    /// Résultats du projet et de la période choisis (un fichier n'a pas de date : toujours gardé).
    func filtrer(projet: String?, periode: PeriodeRecherche, maintenant: Double = Date().timeIntervalSince1970) -> ResultatsMachine {
        let seuil = RechercheGlobale.depuis(periode, maintenant: maintenant) ?? 0
        var r = self
        r.conversations = RechercheGlobale.filtrer(conversations, periode, maintenant: maintenant).filter { projet == nil || $0.cwd == projet }
        r.files = files.filter { projet == nil || $0.root == projet }
        r.tasks = tasks.filter { (projet == nil || $0.cwd == projet) && ($0.at ?? 0) >= seuil }
        return r
    }
}

/// Réponse de `machines.search_task` : le journal d'une tâche trouvée.
struct DetailTache: LisibleJSON {
    var title = ""
    var cwd = ""
    var sessionId: String?
    var lines: [String] = []

    init(json j: JSON) {
        title = j.texte("title")
        cwd = j.texte("cwd")
        sessionId = j.texteOuNul("session_id")
        lines = j.listeTextes("lines")
    }
}

enum TypeResultat: String, CaseIterable, Identifiable {
    case tout, conversations, fichiers, taches

    var id: String { rawValue }

    var libelle: String {
        switch self {
        case .tout: return "Tout"
        case .conversations: return "Conversations"
        case .fichiers: return "Fichiers"
        case .taches: return "Tâches"
        }
    }
}

/// Période du filtre par date, appliqué par l'appli sur `updated_at`.
enum PeriodeRecherche: String, CaseIterable, Identifiable {
    case aujourdhui, semaine, mois, tout

    var id: String { rawValue }

    var libelle: String {
        switch self {
        case .aujourdhui: return "Aujourd'hui"
        case .semaine: return "7 jours"
        case .mois: return "30 jours"
        case .tout: return "Tout"
        }
    }
}

/// Logique de la recherche dans toutes les conversations, sans interface (testable).
enum RechercheGlobale {
    /// Longueur minimale (`MIN_QUERY` du serveur) et maximale (`search_all` refuse au-delà).
    static let min = 2
    static let max = 200

    /// Horodatage Unix à partir duquel une conversation passe le filtre, nil pour « Tout ».
    static func depuis(_ p: PeriodeRecherche, maintenant: Double, fuseau: TimeZone = .current) -> Double? {
        switch p {
        case .aujourdhui:
            var cal = Calendar(identifier: .gregorian)
            cal.timeZone = fuseau
            return cal.startOfDay(for: Date(timeIntervalSince1970: maintenant)).timeIntervalSince1970
        case .semaine: return maintenant - 7 * 86400
        case .mois: return maintenant - 30 * 86400
        case .tout: return nil
        }
    }

    /// Résultats mis à jour pendant la période choisie.
    static func filtrer(_ r: [ResultatRecherche], _ p: PeriodeRecherche,
                        maintenant: Double = Date().timeIntervalSince1970,
                        fuseau: TimeZone = .current) -> [ResultatRecherche] {
        guard let seuil = depuis(p, maintenant: maintenant, fuseau: fuseau) else { return r }
        return r.filter { $0.misAJour >= seuil }
    }

    /**
     * Découpe `texte` en morceaux (texte, surligné) d'après les marques (comme `highlight` de
     * `search-all.js`). Les indices sont en points de code (scalaires Unicode) ; une marque invalide
     * (qui recule, vide ou qui dépasse) est ignorée.
     */
    static func morceaux(_ texte: String, _ marks: [[Int]]) -> [(texte: String, surligne: Bool)] {
        let points = Array(texte.unicodeScalars)
        func bout(_ a: Int, _ b: Int) -> String {
            var s = String.UnicodeScalarView()
            s.append(contentsOf: points[a..<b])
            return String(s)
        }
        var out: [(texte: String, surligne: Bool)] = []
        var at = 0
        for m in marks {
            guard m.count == 2 else { continue }
            let s = m[0], e = m[1]
            if s < at || e <= s || e > points.count { continue }
            if s > at { out.append((bout(at, s), false)) }
            out.append((bout(s, e), true))
            at = e
        }
        if at < points.count { out.append((bout(at, points.count), false)) }
        return out
    }

    /// « Vous » ou « Claude ».
    static func role(_ r: String) -> String { r == "user" ? "Vous" : "Claude" }

    /// État d'une tâche dit en clair (`STATES` de `search-all.js`).
    static func etatTache(_ e: String) -> String {
        switch e {
        case "queued", "waiting": return "En attente"
        case "running", "sending": return "En cours"
        case "scheduled": return "Programmée"
        case "done": return "Finie"
        case "failed": return "Échouée"
        case "cancelled": return "Annulée"
        case "stopped": return "Arrêtée"
        default: return e
        }
    }

    /// « 3 messages trouvés dans 2 conversations », plus la mention d'une recherche partielle.
    static func note(_ r: ResultatsRecherche, montres: [ResultatRecherche]? = nil) -> String {
        let l = montres ?? r.results
        let n = l.reduce(0) { $0 + $1.hits.count }
        let c = l.count
        let base = "\(n) message\(n > 1 ? "s" : "") trouvé\(n > 1 ? "s" : "") dans \(c) conversation\(c > 1 ? "s" : "")"
        return r.partial ? base + " · recherche arrêtée avant la fin (précisez les mots)" : base
    }

    /// Message quand rien n'est montré : requête trop courte ou aucun résultat.
    static func vide(_ requete: String, _ r: ResultatsRecherche?) -> String {
        if requete.trimmingCharacters(in: .whitespacesAndNewlines).count < Self.min { return "Tapez au moins deux lettres." }
        if r?.partial == true { return "Rien trouvé dans les conversations les plus récentes." }
        return "Rien trouvé."
    }
}
