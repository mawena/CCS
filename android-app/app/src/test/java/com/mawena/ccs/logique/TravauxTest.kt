package com.mawena.ccs.logique

import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.NoeudTravail
import com.mawena.ccs.reseau.TravauxChat
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Décodage de `chat.works` et fonctions pures du volet « Travaux ». */
class TravauxTest {
    private val reponse = """{"state":"busy","engine":"claude","provider":"anthropic","model":"opus","started":1.5,"cost_usd":0.5,"running":1,
        "agents":[{"id":"t1","name":"Explorer","type":"Explore","background":true,"state":"running","started":2.0,"duration":65,"steps":3,
        "last":"Bash · ls -la","summary":"s","children":[{"id":"t2","name":"Fils","type":"general-purpose","background":false,"state":"done",
        "started":null,"duration":null,"steps":1,"last":"","summary":"","children":[]}]}]}"""

    @Test
    fun decodageRecursif() {
        val t = CodecRpc.json.decodeFromString(TravauxChat.serializer(), reponse)
        assertEquals("busy", t.state)
        assertEquals(0.5, t.costUsd, 0.0)
        assertEquals("t1", t.agents[0].id)
        assertTrue(t.agents[0].background)
        assertEquals("t2", t.agents[0].children[0].id)
        assertNull(t.agents[0].children[0].duration)
    }

    @Test
    fun dureeLisible() {
        assertEquals("", Travaux.duree(null as Double?))
        assertEquals("0 s", Travaux.duree(-3.0))
        assertEquals("42 s", Travaux.duree(42))
        assertEquals("3 min 05", Travaux.duree(185))
        assertEquals("1 h 02", Travaux.duree(3725))
    }

    @Test
    fun comptage() {
        val t = CodecRpc.json.decodeFromString(TravauxChat.serializer(), reponse)
        assertEquals(2 to 1, Travaux.compter(t.agents))
        assertEquals(0 to 0, Travaux.compter(emptyList()))
        assertEquals(listOf(1, 2), Travaux.aplatir(t.agents).map { it.second })
    }

    @Test
    fun libelles() {
        val t = CodecRpc.json.decodeFromString(TravauxChat.serializer(), reponse)
        assertEquals("travaille · opus · 0,50 \$ depuis l'ouverture · 2 sous-agents, 1 en cours", Travaux.faitsRacine(t))
        assertEquals("en cours · 1 min 05 · 3 étapes · de fond", Travaux.faitsNoeud(t.agents[0]))
        assertEquals("Explore", Travaux.typeAffiche(t.agents[0]))
        assertEquals("", Travaux.typeAffiche(t.agents[0].children[0]))
        assertEquals("aucun sous-agent", Travaux.faitsRacine(TravauxChat(model = "")).substringAfterLast(" · "))
        assertEquals("Codex", Travaux.moteur(TravauxChat(engine = "codex")))
        assertEquals("terminé · 1 étape", Travaux.faitsNoeud(NoeudTravail(state = "done", steps = 1)))
    }
}
