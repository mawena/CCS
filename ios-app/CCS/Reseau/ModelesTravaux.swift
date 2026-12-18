import Foundation

/// Un sous-agent de l'arbre « Travaux » (`chat.works`), avec ceux qu'il a lancés lui-même en dessous.
struct NoeudTravail: LisibleJSON, Identifiable, Equatable {
    var id = ""
    var name = ""
    var type = ""
    var background = false
    /// `running`, `done`, `failed` ou `stopped`.
    var state = "running"
    var started: Double?
    var duration: Int?
    var steps = 0
    /// Dernière étape, par exemple « Bash · ls -la ».
    var last = ""
    var summary = ""
    var children: [NoeudTravail] = []
    init(id: String = "", name: String = "", type: String = "", background: Bool = false, state: String = "running",
         duration: Int? = nil, steps: Int = 0, last: String = "", children: [NoeudTravail] = []) {
        self.id = id
        self.name = name
        self.type = type
        self.background = background
        self.state = state
        self.duration = duration
        self.steps = steps
        self.last = last
        self.children = children
    }
    init(json j: JSON) {
        id = j.texte("id")
        name = j.texte("name")
        type = j.texte("type")
        background = j.bool("background")
        state = j.texteOuNul("state") ?? "running"
        started = j.doubleOuNul("started")
        duration = j.entierOuNul("duration")
        steps = j.entier("steps")
        last = j.texte("last")
        summary = j.texte("summary")
        children = j.liste("children").map { NoeudTravail(json: $0) }
    }
}

/// Réponse de `chat.works` : état de la conversation et arbre de ses sous-agents.
struct TravauxChat: LisibleJSON, Equatable {
    /// `busy`, `idle`, `starting`, `stopped`, `suspended` ou `permission`.
    var state = "idle"
    var engine = "claude"
    var provider = ""
    var model = ""
    var started: Double?
    var costUsd = 0.0
    var running = 0
    var agents: [NoeudTravail] = []
    init(state: String = "idle", engine: String = "claude", model: String = "", costUsd: Double = 0, agents: [NoeudTravail] = []) {
        self.state = state
        self.engine = engine
        self.model = model
        self.costUsd = costUsd
        self.agents = agents
    }
    init(json j: JSON) {
        state = j.texteOuNul("state") ?? "idle"
        engine = j.texteOuNul("engine") ?? "claude"
        provider = j.texte("provider")
        model = j.texte("model")
        started = j.doubleOuNul("started")
        costUsd = j.double("cost_usd")
        running = j.entier("running")
        agents = j.liste("agents").map { NoeudTravail(json: $0) }
    }
}
