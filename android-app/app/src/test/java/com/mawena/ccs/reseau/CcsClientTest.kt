package com.mawena.ccs.reseau

import com.mawena.ccs.donnees.Identifiants
import com.mawena.ccs.donnees.Preferences
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import okhttp3.OkHttpClient
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** Faux serveur : répond `{"echo": méthode}` à chaque appel et pousse un événement à l'ouverture. */
class CcsClientTest {
    private val serveur = MockWebServer()
    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val http = OkHttpClient()

    /** Répond à la fermeture, sinon MockWebServer attend en vain à l'arrêt. */
    private open class Poli : WebSocketListener() {
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(1000, null)
        }
    }

    private val faux = object : Poli() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            webSocket.send("""{"event": "notice", "data": {"texte": "bonjour"}}""")
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            val m = CodecRpc.json.parseToJsonElement(text).jsonObject
            val id = m["id"]!!.jsonPrimitive.long
            val methode = m["method"]!!.jsonPrimitive.content
            if (methode == "boum") {
                webSocket.send("""{"id": $id, "error": {"code": "invalide", "message": "Non."}}""")
            } else {
                webSocket.send("""{"id": $id, "result": {"echo": "$methode"}}""")
            }
        }
    }

    @Before
    fun avant() = serveur.start()

    @After
    fun apres() {
        portee.cancel()
        serveur.shutdown()
    }

    private fun identifiants() = Identifiants(serveur.url("/").toString(), "charles", jeton = "tok")

    @Test
    fun appelsEvenementsEtJeton() = runBlocking {
        serveur.enqueue(MockResponse().withWebSocketUpgrade(faux))
        val client = CcsClient(http, portee)
        val evenement = async(start = CoroutineStart.UNDISPATCHED) { withTimeout(5_000) { client.evenements("notice").first() } }
        client.demarrer(identifiants())
        // L'appel part dès l'ouverture, même lancé avant.
        val r = withTimeout(5_000) { client.appeler("accounts.cards") }
        assertEquals("accounts.cards", r.jsonObject["echo"]!!.jsonPrimitive.content)
        assertEquals("bonjour", evenement.await()["texte"]!!.jsonPrimitive.content)
        assertEquals(EtatConnexion.Connecte, client.etat.value)
        val requete = serveur.takeRequest()
        assertEquals("/api/ws?protocol=1", requete.path)
        assertEquals("Bearer tok", requete.getHeader("Authorization"))
        val e = runCatching { client.appeler("boum") }.exceptionOrNull() as RpcException
        assertEquals("invalide", e.code)
        client.arreter()
    }

    @Test
    fun jetonRefuseArreteLaConnexion() = runBlocking {
        serveur.enqueue(MockResponse().setResponseCode(401))
        val client = CcsClient(http, portee)
        client.demarrer(identifiants())
        val etat = withTimeout(5_000) { client.etat.first { it is EtatConnexion.Refuse } }
        assertTrue(etat is EtatConnexion.Refuse)
        val e = runCatching { client.appeler("accounts.cards") }.exceptionOrNull() as RpcException
        assertEquals("refuse", e.code)
    }

    @Test
    fun reconnexionApresCoupure() = runBlocking {
        serveur.enqueue(MockResponse().setResponseCode(502))
        serveur.enqueue(MockResponse().withWebSocketUpgrade(faux))
        val client = CcsClient(http, portee, attenteMinMs = 300, attenteMaxMs = 600)
        client.demarrer(identifiants())
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.HorsLigne } }
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Connecte } }
        val r = withTimeout(5_000) { client.appeler("sessions.list") }
        assertEquals("sessions.list", r.jsonObject["echo"]!!.jsonPrimitive.content)
        client.arreter()
    }

    private class PrefsMemoire : Preferences {
        val valeurs = HashMap<String, String>()
        override fun lire(cle: String) = valeurs[cle]
        override fun ecrire(cle: String, valeur: String?) {
            if (valeur == null) valeurs.remove(cle) else valeurs[cle] = valeur
        }
    }

    @Test
    fun machineGardeeDansLesPreferences() {
        val prefs = PrefsMemoire()
        val client = CcsClient(http, portee, prefs = prefs)
        assertEquals("", client.machine.value)
        assertEquals(CcsClient.CE_SERVEUR, client.nomMachine)
        client.changerMachine("lp-work", "PC du bureau")
        assertEquals("lp-work", CcsClient(http, portee, prefs = prefs).machine.value)
        assertEquals("PC du bureau", CcsClient(http, portee, prefs = prefs).nomMachine)
        client.changerMachine("", "")
        assertEquals("", CcsClient(http, portee, prefs = prefs).machine.value)
        assertTrue(prefs.valeurs.isEmpty())
    }

    @Test
    fun changerDeMachineRejetteEtReconnecte() = runBlocking {
        serveur.enqueue(MockResponse().withWebSocketUpgrade(Poli()))   // ne répond jamais
        serveur.enqueue(MockResponse().withWebSocketUpgrade(faux))
        val client = CcsClient(http, portee, prefs = PrefsMemoire())
        client.demarrer(identifiants())
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Connecte } }
        assertEquals("/api/ws?protocol=1", serveur.takeRequest().path)
        val enAttente = async { runCatching { client.appeler("lent") }.exceptionOrNull() }
        kotlinx.coroutines.delay(300)     // l'appel est parti sur la première connexion
        client.changerMachine("lp-work")
        val e = withTimeout(5_000) { enAttente.await() } as RpcException
        assertEquals("hors_ligne", e.code)
        assertEquals("/api/ws?protocol=1&machine=lp-work", withTimeout(5_000) { serveur.takeRequest().path })
        val r = withTimeout(5_000) { client.appeler("sessions.list") }
        assertEquals("sessions.list", r.jsonObject["echo"]!!.jsonPrimitive.content)
        client.arreter()
    }

    @Test
    fun compteRegardeJamaisGarde() {
        val prefs = PrefsMemoire()
        val client = CcsClient(http, portee, prefs = prefs)
        client.changerMachine("pc", "PC", partagee = true)
        assertEquals(Cible("", "pc", true), CcsClient(http, portee, prefs = prefs).cible.value)
        val avant = HashMap(prefs.valeurs)
        client.changerCompte("cofina")
        assertEquals(Cible("cofina"), client.cible.value)
        client.changerMachine("sien", "Son PC")
        assertEquals("Son PC", client.nomMachine)
        assertEquals(avant, prefs.valeurs)
        client.changerCompte("")
        assertEquals(Cible("", "pc", true), client.cible.value)
        assertEquals("PC", client.nomMachine)
    }

    @Test
    fun autreCompteRienDePersonnel() = runBlocking {
        val bavard = object : Poli() {
            override fun onMessage(webSocket: WebSocket, text: String) {
                webSocket.send("""{"event": "root.request", "data": {"n": "root"}}""")
                webSocket.send("""{"event": "coffre.demande", "data": {"n": "coffre"}}""")
                webSocket.send("""{"event": "notice", "data": {"n": "ok"}}""")
                faux.onMessage(webSocket, text)
            }
        }
        serveur.enqueue(MockResponse().withWebSocketUpgrade(bavard))
        val client = CcsClient(http, portee)
        client.changerCompte("cofina")
        val recus = java.util.concurrent.ConcurrentLinkedQueue<String>()
        val ecoute = async(Dispatchers.IO, start = CoroutineStart.UNDISPATCHED) { client.evenements.collect { recus.add(it.nom) } }
        client.demarrer(identifiants())
        for (m in listOf("jarvis.live", "root.status", "audio.report", "coffre.etat")) {
            assertEquals("reserve", (runCatching { client.appeler(m) }.exceptionOrNull() as RpcException).code)
        }
        withTimeout(5_000) { client.appeler("chat.list") }
        assertEquals("/api/ws?protocol=1&as=cofina", serveur.takeRequest().path)
        kotlinx.coroutines.delay(200)
        assertEquals(listOf("notice"), recus.toList())
        ecoute.cancel()
        client.arreter()
    }

    @Test
    fun compteInterditRameneAuSien() = runBlocking {
        serveur.enqueue(MockResponse().setResponseCode(403))
        serveur.enqueue(MockResponse().setResponseCode(403))
        serveur.enqueue(MockResponse().withWebSocketUpgrade(faux))
        val prefs = PrefsMemoire()
        val client = CcsClient(http, portee, prefs = prefs)
        client.changerMachine("pc", "PC", partagee = true)
        client.changerCompte("cofina")
        client.demarrer(identifiants())
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Connecte } }
        assertEquals(Cible(), client.cible.value)
        assertEquals("/api/ws?protocol=1&as=cofina", serveur.takeRequest().path)
        assertEquals("/api/ws?protocol=1&machine=pc&shared=1", serveur.takeRequest().path)
        assertEquals("/api/ws?protocol=1", serveur.takeRequest().path)
        assertTrue(prefs.valeurs.isEmpty())
        client.arreter()
    }

    @Test
    fun connexionFixeInterditeResteRefusee() = runBlocking {
        serveur.enqueue(MockResponse().setResponseCode(403))
        val client = CcsClient(http, portee, fixe = Cible("cofina", "pc"))
        client.demarrer(identifiants())
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Refuse } }
        assertEquals(Cible("cofina", "pc"), client.cible.value)
    }

    @Test
    fun machineInjoignableRetentePlusTard() = runBlocking {
        val ferme = object : Poli() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.close(CcsClient.MACHINE_INJOIGNABLE, "lp-work est hors ligne.")
            }
        }
        serveur.enqueue(MockResponse().withWebSocketUpgrade(ferme))
        serveur.enqueue(MockResponse().withWebSocketUpgrade(faux))
        val prefs = PrefsMemoire().apply { valeurs["machine"] = "lp-work" }
        val client = CcsClient(http, portee, attenteMinMs = 300, attenteMaxMs = 600, prefs = prefs)
        client.demarrer(identifiants())
        val etat = withTimeout(5_000) { client.etat.first { it is EtatConnexion.HorsLigne } } as EtatConnexion.HorsLigne
        assertTrue(etat.machineInjoignable)
        assertEquals("lp-work est hors ligne.", etat.raison)
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Connecte } }
        assertEquals("/api/ws?protocol=1&machine=lp-work", serveur.takeRequest().path)
        assertEquals("/api/ws?protocol=1&machine=lp-work", serveur.takeRequest().path)
        client.arreter()
    }

    @Test
    fun descriptionDesMachines() {
        val l = CodecRpc.json.decodeFromString(
            ListeMachines.serializer(),
            """{"machines": [{"id": "vps", "name": "VPS", "online": true, "local": true},
               {"id": "lp-work", "name": "PC", "online": true, "cores": 8, "load": 1.5, "tunnel": true, "mem_used": 1.5e9},
               {"id": "portable", "online": false, "cores": null}]}""",
        )
        assertEquals(listOf("lp-work", "portable"), l.autres.map { it.id })
        assertEquals("en ligne · charge 1.5 sur 8 cœurs", l.autres[0].description)
        assertTrue(l.autres[0].choisissable)
        assertEquals("hors ligne", l.autres[1].description)
        assertEquals("portable", l.autres[1].nom)
        assertTrue(!l.autres[1].choisissable)
    }

    @Test
    fun delaiDepasse() = runBlocking {
        serveur.enqueue(MockResponse().withWebSocketUpgrade(Poli()))
        val client = CcsClient(http, portee)
        client.demarrer(identifiants())
        withTimeout(5_000) { client.etat.first { it is EtatConnexion.Connecte } }
        val e = runCatching { client.appeler("lent", delaiMs = 200) }.exceptionOrNull() as RpcException
        assertEquals("delai", e.code)
        client.arreter()
    }
}
