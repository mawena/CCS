package com.mawena.ccs.logique

import com.mawena.ccs.reseau.ImagesMessage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import java.util.Base64

/**
 * Images jointes à un message de l'utilisateur, relues dans le journal par `conversations.images`
 * (`imageLoader` de `web/chat.js`) : décodage de la réponse, réessais et cache mémoire par uuid.
 */
object ImagesJointes {
    /** Le pont n'en rend pas plus par message. */
    const val MAX = 5

    /** Message tout juste envoyé : sa ligne peut ne pas être encore écrite dans le journal. */
    const val ESSAIS_FRAIS = 4

    /** Attente avant l'essai `i` (1,5 s × i), comme le web. */
    fun attente(i: Int): Long = 1500L * i

    /** Octets des images de la réponse (types `image/…` seulement, base64 illisible ignoré). */
    fun octets(r: ImagesMessage): List<ByteArray> = r.images.asSequence()
        .filter { it.mediaType.startsWith("image/") && it.data.isNotEmpty() }
        .mapNotNull { runCatching { Base64.getDecoder().decode(it.data) }.getOrNull()?.takeIf { o -> o.isNotEmpty() } }
        .take(MAX)
        .toList()

    /**
     * Facteur de sous-échantillonnage (puissance de 2) pour qu'une image `largeur`×`hauteur` garde
     * au moins `cote` px sur son petit côté (vignette recadrée) ou au plus `cote` sur le grand (`couvrir` faux).
     */
    fun echantillon(largeur: Int, hauteur: Int, cote: Int, couvrir: Boolean = true): Int {
        if (largeur <= 0 || hauteur <= 0 || cote <= 0) return 1
        val ref = if (couvrir) minOf(largeur, hauteur) else maxOf(largeur, hauteur)
        var n = 1
        if (couvrir) while (ref / (n * 2) >= cote) n *= 2
        else while (ref / n > cote) n *= 2
        return n
    }

    /**
     * Images du message `uuid` : du cache, sinon par `appel(chemin)` (`frais` : jusqu'à 4 essais
     * espacés). Null si rien n'a pu être lu (l'écran garde alors le simple compte).
     */
    suspend fun charger(
        uuid: String,
        frais: Boolean,
        cache: CacheImages,
        chemin: () -> String?,
        appel: suspend (chemin: String) -> ImagesMessage,
        pause: suspend (Long) -> Unit = { delay(it) },
    ): List<ByteArray>? {
        if (uuid.isEmpty()) return null
        cache.lire(uuid)?.let { return it }
        repeat(if (frais) ESSAIS_FRAIS else 1) { i ->
            if (i > 0) pause(attente(i))
            val p = chemin() ?: return@repeat
            val r = try {
                appel(p)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                null
            }
            val o = r?.let { octets(it) }.orEmpty()
            if (o.isNotEmpty()) {
                cache.mettre(uuid, o)
                return o
            }
        }
        return null
    }

    /** Le cache commun des chats (octets compressés, quelques Mo). */
    val cache = CacheImages()
}

/** Cache mémoire des images par uuid de message, le moins récemment lu sorti d'abord (borné en octets). */
class CacheImages(private val maxOctets: Long = 12L * 1024 * 1024) {
    private val entrees = LinkedHashMap<String, List<ByteArray>>(16, 0.75f, true)
    private var total = 0L

    private fun taille(l: List<ByteArray>): Long = l.sumOf { it.size.toLong() }

    @Synchronized
    fun lire(uuid: String): List<ByteArray>? = entrees[uuid]

    @Synchronized
    fun mettre(uuid: String, images: List<ByteArray>) {
        if (images.isEmpty()) return
        val t = taille(images)
        if (t > maxOctets) return
        entrees.remove(uuid)?.let { total -= taille(it) }
        entrees[uuid] = images
        total += t
        val it = entrees.entries.iterator()
        while (total > maxOctets && it.hasNext()) {
            val e = it.next()
            if (e.key == uuid) continue
            total -= taille(e.value)
            it.remove()
        }
    }

    @get:Synchronized
    val octets: Long get() = total

    @get:Synchronized
    val nombre: Int get() = entrees.size
}
