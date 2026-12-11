package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.mawena.ccs.reseau.EtatSecours
import com.mawena.ccs.reseau.MaillonSecours
import com.mawena.ccs.reseau.Secours
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add

/**
 * « Secours quand Claude est plein » : la chaîne des fournisseurs essayés dans l'ordre quand tous
 * les comptes Claude sont pleins. Monter, descendre, retirer, ajouter un maillon ; remettre à prêt
 * un maillon épuisé ; donner la clé d'un maillon gratuit qui n'en a pas (ou ouvrir la page où la créer) ;
 * revenir à l'ordre recommandé. Les clés ne sont jamais relues.
 */
@Composable
internal fun CarteSecours(modele: ModeleAppli, s: EtatSecours, maj: (EtatSecours) -> Unit) {
    val avis = LocalAvis.current
    val portee = rememberCoroutineScope()
    val client = modele.depot.client
    var occupe by remember { mutableStateOf(false) }
    var menuAjout by remember { mutableStateOf(false) }
    var aRetirer by remember { mutableStateOf<Int?>(null) }

    /** Appel qui renvoie l'état de la chaîne ; `fait` s'affiche en cas de succès. */
    fun changer(methode: String, params: JsonObject, fait: String, apres: () -> Unit = {}) {
        portee.launch {
            occupe = true
            try {
                maj(client.appeler(methode, EtatSecours.serializer(), params))
                apres()
                avis.dire(fait)
            } catch (e: Exception) {
                avis.dire(e.texte(), long = true)
            } finally {
                occupe = false
            }
        }
    }

    fun chaine(liens: List<String>, fait: String) =
        changer("fallback.set", buildJsonObject { putJsonArray("chain") { liens.forEach { add(it) } } }, fait)

    val liens = Secours.liens(s)
    val ajoutables = Secours.ajoutables(s)
    val horsOrdre = Secours.horsOrdreRecommande(s)

    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Pastille(if (s.enabled && s.chain.isNotEmpty()) Reussite else MaterialTheme.colorScheme.outline, 12.dp)
                Column(Modifier.weight(1f)) {
                    Text("Secours quand Claude est plein", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text("Fournisseurs essayés dans l'ordre", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if (occupe) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            }
            if (s.chain.isEmpty()) {
                Text("Aucun secours : les chats attendent qu'un compte se libère.", style = MaterialTheme.typography.bodyMedium)
            }
            s.chain.forEachIndexed { i, m ->
                if (i > 0) HorizontalDivider()
                LigneMaillon(
                    m, i, s.chain.size, occupe,
                    monter = { chaine(Secours.deplacer(liens, i, -1), "${m.label} monté.") },
                    descendre = { chaine(Secours.deplacer(liens, i, 1), "${m.label} descendu.") },
                    retirer = { aRetirer = i },
                    remettre = { changer("fallback.clear", buildJsonObject { put("name", m.name) }, "${m.label} remis à prêt.") },
                    cle = { k, apres -> changer("fallback.key", buildJsonObject { put("name", m.name); put("key", k) }, "Clé de ${m.label} enregistrée.", apres) },
                )
            }
            if (ajoutables.isNotEmpty() || horsOrdre) Row(
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (ajoutables.isNotEmpty()) Box {
                    OutlinedButton(onClick = { menuAjout = true }, enabled = !occupe) {
                        Icon(Icons.Filled.Add, null, Modifier.size(18.dp))
                        Text("Ajouter", Modifier.padding(start = 6.dp))
                    }
                    DropdownMenu(menuAjout, { menuAjout = false }) {
                        ajoutables.forEach { c ->
                            DropdownMenuItem(
                                text = { Text("${c.label} (${Secours.cout(c.free)})") },
                                onClick = {
                                    menuAjout = false
                                    chaine(liens + c.name, "${c.label} ajouté.")
                                },
                            )
                        }
                    }
                }
                if (horsOrdre) {
                    TextButton(
                        onClick = { changer("fallback.reset", buildJsonObject { }, "Ordre recommandé rétabli.") },
                        enabled = !occupe,
                        colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
                    ) { Text("Ordre recommandé") }
                }
            }
        }
    }

    aRetirer?.let { i ->
        val m = s.chain.getOrNull(i)
        if (m == null) {
            aRetirer = null
        } else {
            Confirmation(
                titre = "Retirer ${m.label} ?",
                texte = if (s.chain.size == 1) "C'est le dernier maillon : le secours sera désactivé."
                else "${m.label} ne sera plus essayé quand Claude est plein.",
                confirmer = "Retirer",
                danger = true,
                surOui = {
                    aRetirer = null
                    chaine(Secours.retirer(liens, i), "${m.label} retiré.")
                },
                surNon = { aRetirer = null },
            )
        }
    }
}

@Composable
private fun LigneMaillon(
    m: MaillonSecours,
    i: Int,
    n: Int,
    occupe: Boolean,
    monter: () -> Unit,
    descendre: () -> Unit,
    retirer: () -> Unit,
    remettre: () -> Unit,
    cle: (String, () -> Unit) -> Unit,
) {
    var saisie by remember(m.name) { mutableStateOf("") }
    val uri = LocalUriHandler.current
    val couleur = when (m.state) {
        "pret" -> Reussite
        "epuise" -> Avertissement
        else -> MaterialTheme.colorScheme.outline
    }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${i + 1}.", Modifier.padding(end = 8.dp), style = MaterialTheme.typography.bodyMedium)
            Column(Modifier.weight(1f)) {
                Text(m.label.ifBlank { m.name }, style = MaterialTheme.typography.bodyLarge)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Pastille(couleur, 8.dp)
                    Text(
                        "${Secours.etat(m)} · ${Secours.cout(m.free)}",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            IconButton(onClick = monter, enabled = !occupe && i > 0) { Icon(Icons.Filled.ArrowUpward, "Monter") }
            IconButton(onClick = descendre, enabled = !occupe && i < n - 1) { Icon(Icons.Filled.ArrowDownward, "Descendre") }
            IconButton(onClick = retirer, enabled = !occupe) { Icon(Icons.Filled.Close, "Retirer") }
        }
        if (m.state == "epuise") {
            OutlinedButton(onClick = remettre, enabled = !occupe) { Text("Remettre à prêt") }
        }
        if (m.state == "sans_cle" && m.free) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    saisie, { saisie = it }, Modifier.weight(1f), singleLine = true,
                    label = { Text("Clé de ${m.label.ifBlank { m.name }}") },
                    visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(
                        capitalization = KeyboardCapitalization.None, autoCorrectEnabled = false, keyboardType = KeyboardType.Password,
                    ),
                    enabled = !occupe,
                )
                FilledTonalButton(
                    onClick = { cle(saisie.trim()) { saisie = "" } },
                    enabled = !occupe && saisie.isNotBlank(),
                ) { Text("Enregistrer") }
            }
        }
        val lienCle = m.keyUrl
        if (m.state == "sans_cle" && !lienCle.isNullOrBlank()) {
            TextButton(
                onClick = { runCatching { uri.openUri(lienCle) } },
                colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
            ) { Text("Créer une clé") }
        }
    }
}
