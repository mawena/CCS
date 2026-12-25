import AppIntents
import Observation

/**
 * Ce qui demande l'écran Jarvis depuis l'extérieur : raccourci « Parler à Jarvis » (App Intent),
 * lien `ccs://jarvis`. L'écran principal ouvre Plus → Jarvis, qui affiche l'assistant et le met à l'écoute.
 */
@MainActor
@Observable
final class DemandeJarvis {
    static let partage = DemandeJarvis()

    /// Change à chaque demande (l'écran principal s'y abonne).
    private(set) var compteur = 0
    @ObservationIgnored private var ecouter = false
    @ObservationIgnored private var vu = 0

    private init() {}

    /// Ouvre l'assistant.
    func demanderEcoute() {
        ecouter = true
        compteur += 1
    }

    /// Vrai une fois par demande : l'écran principal ouvre alors l'écran Jarvis.
    func prendreOuverture() -> Bool {
        defer { vu = compteur }
        return compteur != vu
    }

    func prendreEcoute() -> Bool {
        defer { ecouter = false }
        return ecouter
    }
}

/// « Parler à Jarvis » (Raccourcis, Siri, bouton Action) : ouvre l'assistant.
struct IntentionParlerAJarvis: AppIntent {
    static var title: LocalizedStringResource = "Parler à Jarvis"
    static var description = IntentDescription("Ouvre Jarvis, l'assistant vocal.")
    static var openAppWhenRun: Bool = true

    @MainActor
    func perform() async throws -> some IntentResult {
        DemandeJarvis.partage.demanderEcoute()
        return .result()
    }
}

struct RaccourcisCCS: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: IntentionParlerAJarvis(),
            phrases: ["Parler à Jarvis avec \(.applicationName)", "Jarvis dans \(.applicationName)"],
            shortTitle: "Parler à Jarvis",
            systemImageName: "waveform"
        )
    }
}
