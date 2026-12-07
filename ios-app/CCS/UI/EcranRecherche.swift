import SwiftUI

/**
 * Recherche dans le texte de toutes les conversations (`conversations.search_all`, phase 76) :
 * filtre par projet (envoyé au serveur en `cwd`) et par date (appliqué ici sur `updated_at`),
 * extraits surlignés ; un appui ouvre la conversation.
 */
@MainActor
struct EcranRecherche: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.naviguer) private var naviguer

    @State private var requete = ""
    @State private var projet: String? = nil
    @State private var periode: PeriodeRecherche = .tout
    @State private var projets: [(cwd: String, nom: String)] = []
    @State private var resultats: ResultatsRecherche? = nil
    @State private var enCours = false
    @State private var erreur: String? = nil
    @State private var essai = 0

    private struct Cle: Equatable {
        let requete: String
        let projet: String?
        let essai: Int
    }

    var body: some View {
        List {
            Section {
                Picker("Projet", selection: $projet) {
                    Text("Tous les projets").tag(String?.none)
                    ForEach(projets, id: \.cwd) { p in Text(p.nom).tag(String?.some(p.cwd)) }
                }
                Picker("Période", selection: $periode) {
                    ForEach(PeriodeRecherche.allCases) { p in Text(p.libelle).tag(p) }
                }
                .pickerStyle(.segmented)
            }
            contenu
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Recherche")
        .navigationBarTitleDisplayMode(.inline)
        .searchable(text: $requete, placement: .navigationBarDrawer(displayMode: .always), prompt: "Mots à chercher")
        .onChange(of: requete) { _, t in
            if t.count > RechercheGlobale.max { requete = String(t.prefix(RechercheGlobale.max)) }
        }
        .task {
            if let l = try? await modele.client.appeler("projects.list", en: ListeProjets.self) {
                projets = l.projets.map { p in (p.cwd ?? "", p.name.isEmpty ? Format.base(p.cwd) : p.name) }
            }
        }
        // Recherche après 400 ms sans frappe ; le serveur lit les journaux, inutile de le harceler.
        .task(id: Cle(requete: requete.trimmingCharacters(in: .whitespacesAndNewlines), projet: projet, essai: essai)) {
            let q = requete.trimmingCharacters(in: .whitespacesAndNewlines)
            erreur = nil
            if q.count < RechercheGlobale.min {
                resultats = nil
                enCours = false
                return
            }
            try? await Task.sleep(nanoseconds: 400_000_000)
            if Task.isCancelled { return }
            enCours = true
            defer { enCours = false }
            var params: [String: JSON] = ["query": .chaine(q), "limit": .de(50)]
            if let p = projet { params["cwd"] = .chaine(p) }
            do {
                resultats = try await modele.client.appeler("conversations.search_all", params, delai: 60, en: ResultatsRecherche.self)
            } catch {
                if !Task.isCancelled { erreur = texteErreur(error) }
            }
        }
    }

    @ViewBuilder
    private var contenu: some View {
        let r = resultats
        let montres = r.map { RechercheGlobale.filtrer($0.results, periode) } ?? []
        if let e = erreur {
            Section { EtatErreur(message: e) { essai += 1 } }
        } else if enCours {
            Section { Chargement(texte: "Recherche dans les journaux…") }
        } else if let r = r, !montres.isEmpty {
            Section {
                ForEach(montres) { res in
                    Button {
                        naviguer(.chat(DestChat(cwd: res.cwd, sessionId: res.sessionId, chemin: res.path,
                                                titre: res.title.isEmpty ? nil : res.title)))
                    } label: {
                        LigneResultat(r: res).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                }
            } header: {
                Text(RechercheGlobale.note(r, montres: montres)).textCase(nil)
            }
        } else {
            Section {
                EtatVide(RechercheGlobale.vide(requete, r)) {
                    if let r = r, !r.results.isEmpty, periode != .tout {
                        Button("Chercher sur toute la période") { periode = .tout }.buttonStyle(.bordered)
                    }
                }
            }
        }
    }
}

/// Une conversation trouvée : titre, projet, date, extraits surlignés.
@MainActor
private struct LigneResultat: View {
    let r: ResultatRecherche

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(r.title.isEmpty ? "Sans titre" : r.title).font(.subheadline.weight(.semibold)).lineLimit(2)
            Text("\(Format.base(r.cwd)) · \(Format.ilYA(r.misAJour))").font(.caption).foregroundStyle(.secondary)
            ForEach(Array(r.hits.enumerated()), id: \.offset) { _, e in
                Text(extrait(e)).font(.footnote).lineLimit(4)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func extrait(_ e: Extrait) -> AttributedString {
        var a = AttributedString(RechercheGlobale.role(e.role) + " : ")
        a.font = .footnote.weight(.semibold)
        for m in RechercheGlobale.morceaux(e.excerpt, e.marks) {
            var b = AttributedString(m.texte)
            if m.surligne {
                b.backgroundColor = Color.yellow.opacity(0.35)
                b.font = .footnote.weight(.semibold)
            }
            a.append(b)
        }
        return a
    }
}
