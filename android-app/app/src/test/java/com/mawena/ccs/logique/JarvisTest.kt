package com.mawena.ccs.logique

import com.mawena.ccs.jarvis.MotEveil
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

class JarvisTest {
    private fun objet(s: String) = Json.parseToJsonElement(s).jsonObject

    @Test
    fun ouvertureCompleteLeSetupDuServeur() {
        val setup = objet("""{"tools":[1],"systemInstruction":{"parts":[{"text":"Tu es Jarvis"}]},"sessionResumption":{}}""")
        val s = objet(Jarvis.ouverture(setup, "gemini-4-live", "jeudi", "p1"))["setup"]!!.jsonObject
        assertEquals("models/gemini-4-live", s["model"]!!.jsonPrimitive.content)
        assertEquals("p1", s["sessionResumption"]!!.jsonObject["handle"]!!.jsonPrimitive.content)
        val parts = s["systemInstruction"]!!.jsonObject["parts"]!!.jsonArray
        assertEquals(listOf("Tu es Jarvis", "Date et heure : jeudi."), parts.map { it.jsonObject["text"]!!.jsonPrimitive.content })
        assertTrue("tools" in s)
        assertTrue(objet(Jarvis.ouverture(setup, "m", "h", null))["setup"]!!.jsonObject["sessionResumption"]!!.jsonObject.isEmpty())
    }

    @Test
    fun ouvertureDepuisUnChatDitLaSession() {
        val setup = objet("""{"systemInstruction":{"parts":[{"text":"Tu es Jarvis"}]}}""")
        val session = SessionJarvis("c1", "Corriger « le bug »\n", "CCS")
        val s = objet(Jarvis.ouverture(setup, "m", "jeudi", null, session))["setup"]!!.jsonObject
        val parts = s["systemInstruction"]!!.jsonObject["parts"]!!.jsonArray.map { it.jsonObject["text"]!!.jsonPrimitive.content }
        assertEquals(3, parts.size)
        assertTrue(parts[1].startsWith("L'utilisateur te parle depuis le chat de la session Claude « Corriger le bug » (projet « CCS »)."))
        assertTrue("session = ici" in parts[1])
        assertEquals("Date et heure : jeudi.", parts[2])
    }

    @Test
    fun iciDevientLIdentifiantDuChat() {
        fun o(args: String) = MessageLive.Outil("1", "ecrire_session", objet(args))
        val session = SessionJarvis("c1", "n", "p", "pc")
        val vise = Jarvis.ici(o("""{"session":"Ici","texte":"t"}"""), session).args
        assertEquals(objet("""{"session":"c1","texte":"t","machine":"pc"}"""), vise)
        assertEquals(objet("""{"session":"c1"}"""), Jarvis.ici(o("""{"session":"cette session"}"""), session.copy(machine = "")).args)
        for (a in listOf("""{"session":"autre"}""", """{"texte":"t"}""")) assertEquals(o(a), Jarvis.ici(o(a), session))
        assertEquals(o("""{"session":"ici"}"""), Jarvis.ici(o("""{"session":"ici"}"""), null))
    }

    @Test
    fun sonEnPetitBoutisme() {
        val a = objet(Jarvis.son(shortArrayOf(1, -2)))["realtimeInput"]!!.jsonObject["audio"]!!.jsonObject
        assertEquals("audio/pcm;rate=16000", a["mimeType"]!!.jsonPrimitive.content)
        assertArrayEquals(byteArrayOf(1, 0, -2, -1), java.util.Base64.getDecoder().decode(a["data"]!!.jsonPrimitive.content))
    }

    @Test
    fun lectureDesMessages() {
        assertEquals(listOf(MessageLive.Pret), Jarvis.lire("""{"setupComplete":{}}"""))
        val m = Jarvis.lire(
            """{"serverContent":{"inputTranscription":{"text":"salut"},"outputTranscription":{"text":"Bonjour"},
               "modelTurn":{"parts":[{"inlineData":{"data":"AQI="}},{"text":"x"}]},"turnComplete":true}}""",
        )
        assertEquals(MessageLive.Moi("salut"), m[0])
        assertEquals(MessageLive.Lui("Bonjour"), m[1])
        assertArrayEquals(byteArrayOf(1, 2), (m[2] as MessageLive.Son).pcm)
        assertEquals(MessageLive.TourFini, m[3])
        val o = Jarvis.lire("""{"toolCall":{"functionCalls":[{"id":"1","name":"afficher","args":{"titre":"t"}},{"id":"2","name":"lister_rappels"}]}}""")
        assertEquals("t", (o[0] as MessageLive.Outil).args["titre"]!!.jsonPrimitive.content)
        assertTrue((o[1] as MessageLive.Outil).args.isEmpty())
        assertEquals(listOf(MessageLive.Reprise("h")), Jarvis.lire("""{"sessionResumptionUpdate":{"resumable":true,"newHandle":"h"}}"""))
        assertEquals(emptyList<MessageLive>(), Jarvis.lire("""{"sessionResumptionUpdate":{"resumable":false}}"""))
        assertEquals(emptyList<MessageLive>(), Jarvis.lire("pas du json"))
        assertEquals(listOf(MessageLive.Interrompu), Jarvis.lire("""{"serverContent":{"interrupted":true}}"""))
    }

    @Test
    fun annonces() {
        assertEquals(AnnonceJarvis("a-1", "Rappel", "le thé"), Jarvis.lireAnnonce(objet("""{"id":"a-1","titre":"Rappel","texte":"le thé"}""")))
        assertNull(Jarvis.lireAnnonce(objet("{}")))
        assertTrue(Jarvis.annonce(AnnonceJarvis("a", "Rappel", "le thé")).contains("[ANNONCE] Rappel. le thé"))
    }

    /** Les vrais modèles, sur une voix de synthèse : reconnu une fois, et jamais dans le silence. */
    @Test
    fun ordresDeLaRadio() {
        fun o(args: String, nom: String = "controler_media") = Jarvis.ordreRadio(MessageLive.Outil("1", nom, objet(args)))
        assertEquals(OrdreRadio.Pause, o("""{"commande":"pause"}"""))
        assertEquals(OrdreRadio.Volume(30), o("""{"commande":"volume","valeur":"30 %"}"""))
        assertEquals(null, o("""{"commande":"pause","appareil":"pixel"}"""))
        assertEquals(null, o("""{"commande":"volume","valeur":"+10"}"""))
        assertEquals(null, o("""{"commande":"suivant"}"""))
        assertEquals(null, o("""{"commande":"pause"}""", "afficher"))
    }

    @Test
    fun pageDeJarvisDansLAppli() {
        fun dedans(u: String?) = Jarvis.dansLaPage(u, "https://jarvis.exemple.fr/")
        assertTrue(dedans("https://jarvis.exemple.fr/x"))
        assertTrue(dedans("https://portier.exemple.fr/connexion"))
        for (u in listOf("https://github.com/", "https://mauvaisexemple.fr/", "http://jarvis.exemple.fr/", "javascript:alert(1)", null)) assertEquals(false, dedans(u))
        // domaine court : jamais tout un « .fr »
        assertEquals(false, Jarvis.dansLaPage("https://autre.fr/", "https://exemple.fr/"))
    }

    @Test
    fun congeRemetEnVeille() {      // mêmes cas que tests/test_conge.py de Jarvis
        for (p in listOf("Merci.", "merci Jarvis", " Non merci, c'est bon.", "OK, merci beaucoup !", "Merci, bonne nuit.", "Arrête de m'écouter.",
            "Jarvis, arrête de m'écouter maintenant", "Tu peux arrêter d'écouter", "Ne m'écoute plus", "Mets-toi en veille", "Au revoir Jarvis",
            "C'est tout, merci", "Tais-toi.")) assertTrue(p, Jarvis.conge(p))
        for (p in listOf("", "Jarvis", "Merci de lancer les tests", "Merci, et lance les tests", "Arrête la session CCS", "Arrête la musique", "C'est bon",
            "Dis-lui merci", "Écoute", "Remercie Awa", "Arrête d'écouter la session CCS")) assertEquals(p, false, Jarvis.conge(p))
    }

    @Test
    fun motDEveil() {
        val octets = javaClass.getResourceAsStream("/hey-jarvis.pcm")!!.readBytes()
        val son = ShortArray(octets.size / 2).also { ByteBuffer.wrap(octets).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(it) }
        MotEveil({ File("src/main/assets/jarvis/$it").readBytes() }).use { mot ->
            val dits = son.toList().chunked(Jarvis.BLOC).filter { it.size == Jarvis.BLOC }.map { mot.ajouter(it.toShortArray()) }
            assertEquals(1, dits.count { it })
            assertTrue(dits.indexOf(true) * 0.08 in 2.0..4.5)
            mot.vider()
            assertEquals(0, (0 until 60).count { mot.ajouter(ShortArray(Jarvis.BLOC)) })
        }
    }

    @Test
    fun motDEveilALaFrancaise() {     // l'ancien modèle seul ne reconnaît pas cette voix
        val octets = javaClass.getResourceAsStream("/hey-jarvis-fr.pcm")!!.readBytes()
        val son = ShortArray(octets.size / 2).also { ByteBuffer.wrap(octets).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(it) }
        MotEveil({ File("src/main/assets/jarvis/$it").readBytes() }).use { mot ->
            assertEquals(1, son.toList().chunked(Jarvis.BLOC).filter { it.size == Jarvis.BLOC }.count { mot.ajouter(it.toShortArray()) })
        }
    }
}
