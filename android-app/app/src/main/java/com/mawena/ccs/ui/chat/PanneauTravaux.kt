package com.mawena.ccs.ui.chat

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Travaux
import com.mawena.ccs.reseau.NoeudTravail
import com.mawena.ccs.reseau.TravauxChat
import com.mawena.ccs.ui.EtatErreur
import com.mawena.ccs.ui.EtatVide
import com.mawena.ccs.ui.Reussite
import com.mawena.ccs.ui.texte
import kotlinx.coroutines.delay
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Volet « Travaux » : l'arbre en direct de la conversation et de ses sous-agents (état, durée, étapes,
 * dernière étape). Relu toutes les 2 s tant qu'il est composé (la relecture s'arrête avec le volet).
 * Un appui sur un sous-agent appelle `ouvrir` avec son identifiant (comme sa pastille).
 */
@Composable
fun PanneauTravaux(modele: com.mawena.ccs.ui.ModeleAppli, chatId: String?, ouvrir: (String) -> Unit) {
    val client = modele.depot.client
    var donnees by remember { mutableStateOf<TravauxChat?>(null) }
    var erreur by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(chatId) {
        if (chatId == null) { erreur = "Le chat n'est pas encore ouvert."; return@LaunchedEffect }
        while (true) {
            try {
                donnees = client.appeler("chat.works", TravauxChat.serializer(), buildJsonObject { put("chat_id", chatId) })
                erreur = null
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                erreur = e.texte()
            }
            delay(Travaux.RELECTURE_MS)
        }
    }

    val t = donnees
    when {
        t == null && erreur != null -> EtatErreur(erreur ?: "")
        t == null -> Box(Modifier.fillMaxSize().padding(24.dp), Alignment.Center) { CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp) }
        else -> Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 8.dp)) {
            LigneRacine(t)
            if (t.agents.isEmpty()) {
                EtatVide("Les sous-agents lancés par la conversation apparaîtront ici, en arbre, avec leur état, leur durée et leurs étapes.")
            } else {
                t.agents.forEach { NoeudVue(it, 1, ouvrir) }
            }
        }
    }
}

@Composable
private fun LigneRacine(t: TravauxChat) {
    val faits = Travaux.faitsRacine(t)
    val titre = "Conversation · ${Travaux.moteur(t)}"
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(horizontal = 8.dp, vertical = 8.dp).semantics { contentDescription = "$titre. $faits" },
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(Modifier.size(20.dp), Alignment.Center) {
            if (t.state == "busy") CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
            else Icon(Icons.Filled.Forum, null, Modifier.size(16.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Column(Modifier.weight(1f)) {
            Text(titre, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold)
            Text(faits, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

/** Un sous-agent, puis ses enfants indentés derrière un trait vertical (un par niveau). */
@Composable
private fun NoeudVue(n: NoeudTravail, profondeur: Int, ouvrir: (String) -> Unit) {
    val type = Travaux.typeAffiche(n)
    val faits = Travaux.faitsNoeud(n)
    Column {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp)
                .clickable(onClickLabel = "Ouvrir ce sous-agent") { ouvrir(n.id) }
                .padding(horizontal = 8.dp, vertical = 6.dp)
                .semantics(mergeDescendants = true) {
                    contentDescription = "${n.name}${if (type.isNotEmpty()) ", $type" else ""}. $faits"
                },
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Box(Modifier.size(20.dp).padding(top = 2.dp), Alignment.Center) { MarqueNoeud(n.state) }
            Column(Modifier.weight(1f)) {
                Text(
                    if (type.isEmpty()) n.name else "${n.name}  $type",
                    style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium,
                    maxLines = 2, overflow = TextOverflow.Ellipsis,
                )
                Text(faits, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (n.state == "running" && n.last.isNotEmpty()) {
                    Text(
                        n.last, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace,
                        color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
        if (n.children.isNotEmpty()) {
            Row(Modifier.height(IntrinsicSize.Min).padding(start = 17.dp)) {
                Box(Modifier.width(1.dp).fillMaxHeight().background(MaterialTheme.colorScheme.outlineVariant))
                Column(Modifier.padding(start = 8.dp)) { n.children.forEach { NoeudVue(it, profondeur + 1, ouvrir) } }
            }
        }
    }
}

/** Rotation si en cours, coche verte si terminé, croix rouge si échoué, carré si arrêté. */
@Composable
private fun MarqueNoeud(etat: String) {
    when (etat) {
        "done" -> Icon(Icons.Filled.Check, null, Modifier.size(16.dp), tint = Reussite)
        "failed" -> Icon(Icons.Filled.Close, null, Modifier.size(16.dp), tint = MaterialTheme.colorScheme.error)
        "stopped" -> Icon(Icons.Filled.Stop, null, Modifier.size(16.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        else -> CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp)
    }
}
