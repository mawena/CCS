package com.mawena.ccs.reseau

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * OpenAI et Codex (`openai.usage`, `openai.key`, `openai.budget`, phase 105, super-administrateur
 * seulement). Tous les champs ont une valeur par défaut : un serveur plus ancien ou un relevé
 * incomplet ne casse pas le décodage.
 */
@Serializable
data class ResumeOpenai(
    val month: String = "",
    val codex: UsageCodex = UsageCodex(),
    val api: UsageApiOpenai = UsageApiOpenai(),
    val budget: BudgetOpenai = BudgetOpenai(),
)

@Serializable
data class JetonsCodex(
    val input: Long = 0,
    val cached: Long = 0,
    val output: Long = 0,
    val total: Long = 0,
)

@Serializable
data class UsageCodex(
    val today: JetonsCodex = JetonsCodex(),
    val month: JetonsCodex = JetonsCodex(),
    val sessions: Int = 0,
    val limits: List<LimiteCodex> = emptyList(),
    val plan: String? = null,
    val at: Double? = null,
)

/** `used_pct` en pourcentage (0 à 100) ; `resets_at` en secondes epoch. */
@Serializable
data class LimiteCodex(
    val name: String = "",
    @SerialName("used_pct") val usedPct: Double? = null,
    @SerialName("resets_at") val resetsAt: Double? = null,
    @SerialName("window_min") val windowMin: Int? = null,
)

/** `key` : une clé d'administration est enregistrée sur le serveur (jamais renvoyée). */
@Serializable
data class UsageApiOpenai(
    val key: Boolean = false,
    val month: Double? = null,
    val today: Double? = null,
    val error: String? = null,
    val at: Double? = null,
)

@Serializable
data class BudgetOpenai(
    val monthly: Double? = null,
    val pct: Double? = null,
    @SerialName("alert_pcts") val alertPcts: List<Int> = emptyList(),
)
