import XCTest
@testable import CCS

/// Modèles de chat (phase 75) : décodage de `templates.list` et `templates.start`, résumé, avis.
final class GabaritsTests: XCTestCase {
    private func json(_ t: String) -> JSON { return JSON.lire(t)! }

    func testDecodageDeLaListe() {
        let l = ListeGabarits(json: json("""
        {"templates": [
          {"id": "a1", "name": "Revue", "message": "Relis le diff", "cwd": "~/Work/pro/X", "machine": "lp-home",
           "account": "pro", "options": {"model": "opus", "effort": "high", "rights": "manual", "provider": ""}},
          {"id": "b2", "name": "Vide", "cwd": "~/Work/perso/CCS"}]}
        """))
        XCTAssertEqual(l.templates.count, 2)
        let a = l.templates[0]
        XCTAssertEqual(a.id, "a1")
        XCTAssertEqual(a.name, "Revue")
        XCTAssertEqual(a.message, "Relis le diff")
        XCTAssertEqual(a.machine, "lp-home")
        XCTAssertEqual(a.options.model, "opus")
        XCTAssertEqual(a.options.effort, "high")
        XCTAssertEqual(a.options.rights, "manual")
        let b = l.templates[1]
        XCTAssertEqual(b.message, "")
        XCTAssertEqual(b.machine, "")
        XCTAssertEqual(b.options, OptionsGabarit(json: json("{}")))
        XCTAssertTrue(ListeGabarits(json: json("{}")).templates.isEmpty)
    }

    func testDecodageDuLancement() {
        let loc = GabaritLance(json: json(#"{"chat_id": "c1", "cwd": "/home/x/CCS", "project": "CCS", "machine": "", "local": true, "sent": true}"#))
        XCTAssertEqual(loc.chatId, "c1")
        XCTAssertEqual(loc.project, "CCS")
        XCTAssertEqual(loc.machineCible, "")
        XCTAssertEqual(loc.avis(nom: "Revue"), "« Revue » lancé, message envoyé.")
        let dist = GabaritLance(json: json(#"{"chat_id": "c2", "cwd": "/home/y/X", "project": null, "machine": "m-7", "local": false, "sent": false}"#))
        XCTAssertNil(dist.project)
        XCTAssertEqual(dist.machineCible, "m-7")
        XCTAssertEqual(dist.avis(nom: "Revue"), "« Revue » lancé.")
    }

    func testResumeSurUneLigne() {
        let t = GabaritChat(json: json(#"{"id": "a", "name": "n", "cwd": "~/Work/pro/X", "machine": "lp-home", "account": "pro", "options": {"model": "opus"}}"#))
        XCTAssertEqual(t.resume, "~/Work/pro/X · lp-home · pro · opus")
        XCTAssertEqual(GabaritChat(json: json(#"{"cwd": "~/A"}"#)).resume, "~/A")
    }
}
