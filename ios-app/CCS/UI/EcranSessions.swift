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
    @Environment(\.scenePhase) private var phase

    @State private var recherche = ""
    @State private var liste: ListeProjets? = nil
    @State private var chats: [ChatOuvert] = []
    @State private var etats: [String: String] = [:]          // chat_id → état poussé en direct
    @State private var erreur: String? = nil
    @State private var projetsEnPlus = 0
    @State private var convsEnPlus = 0
    @State private var jeton = UUID()                         // suivi des autres machines par cet écran
    @State private var visible = false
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
    private var autres: [VueMachine] { return modele.parc.vues }
    private var suivies: [MachineSuivie] { return ParcSessions.machines(connues: modele.machines, pilotee: client.cible) }
    /// Plusieurs machines : un aperçu de chacune ; une seule : la liste longue.
    private var limiteProjets: Int { return (autres.isEmpty ? pasProjets : apercuMachine) + projetsEnPlus }
    private var limiteConvs: Int { return (autres.isEmpty ? pasConversations : apercuMachine) + convsEnPlus }

    private func suivreParc() {
        if visible && phase != .background { modele.parc.suivre(suivies, pour: jeton) } else { modele.parc.fermer(jeton) }
    }

    private var aImportants: Bool {
        if importants { return true }
        func dans(_ l: ListeProjets?, _ c: [ChatOuvert]) -> Bool {
            return c.contains { $0.important == true }
                || (l?.projets ?? []).contains { $0.important == true }
                || (l?.conversations ?? []).contains { $0.important == true }
        }
        return dans(liste, chats) || autres.contains { dans($0.liste, $0.chats) }
    }

    /// Compte regardé (administrateurs), filtre des importants, puis la machine pilotée s'il y en a d'autres.
    @ViewBuilder
    private var sectionTete: some View {
        if !modele.comptes.isEmpty || aImportants {
            Section {
                if !modele.comptes.isEmpty {
                    Button {
                        modele.choixCompte = true
                    } label: {
                        HStack {
                            Label("Compte", systemImage: "person.2")
                            Spacer()
                            Text(client.compte.isEmpty ? (modele.identifiants?.utilisateur ?? "Mon compte") : client.compte)
                                .foregroundStyle(.secondary)
                            Image(systemName: "chevron.up.chevron.down").font(.footnote).foregroundStyle(.secondary)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint("Voir les sessions d'un autre compte")
                }
                if aImportants {
                    Toggle(isOn: $importants) { Label("Importants seulement", systemImage: "star") }
                }
            }
        }
        if !autres.isEmpty {
            Section {
                EnteteMachine(nom: client.nomMachine, resume: resumePilotee, serveur: client.machine.isEmpty)
            }
        }
    }

    private var resumePilotee: String {
        let v = VueMachine(machine: MachineSuivie(cible: client.cible, nom: client.nomMachine),
                           connectee: client.etat.estConnecte, chats: chats, liste: liste, erreur: erreur)
        return "machine pilotée · " + resumeMachine(v)
    }

    var body: some View {
        List {
            sectionTete
            if !chats.isEmpty {
                Section("En cours") {
                    ForEach(chats.filter { !importants || $0.important == true }) { ch in ligneChat(ch) }
                }
            }
            contenu
            ForEach(autres) { v in SectionMachine(v: v, importants: importants) }
        }
        .listStyle(.insetGrouped)
        .navigationTitle("Sessions")
        .searchable(text: $recherche, prompt: "Rechercher une conversation")
        .refreshable {
            modele.parc.relire()
            await modele.rafraichirMachines()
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
            await chargerChats()
            await charger()
        }
        .task(id: recherche) {
            if liste == nil { return }
            try? await Task.sleep(nanoseconds: 300_000_000)
            if Task.isCancelled { return }
            projetsEnPlus = 0
            convsEnPlus = 0
            modele.parc.chercher(recherche)
            await charger()
        }
        // autres machines : une connexion chacune, le temps que cet écran est devant
        .onAppear { visible = true; suivreParc() }
        .onDisappear { visible = false; modele.parc.fermer(jeton) }
        .onChange(of: suivies) { _, _ in suivreParc() }
        .onChange(of: phase) { _, _ in suivreParc() }
        .task {
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 60_000_000_000)
                if Task.isCancelled { return }
                if client.etat.estConnecte && phase == .active { await modele.rafraichirMachines() }
            }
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
            EtiquetteChat(ch: ch, etat: etats[ch.chatId] ?? ch.state)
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

    private func sectionProjets(_ l: ListeProjets) -> some View {
        let projets = l.projets.filter { !importants || $0.important == true }
        return Section {
            if projets.isEmpty {
                Text("Aucun projet ne correspond.").foregroundStyle(.secondary)
            }
            ForEach(projets.prefix(limiteProjets)) { p in
                LigneProjet(p: p, surNouveauChat: {
                    nouvelleDans = p.cwd ?? ""
                    nouvelle = true
                }, surRetirer: { aRetirer = p }, surRenommer: { renommer(p) }, surMarquer: { cle, v in
                    marquer("projects.mark", ["cwd": .de(p.cwd), cle: .de(v)])
                })
            }
            if projets.count > limiteProjets {
                Button("Voir plus de projets (\(projets.count - limiteProjets))") { projetsEnPlus += pasProjets }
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
            ForEach(convs.prefix(limiteConvs)) { c in
                LigneConversation(c: c, ouverte: ouvertes.contains(c.sessionId), montrerProjet: true, actions: actions)
                    .swipeActions(edge: .trailing) {
                        Button("Supprimer") { actions.supprimer = c }.tint(.red)
                    }
            }
            if convs.count > limiteConvs {
                Button("Voir plus de conversations (\(convs.count - limiteConvs))") { convsEnPlus += pasConversations }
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
            chats = r.chats.epinglesDabord
            etats = [:]
            if client.compte.isEmpty { PartageWidget.publier(r.chats) }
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
                EtiquetteProjet(p: p)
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
