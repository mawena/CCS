import XCTest
@testable import CCS

/// Page de Jarvis dans l'appli : ce qui y reste, ce qui s'ouvre dehors.
final class JarvisTests: XCTestCase {
    private let jarvis = URL(string: "https://jarvis.exemple.fr/")!

    func testAdresse() {
        XCTAssertEqual(AdresseJarvis.valide("https://jarvis.exemple.fr/")?.host, "jarvis.exemple.fr")
        XCTAssertNil(AdresseJarvis.valide("http://jarvis.exemple.fr/"))
        XCTAssertNil(AdresseJarvis.valide(nil))
    }

    func testSessionDUnChat() {
        let s = SessionJarvis(id: "c1", nom: "Corriger", projet: "CCS", machine: "pc")
        let d = SessionJarvis.demande(s, parler: true)
        XCTAssertEqual(d["compact"] as? Bool, true)
        XCTAssertEqual(d["parler"] as? Bool, true)
        XCTAssertEqual(d["session"] as? [String: String], ["id": "c1", "nom": "Corriger", "projet": "CCS", "machine": "pc"])
        // page rechargée : la session revient, l'écoute n'est pas relancée
        XCTAssertNil(SessionJarvis.demande(s, parler: nil)["parler"])
        let fin = SessionJarvis.demande(nil, parler: false)
        XCTAssertEqual(fin["compact"] as? Bool, false)
        XCTAssertTrue(fin["session"] is NSNull)
    }

    func testNavigation() {
        func dedans(_ t: String) -> Bool { return AdresseJarvis.dansLaPage(URL(string: t), jarvis: jarvis) }
        XCTAssertTrue(dedans("https://jarvis.exemple.fr/x"))
        XCTAssertTrue(dedans("https://portier.exemple.fr/connexion"))
        XCTAssertFalse(dedans("https://github.com/"))
        XCTAssertFalse(dedans("https://mauvaisexemple.fr/"))
        XCTAssertFalse(dedans("http://jarvis.exemple.fr/"))
        XCTAssertFalse(dedans("javascript:alert(1)"))
        // domaine court : jamais tout un « .fr »
        XCTAssertFalse(AdresseJarvis.dansLaPage(URL(string: "https://autre.fr"), jarvis: URL(string: "https://exemple.fr")!))
    }
}
