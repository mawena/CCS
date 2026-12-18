package com.mawena.ccs.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Connexions
import com.mawena.ccs.logique.Format
import com.mawena.ccs.logique.NiveauConnexion
import com.mawena.ccs.reseau.AlerteConnexion
import com.mawena.ccs.reseau.MachineConnexions
import com.mawena.ccs.reseau.ReponseConnexions
import com.mawena.ccs.reseau.RpcException
import com.mawena.ccs.reseau.TableauConnexions

/**
 * Tableau des connexions (`pages-connections.js`, phase 104) : alertes en tête, puis une carte par
 * machine (Claude, Codex, clés d'API) et les machines injoignables. Réservé au super-administrateur :
 * si le pont répond « refuse » (ou ne connaît pas la méthode), la section reste masquée.
 * `rechargement` change à chaque relecture de l'écran des comptes, ce qui relit aussi le tableau.
 */
@Composable
fun CarteConnexions(modele: ModeleAppli, rechargement: Int) {
    val client = modele.depot.client
    var autorise by remember { mutableStateOf(true) }
    var charge by remember { mutableStateOf(false) }
    var tableau by remember { mutableStateOf<TableauConnexions?>(null) }
    LaunchedEffect(rechargement) {
        try {
            tableau = client.appeler("connections.board", ReponseConnexions.serializer()).board
            charge = true
            autorise = true
        } catch (e: RpcException) {
            if (e.code == "refuse" || e.code == "inconnu" || e.code == "method_not_found") autorise = false
        } catch (e: Exception) {
            // réseau coupé : on garde le dernier relevé
        }
    }
    if (!autorise || !charge) return
    val b = tableau
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                Text(
                    "Connexions", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.semantics { heading() },
                )
                if (b?.at != null) {
                    Text("relevé ${Format.ilYA(b.at)}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (b == null) {
                Text(
                    "Pas encore de relevé : il arrive avec la prochaine synchronisation des machines (3 min au plus).",
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                if (b.alerts.isEmpty()) {
                    Text("Toutes les connexions sont en ordre.", style = MaterialTheme.typography.bodyMedium, color = Reussite)
                } else {
                    b.alerts.forEach { LigneAlerte(it) }
                }
                b.machines.forEach { VueMachine(it, b.providers) }
                b.unreachable.forEach { u ->
                    val texte = "${u.id} : injoignable" + if (u.why.isNotBlank()) " (${u.why})" else ""
                    Surface2 {
                        Text(
                            texte, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(12.dp).semantics { contentDescription = "Machine $texte" },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun Surface2(contenu: @Composable () -> Unit) {
    androidx.compose.material3.Surface(
        Modifier.fillMaxWidth(), shape = RoundedCornerShape(10.dp),
        color = MaterialTheme.colorScheme.surfaceContainerHigh, content = contenu,
    )
}

@Composable
private fun couleurNiveau(n: NiveauConnexion): Color = when (n) {
    NiveauConnexion.Bon -> Reussite
    NiveauConnexion.Erreur -> MaterialTheme.colorScheme.error
    NiveauConnexion.Neutre -> MaterialTheme.colorScheme.outline
}

/** Alerte : lisere à gauche rouge (error), orange (warn) ou gris (info). */
@Composable
private fun LigneAlerte(a: AlerteConnexion) {
    val lisere = when (a.level) {
        "error" -> MaterialTheme.colorScheme.error
        "warn" -> Avertissement
        else -> MaterialTheme.colorScheme.outline
    }
    val gravite = when (a.level) { "error" -> "Erreur"; "warn" -> "Avertissement"; else -> "Information" }
    Row(
        Modifier.fillMaxWidth().height(IntrinsicSize.Min).clearAndSetSemantics { contentDescription = "$gravite : ${a.text}" },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.width(4.dp).fillMaxHeight().background(lisere, RoundedCornerShape(2.dp)))
        Text(a.text, Modifier.padding(start = 10.dp), style = MaterialTheme.typography.bodyMedium)
    }
}

/** Une machine : nom, Claude, Codex, clés. Lue d'un seul bloc par TalkBack. */
@Composable
private fun VueMachine(m: MachineConnexions, fournisseurs: List<String>) {
    Surface2 {
        Column(
            Modifier.padding(12.dp).clearAndSetSemantics { contentDescription = Connexions.description(m, fournisseurs) },
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(m.id, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
            LigneEtat("Claude", m.claude.state, Connexions.detailClaude(m))
            LigneEtat("Codex", m.codex.state, Connexions.detailCodex(m))
            fournisseurs.forEach { f ->
                LigneEtat("Clé $f", if (m.keys[f] == true) "ok" else "absent", "")
            }
        }
    }
}

/** « ● Claude  connecté  compte · expire dans 3 j » : point coloré, mais aussi le mot (jamais la couleur seule). */
@Composable
private fun LigneEtat(titre: String, etat: String, detail: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Pastille(couleurNiveau(Connexions.niveau(etat)), 9.dp)
        Column {
            Text(
                "$titre · ${Connexions.libelle(etat)}", style = MaterialTheme.typography.bodyMedium,
                color = if (etat == "dead") MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface,
            )
            if (detail.isNotEmpty()) {
                Text(detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
