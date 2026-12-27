import SwiftUI

/**
 * Accueil (`accueil.js`) : sessions de toutes les machines (celles qui attendent d'abord), journée,
 * messages à lire triés par Jarvis, machines. Deux lectures indépendantes, `jarvis.state` et le brief
 * de Jarvis : l'une en panne n'empêche pas l'autre. Comptes et entretien : `EcranComptes`.
 */
@MainActor
struct EcranAccueil: View {
    /// Passe à un autre onglet (Sessions, Réseau).
    let allerA: (Onglet) -> Void

    @Environment(ModeleAppli.self) private var modele
    @State private var parc: EtatParc? = nil
    @State private var brief: BriefAccueil? = nil
    @State private var compte: String? = nil
    @State private var erreurParc: String? = nil
    @State private var erreurBrief: String? = nil
    @State private var briefLu = Date.distantPast

    private static let jour: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.dateFormat = "EEEE d MMMM"
        return f
    }()

    private var client: CcsClient { return modele.client }

    var body: some View {
        List {
            Section { entete }
            Section { sessions } header: { titre("Sessions", lien: "Toutes") { allerA(.sessions) } }
            Section("Ta journée") { journee }
            Section("Messages à lire") { messages }
            Section { machines } header: { titre("Machines", lien: "Réseau") { allerA(.reseau) } }
            Section {
                NavigationLink(value: Destination.comptes) {
                    LigneAccueil(titre: "Compte Claude : \(compte ?? "…")", detail: "Quotas, bascule, moteurs et entretien")
                }
            }
        }
        .listStyle(.insetGrouped)
        .navigationTitle(Accueil.salut(Calendar.current.component(.hour, from: Date())))
        .refreshable { await lire(frais: true) }
        .task(id: client.etat.estConnecte) {
            guard client.etat.estConnecte else { return }
            while !Task.isCancelled {
                await lire(frais: false)
                try? await Task.sleep(nanoseconds: 60_000_000_000)
            }
        }
    }

    private var entete: some View {
        VStack(alignment: .leading, spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(Self.jour.string(from: Date()).capitalized(with: Locale(identifier: "fr_FR"))).font(.headline)
                let p = Accueil.phrase(parc, brief)
                if !p.isEmpty { Text(p).font(.subheadline).foregroundStyle(.secondary) }
            }
            NavigationLink(value: Destination.jarvis) {
                Label("Parler à Jarvis", systemImage: "waveform").font(.body.weight(.medium)).frame(minHeight: 36)
            }
        }
        .padding(.vertical, 4)
    }

    private func titre(_ t: String, lien: String, _ suivre: @escaping () -> Void) -> some View {
        HStack {
            Text(t)
            Spacer()
            Button(lien, action: suivre).font(.footnote).textCase(nil)
        }
    }

    @ViewBuilder
    private var sessions: some View {
        if let p = parc {
            let r = Accueil.ranger(p.sessions)
            if r.montrees.isEmpty { discret("Aucune session active.") }
            ForEach(Array(r.montrees.enumerated()), id: \.offset) { _, s in
                Button { ouvrir(s) } label: {
                    LigneAccueil(titre: s.name, detail: detail(s), etat: s.etat, point: couleur(s.state), suite: true)
                }
                .buttonStyle(.plain)
            }
            if r.reste > 0 { discret("\(Accueil.pluriel(r.reste, "autre")) en veille ou au repos.") }
            ForEach(p.erreurs, id: \.self) { e in Text(e).font(.footnote).foregroundStyle(.red) }
        } else if let e = erreurParc {
            EtatErreur(message: "Sessions indisponibles : \(e)") { Task { await lire(frais: false) } }
        } else {
            Chargement(texte: "Lecture des sessions…")
        }
    }

    @ViewBuilder
    private var journee: some View {
        if let b = brief {
            if b.journee.isEmpty {
                discret(b.pasRelie.contains("agenda") ? "Agenda : à relier dans Jarvis, Comptes." : "Rien de prévu aujourd'hui.")
            }
            ForEach(Array(b.journee.enumerated()), id: \.offset) { _, m in
                LigneAccueil(titre: m.titre, detail: m.detail, heure: m.heure.isEmpty ? "Journée" : m.heure)
            }
            ForEach(Array(b.terminees.enumerated()), id: \.offset) { _, n in
                LigneAccueil(titre: n, detail: "Depuis hier soir", etat: "finie", point: .green)
            }
            ForEach(Array(b.travaux.enumerated()), id: \.offset) { _, t in
                LigneAccueil(titre: t.projet.isEmpty ? "Travail planifié" : t.projet, detail: "Depuis hier soir", etat: t.etat,
                             point: t.etat == "fini" ? .green : .red)
            }
            ForEach(b.erreurs, id: \.self) { e in Text(e).font(.footnote).foregroundStyle(.red) }
        } else if let e = erreurBrief {
            EtatErreur(message: e) { Task { await lire(frais: true) } }
        } else {
            Chargement(texte: "Lecture du brief…")
        }
    }

    @ViewBuilder
    private var messages: some View {
        if let b = brief {
            if b.messages.isEmpty {
                discret(b.pasRelie.contains("boîte mail") && b.nonLus == 0 ? "Boîte mail : à relier dans Jarvis, Comptes."
                        : "Rien qui demande ton attention.")
            }
            ForEach(Array(b.messages.enumerated()), id: \.offset) { _, m in
                LigneAccueil(titre: m.titre, detail: m.detail, etat: m.par)
            }
            if b.ecartes > 0 {
                discret("\(Accueil.pluriel(b.ecartes, "message")) sans urgence \(b.ecartes > 1 ? "écartés" : "écarté").")
            }
        } else {
            discret(erreurBrief == nil ? "Lecture…" : "Messages indisponibles.")
        }
    }

    @ViewBuilder
    private var machines: some View {
        if let p = parc {
            ForEach(Array(p.machines.enumerated()), id: \.offset) { _, m in
                LigneAccueil(titre: m.nom, detail: Accueil.charge(m), point: m.online ? .green : .secondary)
            }
        } else {
            discret(erreurParc == nil ? "Lecture…" : "Machines indisponibles.")
        }
    }

    private func discret(_ t: String) -> some View { return Text(t).font(.subheadline).foregroundStyle(.secondary) }

    private func couleur(_ etat: String) -> Color {
        switch etat {
        case "waiting": return .avertissement
        case "working": return .green
        default: return .secondary
        }
    }

    private func detail(_ s: SessionParc) -> String {
        var d: [String] = []
        if !s.project.isEmpty && s.project != s.name { d.append(s.project) }
        if let m = s.nomMachine { d.append(m) }
        if s.sousAgents > 0 { d.append(Accueil.pluriel(s.sousAgents, "sous-agent")) }
        return d.joined(separator: " · ")
    }

    private func ouvrir(_ s: SessionParc) {
        // Une session de terminal tourne déjà ailleurs : la reprendre ici en ouvrirait une seconde.
        guard s.kind == "chat" else { allerA(.sessions); return }
        let dest = DestChat(cwd: s.cwd, sessionId: s.sessionId.isEmpty ? nil : s.sessionId, titre: s.title.isEmpty ? s.name : s.title, chatId: s.chatId)
        modele.ouvrirSurMachine(s.ici ? "" : (s.machine ?? ""), nom: s.nomMachine ?? s.machine ?? "Ce serveur", dest)
    }

    private func lire(frais: Bool) async {
        async let reseau: Void = lireParc()
        async let jour: Void = lireBrief(frais: frais)
        async let actif: Void = lireCompte()
        _ = await (reseau, jour, actif)
    }

    private func lireParc() async {
        do {
            parc = try await client.appeler("jarvis.state", en: EtatParc.self)
            erreurParc = nil
        } catch {
            if !Task.isCancelled { erreurParc = error.localizedDescription }
        }
    }

    private func lireBrief(frais: Bool) async {
        guard frais || brief == nil || Date().timeIntervalSince(briefLu) >= 300 else { return }
        do {
            let p: [String: JSON] = ["chemin": .chaine("accueil"), "corps": .objet(["frais": .booleen(frais)])]
            brief = try await client.appeler("jarvis.live", p, delai: 45, en: BriefAccueil.self)
            briefLu = Date()
            erreurBrief = nil
        } catch {
            if !Task.isCancelled { erreurBrief = error.localizedDescription }
        }
    }

    private func lireCompte() async {
        guard let c = try? await client.appeler("accounts.cards", en: Cartes.self) else { return }
        compte = c.cards.first(where: { $0.active })?.name ?? "aucun"
    }
}

@MainActor
private struct LigneAccueil: View {
    let titre: String
    var detail = ""
    var etat = ""
    var heure: String? = nil
    var point: Color? = nil
    var suite = false

    var body: some View {
        HStack(spacing: 12) {
            if let h = heure { Text(h).font(.subheadline.monospacedDigit().weight(.semibold)) } else if let p = point { Pastille(couleur: p, taille: 8) }
            VStack(alignment: .leading, spacing: 2) {
                Text(titre).lineLimit(2)
                if !detail.isEmpty { Text(detail).font(.footnote).foregroundStyle(.secondary).lineLimit(1) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            if !etat.isEmpty { Text(etat).font(.footnote).foregroundStyle(.secondary) }
            if suite { Image(systemName: "chevron.right").font(.footnote).foregroundStyle(.tertiary) }
        }
        .contentShape(Rectangle())
    }
}
