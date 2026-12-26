import SwiftUI

/**
 * Plus → Jarvis : l'assistant en entier dans l'appli (voix en direct, sessions, médias, comptes).
 * L'adresse vient des réglages du serveur CCS (`jarvis.page`) ; la première fois, Portier demande
 * de se connecter. Les rappels et les fins de travaux y sont annoncés.
 */
@MainActor
struct EcranJarvis: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.openURL) private var ouvrir
    /// Feuille ouverte depuis un chat : la session est déjà donnée à la page.
    private let dansUnChat: Bool
    @State private var erreur: String? = nil
    @State private var url: URL? = nil

    private var page: PageJarvis { return PageJarvis.partage }

    init(dansUnChat: Bool = false) { self.dansUnChat = dansUnChat }

    var body: some View {
        Group {
            if let panne = erreur ?? page.erreur {
                ContentUnavailableView {
                    Label("Jarvis ne répond pas", systemImage: "waveform.slash")
                } description: {
                    Text(panne)
                } actions: {
                    Button("Réessayer") { Task { await charger(forcer: true) } }.buttonStyle(.borderedProminent)
                }
            } else if let vue = page.vue {
                VuePageJarvis(page: vue).ignoresSafeArea(.container, edges: .bottom)
            } else {
                ProgressView("Connexion à Jarvis…")
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .safeAreaInset(edge: .top, spacing: 0) {
            if dansUnChat && page.sansContexte {
                Text("Cette version de Jarvis ne sait pas de quelle session tu parles : nomme-la.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 6)
                    .background(.bar)
            }
        }
        .navigationTitle("Jarvis")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Menu {
                    Button { Task { await charger(forcer: true) } } label: { Label("Recharger", systemImage: "arrow.clockwise") }
                    if let url {
                        Button { ouvrir(url) } label: { Label("Ouvrir dans Safari", systemImage: "safari") }
                    }
                } label: {
                    Label("Options de Jarvis", systemImage: "ellipsis.circle")
                }
            }
        }
        .task { await charger(forcer: false) }
        .onChange(of: DemandeJarvis.partage.compteur, initial: true) { _, _ in
            if !dansUnChat && DemandeJarvis.partage.prendreEcoute() {
                page.quitterSession()          // demande venue d'ailleurs qu'un chat
                page.parler()
            }
        }
    }

    private func charger(forcer: Bool) async {
        erreur = nil
        do {
            let r = try await modele.client.appeler("jarvis.page")
            guard let u = AdresseJarvis.valide(r["url"]?.chaine) else {
                erreur = "Adresse de Jarvis invalide (réglage jarvis.url)."
                return
            }
            url = u
            if forcer && page.vue != nil { page.recharger() }
            page.ouvrir(u)
        } catch {
            // page déjà ouverte : une coupure du serveur CCS ne la ferme pas
            if page.vue == nil { self.erreur = error.localizedDescription }
        }
    }
}
