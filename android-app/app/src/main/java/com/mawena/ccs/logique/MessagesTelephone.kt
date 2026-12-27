package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/** Un message tiré d'une notification. [quand] en millisecondes. */
data class MessageRecu(val de: String, val texte: String, val quand: Long)

/** Une conversation, telle que sa notification la montre. */
data class FilRecu(val id: String, val appli: String, val nom: String, val groupe: Boolean, val messages: List<MessageRecu>)

/**
 * Messages donnés à Jarvis à partir des notifications (« Lire mes messages »), sans Android : quelles
 * applis, et ce qui part. Les codes de connexion sont masqués avant de quitter le téléphone.
 */
object MessagesTelephone {
    /** Liste fermée : rien d'autre n'est lu, ni SMS ni Messenger. */
    val APPLIS = mapOf(
        "com.whatsapp" to "WhatsApp",
        "com.whatsapp.w4b" to "WhatsApp Business",
        "org.telegram.messenger" to "Telegram",
        "org.telegram.messenger.web" to "Telegram",
        "org.thunderdog.challegram" to "Telegram",
        "com.google.android.gm" to "Gmail",
    )

    private val PARLE_DE_CODE = Regex(
        "\\b(codes?|otp|pin|2fa|mots? de passe|password|passcode|v[ée]rifi\\w*|verif\\w*|connexion|login|log in|authenti\\w*)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val CODE = Regex("(?<![\\p{L}\\d])(?:[A-Z]{1,3}-)?\\d(?:[ -]?\\d){3,9}(?![\\p{L}\\d])")

    fun masquer(texte: String): String =
        if (PARLE_DE_CODE.containsMatchIn(texte)) CODE.replace(texte, "[code masqué]") else texte

    /** Corps de `jarvis.live {chemin: "messages"}`. */
    fun corps(fils: Collection<FilRecu>, lus: Collection<String>): JsonObject = buildJsonObject {
        putJsonArray("fils") {
            for (f in fils) add(buildJsonObject {
                put("id", f.id)
                put("appli", f.appli)
                put("nom", f.nom)
                put("groupe", f.groupe)
                putJsonArray("messages") {
                    for (m in f.messages.takeLast(25)) add(buildJsonObject {
                        put("de", m.de)
                        put("texte", masquer(m.texte).take(1000))
                        put("quand", m.quand / 1000.0)
                    })
                }
            })
        }
        putJsonArray("lus") { for (i in lus) add(JsonPrimitive(i)) }
    }

    val OUBLIER: JsonObject = buildJsonObject { put("oublier", true) }
}
