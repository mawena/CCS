import XCTest
@testable import CCS

/// Tableau des connexions (phase 104) : décodage de `connections.board` et libellés.
final class ConnexionsTests: XCTestCase {
    private let t0 = 1_000_000.0

    private let exemple = """
    {"board": {"at": 1000000, "providers": ["Mistral", "Groq"],
      "machines": [
        {"id": "vps", "claude": {"state": "ok", "account": "a@b.c", "expires": 1432800},
         "codex": {"state": "ok", "refreshed": 992800}, "keys": {"Mistral": true, "Groq": false}, "profiles": 2},
        {"id": "lp-home", "claude": {"state": "dead", "account": "", "expires": null},
         "codex": {"state": "absent", "refreshed": null}, "keys": {}, "profiles": 0}],
      "unreachable": [{"id": "pixel", "why": "hors ligne"}],
      "alerts": [{"level": "error", "machine": "lp-home", "kind": "claude", "text": "Claude morte sur lp-home"}]}}
    """

    private func lire(_ t: String) -> ReponseConnexions {
        return ReponseConnexions(json: JSON.lire(t)!)
    }

    func testDecodeLeTableau() throws {
        let b = try XCTUnwrap(lire(exemple).board)
        XCTAssertEqual(b.machines.count, 2)
        XCTAssertEqual(b.machines[0].claudeCompte, "a@b.c")
        XCTAssertEqual(b.machines[0].cles["Groq"], false)
        XCTAssertNil(b.machines[1].claudeExpire)
        XCTAssertEqual(b.unreachable.first?.id, "pixel")
        XCTAssertEqual(b.alerts.first?.level, "error")
        XCTAssertEqual(b.providers, ["Mistral", "Groq"])
    }

    func testPasDeReleve() {
        XCTAssertNil(lire(#"{"board": null}"#).board)
        XCTAssertNil(lire("{}").board)
        XCTAssertNotNil(lire(#"{"board": {}}"#).board)
    }

    func testLibellesEtNiveaux() {
        XCTAssertEqual(Connexions.libelle("ok"), "connecté")
        XCTAssertEqual(Connexions.libelle("dead"), "morte")
        XCTAssertEqual(Connexions.libelle("absent"), "absent")
        XCTAssertEqual(Connexions.libelle("unreachable"), "injoignable")
        XCTAssertEqual(Connexions.libelle(""), "?")
        XCTAssertEqual(Connexions.niveau("ok"), .bon)
        XCTAssertEqual(Connexions.niveau("dead"), .erreur)
        XCTAssertEqual(Connexions.niveau("absent"), .neutre)
    }

    func testExpiration() {
        XCTAssertEqual(Connexions.expire(nil, maintenant: t0), "")
        XCTAssertEqual(Connexions.expire(t0 - 3 * 86400, maintenant: t0), "expirée")
        XCTAssertEqual(Connexions.expire(t0 + 3600, maintenant: t0), "expire aujourd'hui")
        XCTAssertEqual(Connexions.expire(t0 + 5 * 86400, maintenant: t0), "expire dans 5 j")
    }

    func testDetailsEtDescription() throws {
        let b = try XCTUnwrap(lire(exemple).board)
        let vps = b.machines[0]
        XCTAssertEqual(Connexions.detailClaude(vps, maintenant: t0), "a@b.c · expire dans 5 j")
        XCTAssertEqual(Connexions.detailCodex(vps, maintenant: t0), "renouvelée il y a 2 h")
        XCTAssertEqual(Connexions.detailCodex(b.machines[1], maintenant: t0), "")
        let d = Connexions.description(vps, fournisseurs: b.providers, maintenant: t0)
        XCTAssertTrue(d.contains("Claude connecté, a@b.c · expire dans 5 j"))
        XCTAssertTrue(d.contains("clé Mistral présente"))
        XCTAssertTrue(d.contains("clé Groq absente"))
    }
}
