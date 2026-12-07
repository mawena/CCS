import SwiftUI

/**
 * « Depuis un modèle » (phase 75), en tête de la feuille « Nouvelle session » : les modèles de chat
 * du serveur (`templates.list`, lus par la feuille). Toucher un modèle le lance (`templates.start`) ; le crayon permet de
 * retoucher d'abord le premier message (`overrides {message}`). La feuille ne l'affiche que s'il y a
 * des modèles.
 */
@MainActor
struct SectionGabarits: View {
    @Environment(ModeleAppli.self) private var modele
    let gabarits: [GabaritChat]
    let lance: (GabaritLance) -> Void

    @State private var enCours: String? = nil
    @State private var aRetoucher: GabaritChat? = nil
    @State private var message = ""
    @State private var erreur: String? = nil

    var body: some View {
        Section {
            ForEach(gabarits) { t in
                HStack {
                    Button { lancer(t, message: nil) } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(t.name).foregroundStyle(.primary)
                            if !t.resume.isEmpty {
                                Text(t.resume).font(.footnote).foregroundStyle(.secondary)
                                    .lineLimit(1).truncationMode(.head)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    // deux boutons sur la ligne : sans ce style, la ligne entière déclencherait les deux
                    .buttonStyle(.borderless)
                    .disabled(enCours != nil)
                    if enCours == t.id {
                        ProgressView()
                    } else {
                        Button {
                            message = t.message
                            aRetoucher = t
                        } label: {
                            Image(systemName: "pencil")
                        }
                        .buttonStyle(.borderless)
                        .disabled(enCours != nil)
                        .accessibilityLabel("Retoucher le premier message")
                    }
                }
            }
            if let e = erreur {
                Text(e).font(.footnote).foregroundStyle(.red)
            }
        } header: {
            Text("Depuis un modèle")
        }
        .alert("Premier message", isPresented: Binding(get: { aRetoucher != nil }, set: { if !$0 { aRetoucher = nil } })) {
            TextField("Message", text: $message, axis: .vertical)
            Button("Lancer") {
                if let t = aRetoucher { lancer(t, message: message) }
                aRetoucher = nil
            }
            Button("Annuler", role: .cancel) { aRetoucher = nil }
        } message: {
            Text(aRetoucher?.name ?? "")
        }
    }

    /// Modèles du serveur ; liste vide sur tout échec (ancien serveur sans `templates.list`).
    static func charger(_ client: CcsClient) async -> [GabaritChat] {
        return (try? await client.appeler("templates.list", en: ListeGabarits.self))?.templates ?? []
    }

    private func lancer(_ t: GabaritChat, message: String?) {
        Task { @MainActor in
            enCours = t.id
            erreur = nil
            defer { enCours = nil }
            var params: [String: JSON] = ["id": .chaine(t.id)]
            if let m = message { params["overrides"] = .objet(["message": .chaine(m)]) }
            do {
                let r = try await modele.client.appeler("templates.start", params, delai: 120, en: GabaritLance.self)
                modele.avis.dire(r.avis(nom: t.name))
                lance(r)
            } catch {
                erreur = texteErreur(error)
            }
        }
    }
}
