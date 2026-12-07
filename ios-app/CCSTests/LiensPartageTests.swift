import XCTest
@testable import CCS

/// Liens de partage en lecture seule (phase 78) : décodage, liens actifs, libellés.
final class LiensPartageTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    func testDecodage() {
        let c = LienCree(json: json("{\"token\":\"t1\",\"url\":\"https://ccs.example/s/t1\",\"expires\":1765200000}"))
        XCTAssertEqual(c.url, "https://ccs.example/s/t1")
        XCTAssertEqual(c.expires, 1765200000)
        let l = ListeLiens(json: json("""
        {"shares":[
          {"token":"t1","conversation":"/p/a.jsonl","title":"","created":1.0,"expires":3000.0,"url":"u1","owner":"x"},
          {"token":"t2","conversation":"/p/b.jsonl","title":"B","created":1.0,"expires":2000.0,"url":"u2"},
          {"token":"t3","title":"C","expires":500.0,"url":"u3"}]}
        """))
        XCTAssertEqual(l.shares.count, 3)
        XCTAssertEqual(LiensPartage.titre(l.shares[0]), "Sans titre")
        XCTAssertEqual(LiensPartage.actifs(l.shares, maintenant: 1000).map(\.token), ["t2", "t1"])
        XCTAssertTrue(LienRevoque(json: json("{\"revoked\":true}")).revoked)
        XCTAssertFalse(LienRevoque(json: .vide).revoked)
    }

    func testLibelles() {
        let paris = TimeZone(identifier: "Europe/Paris")!
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = paris
        let ts = cal.date(from: DateComponents(year: 2026, month: 12, day: 7, hour: 14, minute: 5))!.timeIntervalSince1970
        XCTAssertEqual(LiensPartage.expiration(ts, fuseau: paris), "Expire le 7 décembre 2026 à 14:05")
        XCTAssertEqual(LiensPartage.durees.map(\.heures), [1, 24, 168])
        XCTAssertEqual(LiensPartage.dureeDefaut, 24)
    }
}
