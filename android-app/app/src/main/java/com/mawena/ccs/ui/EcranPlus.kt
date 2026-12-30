package com.mawena.ccs.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Logout
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.BarChart
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.ListItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mawena.ccs.BuildConfig

/** Plus : machine pilotée, Jarvis, son partagé, réglages, terminaux, analyse, serveur, compte, version, version web, déconnexion. */
@Composable
fun EcranPlus(
    modele: ModeleAppli,
    ouvrirAnalyse: () -> Unit,
    ouvrirReglages: () -> Unit = {},
    ouvrirTerminaux: () -> Unit = {},
    ouvrirJarvis: () -> Unit = {},
    ouvrirCoffre: () -> Unit = {},
    ouvrirRecherche: () -> Unit = {},
    ouvrirJournal: () -> Unit = {},
) {
    val identifiants by modele.identifiants.collectAsStateWithLifecycle()
    val contexte = LocalContext.current
    val comptes by modele.comptes.collectAsStateWithLifecycle()
    val vu by modele.compte.collectAsStateWithLifecycle()
    var choixCompte by remember { mutableStateOf(false) }
    if (choixCompte) FeuilleComptesVus(modele) { choixCompte = false }
    var confirmer by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ListItem(
            headlineContent = { Text("Serveur") },
            supportingContent = { Text(identifiants?.serveur.orEmpty()) },
            leadingContent = { Icon(Icons.Filled.Dns, null) },
        )
        ListItem(
            headlineContent = { Text("Compte") },
            supportingContent = {
                Text(identifiants?.utilisateur.orEmpty() + when {
                    identifiants?.portier == true -> " · connexion Portier"
                    identifiants?.viaPortier == true -> " · Portier puis jeton d'appareil"
                    else -> " · jeton d'appareil"
                })
            },
            leadingContent = { Icon(Icons.Filled.Person, null) },
        )
        if (comptes.isNotEmpty()) ListItem(
            headlineContent = { Text("Voir en tant que") },
            supportingContent = { Text(vu.ifEmpty { "ton compte" }) },
            leadingContent = { Icon(Icons.Filled.Visibility, null) },
            modifier = Modifier.clickable { choixCompte = true },
        )
        ListItem(
            headlineContent = { Text("Parler à Jarvis") },
            supportingContent = { Text("Assistant vocal : sessions, travaux, rappels, « Hey Jarvis » écran éteint") },
            leadingContent = { Icon(Icons.Filled.GraphicEq, null) },
            modifier = Modifier.clickable(onClick = ouvrirJarvis),
        )
        ListItem(
            headlineContent = { Text("Recherche") },
            supportingContent = { Text("Conversations, fichiers et tâches, sur toutes les machines") },
            leadingContent = { Icon(Icons.Filled.Search, null) },
            modifier = Modifier.clickable(onClick = ouvrirRecherche),
        )
        ListItem(
            headlineContent = { Text("Journal") },
            supportingContent = { Text("Bascules, synchronisations, commandes root, coffre, tâches déléguées") },
            leadingContent = { Icon(Icons.Filled.History, null) },
            modifier = Modifier.clickable(onClick = ouvrirJournal),
        )
        ListItem(
            headlineContent = { Text("Coffre-fort") },
            supportingContent = { Text("Secrets (mots de passe, clés, jetons) partagés entre machines, remplissage navigateur") },
            leadingContent = { Icon(Icons.Filled.Key, null) },
            modifier = Modifier.clickable(onClick = { ouvrirCoffre() }),
        )
        ListItem(
            headlineContent = { Text("Réglages") },
            supportingContent = { Text("Thème, serveur, notifications du téléphone, réglages du serveur, appareils") },
            leadingContent = { Icon(Icons.Filled.Settings, null) },
            modifier = Modifier.clickable(onClick = ouvrirReglages),
        )
        ListItem(
            headlineContent = { Text("Terminaux") },
            supportingContent = { Text("Shell sur le serveur, clavier adapté") },
            leadingContent = { Icon(Icons.Filled.Terminal, null) },
            modifier = Modifier.clickable(onClick = ouvrirTerminaux),
        )
        ListItem(
            headlineContent = { Text("Analyse") },
            supportingContent = { Text("Usage par projet, modèle, compte et heure") },
            leadingContent = { Icon(Icons.Filled.BarChart, null) },
            modifier = Modifier.clickable(onClick = ouvrirAnalyse),
        )
        ListItem(
            headlineContent = { Text("Version de l'appli") },
            supportingContent = { Text(BuildConfig.VERSION_NAME) },
            leadingContent = { Icon(Icons.Filled.Info, null) },
        )
        ListItem(
            headlineContent = { Text("Ouvrir la version web") },
            leadingContent = { Icon(Icons.AutoMirrored.Filled.OpenInNew, null) },
            modifier = Modifier.clickable {
                identifiants?.serveur?.let {
                    runCatching { contexte.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("$it/"))) }
                }
            },
        )
        ListItem(
            headlineContent = { Text("Se déconnecter") },
            supportingContent = { Text("Oublie le jeton sur ce téléphone (il reste révocable depuis la version web).") },
            leadingContent = { Icon(Icons.AutoMirrored.Filled.Logout, null) },
            modifier = Modifier.clickable { confirmer = true },
        )
    }
    if (confirmer) {
        AlertDialog(
            onDismissRequest = { confirmer = false },
            title = { Text("Se déconnecter ?") },
            text = { Text("Il faudra appairer de nouveau ce téléphone.") },
            confirmButton = {
                TextButton(onClick = { confirmer = false; modele.deconnecter() }) { Text("Se déconnecter") }
            },
            dismissButton = { TextButton(onClick = { confirmer = false }) { Text("Annuler") } },
        )
    }
}
