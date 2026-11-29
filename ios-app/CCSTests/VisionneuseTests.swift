import XCTest
@testable import CCS

final class VisionneuseTests: XCTestCase {
    func testTypeDeVue() {
        XCTAssertEqual(Visionneuse.vue("/a/Photo.JPG"), .image)
        XCTAssertEqual(Visionneuse.vue("clip.mov"), .video)
        XCTAssertEqual(Visionneuse.vue("voix.opus"), .son)
        XCTAssertEqual(Visionneuse.vue("/doc/facture.pdf"), .pdf)
        XCTAssertEqual(Visionneuse.vue("main.swift"), .texte)
        XCTAssertEqual(Visionneuse.vue("notes.md"), .texte)
        XCTAssertEqual(Visionneuse.vue("/p/Makefile"), .texte)
        XCTAssertEqual(Visionneuse.vue(".env"), .texte)
        XCTAssertEqual(Visionneuse.vue("archive.zip"), .fichier)
        XCTAssertEqual(Visionneuse.vue("rapport.docx"), .fichier)
        XCTAssertEqual(Visionneuse.Vue.video.libelle, "Vidéo")
    }

    func testTelechargementEtTaille() {
        XCTAssertTrue(Visionneuse.telechargeAvant(.pdf))
        XCTAssertTrue(Visionneuse.telechargeAvant(.son))
        XCTAssertFalse(Visionneuse.telechargeAvant(.image))
        XCTAssertFalse(Visionneuse.tropGros(nil))
        XCTAssertFalse(Visionneuse.tropGros(Visionneuse.maxVue))
        XCTAssertTrue(Visionneuse.tropGros(Visionneuse.maxVue + 1))
    }

    func testImagesDuFil() {
        let textes = [
            "Voici ![capture](shot.png) et ![](<dossier/b.webp>)",
            "```\n![pas](code.png)\n```\nPuis ![x](https://ex.org/i.gif \"titre\")",
            "Une vidéo ![v](clip.mp4) et encore ![capture](shot.png)",
            "Rien ici",
        ]
        XCTAssertEqual(Visionneuse.imagesDesTextes(textes), ["shot.png", "dossier/b.webp", "https://ex.org/i.gif"])
    }

    func testGalerie() {
        let imgs = ["a.png", "b.png", "c.png"]
        let g = Visionneuse.galerie(imgs, "b.png")
        XCTAssertEqual(g.images, imgs)
        XCTAssertEqual(g.depart, 1)
        let seule = Visionneuse.galerie(imgs, "z.png")
        XCTAssertEqual(seule.images, ["z.png"])
        XCTAssertEqual(seule.depart, 0)
    }

    func testTextesDuFil() {
        let lignes: [LigneFil] = [
            .seul(.toi(ElementFil.MsgToi(cle: "1", texte: "![a](a.png)")), grise: false),
            .groupe([], grise: false),
            .seul(.claude(ElementFil.MsgClaude(cle: "2", texte: "voici ![b](b.png)")), grise: true),
        ]
        XCTAssertEqual(Visionneuse.textesDuFil(lignes), ["![a](a.png)", "voici ![b](b.png)"])
        XCTAssertEqual(Visionneuse.imagesDesTextes(Visionneuse.textesDuFil(lignes)), ["a.png", "b.png"])
    }
}
