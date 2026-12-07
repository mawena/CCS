package com.mawena.ccs.logique

import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.ImageJointe
import com.mawena.ccs.reseau.ImagesMessage
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test
import java.util.Base64

class ImagesJointesTest {
    private fun b64(vararg o: Int) = Base64.getEncoder().encodeToString(ByteArray(o.size) { o[it].toByte() })

    @Test
    fun reponseDuPont() {
        val r = CodecRpc.json.decodeFromString(
            ImagesMessage.serializer(),
            """{"images":[{"media_type":"image/png","data":"${b64(1, 2, 3)}","extra":1},
               {"media_type":"text/plain","data":"${b64(9)}"},
               {"media_type":"image/jpeg","data":"!!pas du base64!!"},
               {"media_type":"image/webp","data":""},
               {"media_type":"image/gif","data":"${b64(4)}"}]}""",
        )
        assertEquals(5, r.images.size)
        assertEquals("image/png", r.images[0].mediaType)
        val o = ImagesJointes.octets(r)
        assertEquals(2, o.size)
        assertArrayEquals(byteArrayOf(1, 2, 3), o[0])
        assertArrayEquals(byteArrayOf(4), o[1])
        assertEquals(emptyList<ByteArray>(), ImagesJointes.octets(CodecRpc.json.decodeFromString(ImagesMessage.serializer(), "{}")))
    }

    @Test
    fun cinqAuPlus() {
        val r = ImagesMessage(List(8) { ImageJointe("image/png", b64(it)) })
        assertEquals(ImagesJointes.MAX, ImagesJointes.octets(r).size)
    }

    @Test
    fun sousEchantillonnage() {
        // vignette : le petit côté reste au moins égal à la cible
        assertEquals(1, ImagesJointes.echantillon(200, 200, 216))
        assertEquals(8, ImagesJointes.echantillon(4000, 3000, 216))
        assertEquals(16, ImagesJointes.echantillon(4000, 3000, 180))
        // grand : le grand côté ne dépasse pas la cible
        assertEquals(4, ImagesJointes.echantillon(4000, 3000, 1600, couvrir = false))
        assertEquals(1, ImagesJointes.echantillon(1200, 800, 1600, couvrir = false))
        assertEquals(1, ImagesJointes.echantillon(0, 10, 72))
    }

    @Test
    fun cacheBorneEnOctets() {
        val c = CacheImages(maxOctets = 10)
        c.mettre("a", listOf(ByteArray(4)))
        c.mettre("b", listOf(ByteArray(3), ByteArray(1)))
        assertEquals(8, c.octets)
        c.lire("a")                                     // « a » relu : « b » est le plus ancien
        c.mettre("c", listOf(ByteArray(5)))
        assertNull(c.lire("b"))
        assertEquals(2, c.nombre)
        assertEquals(9, c.octets)
        c.mettre("d", listOf(ByteArray(11)))           // trop gros : pas gardé
        assertNull(c.lire("d"))
        c.mettre("c", listOf(ByteArray(2)))             // remplacé
        assertEquals(6, c.octets)
        c.mettre("e", emptyList())
        assertNull(c.lire("e"))
    }

    @Test
    fun chargerPuisCache() = runBlocking {
        val c = CacheImages()
        var appels = 0
        val chemins = ArrayList<String>()
        val appel: suspend (String) -> ImagesMessage = { p ->
            appels++; chemins += p
            ImagesMessage(listOf(ImageJointe("image/png", b64(7))))
        }
        val a = ImagesJointes.charger("u1", false, c, { "/j.jsonl" }, appel)!!
        assertArrayEquals(byteArrayOf(7), a.single())
        val b = ImagesJointes.charger("u1", false, c, { "/j.jsonl" }, appel)
        assertSame(a, b)
        assertEquals(1, appels)
        assertEquals(listOf("/j.jsonl"), chemins)
        assertNull(ImagesJointes.charger("", false, c, { "/j.jsonl" }, appel))
    }

    @Test
    fun messageFraisReessaye() = runBlocking {
        val pauses = ArrayList<Long>()
        var n = 0
        val r = ImagesJointes.charger("u2", true, CacheImages(), { "/j" }, {
            n++
            if (n < 3) ImagesMessage() else ImagesMessage(listOf(ImageJointe("image/png", b64(1))))
        }, pause = { pauses += it })
        assertEquals(1, r!!.size)
        assertEquals(3, n)
        assertEquals(listOf(1500L, 3000L), pauses)
    }

    @Test
    fun echecGardeLeCompte() = runBlocking {
        val pauses = ArrayList<Long>()
        var n = 0
        val c = CacheImages()
        // erreurs du pont (méthode inconnue d'un vieux pont…) : null, rien en cache
        assertNull(ImagesJointes.charger("u3", true, c, { "/j" }, { n++; throw IllegalStateException("inconnue") }, pause = { pauses += it }))
        assertEquals(ImagesJointes.ESSAIS_FRAIS, n)
        assertEquals(listOf(1500L, 3000L, 4500L), pauses)
        assertEquals(0, c.nombre)
        // historique : un seul essai ; sans chemin de journal, pas d'appel
        n = 0
        assertNull(ImagesJointes.charger("u4", false, c, { "/j" }, { n++; ImagesMessage() }))
        assertEquals(1, n)
        assertNull(ImagesJointes.charger("u5", false, c, { null }, { n++; ImagesMessage() }))
        assertEquals(1, n)
    }
}
