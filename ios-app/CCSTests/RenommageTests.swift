import XCTest
@testable import CCS

final class RenommageTests: XCTestCase {
    func testVerification() {
        XCTAssertNil(Renommage.verifier("Nouveau projet"))
        XCTAssertNil(Renommage.verifier("  site-2  "))
        XCTAssertEqual(Renommage.verifier("   "), "Donne un nom au dossier.")
        XCTAssertNotNil(Renommage.verifier("a/b"))
        XCTAssertNotNil(Renommage.verifier("."))
        XCTAssertNotNil(Renommage.verifier(".."))
        XCTAssertNotNil(Renommage.verifier(String(repeating: "x", count: 121)))
        XCTAssertNil(Renommage.verifier(String(repeating: "x", count: 120)))
    }

    func testParametres() {
        let p = Renommage.params("/home/c/Work/Ancien", "  Neuf ")
        XCTAssertEqual(p["path"], .chaine("/home/c/Work/Ancien"))
        XCTAssertEqual(p["name"], .chaine("Neuf"))
        XCTAssertTrue(Renommage.inchange(" Ancien", "Ancien"))
        XCTAssertFalse(Renommage.inchange("Neuf", "Ancien"))
    }

    func testMessages() {
        XCTAssertEqual(Renommage.message("invalide", "Un dossier « X » existe déjà à côté."), "Un dossier « X » existe déjà à côté.")
        XCTAssertTrue(Renommage.message("occupe", nil).contains("en cours d'utilisation"))
        XCTAssertTrue(Renommage.message("occupe", "  ").contains("ferme"))
        XCTAssertEqual(Renommage.message("refuse", ""), "Ce dossier ne peut pas être renommé.")
        XCTAssertEqual(Renommage.message("autre", nil), "Renommage impossible.")
        XCTAssertEqual(Renommage.reussite("/home/c/Work/Neuf"), "Projet renommé : Neuf")
    }
}
