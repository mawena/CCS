package com.mawena.ccs.logique

import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RenommageTest {
    @Test
    fun verification() {
        assertNull(Renommage.verifier("Nouveau projet"))
        assertNull(Renommage.verifier("  site-2  "))
        assertEquals("Donne un nom au dossier.", Renommage.verifier("   "))
        assertNotNull(Renommage.verifier("a/b"))
        assertNotNull(Renommage.verifier("."))
        assertNotNull(Renommage.verifier(".."))
        assertNotNull(Renommage.verifier("x".repeat(121)))
        assertNull(Renommage.verifier("x".repeat(120)))
    }

    @Test
    fun parametres() {
        val p = Renommage.params("/home/c/Work/Ancien", "  Neuf ")
        assertEquals("/home/c/Work/Ancien", p["path"]!!.jsonPrimitive.content)
        assertEquals("Neuf", p["name"]!!.jsonPrimitive.content)
        assertTrue(Renommage.inchange(" Ancien", "Ancien"))
        assertFalse(Renommage.inchange("Neuf", "Ancien"))
    }

    @Test
    fun messages() {
        assertEquals("Un dossier « X » existe déjà à côté.", Renommage.message("invalide", "Un dossier « X » existe déjà à côté."))
        assertTrue(Renommage.message("occupe", null).contains("en cours d'utilisation"))
        assertTrue(Renommage.message("occupe", "  ").contains("ferme"))
        assertEquals("Ce dossier ne peut pas être renommé.", Renommage.message("refuse", ""))
        assertEquals("Renommage impossible.", Renommage.message("autre", null))
        assertEquals("Projet renommé : Neuf", Renommage.reussite("/home/c/Work/Neuf"))
    }
}
