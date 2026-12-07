import SwiftUI
import WidgetKit

/*
 * Widget d'écran d'accueil (phase 71) : les sessions en cours avec leurs barres « Tâche » et
 * « Global » et leur libellé ; 2 en petite taille, 4 en moyenne. Un toucher ouvre l'appli sur
 * l'onglet Sessions (`ccs://sessions`).
 *
 * Données : celles que l'appli garde dans le groupe d'applis à chaque lecture de `chat.list`
 * (`PartageWidget`). Si elles ont plus de 30 min et que l'appli a copié ses identifiants, le
 * widget fait lui-même un `chat.list` court ; sinon il garde ce qu'il a, ou dit « Ouvre CCS ».
 */

struct EntreeWidget: TimelineEntry {
    let date: Date
    let donnees: DonneesWidget?
}

struct FournisseurWidget: TimelineProvider {
    func placeholder(in context: Context) -> EntreeWidget {
        EntreeWidget(date: Date(), donnees: WidgetAvancement.exemple)
    }

    func getSnapshot(in context: Context, completion: @escaping (EntreeWidget) -> Void) {
        if context.isPreview {
            completion(EntreeWidget(date: Date(), donnees: WidgetAvancement.exemple))
        } else {
            completion(EntreeWidget(date: Date(), donnees: StockWidget.lireDonnees()))
        }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<EntreeWidget>) -> Void) {
        Task {
            let maintenant = Date()
            var d = StockWidget.lireDonnees()
            if WidgetAvancement.aRelire(d, maintenant: maintenant.timeIntervalSince1970),
               let config = StockWidget.lireConfig(),
               let sessions = await LectureReseau.sessions(config) {
                d = WidgetAvancement.depuis(sessions, maintenant: Date().timeIntervalSince1970)
                StockWidget.ecrireDonnees(d)
            }
            let suivante = maintenant.addingTimeInterval(WidgetAvancement.perime)
            completion(Timeline(entries: [EntreeWidget(date: maintenant, donnees: d)], policy: .after(suivante)))
        }
    }
}

/// `chat.list` d'un instant sur le WebSocket du pont (serveur principal), fermé aussitôt.
enum LectureReseau {
    static let delai: UInt64 = 10

    /// Sessions en cours, ou nil (adresse invalide, refus, pas de réponse dans le délai).
    static func sessions(_ c: ConfigWidget) async -> [SessionWidget]? {
        guard let url = Adresse.ws(c.serveur, "api/ws") else { return nil }
        var r = URLRequest(url: url)
        r.timeoutInterval = TimeInterval(delai)
        c.authentifier(&r)
        let session = URLSession(configuration: .ephemeral)
        let t = session.webSocketTask(with: r)
        // garde-fou : au bout du délai la tâche est annulée, `receive` échoue et on rend nil
        let garde = Task {
            try? await Task.sleep(nanoseconds: delai * 1_000_000_000)
            if !Task.isCancelled { t.cancel(with: .goingAway, reason: nil) }
        }
        defer {
            garde.cancel()
            t.cancel(with: .normalClosure, reason: nil)
            session.invalidateAndCancel()
        }
        t.resume()
        do {
            try await t.send(.string(CodecRpc.requete(id: 1, methode: "chat.list")))
            while true {
                let texte: String
                switch try await t.receive() {
                case .string(let s): texte = s
                case .data(let x): texte = String(decoding: x, as: UTF8.self)
                @unknown default: continue
                }
                switch CodecRpc.decoder(texte) {
                case .resultat(let id, let resultat)? where id == 1:
                    return WidgetAvancement.sessions(json: resultat)
                case .echec(let id, _, _)? where id == 1:
                    return nil
                default:
                    continue // événements poussés par le pont, trames inconnues
                }
            }
        } catch {
            return nil
        }
    }
}

struct VueWidget: View {
    @Environment(\.widgetFamily) private var famille
    let entree: EntreeWidget

    private var montrees: Int { famille == .systemSmall ? 2 : WidgetAvancement.max }

    var body: some View {
        VStack(alignment: .leading, spacing: famille == .systemSmall ? 4 : 5) {
            Text(WidgetAvancement.titre)
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
                .lineLimit(1)
            if let vide = WidgetAvancement.messageVide(entree.donnees) {
                Spacer(minLength: 0)
                Text(vide)
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            } else {
                ForEach(Array((entree.donnees?.lignes ?? []).prefix(montrees).enumerated()), id: \.offset) { _, l in
                    LigneVue(ligne: l, compacte: famille == .systemSmall)
                }
                Spacer(minLength: 0)
            }
            let pied = WidgetAvancement.pied(entree.donnees, montrees: montrees)
            if !pied.isEmpty {
                Text(pied)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .containerBackground(.fill.tertiary, for: .widget)
        .widgetURL(URL(string: "ccs://sessions"))
    }
}

/// Une session : nom du dossier, état (et libellé), puis les barres s'il y a un avancement.
struct LigneVue: View {
    let ligne: LigneWidget
    let compacte: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            HStack(spacing: 4) {
                Text(ligne.titre)
                    .font(.caption.weight(.semibold))
                    .lineLimit(1)
                if !compacte {
                    Text(WidgetAvancement.sousTitre(ligne))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }
            if compacte {
                Text(WidgetAvancement.sousTitre(ligne))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
            if let tache = ligne.tache {
                HStack(spacing: 6) {
                    Barre(nom: "Tâche", valeur: tache)
                    if let global = ligne.global, !compacte {
                        Barre(nom: "Global", valeur: global)
                    }
                }
            }
        }
    }
}

struct Barre: View {
    let nom: String
    let valeur: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(WidgetAvancement.texteBarre(nom, valeur))
                .font(.system(size: 9))
                .foregroundStyle(.secondary)
                .lineLimit(1)
            ProgressView(value: Double(valeur), total: 100)
                .progressViewStyle(.linear)
                .tint(nom == "Global" ? Color.teal : Color.accentColor)
        }
    }
}

struct WidgetAvancementCCS: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: WidgetAvancement.genre, provider: FournisseurWidget()) { entree in
            VueWidget(entree: entree)
        }
        .configurationDisplayName("Avancement")
        .description("Les sessions Claude en cours et leurs barres Tâche et Global.")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

@main
struct PaquetWidgetCCS: WidgetBundle {
    var body: some Widget {
        WidgetAvancementCCS()
    }
}
