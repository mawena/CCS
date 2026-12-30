import Foundation

/// Fonctions pures du volet « Travaux » du chat (mêmes règles que `chat-works.js` de la version web).
enum ArbreTravaux {
    /// Relecture du volet tant qu'il est ouvert.
    static let relectureNs: UInt64 = 2_000_000_000

    /// Durée lisible : « 42 s », « 3 min 05 », « 1 h 02 » ; vide si inconnue.
    static func duree(_ secondes: Double?) -> String {
        guard let s = secondes, s.isFinite else { return "" }
        if s < 60 { return "\(Int(max(0, s).rounded())) s" }
        let m = Int((s / 60).rounded(.down))
        if m < 60 { return "\(m) min " + deuxChiffres(Int(s.truncatingRemainder(dividingBy: 60).rounded())) }
        return "\(m / 60) h " + deuxChiffres(m % 60)
    }

    static func duree(_ secondes: Int?) -> String { return duree(secondes.map { Double($0) }) }

    private static func deuxChiffres(_ n: Int) -> String { return n < 10 ? "0\(n)" : "\(n)" }

    /// Nombre de sous-agents de l'arbre (tous niveaux) et combien sont en cours.
    static func compter(_ noeuds: [NoeudTravail]) -> (tous: Int, enCours: Int) {
        var tous = 0
        var enCours = 0
        for n in noeuds {
            tous += 1
            if n.state == "running" { enCours += 1 }
            let s = compter(n.children)
            tous += s.tous
            enCours += s.enCours
        }
        return (tous, enCours)
    }

    static func etatNoeud(_ etat: String) -> String {
        switch etat {
        case "running": return "en cours"
        case "done": return "terminé"
        case "failed": return "échoué"
        case "stopped": return "arrêté"
        default: return etat
        }
    }

    static func etatChat(_ etat: String) -> String {
        switch etat {
        case "busy": return "travaille"
        case "idle": return "au repos"
        case "starting": return "démarre"
        case "stopped": return "arrêtée"
        case "suspended": return "en veille"
        case "permission": return "attend ton accord"
        default: return etat
        }
    }

    static func moteur(_ t: TravauxChat) -> String { return t.engine == "codex" ? "Codex" : t.engine == "direct" ? "IA locale" : "Claude" }

    /// « terminé · 42 s · 3 étapes · de fond » : les faits non vides d'un nœud.
    static func faitsNoeud(_ n: NoeudTravail) -> String {
        return [etatNoeud(n.state), duree(n.duration), n.steps > 0 ? "\(n.steps) étape\(n.steps > 1 ? "s" : "")" : "", n.background ? "de fond" : ""]
            .filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Type affiché à côté du nom : rien pour `general-purpose`.
    static func typeAffiche(_ n: NoeudTravail) -> String {
        return n.type.isEmpty || n.type == "general-purpose" ? "" : n.type
    }

    /// Faits de la ligne racine : état, modèle, coût s'il est non nul, nombre de sous-agents.
    static func faitsRacine(_ t: TravauxChat) -> String {
        let c = compter(t.agents)
        var f = [etatChat(t.state), t.model.isEmpty ? moteur(t) : t.model]
        if t.costUsd != 0 { f.append(String(format: "%.2f", t.costUsd).replacingOccurrences(of: ".", with: ",") + " $ depuis l'ouverture") }
        if c.tous == 0 {
            f.append("aucun sous-agent")
        } else {
            f.append("\(c.tous) sous-agent\(c.tous > 1 ? "s" : "")" + (c.enCours > 0 ? ", \(c.enCours) en cours" : ""))
        }
        return f.joined(separator: " · ")
    }

    /// Arbre aplati en lignes (nœud, profondeur à partir de 1) dans l'ordre d'affichage.
    static func aplatir(_ noeuds: [NoeudTravail], profondeur: Int = 1) -> [(noeud: NoeudTravail, profondeur: Int)] {
        var sortie: [(noeud: NoeudTravail, profondeur: Int)] = []
        for n in noeuds {
            sortie.append((n, profondeur))
            sortie += aplatir(n.children, profondeur: profondeur + 1)
        }
        return sortie
    }
}
