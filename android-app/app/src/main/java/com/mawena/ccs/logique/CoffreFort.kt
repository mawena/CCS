package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Coffre-fort de secrets (phase 87, écran natif phase 89) : état du coffre (`coffre.status`),
 * demande d'ouverture d'une commande (`coffre.ask`), entrées (`coffre.lister`, jamais de valeur),
 * journal (`coffre.journal`) et suivi des événements `coffre.*` du pont. Partie pure (sans réseau
 * ni écran), testée dans `CoffreFortTests`, mêmes règles que `ccs_app/web/coffre.js`.
 *
 * Aucun secret ne passe ici : ni mot de passe maître, ni valeur d'entrée.
 * (`Coffre` tout court est déjà le trousseau de l'appli, d'où le nom `CoffreFort`.)
 */

/**
 * Demande `coffre.ask {id, noms, commande, expires_at}` (ou `demande` de `coffre.status`) : ouvrir
 * le coffre, ou, avec `type: "valeur"` (`nom`, `source`, `entree`, `note`), donner la valeur d'une
 * entrée absente.
 */
data class DemandeCoffre(
    val id: String,
    val noms: List<String>,
    val commande: String,
    /** Fin de la demande, en ms depuis 1970, à l'horloge de ce téléphone. */
    val echeanceMs: Long,
    /** Entrée dont la valeur est demandée (null : demande d'ouverture). */
    val nom: String? = null,
    val source: String = "",
    /** Type de l'entrée à créer. */
    val entree: String = "",
    val note: String = "",
) {
    /** Lit la demande ; null sans `id`. */
    companion object {
        fun lire(j: JsonObject?, maintenantMs: Long): DemandeCoffre? {
            if (j == null) return null
            val id = (j["id"] as? JsonPrimitive)?.contentOrNull?.trim()
            if (id.isNullOrBlank()) return null
            val noms = (j["noms"] as? JsonArray)?.mapNotNull {
                (it as? JsonPrimitive)?.contentOrNull?.trim()
            }?.filter { it.isNotBlank() } ?: emptyList()
            val c = (j["commande"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            val fin = echeance((j["expires_at"] as? JsonPrimitive)?.doubleOrNull
                ?: (j["expire_a"] as? JsonPrimitive)?.doubleOrNull, maintenantMs, CoffreFort.DEMANDE_MS)
            val d = DemandeCoffre(id = id, noms = noms, commande = if (c.isEmpty()) "Une commande" else c, echeanceMs = fin)
            fun champ(n: String) = (j[n] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            return if (champ("type") == "valeur" && champ("nom").isNotEmpty()) {
                d.copy(nom = champ("nom"), source = champ("source"), entree = champ("entree"), note = champ("note"))
            } else d
        }

        private fun echeance(expiresAt: Double?, maintenantMs: Long, defautMs: Long): Long {
            val delta = expiresAt?.let { (it * 1000).toLong() - maintenantMs }
            return if (delta == null || delta <= 0 || delta > defautMs + CoffreFort.MARGE_MS) maintenantMs + defautMs else maintenantMs + delta
        }
    }

    /** « ccs root demande : root@lp-work » (`askTitle`). */
    val titre: String
        get() = if (nom != null) "Valeur de « $nom » demandée"
        else "$commande demande : ${if (noms.isEmpty()) "le coffre" else noms.joinToString(", ")}"

    /** Valeur demandée : d'où elle vient, pourquoi, et ce qu'elle deviendra (`askDetail`). */
    val detail: String
        get() {
            val de = if (source.startsWith("cli:")) "Demande venue de ${source.removePrefix("cli:")}. " else ""
            val motif = if (note.isEmpty()) "" else "Motif : $note. "
            return de + motif + "La valeur sera rangée dans le coffre (${CoffreFort.libelleType(entree)}) " +
                "et les commandes qui la demandent s'en serviront."
        }

    /** Millisecondes restantes (0 si finie). */
    fun restant(maintenantMs: Long): Long = (echeanceMs - maintenantMs).coerceAtLeast(0)
}

/** Réponse de `coffre.status {}` : `{initialise, ouvert, expire_a, restant, nb, demande}`. */
data class EtatCoffreFort(
    val initialise: Boolean,
    val ouvert: Boolean,
    /** Fin d'ouverture à l'horloge du serveur (ms, null si fermé). */
    val expireA: Long?,
    val restant: Int,
    /** Nombre d'entrées (null si fermé). */
    val nb: Int?,
    /** Demande en attente (`demande`), à lire avec `DemandeCoffre.lire`. */
    val demande: JsonObject?,
    /** Mode permanent : ouvert sans échéance (`expire_a` nul). */
    val permanent: Boolean = false,
) {
    companion object {
        fun lire(j: JsonObject): EtatCoffreFort {
            val demandeObj = (j["demande"] as? JsonObject)?.takeIf { it.isNotEmpty() }
            return EtatCoffreFort(
                initialise = (j["initialise"] as? JsonPrimitive)?.booleanOrNull == true,
                ouvert = (j["ouvert"] as? JsonPrimitive)?.booleanOrNull == true,
                expireA = (j["expire_a"] as? JsonPrimitive)?.doubleOrNull?.let { (it * 1000).toLong() },
                restant = ((j["restant"] as? JsonPrimitive)?.intOrNull ?: 0).coerceAtLeast(0),
                nb = (j["nb"] as? JsonPrimitive)?.intOrNull,
                demande = demandeObj,
                permanent = (j["permanent"] as? JsonPrimitive)?.booleanOrNull == true,
            )
        }
    }
}

/** Entrée de `coffre.lister` : jamais la valeur. */
data class EntreeCoffre(
    val nom: String,
    val type: String,
    val identifiant: String,
    val note: String,
    /** Dernier usage (ms depuis 1970), null si jamais utilisée. */
    val utiliseMs: Long?,
    val usages: Int,
) {
    companion object {
        fun lire(j: JsonObject): EntreeCoffre? {
            val nom = (j["nom"] as? JsonPrimitive)?.contentOrNull ?: return null
            if (nom.isBlank()) return null
            val u = (j["utilise"] as? JsonPrimitive)?.doubleOrNull
            return EntreeCoffre(
                nom = nom,
                type = (j["type"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
                identifiant = ((j["identifiant"] as? JsonPrimitive)?.contentOrNull.orEmpty()).trim(),
                note = ((j["note"] as? JsonPrimitive)?.contentOrNull.orEmpty()).trim(),
                utiliseMs = u?.takeIf { it > 0 }?.let { (it * 1000).toLong() },
                usages = ((j["usages"] as? JsonPrimitive)?.intOrNull ?: 0).coerceAtLeast(0),
            )
        }

        /** Entrées de la réponse ; null si le pont répond « coffre fermé » (`error: "ferme"`). */
        fun lireListe(j: JsonElement): List<EntreeCoffre>? {
            val o = j as? JsonObject ?: return emptyList()
            if ((o["error"] as? JsonPrimitive)?.contentOrNull == "ferme") return null
            return (o["entrees"] as? JsonArray)?.mapNotNull { (it as? JsonObject)?.let(::lire) } ?: emptyList()
        }
    }

    fun meta(maintenantMs: Long): String {
        val usage = utiliseMs?.let { Format.ilYA(it / 1000.0, maintenantMs / 1000.0) } ?: "jamais utilisé"
        return listOf(CoffreFort.libelleType(type), identifiant, usage).filter { it.isNotBlank() }.joinToString(" · ")
    }
}

/** Ligne de `coffre.journal` : `{at, nom, action, commande, source}`. */
data class LigneJournalCoffre(
    /** Rang dans la réponse (le journal n'a pas d'identifiant). */
    val id: Int,
    val at: Double,
    val nom: String,
    val action: String,
    val commande: String?,
    val source: String?,
) {
    companion object {
        fun lireJournal(j: JsonElement): List<LigneJournalCoffre> {
            return ((j as? JsonObject)?.get("journal") as? JsonArray)?.filterIsInstance<JsonObject>()?.mapIndexed { i, o ->
                fun facultatif(c: String) = (o[c] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotBlank() }
                LigneJournalCoffre(
                    id = i, at = (o["at"] as? JsonPrimitive)?.doubleOrNull ?: 0.0,
                    nom = (o["nom"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
                    action = (o["action"] as? JsonPrimitive)?.contentOrNull.orEmpty(),
                    commande = facultatif("commande"), source = facultatif("source"),
                )
            } ?: emptyList()
        }
    }

    val libelle: String get() = CoffreFort.libelleAction(action)
    val enErreur: Boolean get() = CoffreFort.actionEnErreur(action)

    /** « il y a 3 min · web » (`detail`). */
    fun detail(maintenantMs: Long): String {
        return listOf(Format.ilYA(at, maintenantMs / 1000.0), source.orEmpty())
            .filter { it.isNotBlank() }.joinToString(" · ")
    }
}

/** Événements `coffre.*` reçus du pont. */
sealed interface EvCoffre {
    data class Demande(val demande: DemandeCoffre) : EvCoffre
    data class Reglee(val id: String, val ok: Boolean) : EvCoffre
    data class Ouvert(val expire: Long?) : EvCoffre
    /** `coffre.unlocked {expires_at: null}` : ouvert en permanence. */
    data object OuvertPermanent : EvCoffre
    data class Ferme(val raison: String) : EvCoffre
    data object Change : EvCoffre
    data class Utilise(val nom: String) : EvCoffre

    companion object {
        /** Noms écoutés par l'appli. */
        val noms = listOf("coffre.ask", "coffre.resolved", "coffre.unlocked", "coffre.locked", "coffre.changed", "coffre.used")

        /** Lit un événement ; null s'il n'est pas un `coffre.*` connu. */
        fun lire(nom: String, j: JsonObject, maintenantMs: Long): EvCoffre? = when (nom) {
            "coffre.ask" -> DemandeCoffre.lire(j, maintenantMs)?.let { Demande(it) }
            "coffre.resolved" -> {
                val id = (j["id"] as? JsonPrimitive)?.contentOrNull?.trim()
                id?.takeIf { it.isNotBlank() }?.let { Reglee(it, (j["ok"] as? JsonPrimitive)?.booleanOrNull == true) }
            }
            "coffre.unlocked" -> {
                if (j["expires_at"] is JsonNull) OuvertPermanent
                else Ouvert((j["expires_at"] as? JsonPrimitive)?.doubleOrNull?.let { (it * 1000).toLong() })
            }
            "coffre.locked" -> Ferme((j["reason"] as? JsonPrimitive)?.contentOrNull.orEmpty())
            "coffre.changed" -> Change
            "coffre.used" -> {
                val n = (j["nom"] as? JsonPrimitive)?.contentOrNull
                n?.takeIf { it.isNotBlank() }?.let { Utilise(it) }
            }
            else -> null
        }
    }
}

/** Textes d'erreur et libellés (mêmes que la version web). */
object CoffreFort {
    /** Durée d'une demande d'ouverture côté pont (`ASK_MS` de la version web). */
    const val DEMANDE_MS = 5 * 60_000L
    /** Durée d'ouverture du coffre (`KEEP_MS`). */
    const val OUVERTURE_MS = 60 * 60_000L
    /** Tolérance sur l'heure du serveur (`MARGIN_MS`). */
    const val MARGE_MS = 30_000L
    /** Longueur minimale du mot de passe maître (`MIN_MAITRE`). */
    const val MIN_MAITRE = 8
    /** Durée d'affichage d'une valeur révélée, puis du presse-papiers. */
    const val REVELATION_MS = 30_000L
    const val COPIE_MS = 60_000L

    /** Types d'entrée, dans l'ordre du sélecteur. */
    val types = listOf(
        "motdepasse" to "Mot de passe",
        "root" to "Root",
        "identifiants" to "Identifiants",
        "jeton" to "Jeton",
        "note" to "Note",
    )

    fun libelleType(t: String): String = types.firstOrNull { it.first == t }?.second ?: t

    fun libelleAction(a: String): String = when (a) {
        "ouvert" -> "Ouvert"
        "ferme" -> "Fermé"
        "ajoute" -> "Ajouté"
        "supprime" -> "Supprimé"
        "utilise" -> "Utilisé"
        "revele" -> "Révélé"
        "refuse" -> "Refusé"
        "echec" -> "Échec"
        "permanent" -> "Mode permanent"
        "temporaire" -> "Mode temporaire"
        else -> a
    }

    fun actionEnErreur(a: String): Boolean = a == "echec" || a == "refuse"

    /** Avis à la fermeture du coffre (`lockedText`). */
    fun texteFermeture(raison: String): String = when (raison) {
        "expired" -> "Coffre refermé (1 h passée)."
        "revoke" -> "Coffre refermé (révoqué)."
        "stop" -> "Coffre refermé (pont arrêté)."
        else -> "Coffre fermé."
    }

    /** Nom d'entrée valide : `^[A-Za-z0-9@._-]{1,64}$`. */
    fun nomValide(nom: String): Boolean {
        val s = nom.toCharArray()
        return s.size in 1..64 && s.all { c ->
            (c in 'A'..'Z') || (c in 'a'..'z') || (c in '0'..'9') || c in "@._-"
        }
    }

    /** Nouveau mot de passe maître et sa confirmation : code d'erreur (`court`, `differents`) ou null. */
    fun verifierMaitre(nouveau: String, confirmation: String): String? {
        return if (nouveau.length < MIN_MAITRE) "court"
        else if (nouveau != confirmation) "differents"
        else null
    }

    /** Compte à rebours « m:ss » d'une durée en ms, arrondi au-dessus (`clock`). */
    fun compteARebours(ms: Long): String {
        if (ms <= 0) return texteMinutesSecondes(0)
        return texteMinutesSecondes(((ms + 999) / 1000).toInt())
    }

    private fun texteMinutesSecondes(s: Int): String {
        return "%d:%02d".format(s / 60, s % 60)
    }

    /** Message d'un code d'erreur du pont (`errorText`). */
    fun texteErreur(code: String?, message: String? = null): String = when (code) {
        "maitre" -> "Mot de passe maître incorrect."
        "ferme" -> "Coffre fermé."
        "court" -> "Au moins $MIN_MAITRE caractères."
        "differents" -> "Les deux mots de passe ne sont pas identiques."
        "introuvable" -> "Demande expirée ou déjà réglée."
        "existe" -> "Une entrée porte déjà ce nom."
        "nom" -> "Nom invalide (lettres, chiffres, @ . _ -, 64 au plus)."
        "valeur" -> "Valeur vide ou trop longue."
        "delai" -> "Pas de réponse du serveur."
        "hors_ligne" -> "Connexion perdue : réessaie une fois reconnecté."
        else -> {
            val m = message?.trim()
            if (!m.isNullOrBlank()) m
            else code?.trim()?.takeIf { it.isNotEmpty() } ?: "Action impossible."
        }
    }
}

/**
 * Ce que l'appli fait des événements : coffre ouvert ou fermé, demande au premier plan, avis.
 * Immuable : chaque fonction rend un nouvel état (à ranger dans un `StateFlow`).
 */
data class SuiviCoffreFort(
    /** Demande d'ouverture en cours (feuille au premier plan tant qu'elle dure). */
    val demande: DemandeCoffre? = null,
    /** Coffre créé ? null tant que `coffre.status` n'a pas répondu. */
    val initialise: Boolean? = null,
    val ouvert: Boolean = false,
    /** Fin d'ouverture (horloge du téléphone), null si fermé ou ouvert en permanence. */
    val jusquaMs: Long? = null,
    /** Nombre d'entrées donné par `coffre.status` (null si fermé). */
    val nb: Int? = null,
    val permanent: Boolean = false,
) {
    /** La feuille de demande doit-elle être au premier plan ? */
    val aMontrer: Boolean get() = demande != null

    /** Applique un événement ; rend le nouvel état et l'avis discret à montrer (ou null). */
    fun recevoir(ev: EvCoffre, maintenantMs: Long): Pair<SuiviCoffreFort, String?> = when (ev) {
        is EvCoffre.Demande ->
            (if (ev.demande.restant(maintenantMs) <= 0) this else copy(demande = ev.demande)) to null
        is EvCoffre.Reglee -> retirer(ev.id) to null
        is EvCoffre.Ouvert -> copy(
            initialise = true, ouvert = true, permanent = false,
            jusquaMs = echeance(ev.expire, maintenantMs, CoffreFort.OUVERTURE_MS),
        ) to null
        is EvCoffre.OuvertPermanent -> copy(initialise = true, ouvert = true, permanent = true, jusquaMs = null) to null
        is EvCoffre.Ferme -> fermer() to (if (ouvert) CoffreFort.texteFermeture(ev.raison) else null)
        is EvCoffre.Change, is EvCoffre.Utilise -> this to null
    }

    /**
     * Réponse de `coffre.status`. Sans demande en attente, la feuille se ferme, sauf pendant un
     * envoi (`envoiEnCours`) : la réponse de `coffre.ouvrir` la fermera.
     */
    fun etat(e: EtatCoffreFort, maintenantMs: Long, envoiEnCours: Boolean = false): SuiviCoffreFort {
        val d = when {
            e.demande != null -> DemandeCoffre.lire(e.demande, maintenantMs)
                ?.takeIf { it.restant(maintenantMs) > 0 } ?: demande
            envoiEnCours -> demande
            else -> null
        }
        return copy(
            initialise = e.initialise,
            ouvert = e.ouvert,
            permanent = e.ouvert && e.permanent,
            jusquaMs = if (e.ouvert && !e.permanent) echeance(e.expireA, maintenantMs, CoffreFort.OUVERTURE_MS) else null,
            nb = if (e.ouvert) e.nb else null,
            demande = d,
        )
    }

    private fun echeance(expire: Long?, maintenantMs: Long, defautMs: Long): Long {
        val delta = expire?.let { it - maintenantMs }
        return if (delta == null || delta <= 0 || delta > defautMs + CoffreFort.MARGE_MS) maintenantMs + defautMs
        else maintenantMs + delta
    }

    /** Demande réglée (ouverture, refus, `coffre.resolved`) : la feuille se ferme. */
    fun retirer(id: String): SuiviCoffreFort = if (demande?.id == id) copy(demande = null) else this

    /** Coffre fermé (`coffre.fermer` depuis ce téléphone, `coffre.locked`, échéance). */
    fun fermer(): SuiviCoffreFort = copy(ouvert = false, permanent = false, jusquaMs = null, nb = null)

    /** Demande ou ouverture arrivées à échéance (le pont dira `coffre.locked` de son côté). */
    fun expirer(maintenantMs: Long): SuiviCoffreFort {
        var s = this
        if (s.demande?.let { it.echeanceMs <= maintenantMs } == true) s = s.copy(demande = null)
        if (s.jusquaMs?.let { it <= maintenantMs } == true) s = s.fermer()
        return s
    }

    /** Prochaine échéance (pour réveiller le minuteur), ou null. */
    val prochaineEcheance: Long?
        get() = listOfNotNull(demande?.echeanceMs, jusquaMs).minOrNull()

    /** Millisecondes d'ouverture restantes, null si fermé. */
    fun restantOuvert(maintenantMs: Long): Long? {
        val j = jusquaMs ?: return null
        return (j - maintenantMs).takeIf { it > 0 }
    }

    /** Autre machine pilotée, déconnexion : tout est oublié. */
    fun vider(): SuiviCoffreFort = SuiviCoffreFort()
}
