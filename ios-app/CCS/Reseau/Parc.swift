import Foundation

/// Une machine interrogée ; `id` vide : le serveur.
struct CibleParc: Equatable, Hashable {
    var id: String
    var nom: String
}

/// Ce qu'elle a répondu : en attente, une valeur, une erreur ou absente (`message`).
struct ReponseParc<T> {
    var cible: CibleParc
    var valeur: T? = nil
    var message: String? = nil
}

/**
 * Interroge toutes les machines à la fois (recherche, journal), comme `fanout.js` : le serveur tout
 * de suite, les autres dès que leur liste est connue. Les méthodes `machines.*` sont traitées par le
 * serveur, qui borne le délai de chacune : une machine éteinte ou lente ne retient rien.
 */
@MainActor
enum Parc {
    /// Le serveur coupe à 25 s par machine : un peu plus ici, pour recevoir son message.
    nonisolated static let delai: Double = 40

    /// Raison de ne pas interroger une machine, ou nil.
    nonisolated static func absente(_ m: Machine) -> String? {
        if !m.online { return "hors ligne" }
        return m.choisissable ? nil : "sans SSH"
    }

    /// Le serveur d'abord, puis les autres machines par nom.
    nonisolated static func ranger<T>(_ r: [String: ReponseParc<T>]) -> [ReponseParc<T>] {
        return r.values.sorted { a, b in
            if a.cible.id.isEmpty != b.cible.id.isEmpty { return a.cible.id.isEmpty }
            return a.cible.nom < b.cible.nom
        }
    }

    /// `maj` n'est plus appelé une fois la tâche annulée (nouvelle recherche, écran quitté).
    static func interroger<T: LisibleJSON>(
        _ client: CcsClient, _ methode: String, _ params: [String: JSON], en type: T.Type,
        maj: @escaping @MainActor (ReponseParc<T>) -> Void
    ) async {
        let serveur = Task { @MainActor in
            await une(client, methode, params, CibleParc(id: "", nom: CcsClient.ceServeur), type, maj)
        }
        var taches = [serveur]
        let liste = try? await client.appeler("machines.list", delai: 15, en: ListeMachines.self)
        if !Task.isCancelled {
            for m in liste?.autres ?? [] where m.sharedBy == nil {
                let c = CibleParc(id: m.id, nom: m.nom)
                if let raison = absente(m) {
                    maj(ReponseParc(cible: c, message: raison))
                } else {
                    taches.append(Task { @MainActor in await une(client, methode, params, c, type, maj) })
                }
            }
        }
        let lancees = taches
        await withTaskCancellationHandler {
            for t in lancees { await t.value }
        } onCancel: {
            for t in lancees { t.cancel() }
        }
    }

    private static func une<T: LisibleJSON>(
        _ client: CcsClient, _ methode: String, _ params: [String: JSON], _ c: CibleParc, _ type: T.Type,
        _ maj: @escaping @MainActor (ReponseParc<T>) -> Void
    ) async {
        if Task.isCancelled { return }
        maj(ReponseParc(cible: c))
        var p = params
        p["machine"] = .chaine(c.id)
        do {
            let r = try await client.appeler(methode, p, delai: delai, en: type)
            if !Task.isCancelled { maj(ReponseParc(cible: c, valeur: r)) }
        } catch {
            if !Task.isCancelled { maj(ReponseParc(cible: c, message: texteErreur(error))) }
        }
    }
}
