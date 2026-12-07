package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Exporter une conversation (`conversations.export`) : formats, paramètres, nom et type du fichier. */
object Export {
    /** Délai d'un appel : la première conversion en PDF peut prendre une ou deux minutes. */
    const val DELAI_MS = 180_000L

    enum class Format(val code: String, val extension: String, val mime: String, val libelle: String) {
        Markdown("md", "md", "text/markdown", "Markdown"),
        Pdf("pdf", "pdf", "application/pdf", "PDF"),
    }

    /** Paramètres de l'appel pour le morceau qui commence à `offset`. */
    fun params(path: String, format: Format, offset: Long = 0): JsonObject = buildJsonObject {
        put("path", path)
        put("format", format.code)
        put("offset", offset)
    }

    /**
     * Nom du fichier à partager : celui du pont s'il en donne un, sinon le titre de la conversation ;
     * sans caractère interdit ni dossier, 120 caractères au plus, avec l'extension du format.
     */
    fun nomFichier(nomServeur: String?, titre: String, format: Format): String {
        val brut = nomServeur?.trim()?.substringAfterLast('/')?.takeIf { it.isNotEmpty() } ?: titre
        var base = brut.replace(Regex("[/\\\\:*?\"<>|\\u0000-\\u001f]"), "_").trim()
        if (base.lowercase().endsWith(".${format.extension}")) base = base.dropLast(format.extension.length + 1)
        base = base.trim().trimStart('.').take(120).trim().ifEmpty { "conversation" }
        return "$base.${format.extension}"
    }

    /** Type MIME : celui renvoyé par le pont s'il en donne un, sinon celui du format. */
    fun mime(renvoye: String?, format: Format): String =
        renvoye?.trim()?.takeIf { it.contains('/') } ?: format.mime

    /** Texte à montrer pour une erreur du pont (son message s'il en donne un, déjà en français). */
    fun message(code: String, msg: String?): String {
        msg?.trim()?.takeIf { it.isNotEmpty() }?.let { return it }
        return when (code) {
            "invalide" -> "Demande d'export invalide."
            "introuvable" -> "Conversation introuvable."
            "trop_gros" -> "Conversation trop longue pour être exportée."
            "delai" -> "L'export a pris trop de temps."
            "indisponible" -> "Export indisponible sur le serveur."
            else -> "Export impossible."
        }
    }
}
