package com.mawena.ccs.reseau

import java.time.ZoneId
import java.time.ZonedDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelesLiensPartageTest {
    private val json = CodecRpc.json

    @Test
    fun decodage() {
        val c = json.decodeFromString(LienCree.serializer(), """{"token":"t1","url":"https://ccs.example/s/t1","expires":1765200000}""")
        assertEquals("https://ccs.example/s/t1", c.url)
        val l = json.decodeFromString(ListeLiens.serializer(), """{"shares":[
            {"token":"t1","conversation":"/p/a.jsonl","title":"","created":1.0,"expires":3000.0,"url":"u1","owner":"x"},
            {"token":"t2","conversation":"/p/b.jsonl","title":"B","created":1.0,"expires":2000.0,"url":"u2"},
            {"token":"t3","title":"C","expires":500.0,"url":"u3"}]}""")
        assertEquals(3, l.shares.size)
        assertEquals("Sans titre", LiensPartage.titre(l.shares[0]))
        assertEquals(listOf("t2", "t1"), LiensPartage.actifs(l.shares, maintenant = 1000.0).map { it.token })
        assertTrue(json.decodeFromString(LienRevoque.serializer(), """{"revoked":true}""").revoked)
        assertFalse(json.decodeFromString(LienRevoque.serializer(), "{}").revoked)
    }

    @Test
    fun libelles() {
        val zone = ZoneId.of("Europe/Paris")
        val ts = ZonedDateTime.of(2026, 12, 7, 14, 5, 0, 0, zone).toEpochSecond().toDouble()
        assertEquals("Expire le 7 décembre 2026 à 14:05", LiensPartage.expiration(ts, zone))
        assertEquals(listOf(1, 24, 168), LiensPartage.DUREES.map { it.first })
        assertEquals(24, LiensPartage.DUREE_DEFAUT)
    }
}
