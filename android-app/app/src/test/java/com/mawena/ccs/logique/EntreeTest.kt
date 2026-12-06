package com.mawena.ccs.logique

import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.ListeEntree
import com.mawena.ccs.reseau.MachineEntree
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class EntreeTest {
    private fun m(device: String, label: String = "", clavier: Boolean = true, souris: Boolean = true, age: Double = 0.0) =
        MachineEntree(device = device, label = label, keyboard = clavier, mouse = souris, age = age)

    @Test
    fun decodageInputList() {
        val l = CodecRpc.json.decodeFromString(ListeEntree.serializer(), """
            {"devices":[
              {"device":"pc-bureau","label":"PC bureau","system":"linux","keyboard":true,"mouse":false,"age":3.5,"inconnu":1},
              {"device":"vps"}
            ]}
        """.trimIndent())
        assertEquals(2, l.devices.size)
        val pc = l.devices[0]
        assertEquals("PC bureau", pc.nom)
        assertEquals("linux", pc.system)
        assertTrue(pc.keyboard)
        assertEquals(false, pc.mouse)
        assertEquals(3.5, pc.age, 0.0)
        val vps = l.devices[1]
        assertEquals("vps", vps.nom)
        assertTrue(vps.keyboard && vps.mouse)
        assertEquals("autre", vps.system)
        assertEquals(0, CodecRpc.json.decodeFromString(ListeEntree.serializer(), "{}").devices.size)
    }

    @Test
    fun machinesTrieesEtFiltrees() {
        val liste = listOf(m("b", "Zed"), m("a", "Alpha", souris = false), m("", "Sans id"), m("c", "Alpha"))
        assertEquals(listOf("a", "c", "b"), Entree.machinesPour(liste, Entree.Genre.Clavier).map { it.device })
        assertEquals(listOf("c", "b"), Entree.machinesPour(liste, Entree.Genre.Souris).map { it.device })
    }

    @Test
    fun cibleValide() {
        val liste = listOf(m("a"), m("b"))
        assertEquals("b", Entree.cibleValide(liste, "b"))
        assertEquals("a", Entree.cibleValide(liste, "disparue"))
        assertEquals("a", Entree.cibleValide(liste, null))
        assertNull(Entree.cibleValide(emptyList(), "a"))
    }

    @Test
    fun libelleInactive() {
        assertEquals("PC", Entree.libelle(m("pc", "PC", age = 120.0)))
        assertEquals("PC (inactive)", Entree.libelle(m("pc", "PC", age = 121.0)))
        assertEquals("pc", Entree.libelle(m("pc")))
    }

    @Test
    fun evenementsJson() {
        assertEquals(buildJsonObject { put("t", "text"); put("text", "é") }, Entree.Texte("é").json())
        assertEquals(
            buildJsonObject { put("t", "key"); put("key", "c"); putJsonArray("mods") { add("ctrl"); add("shift") } },
            Entree.touche("c", listOf("shift", "ctrl", "inconnu", "ctrl")).json(),
        )
        assertEquals(buildJsonObject { put("t", "move"); put("dx", -3); put("dy", 4) }, Entree.Mouvement(-3, 4).json())
        assertEquals(buildJsonObject { put("t", "click"); put("button", "right"); put("count", 1) }, Entree.Clic("right").json())
        assertEquals(buildJsonObject { put("t", "button"); put("button", "left"); put("down", true) }, Entree.Bouton("left", true).json())
        assertEquals(buildJsonObject { put("t", "scroll"); put("dx", 0); put("dy", -2) }, Entree.Defilement(0, -2).json())
    }

    @Test
    fun modificateursCollants() {
        assertEquals(Entree.Touche("c", listOf("ctrl")), Entree.avecMods(Entree.Texte("c"), listOf("ctrl")))
        assertEquals(Entree.Touche("Tab", listOf("shift", "alt")), Entree.avecMods(Entree.Touche("Tab", listOf("alt")), listOf("shift")))
        assertEquals(Entree.Texte("ab"), Entree.avecMods(Entree.Texte("ab"), listOf("ctrl")))
        assertEquals(Entree.Texte("c"), Entree.avecMods(Entree.Texte("c"), emptyList()))
    }

    @Test
    fun envoisParPaquets() {
        val evs = List(450) { Entree.Mouvement(1, 0) }
        val envois = Entree.envois("pc", evs)
        assertEquals(listOf(200, 200, 50), envois.map { it["events"]!!.jsonArray.size })
        assertEquals(JsonPrimitive("pc"), envois[0]["target"])
        assertEquals("move", (envois[2]["events"] as JsonArray)[0].let { (it as kotlinx.serialization.json.JsonObject)["t"]!!.jsonPrimitive.content })
        assertTrue(Entree.envois("pc", emptyList()).isEmpty())
    }

    @Test
    fun saisieDirecte() {
        assertEquals(listOf(Entree.Texte("bonjour")), Entree.saisie("", "bonjour"))
        assertEquals(listOf(Entree.Touche("Backspace")), Entree.saisie("abc", "ab"))
        assertEquals(listOf(Entree.Touche("Backspace"), Entree.Touche("Backspace"), Entree.Texte("xy")), Entree.saisie("abcd", "abxy"))
        assertTrue(Entree.saisie("abc", "abc").isEmpty())
    }

    @Test
    fun sensibiliteEtAcceleration() {
        assertEquals(1.2, Entree.bornerSensibilite(null), 0.0)
        assertEquals(1.2, Entree.bornerSensibilite(Double.NaN), 0.0)
        assertEquals(0.5, Entree.bornerSensibilite(0.1), 0.0)
        assertEquals(3.0, Entree.bornerSensibilite(9.0), 0.0)
        assertEquals(0.0, Entree.accelerer(0.0, 1.0), 1e-9)
        assertEquals(2.25, Entree.accelerer(2.0, 1.0), 1e-9)       // 2 × (1 + 2/16)
        assertEquals(-100.0, Entree.accelerer(-40.0, 1.0), 1e-9)   // plafond : 1 + 24/16
        assertEquals(4.5, Entree.accelerer(2.0, 2.0), 1e-9)
    }

    @Test
    fun crans() {
        assertEquals(2 to 2.0, Entree.crans(50.0))
        assertEquals(-1 to -6.0, Entree.crans(-30.0))
        assertEquals(0 to 10.0, Entree.crans(10.0))
    }

    @Test
    fun regroupement() {
        var t = 1_000L
        val r = Entree.Regroupeur(33) { t }
        assertEquals(Entree.Mouvement(2, 0), r.ajouter(2.5, 0.4))     // premier envoi immédiat
        assertNull(r.ajouter(3.0, 0.0))                                // trop tôt : cumulé
        t += 10
        assertEquals(23L, r.delaiRestant())
        assertNull(r.ajouter(1.0, 0.3))
        t += 23
        assertEquals(0L, r.delaiRestant())
        assertEquals(Entree.Mouvement(4, 0), r.ajouter(0.0, 0.0))     // 0.5 + 3 + 1 ; dy 0.7 gardé
        t += 33
        assertEquals(Entree.Mouvement(0, 1), r.ajouter(0.0, 0.4))     // 0.5 ; 1.1
        assertNull(r.vider())                                          // moins d'un pixel
        assertEquals(16L, Entree.Regroupeur(1) { t }.pas)
        assertEquals(100L, Entree.Regroupeur(500) { t }.pas)
    }
}
