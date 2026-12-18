package com.mawena.ccs.logique

import com.mawena.ccs.reseau.MachineConnexions
import kotlin.math.roundToInt

/** Gravité d'un état affiché dans le tableau des connexions (le visuel en tire la couleur). */
enum class NiveauConnexion { Bon, Erreur, Neutre }

/** Libellés du tableau des connexions : mêmes mots que `pages-connections.js` (version web). */
object Connexions {
    fun niveau(etat: String): NiveauConnexion = when (etat) {
        "ok" -> NiveauConnexion.Bon
        "dead" -> NiveauConnexion.Erreur
        else -> NiveauConnexion.Neutre
    }

    fun libelle(etat: String): String = when (etat) {
        "ok" -> "connecté"
        "dead" -> "morte"
        "absent" -> "absent"
        "unreachable" -> "injoignable"
        else -> etat.ifBlank { "?" }
    }

    /** « expire dans 12 j », « expire aujourd'hui », « expirée » ; vide sans date. */
    fun expire(ts: Double?, maintenant: Double = System.currentTimeMillis() / 1000.0): String {
        if (ts == null || ts <= 0) return ""
        val j = ((ts - maintenant) / 86400.0).roundToInt()
        return if (j < 0) "expirée" else if (j == 0) "expire aujourd'hui" else "expire dans $j j"
    }

    /** Compte et expiration de Claude, séparés par « · ». */
    fun detailClaude(m: MachineConnexions, maintenant: Double = System.currentTimeMillis() / 1000.0): String =
        listOf(m.claude.account, expire(m.claude.expires, maintenant)).filter { it.isNotEmpty() }.joinToString(" · ")

    /** « renouvelée il y a 2 h » quand Codex est connecté et que la date est connue. */
    fun detailCodex(m: MachineConnexions, maintenant: Double = System.currentTimeMillis() / 1000.0): String =
        if (m.codex.state == "ok" && (m.codex.refreshed ?: 0.0) > 0) "renouvelée " + Format.ilYA(m.codex.refreshed, maintenant) else ""

    /** Phrase lue par TalkBack pour toute la carte d'une machine. */
    fun description(m: MachineConnexions, fournisseurs: List<String>, maintenant: Double = System.currentTimeMillis() / 1000.0): String {
        val claude = listOf("Claude ${libelle(m.claude.state)}", detailClaude(m, maintenant)).filter { it.isNotEmpty() }.joinToString(", ")
        val codex = listOf("Codex ${libelle(m.codex.state)}", detailCodex(m, maintenant)).filter { it.isNotEmpty() }.joinToString(", ")
        val cles = fournisseurs.map { "clé $it ${if (m.keys[it] == true) "présente" else "absente"}" }
        return (listOf("Machine ${m.id}", claude, codex) + cles).joinToString(". ")
    }
}
