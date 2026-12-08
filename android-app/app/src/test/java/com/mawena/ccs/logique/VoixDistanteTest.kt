package com.mawena.ccs.logique

import com.mawena.ccs.logique.VoixDistante.Choix
import com.mawena.ccs.logique.VoixDistante.Raison
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class VoixDistanteTest {
    @Test
    fun choixSelonReglageDemandeEtConnexion() {
        assertEquals(Choix.ELEVENLABS, VoixDistante.choisir(reglage = true, demande = true, connecte = true))
        assertEquals(Choix.REPLI, VoixDistante.choisir(reglage = true, demande = true, connecte = false))
        // réglage coupé : toujours Android, sans message
        assertEquals(Choix.ANDROID, VoixDistante.choisir(reglage = false, demande = true, connecte = true))
        assertEquals(Choix.ANDROID, VoixDistante.choisir(reglage = false, demande = true, connecte = false))
        // lecture automatique (fin de tour) : toujours Android
        assertEquals(Choix.ANDROID, VoixDistante.choisir(reglage = true, demande = false, connecte = true))
        assertEquals(Choix.ANDROID, VoixDistante.choisir(reglage = true, demande = false, connecte = false))
    }

    @Test
    fun texteCourtIntact() {
        assertEquals("Bonjour.", VoixDistante.tronquer("Bonjour."))
        val pile = "a".repeat(VoixDistante.MAX_CARACTERES)
        assertSame(pile, VoixDistante.tronquer(pile))
    }

    @Test
    fun troncatureAuMaximum() {
        val t = VoixDistante.tronquer("x".repeat(6000))
        assertEquals(VoixDistante.MAX_CARACTERES, t.length)
        assertTrue(VoixDistante.tronquer("mot ".repeat(2000)).length <= VoixDistante.MAX_CARACTERES)
    }

    @Test
    fun troncatureEnFinDePhrase() {
        assertEquals("Une phrase. Deux phrases.", VoixDistante.tronquer("Une phrase. Deux phrases. Trois phrases", 30))
        assertEquals("Bonjour à tous !", VoixDistante.tronquer("Bonjour à tous ! Ok", 18))
    }

    @Test
    fun troncatureAuDernierEspace() {
        assertEquals("un deux trois quatre", VoixDistante.tronquer("un deux trois quatre cinq", 23))
    }

    @Test
    fun finDePhraseTropLoinIgnoree() {
        // le point est au début : on coupe au dernier espace plutôt que de perdre presque tout
        assertEquals("A. bbbbbbbbbb cccccccccc", VoixDistante.tronquer("A. bbbbbbbbbb cccccccccc dddd", 26))
        // ni fin de phrase ni espace utile : coupe nette
        assertEquals("abcdefghij", VoixDistante.tronquer("abcdefghijklmnop", 10))
    }

    @Test
    fun pasDeCaractereCoupeEnDeux() {
        val t = VoixDistante.tronquer("abcd" + "😀" + "efgh", 5)
        assertEquals("abcd", t)
        assertTrue(t.none { Character.isSurrogate(it) })
    }

    @Test
    fun parametres() {
        val p = VoixDistante.params("Salut", 4096)
        assertEquals("Salut", p["text"]!!.jsonPrimitive.content)
        assertEquals(4096L, p["offset"]!!.jsonPrimitive.long)
        assertEquals(0L, VoixDistante.params("Salut")["offset"]!!.jsonPrimitive.long)
    }

    @Test
    fun classementDesErreurs() {
        assertEquals(Raison.INDISPONIBLE, VoixDistante.raison("indisponible"))
        assertEquals(Raison.INDISPONIBLE, VoixDistante.raison("introuvable"))
        assertEquals(Raison.QUOTA, VoixDistante.raison("quota"))
        assertEquals(Raison.ECHEC, VoixDistante.raison("echec"))
        assertEquals(Raison.ECHEC, VoixDistante.raison("autre_chose"))
        listOf(null, "hors_ligne", "delai", "refuse", "trop").forEach { assertEquals(Raison.RESEAU, VoixDistante.raison(it)) }
        Raison.entries.forEach { assertTrue(it.message.endsWith("voix d'Android.")) }
    }

    @Test
    fun cacheBorneRetireLePlusVieux() {
        val retires = mutableListOf<String>()
        val c = VoixDistante.Cache<String>(max = 3) { retires += it }
        c.mettre("a", "fa"); c.mettre("b", "fb"); c.mettre("c", "fc")
        assertEquals("fa", c.lire("a"))          // « a » redevient le plus récent
        c.mettre("d", "fd")
        assertEquals(listOf("fb"), retires)
        assertNull(c.lire("b"))
        assertEquals(3, c.taille)
    }

    @Test
    fun cacheRemplacementOublierEtVider() {
        val retires = mutableListOf<String>()
        val c = VoixDistante.Cache<String>(max = 5) { retires += it }
        c.mettre("a", "f1")
        c.mettre("a", "f2")
        assertEquals(listOf("f1"), retires)
        c.mettre("b", "fb")
        c.oublier("a")
        c.oublier("inconnu")
        assertEquals(listOf("f1", "f2"), retires)
        c.vider()
        assertEquals(listOf("f1", "f2", "fb"), retires)
        assertEquals(0, c.taille)
    }

    @Test
    fun cacheParDefautCinqFichiers() {
        val retires = mutableListOf<Int>()
        val c = VoixDistante.Cache<Int> { retires += it }
        (1..7).forEach { c.mettre("t$it", it) }
        assertEquals(listOf(1, 2), retires)
        assertEquals(VoixDistante.CACHE_MAX, c.taille)
    }
}
