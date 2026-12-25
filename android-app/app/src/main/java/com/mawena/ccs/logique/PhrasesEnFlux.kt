package com.mawena.ccs.logique

/**
 * Phrases d'une réponse qui s'écrit, pour les lire dès qu'elles sont complètes (conversation
 * vocale). Même découpage que `phrases.js` (web) et `PhrasesEnFlux.swift` (iPhone).
 *
 * Une phrase finit à la fin d'une ligne, ou à un « . ! ? … » suivi d'un blanc : ni « 2.31 », ni les
 * adresses, ni « M. Dupont » ne sont coupés. Les blocs de code (```ccs compris) sont sautés.
 * Chaque phrase n'est rendue qu'une fois : ni le message entier qui remplace le flux partiel, ni
 * un rejeu ne la font relire.
 */
class PhrasesEnFlux {
    private val textes = LinkedHashMap<String, String>()          // message -> texte partiel en cours
    private val dites = HashMap<String, MutableList<String>>()    // message -> phrases déjà rendues

    fun morceau(id: String, delta: String): List<String> {
        val texte = (textes[id] ?: "") + delta
        textes[id] = texte
        return neuves(id, phrases(texte, fini = false))
    }

    /** Le texte entier d'un bloc du message : il remplace ce qui s'écrivait. */
    fun complet(id: String, texte: String): List<String> {
        textes.remove(id)
        return neuves(id, phrases(texte, fini = true))
    }

    /** Fin du tour : ce qui restait sans message entier. */
    fun reste(): List<String> = textes.keys.toList().flatMap { complet(it, textes[it].orEmpty()) }

    private fun neuves(id: String, liste: List<String>): List<String> {
        val deja = dites.getOrPut(id) { mutableListOf() }
        val out = mutableListOf<String>()
        var j = 0
        for (p in liste) {
            var k = j
            while (k < deja.size && deja[k] != p) k++
            if (k < deja.size) { j = k + 1; continue }
            deja.add(p)
            out.add(p)
            j = deja.size
        }
        return out
    }

    companion object {
        private val ABREVIATIONS = setOf("m", "mm", "mme", "mlle", "dr", "pr", "me", "st", "ste", "p", "cf", "ex",
            "env", "n", "vol", "fig", "art", "chap", "bd", "av", "vs")
        private const val FINS = ".!?…"
        private const val FERMANTS = ")]\"'”*_"

        private val CLOTURE = Regex("^(`{3,}|~{3,})")
        private val REGLE = Regex("^([-*_])(\\s*\\1){2,}$")
        private val SEPARATEUR = Regex("^\\|?\\s*:?-+:?\\s*(\\|\\s*:?-+:?\\s*)*\\|?$")
        private val TITRE = Regex("^#{1,6}\\s+")
        private val CITATION = Regex("^(>\\s?)+")
        private val PUCE = Regex("^([-*+]|\\d{1,3}[.)])\\s+(\\[[ xX]\\]\\s+)?")
        private val IMAGE = Regex("!\\[([^\\]]*)\\]\\([^)]*\\)")
        private val LIEN = Regex("\\[([^\\]]*)\\]\\([^)]*\\)")
        private val URL = Regex("<?https?://[^\\s)\\]>]*[^\\s)\\]>.,;:!?»\"']>?")
        private val MARQUES = Regex("`|\\*|~~")
        private val SOULIGNE = Regex("(^|[^\\p{L}\\p{N}])_{1,2}([^_]+?)_{1,2}(?![\\p{L}\\p{N}])")
        private val ESPACES = Regex("\\s+")

        /** Les phrases complètes d'un texte en Markdown ; [fini] : plus rien ne viendra après. */
        fun phrases(markdown: String, fini: Boolean = true): List<String> {
            val lignes = markdown.replace("\r\n", "\n").split('\n')
            val out = mutableListOf<String>()
            var cloture = ""
            lignes.forEachIndexed { n, brute ->
                val ouverte = !fini && n == lignes.size - 1
                var t = brute.trim()
                if (cloture.isNotEmpty()) {
                    if (t.startsWith(cloture)) cloture = ""
                    return@forEachIndexed
                }
                val bloc = CLOTURE.find(t)
                if (bloc != null) { cloture = bloc.value; return@forEachIndexed }
                if (REGLE.matches(t) || SEPARATEUR.matches(t)) return@forEachIndexed
                if (t.startsWith("|")) {                          // ligne de tableau : entière ou rien
                    if (!ouverte) out.add(t.split('|').map { it.trim() }.filter { it.isNotEmpty() }.joinToString(", "))
                    return@forEachIndexed
                }
                // le blanc final compte tant que la ligne s'écrit
                if (ouverte) t = brute.trimStart()
                t = t.replace(TITRE, "").replace(CITATION, "").replace(PUCE, "")
                out.addAll(couper(t, ouverte))
            }
            return out.map(::nette).filter { it.isNotEmpty() }
        }

        /** Coupe une ligne en phrases ; [ouverte] : la ligne s'écrit encore, sa fin n'est pas rendue. */
        private fun couper(ligne: String, ouverte: Boolean): List<String> {
            val out = mutableListOf<String>()
            var debut = 0
            var code = false
            var crochets = 0
            var i = 0
            while (i < ligne.length) {
                val c = ligne[i]
                if (c == '`') code = !code
                else if (!code && c == '[') crochets++
                else if (!code && c == ']' && crochets > 0) crochets--
                if (code || crochets > 0 || c !in FINS) { i++; continue }
                var j = i + 1
                while (j < ligne.length && ligne[j] in FINS) j++
                val seul = c == '.' && j == i + 1
                val finPoints = j
                while (j < ligne.length && ligne[j] in FERMANTS) j++
                if (j < ligne.length && ligne[j] == '»') j++
                else if (j + 1 < ligne.length && ligne[j].isWhitespace() && ligne[j + 1] == '»') j += 2
                if (j >= ligne.length || !ligne[j].isWhitespace()) { i = maxOf(j, finPoints); continue }
                var k = j
                while (k < ligne.length && ligne[k].isWhitespace()) k++
                i = j
                if (k >= ligne.length) continue                   // la suite dira si la phrase est finie
                if (c == '.' && ligne[k].isLowerCase()) continue  // « etc. et », « env. trois »
                if (seul) {
                    var d = finPoints - 1
                    while (d > 0 && ligne[d - 1].isLetter()) d--
                    val mot = ligne.substring(d, finPoints - 1)
                    if (mot.lowercase() in ABREVIATIONS || (mot.length == 1 && mot[0].isUpperCase())) continue
                }
                out.add(ligne.substring(debut, j))
                debut = k
            }
            if (!ouverte && debut < ligne.length) out.add(ligne.substring(debut))
            return out
        }

        /** Une phrase débarrassée du Markdown ; "" s'il n'y reste rien à dire. */
        private fun nette(phrase: String): String {
            val t = phrase
                .replace(IMAGE) { it.groupValues[1] }
                .replace(LIEN) { it.groupValues[1] }
                .replace(URL, "lien")
                .replace(MARQUES, "")
                .replace(SOULIGNE) { it.groupValues[1] + it.groupValues[2] }
                .replace(ESPACES, " ")
                .trim()
            return if (t.any { it.isLetterOrDigit() }) t else ""
        }
    }
}
