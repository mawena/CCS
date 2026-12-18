import SwiftUI

/// Volet « Travaux » : l'arbre en direct de la conversation et de ses sous-agents (état, durée, étapes,
/// dernière étape). Relu toutes les 2 s tant que le volet est ouvert (la tâche s'arrête à la fermeture).
/// Un appui sur un sous-agent appelle `ouvrir` avec son identifiant (comme sa pastille).
@MainActor
struct PanneauTravaux: View {
    @Environment(ModeleAppli.self) private var modele
    let chatId: String?
    let ouvrir: (String) -> Void

    @State private var donnees: TravauxChat? = nil
    @State private var erreur: String? = nil

    var body: some View {
        ScrollView {
            if let t = donnees {
                VStack(alignment: .leading, spacing: 0) {
                    racine(t)
                    if t.agents.isEmpty {
                        EtatVide("Les sous-agents lancés par la conversation apparaîtront ici, en arbre, avec leur état, leur durée et leurs étapes.")
                    } else {
                        ForEach(Array(ArbreTravaux.aplatir(t.agents).enumerated()), id: \.offset) { _, ligne in
                            noeud(ligne.noeud, profondeur: ligne.profondeur)
                        }
                    }
                }
                .padding(.horizontal, 8)
            } else if let e = erreur {
                Text(e).foregroundStyle(.red).multilineTextAlignment(.center).padding(24)
            } else {
                ProgressView().padding(24)
            }
        }
        .background(Color.fondGroupe)
        .task { await relire() }
    }

    private func relire() async {
        guard let id = chatId else { erreur = "Le chat n'est pas encore ouvert."; return }
        while !Task.isCancelled {
            do {
                donnees = try await modele.client.appeler("chat.works", ["chat_id": .chaine(id)], en: TravauxChat.self)
                erreur = nil
            } catch {
                if Task.isCancelled { return }
                erreur = texteErreur(error)
            }
            try? await Task.sleep(nanoseconds: ArbreTravaux.relectureNs)
        }
    }

    private func racine(_ t: TravauxChat) -> some View {
        let titre = "Conversation · \(ArbreTravaux.moteur(t))"
        let faits = ArbreTravaux.faitsRacine(t)
        return HStack(alignment: .center, spacing: 12) {
            ZStack {
                if t.state == "busy" { ProgressView().controlSize(.small) } else { Image(systemName: "bubble.left").foregroundStyle(.secondary) }
            }
            .frame(width: 20)
            VStack(alignment: .leading, spacing: 2) {
                Text(titre).font(.body.weight(.semibold))
                Text(faits).font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 8)
        .frame(minHeight: 48)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(titre). \(faits)")
    }

    /// Une ligne par sous-agent ; un trait vertical à gauche par niveau d'imbrication.
    private func noeud(_ n: NoeudTravail, profondeur: Int) -> some View {
        let type = ArbreTravaux.typeAffiche(n)
        let faits = ArbreTravaux.faitsNoeud(n)
        return Button {
            ouvrir(n.id)
        } label: {
            HStack(alignment: .top, spacing: 0) {
                ForEach(1..<max(profondeur, 1), id: \.self) { _ in
                    HStack(spacing: 0) {
                        Rectangle().fill(Color.secondary.opacity(0.3)).frame(width: 1)
                        Spacer().frame(width: 12)
                    }
                    .padding(.leading, 9)
                }
                HStack(alignment: .top, spacing: 12) {
                    marque(n.state).frame(width: 20, height: 20)
                    VStack(alignment: .leading, spacing: 2) {
                        (Text(n.name).font(.body.weight(.medium)) + Text(type.isEmpty ? "" : "  \(type)").font(.caption).foregroundColor(.secondary))
                            .lineLimit(2)
                        Text(faits).font(.caption).foregroundStyle(.secondary)
                        if n.state == "running" && !n.last.isEmpty {
                            Text(n.last).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary).lineLimit(1)
                        }
                    }
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 6)
            }
            .frame(minHeight: 48, alignment: .top)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(n.name)\(type.isEmpty ? "" : ", \(type)"). \(faits)")
        .accessibilityHint("Ouvre la vue de ce sous-agent")
        .accessibilityAddTraits(.isButton)
    }

    /// Rotation si en cours, coche verte si terminé, croix rouge si échoué, carré si arrêté.
    @ViewBuilder
    private func marque(_ etat: String) -> some View {
        switch etat {
        case "done": Image(systemName: "checkmark").foregroundStyle(Color.reussite)
        case "failed": Image(systemName: "xmark").foregroundStyle(.red)
        case "stopped": Image(systemName: "square.fill").font(.caption2).foregroundStyle(.secondary)
        default: ProgressView().controlSize(.small)
        }
    }
}
