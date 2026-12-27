import Foundation

/// Une session du réseau, chat ou terminal (`jarvis.state`).
struct SessionParc: LisibleJSON {
    var name = ""
    var kind = ""
    var chatId: String?
    var sessionId = ""
    var title = ""
    var project = ""
    var cwd = ""
    var state = ""
    var etat = ""
    var started: Double = 0
    var machine: String?
    var nomMachine: String?
    var ici = false
    var sousAgents = 0

    init(json j: JSON) {
        name = j.texte("name")
        kind = j.texte("kind")
        chatId = j.texteOuNul("chat_id")
        sessionId = j.texte("session_id")
        title = j.texte("title")
        project = j.texte("project")
        cwd = j.texte("cwd")
        state = j.texte("state")
        etat = j.texte("state_label")
        started = j.double("started")
        machine = j.texteOuNul("machine")
        nomMachine = j.texteOuNul("machine_name")
        ici = j.bool("local_machine")
        sousAgents = j.entier("subagents_running")
    }
}

struct MachineParc: LisibleJSON {
    var id = ""
    var nom = ""
    var online = false
    var illisible = false
    var cores: Double = 0
    var load: Double?
    var memoire: Double = 0
    var memoireTotale: Double = 0

    init(json j: JSON) {
        id = j.texte("id")
        nom = j.texteOuNul("name") ?? id
        online = j.bool("online")
        illisible = online && !j.bool("reachable", true)
        cores = j.double("cores")
        load = j.doubleOuNul("load")
        memoire = j.double("mem_used")
        memoireTotale = j.double("mem_total")
    }
}

/// Réponse de `jarvis.state`.
struct EtatParc: LisibleJSON {
    var machines: [MachineParc] = []
    var sessions: [SessionParc] = []
    var erreurs: [String] = []

    init(json j: JSON) {
        machines = j.liste("machines").map { MachineParc(json: $0) }
        sessions = j.liste("sessions").map { SessionParc(json: $0) }
        erreurs = j.liste("errors").map { "\($0.texte("machine")) : \($0.texte("message"))" }
    }
}

/// Courriel (`sujet`, `boite`) ou conversation du téléphone (dernier texte), triés par Jarvis.
struct MessageALire: LisibleJSON {
    var par = ""
    var titre = ""
    var detail = ""

    init(json j: JSON) {
        let courriel = j.texte("par") == "courriel"
        par = courriel ? "Courriel" : j.texte("par")
        let sujet = j.texte("sujet")
        titre = courriel ? (sujet.isEmpty ? "Sans objet" : sujet) : j.texte("de")
        detail = courriel ? [Accueil.expediteur(j.texte("de")), j.texte("boite")].filter { !$0.isEmpty }.joined(separator: " · ")
            : (j.liste("messages").last?.texte("texte") ?? "")
    }
}

/// Brief de Jarvis (`jarvis.live {chemin: "accueil"}`) : à l'écran seulement, sans modèle.
struct BriefAccueil: LisibleJSON {
    struct Moment {
        let heure: String
        let titre: String
        let detail: String
    }

    var journee: [Moment] = []
    var nonLus = 0
    var aLire = 0
    var messages: [MessageALire] = []
    var ecartes = 0
    var terminees: [String] = []
    var travaux: [(projet: String, etat: String)] = []
    var erreurs: [String] = []
    var pasRelie: [String] = []

    init(json j: JSON) {
        func heure(_ d: String) -> String { return String(d.dropFirst(11).prefix(5)) }
        // les journées entières (sans heure) en tête
        journee = (j.liste("rendez_vous").map { r in
            Moment(heure: r.bool("journee_entiere") ? "" : heure(r.texte("debut")), titre: r.texte("titre"), detail: r.texte("lieu"))
        } + j.liste("rappels").map { r in Moment(heure: heure(r.texte("quand")), titre: r.texte("texte"), detail: "Rappel") })
            .sorted { $0.heure < $1.heure }
        nonLus = j.entier("non_lus")
        aLire = j.entier("a_lire")
        messages = j.liste("messages_a_lire").map { MessageALire(json: $0) }
        let e = j["ecartes"] ?? .nul
        ecartes = ["lettres_d_information", "courriels_automatiques", "messages_de_groupe", "messages_sans_suite"]
            .reduce(0) { $0 + e.entier($1) }
        terminees = j.listeTextes("sessions_terminees")
        travaux = j.liste("travaux").map { ($0.texte("projet"), $0.texte("etat")) }
        erreurs = j.listeTextes("erreurs")
        pasRelie = j.listeTextes("pas_relie")
    }
}

/// Logique de l'accueil, sans interface (mêmes règles que `accueil.js`).
enum Accueil {
    static let maxRepos = 5
    private static let rangs = ["waiting": 0, "working": 1, "idle": 2, "suspended": 3, "stopped": 4]

    static func salut(_ heure: Int) -> String { return heure >= 18 || heure < 4 ? "Bonsoir" : "Bonjour" }

    static func pluriel(_ n: Int, _ mot: String) -> String { return "\(n) \(mot)\(n > 1 ? "s" : "")" }

    /// Celles qui attendent, puis au travail, puis quelques-unes au repos (les plus récentes).
    static func ranger(_ sessions: [SessionParc], max: Int = maxRepos) -> (montrees: [SessionParc], reste: Int) {
        let tri = sessions.sorted { a, b in
            let ra = rangs[a.state] ?? 9, rb = rangs[b.state] ?? 9
            return ra == rb ? a.started > b.started : ra < rb
        }
        let montrees = tri.filter { $0.state == "waiting" || $0.state == "working" } + tri.filter { $0.state == "idle" }.prefix(max)
        return (montrees, tri.count - montrees.count)
    }

    static func phrase(_ parc: EtatParc?, _ brief: BriefAccueil?) -> String {
        var out: [String] = []
        if let p = parc {
            let n = p.sessions.filter { $0.state == "waiting" }.count
            let t = p.sessions.filter { $0.state == "working" }.count
            out.append(n > 0 ? "\(pluriel(n, "session")) \(n > 1 ? "attendent" : "attend") ta réponse" : "Aucune session ne t'attend")
            if t > 0 { out.append("\(t) au travail") }
        }
        if let b = brief, b.aLire > 0 { out.append("\(pluriel(b.aLire, "message")) à lire") }
        return out.joined(separator: " · ")
    }

    /// « Nom <adresse> » → le nom.
    static func expediteur(_ de: String) -> String {
        guard let i = de.firstIndex(of: "<"), let f = de.lastIndex(of: ">"), i < f else { return de.isEmpty ? "Inconnu" : de }
        let nom = de[..<i].trimmingCharacters(in: CharacterSet(charactersIn: "\" "))
        return nom.isEmpty ? String(de[de.index(after: i)..<f]) : nom
    }

    static func charge(_ m: MachineParc) -> String {
        if !m.online { return "hors ligne" }
        if m.illisible { return "en ligne, sessions illisibles" }
        var out: [String] = []
        if let l = m.load, m.cores > 0 { out.append("processeur \(Int((l / m.cores * 100).rounded())) %") }
        if m.memoireTotale > 0 { out.append("mémoire \(Int((m.memoire / m.memoireTotale * 100).rounded())) %") }
        return out.isEmpty ? "en ligne" : out.joined(separator: " · ")
    }
}
