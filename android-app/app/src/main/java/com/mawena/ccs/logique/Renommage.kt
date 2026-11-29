package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Renommer un projet (`projects.rename`) : vérification du nom, paramètres et messages d'erreur. */
object Renommage {
    const val MAX = 120

    /** Message si le nom est refusé, sinon null (le pont vérifie aussi). */
    fun verifier(nom: String): String? {
        val n = nom.trim()
        return when {
            n.isEmpty() -> "Donne un nom au dossier."
            n.length > MAX -> "Nom trop long ($MAX caractères au plus)."
            else -> Fichiers.nomRefuse(n)
        }
    }

    /** Rien à faire si le nom n'a pas changé. */
    fun inchange(nom: String, ancien: String): Boolean = nom.trim() == ancien.trim()

    fun params(cwd: String, nom: String): JsonObject = buildJsonObject {
        put("path", cwd)
        put("name", nom.trim())
    }

    /** Texte à montrer pour une erreur du pont (son message s'il en donne un, déjà en français). */
    fun message(code: String, msg: String?): String {
        msg?.trim()?.takeIf { it.isNotEmpty() }?.let { return it }
        return when (code) {
            "occupe" -> "Ce projet est en cours d'utilisation : ferme ses chats puis réessaie."
            "invalide" -> "Nom refusé : il est vide, déjà pris ou contient « / »."
            "refuse" -> "Ce dossier ne peut pas être renommé."
            "introuvable" -> "Dossier du projet introuvable."
            else -> "Renommage impossible."
        }
    }

    /** Avis de réussite, d'après le nouveau chemin renvoyé. */
    fun reussite(nouveau: String): String = "Projet renommé : ${Fichiers.nom(nouveau)}"
}
