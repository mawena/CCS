import SwiftUI

/// Couleur de la pastille d'un état de chat (« En cours »).
func couleurEtat(_ t: EtatChat.Ton) -> Color {
    switch t {
    case .occupe: return .accentCcs
    case .attente: return .avertissement
    case .pret: return .reussite
    case .arret: return .secondary
    }
}

/**
 * Sessions (`sessions.js`, version téléphone : une colonne) : « En cours » (chats ouverts dans le
 * pont, état en direct), projets, conversations récentes, recherche, corbeille, nouvelle session.
 */
@MainActor
struct EcranSessions: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.naviguer) private var naviguer

    @State private var recherche = ""
    @State private var liste: ListeProjets? = nil
    @State private var chats: [ChatOuvert] = []
    @State private var etats: [String: String] = [:]          // chat_id → état poussé en direct
    @State private var erreur: String? = nil
    @State private var montresProjets = 40
    @State private var montresConvs = 60
    @State private var nouvelle = false
    @State private var nouvelleDans = ""
    @State private var ajouter = false
    @State private var corbeille = false
    @State private var aRetirer: Projet? = nil
    @State private var aFermer: ChatOuvert? = nil
    @State private var importants = false                     // filtre « Importants »
    @State private var actions = EtatActions()
    @State private var demandes = Demandes()

    private var client: CcsClient { return modele.client }

    var body: some View {
        List {
            if !chats.isEmpty {
                Section(titreEnCours) {
                    ForEach(chats) { ch in ligneChat(ch) }
                }
            }
            sectionsAutresMachines
            contenu
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Sessions")
        .searchable(text: $recherche, prompt: "Rechercher une conversation")
        .refreshable {
            Task { await modele.rafraichirChatsAutres() }     // lent (ssh) : ne retient pas la liste
            await chargerChats()
            await charger()
        }
        .toolbar {
            ToolbarItem(placement: .topBarLeading) {
                BoutonMachine()
            }
            ToolbarItem(placement: .primaryAction) {
                Button {
                    naviguer(.recherche)
                } label: {
                    Label("Chercher dans les conversations", systemImage: "text.magnifyingglass")
                }
            }
            ToolbarItem(placement: .primaryAction) {
                Button {
                    nouvelleDans = ""
                    nouvelle = true
                } label: {
                    Label("Nouvelle session", systemImage: "square.and.pencil")
                }
            }
        }
        .task(id: client.etat.estConnecte) {
            guard client.etat.estConnecte else { return }
            Task { await modele.rafraichirChatsAutres() }     // lent (ssh) : ne retient pas la liste
            await chargerChats()
            await charger()
        }
        .task(id: recherche) {
            if liste == nil { return }
            try? await Task.sleep(nanoseconds: 300_000_000)
            if Task.isCancelled { return }
            montresProjets = 40
            montresConvs = 60
            await charger()
        }
        .task {
            // état des chats en direct (StateChanged) ; un chat inconnu : la liste est relue
            for await d in client.flux("chat.event") {
                let id = d.texte("chat_id")
                guard !id.isEmpty, let ev = d["event"], ev.texte("type") == "StateChanged" else { continue }
                let s = ev.texte("state")
                if s.isEmpty { continue }
                if chats.contains(where: { $0.chatId == id }) {
                    etats[id] = s
                    if s == "idle" { Task { await lireAvancement(id) } }   // fin de tour : avancement relu
                } else {
                    await chargerChats()
                }
            }
        }
        .actionsConversation(actions) { Task { await charger() } }
        .demandes(demandes)
        .sheet(isPresented: $nouvelle) {
            FeuilleNouvelleSession(connus: (liste?.projets ?? []).filter { $0.exists }.compactMap { $0.cwd }, initial: nouvelleDans,
                                   depuisModele: { r in lanceDepuisModele(r) }) { r, chemin in
                nouvelle = false
                Task { await chargerChats() }
                let cwd = r.cwd.isEmpty ? chemin : r.cwd
                naviguer(.chat(DestChat(cwd: cwd, sessionId: r.sessionId, chemin: r.path, titre: Format.base(cwd), chatId: r.chatId)))
            }
        }
        .sheet(isPresented: $ajouter) {
            FeuilleAjouterProjet { _ in
                ajouter = false
                Task { await charger() }
            }
        }
        .sheet(isPresented: $corbeille) {
            FeuilleCorbeille { Task { await charger() } }
        }
        .confirmationDialog(
            "Retirer « \(aRetirer?.name ?? "") » de la liste ?",
            isPresented: Binding<Bool>(get: { aRetirer != nil }, set: { if !$0 { aRetirer = nil } }),
            titleVisibility: .visible,
            presenting: aRetirer
        ) { p in
            Button("Retirer", role: .destructive) { retirer(p) }
        } message: { _ in
            Text("Le dossier et ses conversations ne sont pas effacés ; le projet revient dans la liste si une nouvelle conversation y démarre.")
        }
        .confirmationDialog(
            "Fermer le chat « \(Format.base(aFermer?.cwd)) » ?",
            isPresented: Binding<Bool>(get: { aFermer != nil }, set: { if !$0 { aFermer = nil } }),
            titleVisibility: .visible,
            presenting: aFermer
        ) { ch in
            Button("Fermer", role: .destructive) { fermerChat(ch) }
        } message: { _ in
            Text("Claude s'arrête ; la conversation reste dans l'historique.")
        }
    }

    @ViewBuilder
    private var contenu: some View {
        if let l = liste {
            if l.projets.isEmpty && l.conversations.isEmpty {
                Section {
                    if !recherche.trimmingCharacters(in: .whitespaces).isEmpty {
                        EtatVide("Rien trouvé pour « \(recherche.trimmingCharacters(in: .whitespaces)) ».") {
                            Button("Effacer la recherche") { recherche = "" }.buttonStyle(.bordered)
                        }
                    } else {
                        EtatVide("Aucun projet ni conversation pour l'instant.")
                    }
                }
            } else {
                if let m = erreur {
                    Section { Text(m).foregroundStyle(.red) }
                }
                if importants || l.projets.contains(where: { $0.important == true }) || l.conversations.contains(where: { $0.important == true }) {
                    Section {
                        Toggle(isOn: $importants) { Label("Importants seulement", systemImage: "star") }
                    }
                }
                sectionProjets(l)
                sectionConversations(l)
                Section {
                    Button {
                        corbeille = true
                    } label: {
                        Label("Corbeille", systemImage: "trash")
                    }
                }
            }
        } else if let m = erreur {
            Section { EtatErreur(message: m) { Task { await charger() } } }
        } else {
            Section { Chargement() }
        }
    }

    private func ligneChat(_ ch: ChatOuvert) -> some View {
        return Button {
            naviguer(.chat(destination(ch)))
        } label: {
            etiquetteChat(ch, etat: etats[ch.chatId] ?? ch.state)
        }
        .buttonStyle(.plain)
        .contextMenu {
            if let sid = ch.sessionId, let imp = ch.important {
                EntreesMarques(epingle: ch.pinned > 0, important: imp, feminin: true) { cle, v in
                    marquer("conversations.mark", ["session_id": .chaine(sid), cle: .de(v)])
                }
            }
        }
        .swipeActions(edge: .trailing) {
            Button("Fermer") { aFermer = ch }.tint(.red)
        }
    }

    private func destination(_ ch: ChatOuvert) -> DestChat {
        return DestChat(cwd: ch.cwd, sessionId: ch.sessionId, chemin: ch.path, titre: Format.base(ch.cwd), chatId: ch.chatId)
    }

    private func etiquetteChat(_ ch: ChatOuvert, etat: String) -> some View {
        let e = EtatChat.de(etat)
        return HStack(spacing: 12) {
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

    /// « En cours », précisé « · Ce serveur » quand d'autres machines ont leur section.
    private var titreEnCours: String {
        if client.machine.isEmpty && !modele.chatsAutres.isEmpty { return "En cours · \(CcsClient.ceServeur)" }
        return "En cours"
    }

    /// Une section par autre machine en ligne (seulement quand ce serveur est la machine pilotée) :
    /// toucher une session pilote cette machine puis ouvre le chat.
    @ViewBuilder
    private var sectionsAutresMachines: some View {
        if client.machine.isEmpty {
            ForEach(modele.chatsAutres) { m in
                Section {
                    if let err = m.erreur {
                        Text(err).font(.footnote).foregroundStyle(.secondary)
                    } else if m.chats.isEmpty {
                        Text("Aucune session en cours.").font(.footnote).foregroundStyle(.secondary)
                    } else {
                        ForEach(m.chats) { ch in
                            Button {
                                modele.ouvrirSurMachine(m.id, nom: m.nom, destination(ch))
                            } label: {
                                etiquetteChat(ch, etat: ch.state)
                            }
                            .buttonStyle(.plain)
                            .accessibilityHint("Pilote \(m.nom) puis ouvre la session")
                        }
                    }
                } header: {
                    Label(m.nom, systemImage: "desktopcomputer")
                }
            }
        }
    }

    private func sectionProjets(_ l: ListeProjets) -> some View {
        let projets = l.projets.filter { !importants || $0.important == true }
        return Section {
            if projets.isEmpty {
                Text("Aucun projet ne correspond.").foregroundStyle(.secondary)
            }
            ForEach(projets.prefix(montresProjets)) { p in
                LigneProjet(p: p, surNouveauChat: {
                    nouvelleDans = p.cwd ?? ""
                    nouvelle = true
                }, surRetirer: { aRetirer = p }, surRenommer: { renommer(p) }, surMarquer: { cle, v in
                    marquer("projects.mark", ["cwd": .de(p.cwd), cle: .de(v)])
                })
            }
            if projets.count > montresProjets {
                Button("Voir plus de projets (\(projets.count - montresProjets))") { montresProjets += 40 }
            }
        } header: {
            HStack {
                Text("Projets")
                Spacer()
                Button {
                    ajouter = true
                } label: {
                    Label("Ajouter", systemImage: "plus")
                }
                .font(.footnote)
                .textCase(nil)
            }
        }
    }

    private func sectionConversations(_ l: ListeProjets) -> some View {
        let convs = l.conversations.filter { !importants || $0.important == true }
        let ouvertes = Set(chats.compactMap { $0.sessionId })
        return Section("Conversations récentes") {
            if convs.isEmpty {
                Text(recherche.isEmpty ? "Aucune conversation." : "Aucune conversation ne correspond.").foregroundStyle(.secondary)
            }
            ForEach(convs.prefix(montresConvs)) { c in
                LigneConversation(c: c, ouverte: ouvertes.contains(c.sessionId), montrerProjet: true, actions: actions)
                    .swipeActions(edge: .trailing) {
                        Button("Supprimer") { actions.supprimer = c }.tint(.red)
                    }
            }
            if convs.count > montresConvs {
                Button("Voir plus de conversations (\(convs.count - montresConvs))") { montresConvs += 60 }
            }
        }
    }

    /**
     * Chat lancé par un modèle (`templates.start`) : il s'ouvre comme un nouveau chat ; s'il tourne
     * sur une autre machine que celle pilotée (ou sur ce serveur alors qu'on en pilote une autre),
     * cette machine devient d'abord la machine pilotée.
     */
    private func lanceDepuisModele(_ r: GabaritLance) {
        nouvelle = false
        let dest = DestChat(cwd: r.cwd, titre: Format.base(r.cwd), chatId: r.chatId)
        let cible = r.machineCible
        if cible == client.machine {
            Task { await chargerChats() }
            naviguer(.chat(dest))
        } else {
            let nom = cible.isEmpty ? CcsClient.ceServeur : (modele.machines.first { $0.id == cible }?.name ?? cible)
            modele.ouvrirSurMachine(cible, nom: nom, dest)
        }
    }

    private func chargerChats() async {
        if let r = try? await client.appeler("chat.list", en: ListeChats.self) {
            // épinglés d'abord, dans l'ordre où ils l'ont été ; le reste garde son ordre
            chats = r.chats.filter { $0.pinned > 0 }.sorted { $0.pinned < $1.pinned } + r.chats.filter { $0.pinned <= 0 }
            etats = [:]
            PartageWidget.publier(r.chats)
        }
    }

    /// Avancement d'un chat de la liste (`chat.progress`) ; erreur ou pont ancien : rien ne change.
    private func lireAvancement(_ id: String) async {
        guard let r = try? await client.appeler("chat.progress", ["chat_id": .chaine(id)], en: ReponseAvancement.self),
              let i = chats.firstIndex(where: { $0.chatId == id }) else { return }
        chats[i].progress = r.progress
    }

    private func charger() async {
        do {
            liste = try await client.appeler("projects.list", ["query": .chaine(recherche)], en: ListeProjets.self)
            erreur = nil
        } catch {
            erreur = texteErreur(error)
        }
    }

    /// Épingle ou marque important un projet ou une session, puis relit les listes.
    private func marquer(_ methode: String, _ params: [String: JSON]) {
        Task { @MainActor in
            do {
                _ = try await client.appeler(methode, params)
                await chargerChats()
                await charger()
            } catch {
                modele.avis.dire(texteErreur(error))
            }
        }
    }

    private func retirer(_ p: Projet) {
        Task { @MainActor in
            do {
                _ = try await client.appeler("projects.remove", ["cwd": .de(p.cwd)])
                modele.avis.dire("« \(p.name) » retiré de la liste.")
                await charger()
            } catch {
                modele.avis.dire(texteErreur(error))
            }
        }
    }

    /// Renomme le dossier du projet (`projects.rename`) : conversations et mémoire suivent.
    private func renommer(_ p: Projet) {
        guard let cwd = p.cwd, p.exists else { return }
        let ancien = Fichiers.nom(cwd)
        Task { @MainActor in
            guard let nom = await demandes.nom("Renommer « \(ancien) »", initial: ancien, bouton: "Renommer",
                                               verifier: Renommage.verifier) else { return }
            if Renommage.inchange(nom, ancien) { return }
            do {
                let r = try await client.appeler("projects.rename", Renommage.params(cwd, nom), delai: 60)
                modele.avis.dire(Renommage.reussite(r["cwd"]?.chaine ?? Fichiers.joindre(Fichiers.parent(cwd), nom)))
                await charger()
                await chargerChats()
            } catch let e as RpcErreur {
                modele.avis.dire(Renommage.message(e.code, e.message), long: true)
            } catch {
                modele.avis.dire(texteErreur(error), long: true)
            }
        }
    }

    private func fermerChat(_ ch: ChatOuvert) {
        Task { @MainActor in
            _ = try? await client.appeler("chat.close", ["chat_id": .chaine(ch.chatId)])
            await chargerChats()
        }
    }
}

@MainActor
private struct LigneProjet: View {
    @Environment(\.naviguer) private var naviguer
    let p: Projet
    let surNouveauChat: () -> Void
    let surRetirer: () -> Void
    let surRenommer: () -> Void
    let surMarquer: (String, Bool) -> Void

    var body: some View {
        HStack(spacing: 12) {
            Button {
                naviguer(.projet(p.cwd ?? ""))
            } label: {
                HStack(spacing: 12) {
                    Image(systemName: p.exists ? "folder" : "folder.badge.questionmark").foregroundStyle(Color.accentCcs)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Marques(epingle: p.epingle, important: p.important == true)
                            Text(p.name).foregroundStyle(.primary).lineLimit(1)
                            if let prof = p.profile { Etiquette(texte: prof) }
                        }
                        Text(sousTitre).font(.footnote).foregroundStyle(.secondary)
                    }
                    Spacer()
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            if p.exists {
                Button(action: surNouveauChat) {
                    Image(systemName: "plus.bubble")
                }
                .buttonStyle(.borderless)
                .accessibilityLabel("Nouveau chat dans \(p.name)")
            }
        }
        .contextMenu {
            if let imp = p.important {
                EntreesMarques(epingle: p.epingle, important: imp, feminin: false, faire: surMarquer)
            }
            if p.exists && p.cwd != nil {
                Button(action: surRenommer) {
                    Label("Renommer", systemImage: "pencil")
                }
            }
            Button(role: .destructive, action: surRetirer) {
                Label("Retirer de la liste", systemImage: "minus.circle")
            }
        }
        .swipeActions(edge: .trailing) {
            Button("Retirer", action: surRetirer).tint(.red)
        }
    }

    private var sousTitre: String {
        var t = "\(p.total) conversation(s)"
        if p.open > 0 { t += " · \(p.open) ouverte(s)" }
        if !p.exists { t += " · dossier absent" }
        return t
    }
}

/// Avancement d'une session (`progress.js`) : barres « Tâche » et « Global » compactes, puis le libellé discret.
struct VueAvancement: View {
    let avancement: Avancement

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 10) {
                barre("Tâche", avancement.tache)
                if let g = avancement.global { barre("Global", g) }
            }
            if !avancement.libelle.isEmpty {
                Text(avancement.libelle).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
            }
        }
    }

    private func barre(_ nom: String, _ valeur: Int) -> some View {
        HStack(spacing: 4) {
            Text("\(nom) \(valeur) %").font(.caption2.monospacedDigit()).foregroundStyle(.secondary).fixedSize()
            ProgressView(value: Double(valeur), total: 100)
                .progressViewStyle(.linear)
                .controlSize(.mini)
                .frame(maxWidth: 70)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(nom) : \(valeur) %")
    }
}
