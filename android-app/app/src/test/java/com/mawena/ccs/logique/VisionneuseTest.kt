package com.mawena.ccs.logique

import com.mawena.ccs.logique.Visionneuse.Vue
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VisionneuseTest {
    @Test
    fun typeDeVue() {
        assertEquals(Vue.Image, Visionneuse.vue("/a/Photo.JPG"))
        assertEquals(Vue.Video, Visionneuse.vue("clip.mov"))
        assertEquals(Vue.Son, Visionneuse.vue("voix.opus"))
        assertEquals(Vue.Pdf, Visionneuse.vue("/doc/facture.pdf"))
        assertEquals(Vue.Texte, Visionneuse.vue("main.kt"))
        assertEquals(Vue.Texte, Visionneuse.vue("notes.md"))
        assertEquals(Vue.Texte, Visionneuse.vue("/p/Makefile"))
        assertEquals(Vue.Texte, Visionneuse.vue(".env"))
        assertEquals(Vue.Fichier, Visionneuse.vue("archive.zip"))
        assertEquals(Vue.Fichier, Visionneuse.vue("rapport.docx"))
        assertEquals("Vidéo", Vue.Video.libelle)
    }

    @Test
    fun telechargementEtTaille() {
        assertTrue(Visionneuse.telechargeAvant(Vue.Pdf))
        assertTrue(Visionneuse.telechargeAvant(Vue.Son))
        assertFalse(Visionneuse.telechargeAvant(Vue.Image))
        assertFalse(Visionneuse.tropGros(null))
        assertFalse(Visionneuse.tropGros(Visionneuse.MAX_VUE))
        assertTrue(Visionneuse.tropGros(Visionneuse.MAX_VUE + 1))
    }

    @Test
    fun typesMime() {
        assertEquals("image/jpeg", Visionneuse.mime("a.jpeg"))
        assertEquals("application/pdf", Visionneuse.mime("a.pdf"))
        assertEquals("video/mp4", Visionneuse.mime("a.m4v"))
        assertEquals("text/plain", Visionneuse.mime("a.py"))
        assertEquals("application/octet-stream", Visionneuse.mime("a.bin"))
    }

    @Test
    fun imagesDuFil() {
        val textes = listOf(
            "Voici ![capture](shot.png) et ![](<dossier/b.webp>)",
            "```\n![pas](code.png)\n```\nPuis ![x](https://ex.org/i.gif \"titre\")",
            "Une vidéo ![v](clip.mp4) et encore ![capture](shot.png)",
            "Rien ici",
        )
        assertEquals(listOf("shot.png", "dossier/b.webp", "https://ex.org/i.gif"), Visionneuse.imagesDesTextes(textes))
    }

    @Test
    fun galerie() {
        val imgs = listOf("a.png", "b.png", "c.png")
        assertEquals(imgs to 1, Visionneuse.galerie(imgs, "b.png"))
        assertEquals(listOf("z.png") to 0, Visionneuse.galerie(imgs, "z.png"))
    }
}
