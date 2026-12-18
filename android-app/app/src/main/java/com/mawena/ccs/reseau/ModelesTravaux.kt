package com.mawena.ccs.reseau

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** Un sous-agent de l'arbre « Travaux » (`chat.works`), avec ceux qu'il a lancés lui-même en dessous. */
@Serializable
data class NoeudTravail(
    val id: String = "",
    val name: String = "",
    val type: String = "",
    val background: Boolean = false,
    /** `running`, `done`, `failed` ou `stopped`. */
    val state: String = "running",
    val started: Double? = null,
    val duration: Int? = null,
    val steps: Int = 0,
    /** Dernière étape, par exemple « Bash · ls -la ». */
    val last: String = "",
    val summary: String = "",
    val children: List<NoeudTravail> = emptyList(),
)

/** Réponse de `chat.works` : état de la conversation et arbre de ses sous-agents. */
@Serializable
data class TravauxChat(
    /** `busy`, `idle`, `starting`, `stopped`, `suspended` ou `permission`. */
    val state: String = "idle",
    val engine: String = "claude",
    val provider: String = "",
    val model: String = "",
    val started: Double? = null,
    @SerialName("cost_usd") val costUsd: Double = 0.0,
    val running: Int = 0,
    val agents: List<NoeudTravail> = emptyList(),
)
