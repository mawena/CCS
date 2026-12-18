package com.mawena.ccs.reseau

import kotlinx.serialization.Serializable

/**
 * Tableau des connexions (`connections.board`, phase 104, super-administrateur seulement) : machines
 * × fournisseurs, tel que la dernière synchronisation l'a vu. `board` vaut null tant qu'aucun relevé
 * n'est arrivé. Format : `connections_board.py`.
 */
@Serializable
data class ReponseConnexions(val board: TableauConnexions? = null)

@Serializable
data class TableauConnexions(
    val at: Double? = null,
    val machines: List<MachineConnexions> = emptyList(),
    val unreachable: List<MachineInjoignable> = emptyList(),
    val providers: List<String> = emptyList(),
    val alerts: List<AlerteConnexion> = emptyList(),
)

@Serializable
data class MachineConnexions(
    val id: String = "",
    val claude: ConnexionClaude = ConnexionClaude(),
    val codex: ConnexionCodex = ConnexionCodex(),
    /** Clé d'API par fournisseur (libellé → présente). */
    val keys: Map<String, Boolean> = emptyMap(),
    val profiles: Int = 0,
)

/** `state` : `ok`, `dead` ou `absent` ; `expires` : fin de validité (secondes epoch). */
@Serializable
data class ConnexionClaude(val state: String = "absent", val account: String = "", val expires: Double? = null)

@Serializable
data class ConnexionCodex(val state: String = "absent", val refreshed: Double? = null)

@Serializable
data class MachineInjoignable(val id: String = "", val why: String = "")

/** `level` : `error`, `warn` ou `info`. */
@Serializable
data class AlerteConnexion(
    val level: String = "info",
    val machine: String = "",
    val kind: String = "",
    val text: String = "",
)
