package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Format
import com.mawena.ccs.logique.NiveauJauge
import com.mawena.ccs.logique.Openai
import com.mawena.ccs.reseau.ResumeOpenai
import com.mawena.ccs.reseau.RpcException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * OpenAI et Codex (`pages-openai.js`, phase 105) : jetons et limites de l'abonnement Codex,
 * dépenses de l'API OpenAI (clé d'administration gardée sur le serveur, jamais renvoyée), budget
 * mensuel. Réservé au super-administrateur : si le pont répond « refuse » (ou ne connaît pas la
 * méthode), la carte reste masquée. La clé saisie n'est ni journalisée ni gardée sur le téléphone.
 */
@Composable
fun CarteOpenai(modele: ModeleAppli, rechargement: Int) {
    val avis = LocalAvis.current
    val portee = rememberCoroutineScope()
    val client = modele.depot.client
    var autorise by remember { mutableStateOf(true) }
    var resume by remember { mutableStateOf<ResumeOpenai?>(null) }
    var occupe by remember { mutableStateOf(false) }
    var cle by remember { mutableStateOf("") }
    var budget by remember { mutableStateOf("") }

    fun appliquer(r: ResumeOpenai) {
        resume = r
        budget = Openai.champBudget(r.budget.monthly)
    }

    LaunchedEffect(rechargement) {
        try {
            appliquer(client.appeler("openai.usage", ResumeOpenai.serializer()))
            autorise = true
        } catch (e: RpcException) {
            if (e.code == "refuse" || e.code == "inconnu" || e.code == "method_not_found") autorise = false
        } catch (e: Exception) {
            // réseau coupé : on garde le dernier relevé
        }
    }

    /** Appel qui renvoie le résumé ; `fait` s'affiche en cas de succès, l'erreur du serveur sinon. */
    fun changer(methode: String, params: JsonObject, fait: String?, apres: () -> Unit = {}) {
        portee.launch {
            occupe = true
            try {
                appliquer(client.appeler(methode, ResumeOpenai.serializer(), params))
                apres()
                if (fait != null) avis.dire(fait)
            } catch (e: Exception) {
                avis.dire(e.texte(), long = true)
            } finally {
                occupe = false
            }
        }
    }

    val s = resume
    if (!autorise || s == null) return
    val c = s.codex
    val a = s.api
    val b = s.budget

    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                Text(
                    "OpenAI et Codex", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.semantics { heading() },
                )
                OutlinedButton(
                    onClick = { changer("openai.usage", buildJsonObject { put("refresh", true) }, null) },
                    enabled = !occupe,
                ) { Text(if (occupe) "En cours…" else "Actualiser") }
            }

            Titre("Codex (abonnement)")
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Chiffre("Aujourd'hui", Openai.jetons(c.today.total), "jetons", Modifier.weight(1f))
                Chiffre("Ce mois", Openai.jetons(c.month.total), Openai.sessions(c.sessions), Modifier.weight(1f))
            }
            if (c.limits.isEmpty()) {
                Discret("Limites de l'abonnement inconnues : elles apparaissent après une première session Codex.")
            } else {
                c.limits.forEach { Jauge("Limite ${it.name}", it.usedPct, Openai.remise(it.resetsAt)) }
            }

            Titre("API OpenAI (à l'usage)")
            if (a.key) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Chiffre("Ce mois", Openai.dollars(a.month), "", Modifier.weight(1f))
                    Chiffre("Aujourd'hui", Openai.dollars(a.today), "", Modifier.weight(1f))
                }
                if ((b.monthly ?: 0.0) > 0) {
                    Jauge("Budget du mois", b.pct, "${Openai.dollars(a.month)} sur ${Openai.dollars(b.monthly)}")
                }
                a.error?.takeIf { it.isNotBlank() }?.let {
                    Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
                }
                if (a.at != null) Discret("Relevé ${Format.ilYA(a.at)} (toutes les heures).")
            } else {
                Discret(
                    "Aucune clé : crée une clé d'administration sur platform.openai.com " +
                        "(Organisation → Admin keys) et colle-la ici. Elle reste sur le serveur.",
                )
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    cle, { cle = it }, Modifier.weight(1f), singleLine = true,
                    label = { Text(if (a.key) "Nouvelle clé (sk-admin-…)" else "Clé d'administration (sk-admin-…)") },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, keyboardType = KeyboardType.Password,
                    ),
                    enabled = !occupe,
                )
                FilledTonalButton(
                    onClick = { changer("openai.key", buildJsonObject { put("key", cle.trim()) }, "Clé enregistrée.", apres = { cle = "" }) },
                    enabled = !occupe && cle.isNotBlank(),
                ) { Text(if (a.key) "Remplacer" else "Enregistrer") }
            }
            if (a.key) {
                OutlinedButton(
                    onClick = { changer("openai.key", buildJsonObject { put("key", "") }, "Clé effacée.", apres = { cle = "" }) },
                    enabled = !occupe,
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                ) { Text("Effacer la clé") }
            }

            Text("Budget mensuel (dollars, vide pour aucun)", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    budget, { budget = it }, Modifier.weight(1f), singleLine = true,
                    label = { Text("Budget en $") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    enabled = !occupe,
                )
                FilledTonalButton(
                    onClick = {
                        Openai.budget(budget).fold(
                            onSuccess = { v ->
                                changer(
                                    "openai.budget",
                                    buildJsonObject { if (v == null) put("amount", JsonNull) else put("amount", v) },
                                    if (v == null) "Budget retiré." else "Budget enregistré.",
                                )
                            },
                            onFailure = { avis.dire(it.texte(), long = true) },
                        )
                    },
                    enabled = !occupe,
                ) { Text("Fixer") }
            }
            Discret("Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %.")
        }
    }
}

@Composable
private fun Titre(texte: String) {
    Text(texte, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.semantics { heading() })
}

@Composable
private fun Discret(texte: String) {
    Text(texte, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun Chiffre(titre: String, valeur: String, detail: String, modifier: Modifier = Modifier) {
    Column(modifier.clearAndSetSemantics { contentDescription = listOf(titre, valeur, detail).filter { it.isNotEmpty() }.joinToString(" ") }) {
        Text(titre, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(valeur, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
        if (detail.isNotEmpty()) Discret(detail)
    }
}

/** Jauge : gris neutre, orange dès 80 %, rouge à 100 % ; le pourcentage est aussi écrit en toutes lettres. */
@Composable
private fun Jauge(titre: String, pct: Double?, detail: String) {
    val niveau = Openai.niveau(pct)
    val couleur: Color = when (niveau) {
        NiveauJauge.Erreur -> MaterialTheme.colorScheme.error
        NiveauJauge.Avertissement -> Avertissement
        NiveauJauge.Normal -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Column(
        Modifier.fillMaxWidth().clearAndSetSemantics {
            contentDescription = "$titre : ${Openai.pourcent(pct)}" + if (detail.isNotEmpty()) ", $detail" else ""
        },
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(titre, style = MaterialTheme.typography.bodyMedium)
            Text(Openai.pourcent(pct), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, color = if (niveau == NiveauJauge.Normal) MaterialTheme.colorScheme.onSurface else couleur)
        }
        LinearProgressIndicator(
            progress = { Openai.part(pct) }, modifier = Modifier.fillMaxWidth(),
            color = couleur, trackColor = MaterialTheme.colorScheme.surfaceContainerHighest,
        )
        if (detail.isNotEmpty()) Discret(detail)
    }
}
