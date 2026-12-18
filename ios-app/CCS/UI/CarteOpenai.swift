import SwiftUI

/**
 * OpenAI et Codex (`pages-openai.js`, phase 105) : jetons et limites de l'abonnement Codex,
 * dépenses de l'API OpenAI (clé d'administration gardée sur le serveur, jamais renvoyée), budget
 * mensuel. Réservé au super-administrateur : si le pont répond « refuse » (ou ne connaît pas la
 * méthode), la carte reste masquée. La clé saisie n'est ni journalisée ni gardée sur le téléphone.
 */
@MainActor
struct CarteOpenai: View {
    @Environment(ModeleAppli.self) private var modele
    let rechargement: Int

    @State private var autorise = true
    @State private var resume: ResumeOpenai? = nil
    @State private var occupe = false
    @State private var cle = ""
    @State private var budget = ""

    var body: some View {
        Group {
            if autorise, let s = resume { contenu(s) }
        }
        .task(id: rechargement) { await relire() }
    }

    private func contenu(_ s: ResumeOpenai) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("OpenAI et Codex").font(.headline).accessibilityAddTraits(.isHeader)
                Spacer()
                if occupe { ProgressView() }
                Button("Actualiser") { changer("openai.usage", ["refresh": .booleen(true)], fait: nil) }
                    .buttonStyle(.bordered)
                    .disabled(occupe)
            }

            Text("Codex (abonnement)").font(.subheadline.weight(.semibold)).accessibilityAddTraits(.isHeader)
            HStack(alignment: .top, spacing: 12) {
                Chiffre(titre: "Aujourd'hui", valeur: Openai.jetons(s.codex.today.total), detail: "jetons")
                Chiffre(titre: "Ce mois", valeur: Openai.jetons(s.codex.month.total), detail: Openai.sessions(s.codex.sessions))
            }
            if s.codex.limits.isEmpty {
                Text("Limites de l'abonnement inconnues : elles apparaissent après une première session Codex.")
                    .font(.footnote).foregroundStyle(.secondary)
            } else {
                ForEach(s.codex.limits) { l in
                    JaugeOpenai(titre: "Limite \(l.name)", pct: l.usedPct, detail: Openai.remise(l.resetsAt))
                }
            }

            Text("API OpenAI (à l'usage)").font(.subheadline.weight(.semibold)).accessibilityAddTraits(.isHeader)
                .padding(.top, 4)
            if s.api.key {
                HStack(alignment: .top, spacing: 12) {
                    Chiffre(titre: "Ce mois", valeur: Openai.dollars(s.api.month), detail: "")
                    Chiffre(titre: "Aujourd'hui", valeur: Openai.dollars(s.api.today), detail: "")
                }
                if let m = s.budget.monthly, m > 0 {
                    JaugeOpenai(titre: "Budget du mois", pct: s.budget.pct,
                                detail: "\(Openai.dollars(s.api.month)) sur \(Openai.dollars(m))")
                }
                if let e = s.api.error, !e.isEmpty {
                    Text(e).font(.subheadline).foregroundStyle(.red)
                }
                if let at = s.api.at {
                    Text("Relevé \(Format.ilYA(at)) (toutes les heures).").font(.footnote).foregroundStyle(.secondary)
                }
            } else {
                Text("Aucune clé : crée une clé d'administration sur platform.openai.com (Organisation → Admin keys) et colle-la ici. Elle reste sur le serveur.")
                    .font(.footnote).foregroundStyle(.secondary)
            }
            HStack {
                SecureField(s.api.key ? "Nouvelle clé (sk-admin-…)" : "Clé d'administration (sk-admin-…)", text: $cle)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .textFieldStyle(.roundedBorder)
                    .disabled(occupe)
                    .onSubmit { enregistrerCle() }
                Button(s.api.key ? "Remplacer" : "Enregistrer") { enregistrerCle() }
                    .buttonStyle(.bordered)
                    .disabled(occupe || cle.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            if s.api.key {
                Button("Effacer la clé", role: .destructive) {
                    changer("openai.key", ["key": .chaine("")], fait: "Clé effacée.") { cle = "" }
                }
                .buttonStyle(.bordered)
                .disabled(occupe)
            }

            Text("Budget mensuel (dollars, vide pour aucun)").font(.footnote).foregroundStyle(.secondary)
            HStack {
                TextField("Budget en $", text: $budget)
                    .keyboardType(.decimalPad)
                    .textFieldStyle(.roundedBorder)
                    .disabled(occupe)
                Button("Fixer") { fixerBudget() }
                    .buttonStyle(.bordered)
                    .disabled(occupe)
            }
            Text("Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %.")
                .font(.footnote).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 14).fill(Color.carte))
    }

    private func relire() async {
        do {
            let r = try await modele.client.appeler("openai.usage", en: ResumeOpenai.self)
            appliquer(r)
            autorise = true
        } catch {
            // refus (pas super-administrateur) ou pont ancien : carte masquée ; réseau coupé : dernier relevé gardé
            if let e = error as? RpcErreur, ["refuse", "inconnu", "method_not_found"].contains(e.code) { autorise = false }
        }
    }

    private func appliquer(_ r: ResumeOpenai) {
        resume = r
        budget = Openai.champBudget(r.budget.monthly)
    }

    /// Appel qui renvoie le résumé ; `fait` est annoncé en cas de réussite, l'erreur du serveur sinon.
    private func changer(_ methode: String, _ params: [String: JSON], fait: String?, ensuite: (() -> Void)? = nil) {
        guard !occupe else { return }
        Task { @MainActor in
            occupe = true
            do {
                let r = try await modele.client.appeler(methode, params, en: ResumeOpenai.self)
                appliquer(r)
                ensuite?()
                if let f = fait { modele.avis.dire(f) }
            } catch {
                modele.avis.dire(texteErreur(error), long: true)
            }
            occupe = false
        }
    }

    private func enregistrerCle() {
        let k = cle.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !k.isEmpty else { return }
        changer("openai.key", ["key": .chaine(k)], fait: "Clé enregistrée.") { cle = "" }
    }

    private func fixerBudget() {
        switch Openai.budget(budget) {
        case .invalide:
            modele.avis.dire("Montant invalide.", long: true)
        case .retirer:
            changer("openai.budget", ["amount": .nul], fait: "Budget retiré.")
        case .montant(let v):
            changer("openai.budget", ["amount": .nombre(v)], fait: "Budget enregistré.")
        }
    }
}

/// Un chiffre clé : titre discret, valeur en gras, précision dessous. Lu d'un bloc par VoiceOver.
private struct Chiffre: View {
    let titre: String
    let valeur: String
    let detail: String

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(titre).font(.footnote).foregroundStyle(.secondary)
            Text(valeur).font(.title3.weight(.semibold)).monospacedDigit()
            if !detail.isEmpty { Text(detail).font(.footnote).foregroundStyle(.secondary) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel([titre, valeur, detail].filter { !$0.isEmpty }.joined(separator: " "))
    }
}

/// Jauge : gris neutre, orange dès 80 %, rouge à 100 % ; le pourcentage est aussi écrit en toutes lettres.
private struct JaugeOpenai: View {
    let titre: String
    let pct: Double?
    let detail: String

    private var couleur: Color {
        switch Openai.niveau(pct) {
        case .erreur: return .red
        case .avertissement: return .avertissement
        case .normal: return .secondary
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(titre).font(.subheadline)
                Spacer()
                Text(Openai.pourcent(pct)).font(.subheadline.weight(.semibold)).monospacedDigit()
                    .foregroundStyle(Openai.niveau(pct) == .normal ? Color.primary : couleur)
            }
            ProgressView(value: Openai.part(pct)).tint(couleur)
            if !detail.isEmpty { Text(detail).font(.footnote).foregroundStyle(.secondary) }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(titre) : \(Openai.pourcent(pct))" + (detail.isEmpty ? "" : ", \(detail)"))
    }
}
