package com.mawena.ccs.reseau

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Une machine interrogée ; `id` vide : le serveur. */
data class CibleParc(val id: String, val nom: String)

/** Ce qu'elle a répondu : en attente, une valeur, une erreur ou absente (`message`). */
data class ReponseParc<T>(val cible: CibleParc, val valeur: T? = null, val message: String? = null) {
    val enAttente: Boolean get() = valeur == null && message == null
}

/**
 * Interroge toutes les machines à la fois (recherche, journal), comme `fanout.js` : le serveur tout
 * de suite, les autres dès que leur liste est connue. Les méthodes `machines.*` sont traitées par le
 * serveur, qui borne le délai de chacune : une machine éteinte ou lente ne retient rien.
 */
object Parc {
    /** Le serveur coupe à 25 s par machine : un peu plus ici, pour recevoir son message. */
    const val DELAI_MS = 40_000L
    val SERVEUR = CibleParc("", CcsClient.CE_SERVEUR)

    /** Raison de ne pas interroger une machine, ou null. */
    fun absente(m: Machine): String? = when {
        !m.online -> "hors ligne"
        !m.choisissable -> "sans SSH"
        else -> null
    }

    suspend fun <T> interroger(
        client: CcsClient, methode: String, lecteur: DeserializationStrategy<T>,
        params: JsonObjectBuilder.() -> Unit, maj: (ReponseParc<T>) -> Unit,
    ) = coroutineScope {
        fun une(c: CibleParc) = launch {
            maj(ReponseParc(c))
            val p: JsonObject = buildJsonObject { params(); put("machine", c.id) }
            maj(
                try {
                    ReponseParc(c, valeur = CodecRpc.json.decodeFromJsonElement(lecteur, client.appeler(methode, p, DELAI_MS)))
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    ReponseParc(c, message = e.message ?: "Erreur inattendue.")
                },
            )
        }
        une(SERVEUR)
        val autres = try {
            client.appeler("machines.list", ListeMachines.serializer()).autres
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            emptyList()          // liste illisible : le serveur répond quand même
        }
        autres.filter { it.partageePar == null }.forEach { m ->
            val c = CibleParc(m.id, m.nom)
            absente(m)?.let { maj(ReponseParc(c, message = it)) } ?: une(c)
        }
    }
}
