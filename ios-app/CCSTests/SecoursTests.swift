import XCTest
@testable import CCS

/// Chaîne de secours de l'accueil : décodage de `fallback.state`, libellés, réordonnancement, badge du chat.
final class SecoursTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    private let exemple = """
    {"enabled": true, "chain": [
      {"link": "openrouter-free", "name": "openrouter-free", "label": "OpenRouter (gratuit)", "free": true, "state": "pret", "until": null},
      {"link": "groq", "name": "groq", "label": "Groq", "free": true, "state": "epuise", "until": 3600},
      {"link": "api", "name": "api-2", "label": "API Anthropic", "free": false, "state": "sans_cle", "until": null}],
     "choices": [{"name": "openrouter-free", "label": "OpenRouter (gratuit)", "free": true},
      {"name": "gemini", "label": "Gemini", "free": true}, {"name": "api", "label": "API Anthropic", "free": false}]}
    """

    func testEtatDuSecours() {
        let e = EtatSecours(json: json(exemple))
        XCTAssertTrue(e.enabled)
        XCTAssertEqual(e.liens, ["openrouter-free", "groq", "api"])
        XCTAssertEqual(e.chain[2].name, "api-2")
        XCTAssertFalse(e.chain[2].free)
        XCTAssertNil(e.chain[0].until)
        XCTAssertEqual(e.chain[1].until, 3600)
        XCTAssertEqual(e.choices.count, 3)
        XCTAssertEqual(e.ajoutables.map(\.name), ["gemini"])
        let vide = EtatSecours(json: json(#"{"enabled": false, "chain": []}"#))
        XCTAssertFalse(vide.enabled)
        XCTAssertTrue(vide.chain.isEmpty)
        XCTAssertTrue(vide.choices.isEmpty)
    }

    func testLibellesDesEtats() {
        let e = EtatSecours(json: json(exemple))
        let utc = TimeZone(identifier: "UTC")!
        XCTAssertEqual(e.chain[0].etat(fuseau: utc), "prêt")
        XCTAssertEqual(e.chain[1].etat(fuseau: utc), "épuisé jusqu'à 01:00")
        XCTAssertEqual(e.chain[1].etat(fuseau: TimeZone(identifier: "Europe/Paris")!), "épuisé jusqu'à 02:00")
        XCTAssertEqual(e.chain[2].etat(fuseau: utc), "sans clé")
        XCTAssertEqual(MaillonSecours(json: json(#"{"state": "epuise"}"#)).etat(fuseau: utc), "épuisé")
    }

    func testReordonnerLaChaine() {
        let l = ["a", "b", "c"]
        XCTAssertEqual(Secours.deplacer(l, 1, -1), ["b", "a", "c"])
        XCTAssertEqual(Secours.deplacer(l, 1, 1), ["a", "c", "b"])
        XCTAssertEqual(Secours.deplacer(l, 0, -1), l)
        XCTAssertEqual(Secours.deplacer(l, 2, 1), l)
        XCTAssertEqual(Secours.retirer(l, 1), ["a", "c"])
        XCTAssertEqual(Secours.retirer(l, 5), l)
    }

    func testBadgeDuChat() {
        XCTAssertEqual(Secours.badge("groq", gratuit: true), "Secours : groq (gratuit)")
        XCTAssertEqual(Secours.badge("api", gratuit: false), "Secours : api (facturé)")
        XCTAssertNil(Secours.badge(nil, gratuit: true))
        XCTAssertNil(Secours.badge("", gratuit: true))
    }
}
