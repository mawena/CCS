import SwiftUI

/// Onglets de l'appli, comme l'appli Android.
enum Onglet: String, CaseIterable, Hashable {
    case accueil, sessions, reseau, fichiers, plus

    var titre: String {
        switch self {
        case .accueil: return "Accueil"
        case .sessions: return "Sessions"
        case .reseau: return "Réseau"
        case .fichiers: return "Fichiers"
        case .plus: return "Plus"
        }
    }

    var icone: String {
        switch self {
        case .accueil: return "house"
        case .sessions: return "bubble.left.and.bubble.right"
        case .reseau: return "point.3.connected.trianglepath.dotted"
        case .fichiers: return "folder"
        case .plus: return "ellipsis"
        }
    }
}

/// Ce qu'ouvre l'écran Chat : une conversation de l'historique, ou un chat ouvert dans le pont.
struct DestChat: Hashable {
    var cwd: String
    var sessionId: String?
    var chemin: String?
    var titre: String?
    var chatId: String?
    /// Texte à envoyer une fois le chat ouvert (nouveau chat pour une tâche de la feuille de route).
    var aEnvoyer: String?
    /// Identifie cet envoi prévu (il ne part qu'une fois).
    var jeton: String?

    init(cwd: String, sessionId: String? = nil, chemin: String? = nil, titre: String? = nil, chatId: String? = nil,
         aEnvoyer: String? = nil, jeton: String? = nil) {
        self.cwd = cwd
        self.sessionId = sessionId
        self.chemin = chemin
        self.titre = titre
        self.chatId = chatId
        self.aEnvoyer = aEnvoyer
        self.jeton = jeton
    }

    /// Clé stable du chat (brouillon, citation) : dossier et session, ou chat du pont.
    var cle: String { return cwd + "|" + (sessionId ?? chatId ?? "") }
}

/// Écrans poussés dans la pile d'un onglet.
enum Destination: Hashable {
    case analyse
    case comptes
    case projet(String)
    case chat(DestChat)
    case fichier(chemin: String, ligne: Int?)
    case fichiersProjet(String)
    case gitProjet(String)
    case commit(cwd: String, id: String)
    case reglages
    case terminaux
    case terminal(String)
    case jarvis
    case recherche
    case journal
    case coffre
}

/// Écran principal : bandeau de connexion, onglets, une pile de navigation par onglet.
@MainActor
struct EcranPrincipal: View {
    @Environment(ModeleAppli.self) private var modele
    @State private var onglet: Onglet = .accueil
    @State private var piles: [Onglet: [Destination]] = [:]

    var body: some View {
        VStack(spacing: 0) {
            BandeauConnexion()
            BandeauCompte()
            BandeauMachine()
            BandeauRoot()
            TabView(selection: $onglet) {
                ForEach(Onglet.allCases, id: \.self) { o in
                    NavigationStack(path: pile(o)) {
                        racine(o)
                            .navigationDestination(for: Destination.self) { d in destination(d) }
                    }
                    .environment(\.naviguer, Naviguer { d in ajouter(d, dans: o) })
                    // l'onglet Fichiers (et les fichiers qu'il ouvre) lit l'appareil choisi
                    .environment(\.appareilFichiers, o == .fichiers ? modele.fichiers.appareil : nil)
                    .tabItem { Label(o.titre, systemImage: o.icone) }
                    .tag(o)
                }
            }
            // écrans recréés (état, dossier courant…) quand la machine pilotée ou le compte regardé change
            .id(modele.client.cible)
        }
        .sheet(item: Binding<Partage?>(get: { modele.partage }, set: { modele.partage = $0 })) { p in
            FeuillePartage(partage: p) { dest in
                modele.partage = nil
                modele.aOuvrir = dest
            }
        }
        .sheet(isPresented: Binding<Bool>(get: { modele.choixMachine }, set: { modele.choixMachine = $0 })) {
            FeuilleMachines()
        }
        .sheet(isPresented: Binding<Bool>(get: { modele.choixCompte }, set: { modele.choixCompte = $0 })) {
            FeuilleComptes()
        }
        // Autre machine pilotée : les écrans ouverts (chat, projet…) étaient ceux de l'ancienne ;
        // retour aux Sessions, piles remises à zéro. Les données se rechargent à la connexion.
        .onChange(of: modele.client.cible) { _, _ in
            piles = [:]
            onglet = .sessions
        }
        // connexion de l'appareil des Fichiers : fermée en quittant l'onglet, rouverte en y revenant
        .onChange(of: onglet) { avant, apres in
            if apres == .fichiers { modele.fichiers.ouvrir() } else if avant == .fichiers { modele.fichiers.fermer() }
        }
        .task(id: modele.client.etat.estConnecte) {
            guard modele.client.etat.estConnecte else { return }
            // connexion et reconnexion : demande root en attente, mot de passe gardé
            await modele.root.lireEtat()
            // demande d'ouverture du coffre en attente
            await modele.coffre.lireEtat()
            await modele.rafraichirMachines()
            await modele.lireComptes()
        }
        // raccourci « Parler à Jarvis », ccs://jarvis : Plus → Jarvis
        .onChange(of: DemandeJarvis.partage.compteur, initial: true) { _, _ in
            guard DemandeJarvis.partage.prendreOuverture() else { return }
            onglet = .plus
            if piles[.plus]?.last != .jarvis { piles[.plus] = [.jarvis] }
        }
        // toucher du widget d'avancement (ccs://sessions) : onglet Sessions (chat ouvert gardé)
        .onChange(of: modele.ouvrirSessions, initial: true) { _, ouvrir in
            guard ouvrir else { return }
            modele.ouvrirSessions = false
            onglet = .sessions
        }
        // ccs://coffre : Plus → Coffre
        .onChange(of: modele.ouvrirCoffre, initial: true) { _, ouvrir in
            guard ouvrir else { return }
            modele.ouvrirCoffre = false
            onglet = .plus
            if piles[.plus]?.last != .coffre { piles[.plus] = [.coffre] }
        }
        // notification du son partagé : onglet Réseau, sous-onglet Son, sélecteur de diffusion
        .onChange(of: modele.ouvrirSon, initial: true) { _, ouvrir in
            guard ouvrir else { return }
            modele.ouvrirSon = false
            modele.sousOngletReseau = .son
            onglet = .reseau
            piles[.reseau] = []
        }
        // fichier d'une machine (recherche) : onglet Fichiers, sur cet appareil
        .onChange(of: modele.fichierAOuvrir) { _, f in
            guard let f = f else { return }
            modele.fichierAOuvrir = nil
            modele.fichiers.choisir(f.appareil)
            onglet = .fichiers
            piles[.fichiers] = [.fichier(chemin: f.chemin, ligne: f.ligne)]
        }
        .onChange(of: modele.aOuvrir) { _, d in
            guard let d = d else { return }
            modele.aOuvrir = nil
            onglet = .sessions
            piles[.sessions] = [.chat(d)]
        }
        .onChange(of: modele.projetAOuvrir) { _, cwd in
            guard let cwd = cwd else { return }
            modele.projetAOuvrir = nil
            onglet = .sessions
            piles[.sessions] = [.projet(cwd)]
        }
    }

    private func pile(_ o: Onglet) -> Binding<[Destination]> {
        return Binding<[Destination]>(
            get: { piles[o] ?? [] },
            set: { piles[o] = $0 }
        )
    }

    private func ajouter(_ d: Destination, dans o: Onglet) {
        var p = piles[o] ?? []
        p.append(d)
        piles[o] = p
    }

    @ViewBuilder
    private func racine(_ o: Onglet) -> some View {
        switch o {
        case .accueil: EcranAccueil { onglet = $0 }
        case .sessions: EcranSessions()
        case .reseau: EcranReseauOnglets()
        case .fichiers: EcranFichiersOnglet()
        case .plus: EcranPlus()
        }
    }

    @ViewBuilder
    private func destination(_ d: Destination) -> some View {
        switch d {
        case .analyse: EcranAnalyse()
        case .comptes: EcranComptes()
        case .projet(let cwd): EcranProjet(cwd: cwd)
        case .chat(let dest): EcranChat(dest: dest)
        case .fichier(let chemin, let ligne): EcranFichier(chemin: chemin, ligne: ligne)
        case .fichiersProjet(let cwd): EcranFichiersProjet(cwd: cwd)
        case .gitProjet(let cwd): EcranGitProjet(cwd: cwd)
        case .commit(let cwd, let id): EcranCommit(cwd: cwd, id: id)
        case .reglages: EcranReglages()
        case .terminaux: EcranTerminaux()
        case .terminal(let id): EcranTerminal(id: id)
        case .jarvis: EcranJarvis()
        case .recherche: EcranRecherche()
        case .journal: EcranJournal()
        case .coffre: EcranCoffre()
        }
    }
}

/// Bandeau discret tant que le WebSocket n'est pas ouvert.
@MainActor
struct BandeauConnexion: View {
    @Environment(ModeleAppli.self) private var modele

    var body: some View {
        let etat = modele.client.etat
        switch etat {
        case .connecte, .arrete, .refuse:
            EmptyView()
        case .connexion:
            ligne(texte: modele.client.machine.isEmpty ? "Connexion au serveur…" : "Connexion à \(modele.client.nomMachine)…",
                  attente: true, reessai: false)
        case .horsLigne(let raison, let attente):
            ligne(texte: "\(raison) Nouvel essai dans \(max(1, Int(attente))) s.", attente: false, reessai: true)
        }
    }

    private func ligne(texte: String, attente: Bool, reessai: Bool) -> some View {
        HStack(spacing: 12) {
            if attente { ProgressView().controlSize(.small) }
            Text(texte).font(.subheadline).frame(maxWidth: .infinity, alignment: .leading)
            if reessai {
                Button("Réessayer") { modele.client.reessayer() }.font(.subheadline)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 6)
        .background(Color.accentCcs.opacity(0.15))
    }
}

/// Écran d'un onglet pas encore porté.
@MainActor
struct EcranProvisoire: View {
    let titre: String
    let texte: String

    var body: some View {
        ContentUnavailableView(titre, systemImage: "hammer", description: Text("À venir. \(texte)"))
            .navigationTitle(titre)
    }
}

/// Onglet « Plus » : réglages, terminaux, analyse, thème, compte connecté, version web, déconnexion.
@MainActor
struct EcranPlus: View {
    @Environment(ModeleAppli.self) private var modele
    @State private var confirmer = false

    var body: some View {
        List {
            Section("Apparence") {
                Picker("Thème", selection: Binding<Theme>(get: { modele.theme }, set: { modele.changerTheme($0) })) {
                    ForEach(Theme.allCases, id: \.self) { t in Text(t.libelle).tag(t) }
                }
            }
            if modele.choixMachinePossible {
                Section {
                    Button {
                        modele.choixMachine = true
                    } label: {
                        HStack {
                            Label("Machine pilotée", systemImage: modele.client.machine.isEmpty ? "cloud" : "desktopcomputer")
                            Spacer()
                            Text(modele.client.nomMachine).foregroundStyle(.secondary)
                        }
                    }
                } footer: {
                    Text("Piloter le PC (sessions, fichiers, terminal…) depuis l'iPhone, par le relais Ricochet.")
                }
            }
            if !modele.comptes.isEmpty {
                Section {
                    Button {
                        modele.choixCompte = true
                    } label: {
                        HStack {
                            Label("Voir en tant que", systemImage: "person.2")
                            Spacer()
                            Text(modele.client.compte.isEmpty ? "Mon compte" : modele.client.compte).foregroundStyle(.secondary)
                        }
                    }
                } footer: {
                    Text("Administrateurs : projets, sessions et machines d'un autre compte du serveur.")
                }
            }
            Section {
                NavigationLink(value: Destination.jarvis) {
                    Label("Parler à Jarvis", systemImage: "waveform")
                }
            } footer: {
                Text("Assistant vocal : voix, sessions, médias et comptes. Aussi dans Raccourcis : « Parler à Jarvis ».")
            }
            Section {
                NavigationLink(value: Destination.recherche) {
                    Label("Recherche", systemImage: "magnifyingglass")
                }
                NavigationLink(value: Destination.journal) {
                    Label("Journal", systemImage: "clock.arrow.circlepath")
                }
            } footer: {
                Text("Sur toutes les machines. Recherche : conversations, fichiers et tâches. Journal : bascules, synchronisations, commandes root, coffre et tâches déléguées.")
            }
            Section {
                NavigationLink(value: Destination.reglages) {
                    Label("Réglages", systemImage: "gearshape")
                }
                NavigationLink(value: Destination.terminaux) {
                    Label("Terminaux", systemImage: "terminal")
                }
                NavigationLink(value: Destination.coffre) {
                    Label("Coffre", systemImage: "lock.shield")
                }
                NavigationLink(value: Destination.analyse) {
                    Label("Analyse", systemImage: "chart.bar")
                }
                if let u = URL(string: modele.adresse + "/") {
                    Link(destination: u) {
                        Label("Ouvrir la version web", systemImage: "safari")
                    }
                }
            } footer: {
                Text("Réglages : notifications, serveur, téléphone (ntfy), appareils. Terminaux : un shell sur la machine pilotée. Coffre : mots de passe et jetons gardés chiffrés. Analyse : usage par projet, modèle, compte et heure.")
            }
            Section("Connexion") {
                LabeledContent("Serveur", value: modele.adresse.replacingOccurrences(of: "https://", with: ""))
                LabeledContent("Compte", value: (modele.identifiants?.utilisateur ?? "") + (modele.identifiants?.portier == true ? " (Portier)" : ""))
                Button("Se déconnecter", role: .destructive) { confirmer = true }
            }
        }
        .navigationTitle("Plus")
        .confirmationDialog("Se déconnecter ?", isPresented: $confirmer, titleVisibility: .visible) {
            Button("Se déconnecter", role: .destructive) { modele.deconnecter() }
        } message: {
            Text("Le jeton d'appareil est oublié sur ce téléphone ; révoque-le depuis la version web si besoin.")
        }
    }
}
