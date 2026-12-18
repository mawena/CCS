import SwiftUI

/**
 * Tableau des connexions (`pages-connections.js`, phase 104) : alertes en tête, puis une carte par
 * machine (Claude, Codex, clés d'API) et les machines injoignables. Réservé au super-administrateur :
 * si le pont répond « refuse » (ou ne connaît pas la méthode), la section reste masquée.
 * `rechargement` change à chaque relecture de l'écran des comptes, ce qui relit aussi le tableau.
 */
@MainActor
struct CarteConnexions: View {
    @Environment(ModeleAppli.self) private var modele
    let rechargement: Int

    @State private var autorise = true
    @State private var charge = false
    @State private var tableau: TableauConnexions? = nil

    var body: some View {
        Group {
            if autorise && charge { contenu }
        }
        .task(id: rechargement) { await relire() }
    }

    private var contenu: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("Connexions").font(.headline).accessibilityAddTraits(.isHeader)
                Spacer()
                if let at = tableau?.at {
                    Text("relevé \(Format.ilYA(at))").font(.footnote).foregroundStyle(.secondary)
                }
            }
            if let b = tableau {
                if b.alerts.isEmpty {
                    Text("Toutes les connexions sont en ordre.").font(.subheadline).foregroundStyle(Color.reussite)
                } else {
                    ForEach(b.alerts) { LigneAlerte(alerte: $0) }
                }
                ForEach(b.machines) { VueMachine(machine: $0, fournisseurs: b.providers) }
                ForEach(b.unreachable) { u in
                    let texte = "\(u.id) : injoignable" + (u.why.isEmpty ? "" : " (\(u.why))")
                    Text(texte)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(12)
                        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.10)))
                        .accessibilityLabel("Machine \(texte)")
                }
            } else {
                Text("Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus).")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(RoundedRectangle(cornerRadius: 14).fill(Color.carte))
    }

    private func relire() async {
        do {
            let r = try await modele.client.appeler("connections.board", en: ReponseConnexions.self)
            tableau = r.board
            charge = true
            autorise = true
        } catch {
            // refus (pas super-administrateur) ou pont ancien : section masquée ; réseau coupé : dernier relevé gardé
            if let e = error as? RpcErreur, ["refuse", "inconnu", "method_not_found"].contains(e.code) { autorise = false }
        }
    }
}

/// Alerte : liseré à gauche rouge (error), orange (warn) ou gris (info).
private struct LigneAlerte: View {
    let alerte: AlerteConnexion

    private var lisere: Color {
        switch alerte.level {
        case "error": return .red
        case "warn": return .avertissement
        default: return .gray
        }
    }

    private var gravite: String {
        switch alerte.level {
        case "error": return "Erreur"
        case "warn": return "Avertissement"
        default: return "Information"
        }
    }

    var body: some View {
        HStack(spacing: 10) {
            RoundedRectangle(cornerRadius: 2).fill(lisere).frame(width: 4)
            Text(alerte.text).font(.subheadline).frame(maxWidth: .infinity, alignment: .leading)
        }
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(gravite) : \(alerte.text)")
    }
}

/// Une machine : nom, Claude, Codex, clés. Lue d'un seul bloc par VoiceOver.
private struct VueMachine: View {
    let machine: MachineConnexions
    let fournisseurs: [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(machine.id).font(.subheadline.weight(.semibold))
            LigneEtatConnexion(titre: "Claude", etat: machine.claudeEtat, detail: Connexions.detailClaude(machine))
            LigneEtatConnexion(titre: "Codex", etat: machine.codexEtat, detail: Connexions.detailCodex(machine))
            ForEach(fournisseurs, id: \.self) { f in
                LigneEtatConnexion(titre: "Clé \(f)", etat: machine.cles[f] == true ? "ok" : "absent", detail: "")
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 10).fill(Color.secondary.opacity(0.10)))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Connexions.description(machine, fournisseurs: fournisseurs))
    }
}

/// « ● Claude · connecté » avec compte et expiration dessous : point coloré, mais aussi le mot (jamais la couleur seule).
private struct LigneEtatConnexion: View {
    let titre: String
    let etat: String
    let detail: String

    private var couleur: Color {
        switch Connexions.niveau(etat) {
        case .bon: return .reussite
        case .erreur: return .red
        case .neutre: return .gray
        }
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Pastille(couleur: couleur, taille: 9)
            VStack(alignment: .leading, spacing: 1) {
                Text("\(titre) · \(Connexions.libelle(etat))")
                    .font(.subheadline)
                    .foregroundStyle(etat == "dead" ? Color.red : Color.primary)
                if !detail.isEmpty {
                    Text(detail).font(.footnote).foregroundStyle(.secondary)
                }
            }
        }
    }
}
