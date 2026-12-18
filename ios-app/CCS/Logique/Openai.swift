import Foundation

/// Gravité d'une jauge (le visuel en tire la couleur : neutre, avertissement, erreur).
enum NiveauJauge: Equatable {
    case normal, avertissement, erreur
}

/// Résultat de la lecture du champ « budget mensuel ».
enum SaisieBudget: Equatable {
    case retirer
    case montant(Double)
    case invalide
}

/// Formats de la carte « OpenAI et Codex » : mêmes règles que `pages-openai.js` (version web).
enum Openai {
    /// « 950 », « 183.0 k », « 4.20 M ».
    static func jetons(_ n: Int) -> String {
        if n >= 1_000_000 { return String(format: "%.2f M", Double(n) / 1e6) }
        if n >= 1_000 { return String(format: "%.1f k", Double(n) / 1e3) }
        return String(max(0, n))
    }

    /// « 12.34 $ » ; « — » quand la valeur est inconnue.
    static func dollars(_ v: Double?) -> String {
        guard let v = v else { return "—" }
        return String(format: "%.2f $", v)
    }

    /// Pourcentage arrondi (« 63 % ») ; « — » si inconnu.
    static func pourcent(_ p: Double?) -> String {
        guard let p = p else { return "—" }
        return "\(Int(p.rounded())) %"
    }

    /// Part de jauge bornée à 0...1 (0 si inconnue).
    static func part(_ p: Double?) -> Double {
        return min(100, max(0, p ?? 0)) / 100
    }

    /// Erreur à 100 % et plus, avertissement à 80 % et plus.
    static func niveau(_ p: Double?) -> NiveauJauge {
        guard let p = p else { return .normal }
        if p >= 100 { return .erreur }
        return p >= 80 ? .avertissement : .normal
    }

    /// « remise à zéro ven. 15:12 » ; vide sans date.
    static func remise(_ ts: Double?, fuseau: TimeZone = .current) -> String {
        guard let t = ts, t > 0 else { return "" }
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = fuseau
        f.dateFormat = "EEE HH:mm"
        return "remise à zéro " + f.string(from: Date(timeIntervalSince1970: t))
    }

    /// « 1 session », « 3 sessions ».
    static func sessions(_ n: Int) -> String {
        return "\(n) session" + (n > 1 ? "s" : "")
    }

    /// Montant du champ budget : retirer (vide ou 0), un montant, ou invalide (illisible ou négatif).
    static func budget(_ saisie: String) -> SaisieBudget {
        let t = saisie.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: ",", with: ".")
        if t.isEmpty { return .retirer }
        guard let v = Double(t), v.isFinite, v >= 0 else { return .invalide }
        return v == 0 ? .retirer : .montant(v)
    }

    /// Valeur initiale du champ budget (« 50 » plutôt que « 50.0 »).
    static func champBudget(_ v: Double?) -> String {
        guard let v = v else { return "" }
        return v == v.rounded() ? String(Int(v)) : String(v)
    }
}
