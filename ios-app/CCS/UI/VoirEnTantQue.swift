import SwiftUI

/// Bandeau, sur tous les écrans, tant qu'un administrateur regarde un autre compte que le sien.
@MainActor
struct BandeauCompte: View {
    @Environment(ModeleAppli.self) private var modele

    var body: some View {
        if !modele.client.compte.isEmpty {
            HStack(spacing: 10) {
                Image(systemName: "eye").font(.subheadline)
                Text("Tu regardes les sessions de \(modele.client.compte)")
                    .font(.subheadline.weight(.semibold))
                    .lineLimit(2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                Button("Revenir") { modele.regarder("") }.font(.subheadline)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 6)
            .background(Color.avertissement.opacity(0.18))
        }
    }
}

/// Feuille « Voir en tant que » : son compte, puis ceux que le serveur laisse regarder.
@MainActor
struct FeuilleComptes: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.dismiss) private var fermer

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ligne(nom: modele.identifiants?.utilisateur ?? "Mon compte", detail: "ton compte", valeur: "")
                    ForEach(modele.comptes, id: \.self) { c in
                        ligne(nom: c, detail: "voir ses sessions", valeur: c)
                    }
                } footer: {
                    Text("Toute l'application montre les projets, sessions et machines du compte choisi. Jarvis, le coffre et les demandes root restent les tiens.")
                }
            }
            .navigationTitle("Voir en tant que")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Fermer") { fermer() } }
            }
            .task { await modele.lireComptes() }
        }
        .presentationDetents([.medium, .large])
    }

    private func ligne(nom: String, detail: String, valeur: String) -> some View {
        let courant = valeur == modele.client.compte
        return Button {
            fermer()
            modele.regarder(valeur)
        } label: {
            HStack(spacing: 12) {
                Image(systemName: valeur.isEmpty ? "person.crop.circle.fill" : "person.crop.circle").frame(width: 26)
                VStack(alignment: .leading, spacing: 2) {
                    Text(nom).fontWeight(courant ? .semibold : .regular)
                    Text(detail).font(.footnote).foregroundStyle(.secondary)
                }
                Spacer()
                if courant {
                    Image(systemName: "checkmark").foregroundStyle(Color.accentCcs)
                        .accessibilityLabel("Compte regardé")
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(courant)
    }
}
