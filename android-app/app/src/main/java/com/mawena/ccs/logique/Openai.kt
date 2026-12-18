package com.mawena.ccs.logique

import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Gravité d'une jauge (le visuel en tire la couleur : neutre, avertissement, erreur). */
enum class NiveauJauge { Normal, Avertissement, Erreur }

/** Formats de la carte « OpenAI et Codex » : mêmes règles que `pages-openai.js` (version web). */
object Openai {
    /** « 950 », « 183.0 k », « 4.20 M ». */
    fun jetons(n: Long): String = when {
        n >= 1_000_000 -> String.format(Locale.US, "%.2f M", n / 1e6)
        n >= 1_000 -> String.format(Locale.US, "%.1f k", n / 1e3)
        else -> n.coerceAtLeast(0).toString()
    }

    /** « 12.34 $ » ; « — » quand la valeur est inconnue. */
    fun dollars(v: Double?): String = if (v == null) "—" else String.format(Locale.US, "%.2f $", v)

    /** Pourcentage arrondi (« 63 % ») ; « — » si inconnu. */
    fun pourcent(p: Double?): String = if (p == null) "—" else "${Math.round(p)} %"

    /** Part de jauge bornée à 0..100 (0 si inconnue). */
    fun part(p: Double?): Float = (p ?: 0.0).coerceIn(0.0, 100.0).toFloat() / 100f

    /** Erreur à 100 % et plus, avertissement à 80 % et plus. */
    fun niveau(p: Double?): NiveauJauge = when {
        p == null -> NiveauJauge.Normal
        p >= 100 -> NiveauJauge.Erreur
        p >= 80 -> NiveauJauge.Avertissement
        else -> NiveauJauge.Normal
    }

    /** « remise à zéro ven. 15:12 » ; vide sans date. */
    fun remise(ts: Double?, zone: ZoneId = ZoneId.systemDefault()): String {
        if (ts == null || ts <= 0) return ""
        val f = DateTimeFormatter.ofPattern("EEE HH:mm", Locale.FRENCH).withZone(zone)
        return "remise à zéro " + f.format(Instant.ofEpochSecond(ts.toLong()))
    }

    /** « 1 session », « 3 sessions ». */
    fun sessions(n: Int): String = "$n session" + if (n > 1) "s" else ""

    /** Montant du champ budget : null = retirer (vide ou 0) ; échec si illisible ou négatif. */
    fun budget(saisie: String): Result<Double?> {
        val t = saisie.trim().replace(',', '.')
        if (t.isEmpty()) return Result.success(null)
        val v = t.toDoubleOrNull()
        if (v == null || v.isNaN() || v.isInfinite() || v < 0) return Result.failure(IllegalArgumentException("Montant invalide."))
        return Result.success(if (v == 0.0) null else v)
    }

    /** Valeur initiale du champ budget (« 50 » plutôt que « 50.0 »). */
    fun champBudget(v: Double?): String =
        if (v == null) "" else if (v == Math.floor(v)) v.toLong().toString() else v.toString()
}
