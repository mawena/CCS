import XCTest
@testable import CCS

/// Clé d'API Anthropic de l'accueil : décodage de `apikey.state` et `apikey.test`, réglage du secours.
final class CleApiTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    func testEtatAvecCle() {
        let e = EtatCleApi(json: json("""
        {"name": "api", "label": "API Anthropic", "configured": true, "hint": "…abcd",
         "problem": null, "fallback": true, "console": "https://console.anthropic.com/settings/keys"}
        """))
        XCTAssertEqual(e.name, "api")
        XCTAssertTrue(e.configured)
        XCTAssertEqual(e.hint, "…abcd")
        XCTAssertNil(e.problem)
        XCTAssertTrue(e.fallback)
        XCTAssertEqual(e.console, "https://console.anthropic.com/settings/keys")
        XCTAssertEqual(e.resume, "Clé enregistrée (…abcd), payée au jeton.")
    }

    func testEtatSansCleEtProbleme() {
        let vide = EtatCleApi(json: json(#"{"configured": false, "hint": "", "problem": ""}"#))
        XCTAssertFalse(vide.configured)
        XCTAssertFalse(vide.fallback)
        XCTAssertNil(vide.problem)
        XCTAssertEqual(vide.resume, "Aucune clé : colle une clé créée sur la Console Anthropic.")
        let p = EtatCleApi(json: json(#"{"configured": true, "problem": "Clé refusée par Anthropic."}"#))
        XCTAssertEqual(p.problem, "Clé refusée par Anthropic.")
    }

    func testResultatDuTest() {
        let r = ResultatTestCle(json: json(#"{"ok": true, "text": "Clé valide."}"#))
        XCTAssertTrue(r.ok)
        XCTAssertEqual(r.text, "Clé valide.")
        XCTAssertFalse(ResultatTestCle(json: json("{}")).ok)
    }

    func testReglageDuSecours() {
        let defs = DefReglages.groupes.flatMap { $0.reglages }
        let d = defs.first { $0.chemin == "limit_resume.fallback" }
        XCTAssertEqual(d?.genre, .choix(DefReglages.secours))
        XCTAssertEqual(DefReglages.secours.map { $0.valeur }, ["", "api"])
    }
}
