import SwiftUI

/**
 * « Secours quand Claude est plein » : la chaîne des fournisseurs essayés dans l'ordre quand tous
 * les comptes Claude sont pleins. Monter, descendre, retirer (avec confirmation), ajouter un maillon ;
 * remettre à prêt un maillon épuisé ; donner la clé d'un maillon gratuit qui n'en a pas (avec un lien
 * vers la page où la créer) ; revenir à l'ordre recommandé. Les clés ne sont jamais relues.
 */
@MainActor
struct CarteSecours: View {
    @Environment(ModeleAppli.self) private var modele
    let etat: EtatSecours
    let surEtat: (EtatSecours) -> Void
    @State private var occupe = false
    @State private var saisies: [String: String] = [:]   // clé en cours de saisie, par maillon
    @State private var aRetirer: Int? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Image(systemName: "lifepreserver").foregroundStyle(Color.accentCcs)
                VStack(alignment: .leading, spacing: 1) {
                    Text("Secours quand Claude est plein").font(.headline)
                    Text("Fournisseurs essayés dans l'ordre").font(.footnote).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer()
                if occupe { ProgressView() }
            }
            if etat.chain.isEmpty {
                Text("Aucun secours : les chats attendent qu'un compte se libère.")
                    .font(.subheadline).foregroundStyle(.secondary)
            }
            ForEach(Array(etat.chain.enumerated()), id: \.offset) { i, m in
                if i > 0 { Divider() }
                ligne(i, m)
            }
            if !etat.ajoutables.isEmpty || etat.horsOrdreRecommande {
                HStack(spacing: 8) {
                    if !etat.ajoutables.isEmpty {
                        Menu {
                            ForEach(etat.ajoutables) { c in
                                Button("\(c.label.isEmpty ? c.name : c.label) (\(Secours.cout(c.free)))") {
                                    chaine(etat.liens + [c.name], fait: "\(c.label.isEmpty ? c.name : c.label) ajouté.")
                                }
                            }
                        } label: {
                            Label("Ajouter", systemImage: "plus")
                        }
                        .buttonStyle(.bordered)
                        .disabled(occupe)
                    }
                    if etat.horsOrdreRecommande {
                        Button {
                            guard !occupe else { return }
                            agir("fallback.reset", [:], fait: "Ordre recommandé rétabli.")
                        } label: {
                            Label("Ordre recommandé", systemImage: "arrow.counterclockwise")
                        }
                        .buttonStyle(.bordered)
                        .disabled(occupe)
                    }
                }
            }
        }
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 14).fill(Color.carte))
        .confirmationDialog(titreRetrait, isPresented: Binding(get: { aRetirer != nil }, set: { if !$0 { aRetirer = nil } }),
                            titleVisibility: .visible) {
            Button("Retirer", role: .destructive) { retirer() }
            Button("Annuler", role: .cancel) { aRetirer = nil }
        } message: {
            Text(etat.chain.count == 1 ? "C'est le dernier maillon : le secours sera désactivé."
                 : "Ce fournisseur ne sera plus essayé quand Claude est plein.")
        }
    }

    @ViewBuilder
    private func ligne(_ i: Int, _ m: MaillonSecours) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                Text("\(i + 1).").font(.subheadline).foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 1) {
                    Text(m.titre).font(.subheadline)
                    HStack(spacing: 4) {
                        Circle().fill(couleur(m)).frame(width: 8, height: 8)
                        Text("\(m.etat()) · \(Secours.cout(m.free))").font(.footnote).foregroundStyle(.secondary)
                    }
                }
                Spacer()
                Button { chaine(Secours.deplacer(etat.liens, i, -1), fait: "\(m.titre) monté.") } label: {
                    Image(systemName: "arrow.up")
                }
                .disabled(occupe || i == 0)
                .accessibilityLabel("Monter")
                Button { chaine(Secours.deplacer(etat.liens, i, 1), fait: "\(m.titre) descendu.") } label: {
                    Image(systemName: "arrow.down")
                }
                .disabled(occupe || i == etat.chain.count - 1)
                .accessibilityLabel("Descendre")
                Button { aRetirer = i } label: { Image(systemName: "xmark") }
                    .disabled(occupe)
                    .accessibilityLabel("Retirer")
            }
            .buttonStyle(.borderless)
            if m.state == "epuise" {
                Button("Remettre à prêt") {
                    agir("fallback.clear", ["name": .chaine(m.name)], fait: "\(m.titre) remis à prêt.")
                }
                .buttonStyle(.bordered)
                .disabled(occupe)
            }
            if m.state == "sans_cle", let lien = m.lienCle {
                Link(destination: lien) {
                    Label("Créer une clé", systemImage: "key")
                }
                .buttonStyle(.bordered)
                .accessibilityHint("Ouvre la page du fournisseur pour créer une clé")
            }
            if m.state == "sans_cle" && m.free {
                HStack {
                    SecureField("Clé de \(m.titre)", text: Binding(get: { saisies[m.name] ?? "" }, set: { saisies[m.name] = $0 }))
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { enregistrerCle(m) }
                    Button("Enregistrer") { enregistrerCle(m) }
                        .buttonStyle(.bordered)
                        .disabled(occupe || (saisies[m.name] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
    }

    private func couleur(_ m: MaillonSecours) -> Color {
        switch m.state {
        case "pret": return .reussite
        case "epuise": return .avertissement
        default: return .secondary
        }
    }

    private var titreRetrait: String {
        guard let i = aRetirer, etat.chain.indices.contains(i) else { return "Retirer ?" }
        return "Retirer \(etat.chain[i].titre) ?"
    }

    /// Appel du pont qui renvoie l'état de la chaîne ; `fait` est annoncé en cas de réussite.
    private func agir(_ methode: String, _ params: [String: JSON], fait: String, ensuite: (() -> Void)? = nil) {
        Task { @MainActor in
            occupe = true
            do {
                let e = try await modele.client.appeler(methode, params, en: EtatSecours.self)
                surEtat(e)
                ensuite?()
                modele.avis.dire(fait)
            } catch {
                modele.avis.dire(texteErreur(error), long: true)
            }
            occupe = false
        }
    }

    private func chaine(_ liens: [String], fait: String) {
        guard !occupe else { return }
        agir("fallback.set", ["chain": .tableau(liens.map { .chaine($0) })], fait: fait)
    }

    private func retirer() {
        guard let i = aRetirer, etat.chain.indices.contains(i) else { aRetirer = nil; return }
        let titre = etat.chain[i].titre
        aRetirer = nil
        chaine(Secours.retirer(etat.liens, i), fait: "\(titre) retiré.")
    }

    private func enregistrerCle(_ m: MaillonSecours) {
        let cle = (saisies[m.name] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !cle.isEmpty, !occupe else { return }
        agir("fallback.key", ["name": .chaine(m.name), "key": .chaine(cle)], fait: "Clé de \(m.titre) enregistrée.") {
            saisies[m.name] = nil
        }
    }
}
