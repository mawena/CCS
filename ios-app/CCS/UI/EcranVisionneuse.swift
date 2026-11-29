import SwiftUI
import UIKit
import AVKit
import AVFoundation
import PDFKit

/**
 * Visionneuse plein écran (`web/viewer.js`, comme l'appli Android) : galerie des images d'une
 * conversation (pincer pour agrandir, glisser d'une image à l'autre), lecteur natif pour les
 * vidéos et les sons, PDFKit pour les PDF, et une fiche Enregistrer / Partager pour le reste.
 * La logique (type de vue, taille, images du fil) est dans `Logique/Visionneuse.swift`.
 */

// MARK: téléchargement pour l'aperçu

@MainActor
enum ChargeurVue {
    private static var dossier: URL {
        return FileManager.default.temporaryDirectory.appendingPathComponent("visionneuse", isDirectory: true)
    }

    /**
     * Télécharge `chemin` pour le lecteur natif, dans un sous-dossier neuf (le nom et l'extension
     * sont gardés : AVPlayer en a besoin). nil si le fichier dépasse `Visionneuse.maxVue`.
     */
    static func telecharger(_ client: CcsClient, _ chemin: String, progres: @escaping (Double?) -> Void) async throws -> URL? {
        let fm = FileManager.default
        let sous = dossier.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try fm.createDirectory(at: sous, withIntermediateDirectories: true)
        let url = sous.appendingPathComponent(Transferts.nettoyer(Fichiers.nom(chemin)))
        var fini = false
        defer { if !fini { try? fm.removeItem(at: sous) } }
        guard fm.createFile(atPath: url.path, contents: nil) else { throw ErreurHttp(message: "Écriture impossible sur le téléphone.") }
        let h = try FileHandle(forWritingTo: url)
        defer { try? h.close() }
        var recu: Int64 = 0
        while true {
            try Task.checkCancellation()
            let r = try await client.appeler("files.download", ["path": .chaine(chemin), "offset": .nombre(Double(recu))],
                                             delai: 120, en: MorceauFichier.self)
            if Visionneuse.tropGros(r.size) { return nil }
            guard let octets = Data(base64Encoded: r.data) else { throw ErreurHttp(message: "Fichier illisible.") }
            try h.write(contentsOf: octets)
            recu += Int64(octets.count)
            if Visionneuse.tropGros(recu) { return nil }
            progres(r.size > 0 ? min(1, Double(recu) / Double(r.size)) : nil)
            if r.done || octets.isEmpty { break }
        }
        fini = true
        return url
    }

    /// Efface un aperçu qui ne sert plus (son sous-dossier).
    static func effacer(_ url: URL?) {
        guard let u = url else { return }
        try? FileManager.default.removeItem(at: u.deletingLastPathComponent())
    }
}

// MARK: galerie

/// Une galerie ouverte depuis le chat : les images du fil et celle qui a été touchée.
struct OuvertureGalerie: Identifiable {
    let id = UUID()
    let images: [String]
    let depart: Int
}

/// Images en plein écran sur fond noir : glisser pour passer à la suivante, pincer pour agrandir.
@MainActor
struct GalerieImages: View {
    @Environment(\.dismiss) private var fermer
    let images: [String]
    let cwd: String
    let client: CcsClient
    @State private var page: Int

    init(images: [String], depart: Int, cwd: String, client: CcsClient) {
        self.images = images
        self.cwd = cwd
        self.client = client
        _page = State(initialValue: max(0, min(depart, images.count - 1)))
    }

    var body: some View {
        ZStack(alignment: .top) {
            Color.black.ignoresSafeArea()
            TabView(selection: $page) {
                ForEach(Array(images.enumerated()), id: \.offset) { i, src in
                    PageImage(src: src, cwd: cwd, client: client).tag(i)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .ignoresSafeArea()
            HStack {
                if images.count > 1 {
                    Text("\(page + 1) / \(images.count)")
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

/// Une page de la galerie : https chargée directement, chemin local lu par le pont (cache partagé avec le chat).
@MainActor
private struct PageImage: View {
    let src: String
    let cwd: String
    let client: CcsClient
    @State private var image: UIImage? = nil
    @State private var echec: String? = nil

    var body: some View {
        Group {
            if let im = image {
                ImageZoom(image: im, galerie: true)
            } else if let e = echec {
                Label(e, systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.white.opacity(0.8))
                    .padding()
            } else {
                ProgressView().tint(.white)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .accessibilityLabel(Fichiers.nom(src))
        .task(id: src) { await charger() }
    }

    private func charger() async {
        guard image == nil else { return }
        do {
            switch Riche.resoudre(src, cwd: cwd) {
            case .none:
                echec = "Adresse d'image refusée."
                return
            case .some(.url(let u)):
                let (d, _) = try await URLSession.shared.data(from: u)
                image = UIImage(data: d)
            case .some(.chemin(let c)):
                let url = try await CacheMedias.partage.fichier(c, client: client)
                image = UIImage(contentsOfFile: url.path)
            }
            if image == nil { echec = "Cette image ne s'affiche pas ici (format non pris en charge)." }
        } catch is CancellationError {
            return
        } catch {
            echec = texteErreur(error)
        }
    }
}

// MARK: PDF, vidéo, son

/// PDF lu par PDFKit : défilement continu, pincer pour agrandir.
struct VuePdf: UIViewRepresentable {
    let document: PDFDocument

    func makeUIView(context: Context) -> PDFView {
        let v = PDFView()
        v.displayMode = .singlePageContinuous
        v.displayDirection = .vertical
        v.autoScales = true
        v.document = document
        return v
    }

    func updateUIView(_ v: PDFView, context: Context) {
        if v.document !== document { v.document = document }
    }
}

/// Vidéo ou son dans le lecteur natif d'iOS ; mis en pause en quittant l'écran.
@MainActor
struct VueMedia: View {
    let url: URL
    let son: Bool
    @State private var lecteur: AVPlayer? = nil

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if let p = lecteur {
                VideoPlayer(player: p) {
                    if son {
                        VStack(spacing: 10) {
                            Image(systemName: "waveform").font(.system(size: 56))
                            Text(url.lastPathComponent).font(.footnote).lineLimit(2).multilineTextAlignment(.center)
                        }
                        .foregroundStyle(.white.opacity(0.8))
                        .padding()
                        .allowsHitTesting(false)
                    }
                }
            }
        }
        .onAppear {
            guard lecteur == nil else { return }
            // le son passe même en mode silencieux, comme les lecteurs du chat
            try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .default)
            try? AVAudioSession.sharedInstance().setActive(true)
            lecteur = AVPlayer(url: url)
        }
        .onDisappear { lecteur?.pause() }
    }
}

// MARK: fiche

/// Fichier sans aperçu (ou trop gros) : nom, type et les boutons Enregistrer et Partager.
struct FicheFichier: View {
    let nom: String
    let message: String
    let enregistrer: () -> Void
    let partager: () -> Void

    private var vue: Visionneuse.Vue { return Visionneuse.vue(nom) }

    private var icone: String {
        switch vue {
        case .image: return "photo"
        case .video: return "film"
        case .son: return "waveform"
        case .pdf: return "doc.richtext"
        case .texte: return "doc.text"
        case .fichier: return "doc"
        }
    }

    private var type: String {
        let ext = Fichiers.extensionDe(nom)
        return ext.isEmpty ? vue.libelle : "\(vue.libelle) · \(ext.uppercased())"
    }

    var body: some View {
        VStack(spacing: 14) {
            Image(systemName: icone).font(.system(size: 54)).foregroundStyle(.secondary)
            Text(nom).font(.headline).multilineTextAlignment(.center).lineLimit(3)
            Text(type).font(.subheadline).foregroundStyle(.secondary)
            if !message.isEmpty {
                Text(message).font(.footnote).foregroundStyle(.secondary).multilineTextAlignment(.center)
            }
            Button { enregistrer() } label: {
                Label("Enregistrer dans Fichiers", systemImage: "square.and.arrow.down")
            }
            .buttonStyle(.borderedProminent)
            Button { partager() } label: {
                Label("Partager", systemImage: "square.and.arrow.up")
            }
            .buttonStyle(.bordered)
            Spacer()
        }
        .padding(24)
        .frame(maxWidth: .infinity)
    }
}
