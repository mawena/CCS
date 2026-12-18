package com.mawena.ccs.logique

import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.ResumeOpenai
import java.time.ZoneId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** OpenAI et Codex (phase 105) : décodage tolérant et formats. */
class OpenaiTest {
    private fun lire(t: String) = CodecRpc.json.decodeFromString(ResumeOpenai.serializer(), t)

    @Test
    fun decodeLeResume() {
        val s = lire(
            """{"month":"2026-12","codex":{"today":{"input":1,"cached":2,"output":3,"total":183000},
            "month":{"total":4200000},"sessions":3,"limits":[{"name":"5 h","used_pct":63.0,"resets_at":1000000,"window_min":300}],
            "plan":"plus","at":5},
            "api":{"key":true,"month":12.5,"today":null,"days":[[1,0.5]],"error":null,"at":7},
            "budget":{"monthly":50,"pct":25.0,"alert_pcts":[80,100]}}""",
        )
        assertEquals(183000L, s.codex.today.total)
        assertEquals(63.0, s.codex.limits[0].usedPct!!, 0.0)
        assertEquals(300, s.codex.limits[0].windowMin)
        assertTrue(s.api.key)
        assertNull(s.api.today)
        assertEquals(50.0, s.budget.monthly!!, 0.0)
        assertEquals(listOf(80, 100), s.budget.alertPcts)
    }

    @Test
    fun champsAbsentsPrennentLeursValeursParDefaut() {
        val s = lire("{}")
        assertEquals(0, s.codex.sessions)
        assertTrue(s.codex.limits.isEmpty())
        assertEquals(false, s.api.key)
        assertNull(s.budget.monthly)
    }

    @Test
    fun formatsDesJetons() {
        assertEquals("950", Openai.jetons(950))
        assertEquals("183.0 k", Openai.jetons(183_000))
        assertEquals("4.20 M", Openai.jetons(4_200_000))
        assertEquals("0", Openai.jetons(0))
    }

    @Test
    fun formatsDesDollars() {
        assertEquals("12.50 $", Openai.dollars(12.5))
        assertEquals("—", Openai.dollars(null))
        assertEquals("63 %", Openai.pourcent(63.0))
        assertEquals("—", Openai.pourcent(null))
    }

    @Test
    fun niveauxDeJauge() {
        assertEquals(NiveauJauge.Normal, Openai.niveau(null))
        assertEquals(NiveauJauge.Normal, Openai.niveau(79.9))
        assertEquals(NiveauJauge.Avertissement, Openai.niveau(80.0))
        assertEquals(NiveauJauge.Avertissement, Openai.niveau(99.0))
        assertEquals(NiveauJauge.Erreur, Openai.niveau(100.0))
        assertEquals(0f, Openai.part(-5.0), 0f)
        assertEquals(1f, Openai.part(250.0), 0f)
        assertEquals(0.63f, Openai.part(63.0), 0.001f)
    }

    @Test
    fun texteDeRemiseAZero() {
        // 1970-01-12 13:46:40 UTC est un lundi
        val t = Openai.remise(1_000_000.0, ZoneId.of("UTC"))
        assertTrue(t, t.startsWith("remise à zéro "))
        assertTrue(t, t.endsWith("13:46"))
        assertEquals("", Openai.remise(null))
        assertEquals("", Openai.remise(0.0))
    }

    @Test
    fun sessionsEtBudget() {
        assertEquals("1 session", Openai.sessions(1))
        assertEquals("3 sessions", Openai.sessions(3))
        assertEquals(50.0, Openai.budget(" 50 ").getOrThrow()!!, 0.0)
        assertEquals(12.5, Openai.budget("12,5").getOrThrow()!!, 0.0)
        assertNull(Openai.budget("").getOrThrow())
        assertNull(Openai.budget("0").getOrThrow())
        assertTrue(Openai.budget("abc").isFailure)
        assertTrue(Openai.budget("-3").isFailure)
        assertEquals("50", Openai.champBudget(50.0))
        assertEquals("12.5", Openai.champBudget(12.5))
        assertEquals("", Openai.champBudget(null))
    }
}
