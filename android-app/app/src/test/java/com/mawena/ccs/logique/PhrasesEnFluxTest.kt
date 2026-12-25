package com.mawena.ccs.logique

import org.junit.Assert.assertEquals
import org.junit.Test

class PhrasesEnFluxTest {
    private fun phrases(t: String) = PhrasesEnFlux.phrases(t)

    @Test
    fun piegesDeDecoupage() {
        assertEquals(
            listOf("La version 2.31 sort.", "Voir M. Dupont, p. ex. demain etc. et après."),
            phrases("La version 2.31 sort. Voir M. Dupont, p. ex. demain etc. et après."),
        )
        assertEquals(
            listOf("Lis lien.", "Puis git add . && git commit ici."),
            phrases("Lis https://a.fr/b.c?x=1. Puis `git add . && git commit` ici."),
        )
        assertEquals(
            listOf("Titre", "un. deux", "trois", "cité", "a, b"),
            phrases("## Titre\n- un. deux\n2. trois\n> cité\n---\n| a | b |\n|---|---|"),
        )
        assertEquals(listOf("Avant.", "Après."), phrases("Avant.\n```ccs\n{}. Non. \n```\n~~~~\n```\nnon\n~~~~\nAprès."))
        assertEquals(
            listOf("Vraiment ?!", "Oui...", "« Fini. »", "Gras.", "Voir la doc."),
            phrases("Vraiment ?! Oui... « Fini. » **Gras.** Voir [la doc](https://x.fr)."),
        )
    }

    @Test
    fun fluxCaractereParCaractere() {
        val texte = "M. Martin a 2.31 ans. Voir https://a.fr/x.y ici !\n```py\nprint('a. B')\n```\n1. Un point. Deux\n| c | d |\nOui. Oui."
        val f = PhrasesEnFlux()
        val avant = texte.flatMap { f.morceau("m", it.toString()) }
        val fin = f.complet("m", texte)
        assertEquals(phrases(texte), avant + fin)
        assertEquals(listOf("Oui."), fin)
        assertEquals(emptyList<String>(), f.complet("m", texte))
    }

    @Test
    fun secondBlocDuMemeMessage() {
        val f = PhrasesEnFlux()
        assertEquals(emptyList<String>(), f.morceau("m", "Un. "))
        assertEquals(listOf("Un."), f.complet("m", "Un."))
        assertEquals(listOf("Deux."), f.morceau("m", "Deux. Tr"))
        assertEquals(listOf("Trois."), f.complet("m", "Deux. Trois."))
        assertEquals(emptyList<String>(), f.morceau("x", "Reste sans fin"))
        assertEquals(listOf("Reste sans fin"), f.reste())
    }
}
