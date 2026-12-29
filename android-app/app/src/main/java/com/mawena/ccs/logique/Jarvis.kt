package com.mawena.ccs.logique

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Base64

/** Ce que Jarvis dit de lui-même (rappel, travail terminé) : événement `jarvis.annonce` du pont. */
data class AnnonceJarvis(val id: String, val titre: String, val texte: String)

/** Action à approuver à l'écran (arrêt d'une session) : jamais lancée par la seule voix. */
data class ConfirmationJarvis(val id: String, val question: String)

/** Session du chat d'où l'on parle à Jarvis (mêmes champs que la version web). */
data class SessionJarvis(val id: String, val nom: String, val projet: String, val machine: String = "")

/** Ordre donné à la radio jouée par l'appli elle-même : il ne part pas au serveur. */
sealed interface OrdreRadio {
    data object Lecture : OrdreRadio
    data object Pause : OrdreRadio
    data object Arret : OrdreRadio
    data class Volume(val pourcent: Int) : OrdreRadio
}

/** Un message du modèle vocal, réduit à ce que l'appli en fait. */
sealed interface MessageLive {
    data object Pret : MessageLive
    data class Moi(val texte: String) : MessageLive
    data class Lui(val texte: String) : MessageLive
    class Son(val pcm: ByteArray) : MessageLive
    data object Interrompu : MessageLive
    data object TourFini : MessageLive
    data class Outil(val id: String, val nom: String, val args: JsonObject) : MessageLive
    data class Reprise(val poignee: String) : MessageLive
    data object BientotFini : MessageLive
}

/**
 * Messages de la voix en direct (Gemini Live), sans Android : l'appli parle au modèle avec un jeton
 * éphémère donné par le serveur de Jarvis (`jarvis.live`), sans jamais voir la clé.
 */
object Jarvis {
    const val URL_LIVE = "wss://generativelanguage.googleapis.com/ws/" +
        "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained"
    /** Un bloc du micro : 80 ms à 16 kHz, le pas du mot d'éveil. */
    const val BLOC = 1280
    const val FREQUENCE_VOIX = 24_000

    private val json = Json { ignoreUnknownKeys = true }

    private fun JsonElement?.objet() = this as? JsonObject
    private fun JsonElement?.liste() = this as? JsonArray ?: JsonArray(emptyList())
    private fun JsonElement?.texte() = (this as? JsonPrimitive)?.contentOrNull

    private val ICI = Regex("(ici|cette session|la session|session courante)", RegexOption.IGNORE_CASE)
    private val GUILLEMETS = Regex("[«»\\s]+")

    /** Ce que Jarvis sait de la session d'où l'on parle : le même texte que `situation()` de sa page. */
    fun situation(s: SessionJarvis): String {
        fun dit(t: String) = t.replace(GUILLEMETS, " ").trim().take(80)
        return "L'utilisateur te parle depuis le chat de la session Claude « ${dit(s.nom)} » (projet « ${dit(s.projet)} »). " +
            "« Ici », « il », « lui », « Claude », « cette session » : c'est elle. Pour elle, donne session = ici dans les outils " +
            "(lire_session, ecrire_session, repondre_session, suivre_session, interrompre_session, lire_sous_agent). " +
            "« Dis-lui de… », ou une demande de code ou de travail sur ce projet : ecrire_session avec session = ici, plutôt que lancer_claude. " +
            "Lis la session avant d'en parler."
    }

    // même règle que web/conge.js de Jarvis : toute la phrase doit dire la fin
    private const val AVANT = "(?:(?:ok|okay|non|oui|bon|bien|super|parfait|genial|d accord|tres bien|voila|" +
        "c est (?:bon|tout|parfait)|ca (?:ira|suffit)) )*"
    private const val APRES = "(?: (?:beaucoup|bien|a toi|infiniment|pour tout|ca (?:ira|suffit)|c est (?:tout|bon|parfait)|" +
        "au revoir|a (?:plus tard|demain|bientot)|bonne (?:nuit|soiree|journee)))*"
    private const val FINS = "merci|au revoir|bonne (?:nuit|soiree|journee)|tais toi|" +
        "(?:remets toi|mets toi|retourne|passe|repasse) en veille|" +
        "(?:tu peux |peux tu )?(?:arrete|arreter|cesse|cesser) (?:de |d )?(?:m )?(?:ecouter|ecoute|l ecoute)|" +
        "(?:ne )?(?:m |n )?ecoute plus|ne m ecoute plus"
    private val CONGE = Regex("$AVANT(?:$FINS)(?: maintenant)?$APRES")
    private val ACCENTS = Regex("\\p{M}+")
    private val PAS_LETTRES = Regex("[^a-z]+")
    private val SON_NOM = Regex("\\bjarvis\\b")

    /** « Merci », « arrête de m'écouter »… mais pas « merci de lancer les tests ». */
    fun conge(phrase: String): Boolean {
        val p = java.text.Normalizer.normalize(phrase, java.text.Normalizer.Form.NFD).replace(ACCENTS, "").lowercase()
            .replace(PAS_LETTRES, " ").replace(SON_NOM, " ").split(" ").filter { it.isNotEmpty() }.joinToString(" ")
        return CONGE.matches(p)
    }

    /** `session = ici` dans un appel d'outil : remplacé par l'identifiant du chat (et sa machine). */
    fun ici(o: MessageLive.Outil, s: SessionJarvis?): MessageLive.Outil {
        if (s == null || o.args["session"].texte()?.let { ICI.matches(it) } != true) return o
        val vise = mutableMapOf<String, JsonElement>("session" to JsonPrimitive(s.id))
        if (s.machine.isNotEmpty()) vise["machine"] = JsonPrimitive(s.machine)
        return o.copy(args = JsonObject(o.args + vise))
    }

    /** `setup` : celui du serveur, plus le modèle, la session du chat, l'heure du téléphone et la reprise éventuelle. */
    fun ouverture(setup: JsonObject, modele: String, heure: String, poignee: String?, session: SessionJarvis? = null, fil: String = ""): String {
        val situation = listOfNotNull(
            fil.takeIf { it.isNotEmpty() }?.let { buildJsonObject { put("text", it) } },    // derniers échanges
            session?.let { s -> buildJsonObject { put("text", situation(s)) } },
        )
        val consigne = setup["systemInstruction"].objet()?.get("parts").liste() + situation
        return buildJsonObject {
            put("setup", JsonObject(setup + mapOf(
                "model" to JsonPrimitive("models/$modele"),
                "systemInstruction" to buildJsonObject {
                    put("parts", JsonArray(consigne + buildJsonObject { put("text", "Date et heure : $heure.") }))
                },
                "sessionResumption" to buildJsonObject { if (poignee != null) put("handle", poignee) },
            )))
        }.toString()
    }

    fun son(pcm: ShortArray): String {
        val b = ByteBuffer.allocate(pcm.size * 2).order(ByteOrder.LITTLE_ENDIAN)
        b.asShortBuffer().put(pcm)
        return buildJsonObject {
            put("realtimeInput", buildJsonObject {
                put("audio", buildJsonObject {
                    put("data", Base64.getEncoder().encodeToString(b.array()))
                    put("mimeType", "audio/pcm;rate=16000")
                })
            })
        }.toString()
    }

    fun texte(t: String): String =
        buildJsonObject { put("realtimeInput", buildJsonObject { put("text", t) }) }.toString()

    fun annonce(a: AnnonceJarvis): String = texte("[ANNONCE] ${a.titre}. ${a.texte}")

    fun reponseOutil(id: String, nom: String, reponse: JsonElement): String = buildJsonObject {
        put("toolResponse", buildJsonObject {
            put("functionResponses", buildJsonArray {
                add(buildJsonObject { put("id", id); put("name", nom); put("response", reponse) })
            })
        })
    }.toString()

    /** L'outil vise-t-il la radio de l'appli (aucun appareil ni lecteur nommé) ? Sinon null. */
    fun ordreRadio(o: MessageLive.Outil): OrdreRadio? {
        if (o.nom != "controler_media") return null
        if (!o.args["appareil"].texte().isNullOrBlank() || !o.args["lecteur"].texte().isNullOrBlank()) return null
        return when (o.args["commande"].texte()?.trim()?.lowercase()) {
            "lecture" -> OrdreRadio.Lecture
            "pause" -> OrdreRadio.Pause
            "arreter" -> OrdreRadio.Arret
            "volume" -> o.args["valeur"].texte()?.trim()?.removeSuffix("%")?.trim()
                ?.takeIf { it.firstOrNull()?.isDigit() == true }?.toFloatOrNull()?.let { OrdreRadio.Volume(it.toInt().coerceIn(0, 100)) }
            else -> null
        }
    }

    fun erreurOutil(message: String): JsonObject = buildJsonObject { put("erreur", message) }

    /** Tout ce qu'un message contient, dans l'ordre où l'appli doit le traiter. */
    fun lire(brut: String): List<MessageLive> {
        val m = runCatching { json.parseToJsonElement(brut) }.getOrNull().objet() ?: return emptyList()
        val out = mutableListOf<MessageLive>()
        if ("setupComplete" in m) out += MessageLive.Pret
        m["serverContent"].objet()?.let { c ->
            c["inputTranscription"].objet()?.get("text").texte()?.let { out += MessageLive.Moi(it) }
            c["outputTranscription"].objet()?.get("text").texte()?.let { out += MessageLive.Lui(it) }
            for (p in c["modelTurn"].objet()?.get("parts").liste()) {
                val data = p.objet()?.get("inlineData").objet()?.get("data").texte() ?: continue
                runCatching { Base64.getDecoder().decode(data) }.getOrNull()?.let { out += MessageLive.Son(it) }
            }
            if (c.vrai("interrupted")) out += MessageLive.Interrompu
            if (c.vrai("turnComplete")) out += MessageLive.TourFini
        }
        for (f in m["toolCall"].objet()?.get("functionCalls").liste()) {
            val o = f.objet() ?: continue
            out += MessageLive.Outil(o["id"].texte().orEmpty(), o["name"].texte().orEmpty(), o["args"].objet() ?: JsonObject(emptyMap()))
        }
        m["sessionResumptionUpdate"].objet()?.let { r ->
            if (r.vrai("resumable")) r["newHandle"].texte()?.let { out += MessageLive.Reprise(it) }
        }
        if ("goAway" in m) out += MessageLive.BientotFini
        return out
    }

    private fun JsonObject.vrai(cle: String) = (this[cle] as? JsonPrimitive)?.booleanOrNull == true

    fun lireAnnonce(o: JsonObject): AnnonceJarvis? {
        val id = o["id"].texte()?.takeIf { it.isNotEmpty() } ?: return null
        return AnnonceJarvis(id, o["titre"].texte().orEmpty(), o["texte"].texte().orEmpty())
    }

    /** Niveau d'un bloc (0 à 1), pour l'animation du bouton. */
    fun niveau(pcm: ShortArray): Float {
        var s = 0.0
        for (v in pcm) s += v.toDouble() * v
        return (kotlin.math.sqrt(s / pcm.size.coerceAtLeast(1)) / 6000).toFloat().coerceIn(0f, 1f)
    }

    /**
     * Ce qui reste dans la page de Jarvis affichée par l'appli : son hôte et ceux du même domaine
     * parent (Portier, pour la connexion), en https. Le reste s'ouvre dans le navigateur.
     */
    fun dansLaPage(url: String?, jarvis: String): Boolean {
        val u = url?.toHttpUrlOrNull()?.takeIf { it.isHttps } ?: return false
        val hote = jarvis.toHttpUrlOrNull()?.host ?: return false
        if (u.host == hote) return true
        val parent = hote.substringAfter('.', "")
        return '.' in parent && u.host.endsWith(".$parent")
    }
}
