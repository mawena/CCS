package com.mawena.ccs.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Format
import com.mawena.ccs.reseau.Extrait
import com.mawena.ccs.reseau.ListeProjets
import com.mawena.ccs.reseau.PeriodeRecherche
import com.mawena.ccs.reseau.Recherche
import com.mawena.ccs.reseau.ResultatRecherche
import com.mawena.ccs.reseau.ResultatsRecherche
import kotlinx.coroutines.delay
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Recherche dans le texte de toutes les conversations (`conversations.search_all`, phase 76) :
 * filtre par projet (envoyé au serveur en `cwd`) et par date (appliqué ici sur `updated_at`),
 * extraits surlignés ; un appui ouvre la conversation.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EcranRecherche(modele: ModeleAppli, retour: () -> Unit, ouvrirChat: (DestChat) -> Unit) {
    val client = modele.depot.client
    var requete by rememberSaveable { mutableStateOf("") }
    var projet by rememberSaveable { mutableStateOf<String?>(null) }
    var periode by rememberSaveable { mutableStateOf(PeriodeRecherche.Tout) }
    var projets by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var menuProjets by remember { mutableStateOf(false) }
    var resultats by remember { mutableStateOf<ResultatsRecherche?>(null) }
    var enCours by remember { mutableStateOf(false) }
    var erreur by remember { mutableStateOf<String?>(null) }
    var essai by remember { mutableIntStateOf(0) }

    // Liste des projets pour le filtre (cwd, nom)
    LaunchedEffect(Unit) {
        runCatching { client.appeler("projects.list", ListeProjets.serializer()) }.onSuccess { r ->
            projets = r.projets.map { it.cwd!! to it.name.ifBlank { Format.base(it.cwd) } }
        }
    }

    // Recherche après 400 ms sans frappe ; le serveur lit les journaux, inutile de le harceler.
    LaunchedEffect(requete, projet, essai) {
        val q = requete.trim()
        erreur = null
        if (q.length < Recherche.MIN) {
            resultats = null
            enCours = false
            return@LaunchedEffect
        }
        delay(400)
        enCours = true
        try {
            resultats = client.appeler("conversations.search_all", ResultatsRecherche.serializer(), buildJsonObject {
                put("query", q)
                put("limit", 50)
                projet?.let { put("cwd", it) }
            })
        } catch (e: Exception) {
            erreur = e.texte()
        } finally {
            enCours = false
        }
    }

    Column(Modifier.fillMaxSize()) {
        BarreHaut("Recherche", sousTitre = "Dans toutes les conversations", retour = retour)
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            item {
                OutlinedTextField(
                    value = requete,
                    onValueChange = { requete = it.take(Recherche.MAX) },
                    placeholder = { Text("Mots à chercher") },
                    leadingIcon = { Icon(Icons.Filled.Search, null) },
                    trailingIcon = {
                        if (requete.isNotEmpty()) IconButton(onClick = { requete = "" }) { Icon(Icons.Filled.Clear, "Effacer") }
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            item {
                Box {
                    OutlinedButton(onClick = { menuProjets = true }, Modifier.fillMaxWidth()) {
                        Icon(Icons.Filled.Folder, null, Modifier.padding(end = 8.dp))
                        val nom = projets.firstOrNull { it.first == projet }?.second ?: projet?.let { Format.base(it) }
                        Text(nom ?: "Tous les projets", maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    DropdownMenu(expanded = menuProjets, onDismissRequest = { menuProjets = false }) {
                        DropdownMenuItem(text = { Text("Tous les projets") }, onClick = { projet = null; menuProjets = false })
                        projets.forEach { (cwd, nom) ->
                            DropdownMenuItem(text = { Text(nom) }, onClick = { projet = cwd; menuProjets = false })
                        }
                    }
                }
            }
            item {
                val choix = PeriodeRecherche.entries
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    choix.forEachIndexed { i, p ->
                        SegmentedButton(
                            selected = p == periode, onClick = { periode = p },
                            shape = SegmentedButtonDefaults.itemShape(i, choix.size),
                            icon = {},
                        ) { Text(p.libelle, maxLines = 1, style = MaterialTheme.typography.labelMedium) }
                    }
                }
            }
            val r = resultats
            val montres = r?.let { Recherche.filtrer(it.results, periode) }.orEmpty()
            when {
                erreur != null -> item { EtatErreur(erreur!!) { essai++ } }
                enCours -> item { Chargement("Recherche dans les journaux…") }
                r == null || montres.isEmpty() -> item {
                    EtatVide(Recherche.vide(requete, r)) {
                        if (r != null && r.results.isNotEmpty() && periode != PeriodeRecherche.Tout) {
                            OutlinedButton(onClick = { periode = PeriodeRecherche.Tout }) { Text("Chercher sur toute la période") }
                        }
                    }
                }
                else -> {
                    item {
                        Text(Recherche.note(r, montres), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    items(montres, key = { it.path.ifEmpty { it.sessionId } }) { res ->
                        CarteResultat(res) {
                            ouvrirChat(DestChat(res.cwd, res.sessionId, res.path, res.title.ifBlank { null }))
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CarteResultat(r: ResultatRecherche, ouvrir: () -> Unit) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = ouvrir),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(
                r.title.ifBlank { "Sans titre" },
                style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold,
                maxLines = 2, overflow = TextOverflow.Ellipsis,
            )
            Text(
                "${Format.base(r.cwd)} · ${Format.ilYA(r.misAJour)}",
                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            r.hits.forEach { ExtraitSurligne(it) }
        }
    }
}

@Composable
private fun ExtraitSurligne(e: Extrait) {
    val fond = MaterialTheme.colorScheme.tertiaryContainer
    val encre = MaterialTheme.colorScheme.onTertiaryContainer
    val texte: AnnotatedString = buildAnnotatedString {
        withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append(Recherche.role(e.role) + " : ") }
        Recherche.morceaux(e.excerpt, e.marks).forEach { (morceau, surligne) ->
            if (surligne) withStyle(SpanStyle(background = fond, color = encre, fontWeight = FontWeight.SemiBold)) { append(morceau) }
            else append(morceau)
        }
    }
    Text(texte, style = MaterialTheme.typography.bodySmall, maxLines = 4, overflow = TextOverflow.Ellipsis)
}
