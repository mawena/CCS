import SwiftUI

/// Ouvre un écran dans la pile de l'onglet courant (`@Environment(\.naviguer)`).
struct Naviguer {
    let faire: (Destination) -> Void

    func callAsFunction(_ d: Destination) { faire(d) }
}

private struct CleNaviguer: EnvironmentKey {
    static let defaultValue = Naviguer { _ in }
}

extension EnvironmentValues {
    var naviguer: Naviguer {
        get { return self[CleNaviguer.self] }
        set { self[CleNaviguer.self] = newValue }
    }
}

extension Conversation {
    /// Chat à ouvrir pour reprendre cette conversation.
    var destination: Destination {
        return .chat(DestChat(cwd: cwd, sessionId: sessionId, chemin: path, titre: titre))
    }
}

/// Ce qui est ouvert autour d'une conversation : aperçu, renommage, suppression, export.
@MainActor
@Observable
final class EtatActions {
    var apercu: Conversation? = nil
    var renommer: Conversation? = nil
    var nouveauTitre = ""
    var supprimer: Conversation? = nil
    /// Export en cours (texte du bandeau de travail), puis fichier à partager.
    var export: String? = nil
    var exporte: FichierLocal? = nil
    /// Conversation dont on crée un lien public de partage (`share.create`).
    var partager: Conversation? = nil
    /// Change à chaque marque posée ou retirée : les listes sont relues.
    var marquee = 0

    /// Épingle ou marque importante une session (`conversations.mark`).
    func marquer(_ c: Conversation, _ cle: String, _ valeur: Bool, modele: ModeleAppli) async {
        do {
            _ = try await modele.client.appeler("conversations.mark", ["session_id": .chaine(c.sessionId), cle: .de(valeur)])
            marquee += 1
        } catch {
            modele.avis.dire(texteErreur(error))
        }
    }

    func demanderRenommage(_ c: Conversation) {
        nouveauTitre = c.titre
        renommer = c
    }

    /// Exporte `c` (`conversations.export`), puis ouvre la feuille de partage d'iOS.
    func exporter(_ c: Conversation, en format: FormatExport, modele: ModeleAppli) {
        guard export == nil, !c.path.isEmpty else { return }
        export = format == .pdf
            ? "Export en PDF de « \(c.titre) »… (jusqu'à 2 min)"
            : "Export en Markdown de « \(c.titre) »…"
        Task { @MainActor in
            defer { export = nil }
            do {
                let url = try await Transferts.exporter(modele.client, conversation: c.path, titre: c.titre, format: format)
                exporte = FichierLocal(url: url, enregistrer: false)
            } catch {
                modele.avis.dire(texteErreur(error), action: "Réessayer") { [weak self] in
                    self?.exporter(c, en: format, modele: modele)
                }
            }
        }
    }
}

/**
 * Une conversation de l'historique (`convRow` de `sessions-conv.js`) : titre, marque « ouverte »,
 * projet, date et coût (demandé quand la ligne s'affiche, une requête à la fois), menu « ⋯ ».
 */
@MainActor
struct LigneConversation: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.naviguer) private var naviguer
    let c: Conversation
    let ouverte: Bool
    let montrerProjet: Bool
    let actions: EtatActions

    @State private var cout: String? = nil

    var body: some View {
        HStack(alignment: .center, spacing: 8) {
            Button {
                naviguer(c.destination)
            } label: {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        Marques(epingle: c.epingle, important: c.important == true)
                        Text(c.titre)
                            .lineLimit(2)
                            .foregroundStyle(c.dossierExiste ? Color.primary : Color.secondary)
                        if ouverte { Etiquette(texte: "ouverte") }
                    }
                    if !meta.isEmpty {
                        Text(meta).font(.footnote).foregroundStyle(.secondary).lineLimit(1)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            Menu {
                MenuConversation(c: c, actions: actions)
            } label: {
                Image(systemName: "ellipsis.circle").foregroundStyle(.secondary).padding(.vertical, 6)
            }
            .accessibilityLabel("Actions pour \(c.titre)")
        }
        .contextMenu { MenuConversation(c: c, actions: actions) }
        .task(id: cleCout) {
            if c.path.isEmpty { return }
            cout = modele.couts[cleCout]
            if cout == nil { cout = await modele.cout(chemin: c.path, cle: cleCout) }
        }
    }

    private var cleCout: String { return "\(c.path):\(c.misAJour)" }

    private var meta: String {
        var parts: [String] = []
        if montrerProjet, !Format.base(c.cwd).isEmpty { parts.append(Format.base(c.cwd)) }
        let date = Format.ilYA(c.misAJour)
        if !date.isEmpty { parts.append(date) }
        if let k = cout, !k.isEmpty { parts.append(k) }
        return parts.joined(separator: " · ")
    }
}

/// Punaise (épinglé) et étoile (important) devant un nom ; rien sans marque.
struct Marques: View {
    let epingle: Bool
    let important: Bool

    var body: some View {
        if epingle {
            Image(systemName: "pin.fill").font(.caption).foregroundStyle(.secondary).accessibilityLabel("Épinglé")
        }
        if important {
            Image(systemName: "star.fill").font(.caption).foregroundStyle(Color.avertissement).accessibilityLabel("Important")
        }
    }
}

/// « Épingler en haut » et « Marquer important » (ou l'inverse) ; `faire(clé, valeur)`.
struct EntreesMarques: View {
    let epingle: Bool
    let important: Bool
    let feminin: Bool
    let faire: (String, Bool) -> Void

    var body: some View {
        Button {
            faire("pinned", !epingle)
        } label: {
            Label(epingle ? "Désépingler" : "Épingler en haut", systemImage: epingle ? "pin.slash" : "pin")
        }
        Button {
            faire("important", !important)
        } label: {
            Label((important ? "Ne plus marquer important" : "Marquer important") + (feminin ? "e" : ""),
                  systemImage: important ? "star.slash" : "star")
        }
    }
}

/// Menu « ⋯ » d'une conversation (`convMenu` de `sessions-conv.js`).
@MainActor
struct MenuConversation: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.naviguer) private var naviguer
    let c: Conversation
    let actions: EtatActions
    var suppression = true

    var body: some View {
        Button {
            naviguer(c.destination)
        } label: {
            Label("Reprendre", systemImage: "arrow.up.forward.app")
        }
        .disabled(!c.dossierExiste)
        Button {
            actions.apercu = c
        } label: {
            Label("Aperçu", systemImage: "eye")
        }
        if let imp = c.important {
            EntreesMarques(epingle: c.epingle, important: imp, feminin: true) { cle, v in
                Task { await actions.marquer(c, cle, v, modele: modele) }
            }
        }
        Button {
            actions.demanderRenommage(c)
        } label: {
            Label("Renommer", systemImage: "pencil")
        }
        Menu {
            ForEach(FormatExport.allCases, id: \.self) { f in
                Button {
                    actions.exporter(c, en: f, modele: modele)
                } label: {
                    Label("Exporter en \(f.libelle)", systemImage: f == .pdf ? "doc.richtext" : "doc.plaintext")
                }
            }
        } label: {
            Label("Exporter", systemImage: "square.and.arrow.up")
        }
        .disabled(c.path.isEmpty || actions.export != nil)
        Button {
            actions.partager = c
        } label: {
            Label("Partager un lien", systemImage: "link")
        }
        .disabled(c.path.isEmpty)
        if suppression {
            Button(role: .destructive) {
                actions.supprimer = c
            } label: {
                Label("Supprimer", systemImage: "trash")
            }
        }
    }
}

/**
 * Suites du menu d'une conversation : Aperçu (12 derniers messages sans ouvrir), Renommer,
 * Supprimer (corbeille, avec « Annuler »), Exporter (bandeau de travail, puis feuille de partage).
 */
@MainActor
struct ModificateurActions: ViewModifier {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.naviguer) private var naviguer
    @Bindable var actions: EtatActions
    let changee: () -> Void

    func body(content: Content) -> some View {
        content
            .onChange(of: actions.marquee) { changee() }
            .safeAreaInset(edge: .top, spacing: 0) {
                if let t = actions.export {
                    BandeauTravail(texte: t).background(.bar)
                }
            }
            .presenterFichier($actions.exporte)
            .sheet(item: $actions.apercu) { c in
                Apercu(c: c) {
                    actions.apercu = nil
                    naviguer(c.destination)
                }
                .environment(modele)
            }
            .sheet(item: $actions.partager) { c in
                FeuilleLienPartage(c: c).environment(modele)
            }
            .alert("Renommer la conversation", isPresented: Binding<Bool>(
                get: { actions.renommer != nil }, set: { if !$0 { actions.renommer = nil } }
            )) {
                TextField("Nouveau titre", text: $actions.nouveauTitre)
                Button("Renommer") { renommer() }
                Button("Annuler", role: .cancel) {}
            }
            .confirmationDialog(
                "Supprimer cette conversation ?",
                isPresented: Binding<Bool>(get: { actions.supprimer != nil }, set: { if !$0 { actions.supprimer = nil } }),
                titleVisibility: .visible,
                presenting: actions.supprimer
            ) { c in
                Button("Supprimer", role: .destructive) { supprimer(c) }
                Button("Annuler", role: .cancel) {}
            } message: { c in
                Text("« \(c.titre) » part dans la corbeille de CCS : tu peux la restaurer pendant 30 jours.")
            }
    }

    private func renommer() {
        guard let c = actions.renommer else { return }
        let titre = String(actions.nouveauTitre.prefix(200))
        actions.renommer = nil
        Task { @MainActor in
            do {
                _ = try await modele.client.appeler("conversations.rename", [
                    "session_id": .chaine(c.sessionId), "title": .chaine(titre), "path": .chaine(c.path),
                ])
                modele.avis.dire("Conversation renommée.")
                changee()
            } catch {
                modele.avis.dire(texteErreur(error), action: "Réessayer") { actions.demanderRenommage(c) }
            }
        }
    }

    private func supprimer(_ c: Conversation) {
        actions.supprimer = nil
        let m = modele
        let relire = changee
        Task { @MainActor in
            do {
                let r = try await m.client.appeler("conversations.trash", [
                    "path": .chaine(c.path), "session_id": .chaine(c.sessionId), "cwd": .chaine(c.cwd), "title": .chaine(c.titre),
                ], en: MiseCorbeille.self)
                relire()
                m.avis.dire("Conversation mise à la corbeille.", action: "Annuler") {
                    Task { @MainActor in
                        do {
                            _ = try await m.client.appeler("trash.restore", ["trash_id": .chaine(r.trashId)])
                            m.avis.dire("Conversation restaurée.")
                            relire()
                        } catch {
                            m.avis.dire(texteErreur(error))
                        }
                    }
                }
            } catch {
                m.avis.dire(texteErreur(error))
            }
        }
    }
}

extension View {
    func actionsConversation(_ actions: EtatActions, changee: @escaping () -> Void) -> some View {
        return modifier(ModificateurActions(actions: actions, changee: changee))
    }
}

/**
 * Lien public de partage d'une conversation (phase 78) : choix de la durée (1 h, 24 h, 7 jours),
 * `share.create`, puis feuille de partage d'iOS avec l'adresse. Un refus du serveur (`refuse`)
 * s'affiche dans la feuille, sans la fermer.
 */
@MainActor
private struct FeuilleLienPartage: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.dismiss) private var fermer
    let c: Conversation

    @State private var heures = LiensPartage.dureeDefaut
    @State private var enCours = false
    @State private var erreur: String? = nil
    @State private var lien: LienCree? = nil
    @State private var feuille = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(c.titre).lineLimit(2)
                } footer: {
                    Text("Toute personne qui a le lien peut lire la conversation, sans compte, jusqu'à son expiration. Révocable dans les réglages.")
                }
                Section("Durée du lien") {
                    Picker("Durée", selection: $heures) {
                        ForEach(LiensPartage.durees, id: \.heures) { d in Text(d.libelle).tag(d.heures) }
                    }
                    .pickerStyle(.segmented)
                    .disabled(enCours || lien != nil)
                }
                if let e = erreur {
                    Section { Text(e).foregroundStyle(.red) }
                }
                if let l = lien, let url = URL(string: l.url) {
                    Section {
                        Text(l.url).font(.footnote).textSelection(.enabled)
                        Text(LiensPartage.expiration(l.expires)).font(.footnote).foregroundStyle(.secondary)
                        Button {
                            feuille = true
                        } label: {
                            Label("Partager le lien", systemImage: "square.and.arrow.up")
                        }
                        Button {
                            UIPasteboard.general.url = url
                            modele.avis.dire("Lien copié.")
                        } label: {
                            Label("Copier", systemImage: "doc.on.doc")
                        }
                    }
                } else {
                    Section {
                        Button {
                            creer()
                        } label: {
                            HStack {
                                Text("Créer le lien")
                                if enCours { Spacer(); ProgressView() }
                            }
                        }
                        .disabled(enCours)
                    }
                }
            }
            .navigationTitle("Partager la conversation")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button(lien == nil ? "Annuler" : "Fermer") { fermer() } }
            }
            .sheet(isPresented: $feuille) {
                if let l = lien, let url = URL(string: l.url) {
                    FeuillePartageIOS(elements: [url]).presentationDetents([.medium, .large])
                }
            }
        }
    }

    private func creer() {
        enCours = true
        erreur = nil
        Task { @MainActor in
            defer { enCours = false }
            do {
                let l = try await modele.client.appeler("share.create", [
                    "conversation": .chaine(c.path), "hours": .de(heures),
                ], en: LienCree.self)
                lien = l
                feuille = true
            } catch {
                erreur = texteErreur(error)
            }
        }
    }
}

/// Aperçu : les 12 derniers messages, sans ouvrir la conversation.
@MainActor
private struct Apercu: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.dismiss) private var fermer
    let c: Conversation
    let reprendre: () -> Void

    @State private var messages: [MessageHistorique]? = nil
    @State private var erreur: String? = nil
    @State private var essai = 0

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    if let e = erreur {
                        EtatErreur(message: e) { essai += 1 }
                    } else if let m = messages {
                        let vus = Array(m.filter { Format.role($0.role) != nil && !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }.suffix(12))
                        if vus.isEmpty {
                            Text("Rien à afficher dans cette conversation.").foregroundStyle(.secondary)
                        }
                        ForEach(Array(vus.enumerated()), id: \.offset) { _, msg in
                            VStack(alignment: .leading, spacing: 2) {
                                Text(Format.role(msg.role)?.rawValue ?? "").font(.caption.weight(.semibold)).foregroundStyle(Color.accentCcs)
                                Text(msg.text.count > 700 ? String(msg.text.prefix(700)) + "…" : msg.text).font(.subheadline)
                            }
                        }
                    } else {
                        Chargement()
                    }
                }
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .navigationTitle(c.titre)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Fermer") { fermer() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Reprendre", action: reprendre).disabled(!c.dossierExiste)
                }
            }
        }
        .presentationDetents([.medium, .large])
        .task(id: essai) {
            erreur = nil
            do {
                let r = try await modele.client.appeler("conversations.messages", ["path": .chaine(c.path), "limit": 36], en: Messages.self)
                messages = r.messages
            } catch {
                erreur = texteErreur(error)
            }
        }
    }
}

/// Corbeille (`openTrash` de `sessions-manage.js`) : conversations supprimées, à restaurer.
@MainActor
struct FeuilleCorbeille: View {
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.dismiss) private var fermer
    let changee: () -> Void

    @State private var corbeille: Corbeille? = nil
    @State private var erreur: String? = nil
    @State private var essai = 0
    @State private var enCours: String? = nil

    var body: some View {
        NavigationStack {
            List {
                if let e = erreur {
                    EtatErreur(message: e) { essai += 1 }
                } else if let c = corbeille {
                    Section {
                        let elements = c.items.sorted { ($0.supprimeLe ?? 0) > ($1.supprimeLe ?? 0) }
                        if elements.isEmpty { Text("La corbeille est vide.").foregroundStyle(.secondary) }
                        ForEach(elements) { el in
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    let t = (el.title ?? "").trimmingCharacters(in: .whitespaces)
                                    Text(t.isEmpty ? "(sans titre)" : t).lineLimit(2)
                                    Text(sousTitre(el)).font(.footnote).foregroundStyle(.secondary)
                                }
                                Spacer()
                                Button("Restaurer") { restaurer(el) }
                                    .buttonStyle(.borderless)
                                    .disabled(enCours != nil)
                            }
                        }
                    } footer: {
                        Text("Les conversations supprimées y restent \(c.days) jours, puis sont effacées.")
                    }
                } else {
                    Chargement()
                }
            }
            .navigationTitle("Corbeille")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Fermer") { fermer() } }
            }
        }
        .task(id: essai) {
            erreur = nil
            do {
                corbeille = try await modele.client.appeler("trash.list", en: Corbeille.self)
            } catch {
                erreur = texteErreur(error)
            }
        }
    }

    private func sousTitre(_ el: ElementCorbeille) -> String {
        var parts: [String] = []
        let b = Format.base(el.cwd)
        if !b.isEmpty { parts.append(b) }
        if let t = el.supprimeLe { parts.append("supprimée \(Format.ilYA(t))") }
        return parts.joined(separator: " · ")
    }

    private func restaurer(_ el: ElementCorbeille) {
        Task { @MainActor in
            enCours = el.trashId
            do {
                _ = try await modele.client.appeler("trash.restore", ["trash_id": .chaine(el.trashId)])
                modele.avis.dire("Conversation restaurée.")
                changee()
                essai += 1
            } catch {
                modele.avis.dire(texteErreur(error))
            }
            enCours = nil
        }
    }
}
