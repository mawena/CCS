package com.mawena.ccs.reseau

import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Recherche et journal sur toutes les machines : décodage, filtres, rangement. */
class ParcTest {
    private val exemple = """{"conversations":[{"session_id":"s1","cwd":"/p/a","path":"/x/s1.jsonl","updated_at":1000.0,"hits":[]}],
        "files":[{"root":"/p/a","path":"src/x.py","name":"x.py","match":"name"},
                 {"root":"/p/a","path":"src/x.py","name":"x.py","line":3,"excerpt":"le pont","marks":[[3,7]],"match":"content"},
                 {"root":"/p/b","path":"y.md","name":"y.md","line":1,"excerpt":"pont","marks":[[0,4]]}],
        "tasks":[{"kind":"job","id":"7","title":"Pont","state":null,"at":null,"cwd":null,"session_id":null},
                 {"kind":"task","id":"8","title":"T","state":"done","at":900000.0,"cwd":"/p/a","session_id":"s9"}],
        "partial":{"files":true}}"""

    @Test
    fun rechercheDecodeeEtFiltree() {
        val r = CodecRpc.json.decodeFromString(ResultatsMachine.serializer(), exemple)
        assertEquals("/p/a/src/x.py", r.files[0].chemin)
        assertNull(r.files[0].line)
        assertNull(r.tasks[0].cwd)
        assertEquals(2, r.nombre(TypeResultat.Fichiers))          // deux lignes d'un même fichier : un résultat
        assertEquals(5, r.nombre(TypeResultat.Tout))
        val a = r.filtrer("/p/a", PeriodeRecherche.Tout)
        assertEquals(listOf(1, 1, 1), listOf(TypeResultat.Conversations, TypeResultat.Fichiers, TypeResultat.Taches).map { a.nombre(it) })
        val recent = r.filtrer(null, PeriodeRecherche.Semaine, maintenant = 1_000_000.0)
        assertEquals(0, recent.conversations.size)
        assertEquals(3, recent.files.size)                        // sans date : gardés
        assertEquals(listOf("8"), recent.tasks.map { it.id })
        assertEquals("Finie", Recherche.etatTache("done"))
        assertEquals("", Recherche.etatTache(null))
    }

    @Test
    fun journalRangeParJour() {
        val r = CodecRpc.json.decodeFromString(ReponseJournal.serializer(), """{"entries":[
            {"at":1798362000.0,"type":"root","action":"exécution","result":"échec (1)","machine":"vps","command":"apt"},
            {"at":1798275600.0,"type":"compte","action":"bascule","name":"perso","result":"ok","machine":"pc"}],"types":{}}""").entries
        val zone = ZoneId.of("Europe/Paris")
        val jours = Journal.parJour(listOf(r.reversed(), emptyList()), zone = zone)
        assertEquals(2, jours.size)
        assertEquals("root", jours[0].second.single().type)       // le plus récent d'abord
        assertEquals("bascule · perso", Journal.titre(r[1]))
        assertEquals(Journal.Ton.Echec, Journal.ton(r[0].result))
        assertEquals(Journal.Ton.Attente, Journal.ton("en attente"))
        assertEquals(Journal.Ton.Neutre, Journal.ton("ok"))
        assertEquals(listOf("pc", "vps"), Journal.machines(listOf(r)))
        assertEquals(1, Journal.parJour(listOf(r), "pc", zone).size)
    }

    @Test
    fun machinesNonInterrogees() {
        assertEquals("hors ligne", Parc.absente(Machine(id = "a", online = false, tunnel = true)))
        assertEquals("sans SSH", Parc.absente(Machine(id = "a", online = true)))
        assertNull(Parc.absente(Machine(id = "a", online = true, ipMaille = "100.64.0.9")))
    }
}
