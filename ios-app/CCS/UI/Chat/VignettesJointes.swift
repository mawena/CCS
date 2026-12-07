import SwiftUI
import UIKit
import ImageIO

/**
 * Vignettes des images jointes à un message de l'utilisateur (ROADMAP 55.4, comme `imageLoader`
 * de `web/chat.js`) : relues à l'apparition par `conversations.images`, réduites hors du thread
 * principal, gardées en mémoire par uuid ; au toucher, en grand. En cas d'échec, le compte
 * « N image(s) jointe(s) » reste affiché.
 */

/// Images d'un message : vignettes réduites et octets d'origine (décodés seulement au toucher).
final class LotImages: @unchecked Sendable {
    let vignettes: [UIImage]
    let originaux: [Data]

    /// Côté de vignette (points) ; décodée en 3× pour l'écran Retina.
    static let cote: CGFloat = 72

    /// À appeler hors du thread principal : décodage et réduction de chaque image.
    init(_ donnees: [Data]) {
        var v: [UIImage] = []
        var o: [Data] = []
        for d in donnees {
            if let im = LotImages.reduire(d, pixels: Int(LotImages.cote * 3)) {
                v.append(im)
                o.append(d)
            }
        }
        vignettes = v
        originaux = o
    }

    /// Place occupée en mémoire, pour le NSCache (vignettes décodées + octets gardés).
    var cout: Int {
        let px = vignettes.reduce(0) { $0 + Int($1.size.width * $1.scale * $1.size.height * $1.scale) * 4 }
        return px + originaux.reduce(0) { $0 + $1.count }
    }

    /// Image réduite à `pixels` de côté au plus (ImageIO : sans décoder l'image entière), orientation appliquée.
    static func reduire(_ d: Data, pixels: Int) -> UIImage? {
        let opts = [kCGImageSourceShouldCache: false] as CFDictionary
        guard let src = CGImageSourceCreateWithData(d as CFData, opts) else { return nil }
        let reduc: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceThumbnailMaxPixelSize: max(1, pixels),
        ]
        guard let cg = CGImageSourceCreateThumbnailAtIndex(src, 0, reduc as CFDictionary) else { return nil }
        return UIImage(cgImage: cg)
    }
}

/// Lots relus, par uuid de message, le temps de l'appli (libérés par iOS si la mémoire manque).
@MainActor
final class CacheVignettes {
    static let partage = CacheVignettes()
    private let cache = NSCache<NSString, LotImages>()
    private var taches: [String: Task<LotImages?, Never>] = [:]

    init() {
        cache.totalCostLimit = 40 * 1024 * 1024
    }

    func lot(_ uuid: String) -> LotImages? {
        return cache.object(forKey: uuid as NSString)
    }

    /// Lot du message `uuid` ; un seul chargement à la fois par message ; nil si rien n'a pu être relu.
    func charger(_ uuid: String, recent: Bool, journal: @escaping @MainActor () -> String?, client: CcsClient) async -> LotImages? {
        if let l = lot(uuid) { return l }
        if let t = taches[uuid] { return await t.value }
        let t = Task<LotImages?, Never> { await CacheVignettes.lire(uuid, recent: recent, journal: journal, client: client) }
        taches[uuid] = t
        let l = await t.value
        taches[uuid] = nil
        if let l { cache.setObject(l, forKey: uuid as NSString, cost: l.cout) }
        return l
    }

    /// Essais espacés (message tout juste envoyé : la ligne du journal peut manquer encore).
    private static func lire(_ uuid: String, recent: Bool, journal: @MainActor () -> String?, client: CcsClient) async -> LotImages? {
        for i in 0..<ImagesJointes.essais(recent: recent) {
            if i > 0 {
                try? await Task.sleep(nanoseconds: UInt64(ImagesJointes.attente(avant: i) * 1_000_000_000))
            }
            guard let chemin = journal(), !chemin.isEmpty else { continue }
            guard let r = try? await client.appeler("conversations.images", ["path": .chaine(chemin), "uuid": .chaine(uuid)], delai: 60) else { continue }
            // base64 et réduction hors du thread principal
            let lot = await Task.detached(priority: .userInitiated) { () -> LotImages in
                LotImages(ImagesJointes(json: r).pieces.map { $0.donnees })
            }.value
            if !lot.vignettes.isEmpty { return lot }
        }
        return nil
    }
}

/// Les vignettes (72 pt, trois par ligne) ; le compte tant qu'elles ne sont pas là ou en cas d'échec.
@MainActor
struct VignettesJointes: View {
    let uuid: String
    let nombre: Int
    let recent: Bool
    @Environment(ModeleAppli.self) private var modele
    @Environment(\.chatRiche) private var riche
    @State private var lot: LotImages?
    @State private var enCours = true
    @State private var ouverture: OuvertureJointes? = nil

    init(uuid: String, nombre: Int, recent: Bool) {
        self.uuid = uuid
        self.nombre = nombre
        self.recent = recent
        _lot = State(initialValue: uuid.isEmpty ? nil : CacheVignettes.partage.lot(uuid))
    }

    var body: some View {
        Group {
            if let l = lot {
                grille(l)
            } else {
                HStack(spacing: 6) {
                    Text("\(nombre) image(s) jointe(s)").font(.caption).foregroundStyle(.secondary)
                    if enCours { ProgressView().controlSize(.mini) }
                }
            }
        }
        .task(id: uuid) { await charger() }
        .fullScreenCover(item: $ouverture) { o in
            GalerieJointes(originaux: o.originaux, depart: o.depart)
        }
    }

    private func grille(_ l: LotImages) -> some View {
        let lignes = stride(from: 0, to: l.vignettes.count, by: 3).map { Array($0..<min($0 + 3, l.vignettes.count)) }
        return VStack(alignment: .leading, spacing: 6) {
            ForEach(lignes, id: \.self) { ligne in
                HStack(spacing: 6) {
                    ForEach(ligne, id: \.self) { i in
                        Image(uiImage: l.vignettes[i])
                            .resizable()
                            .scaledToFill()
                            .frame(width: LotImages.cote, height: LotImages.cote)
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                            .contentShape(RoundedRectangle(cornerRadius: 8))
                            .onTapGesture { ouverture = OuvertureJointes(originaux: l.originaux, depart: i) }
                            .accessibilityLabel("Image jointe \(i + 1) sur \(l.vignettes.count)")
                            .accessibilityAddTraits(.isButton)
                    }
                }
            }
        }
    }

    private func charger() async {
        defer { enCours = false }
        guard lot == nil, !uuid.isEmpty, let journal = riche?.journal else { return }
        let l = await CacheVignettes.partage.charger(uuid, recent: recent, journal: journal, client: modele.client)
        lot = l
    }
}

/// Une galerie d'images jointes ouverte : leurs octets et celle qui a été touchée.
struct OuvertureJointes: Identifiable {
    let id = UUID()
    let originaux: [Data]
    let depart: Int
}

/// Images jointes en plein écran (même allure que `GalerieImages`) : glisser, pincer pour agrandir.
@MainActor
struct GalerieJointes: View {
    @Environment(\.dismiss) private var fermer
    let originaux: [Data]
    @State private var page: Int

    init(originaux: [Data], depart: Int) {
        self.originaux = originaux
        _page = State(initialValue: max(0, min(depart, originaux.count - 1)))
    }

    var body: some View {
        ZStack(alignment: .top) {
            Color.black.ignoresSafeArea()
            TabView(selection: $page) {
                ForEach(Array(originaux.enumerated()), id: \.offset) { i, d in
                    PageJointe(donnees: d).tag(i)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .ignoresSafeArea()
            HStack {
                if originaux.count > 1 {
                    Text("\(page + 1) / \(originaux.count)")
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(.white)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 4)
                        .background(Capsule().fill(.black.opacity(0.5)))
                }
                Spacer()
                Button { fermer() } label: {
                    Image(systemName: "xmark.circle.fill").font(.title).foregroundStyle(.white.opacity(0.85))
                }
                .accessibilityLabel("Fermer")
            }
            .padding()
        }
        .statusBarHidden()
    }
}

/// Une page : l'image décodée hors du thread principal (2048 px au plus), zoomable.
@MainActor
private struct PageJointe: View {
    let donnees: Data
    @State private var image: UIImage? = nil
    @State private var echec = false

    var body: some View {
        Group {
            if let im = image {
                ImageZoom(image: im, galerie: true)
            } else if echec {
                Label("Cette image ne s'affiche pas ici.", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.white.opacity(0.8))
                    .padding()
            } else {
                ProgressView().tint(.white)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .task {
            guard image == nil else { return }
            let d = donnees
            let im = await Task.detached(priority: .userInitiated) { LotImages.reduire(d, pixels: 2048) }.value
            if let im { image = im } else { echec = true }
        }
    }
}
