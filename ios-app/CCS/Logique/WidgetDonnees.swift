import Foundation

/*
 * Widget d'avancement (phase 71) : logique pure et stockage, partagés par l'appli et l'extension
 * WidgetKit (`WidgetCCS`). Ce fichier ne dépend que de Foundation, `JSON`, `Format`/`EtatChat` et
 * `GroupeSon` (résolution du groupe d'applis), tous compilés aussi dans l'extension.
 */

/// Une session de `chat.list` réduite à ce que le widget montre (lue par l'appli ou par le widget).
struct SessionWidget: Equatable {
    var cwd = ""
    var state = ""
    var tache: Int?
    var global: Int?
    var libelle = ""

    init(cwd: String, state: String, tache: Int? = nil, global: Int? = nil, libelle: String = "") {
        self.cwd = cwd
        self.state = state
        self.tache = tache.map(SessionWidget.borne)
        self.global = global.map(SessionWidget.borne)
        self.libelle = libelle
    }

    /// Élément de `chat.list` ; mêmes règles que `Avancement` : pas de `task` numérique, pas de barres.
    init(json j: JSON) {
        cwd = j.texte("cwd")
        state = j.texte("state")
        if let p = j["progress"], case .objet = p, let t = p.entierOuNul("task") {
            tache = SessionWidget.borne(t)
            global = p.entierOuNul("overall").map(SessionWidget.borne)
            libelle = p.texte("label").trimmingCharacters(in: .whitespacesAndNewlines)
        }
    }

    static func borne(_ n: Int) -> Int { return min(100, max(0, n)) }
}

/// Une ligne du widget : nom du dossier, état dit en français, barres « Tâche » et « Global ».
struct LigneWidget: Codable, Equatable {
    var titre: String
    var etat: String
    var tache: Int?
    var global: Int?
    var libelle: String

    /// Barres à montrer (rien sans `tache`, comme `progress.js` du web).
    var aBarres: Bool { return tache != nil }
}

/// Ce que le widget montre, gardé entre deux lectures : lignes retenues, nombre total de sessions
/// en cours et heure de la lecture (secondes depuis 1970).
struct DonneesWidget: Codable, Equatable {
    var lignes: [LigneWidget] = []
    var total = 0
    var misAJour: Double = 0
}

/// Ce qu'il faut au widget pour faire lui-même `chat.list` (copie des identifiants du trousseau,
/// que l'extension ne peut pas lire).
struct ConfigWidget: Codable, Equatable {
    var serveur: String
    var jeton: String?
    var cookies: String?

    /// Même authentification que `Identifiants.authentifier`.
    func authentifier(_ r: inout URLRequest) {
        if let j = jeton { r.setValue("Bearer " + j, forHTTPHeaderField: "Authorization") }
        if let c = cookies {
            r.httpShouldHandleCookies = false
            r.setValue(c, forHTTPHeaderField: "Cookie")
        }
    }
}

/// Mise en forme du widget d'avancement (mêmes règles que `logique/Widget.kt` d'Android).
enum WidgetAvancement {
    /// Genre du widget (`kind` de WidgetKit), pour `WidgetCenter.reloadTimelines(ofKind:)`.
    static let genre = "CCSAvancement"
    /// Sessions montrées au plus (taille moyenne ; la petite en montre 2).
    static let max = 4
    /// Au-delà, les données gardées sont relues par le widget (s'il a la config).
    static let perime: Double = 30 * 60

    static let titre = "CCS · en cours"
    static let aucune = "Aucune session en cours."
    static let ouvreCCS = "Ouvre CCS pour te connecter."

    /**
     * Lignes du widget : d'abord les sessions qui ont un avancement, puis celles qui attendent une
     * réponse, travaillent, sont prêtes, enfin arrêtées (ordre du pont gardé à égalité) ; `max` au plus.
     */
    static func depuis(_ sessions: [SessionWidget], maintenant: Double, max: Int = WidgetAvancement.max) -> DonneesWidget {
        let tries = sessions.enumerated().sorted { a, b in
            let ca = (a.element.tache == nil ? 1 : 0, rang(EtatChat.de(a.element.state).ton), a.offset)
            let cb = (b.element.tache == nil ? 1 : 0, rang(EtatChat.de(b.element.state).ton), b.offset)
            return ca < cb
        }
        let lignes = tries.prefix(Swift.max(0, max)).map { ligne($0.element) }
        return DonneesWidget(lignes: Array(lignes), total: sessions.count, misAJour: maintenant)
    }

    static func ligne(_ s: SessionWidget) -> LigneWidget {
        let titre = Format.base(s.cwd)
        return LigneWidget(titre: titre.isEmpty ? "(sans dossier)" : titre,
                           etat: EtatChat.de(s.state).libelle,
                           tache: s.tache,
                           global: s.tache == nil ? nil : s.global,
                           libelle: s.tache == nil ? "" : s.libelle)
    }

    private static func rang(_ t: EtatChat.Ton) -> Int {
        switch t {
        case .attente: return 0
        case .occupe: return 1
        case .pret: return 2
        case .arret: return 3
        }
    }

    /// Sessions du résultat de `chat.list`.
    static func sessions(json: JSON) -> [SessionWidget] {
        return json.liste("chats").map { SessionWidget(json: $0) }
    }

    /// « Tâche 40 % », « Global 75 % » : même texte que l'appli et le web.
    static func texteBarre(_ nom: String, _ valeur: Int) -> String {
        return "\(nom) \(SessionWidget.borne(valeur)) %"
    }

    /// Ligne sous le titre d'une session : état, puis le libellé s'il y en a un.
    static func sousTitre(_ l: LigneWidget) -> String {
        return l.libelle.isEmpty ? l.etat : "\(l.etat) · \(l.libelle)"
    }

    /// Texte affiché à la place de la liste : pas connecté, ou rien en cours.
    static func messageVide(_ d: DonneesWidget?) -> String? {
        guard let d = d else { return ouvreCCS }
        return d.lignes.isEmpty ? aucune : nil
    }

    /// Pied : « +2 autres · à 14:05 » (autres que les `montrees` premières lignes) ; vide sans lecture.
    static func pied(_ d: DonneesWidget?, montrees: Int? = nil, fuseau: TimeZone = .current) -> String {
        guard let d = d, d.misAJour > 0 else { return "" }
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = fuseau
        f.dateFormat = "HH:mm"
        let quand = "à " + f.string(from: Date(timeIntervalSince1970: d.misAJour))
        let autres = d.total - Swift.min(d.lignes.count, montrees ?? d.lignes.count)
        if autres == 1 { return "+1 autre · \(quand)" }
        if autres > 1 { return "+\(autres) autres · \(quand)" }
        return quand
    }

    /// Le widget doit-il relire lui-même (rien de gardé, ou lecture de plus de 30 min) ?
    static func aRelire(_ d: DonneesWidget?, maintenant: Double) -> Bool {
        guard let d = d else { return true }
        return maintenant - d.misAJour >= perime
    }

    /// L'appli doit-elle redessiner le widget ? Oui si ce qu'il montre change, ou toutes les 10 min
    /// (heure du pied) : la veille relit `chat.list` chaque minute, inutile de le redessiner autant.
    static func aRedessiner(avant: DonneesWidget?, apres: DonneesWidget) -> Bool {
        guard let a = avant else { return true }
        return a.lignes != apres.lignes || a.total != apres.total || apres.misAJour - a.misAJour >= 600
    }

    static func encoder(_ d: DonneesWidget) -> Data? { return try? JSONEncoder().encode(d) }

    /// Données gardées, ou nil si rien n'est gardé ou si c'est illisible.
    static func decoder(_ donnees: Data?) -> DonneesWidget? {
        guard let x = donnees else { return nil }
        return try? JSONDecoder().decode(DonneesWidget.self, from: x)
    }

    /// Aperçu de la galerie des widgets.
    static let exemple = DonneesWidget(lignes: [
        LigneWidget(titre: "CCS", etat: "Claude travaille", tache: 60, global: 35, libelle: "Widget iPhone"),
        LigneWidget(titre: "Sonde", etat: "attend ta réponse", tache: nil, global: nil, libelle: ""),
    ], total: 2, misAJour: Date().timeIntervalSince1970)
}

/**
 * Stockage dans le groupe d'applis (le même que l'extension de diffusion) : l'appli y écrit les
 * sessions lues et la config, le widget les lit. Sans groupe (appli non signée avec le droit),
 * rien n'est écrit et le widget dit « Ouvre CCS ».
 */
enum StockWidget {
    private enum Cle {
        static let donnees = "widget.donnees"
        static let config = "widget.config"
    }

    private static var stock: UserDefaults? {
        return GroupeSon.disponible ? UserDefaults(suiteName: GroupeSon.groupe) : nil
    }

    static func lireDonnees() -> DonneesWidget? {
        return WidgetAvancement.decoder(stock?.data(forKey: Cle.donnees))
    }

    static func ecrireDonnees(_ d: DonneesWidget?) {
        guard let s = stock else { return }
        if let d = d, let x = WidgetAvancement.encoder(d) { s.set(x, forKey: Cle.donnees) } else { s.removeObject(forKey: Cle.donnees) }
    }

    static func lireConfig() -> ConfigWidget? {
        guard let x = stock?.data(forKey: Cle.config) else { return nil }
        return try? JSONDecoder().decode(ConfigWidget.self, from: x)
    }

    static func ecrireConfig(_ c: ConfigWidget?) {
        guard let s = stock else { return }
        if let c = c, let x = try? JSONEncoder().encode(c) { s.set(x, forKey: Cle.config) } else { s.removeObject(forKey: Cle.config) }
    }
}
