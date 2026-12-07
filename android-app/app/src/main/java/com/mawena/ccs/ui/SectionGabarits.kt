package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mawena.ccs.reseau.CodecRpc
import com.mawena.ccs.reseau.GabaritChat
import com.mawena.ccs.reseau.GabaritLance
import com.mawena.ccs.reseau.Gabarits
import com.mawena.ccs.reseau.ListeGabarits
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * « Depuis un modèle » (phase 75, `templatePicker` de `chat-templates.js`) : les modèles de chat
 * enregistrés (`templates.list`) ; un appui lance le chat (`templates.start`) puis appelle `lance`.
 * Le crayon permet de retoucher le premier message pour ce lancement seulement (`overrides`).
 * Rien n'est affiché tant qu'aucun modèle n'est enregistré (ou si le pont ne connaît pas `templates.*`).
 */
@Composable
fun SectionGabarits(modele: ModeleAppli, lance: (GabaritLance, GabaritChat) -> Unit) {
    val client = modele.depot.client
    val portee = rememberCoroutineScope()
    val avis = LocalAvis.current
    var gabarits by remember { mutableStateOf<List<GabaritChat>>(emptyList()) }
    var occupe by remember { mutableStateOf(false) }
    var aRetoucher by remember { mutableStateOf<GabaritChat?>(null) }

    LaunchedEffect(Unit) {
        runCatching { client.appeler("templates.list", ListeGabarits.serializer()) }.onSuccess { gabarits = it.templates }
    }

    fun lancer(t: GabaritChat, message: String? = null) {
        if (occupe) return
        portee.launch {
            occupe = true
            try {
                val params = buildJsonObject {
                    put("id", t.id)
                    if (message != null) put("overrides", buildJsonObject { put("message", message) })
                }
                // délai long : le pont peut basculer de compte et joindre une autre machine avant d'ouvrir
                val r = CodecRpc.json.decodeFromJsonElement(
                    GabaritLance.serializer(), client.appeler("templates.start", params, delaiMs = 120_000),
                )
                avis.dire(Gabarits.avis(t.name, r))
                lance(r, t)
            } catch (e: Exception) {
                avis.dire(e.texte(), long = true)
            } finally {
                occupe = false
            }
        }
    }

    if (gabarits.isEmpty()) return
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("Depuis un modèle", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Surface(color = MaterialTheme.colorScheme.surfaceContainerHigh, shape = RoundedCornerShape(12.dp)) {
            Column(Modifier.fillMaxWidth().heightIn(max = 220.dp).verticalScroll(rememberScrollState()).padding(vertical = 4.dp)) {
                gabarits.forEach { t ->
                    Row(
                        Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable(enabled = !occupe) { lancer(t) }
                            .padding(start = 12.dp, top = 6.dp, bottom = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(t.name, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(
                                Gabarits.resume(t), maxLines = 1, overflow = TextOverflow.Ellipsis,
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        IconButton(onClick = { aRetoucher = t }, enabled = !occupe) {
                            Icon(Icons.Filled.Edit, "Modifier le message de « ${t.name} » avant de lancer")
                        }
                    }
                }
            }
        }
    }

    aRetoucher?.let { t ->
        var texte by remember(t.id) { mutableStateOf(t.message) }
        AlertDialog(
            onDismissRequest = { aRetoucher = null },
            title = { Text(t.name) },
            text = {
                OutlinedTextField(
                    texte, { texte = it }, label = { Text("Premier message") }, minLines = 3,
                    modifier = Modifier.fillMaxWidth(),
                )
            },
            confirmButton = { Button(onClick = { aRetoucher = null; lancer(t, texte) }, enabled = !occupe) { Text("Lancer") } },
            dismissButton = { TextButton(onClick = { aRetoucher = null }) { Text("Annuler") } },
        )
    }
}
