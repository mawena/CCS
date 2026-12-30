package com.mawena.ccs.reseau

import com.mawena.ccs.donnees.Identifiants
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** Projets et sessions de plusieurs machines à la fois, chacune par sa connexion. */
class ParcSessionsTest {
    private val serveur = MockWebServer()
    private val portee = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val http = OkHttpClient()
    private val ouvertures = java.util.concurrent.ConcurrentLinkedQueue<String>()
    private val prises = java.util.concurrent.ConcurrentHashMap<String, WebSocket>()

    /** Chaque machine rend un projet et un chat à son nom ; `muette` n'est pas autorisée. */
    private inner class Prise(val nom: String) : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: okhttp3.Response) { prises[nom] = webSocket }
        override fun onMessage(webSocket: WebSocket, text: String) {
            val m = CodecRpc.json.parseToJsonElement(text).jsonObject
            val q = m["params"]?.jsonObject?.get("query")?.jsonPrimitive?.content.orEmpty()
            val r = when (m["method"]!!.jsonPrimitive.content) {
                "chat.list" -> """{"chats":[{"chat_id":"c-$nom","cwd":"/x/$nom","state":"ready"}]}"""
                else -> """{"entries":[{"name":"$nom$q","cwd":"/x/$nom","total":1}],"conversations":[]}"""
            }
            webSocket.send("""{"id": ${m["id"]}, "result": $r}""")
        }
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) { webSocket.close(1000, null) }
    }

    @Before
    fun avant() {
        serveur.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                ouvertures.add(request.path!!)
                val m = request.requestUrl!!.queryParameter("machine") ?: "serveur"
                return if (m == "muette") MockResponse().setResponseCode(403) else MockResponse().withWebSocketUpgrade(Prise(m))
            }
        }
        serveur.start()
    }

    @After
    fun apres() {
        portee.cancel()
        serveur.shutdown()
    }

    private fun parc() = ParcSessions(
        portee, { CcsClient(http, portee, fixe = it) },
        { Identifiants(serveur.url("/").toString(), "charles", jeton = "tok") },
    )

    private fun m(id: String, absente: String? = null) = MachineSuivie(Cible("", id), id.ifEmpty { "Ce serveur" }, absente)

    private suspend fun ParcSessions.attendre(f: (List<VueMachine>) -> Boolean) = withTimeout(5_000) { vues.first(f) }

    @Test
    fun chaqueMachineASesProjets() = runBlocking {
        val p = parc()
        p.suivre(listOf(m(""), m("a"), m("muette"), m("eteinte", "hors ligne")))
        val v = p.attendre { l -> l[0].liste != null && l[1].liste != null && l[2].erreur != null }
        assertEquals(listOf("serveur", "a"), v.take(2).map { it.liste!!.projets.single().name })
        assertEquals("c-a", v[1].chats.single().chatId)
        assertEquals("hors ligne", v[3].machine.absente)
        assertFalse(ouvertures.any { "eteinte" in it })
        p.vider()
        assertTrue(p.vues.value.isEmpty())
    }

    @Test
    fun etatEnDirectEtRecherche() = runBlocking {
        val p = parc()
        p.suivre(listOf(m("a")))
        p.attendre { it[0].liste != null }
        prises["a"]!!.send("""{"event":"chat.event","data":{"chat_id":"c-a","event":{"type":"StateChanged","state":"busy"}}}""")
        p.attendre { it[0].chats.single().state == "busy" }
        p.chercher("-x")
        p.attendre { it[0].liste!!.projets.single().name == "a-x" }
        p.vider()
    }

    @Test
    fun fermerGardeLesDonneesEtReouvreAuBesoin() = runBlocking {
        val p = parc()
        p.suivre(listOf(m("a"), m("b")))
        p.attendre { l -> l.all { it.liste != null } }
        p.suivre(listOf(m("b")))          // a retirée, b garde sa connexion
        assertEquals(listOf("b"), p.vues.value.map { it.id })
        assertTrue(p.vues.value.single().connectee)
        p.fermer()
        assertFalse(p.vues.value.single().connectee)
        assertEquals("b", p.vues.value.single().liste!!.projets.single().name)
        p.suivre(listOf(m("b")))
        p.attendre { it[0].connectee }
        assertEquals(3, ouvertures.size)
        p.vider()
    }

    @Test
    fun machinesAMontrer() {
        val connues = listOf(
            Machine(id = "a", name = "A", online = true, tunnel = true),
            Machine(id = "b", name = "B", online = false, tunnel = true),
        )
        assertEquals(listOf("a", "b"), ParcSessions.machines(connues, Cible()).map { it.cible.machine })
        val v = ParcSessions.machines(connues, Cible("cofina", "a"))
        assertEquals(listOf(Cible("cofina"), Cible("cofina", "b")), v.map { it.cible })
        assertEquals("hors ligne", v[1].absente)
    }
}
