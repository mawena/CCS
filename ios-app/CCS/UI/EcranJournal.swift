import SwiftUI

/**
 * Journal des actions de toutes les machines (`machines.journal`, comme `journal.js`) : bascules de
 * comptes, synchronisations, commandes root, coffre, tâches déléguées, avec leur résultat.
 */
@MainActor
struct EcranJournal: View {
    @Environment(ModeleAppli.self) private var modele
    @State private var type: String? = nil
    @State private var machine: String? = nil
    @State private var periode: PeriodeRecherche = .tout
    @State private var essai = 0
    @State private var enCours = true
    @State private var reponses: [String: ReponseParc<ReponseJournal>] = [:]

    private struct Cle: Equatable {
        let type: String?
        let periode: PeriodeRecherche
        let essai: Int
    }

    private var lues: [[ActionJournal]] { return Parc.ranger(reponses).compactMap { $0.valeur?.entries } }

    var body: some View {
        let jours = Journal.parJour(lues, machine: machine)
        List {
            Section {
                Picker("Type", selection: $type) {
                    Text("Tous les types").tag(String?.none)
                    ForEach(Journal.types, id: \.cle) { t in Text(t.nom).tag(String?.some(t.cle)) }
                }
                Picker("Machine", selection: $machine) {
                    Text("Toutes les machines").tag(String?.none)
                    ForEach(noms, id: \.self) { n in Text(n).tag(String?.some(n)) }
                }
                Picker("Période", selection: $periode) {
                    ForEach(PeriodeRecherche.allCases) { p in Text(p.libelle).tag(p) }
                }
                .pickerStyle(.segmented)
            } footer: {
                if !reponses.isEmpty {
                    BandeauParc(reponses: Parc.ranger(reponses)) { r in "\(r.entries.count) action\(r.entries.count > 1 ? "s" : "")" }
                }
            }
            ForEach(jours, id: \.jour) { j in
                Section(j.jour) {
                    ForEach(Array(j.actions.enumerated()), id: \.offset) { _, e in LigneAction(e: e) }
                }
            }
            if jours.isEmpty { Section { vide } }
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Journal")
        .navigationBarTitleDisplayMode(.inline)
        .refreshable { essai += 1 }
        .task(id: Cle(type: type, periode: periode, essai: essai)) { await lire() }
    }

    private var noms: [String] {
        let l = Journal.machines(lues)
        guard let m = machine, !l.contains(m) else { return l }
        return l + [m]
    }

    @ViewBuilder
    private var vide: some View {
        if enCours {
            Chargement(texte: "Lecture du journal…")
        } else if lues.isEmpty, let e = reponses[""]?.message {
            EtatErreur(message: e) { essai += 1 }
        } else if type != nil || machine != nil || periode != .tout {
            EtatVide("Aucune action avec ces filtres.") {
                Button("Effacer les filtres") {
                    type = nil
                    machine = nil
                    periode = .tout
                }
                .buttonStyle(.bordered)
            }
        } else {
            EtatVide("Rien au journal pour l'instant.")
        }
    }

    private func lire() async {
        reponses = [:]
        enCours = true
        var p: [String: JSON] = ["limit": .de(Journal.limite)]
        if let t = type { p["type"] = .chaine(t) }
        if let d = RechercheGlobale.depuis(periode, maintenant: Date().timeIntervalSince1970) { p["since"] = .nombre(d) }
        await Parc.interroger(modele.client, "machines.journal", p, en: ReponseJournal.self) { r in reponses[r.cible.id] = r }
        if !Task.isCancelled { enCours = false }
    }
}

/// Ce que chaque machine a répondu : « Ce serveur : 12 résultats · lp : hors ligne ».
@MainActor
struct BandeauParc<T>: View {
    let reponses: [ReponseParc<T>]
    let dire: (T) -> String

    var body: some View {
        Text(reponses.map { r in "\(r.cible.nom) : " + (r.valeur.map(dire) ?? r.message ?? "en cours…") }.joined(separator: "  ·  "))
    }
}

@MainActor
private struct LigneAction: View {
    let e: ActionJournal

    private var couleur: Color {
        switch Journal.ton(e.result) {
        case .echec: return .red
        case .attente: return .avertissement
        case .neutre: return .secondary
        }
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(Journal.heure(e.at)).font(.caption.monospacedDigit()).foregroundStyle(.secondary)
            VStack(alignment: .leading, spacing: 2) {
                Text(Journal.titre(e)).font(.subheadline.weight(.medium))
                if let c = e.command { Text(c).font(.caption.monospaced()).lineLimit(4).textSelection(.enabled) }
                if let d = e.detail { Text(d).font(.caption).foregroundStyle(.secondary) }
                Text("\(Journal.nomType(e.type)) · \(e.machine)").font(.caption2).foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            if !e.result.isEmpty { Text(e.result).font(.caption).foregroundStyle(couleur) }
        }
    }
}
