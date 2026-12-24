import SwiftUI

/**
 * Plus → Jarvis : ouvre l'assistant vocal dans Safari, où il a sa propre page (voix en direct,
 * « Hey Jarvis » tant qu'elle est affichée). Son adresse vient des réglages du serveur CCS
 * (`jarvis.page`). Les rappels et les fins de travaux y sont annoncés.
 */
@MainActor
struct EcranJarvis: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.openURL) private var ouvrir
    @State private var erreur: String? = nil
    @State private var occupe = false

    var body: some View {
        List {
            Section {
                Button {
                    Task { await parler() }
                } label: {
                    Label("Parler à Jarvis", systemImage: "waveform")
                }
                .disabled(occupe)
                if let erreur { Text(erreur).foregroundStyle(.red) }
            } footer: {
                Text("S'ouvre dans Safari. Pour l'avoir comme une appli : Partager → Sur l'écran d'accueil. Coche « Écouter Hey Jarvis » pour l'appeler sans toucher l'écran, tant que la page est affichée.")
            }
            Section("Par exemple") {
                Text("« Qu'est-ce qui tourne en ce moment ? »")
                Text("« Demande à Claude de vérifier les tests de CCS »")
                Text("« Rappelle-moi de sortir les pâtes dans dix minutes »")
            }
        }
        .navigationTitle("Jarvis")
        .navigationBarTitleDisplayMode(.inline)
        .onChange(of: DemandeJarvis.partage.compteur, initial: true) { _, _ in
            if DemandeJarvis.partage.prendreEcoute() { Task { await parler() } }
        }
    }

    private func parler() async {
        occupe = true
        erreur = nil
        defer { occupe = false }
        do {
            let r = try await modele.client.appeler("jarvis.page")
            guard let texte = r["url"]?.chaine, let url = URL(string: texte), url.scheme == "https" else {
                erreur = "Adresse de Jarvis invalide (réglage jarvis.url)."
                return
            }
            ouvrir(url)
        } catch {
            self.erreur = error.localizedDescription
        }
    }
}
