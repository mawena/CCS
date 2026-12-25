import Foundation

/**
 * Coffre-fort de secrets (phase 87, écran natif phase 89) : état du coffre (`coffre.status`),
 * demande d'ouverture d'une commande (`coffre.ask`), entrées (`coffre.lister`, jamais de valeur),
 * journal (`coffre.journal`) et suivi des événements `coffre.*` du pont. Partie pure (sans réseau
 * ni écran), testée dans `CoffreFortTests`, mêmes règles que `ccs_app/web/coffre.js`.
 *
 * Aucun secret ne passe ici : ni mot de passe maître, ni valeur d'entrée.
 * (`Coffre` tout court est déjà le trousseau de l'appli, d'où le nom `CoffreFort`.)
 */
enum CoffreFort {
    /// Durée d'une demande d'ouverture côté pont (`ASK_MS` de la version web).
    static let dureeDemande: Double = 300
    /// Durée d'ouverture du coffre (`KEEP_MS`).
    static let dureeOuverture: Double = 3600
    /// Tolérance sur l'heure du serveur (`MARGIN_MS`).
    static let marge: Double = 30
    /// Longueur minimale du mot de passe maître (`MIN_MAITRE`).
    static let minMaitre = 8
    /// Durée d'affichage d'une valeur révélée, puis du presse-papiers.
    static let dureeRevelation: Double = 30
    static let dureeCopie: Double = 60

    /// Types d'entrée, dans l'ordre du sélecteur.
    static let types: [(cle: String, libelle: String)] = [
        ("motdepasse", "Mot de passe"),
        ("root", "Root"),
        ("identifiants", "Identifiants"),
        ("jeton", "Jeton"),
        ("note", "Note"),
    ]

    static func libelleType(_ t: String) -> String {
        return types.first(where: { $0.cle == t })?.libelle ?? t
    }

    static func libelleAction(_ a: String) -> String {
        switch a {
        case "ouvert": return "Ouvert"
        case "ferme": return "Fermé"
        case "ajoute": return "Ajouté"
        case "supprime": return "Supprimé"
        case "utilise": return "Utilisé"
        case "revele": return "Révélé"
        case "refuse": return "Refusé"
        case "echec": return "Échec"
        case "permanent": return "Mode permanent"
        case "temporaire": return "Mode temporaire"
        default: return a
        }
    }

    /// Lignes du journal montrées en couleur d'erreur.
    static func actionEnErreur(_ a: String) -> Bool { return a == "echec" || a == "refuse" }

    /**
     * Échéance à l'horloge du téléphone (`deadline` de la version web) : `expire` est donné à
     * l'horloge du serveur ; s'il manque, est déjà passé ou trop loin (horloges décalées), on
     * compte `defaut` à partir de maintenant.
     */
    static func echeance(_ expire: Double?, maintenant: Double, defaut: Double) -> Double {
        guard let e = expire, e.isFinite else { return maintenant + defaut }
        let delta = e - maintenant
        if delta <= 0 || delta > defaut + marge { return maintenant + defaut }
        return e
    }

    /// Message d'un code d'erreur du pont (`errorText`).
    static func texteErreur(code: String?, message: String? = nil) -> String {
        switch code ?? "" {
        case "maitre": return "Mot de passe maître incorrect."
        case "ferme": return "Coffre fermé."
        case "court": return "Au moins \(minMaitre) caractères."
        case "differents": return "Les deux mots de passe ne sont pas identiques."
        case "introuvable": return "Demande expirée ou déjà réglée."
        case "existe": return "Une entrée porte déjà ce nom."
        case "nom": return "Nom invalide (lettres, chiffres, @ . _ -, 64 au plus)."
        case "valeur": return "Valeur vide ou trop longue."
        case "delai": return "Pas de réponse du serveur."
        case "hors_ligne": return "Connexion perdue : réessaie une fois reconnecté."
        default:
            let m = (message ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            if !m.isEmpty { return m }
            let c = (code ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            return c.isEmpty ? "Action impossible." : c
        }
    }

    /// Avis à la fermeture du coffre (`lockedText`).
    static func texteFermeture(_ raison: String) -> String {
        switch raison {
        case "expired": return "Coffre refermé (1 h passée)."
        case "revoke": return "Coffre refermé (révoqué)."
        case "stop": return "Coffre refermé (pont arrêté)."
        default: return "Coffre fermé."
        }
    }

    /// Nom d'entrée valide : `^[A-Za-z0-9@._-]{1,64}$`.
    static func nomValide(_ nom: String) -> Bool {
        let s = nom.unicodeScalars
        guard !s.isEmpty, s.count <= 64 else { return false }
        return s.allSatisfy { c in
            switch c {
            case "A"..."Z", "a"..."z", "0"..."9", "@", ".", "_", "-": return true
            default: return false
            }
        }
    }

    /// Nouveau mot de passe maître et sa confirmation : code d'erreur (`court`, `differents`) ou nil.
    static func verifierMaitre(_ nouveau: String, confirmation: String) -> String? {
        if nouveau.count < minMaitre { return "court" }
        if nouveau != confirmation { return "differents" }
        return nil
    }

    /// Compte à rebours « m:ss » d'une durée en secondes, arrondie au-dessus (`clock`).
    static func compteARebours(_ secondes: Double) -> String {
        guard secondes.isFinite, secondes > 0 else { return texteMinutesSecondes(0) }
        return texteMinutesSecondes(Int(secondes.rounded(.up)))
    }
}

/**
 * Demande `coffre.ask {id, noms, commande, expires_at}` (ou `demande` de `coffre.status`) : ouvrir
 * le coffre, ou, avec `type: "valeur"` (`nom`, `source`, `entree`, `note`), donner la valeur d'une
 * entrée absente.
 */
struct DemandeCoffre: Equatable, Identifiable {
    let id: String
    let noms: [String]
    let commande: String
    /// Fin de la demande, en secondes depuis 1970, à l'horloge de ce téléphone.
    let expire: Double
    /// Entrée dont la valeur est demandée (nil : demande d'ouverture).
    var nom: String? = nil
    var source = ""
    /// Type de l'entrée à créer.
    var entree = ""
    var note = ""

    /// Lit la demande ; nil sans `id`.
    static func lire(_ j: JSON, maintenant: Double) -> DemandeCoffre? {
        let id = j.texte("id").trimmingCharacters(in: .whitespacesAndNewlines)
        if id.isEmpty { return nil }
        let noms = j.liste("noms").compactMap { $0.chaine?.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        let c = (j["commande"]?.chaine ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let fin = CoffreFort.echeance(j.doubleOuNul("expires_at") ?? j.doubleOuNul("expire_a"),
                                      maintenant: maintenant, defaut: CoffreFort.dureeDemande)
        var d = DemandeCoffre(id: id, noms: noms, commande: c.isEmpty ? "Une commande" : c, expire: fin)
        let nom = j.texte("nom").trimmingCharacters(in: .whitespacesAndNewlines)
        if j.texte("type") == "valeur" && !nom.isEmpty {
            d.nom = nom
            d.source = j.texte("source")
            d.entree = j.texte("entree")
            d.note = j.texte("note").trimmingCharacters(in: .whitespacesAndNewlines)
        }
        return d
    }

    /// « ccs root demande : root@lp-work » (`askTitle`).
    var titre: String {
        if let n = nom { return "Valeur de « \(n) » demandée" }
        return "\(commande) demande : " + (noms.isEmpty ? "le coffre" : noms.joined(separator: ", "))
    }

    /// Valeur demandée : d'où elle vient, pourquoi, et ce qu'elle deviendra (`askDetail`).
    var detail: String {
        let de = source.hasPrefix("cli:") ? "Demande venue de \(source.dropFirst(4)). " : ""
        let motif = note.isEmpty ? "" : "Motif : \(note). "
        return de + motif + "La valeur sera rangée dans le coffre (\(CoffreFort.libelleType(entree))) "
            + "et les commandes qui la demandent s'en serviront."
    }

    /// Secondes restantes (0 si finie).
    func restant(maintenant: Double) -> Int {
        return max(0, Int((expire - maintenant).rounded(.up)))
    }
}

/// Réponse de `coffre.status {}` : `{initialise, ouvert, expire_a, restant, nb, demande}`.
struct EtatCoffreFort: LisibleJSON, Equatable {
    let initialise: Bool
    let ouvert: Bool
    /// Fin d'ouverture à l'horloge du serveur (nil si fermé).
    let expireA: Double?
    let restant: Int
    /// Nombre d'entrées (nil si fermé).
    let nb: Int?
    /// Mode permanent : ouvert sans échéance (`expire_a` nul).
    let permanent: Bool
    /// Demande en attente (`demande`), à lire avec `DemandeCoffre.lire`.
    let demande: JSON?

    init(json: JSON) {
        initialise = json.bool("initialise")
        ouvert = json.bool("ouvert")
        expireA = json.doubleOuNul("expire_a")
        restant = max(0, json.entier("restant"))
        nb = json.entierOuNul("nb")
        permanent = json.bool("permanent")
        if let d = json["demande"], d.objet != nil { demande = d } else { demande = nil }
    }
}

/// Entrée de `coffre.lister` : jamais la valeur.
struct EntreeCoffre: Equatable, Identifiable {
    let nom: String
    let type: String
    let identifiant: String
    let note: String
    /// Dernier usage (secondes depuis 1970), nil si jamais utilisée.
    let utilise: Double?
    let usages: Int

    var id: String { return nom }

    static func lire(_ j: JSON) -> EntreeCoffre? {
        let nom = j.texte("nom")
        if nom.isEmpty { return nil }
        let u = j.doubleOuNul("utilise")
        return EntreeCoffre(nom: nom, type: j.texte("type"),
                            identifiant: j.texte("identifiant").trimmingCharacters(in: .whitespacesAndNewlines),
                            note: j.texte("note").trimmingCharacters(in: .whitespacesAndNewlines),
                            utilise: (u ?? 0) > 0 ? u : nil, usages: max(0, j.entier("usages")))
    }

    /// Entrées de la réponse ; nil si le pont répond « coffre fermé » (`error: "ferme"`).
    static func lireListe(_ j: JSON) -> [EntreeCoffre]? {
        if j.texte("error") == "ferme" { return nil }
        return j.liste("entrees").compactMap { EntreeCoffre.lire($0) }
    }

    /// « Mot de passe · charles · utilisé il y a 5 min » (la note est montrée à part).
    func meta(maintenant: Double) -> String {
        let usage = utilise.map { "utilisé " + Format.ilYA($0, maintenant: maintenant) } ?? "jamais utilisé"
        return [CoffreFort.libelleType(type), identifiant, usage].filter { !$0.isEmpty }.joined(separator: " · ")
    }
}

/// Ligne de `coffre.journal` : `{at, nom, action, commande, source}`.
struct LigneJournalCoffre: Equatable, Identifiable {
    /// Rang dans la réponse (le journal n'a pas d'identifiant).
    let id: Int
    let at: Double
    let nom: String
    let action: String
    let commande: String?
    let source: String?

    var libelle: String { return CoffreFort.libelleAction(action) }
    var enErreur: Bool { return CoffreFort.actionEnErreur(action) }

    /// « il y a 3 min · web ».
    func detail(maintenant: Double) -> String {
        return [Format.ilYA(at, maintenant: maintenant), source ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    static func lireJournal(_ j: JSON) -> [LigneJournalCoffre] {
        return j.liste("journal").enumerated().map { (i, l) in
            func facultatif(_ c: String) -> String? {
                let t = (l[c]?.chaine ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                return t.isEmpty ? nil : t
            }
            return LigneJournalCoffre(id: i, at: l.double("at"), nom: l.texte("nom"), action: l.texte("action"),
                                      commande: facultatif("commande"), source: facultatif("source"))
        }
    }
}

/// Événements `coffre.*` reçus du pont.
enum EvCoffre: Equatable {
    case demande(DemandeCoffre)
    case reglee(id: String, ok: Bool)
    case ouvert(expire: Double?)
    /// `coffre.unlocked {expires_at: null}` : ouvert en permanence.
    case ouvertPermanent
    case ferme(raison: String)
    case change
    case utilise(nom: String)

    static func lire(_ nom: String, _ j: JSON, maintenant: Double) -> EvCoffre? {
        switch nom {
        case "coffre.ask": return DemandeCoffre.lire(j, maintenant: maintenant).map { EvCoffre.demande($0) }
        case "coffre.resolved":
            let id = j.texte("id")
            return id.isEmpty ? nil : .reglee(id: id, ok: j.bool("ok"))
        case "coffre.unlocked":
            if case .nul? = j["expires_at"] { return .ouvertPermanent }
            return .ouvert(expire: j.doubleOuNul("expires_at"))
        case "coffre.locked": return .ferme(raison: j.texte("reason"))
        case "coffre.changed": return .change
        case "coffre.used": return .utilise(nom: j.texte("nom"))
        default: return nil
        }
    }
}

/// Ce que l'appli fait des événements : coffre ouvert ou fermé, demande au premier plan, avis.
struct SuiviCoffreFort: Equatable {
    /// Demande d'ouverture en cours (feuille au premier plan tant qu'elle dure).
    private(set) var demande: DemandeCoffre? = nil
    /// Coffre créé ? nil tant que `coffre.status` n'a pas répondu.
    private(set) var initialise: Bool? = nil
    private(set) var ouvert = false
    private(set) var permanent = false
    /// Fin d'ouverture (horloge du téléphone), nil si fermé ou ouvert en permanence.
    private(set) var jusqua: Double? = nil
    /// Nombre d'entrées donné par `coffre.status` (nil si fermé).
    private(set) var nb: Int? = nil

    static let noms = ["coffre.ask", "coffre.resolved", "coffre.unlocked", "coffre.locked", "coffre.changed", "coffre.used"]

    /// La feuille de demande doit-elle être au premier plan ?
    var aMontrer: Bool { return demande != nil }

    /// Applique un événement ; rend l'avis discret à montrer (ou nil).
    mutating func recevoir(_ ev: EvCoffre, maintenant: Double) -> String? {
        switch ev {
        case .demande(let d):
            if d.restant(maintenant: maintenant) <= 0 { return nil }
            demande = d
            return nil
        case .reglee(let id, _):
            retirer(id)
            return nil
        case .ouvert(let e):
            initialise = true
            ouvert = true
            permanent = false
            jusqua = CoffreFort.echeance(e, maintenant: maintenant, defaut: CoffreFort.dureeOuverture)
            return nil
        case .ouvertPermanent:
            initialise = true
            ouvert = true
            permanent = true
            jusqua = nil
            return nil
        case .ferme(let raison):
            let avait = ouvert
            ouvert = false
            permanent = false
            jusqua = nil
            nb = nil
            return avait ? CoffreFort.texteFermeture(raison) : nil
        case .change, .utilise:
            return nil
        }
    }

    /**
     * Réponse de `coffre.status`. Sans demande en attente, la feuille se ferme, sauf pendant un
     * envoi (`envoiEnCours`) : la réponse de `coffre.ouvrir` la fermera.
     */
    mutating func etat(_ e: EtatCoffreFort, maintenant: Double, envoiEnCours: Bool = false) {
        initialise = e.initialise
        ouvert = e.ouvert
        permanent = e.ouvert && e.permanent
        jusqua = e.ouvert && !e.permanent
            ? CoffreFort.echeance(e.expireA, maintenant: maintenant, defaut: CoffreFort.dureeOuverture) : nil
        nb = e.ouvert ? e.nb : nil
        if let p = e.demande, let d = DemandeCoffre.lire(p, maintenant: maintenant), d.restant(maintenant: maintenant) > 0 {
            demande = d
        } else if !envoiEnCours {
            demande = nil
        }
    }

    /// Demande réglée (ouverture, refus, `coffre.resolved`) : la feuille se ferme.
    mutating func retirer(_ id: String) {
        if demande?.id == id { demande = nil }
    }

    /// `coffre.fermer` fait depuis ce téléphone.
    mutating func fermer() {
        ouvert = false
        permanent = false
        jusqua = nil
        nb = nil
    }

    /// Demande ou ouverture arrivées à échéance (le pont dira `coffre.locked` de son côté).
    mutating func expirer(maintenant: Double) {
        if let d = demande, d.expire <= maintenant { demande = nil }
        if let j = jusqua, j <= maintenant { fermer() }
    }

    /// Prochaine échéance (pour réveiller le minuteur), ou nil.
    var prochaineEcheance: Double? {
        return [demande?.expire, jusqua].compactMap { $0 }.min()
    }

    /// Secondes d'ouverture restantes, nil si fermé.
    func restantOuvert(maintenant: Double) -> Double? {
        guard ouvert, let j = jusqua else { return nil }
        return max(0, j - maintenant)
    }

    /// Autre machine pilotée, déconnexion : tout est oublié.
    mutating func vider() {
        self = SuiviCoffreFort()
    }
}
