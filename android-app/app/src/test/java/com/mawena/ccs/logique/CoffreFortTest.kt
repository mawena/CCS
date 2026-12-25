package com.mawena.ccs.logique

import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

class CoffreFortTest {
    private val t0 = 1_800_000_000_000L   // horloge du téléphone (ms)

    private fun ask(id: String = "d1", expire: Double? = t0 / 1000.0 + 120, commande: String = "ccs root") = buildJsonObject {
        put("id", id)
        putJsonArray("noms") { add("root@lp-work"); add(" "); add("jeton-gh") }
        put("commande", commande)
        expire?.let { put("expires_at", it) }
    }

    private fun statut(ouvert: Boolean, expire: Double? = null, nb: Int? = null, demande: JsonObject? = null) = buildJsonObject {
        put("initialise", true); put("ouvert", ouvert); put("restant", 0)
        if (expire != null) put("expire_a", expire) else put("expire_a", JsonNull)
        if (nb != null) put("nb", nb) else put("nb", JsonNull)
        put("demande", demande ?: JsonNull)
    }

    @Test
    fun demandeLueAvecTitreEtEcheance() {
        val d = DemandeCoffre.lire(ask(), t0)!!
        assertEquals("d1", d.id)
        assertEquals(listOf("root@lp-work", "jeton-gh"), d.noms)
        assertEquals(t0 + 120_000, d.echeanceMs)
        assertEquals("ccs root demande : root@lp-work, jeton-gh", d.titre)
        assertEquals(60_000, d.restant(t0 + 60_000))
        assertEquals(0, d.restant(t0 + 999_000))
    }

    @Test
    fun demandeSansIdIgnoreeEtEcheanceAberranteRemplacee() {
        assertNull(DemandeCoffre.lire(buildJsonObject { put("id", " ") }, t0))
        assertNull(DemandeCoffre.lire(null, t0))
        // échéance passée ou trop lointaine (horloges décalées) : durée par défaut du pont
        assertEquals(t0 + CoffreFort.DEMANDE_MS, DemandeCoffre.lire(ask(expire = t0 / 1000.0 - 10), t0)!!.echeanceMs)
        assertEquals(t0 + CoffreFort.DEMANDE_MS, DemandeCoffre.lire(ask(expire = t0 / 1000.0 + 3600), t0)!!.echeanceMs)
        assertEquals(t0 + CoffreFort.DEMANDE_MS, DemandeCoffre.lire(ask(expire = null), t0)!!.echeanceMs)
        assertEquals("Une commande demande : root@lp-work, jeton-gh", DemandeCoffre.lire(ask(commande = ""), t0)!!.titre)
    }

    @Test
    fun entreesLuesSansValeurEtCoffreFerme() {
        val rep = buildJsonObject {
            putJsonArray("entrees") {
                add(buildJsonObject {
                    put("nom", "root@lp-work"); put("type", "root"); put("identifiant", " charles ")
                    put("note", ""); put("utilise", 0); put("usages", 3)
                    put("valeur", "ne doit pas être lue")
                })
                add(buildJsonObject { put("nom", "jeton"); put("type", "jeton"); put("utilise", t0 / 1000.0 - 120) })
                add(buildJsonObject { put("type", "note") })
            }
        }
        val l = EntreeCoffre.lireListe(rep)!!
        assertEquals(2, l.size)
        assertEquals("charles", l[0].identifiant)
        assertNull(l[0].utiliseMs)
        assertEquals(3, l[0].usages)
        assertEquals("Root · charles · jamais utilisé", l[0].meta(t0))
        assertEquals(t0 - 120_000, l[1].utiliseMs)
        assertTrue(l[1].meta(t0).startsWith("Jeton · "))
        assertNull(EntreeCoffre.lireListe(buildJsonObject { put("error", "ferme") }))
        assertEquals(emptyList<EntreeCoffre>(), EntreeCoffre.lireListe(JsonNull))
    }

    @Test
    fun journalLu() {
        val rep = buildJsonObject {
            putJsonArray("journal") {
                add(buildJsonObject { put("at", t0 / 1000.0); put("nom", "jeton"); put("action", "echec"); put("source", "web"); put("commande", " ") })
                add(buildJsonObject { put("at", t0 / 1000.0); put("nom", "jeton"); put("action", "utilise"); put("commande", "gh auth") })
            }
        }
        val j = LigneJournalCoffre.lireJournal(rep)
        assertEquals(2, j.size)
        assertEquals(listOf(0, 1), j.map { it.id })
        assertEquals("Échec", j[0].libelle)
        assertTrue(j[0].enErreur)
        assertNull(j[0].commande)
        assertTrue(j[0].detail(t0).endsWith(" · web"))
        assertFalse(j[1].enErreur)
        assertEquals("gh auth", j[1].commande)
        assertEquals(emptyList<LigneJournalCoffre>(), LigneJournalCoffre.lireJournal(buildJsonObject {}))
    }

    @Test
    fun modePermanent() {
        val ev = EvCoffre.lire("coffre.unlocked", buildJsonObject { put("expires_at", kotlinx.serialization.json.JsonNull) }, t0)
        assertSame(EvCoffre.OuvertPermanent, ev)
        var s = SuiviCoffreFort().recevoir(EvCoffre.OuvertPermanent, t0).first
        assertTrue(s.ouvert && s.permanent)
        assertNull(s.jusquaMs)
        assertTrue(s.expirer(t0 + 100_000_000).ouvert)
        s = s.recevoir(EvCoffre.Ferme("fermer"), t0).first
        assertTrue(!s.permanent && !s.ouvert)
    }

    @Test
    fun demandeDeValeur() {
        val d = DemandeCoffre.lire(buildJsonObject {
            put("id", "v"); put("type", "valeur"); put("nom", "site"); put("commande", "curl ex.org")
            put("source", "cli:lp-home"); put("entree", "jeton"); put("note", "release")
        }, t0)!!
        assertEquals("Valeur de « site » demandée", d.titre)
        assertTrue(d.detail.startsWith("Demande venue de lp-home. Motif : release. "))
        assertTrue(d.detail.contains("(Jeton)"))
    }

    @Test
    fun evenementsLus() {
        assertTrue(EvCoffre.lire("coffre.ask", ask(), t0) is EvCoffre.Demande)
        assertEquals(EvCoffre.Reglee("d1", true), EvCoffre.lire("coffre.resolved", buildJsonObject { put("id", "d1"); put("ok", true) }, t0))
        assertNull(EvCoffre.lire("coffre.resolved", buildJsonObject { put("ok", true) }, t0))
        assertEquals(EvCoffre.Ouvert(t0 + 3_600_000), EvCoffre.lire("coffre.unlocked", buildJsonObject { put("expires_at", t0 / 1000.0 + 3600) }, t0))
        assertEquals(EvCoffre.Ferme("expired"), EvCoffre.lire("coffre.locked", buildJsonObject { put("reason", "expired") }, t0))
        assertSame(EvCoffre.Change, EvCoffre.lire("coffre.changed", buildJsonObject {}, t0))
        assertEquals(EvCoffre.Utilise("jeton"), EvCoffre.lire("coffre.used", buildJsonObject { put("nom", "jeton") }, t0))
        assertNull(EvCoffre.lire("root.ask", buildJsonObject {}, t0))
    }

    @Test
    fun suiviDemandeOuvertureFermeture() {
        var s = SuiviCoffreFort()
        assertFalse(s.aMontrer)
        s = s.recevoir(EvCoffre.Demande(DemandeCoffre.lire(ask(), t0)!!), t0).first
        assertTrue(s.aMontrer)
        // une autre demande réglée ne ferme pas la feuille
        assertSame(s, s.retirer("autre"))
        s = s.recevoir(EvCoffre.Ouvert(t0 + 3_600_000), t0).first
        assertTrue(s.ouvert)
        assertEquals(true, s.initialise)
        assertEquals(3_600_000L, s.restantOuvert(t0))
        assertEquals(t0 + 120_000, s.prochaineEcheance)
        s = s.recevoir(EvCoffre.Reglee("d1", true), t0).first
        assertNull(s.demande)
        val (f, avis) = s.recevoir(EvCoffre.Ferme("expired"), t0)
        assertFalse(f.ouvert)
        assertNull(f.restantOuvert(t0))
        assertEquals("Coffre refermé (1 h passée).", avis)
        // déjà fermé : pas d'avis
        assertNull(f.recevoir(EvCoffre.Ferme("revoke"), t0).second)
    }

    @Test
    fun demandeExpireeIgnoreeEtEcheances() {
        val vieille = DemandeCoffre("d0", emptyList(), "x", t0 - 1)
        assertNull(SuiviCoffreFort().recevoir(EvCoffre.Demande(vieille), t0).first.demande)
        var s = SuiviCoffreFort()
            .recevoir(EvCoffre.Demande(DemandeCoffre.lire(ask(), t0)!!), t0).first
            .recevoir(EvCoffre.Ouvert(t0 + 600_000), t0).first
        s = s.expirer(t0 + 120_000)
        assertNull(s.demande)
        assertTrue(s.ouvert)
        s = s.expirer(t0 + 600_000)
        assertFalse(s.ouvert)
        assertNull(s.prochaineEcheance)
    }

    @Test
    fun etatDuPont() {
        val demandeEnCours = SuiviCoffreFort().recevoir(EvCoffre.Demande(DemandeCoffre.lire(ask(), t0)!!), t0).first
        // sans demande côté pont : la feuille se ferme, sauf pendant un envoi
        assertNull(demandeEnCours.etat(EtatCoffreFort.lire(statut(false)), t0).demande)
        assertNotNull(demandeEnCours.etat(EtatCoffreFort.lire(statut(false)), t0, envoiEnCours = true).demande)
        val o = SuiviCoffreFort().etat(EtatCoffreFort.lire(statut(true, expire = t0 / 1000.0 + 1800, nb = 4)), t0)
        assertTrue(o.ouvert)
        assertEquals(4, o.nb)
        assertEquals(t0 + 1_800_000, o.jusquaMs)
        val avecDemande = SuiviCoffreFort().etat(EtatCoffreFort.lire(statut(false, demande = ask("d9"))), t0)
        assertEquals("d9", avecDemande.demande?.id)
        assertFalse(avecDemande.ouvert)
        assertNull(avecDemande.nb)
        assertEquals(SuiviCoffreFort(), o.vider())
    }

    @Test
    fun statutVideEtDemandeVide() {
        val e = EtatCoffreFort.lire(buildJsonObject { putJsonObject("demande") {} })
        assertFalse(e.initialise)
        assertFalse(e.ouvert)
        assertNull(e.demande)
        assertNull(e.expireA)
    }

    @Test
    fun textesEtControles() {
        assertTrue(CoffreFort.nomValide("root@lp-work.1_a"))
        assertFalse(CoffreFort.nomValide(""))
        assertFalse(CoffreFort.nomValide("a b"))
        assertFalse(CoffreFort.nomValide("é"))
        assertFalse(CoffreFort.nomValide("a".repeat(65)))
        assertEquals("court", CoffreFort.verifierMaitre("1234567", "1234567"))
        assertEquals("differents", CoffreFort.verifierMaitre("12345678", "12345679"))
        assertNull(CoffreFort.verifierMaitre("12345678", "12345678"))
        assertEquals("0:00", CoffreFort.compteARebours(-5))
        assertEquals("0:01", CoffreFort.compteARebours(1))
        assertEquals("60:00", CoffreFort.compteARebours(3_600_000))
        assertEquals("Mot de passe maître incorrect.", CoffreFort.texteErreur("maitre"))
        assertEquals("Demande expirée ou déjà réglée.", CoffreFort.texteErreur("introuvable"))
        assertEquals("Connexion perdue : réessaie une fois reconnecté.", CoffreFort.texteErreur("hors_ligne"))
        assertEquals("message du pont", CoffreFort.texteErreur("autre", " message du pont "))
        assertEquals("autre", CoffreFort.texteErreur("autre"))
        assertEquals("Action impossible.", CoffreFort.texteErreur(null))
        assertEquals("Mot de passe", CoffreFort.libelleType("motdepasse"))
        assertEquals("inconnu", CoffreFort.libelleType("inconnu"))
    }
}
