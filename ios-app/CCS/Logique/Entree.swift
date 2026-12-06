import Foundation

/**
 * Clavier et souris à distance (phase 69) : choix de la machine cible (`input.list`), événements
 * envoyés par `input.send`, accélération et regroupement des mouvements du pavé tactile.
 * Même logique que le web (`entree.js`, `clavier.js`, `souris.js`) et qu'Android (`Entree.kt`).
 */
enum Entree {
    /// Clé de la machine cible retenue (commune au Clavier et à la Souris).
    static let cleCible = "ccs.entree.cible"
    /// Clé de la sensibilité du pavé tactile.
    static let cleSensibilite = "ccs.souris.sensibilite"
    /// Au-delà (secondes sans annonce), la machine est affichée « (inactive) ».
    static let ageInactive: Double = 120
    /// Le pont refuse plus de 200 événements par `input.send`.
    static let maxEvenements = 200
    /// Liste des machines relue toutes les 15 s.
    static let relectureNs: UInt64 = 15_000_000_000
    /// Une erreur d'envoi est affichée au plus une fois toutes les 3 s.
    static let ecartErreurs: TimeInterval = 3
    static let aucuneMachine = "Aucune machine pilotable : installez CCS sur un PC Linux et lancez le service ccs-entree"

    static let sensibiliteMin = 0.5
    static let sensibiliteMax = 3.0
    static let sensibiliteDefaut = 1.2
    /// Points de glissement à deux doigts pour un cran de molette.
    static let pixelsParCran = 24.0
    /// Un toucher : moins de 250 ms (350 ms à deux doigts) et moins de 8 points de déplacement.
    static let toucherMs = 250
    static let toucherDeuxDoigtsMs = 350
    static let seuilPx = 8.0

    /// Modificateurs, dans l'ordre canonique attendu par le pont.
    static let mods = ["ctrl", "shift", "alt", "meta"]
    /// Libellés des modificateurs collants, dans l'ordre d'affichage.
    static let libellesMods: [(String, String)] = [("ctrl", "Ctrl"), ("alt", "Alt"), ("shift", "Maj"), ("meta", "Super")]
    /// Touches spéciales (nom `KeyboardEvent.key` → libellé).
    static let speciales: [(String, String)] = [("Enter", "Entrée"), ("Backspace", "Effacer"), ("Tab", "Tab"), ("Escape", "Échap")]
    static let fleches: [(String, String)] = [("ArrowLeft", "←"), ("ArrowUp", "↑"), ("ArrowDown", "↓"), ("ArrowRight", "→")]

    enum Genre { case clavier, souris }

    /// Machines qui acceptent ce genre d'entrée, triées par nom puis identifiant.
    static func machinesPour(_ machines: [MachineEntree], _ genre: Genre) -> [MachineEntree] {
        return machines
            .filter { !$0.device.trimmingCharacters(in: .whitespaces).isEmpty && (genre == .clavier ? $0.keyboard : $0.mouse) }
            .sorted { ($0.label, $0.device) < ($1.label, $1.device) }
    }

    /// La cible retenue si elle est encore là, sinon la première machine (nil : aucune).
    static func cibleValide(_ machines: [MachineEntree], _ retenue: String?) -> String? {
        return machines.first { $0.device == retenue }?.device ?? machines.first?.device
    }

    /// Nom affiché d'une machine dans le choix de la cible.
    static func libelle(_ m: MachineEntree) -> String {
        return m.age > ageInactive ? "\(m.nom) (inactive)" : m.nom
    }

    /// Modificateurs connus, sans doublon, dans l'ordre canonique.
    static func normaliserMods<S: Sequence>(_ liste: S) -> [String] where S.Element == String {
        let ensemble = Set(liste)
        return mods.filter { ensemble.contains($0) }
    }

    /// Un événement de `input.send`.
    enum Evenement: Equatable {
        case texte(String)
        case touche(String, [String])
        case mouvement(Int, Int)
        case clic(String, Int)
        case bouton(String, Bool)
        case defilement(Int, Int)

        var json: JSON {
            switch self {
            case .texte(let t): return ["t": "text", "text": .chaine(t)]
            case .touche(let k, let m): return ["t": "key", "key": .chaine(k), "mods": .tableau(m.map { .chaine($0) })]
            case .mouvement(let dx, let dy): return ["t": "move", "dx": .de(dx), "dy": .de(dy)]
            case .clic(let b, let n): return ["t": "click", "button": .chaine(b), "count": .de(n)]
            case .bouton(let b, let d): return ["t": "button", "button": .chaine(b), "down": .booleen(d)]
            case .defilement(let dx, let dy): return ["t": "scroll", "dx": .de(dx), "dy": .de(dy)]
            }
        }
    }

    /// Clic (gauche par défaut, une fois).
    static func clic(_ bouton: String = "left", _ fois: Int = 1) -> Evenement { return .clic(bouton, fois) }

    /// Touche avec ses modificateurs normalisés.
    static func touche(_ nom: String, _ m: [String] = []) -> Evenement { return .touche(nom, normaliserMods(m)) }

    /// Applique les modificateurs collants : un texte d'un seul caractère devient une touche (Ctrl+C),
    /// une touche voit ses modificateurs fusionnés ; le reste ne change pas.
    static func avecMods(_ ev: Evenement, _ m: [String]) -> Evenement {
        if m.isEmpty { return ev }
        switch ev {
        case .texte(let t) where t.count == 1: return touche(t, m)
        case .touche(let k, let anciens): return touche(k, anciens + m)
        default: return ev
        }
    }

    /// Paramètres de `input.send`, découpés par paquets de `maxEvenements`.
    static func envois(_ cible: String, _ evenements: [Evenement]) -> [[String: JSON]] {
        return stride(from: 0, to: evenements.count, by: maxEvenements).map { debut in
            let paquet = evenements[debut..<min(debut + maxEvenements, evenements.count)]
            return ["target": .chaine(cible), "events": .tableau(paquet.map { $0.json })]
        }
    }

    /// Différence entre deux états du champ de saisie : effacements, puis texte ajouté.
    static func saisie(_ avant: String, _ apres: String) -> [Evenement] {
        let a = Array(avant), b = Array(apres)
        var commun = 0
        while commun < a.count, commun < b.count, a[commun] == b[commun] { commun += 1 }
        var evs = [Evenement](repeating: .touche("Backspace", []), count: a.count - commun)
        let ajout = String(b[commun...])
        if !ajout.isEmpty { evs.append(.texte(ajout)) }
        return evs
    }

    static func bornerSensibilite(_ s: Double?) -> Double {
        guard let s = s, !s.isNaN else { return sensibiliteDefaut }
        return Swift.min(Swift.max(s, sensibiliteMin), sensibiliteMax)
    }

    /// Légère accélération : un geste rapide va plus loin qu'un geste lent.
    static func accelerer(_ d: Double, _ s: Double) -> Double {
        return d * s * (1 + Swift.min(abs(d), 24) / 16)
    }

    /// Crans de molette entiers pour `pixels` glissés, et le reste à garder.
    static func crans(_ pixels: Double, _ pas: Double = pixelsParCran) -> (Int, Double) {
        let n = Int(pixels / pas)
        return (n, pixels - Double(n) * pas)
    }

    /// Millisecondes d'une horloge monotone.
    static func maintenantMs() -> Int { return Int(ProcessInfo.processInfo.systemUptime * 1000) }

    /// Regroupe les mouvements du pavé tactile : au plus un envoi par `pas` ms (~30 par seconde).
    /// La partie entière cumulée part, le reste fractionnaire est gardé pour l'envoi suivant.
    final class Regroupeur {
        let pas: Int
        private let horloge: () -> Int
        private var dx = 0.0
        private var dy = 0.0
        private var dernier: Int? = nil

        init(_ intervalleMs: Int = 33, horloge: @escaping () -> Int = Entree.maintenantMs) {
            pas = Swift.min(Swift.max(intervalleMs, 16), 100)
            self.horloge = horloge
        }

        /// Ajoute un déplacement ; rend le mouvement à envoyer tout de suite si l'intervalle est passé.
        func ajouter(_ ddx: Double, _ ddy: Double) -> Evenement? {
            dx += ddx
            dy += ddy
            return delaiRestant() == 0 ? vider() : nil
        }

        /// Millisecondes avant le prochain envoi permis.
        func delaiRestant() -> Int {
            guard let d = dernier else { return 0 }
            return Swift.max(pas - (horloge() - d), 0)
        }

        /// Envoie ce qui est cumulé (nil : moins d'un pixel).
        func vider() -> Evenement? {
            let ix = Int(dx), iy = Int(dy)
            if ix == 0 && iy == 0 { return nil }
            dx -= Double(ix)
            dy -= Double(iy)
            dernier = horloge()
            return .mouvement(ix, iy)
        }
    }
}
