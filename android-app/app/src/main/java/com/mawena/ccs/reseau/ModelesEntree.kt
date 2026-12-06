package com.mawena.ccs.reseau

import kotlinx.serialization.Serializable

/** Une machine pilotable au clavier et à la souris (`input.list` : `devices`), servie par `ccs-entree`. */
@Serializable
data class MachineEntree(
    val device: String = "",
    val label: String = "",
    /** linux | android | ios | web | autre */
    val system: String = "autre",
    /** Accepte le clavier (absent : oui). */
    val keyboard: Boolean = true,
    /** Accepte la souris (absent : oui). */
    val mouse: Boolean = true,
    /** Secondes depuis sa dernière annonce. */
    val age: Double = 0.0,
) {
    val nom: String get() = label.ifBlank { device }
}

/** Réponse de `input.list`. */
@Serializable
data class ListeEntree(
    val devices: List<MachineEntree> = emptyList(),
)
