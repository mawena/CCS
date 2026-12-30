package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.ListItemDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/** « Voir en tant que » (administrateur) : son compte, puis les autres comptes du serveur. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FeuilleComptesVus(modele: ModeleAppli, fermer: () -> Unit) {
    val comptes by modele.comptes.collectAsStateWithLifecycle()
    val vu by modele.compte.collectAsStateWithLifecycle()
    val identifiants by modele.identifiants.collectAsStateWithLifecycle()
    ModalBottomSheet(onDismissRequest = fermer) {
        Column(Modifier.fillMaxWidth().navigationBarsPadding().verticalScroll(rememberScrollState())) {
            Text("Voir en tant que", Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.titleLarge)
            Text(
                "Toute l'application montre les projets, sessions et machines du compte choisi. Jarvis, le coffre et les demandes root restent les tiens.",
                Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            (listOf("") + comptes).forEach { c ->
                val choisi = c == vu
                ListItem(
                    headlineContent = { Text(c.ifEmpty { identifiants?.utilisateur.orEmpty().ifEmpty { "Mon compte" } }) },
                    supportingContent = { Text(if (c.isEmpty()) "ton compte" else "voir ses sessions") },
                    leadingContent = { Icon(if (c.isEmpty()) Icons.Filled.Person else Icons.Filled.Visibility, null) },
                    trailingContent = if (choisi) ({ Icon(Icons.Filled.Check, null) }) else null,
                    colors = ListItemDefaults.colors(containerColor = Color.Transparent),
                    modifier = Modifier.selectable(selected = choisi, role = Role.RadioButton) { fermer(); modele.regarder(c) },
                )
            }
        }
    }
}

/** Bandeau, sur tous les écrans, tant qu'on regarde un autre compte que le sien. */
@Composable
fun BandeauCompte(modele: ModeleAppli) {
    val compte by modele.compte.collectAsStateWithLifecycle()
    if (compte.isEmpty()) return
    Surface(color = MaterialTheme.colorScheme.tertiaryContainer, contentColor = MaterialTheme.colorScheme.onTertiaryContainer, modifier = Modifier.fillMaxWidth()) {
        Row(
            Modifier.padding(start = 16.dp, end = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Icon(Icons.Filled.Visibility, null, Modifier.size(18.dp))
            Text(
                "Tu regardes les sessions de $compte", Modifier.weight(1f),
                style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold,
            )
            TextButton(onClick = { modele.regarder("") }) { Text("Revenir") }
        }
    }
}
