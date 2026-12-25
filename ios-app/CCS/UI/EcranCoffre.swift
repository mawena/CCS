import SwiftUI
import UIKit
import UniformTypeIdentifiers

/**
 * Coffre-fort de secrets, écran natif (phase 89) : même rôle que `ccs_app/web/coffre.js`.
 * État (créer, ouvrir, fermer), entrées (jamais leur valeur, sauf « Voir » à la demande),
 * journal, changement du mot de passe maître, et feuille au premier plan quand une commande
 * (`ccs root`, `ccs coffre lancer`…) demande l'ouverture ou la valeur d'une entrée absente.
 *
 * Aucun secret n'est gardé : le mot de passe maître et les valeurs vivent dans l'état des vues
 * le temps de la frappe, les champs sont vidés AVANT l'envoi, rien dans les journaux, ni
 * Coffre (trousseau), ni Preferences, ni @AppStorage/@SceneStorage.
 */
@MainActor
@Observable
final class GardienCoffre {
    private(set) var suivi = SuiviCoffreFort()
    /// Entrées du coffre ouvert (nil : pas encore lues ou coffre fermé).
    private(set) var entrees: [EntreeCoffre]? = nil
    private(set) var journal: [LigneJournalCoffre] = []
    private(set) var journalLu = false
    /// Erreur de `coffre.status` (rien d'autre à montrer tant qu'il n'a pas répondu).
    private(set) var erreurEtat: String? = nil
    /// Erreur de lecture des entrées ou du journal.
    private(set) var erreurListes: String? = nil
    private(set) var chargement = false
    /// Envoi du mot de passe maître pour la demande en cours (Scrypt : quelques secondes).
    private(set) var envoi = false
    /// Erreur de la feuille de demande (mot de passe incorrect…), pour la demande `idErreur`.
    private(set) var erreurEnvoi: String? = nil
    @ObservationIgnored private var idErreur: String? = nil
    /// L'écran Coffre est affiché : les entrées et le journal suivent les événements.
    @ObservationIgnored private var visible = false
    /// Change à chaque `vider` et à chaque lecture : les réponses périmées sont ignorées.
    @ObservationIgnored private var generation = 0

    private let client: CcsClient
    private let dire: (String) -> Void
    @ObservationIgnored private var minuteur: Task<Void, Never>? = nil

    init(client: CcsClient, dire: @escaping (String) -> Void) {
        self.client = client
        self.dire = dire
        for nom in SuiviCoffreFort.noms {
            client.ecouter(nom, pour: self) { [weak self] d in self?.recu(nom, d) }
        }
        client.ecouterReconnexions(pour: self) { [weak self] in
            guard let s = self else { return }
            Task { @MainActor in await s.rafraichir() }
        }
    }

    private static var maintenant: Double { return Date().timeIntervalSince1970 }

    /// Erreur à montrer dans la feuille de demande.
    var erreurDemande: String? {
        guard let d = suivi.demande, idErreur == d.id else { return nil }
        return erreurEnvoi
    }

    private func recu(_ nom: String, _ d: JSON) {
        guard let ev = EvCoffre.lire(nom, d, maintenant: GardienCoffre.maintenant) else { return }
        if let m = suivi.recevoir(ev, maintenant: GardienCoffre.maintenant) { dire(m) }
        switch ev {
        case .ferme:
            effacerListes()
        case .ouvert, .ouvertPermanent, .change, .utilise:
            if visible { Task { await self.rafraichir() } }
        case .demande, .reglee:
            break
        }
        armer()
    }

    // MARK: lecture

    /// `coffre.status` : créé, ouvert, demande en attente (démarrage, reconnexion, premier plan).
    func lireEtat() async {
        guard client.etat.estConnecte else { return }
        let g = generation
        do {
            let e = try await client.appeler("coffre.status", delai: 15, en: EtatCoffreFort.self)
            guard g == generation else { return }
            erreurEtat = nil
            suivi.etat(e, maintenant: GardienCoffre.maintenant, envoiEnCours: envoi)
            if !e.ouvert { effacerListes() }
        } catch {
            guard g == generation else { return }
            erreurEtat = GardienCoffre.message(error)
        }
        armer()
    }

    /// État, puis entrées et journal si le coffre est ouvert et l'écran affiché.
    func rafraichir() async {
        await lireEtat()
        guard visible, suivi.ouvert else { return }
        await lireListes()
    }

    private func lireListes() async {
        guard client.etat.estConnecte else { return }
        generation += 1
        let g = generation
        chargement = true
        defer { if g == generation { chargement = false } }
        do {
            let l = try await client.appeler("coffre.lister", delai: 15)
            guard g == generation else { return }
            guard let es = EntreeCoffre.lireListe(l) else {
                suivi.fermer()
                effacerListes()
                return
            }
            entrees = es
            let j = try await client.appeler("coffre.journal", ["limite": .de(100)], delai: 15)
            guard g == generation else { return }
            journal = LigneJournalCoffre.lireJournal(j)
            journalLu = true
            erreurListes = nil
        } catch let e as RpcErreur where e.code == "ferme" {
            guard g == generation else { return }
            suivi.fermer()
            effacerListes()
        } catch {
            guard g == generation else { return }
            erreurListes = GardienCoffre.message(error)
        }
    }

    /// L'écran Coffre s'ouvre ou se ferme.
    func montrer(_ oui: Bool) {
        visible = oui
    }

    // MARK: actions (rendent le message d'erreur à montrer, nil si tout va bien)

    /// Crée le coffre (il est ouvert aussitôt). Le maître a déjà été vidé du champ.
    func creer(maitre: String, confirmation: String) async -> String? {
        if let code = CoffreFort.verifierMaitre(maitre, confirmation: confirmation) {
            return CoffreFort.texteErreur(code: code)
        }
        do {
            let r = try await appelSecret("coffre.creer", ["maitre": .chaine(maitre)], delai: 60)
            if r.bool("ok") == false { return CoffreFort.texteErreur(code: r.texte("error")) }
            dire("Coffre créé et ouvert.")
            await rafraichir()
            return nil
        } catch {
            return GardienCoffre.message(error)
        }
    }

    /// Ouvre le coffre depuis l'écran.
    func ouvrir(maitre: String) async -> String? {
        guard !maitre.isEmpty else { return "Saisis le mot de passe maître." }
        do {
            let r = try await appelSecret("coffre.ouvrir", ["maitre": .chaine(maitre)], delai: 60)
            if r.bool("ok") == false { return CoffreFort.texteErreur(code: r.texte("error")) }
            dire("Coffre ouvert.")
            await rafraichir()
            return nil
        } catch {
            return GardienCoffre.message(error)
        }
    }

    /// Ouvre le coffre pour la demande en cours (feuille au premier plan).
    func ouvrirDemande(maitre: String) async {
        guard let d = suivi.demande, d.nom == nil, !maitre.isEmpty else { return }
        await repondre(d, "coffre.ouvrir", ["maitre": .chaine(maitre), "id": .chaine(d.id)], reussi: "Coffre ouvert.")
    }

    /// Donne la valeur d'une entrée absente. Le champ a déjà été vidé.
    func fournir(valeur: String, identifiant: String) async {
        guard let d = suivi.demande, d.nom != nil, !valeur.isEmpty else { return }
        var p: [String: JSON] = ["id": .chaine(d.id), "valeur": .chaine(valeur)]
        let i = identifiant.trimmingCharacters(in: .whitespacesAndNewlines)
        if !i.isEmpty { p["identifiant"] = .chaine(i) }
        await repondre(d, "coffre.fournir", p, reussi: "Rangé dans le coffre.")
    }

    private func repondre(_ d: DemandeCoffre, _ methode: String, _ p: [String: JSON], reussi: String) async {
        guard !envoi else { return }
        envoi = true
        erreurEnvoi = nil
        defer { envoi = false }
        do {
            let r = try await appelSecret(methode, p, delai: 60)
            if r.bool("ok") {
                suivi.retirer(d.id)
                dire(reussi)
                await rafraichir()
            } else if r.texte("error") == "introuvable" {
                suivi.retirer(d.id)
                dire(CoffreFort.texteErreur(code: "introuvable"))
            } else {
                noterErreur(d.id, CoffreFort.texteErreur(code: r.texte("error")))
            }
        } catch let e as RpcErreur where e.code == "introuvable" {
            suivi.retirer(d.id)
            dire(CoffreFort.texteErreur(code: "introuvable"))
        } catch {
            noterErreur(d.id, GardienCoffre.message(error))
        }
        armer()
    }

    /// Active ou retire le mode permanent (coffre ouvert).
    func permanent(_ actif: Bool) async {
        do {
            let r = try await client.appeler("coffre.permanent", ["actif": .booleen(actif)], delai: 30)
            if r.bool("ok", true) == false {
                dire(CoffreFort.texteErreur(code: r.texte("error")))
            } else {
                dire(actif ? "Coffre gardé ouvert en permanence." : "Mode permanent retiré.")
            }
        } catch {
            dire(GardienCoffre.message(error))
        }
        await rafraichir()
    }

    /// « Refuser » : la feuille se ferme tout de suite, le pont répond non à la commande.
    func refuser() async {
        guard let d = suivi.demande else { return }
        suivi.retirer(d.id)
        armer()
        _ = try? await client.appeler("coffre.refuser", ["id": .chaine(d.id)], delai: 15)
    }

    /// « Fermer » : le coffre est refermé tout de suite (le pont efface la clé).
    func fermer() async {
        do {
            _ = try await client.appeler("coffre.fermer", delai: 15)
            suivi.fermer()
            effacerListes()
            dire("Coffre fermé.")
        } catch {
            dire(GardienCoffre.message(error))
        }
        armer()
    }

    /// Ajoute (ou remplace) une entrée. La valeur a déjà été vidée du champ.
    func ajouter(nom: String, type: String, identifiant: String, valeur: String, note: String) async -> String? {
        let n = nom.trimmingCharacters(in: .whitespacesAndNewlines)
        guard CoffreFort.nomValide(n) else { return CoffreFort.texteErreur(code: "nom") }
        guard !valeur.isEmpty else { return "Saisis la valeur." }
        var p: [String: JSON] = ["nom": .chaine(n), "type": .chaine(type), "valeur": .chaine(valeur)]
        let i = identifiant.trimmingCharacters(in: .whitespacesAndNewlines)
        if !i.isEmpty { p["identifiant"] = .chaine(i) }
        let o = note.trimmingCharacters(in: .whitespacesAndNewlines)
        if !o.isEmpty { p["note"] = .chaine(o) }
        do {
            let r = try await appelSecret("coffre.ajouter", p, delai: 20)
            if r.bool("ok") == false { return CoffreFort.texteErreur(code: r.texte("error")) }
            dire("Entrée ajoutée.")
            await rafraichir()
            return nil
        } catch {
            return GardienCoffre.message(error)
        }
    }

    func supprimer(_ nom: String) async {
        do {
            let r = try await client.appeler("coffre.supprimer", ["nom": .chaine(nom)], delai: 15)
            if r.bool("ok") == false {
                dire(CoffreFort.texteErreur(code: r.texte("error")))
            } else {
                dire("Entrée supprimée.")
            }
        } catch {
            dire(GardienCoffre.message(error))
        }
        await rafraichir()
    }

    /// Valeur d'une entrée (« Voir », « Copier ») ; nil en cas d'erreur (l'avis la dit).
    /// L'appelant la garde dans l'état de sa vue seulement.
    func reveler(_ nom: String) async -> String? {
        do {
            let r = try await appelSecret("coffre.reveler", ["nom": .chaine(nom)], delai: 15)
            guard let v = r["valeur"]?.chaine else {
                dire(CoffreFort.texteErreur(code: r.texte("error")))
                return nil
            }
            return v
        } catch {
            dire(GardienCoffre.message(error))
            return nil
        }
    }

    /// Change le mot de passe maître. Les champs ont déjà été vidés.
    func changer(ancien: String, nouveau: String, confirmation: String) async -> String? {
        guard !ancien.isEmpty else { return "Saisis le mot de passe maître." }
        if let code = CoffreFort.verifierMaitre(nouveau, confirmation: confirmation) {
            return CoffreFort.texteErreur(code: code)
        }
        do {
            let r = try await appelSecret("coffre.changer", ["ancien": .chaine(ancien), "nouveau": .chaine(nouveau)], delai: 90)
            if r.bool("ok") == false { return CoffreFort.texteErreur(code: r.texte("error")) }
            dire("Mot de passe maître changé.")
            return nil
        } catch {
            return GardienCoffre.message(error)
        }
    }

    /// Autre machine pilotée, déconnexion : rien de l'ancienne n'est gardé.
    func vider() {
        generation += 1
        suivi.vider()
        effacerListes()
        erreurEtat = nil
        erreurEnvoi = nil
        idErreur = nil
        chargement = false
        minuteur?.cancel()
        minuteur = nil
    }

    // MARK: interne

    /// Les secrets ne partent que sur une connexion ouverte : `appeler` les mettrait sinon en file.
    private func appelSecret(_ methode: String, _ p: [String: JSON], delai: Double) async throws -> JSON {
        guard client.etat.estConnecte else { throw RpcErreur("hors_ligne", "") }
        return try await client.appeler(methode, p, delai: delai)
    }

    private static func message(_ e: Error) -> String {
        if let r = e as? RpcErreur { return CoffreFort.texteErreur(code: r.code, message: r.message) }
        return texteErreur(e)
    }

    private func effacerListes() {
        entrees = nil
        journal = []
        journalLu = false
        erreurListes = nil
    }

    private func noterErreur(_ id: String, _ m: String) {
        idErreur = id
        erreurEnvoi = m
    }

    /// Réveil à la prochaine échéance (demande expirée : la feuille se ferme ; coffre refermé).
    private func armer() {
        minuteur?.cancel()
        guard let fin = suivi.prochaineEcheance else { minuteur = nil; return }
        let attente = max(0.2, fin - GardienCoffre.maintenant)
        minuteur = Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(min(attente, 4000) * 1_000_000_000))
            if Task.isCancelled { return }
            guard let s = self else { return }
            let etaitOuvert = s.suivi.ouvert
            s.suivi.expirer(maintenant: GardienCoffre.maintenant)
            if etaitOuvert, !s.suivi.ouvert { s.effacerListes() }
            s.armer()
        }
    }
}

// MARK: couleurs d'état (charte Graphite : la couleur est réservée aux états)

private enum TeinteCoffre {
    static let reussite = dynamique(clair: 0x2F7D4F, sombre: 0x4CAF7A)
    static let avertissement = dynamique(clair: 0xB26B00, sombre: 0xD9A03F)
    static let erreur = dynamique(clair: 0xC0392B, sombre: 0xE5685C)

    private static func dynamique(clair: UInt32, sombre: UInt32) -> Color {
        return Color(UIColor { (t: UITraitCollection) -> UIColor in
            let v = t.userInterfaceStyle == .dark ? sombre : clair
            return UIColor(red: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255,
                           blue: CGFloat(v & 0xFF) / 255, alpha: 1)
        })
    }
}

/// Copie d'un secret : effacée du presse-papiers au bout d'une minute, jamais envoyée aux autres appareils.
@MainActor
private func copierSecret(_ v: String) {
    UIPasteboard.general.setItems([[UTType.plainText.identifier: v]],
                                  options: [.expirationDate: Date().addingTimeInterval(CoffreFort.dureeCopie),
                                            .localOnly: true])
}

/// Valeur montrée par « Voir » : état de la vue seulement, effacée au masquage.
private struct ValeurRevelee: Equatable {
    let id = UUID()
    let nom: String
    let valeur: String
}

// MARK: écran

@MainActor
struct EcranCoffre: View {
    private enum Vue: Hashable { case entrees, journal }

    @Environment(ModeleAppli.self) private var modele
    @Environment(\.scenePhase) private var phase
    @State private var vue: Vue = .entrees
    @State private var revelee: ValeurRevelee? = nil
    @State private var aSupprimer: EntreeCoffre? = nil
    @State private var ajout = false
    @State private var changement = false
    /// Mot de passe maître (création, ouverture) : mémoire de la vue seulement, vidé avant l'envoi.
    @State private var maitre = ""
    @State private var confirmation = ""
    @State private var erreurForm: String? = nil
    @State private var occupe = false
    @FocusState private var focus: Bool

    var body: some View {
        let g = modele.coffre
        List {
            if g.suivi.initialise == nil {
                if let e = g.erreurEtat {
                    Section {
                        Text(e).foregroundStyle(TeinteCoffre.erreur)
                        Button("Réessayer") { Task { await g.rafraichir() } }
                    }
                } else {
                    Section { HStack { Spacer(); ProgressView(); Spacer() } }
                }
            } else if g.suivi.initialise == false {
                sectionCreation
            } else if !g.suivi.ouvert {
                sectionOuverture
            } else {
                sectionOuvert
                Section {
                    Picker("Vue", selection: $vue) {
                        Text("Entrées").tag(Vue.entrees)
                        Text("Journal").tag(Vue.journal)
                    }
                    .pickerStyle(.segmented)
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets())
                }
                if let e = g.erreurListes {
                    Section {
                        Text(e).foregroundStyle(TeinteCoffre.erreur)
                        Button("Réessayer") { Task { await g.rafraichir() } }
                    }
                }
                if vue == .entrees { sectionEntrees } else { sectionJournal }
            }
        }
        .navigationTitle("Coffre")
        .toolbar {
            if g.suivi.ouvert {
                ToolbarItem(placement: .primaryAction) {
                    Menu {
                        Button { ajout = true } label: { Label("Ajouter une entrée", systemImage: "plus") }
                        Button { changement = true } label: { Label("Changer le mot de passe maître", systemImage: "key") }
                        Button { Task { await g.fermer() } } label: { Label("Fermer le coffre", systemImage: "lock") }
                    } label: {
                        Image(systemName: "ellipsis.circle")
                    }
                    .accessibilityLabel("Actions du coffre")
                }
            }
        }
        .refreshable { await g.rafraichir() }
        .task {
            g.montrer(true)
            await g.rafraichir()
        }
        .onDisappear {
            g.montrer(false)
            masquer()
            maitre = ""
            confirmation = ""
        }
        .onChange(of: phase) { _, p in
            if p != .active { masquer() }
        }
        .onChange(of: g.suivi.ouvert) { _, o in
            if !o { masquer() }
        }
        .task(id: revelee?.id) {
            guard revelee != nil else { return }
            try? await Task.sleep(nanoseconds: UInt64(CoffreFort.dureeRevelation * 1_000_000_000))
            if !Task.isCancelled { masquer() }
        }
        .sheet(isPresented: $ajout) {
            FeuilleAjoutCoffre(gardien: g).tint(Color.accentCcs)
        }
        .sheet(isPresented: $changement) {
            FeuilleChangerMaitre(gardien: g).tint(Color.accentCcs)
        }
        .confirmationDialog(aSupprimer.map { "Supprimer « \($0.nom) » ?" } ?? "",
                            isPresented: Binding(get: { aSupprimer != nil }, set: { if !$0 { aSupprimer = nil } }),
                            titleVisibility: .visible, presenting: aSupprimer) { e in
            Button("Supprimer", role: .destructive) {
                if revelee?.nom == e.nom { masquer() }
                Task { await g.supprimer(e.nom) }
            }
            Button("Annuler", role: .cancel) {}
        } message: { _ in
            Text("L'entrée sera effacée du coffre.")
        }
    }

    // MARK: sections d'état

    private var sectionCreation: some View {
        Section {
            SecureField("Mot de passe maître", text: $maitre)
                .modifierSecret()
                .textContentType(.newPassword)
                .focused($focus)
            SecureField("Confirmer", text: $confirmation)
                .modifierSecret()
                .textContentType(.newPassword)
                .submitLabel(.done)
                .onSubmit { creer() }
            if let e = erreurForm { Text(e).font(.footnote).foregroundStyle(TeinteCoffre.erreur) }
            Button { creer() } label: { libelleOccupe("Créer le coffre") }
                .disabled(occupe || maitre.isEmpty)
        } header: {
            Text("Créer le coffre")
        } footer: {
            Text("Choisis le mot de passe maître (\(CoffreFort.minMaitre) caractères au moins). Il ne peut pas être retrouvé.")
        }
    }

    private var sectionOuverture: some View {
        Section {
            Label("Coffre fermé", systemImage: "lock.fill")
            SecureField("Mot de passe maître", text: $maitre)
                .modifierSecret()
                .focused($focus)
                .submitLabel(.go)
                .onSubmit { ouvrir() }
            if let e = erreurForm { Text(e).font(.footnote).foregroundStyle(TeinteCoffre.erreur) }
            Button { ouvrir() } label: { libelleOccupe("Ouvrir") }
                .disabled(occupe || maitre.isEmpty)
        } footer: {
            Text("Ouvert pour 1 h, puis refermé tout seul.")
        }
    }


    private var sectionOuvert: some View {
        let g = modele.coffre
        return Section {
            HStack {
                if g.suivi.permanent {
                    Label("Ouvert en permanence", systemImage: "lock.open.fill")
                        .foregroundStyle(TeinteCoffre.reussite)
                } else {
                    TimelineView(.periodic(from: .now, by: 1)) { ctx in
                        let reste = g.suivi.restantOuvert(maintenant: ctx.date.timeIntervalSince1970) ?? 0
                        Label("Ouvert, \(CoffreFort.compteARebours(reste))", systemImage: "lock.open.fill")
                            .foregroundStyle(reste < 300 ? TeinteCoffre.avertissement : TeinteCoffre.reussite)
                            .monospacedDigit()
                    }
                }
                Spacer()
                Button("Fermer") { Task { await g.fermer() } }
                    .buttonStyle(.bordered)
            }
            Button(g.suivi.permanent ? "Retirer le mode permanent" : "Garder ouvert en permanence") {
                let actif = !g.suivi.permanent
                Task { await g.permanent(actif) }
            }
        } footer: {
            Text(g.suivi.permanent
                 ? "Sans ce mode, il faudra de nouveau le mot de passe maître."
                 : "Le coffre s'ouvrira seul au démarrage de la machine et restera ouvert, sans mot de passe à donner.")
        }
    }

    // MARK: entrées

    @ViewBuilder
    private var sectionEntrees: some View {
        let g = modele.coffre
        Section {
            if let es = g.entrees {
                if es.isEmpty {
                    Text("Aucune entrée pour l'instant.").foregroundStyle(.secondary)
                } else {
                    TimelineView(.periodic(from: .now, by: 60)) { ctx in
                        ForEach(es) { e in
                            ligneEntree(e, maintenant: ctx.date.timeIntervalSince1970)
                        }
                    }
                }
            } else if g.erreurListes == nil {
                HStack { Spacer(); ProgressView(); Spacer() }
            }
            Button { ajout = true } label: { Label("Ajouter une entrée", systemImage: "plus") }
        } header: {
            Text("Entrées")
        }
    }

    private func ligneEntree(_ e: EntreeCoffre, maintenant: Double) -> some View {
        let g = modele.coffre
        let visible = revelee?.nom == e.nom ? revelee : nil
        return VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .firstTextBaseline) {
                Text(e.nom).font(.headline).lineLimit(1)
                Spacer()
                Menu {
                    if visible != nil {
                        Button { masquer() } label: { Label("Masquer", systemImage: "eye.slash") }
                    } else {
                        Button {
                            Task {
                                if let v = await g.reveler(e.nom) { revelee = ValeurRevelee(nom: e.nom, valeur: v) }
                            }
                        } label: { Label("Voir", systemImage: "eye") }
                    }
                    Button {
                        Task {
                            if let v = await g.reveler(e.nom) {
                                copierSecret(v)
                                modele.avis.dire("Copié.")
                            }
                        }
                    } label: { Label("Copier", systemImage: "doc.on.doc") }
                    Button(role: .destructive) { aSupprimer = e } label: { Label("Supprimer", systemImage: "trash") }
                } label: {
                    Image(systemName: "ellipsis").frame(width: 32, height: 24)
                }
                .accessibilityLabel("Actions pour \(e.nom)")
            }
            Text(e.meta(maintenant: maintenant)).font(.caption).foregroundStyle(.secondary)
            if !e.note.isEmpty {
                Text(e.note).font(.footnote).foregroundStyle(.secondary)
            }
            if let v = visible {
                Text(v.valeur)
                    .font(.system(.callout, design: .monospaced))
                    .privacySensitive()
                    .padding(6)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.fondCode, in: RoundedRectangle(cornerRadius: 6))
            }
        }
        .swipeActions(edge: .trailing) {
            Button(role: .destructive) { aSupprimer = e } label: { Label("Supprimer", systemImage: "trash") }
        }
    }

    // MARK: journal

    @ViewBuilder
    private var sectionJournal: some View {
        let g = modele.coffre
        Section {
            if !g.journalLu {
                if g.erreurListes == nil { HStack { Spacer(); ProgressView(); Spacer() } }
            } else if g.journal.isEmpty {
                Text("Journal vide.").foregroundStyle(.secondary)
            } else {
                TimelineView(.periodic(from: .now, by: 60)) { ctx in
                    ForEach(g.journal) { l in
                        VStack(alignment: .leading, spacing: 2) {
                            HStack(alignment: .firstTextBaseline) {
                                Text(l.libelle)
                                    .font(.subheadline.weight(.semibold))
                                    .foregroundStyle(l.enErreur ? TeinteCoffre.erreur : Color.primary)
                                Text(l.nom).font(.subheadline).lineLimit(1)
                            }
                            if let c = l.commande {
                                Text(c).font(.system(.caption, design: .monospaced)).lineLimit(2)
                            }
                            Text(l.detail(maintenant: ctx.date.timeIntervalSince1970))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
            }
        } header: {
            Text("Journal")
        }
    }

    // MARK: actions

    private func libelleOccupe(_ t: String) -> some View {
        HStack {
            Text(t)
            if occupe {
                Spacer()
                ProgressView().controlSize(.small)
            }
        }
    }

    private func creer() {
        guard !occupe else { return }
        let a = maitre, b = confirmation
        maitre = ""
        confirmation = ""
        erreurForm = nil
        occupe = true
        Task {
            erreurForm = await modele.coffre.creer(maitre: a, confirmation: b)
            occupe = false
        }
    }

    private func ouvrir() {
        guard !occupe else { return }
        let m = maitre
        maitre = ""
        erreurForm = nil
        occupe = true
        Task {
            erreurForm = await modele.coffre.ouvrir(maitre: m)
            occupe = false
            if erreurForm != nil { focus = true }
        }
    }

    private func masquer() {
        revelee = nil
    }
}

private extension View {
    /// Champ de secret : ni majuscule, ni correction, masqué dans les captures d'aperçu.
    func modifierSecret() -> some View {
        self.textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .privacySensitive()
    }
}

// MARK: ajout d'une entrée

@MainActor
private struct FeuilleAjoutCoffre: View {
    let gardien: GardienCoffre
    @Environment(\.dismiss) private var fermer
    @State private var nom = ""
    @State private var type = "motdepasse"
    @State private var identifiant = ""
    /// Valeur du secret : mémoire de la vue seulement, vidée avant l'envoi.
    @State private var valeur = ""
    @State private var note = ""
    @State private var erreur: String? = nil
    @State private var occupe = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Nom", text: $nom)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Picker("Type", selection: $type) {
                        ForEach(CoffreFort.types, id: \.cle) { t in Text(t.libelle).tag(t.cle) }
                    }
                    TextField("Identifiant (facultatif)", text: $identifiant)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Valeur", text: $valeur)
                        .modifierSecret()
                        .textContentType(.password)
                    TextField("Note (facultative)", text: $note, axis: .vertical)
                } footer: {
                    Text("Nom : lettres, chiffres, @ . _ -, 64 au plus. Une entrée du même nom est remplacée.")
                }
                if let e = erreur {
                    Section { Text(e).foregroundStyle(TeinteCoffre.erreur) }
                }
            }
            .navigationTitle("Ajouter")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Annuler") { valeur = ""; fermer() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if occupe { ProgressView() } else { Button("Ajouter") { ajouter() }.disabled(nom.isEmpty || valeur.isEmpty) }
                }
            }
        }
        .interactiveDismissDisabled(occupe)
        .onDisappear { valeur = "" }
    }

    private func ajouter() {
        guard !occupe else { return }
        let n = nom.trimmingCharacters(in: .whitespacesAndNewlines)
        guard CoffreFort.nomValide(n) else { erreur = CoffreFort.texteErreur(code: "nom"); return }
        let v = valeur
        valeur = ""
        erreur = nil
        occupe = true
        Task {
            let e = await gardien.ajouter(nom: n, type: type, identifiant: identifiant, valeur: v, note: note)
            occupe = false
            if let e { erreur = e } else { fermer() }
        }
    }
}

// MARK: changement du mot de passe maître

@MainActor
private struct FeuilleChangerMaitre: View {
    let gardien: GardienCoffre
    @Environment(\.dismiss) private var fermer
    @State private var ancien = ""
    @State private var nouveau = ""
    @State private var confirmation = ""
    @State private var erreur: String? = nil
    @State private var occupe = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    SecureField("Mot de passe maître actuel", text: $ancien)
                        .modifierSecret()
                        .textContentType(.password)
                }
                Section {
                    SecureField("Nouveau mot de passe maître", text: $nouveau)
                        .modifierSecret()
                        .textContentType(.newPassword)
                    SecureField("Confirmer", text: $confirmation)
                        .modifierSecret()
                        .textContentType(.newPassword)
                } footer: {
                    Text("\(CoffreFort.minMaitre) caractères au moins. Il ne peut pas être retrouvé.")
                }
                if let e = erreur {
                    Section { Text(e).foregroundStyle(TeinteCoffre.erreur) }
                }
            }
            .navigationTitle("Mot de passe maître")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Annuler") { vider(); fermer() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if occupe { ProgressView() } else { Button("Changer") { changer() }.disabled(ancien.isEmpty || nouveau.isEmpty) }
                }
            }
        }
        .interactiveDismissDisabled(occupe)
        .onDisappear { vider() }
    }

    private func vider() {
        ancien = ""
        nouveau = ""
        confirmation = ""
    }

    private func changer() {
        guard !occupe else { return }
        let a = ancien, n = nouveau, c = confirmation
        vider()
        erreur = nil
        occupe = true
        Task {
            let e = await gardien.changer(ancien: a, nouveau: n, confirmation: c)
            occupe = false
            if let e { erreur = e } else { fermer() }
        }
    }
}

// MARK: feuille de demande

/// Feuille d'une demande : ouvrir le coffre (mot de passe maître) ou donner une valeur ; Refuser.
@MainActor
struct FeuilleDemandeCoffre: View {
    @Environment(ModeleAppli.self) private var modele

    var body: some View {
        NavigationStack {
            if let d = modele.coffre.suivi.demande {
                FormulaireDemandeCoffre(demande: d)
                    .id(d.id)                  // nouvelle demande : champ remis à neuf
            } else {
                ContentUnavailableView("Demande réglée", systemImage: "checkmark.shield")
            }
        }
        .interactiveDismissDisabled(true)
    }
}

@MainActor
private struct FormulaireDemandeCoffre: View {
    @Environment(ModeleAppli.self) private var modele
    let demande: DemandeCoffre
    /// Mot de passe maître ou valeur en cours de frappe : mémoire de la vue seulement, vidé dès l'envoi.
    @State private var maitre = ""
    @State private var identifiant = ""
    @FocusState private var focus: Bool

    var body: some View {
        let g = modele.coffre
        Form {
            Section {
                Text(demande.titre)
                    .font(.callout)
                    .textSelection(.enabled)
                if demande.nom != nil {
                    Text(demande.commande)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Text(demande.detail).font(.footnote).foregroundStyle(.secondary)
                }
            } footer: {
                TimelineView(.periodic(from: .now, by: 1)) { ctx in
                    let reste = demande.restant(maintenant: ctx.date.timeIntervalSince1970)
                    Text("Expire dans \(texteMinutesSecondes(reste)).")
                        .monospacedDigit()
                        .foregroundStyle(reste < 60 ? TeinteCoffre.avertissement : Color.secondary)
                }
            }
            Section {
                SecureField(demande.nom.map { "Valeur de « \($0) »" } ?? "Mot de passe maître", text: $maitre)
                    .modifierSecret()
                    .textContentType(.password)
                    .focused($focus)
                    .submitLabel(.go)
                    .onSubmit { ouvrir() }
                    .disabled(g.envoi)
                if demande.nom != nil {
                    TextField("Identifiant (facultatif)", text: $identifiant)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .disabled(g.envoi)
                }
                if let e = g.erreurDemande {
                    Text(e).font(.footnote).foregroundStyle(TeinteCoffre.erreur)
                }
            } footer: {
                Text(demande.nom == nil
                     ? "Le coffre reste ouvert 1 h sur la machine, rien n'est gardé sur ce téléphone."
                     : "Rien n'est gardé sur ce téléphone.")
            }
            Section {
                Button {
                    ouvrir()
                } label: {
                    HStack {
                        Text(demande.nom == nil ? "Ouvrir" : "Ranger")
                        if g.envoi {
                            Spacer()
                            ProgressView().controlSize(.small)
                        }
                    }
                }
                .disabled(g.envoi || maitre.isEmpty)
                Button("Refuser", role: .destructive) {
                    maitre = ""
                    Task { await g.refuser() }
                }
                .disabled(g.envoi)
            }
        }
        .navigationTitle("Coffre")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { focus = true }
        .onDisappear { maitre = "" }
    }

    private func ouvrir() {
        let g = modele.coffre
        guard !maitre.isEmpty, !g.envoi else { return }
        let m = maitre
        maitre = ""
        let i = identifiant
        if demande.nom == nil {
            Task { await g.ouvrirDemande(maitre: m) }
        } else {
            Task { await g.fournir(valeur: m, identifiant: i) }
        }
    }
}

// MARK: présentation au premier plan

/// Montre la feuille de demande au-dessus de tout (même d'une autre feuille ouverte).
@MainActor
enum PresentationCoffre {
    private static weak var hote: UIViewController?

    static func montrer(_ modele: ModeleAppli) {
        if let h = hote, h.presentingViewController != nil, !h.isBeingDismissed { return }
        guard let haut = plusHaut() else { return }
        let v = UIHostingController(rootView: AnyView(
            FeuilleDemandeCoffre()
                .environment(modele)
                .tint(Color.accentCcs)
        ))
        v.isModalInPresentation = true
        haut.present(v, animated: true)
        hote = v
    }

    static func cacher() {
        guard let h = hote else { return }
        hote = nil
        if h.presentingViewController != nil { h.dismiss(animated: true) }
    }

    private static func plusHaut() -> UIViewController? {
        let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
        let fenetres = scenes.flatMap { $0.windows }
        let fenetre = fenetres.first(where: { $0.isKeyWindow }) ?? fenetres.first
        var haut = fenetre?.rootViewController
        while let p = haut?.presentedViewController, !p.isBeingDismissed { haut = p }
        return haut
    }
}
