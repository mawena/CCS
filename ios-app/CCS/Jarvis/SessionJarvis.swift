import Foundation

/// Session du chat d'où l'on parle à Jarvis (mêmes champs que la version web).
struct SessionJarvis: Equatable {
    let id: String
    let nom: String
    let projet: String
    var machine: String = ""

    /**
     * Ce que la page de Jarvis reçoit par `window.jarvisContexte` : le même objet que le message
     * `ccs` de la version web. Sans session, le panneau est fermé et la conversation s'arrête ;
     * `parler` absent (page rechargée) ne touche pas à l'écoute.
     */
    static func demande(_ session: SessionJarvis?, parler: Bool?) -> [String: Any] {
        var d: [String: Any] = ["compact": session != nil, "session": NSNull()]
        if let s = session {
            d["session"] = ["id": s.id, "nom": s.nom, "projet": s.projet, "machine": s.machine]
        }
        if let parler { d["parler"] = parler }
        return d
    }
}
