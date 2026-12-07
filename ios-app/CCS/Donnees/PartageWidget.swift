import Foundation
import WidgetKit

/*
 * Côté appli du widget d'avancement (phase 71) : chaque lecture de `chat.list` (écran Sessions,
 * veille de fond) est gardée dans le groupe d'applis pour le widget, avec une copie des
 * identifiants pour qu'il puisse relire seul toutes les 30 min.
 */

extension SessionWidget {
    init(chat c: ChatOuvert) {
        self.init(cwd: c.cwd, state: c.state, tache: c.progress?.tache,
                  global: c.progress?.global, libelle: c.progress?.libelle ?? "")
    }
}

enum PartageWidget {
    /// Garde les sessions lues et redessine le widget si ce qu'il montre a changé.
    static func publier(_ chats: [ChatOuvert]) {
        let d = WidgetAvancement.depuis(chats.map { SessionWidget(chat: $0) }, maintenant: Date().timeIntervalSince1970)
        let avant = StockWidget.lireDonnees()
        StockWidget.ecrireDonnees(d)
        if WidgetAvancement.aRedessiner(avant: avant, apres: d) {
            WidgetCenter.shared.reloadTimelines(ofKind: WidgetAvancement.genre)
        }
    }

    /// Copie des identifiants (le widget ne lit pas le trousseau de l'appli) ; nil l'efface.
    static func copierConfig(_ i: Identifiants?) {
        let c = i.map { ConfigWidget(serveur: $0.serveur, jeton: $0.jeton, cookies: $0.cookies) }
        if StockWidget.lireConfig() != c { StockWidget.ecrireConfig(c) }
    }

    /// Déconnexion : plus rien de gardé, le widget dit « Ouvre CCS ».
    static func vider() {
        StockWidget.ecrireDonnees(nil)
        StockWidget.ecrireConfig(nil)
        WidgetCenter.shared.reloadTimelines(ofKind: WidgetAvancement.genre)
    }
}
