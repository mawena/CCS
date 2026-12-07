package com.mawena.ccs.logique

import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Test

class ExportTest {
    @Test
    fun parametres() {
        val p = Export.params("/home/c/.claude/projects/x/abc.jsonl", Export.Format.Pdf, 1_048_576)
        assertEquals("/home/c/.claude/projects/x/abc.jsonl", p["path"]!!.jsonPrimitive.content)
        assertEquals("pdf", p["format"]!!.jsonPrimitive.content)
        assertEquals(1_048_576L, p["offset"]!!.jsonPrimitive.long)
        val md = Export.params("/a.jsonl", Export.Format.Markdown)
        assertEquals("md", md["format"]!!.jsonPrimitive.content)
        assertEquals(0L, md["offset"]!!.jsonPrimitive.long)
    }

    @Test
    fun nomDuFichier() {
        assertEquals("Mon titre.md", Export.nomFichier("Mon titre.md", "autre", Export.Format.Markdown))
        assertEquals("Mon titre.pdf", Export.nomFichier(null, "Mon titre", Export.Format.Pdf))
        assertEquals("Mon titre.pdf", Export.nomFichier("  ", "Mon titre", Export.Format.Pdf))
        assertEquals("Rapport.pdf", Export.nomFichier("Rapport.PDF", "", Export.Format.Pdf))
        assertEquals("a_b _ c.md", Export.nomFichier(null, "a/b : c", Export.Format.Markdown))
        assertEquals("fin.pdf", Export.nomFichier("../../fin.pdf", "x", Export.Format.Pdf))
        assertEquals("conversation.md", Export.nomFichier(null, "   ", Export.Format.Markdown))
        assertEquals("conversation.pdf", Export.nomFichier(".pdf", "", Export.Format.Pdf))
        assertEquals("notes.md.pdf", Export.nomFichier("notes.md", "", Export.Format.Pdf))
        assertEquals("x".repeat(120) + ".md", Export.nomFichier(null, "x".repeat(300), Export.Format.Markdown))
    }

    @Test
    fun typeMime() {
        assertEquals("application/pdf", Export.mime("application/pdf", Export.Format.Pdf))
        assertEquals("text/markdown", Export.mime(null, Export.Format.Markdown))
        assertEquals("application/pdf", Export.mime("", Export.Format.Pdf))
        assertEquals("text/markdown; charset=utf-8", Export.mime("text/markdown; charset=utf-8", Export.Format.Markdown))
    }

    @Test
    fun messages() {
        assertEquals("Le PDF n'a pas pu être fait.", Export.message("echec", "Le PDF n'a pas pu être fait."))
        assertEquals("Conversation introuvable.", Export.message("introuvable", null))
        assertEquals("Export indisponible sur le serveur.", Export.message("indisponible", "  "))
        assertEquals("Export impossible.", Export.message("autre", null))
    }
}
