package com.mawena.ccs.logique

import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.ReponseConnexions
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Tableau des connexions (phase 104) : décodage de `connections.board` et libellés. */
class ConnexionsTest {
    private val t0 = 1_000_000.0
    private val exemple = """
        {"board": {"at": 1000000, "providers": ["Mistral", "Groq"],
          "machines": [
            {"id": "vps", "claude": {"state": "ok", "account": "a@b.c", "expires": 1432800},
             "codex": {"state": "ok", "refreshed": 992800}, "keys": {"Mistral": true, "Groq": false}, "profiles": 2},
            {"id": "lp-home", "claude": {"state": "dead", "account": "", "expires": null},
             "codex": {"state": "absent", "refreshed": null}, "keys": {}, "profiles": 0}],
          "unreachable": [{"id": "pixel", "why": "hors ligne"}],
          "alerts": [{"level": "error", "machine": "lp-home", "kind": "claude", "text": "Claude morte sur lp-home"}]}}
    """

    private fun lire(t: String) = CodecRpc.json.decodeFromString(ReponseConnexions.serializer(), t)

    @Test
    fun decodeLeTableau() {
        val b = lire(exemple).board!!
        assertEquals(2, b.machines.size)
        assertEquals("a@b.c", b.machines[0].claude.account)
        assertEquals(false, b.machines[0].keys["Groq"])
        assertNull(b.machines[1].claude.expires)
        assertEquals("pixel", b.unreachable[0].id)
        assertEquals("error", b.alerts[0].level)
        assertEquals(listOf("Mistral", "Groq"), b.providers)
    }

    @Test
    fun pasDeReleve() {
        assertNull(lire("""{"board": null}""").board)
        assertNull(lire("{}").board)
        assertNotNull(lire("""{"board": {}}""").board)
    }

    @Test
    fun libellesEtNiveaux() {
        assertEquals("connecté", Connexions.libelle("ok"))
        assertEquals("morte", Connexions.libelle("dead"))
        assertEquals("absent", Connexions.libelle("absent"))
        assertEquals("injoignable", Connexions.libelle("unreachable"))
        assertEquals("?", Connexions.libelle(""))
        assertEquals(NiveauConnexion.Bon, Connexions.niveau("ok"))
        assertEquals(NiveauConnexion.Erreur, Connexions.niveau("dead"))
        assertEquals(NiveauConnexion.Neutre, Connexions.niveau("absent"))
    }

    @Test
    fun expiration() {
        assertEquals("", Connexions.expire(null, t0))
        assertEquals("expirée", Connexions.expire(t0 - 3 * 86400, t0))
        assertEquals("expire aujourd'hui", Connexions.expire(t0 + 3600, t0))
        assertEquals("expire dans 5 j", Connexions.expire(t0 + 5 * 86400, t0))
    }

    @Test
    fun detailsEtDescription() {
        val b = lire(exemple).board!!
        val vps = b.machines[0]
        assertEquals("a@b.c · expire dans 5 j", Connexions.detailClaude(vps, t0))
        assertEquals("renouvelée il y a 2 h", Connexions.detailCodex(vps, t0))
        assertEquals("", Connexions.detailCodex(b.machines[1], t0))
        val d = Connexions.description(vps, b.providers, t0)
        assertTrue(d.contains("Claude connecté, a@b.c · expire dans 5 j"))
        assertTrue(d.contains("clé Mistral présente"))
        assertTrue(d.contains("clé Groq absente"))
    }
}
