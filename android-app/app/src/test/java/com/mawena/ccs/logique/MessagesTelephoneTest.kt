package com.mawena.ccs.logique

import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

class MessagesTelephoneTest {
    @Test
    fun lesCodesNePartentPas() {
        for (t in listOf("Votre code WhatsApp : 123-456", "Login code: 48213. Do not give it", "G-482913 est ton code de vérification", "Mot de passe provisoire 9 8 7 6"))
            assertFalse(t, MessagesTelephone.masquer(t).contains(Regex("\\d{2}|\\d \\d")))
        for (t in listOf("On se voit à 18h30 au 45 rue du Lac", "Je t'envoie 150000 francs", "Le code est dans le tiroir 12"))
            assertEquals(t, MessagesTelephone.masquer(t))
    }

    @Test
    fun corpsEnvoye() {
        val c = MessagesTelephone.corps(listOf(FilRecu("k", "WhatsApp", "Famille", true, listOf(MessageRecu("Awa", "Tu viens ?", 1_500)))), listOf("z"))
        val f = c["fils"]!!.jsonArray.single().jsonObject
        assertEquals("Famille", f["nom"]!!.jsonPrimitive.content)
        assertEquals("1.5", f["messages"]!!.jsonArray.single().jsonObject["quand"]!!.jsonPrimitive.content)
        assertEquals("z", c["lus"]!!.jsonArray.single().jsonPrimitive.content)
    }

    @Test
    fun applisEnListeFermee() {
        assertFalse(MessagesTelephone.APPLIS.keys.any { "facebook" in it || "sms" in it || "messaging" in it })
    }
}
