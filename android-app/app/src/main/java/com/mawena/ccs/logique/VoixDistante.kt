package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Voix ElevenLabs synthétisée par le serveur CCS (`voice.speak`) pour le bouton « Lire » : choix
 * entre cette voix et celle d'Android, troncature du texte, paramètres de l'appel, classement des
 * erreurs (toutes mènent au repli sur la voix d'Android) et petit cache borné des derniers sons.
 * La clé ElevenLabs reste sur le serveur. Sans Android, testé par `VoixDistanteTest`.
 */
object VoixDistante {
    /** Méthode RPC du pont : rend le MP3 morceau par morceau, comme `files.download`. */
    const val METHODE = "voice.speak"

    /** Longueur maximale du texte envoyé (le serveur refuse au-delà). */
    const val MAX_CARACTERES = 5000

    /** Délai d'un appel : la synthèse d'un long texte prend quelques secondes avant le premier morceau. */
    const val DELAI_MS = 60_000L

    /** Nombre de sons gardés en cache (même texte relu : pas de nouvel appel, pas de crédits dépensés). */
    const val CACHE_MAX = 5

    enum class Choix {
        /** Voix d'Android : réglage coupé, ou lecture automatique d'une fin de tour. */
        ANDROID,
        /** Voix ElevenLabs du serveur. */
        ELEVENLABS,
        /** ElevenLabs voulu mais client hors ligne : voix d'Android, avec le message de repli. */
        REPLI,
    }

    /**
     * Voix à utiliser. ElevenLabs seulement à la demande (bouton « Lire ») et si le réglage est
     * actif ; la lecture automatique de chaque réponse reste toujours sur la voix d'Android.
     */
    fun choisir(reglage: Boolean, demande: Boolean, connecte: Boolean): Choix = when {
        !reglage || !demande -> Choix.ANDROID
        !connecte -> Choix.REPLI
        else -> Choix.ELEVENLABS
    }

    /**
     * Texte borné à [max] caractères : coupé de préférence après la dernière fin de phrase, sinon au
     * dernier espace (dans le dernier cinquième), sans casser un caractère en deux (paire de substitution).
     */
    fun tronquer(texte: String, max: Int = MAX_CARACTERES): String {
        if (texte.length <= max) return texte
        var fin = max
        if (fin > 0 && Character.isHighSurrogate(texte[fin - 1])) fin--
        val coupe = texte.substring(0, fin)
        val seuil = fin - fin / 5
        val phrase = coupe.indexOfLast { it == '.' || it == '!' || it == '?' || it == '\n' }
        if (phrase >= seuil) return coupe.substring(0, phrase + 1).trimEnd()
        val espace = coupe.indexOfLast { it.isWhitespace() }
        if (espace >= seuil) return coupe.substring(0, espace).trimEnd()
        return coupe
    }

    /** Paramètres de `voice.speak` pour le morceau qui commence à `offset` (texte déjà préparé et tronqué). */
    fun params(texte: String, offset: Long = 0): JsonObject = buildJsonObject {
        put("text", texte)
        put("offset", offset)
    }

    /** Cause d'un repli sur la voix d'Android. */
    enum class Raison(val message: String) {
        INDISPONIBLE("Voix ElevenLabs indisponible sur le serveur : voix d'Android."),
        QUOTA("Quota ElevenLabs du mois presque épuisé : voix d'Android."),
        ECHEC("ElevenLabs injoignable : voix d'Android."),
        RESEAU("Serveur injoignable : voix d'Android."),
        LECTURE("Son ElevenLabs illisible : voix d'Android."),
    }

    /**
     * Classe l'erreur d'un appel `voice.speak` d'après son code RPC (null : erreur hors RPC, réseau
     * ou réponse illisible). `introuvable` : serveur trop ancien, sans la méthode.
     */
    fun raison(code: String?): Raison = when (code) {
        "indisponible", "introuvable" -> Raison.INDISPONIBLE
        "quota" -> Raison.QUOTA
        "echec" -> Raison.ECHEC
        null, "hors_ligne", "delai", "refuse", "trop" -> Raison.RESEAU
        else -> Raison.ECHEC
    }

    /**
     * Cache borné, le moins récemment utilisé sort en premier ; [retirer] est appelé pour chaque
     * valeur qui sort (suppression du fichier). Pas fait pour plusieurs fils à la fois.
     */
    class Cache<V>(private val max: Int = CACHE_MAX, private val retirer: (V) -> Unit) {
        private val table = LinkedHashMap<String, V>(16, 0.75f, true)

        val taille: Int get() = table.size

        fun lire(cle: String): V? = table[cle]

        fun mettre(cle: String, valeur: V) {
            table.put(cle, valeur)?.let { if (it != valeur) retirer(it) }
            while (table.size > max) {
                val plusVieux = table.entries.first()
                table.remove(plusVieux.key)
                retirer(plusVieux.value)
            }
        }

        /** Retire une entrée (fichier disparu ou illisible). */
        fun oublier(cle: String) {
            table.remove(cle)?.let(retirer)
        }

        fun vider() {
            val tout = table.values.toList()
            table.clear()
            tout.forEach(retirer)
        }
    }
}
