import SwiftUI

/**
 * Une seule recherche dans les conversations, les fichiers des projets et les tâches, sur toutes les
 * machines (`machines.search`, comme `search-all.js`). Projet et période filtrent ici ; un appui
 * ouvre la conversation, le fichier à sa ligne ou le journal de la tâche.
 */
@MainActor
struct EcranRecherche: View {
    @Environment(ModeleAppli.self) private var modele

    @State private var requete = ""
    @State private var projet: String? = nil
    @State private var periode: PeriodeRecherche = .tout
    @State private var type: TypeResultat = .tout
    @State private var projets: [(cwd: String, nom: String)] = []
    @State private var reponses: [String: ReponseParc<ResultatsMachine>] = [:]
    @State private var enCours = false
    @State private var essai = 0
    @State private var tache: TacheOuverte? = nil

    private struct Cle: Equatable {
        let requete: String
        let essai: Int
    }

    private struct Trouve: Identifiable {
        let cible: CibleParc
        let r: ResultatsMachine
        var id: String { return cible.id }
    }

    private var mots: String { return requete.trimmingCharacters(in: .whitespacesAndNewlines) }

    private var trouves: [Trouve] {
        return Parc.ranger(reponses).compactMap { p in
            p.valeur.map { Trouve(cible: p.cible, r: $0.filtrer(projet: projet, periode: periode)) }
        }
    }

    var body: some View {
        let tous = trouves
        let montres = tous.filter { $0.r.nombre(type) > 0 }
        List {
            Section {
                Picker("Afficher", selection: $type) {
                    ForEach(TypeResultat.allCases) { t in Text(libelle(t, tous)).tag(t) }
                }
                Picker("Projet", selection: $projet) {
                    Text("Tous les projets").tag(String?.none)
                    ForEach(projets, id: \.cwd) { p in Text(p.nom).tag(String?.some(p.cwd)) }
                }
                Picker("Période", selection: $periode) {
                    ForEach(PeriodeRecherche.allCases) { p in Text(p.libelle).tag(p) }
                }
                .pickerStyle(.segmented)
            } footer: {
                if !reponses.isEmpty {
                    BandeauParc(reponses: Parc.ranger(reponses)) { r in "\(r.nombre(.tout)) résultat\(r.nombre(.tout) > 1 ? "s" : "")" }
                }
            }
            ForEach(montres) { t in
                Section(t.cible.nom) { lignes(t) }
            }
            if montres.isEmpty {
                Section { vide }
            } else if tous.contains(where: { $0.r.partielle }) {
                Section {} footer: { Text("Recherche arrêtée avant la fin : précisez les mots.") }
            }
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Recherche")
        .navigationBarTitleDisplayMode(.inline)
        .searchable(text: $requete, placement: .navigationBarDrawer(displayMode: .always), prompt: "Conversations, fichiers, tâches")
        .onChange(of: requete) { _, t in
            if t.count > RechercheGlobale.max { requete = String(t.prefix(RechercheGlobale.max)) }
        }
        .task {
            if let l = try? await modele.client.appeler("projects.list", en: ListeProjets.self) {
                projets = l.projets.map { p in (p.cwd ?? "", p.name.isEmpty ? Format.base(p.cwd) : p.name) }
            }
        }
        .task(id: Cle(requete: mots, essai: essai)) { await chercher() }
        .sheet(item: $tache) { t in
            FeuilleTache(ouverte: t) { d in
                tache = nil
                modele.ouvrirSurMachine(t.cible.id, nom: t.cible.nom,
                                        DestChat(cwd: d.cwd, sessionId: d.sessionId, titre: d.title.isEmpty ? nil : d.title))
            }
        }
    }

    private func libelle(_ t: TypeResultat, _ tous: [Trouve]) -> String {
        return tous.isEmpty ? t.libelle : "\(t.libelle) (\(tous.reduce(0) { $0 + $1.r.nombre(t) }))"
    }

    /// Recherche après 500 ms sans frappe : chaque machine lit ses journaux et ses fichiers.
    private func chercher() async {
        let q = mots
        reponses = [:]
        enCours = q.count >= RechercheGlobale.min
        guard enCours else { return }
        try? await Task.sleep(nanoseconds: 500_000_000)
        if Task.isCancelled { return }
        await Parc.interroger(modele.client, "machines.search", ["query": .chaine(q)], en: ResultatsMachine.self) { r in reponses[r.cible.id] = r }
        if !Task.isCancelled { enCours = false }
    }

    @ViewBuilder
    private func lignes(_ t: Trouve) -> some View {
        if type == .tout || type == .conversations {
            ForEach(t.r.conversations) { c in
                bouton {
                    modele.ouvrirSurMachine(t.cible.id, nom: t.cible.nom,
                                            DestChat(cwd: c.cwd, sessionId: c.sessionId, chemin: c.path, titre: c.title.isEmpty ? nil : c.title))
                } contenu: {
                    LigneTrouvee(titre: c.title.isEmpty ? "Sans titre" : c.title, detail: "\(Format.base(c.cwd)) · \(Format.ilYA(c.misAJour))",
                                 extraits: c.hits.map { extrait(RechercheGlobale.role($0.role), $0.excerpt, $0.marks) })
                }
            }
        }
        if type == .tout || type == .fichiers {
            ForEach(t.r.fichiers, id: \.chemin) { f in
                bouton {
                    modele.fichierAOuvrir = FichierDistant(appareil: t.cible.id, chemin: f.chemin, ligne: f.lignes.compactMap { $0.line }.first)
                } contenu: {
                    LigneTrouvee(titre: f.lignes.first?.name ?? f.chemin, detail: "\(Format.base(f.lignes.first?.root))/\(f.lignes.first?.path ?? "")",
                                 extraits: f.lignes.compactMap { l in l.line.map { extrait("l. \($0)", l.excerpt, l.marks) } })
                }
            }
        }
        if type == .tout || type == .taches {
            ForEach(t.r.tasks) { x in
                bouton {
                    tache = TacheOuverte(cible: t.cible, tache: x)
                } contenu: {
                    LigneTrouvee(titre: x.title.isEmpty ? "Tâche" : x.title, detail: detail(x),
                                 extraits: x.excerpt.isEmpty ? [] : [extrait(nil, x.excerpt, x.marks)])
                }
            }
        }
    }

    private func detail(_ x: TacheTrouvee) -> String {
        return [x.kind == "job" ? "Travail" : "Tâche", RechercheGlobale.etatTache(x.state), x.at.map { Format.ilYA($0) } ?? "",
                x.cwd.isEmpty ? "" : Format.base(x.cwd)].filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private func bouton<C: View>(_ action: @escaping () -> Void, @ViewBuilder contenu: () -> C) -> some View {
        return Button(action: action) { contenu().contentShape(Rectangle()) }.buttonStyle(.plain)
    }

    @ViewBuilder
    private var vide: some View {
        if mots.count < RechercheGlobale.min {
            EtatVide("Tapez au moins deux lettres.")
        } else if enCours {
            Chargement(texte: "Recherche en cours…")
        } else if trouves.isEmpty, let e = reponses[""]?.message {
            EtatErreur(message: e) { essai += 1 }
        } else {
            EtatVide("Rien trouvé.") {
                if projet != nil || periode != .tout || type != .tout {
                    Button("Effacer les filtres") {
                        projet = nil
                        periode = .tout
                        type = .tout
                    }
                    .buttonStyle(.bordered)
                }
            }
        }
    }

    private func extrait(_ tete: String?, _ texte: String, _ marks: [[Int]]) -> AttributedString {
        var a = AttributedString(tete.map { $0 + " : " } ?? "")
        a.font = .footnote.weight(.semibold)
        for m in RechercheGlobale.morceaux(texte, marks) {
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

/// Un résultat : titre, où et quand, extraits surlignés.
@MainActor
private struct LigneTrouvee: View {
    let titre: String
    let detail: String
    let extraits: [AttributedString]

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(titre).font(.subheadline.weight(.semibold)).lineLimit(2)
            Text(detail).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            ForEach(Array(extraits.enumerated()), id: \.offset) { _, e in Text(e).font(.footnote).lineLimit(4) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Tâche trouvée et la machine où elle a tourné.
struct TacheOuverte: Identifiable {
    let cible: CibleParc
    let tache: TacheTrouvee
    var id: String { return cible.id + "|" + tache.id }
}

/// Journal d'une tâche trouvée (`machines.search_task`), avec sa conversation s'il y en a une.
@MainActor
private struct FeuilleTache: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.dismiss) private var fermer
    let ouverte: TacheOuverte
    let ouvrir: (DetailTache) -> Void
    @State private var detail: DetailTache? = nil
    @State private var erreur: String? = nil

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text("\(ouverte.cible.nom) · \(RechercheGlobale.etatTache(ouverte.tache.state))").font(.caption).foregroundStyle(.secondary)
                    if let e = erreur {
                        EtatErreur(message: e)
                    } else if let d = detail {
                        if d.lines.isEmpty {
                            Text("Pas de journal pour cette tâche.")
                        } else {
                            Text(d.lines.joined(separator: "\n")).font(.caption.monospaced()).textSelection(.enabled)
                        }
                        if d.sessionId != nil {
                            Button("Ouvrir la conversation") { ouvrir(d) }.buttonStyle(.borderedProminent)
                        }
                    } else {
                        Chargement()
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding()
            }
            .navigationTitle(ouverte.tache.title.isEmpty ? "Tâche" : ouverte.tache.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Fermer") { fermer() } } }
        }
        .task {
            do {
                detail = try await modele.client.appeler(
                    "machines.search_task",
                    ["machine": .chaine(ouverte.cible.id), "kind": .chaine(ouverte.tache.kind), "id": .chaine(ouverte.tache.ident)],
                    delai: Parc.delai, en: DetailTache.self)
            } catch {
                erreur = texteErreur(error)
            }
        }
    }
}
