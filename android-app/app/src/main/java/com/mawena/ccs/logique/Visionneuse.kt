package com.mawena.ccs.logique

/**
 * Visionneuse plein écran (`web/viewer.js`) : la façon de montrer un fichier d'après son nom
 * (image, vidéo, son, PDF, texte ou simple fiche), et la galerie des images d'une conversation.
 */
object Visionneuse {
    /** Au-delà, pas d'aperçu : la fiche propose seulement Télécharger et Partager (comme le web). */
    const val MAX_VUE = 100L * 1024 * 1024

    enum class Vue(val libelle: String) {
        Image("Image"), Video("Vidéo"), Son("Son"), Pdf("PDF"), Texte("Texte"), Fichier("Fichier"),
    }

    private val IMAGES = setOf("png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "ico", "avif", "heic", "heif")
    private val VIDEOS = setOf("mp4", "m4v", "webm", "mov", "mkv", "3gp")
    private val SONS = setOf("mp3", "ogg", "oga", "opus", "wav", "m4a", "aac", "flac")

    /** Type de vue d'après le nom (extension, puis nom connu : Makefile, .env…). */
    fun vue(nom: String): Vue {
        val ext = Fichiers.extension(Fichiers.nom(nom))
        return when {
            ext in IMAGES -> Vue.Image
            ext in VIDEOS -> Vue.Video
            ext in SONS -> Vue.Son
            ext == "pdf" -> Vue.Pdf
            else -> when (Fichiers.genre(Fichiers.nom(nom))) {
                Fichiers.Genre.Texte, Fichiers.Genre.Code, Fichiers.Genre.Config -> Vue.Texte
                else -> Vue.Fichier
            }
        }
    }

    /** Le lecteur natif (vidéo, son) ou PdfRenderer lit un fichier local : il faut le télécharger d'abord. */
    fun telechargeAvant(v: Vue): Boolean = v == Vue.Video || v == Vue.Son || v == Vue.Pdf

    /** Trop gros pour l'aperçu (taille inconnue : on essaie). */
    fun tropGros(taille: Long?): Boolean = taille != null && taille > MAX_VUE

    /** Type MIME pour partager ou ouvrir ailleurs (`application/octet-stream` si inconnu). */
    fun mime(nom: String): String = when (val e = Fichiers.extension(Fichiers.nom(nom))) {
        "jpg", "jpeg" -> "image/jpeg"
        "svg" -> "image/svg+xml"
        "ico" -> "image/x-icon"
        "png", "gif", "webp", "bmp", "avif", "heic", "heif" -> "image/$e"
        "mp4", "m4v" -> "video/mp4"
        "mov" -> "video/quicktime"
        "webm" -> "video/webm"
        "mkv" -> "video/x-matroska"
        "3gp" -> "video/3gpp"
        "mp3" -> "audio/mpeg"
        "ogg", "oga" -> "audio/ogg"
        "opus" -> "audio/opus"
        "wav" -> "audio/wav"
        "m4a", "aac" -> "audio/mp4"
        "flac" -> "audio/flac"
        "pdf" -> "application/pdf"
        else -> if (vue(nom) == Vue.Texte) "text/plain" else "application/octet-stream"
    }

    private val CLOTURE = Regex("(?ms)^\\s*(```|~~~).*?^\\s*\\1\\s*$")
    private val IMAGE_MD = Regex("!\\[[^\\]]*]\\(\\s*<?([^)\\s>]+)>?(?:\\s+\"[^\"]*\")?\\s*\\)")

    /**
     * Sources des images Markdown `![alt](src)` des messages, dans l'ordre du fil, sans doublon ni
     * son ou vidéo (ceux-là ont leur lecteur) ; les blocs de code sont ignorés.
     */
    fun imagesDesTextes(textes: List<String>): List<String> {
        val vues = LinkedHashSet<String>()
        for (t in textes) {
            if (!t.contains("![")) continue
            val sans = CLOTURE.replace(t, "")
            IMAGE_MD.findAll(sans).forEach { m ->
                val src = m.groupValues[1]
                if (ChatRiche.media(src) == null) vues.add(src)
            }
        }
        return vues.toList()
    }

    /** La galerie à faire défiler et la page de départ ; une image absente de la liste reste seule. */
    fun galerie(images: List<String>, touchee: String): Pair<List<String>, Int> {
        val i = images.indexOf(touchee)
        return if (i < 0) listOf(touchee) to 0 else images to i
    }
}
