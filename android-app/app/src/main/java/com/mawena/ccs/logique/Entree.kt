package com.mawena.ccs.logique

import com.mawena.ccs.reseau.MachineEntree
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlin.math.abs
import kotlin.math.min

/**
 * Clavier et souris à distance (phase 69) : choix de la machine cible (`input.list`), événements
 * envoyés par `input.send`, accélération et regroupement des mouvements du pavé tactile.
 * Même logique que le web (`entree.js`, `clavier.js`, `souris.js`).
 */
object Entree {
    /** Clé de la machine cible retenue (commune au Clavier et à la Souris). */
    const val CLE_CIBLE = "ccs.entree.cible"
    /** Clé de la sensibilité du pavé tactile. */
    const val CLE_SENSIBILITE = "ccs.souris.sensibilite"
    /** Au-delà (secondes sans annonce), la machine est affichée « (inactive) ». */
    const val AGE_INACTIVE = 120.0
    /** Le pont refuse plus de 200 événements par `input.send`. */
    const val MAX_EVENEMENTS = 200
    /** Liste des machines relue toutes les 15 s. */
    const val RELECTURE_MS = 15_000L
    /** Une erreur d'envoi est affichée au plus une fois toutes les 3 s. */
    const val ECART_ERREURS_MS = 3_000L
    const val AUCUNE_MACHINE = "Aucune machine pilotable : installez CCS sur un PC Linux et lancez le service ccs-entree"

    const val SENSIBILITE_MIN = 0.5
    const val SENSIBILITE_MAX = 3.0
    const val SENSIBILITE_DEFAUT = 1.2
    /** Pixels de glissement à deux doigts pour un cran de molette. */
    const val PIXELS_PAR_CRAN = 24.0
    /** Un toucher : moins de 250 ms (350 ms à deux doigts) et moins de 8 px de déplacement. */
    const val TOUCHER_MS = 250L
    const val TOUCHER_DEUX_DOIGTS_MS = 350L
    const val SEUIL_PX = 8.0

    /** Modificateurs, dans l'ordre canonique attendu par le pont. */
    val MODS = listOf("ctrl", "shift", "alt", "meta")
    /** Libellés des modificateurs collants, dans l'ordre d'affichage. */
    val LIBELLES_MODS = listOf("ctrl" to "Ctrl", "alt" to "Alt", "shift" to "Maj", "meta" to "Super")
    /** Touches spéciales (nom `KeyboardEvent.key` → libellé). */
    val SPECIALES = listOf("Enter" to "Entrée", "Backspace" to "Effacer", "Tab" to "Tab", "Escape" to "Échap")
    val FLECHES = listOf("ArrowLeft" to "←", "ArrowUp" to "↑", "ArrowDown" to "↓", "ArrowRight" to "→")

    enum class Genre { Clavier, Souris }

    /** Machines qui acceptent ce genre d'entrée, triées par nom puis identifiant. */
    fun machinesPour(machines: List<MachineEntree>, genre: Genre): List<MachineEntree> =
        machines
            .filter { it.device.isNotBlank() && (if (genre == Genre.Clavier) it.keyboard else it.mouse) }
            .sortedWith(compareBy<MachineEntree> { it.label }.thenBy { it.device })

    /** La cible retenue si elle est encore là, sinon la première machine (null : aucune). */
    fun cibleValide(machines: List<MachineEntree>, retenue: String?): String? =
        machines.firstOrNull { it.device == retenue }?.device ?: machines.firstOrNull()?.device

    /** Nom affiché d'une machine dans le choix de la cible. */
    fun libelle(m: MachineEntree): String = if (m.age > AGE_INACTIVE) "${m.nom} (inactive)" else m.nom

    /** Modificateurs connus, sans doublon, dans l'ordre canonique. */
    fun normaliserMods(mods: Collection<String>): List<String> = MODS.filter { it in mods }

    /** Un événement de `input.send`. */
    sealed interface Evenement {
        fun json(): JsonObject
    }

    data class Texte(val texte: String) : Evenement {
        override fun json() = buildJsonObject { put("t", "text"); put("text", texte) }
    }

    data class Touche(val touche: String, val mods: List<String> = emptyList()) : Evenement {
        override fun json() = buildJsonObject {
            put("t", "key"); put("key", touche)
            putJsonArray("mods") { mods.forEach { add(it) } }
        }
    }

    data class Mouvement(val dx: Int, val dy: Int) : Evenement {
        override fun json() = buildJsonObject { put("t", "move"); put("dx", dx); put("dy", dy) }
    }

    data class Clic(val bouton: String = "left", val fois: Int = 1) : Evenement {
        override fun json() = buildJsonObject { put("t", "click"); put("button", bouton); put("count", fois) }
    }

    data class Bouton(val bouton: String, val enfonce: Boolean) : Evenement {
        override fun json() = buildJsonObject { put("t", "button"); put("button", bouton); put("down", enfonce) }
    }

    data class Defilement(val dx: Int, val dy: Int) : Evenement {
        override fun json() = buildJsonObject { put("t", "scroll"); put("dx", dx); put("dy", dy) }
    }

    /** Touche avec ses modificateurs normalisés. */
    fun touche(touche: String, mods: Collection<String> = emptyList()) = Touche(touche, normaliserMods(mods))

    /**
     * Applique les modificateurs collants : un texte d'un seul caractère devient une touche (Ctrl+C),
     * une touche voit ses modificateurs fusionnés ; le reste ne change pas.
     */
    fun avecMods(ev: Evenement, mods: Collection<String>): Evenement {
        if (mods.isEmpty()) return ev
        return when {
            ev is Texte && ev.texte.codePointCount(0, ev.texte.length) == 1 -> touche(ev.texte, mods)
            ev is Touche -> touche(ev.touche, ev.mods + mods)
            else -> ev
        }
    }

    /** Paramètres de `input.send`, découpés par paquets de [MAX_EVENEMENTS]. */
    fun envois(cible: String, evenements: List<Evenement>): List<JsonObject> =
        evenements.chunked(MAX_EVENEMENTS).map { paquet ->
            buildJsonObject {
                put("target", cible)
                putJsonArray("events") { paquet.forEach { add(it.json()) } }
            }
        }

    /** Différence entre deux états du champ de saisie : effacements, puis texte ajouté. */
    fun saisie(avant: String, apres: String): List<Evenement> {
        val commun = avant.commonPrefixWith(apres).length
        val effaces = avant.codePointCount(commun, avant.length)
        val ajout = apres.substring(commun)
        return List(effaces) { Touche("Backspace") } + (if (ajout.isEmpty()) emptyList() else listOf(Texte(ajout)))
    }

    fun bornerSensibilite(s: Double?): Double =
        if (s == null || s.isNaN()) SENSIBILITE_DEFAUT else s.coerceIn(SENSIBILITE_MIN, SENSIBILITE_MAX)

    /** Légère accélération : un geste rapide va plus loin qu'un geste lent. */
    fun accelerer(d: Double, s: Double): Double = d * s * (1 + min(abs(d), 24.0) / 16)

    /** Crans de molette entiers pour [pixels] glissés, et le reste à garder. */
    fun crans(pixels: Double, pas: Double = PIXELS_PAR_CRAN): Pair<Int, Double> {
        val n = (pixels / pas).toInt()
        return n to (pixels - n * pas)
    }

    /**
     * Regroupe les mouvements du pavé tactile : au plus un envoi par [pas] ms (~30 par seconde).
     * La partie entière cumulée part, le reste fractionnaire est gardé pour l'envoi suivant.
     */
    class Regroupeur(intervalleMs: Long = 33, private val horloge: () -> Long = System::currentTimeMillis) {
        val pas: Long = intervalleMs.coerceIn(16, 100)
        private var dx = 0.0
        private var dy = 0.0
        private var dernier: Long? = null

        /** Ajoute un déplacement ; renvoie le mouvement à envoyer tout de suite si l'intervalle est passé. */
        fun ajouter(ddx: Double, ddy: Double): Mouvement? {
            dx += ddx
            dy += ddy
            return if (delaiRestant() == 0L) vider() else null
        }

        /** Millisecondes avant le prochain envoi permis. */
        fun delaiRestant(): Long = dernier?.let { (pas - (horloge() - it)).coerceAtLeast(0) } ?: 0

        /** Envoie ce qui est cumulé (null : moins d'un pixel). */
        fun vider(): Mouvement? {
            val ix = dx.toInt()
            val iy = dy.toInt()
            if (ix == 0 && iy == 0) return null
            dx -= ix
            dy -= iy
            dernier = horloge()
            return Mouvement(ix, iy)
        }
    }
}
