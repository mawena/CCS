import XCTest
@testable import CCS

final class ImagesJointesTests: XCTestCase {
    func testLectureDeLaReponse() {
        let png = Data([0x89, 0x50, 0x4E, 0x47]).base64EncodedString()
        let jpg = Data([0xFF, 0xD8, 0xFF]).base64EncodedString()
        let j = JSON.lire(#"{"images": [{"media_type": "image/png", "data": "\#(png)"}, {"media_type": "IMAGE/JPEG", "data": "\#(jpg)"}, {"data": "\#(png)"}]}"#) ?? .vide
        let r = ImagesJointes(json: j)
        XCTAssertEqual(r.pieces.count, 3)
        XCTAssertEqual(r.pieces[0], ImagesJointes.Piece(typeMedia: "image/png", donnees: Data([0x89, 0x50, 0x4E, 0x47])))
        XCTAssertEqual(r.pieces[1].typeMedia, "image/jpeg")
        XCTAssertEqual(r.pieces[1].donnees, Data([0xFF, 0xD8, 0xFF]))
        XCTAssertEqual(r.pieces[2].typeMedia, "image/png")          // type absent : png par défaut
    }

    func testEntreesRefusees() {
        let ok = Data([1, 2, 3]).base64EncodedString()
        let j = JSON.lire(#"{"images": [{"media_type": "application/pdf", "data": "\#(ok)"}, {"media_type": "image/png", "data": ""}, {"media_type": "image/png", "data": "@@@"}, {"media_type": "image/png"}, "texte", null, {"media_type": "image/gif", "data": "\#(ok)"}]}"#) ?? .vide
        let r = ImagesJointes(json: j)
        XCTAssertEqual(r.pieces.map { $0.typeMedia }, ["image/gif"])
    }

    func testReponseVideOuSansListe() {
        XCTAssertTrue(ImagesJointes(json: .vide).pieces.isEmpty)
        XCTAssertTrue(ImagesJointes(json: JSON.lire(#"{"images": []}"#) ?? .vide).pieces.isEmpty)
        XCTAssertTrue(ImagesJointes(json: JSON.lire(#"{"images": "non"}"#) ?? .vide).pieces.isEmpty)
    }

    func testCinqAuPlus() {
        let b = Data([7]).base64EncodedString()
        let une = #"{"media_type": "image/png", "data": "\#(b)"}"#
        let j = JSON.lire(#"{"images": ["# + Array(repeating: une, count: 7).joined(separator: ",") + "]}") ?? .vide
        XCTAssertEqual(ImagesJointes(json: j).pieces.count, ImagesJointes.maximum)
    }

    func testRythmeDesEssais() {
        XCTAssertEqual(ImagesJointes.essais(recent: true), 4)
        XCTAssertEqual(ImagesJointes.essais(recent: false), 1)
        XCTAssertEqual(ImagesJointes.attente(avant: 0), 0)
        XCTAssertEqual(ImagesJointes.attente(avant: 1), 1.5)
        XCTAssertEqual(ImagesJointes.attente(avant: 3), 4.5)
        XCTAssertFalse(ImagesJointes.recent(cle: "h3-abc"))
        XCTAssertTrue(ImagesJointes.recent(cle: "u12"))
    }
}
