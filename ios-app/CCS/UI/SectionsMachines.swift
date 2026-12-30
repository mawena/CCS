import SwiftUI

/// Lignes montrées par machine quand il y en a plusieurs : tout reste à portée de pouce, « Voir plus » fait le reste.
let apercuMachine = 6
let pasProjets = 40
let pasConversations = 60

/// « 2 en cours · 12 projets », ou pourquoi on ne sait rien de cette machine.
func resumeMachine(_ v: VueMachine) -> String {
    if let raison = v.machine.absente { return raison }
    guard let l = v.liste else { return v.erreur ?? "connexion…" }
    let n = l.projets.count
    var compte = "\(n) projet" + (n > 1 ? "s" : "")
    if !v.chats.isEmpty { compte = "\(v.chats.count) en cours · " + compte }
    return v.connectee ? compte : compte + " · " + (v.erreur ?? "connexion…")
}

func resumeProjet(_ p: Projet) -> String {
    var t = "\(p.total) conversation(s)"
    if p.open > 0 { t += " · \(p.open) ouverte(s)" }
    if !p.exists { t += " · dossier absent" }
    return t
}

/// Session ouverte : pastille d'état, nom du projet, avancement.
@MainActor
struct EtiquetteChat: View {
    let ch: ChatOuvert
    let etat: String

    var body: some View {
        let e = EtatChat.de(etat)
        HStack(spacing: 12) {
            Pastille(couleur: couleurEtat(e.ton), taille: 12)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Marques(epingle: ch.pinned > 0, important: ch.important == true)
                    Text(Format.base(ch.cwd)).foregroundStyle(.primary).lineLimit(1)
                }
                Text("\(e.libelle) · \(Format.base(ch.cwd))").font(.footnote).foregroundStyle(.secondary)
                if let a = ch.progress { VueAvancement(avancement: a).padding(.top, 2) }
            }
            Spacer()
        }
        .contentShape(Rectangle())
    }
}

/// Icône, nom, marques et résumé d'un projet.
@MainActor
struct EtiquetteProjet: View {
    let p: Projet

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: p.exists ? "folder" : "folder.badge.questionmark").foregroundStyle(Color.accentCcs)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Marques(epingle: p.epingle, important: p.important == true)
                    Text(p.name).foregroundStyle(.primary).lineLimit(1)
                    if let prof = p.profile { Etiquette(texte: prof) }
                }
                Text(resumeProjet(p)).font(.footnote).foregroundStyle(.secondary)
            }
            Spacer()
        }
        .contentShape(Rectangle())
    }
}

/// En-tête d'une machine : nom, résumé et, si elle se replie, un chevron.
@MainActor
struct EnteteMachine: View {
    let nom: String
    let resume: String
    let serveur: Bool
    /// nil : ne se replie pas (machine pilotée, ou rien à montrer).
    var ouverte: Bool? = nil
    var basculer: () -> Void = {}

    var body: some View {
        if let o = ouverte {
            Button(action: basculer) { contenu(o) }
                .buttonStyle(.plain)
                .accessibilityValue(o ? "dépliée" : "repliée")
        } else {
            contenu(nil)
        }
    }

    private func contenu(_ o: Bool?) -> some View {
        HStack(spacing: 12) {
            Image(systemName: serveur ? "cloud" : "desktopcomputer").foregroundStyle(.secondary).frame(width: 26)
            VStack(alignment: .leading, spacing: 2) {
                Text(nom).font(.headline).lineLimit(1)
                Text(resume).font(.footnote).foregroundStyle(.secondary).lineLimit(2)
            }
            Spacer()
            if let o = o {
                Image(systemName: "chevron.right")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.secondary)
                    .rotationEffect(.degrees(o ? 90 : 0))
            }
        }
        .contentShape(Rectangle())
    }
}

/**
 * Une autre machine : en-tête repliable, sessions en cours, projets et conversations récentes.
 * Toucher une ligne pilote cette machine, puis ouvre la session ou le projet.
 */
@MainActor
struct SectionMachine: View {
    @Environment(ModeleAppli.self) private var modele
    let v: VueMachine
    let importants: Bool
    @State private var projetsEnPlus = 0
    @State private var convsEnPlus = 0

    private var vide: Bool { return v.liste == nil && v.chats.isEmpty }
    private var ouverte: Bool { return !vide && !modele.parc.repliees.contains(v.id) }

    var body: some View {
        Section {
            EnteteMachine(nom: v.nom, resume: resumeMachine(v), serveur: v.id.isEmpty, ouverte: vide ? nil : ouverte) {
                withAnimation {
                    if ouverte { modele.parc.repliees.insert(v.id) } else { modele.parc.repliees.remove(v.id) }
                }
            }
            if ouverte { lignes }
        }
    }

    @ViewBuilder
    private var lignes: some View {
        let chats = v.chats.filter { !importants || $0.important == true }
        let projets = (v.liste?.projets ?? []).filter { !importants || $0.important == true }
        let convs = (v.liste?.conversations ?? []).filter { !importants || $0.important == true }
        if !chats.isEmpty {
            titre("En cours")
            ForEach(chats) { ch in
                Button {
                    ouvrir(DestChat(cwd: ch.cwd, sessionId: ch.sessionId, chemin: ch.path, titre: Format.base(ch.cwd), chatId: ch.chatId))
                } label: {
                    EtiquetteChat(ch: ch, etat: ch.state)
                }
                .buttonStyle(.plain)
                .accessibilityHint("Pilote \(v.nom) puis ouvre la session")
            }
        }
        if !projets.isEmpty {
            titre("Projets")
            ForEach(projets.prefix(apercuMachine + projetsEnPlus)) { p in
                Button {
                    modele.ouvrirProjetSurMachine(v.id, nom: v.nom, p.cwd ?? "")
                } label: {
                    EtiquetteProjet(p: p)
                }
                .buttonStyle(.plain)
                .accessibilityHint("Pilote \(v.nom) puis ouvre le projet")
            }
            if projets.count > apercuMachine + projetsEnPlus {
                Button("Voir plus de projets (\(projets.count - apercuMachine - projetsEnPlus))") { projetsEnPlus += pasProjets }
            }
        }
        if !convs.isEmpty { conversations(convs) }
        if v.liste != nil && chats.isEmpty && projets.isEmpty && convs.isEmpty {
            Text(importants ? "Rien d'important sur cette machine." : "Rien ne correspond sur cette machine.")
                .font(.footnote).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder
    private func conversations(_ convs: [Conversation]) -> some View {
        let ouvertes = Set(v.chats.compactMap { $0.sessionId })
        titre("Conversations récentes")
        ForEach(convs.prefix(apercuMachine + convsEnPlus)) { c in
            Button {
                ouvrir(DestChat(cwd: c.cwd, sessionId: c.sessionId, chemin: c.path, titre: c.titre))
            } label: {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        Marques(epingle: c.epingle, important: c.important == true)
                        Text(c.titre).lineLimit(2).foregroundStyle(c.dossierExiste ? Color.primary : Color.secondary)
                        if ouvertes.contains(c.sessionId) { Etiquette(texte: "ouverte") }
                    }
                    Text([Format.base(c.cwd), Format.ilYA(c.misAJour)].filter { !$0.isEmpty }.joined(separator: " · "))
                        .font(.footnote).foregroundStyle(.secondary).lineLimit(1)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("Pilote \(v.nom) puis ouvre la conversation")
        }
        if convs.count > apercuMachine + convsEnPlus {
            Button("Voir plus de conversations (\(convs.count - apercuMachine - convsEnPlus))") { convsEnPlus += pasConversations }
        }
    }

    private func titre(_ t: String) -> some View {
        Text(t).font(.footnote.weight(.semibold)).foregroundStyle(.secondary).accessibilityAddTraits(.isHeader)
    }

    private func ouvrir(_ d: DestChat) {
        modele.ouvrirSurMachine(v.id, nom: v.nom, d)
    }
}
