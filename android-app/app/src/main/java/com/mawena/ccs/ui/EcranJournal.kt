package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.mawena.ccs.reseau.ActionJournal
import com.mawena.ccs.reseau.Journal
import com.mawena.ccs.reseau.Parc
import com.mawena.ccs.reseau.PeriodeRecherche
import com.mawena.ccs.reseau.Recherche
import com.mawena.ccs.reseau.ReponseJournal
import com.mawena.ccs.reseau.ReponseParc
import kotlinx.serialization.json.put

/**
 * Journal des actions de toutes les machines (`machines.journal`, comme `journal.js`) : bascules de
 * comptes, synchronisations, commandes root, coffre, tâches déléguées, avec leur résultat.
 */
@Composable
fun EcranJournal(modele: ModeleAppli, retour: () -> Unit) {
    var type by rememberSaveable { mutableStateOf<String?>(null) }
    var machine by rememberSaveable { mutableStateOf<String?>(null) }
    var periode by rememberSaveable { mutableStateOf(PeriodeRecherche.Tout) }
    var essai by remember { mutableIntStateOf(0) }
    var enCours by remember { mutableStateOf(true) }
    val reponses = remember { mutableStateMapOf<String, ReponseParc<ReponseJournal>>() }

    LaunchedEffect(type, periode, essai) {
        reponses.clear()
        enCours = true
        val depuis = Recherche.depuis(periode, System.currentTimeMillis() / 1000.0)
        Parc.interroger(modele.depot.client, "machines.journal", ReponseJournal.serializer(), {
            put("limit", Journal.LIMITE)
            type?.let { put("type", it) }
            depuis?.let { put("since", it) }
        }) { reponses[it.cible.id] = it }
        enCours = false
    }

    val ordre = reponses.values.sortedWith(compareBy({ it.cible.id.isNotEmpty() }, { it.cible.nom }))
    val lues = ordre.mapNotNull { it.valeur?.entries }
    val jours = Journal.parJour(lues, machine)
    val filtre = type != null || machine != null || periode != PeriodeRecherche.Tout

    Column(Modifier.fillMaxSize()) {
        BarreHaut("Journal", sousTitre = "Actions de toutes les machines", retour = retour) {
            IconButton(onClick = { essai++ }) { Icon(Icons.Filled.Refresh, "Actualiser") }
        }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 16.dp)) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Choix(type?.let { Journal.TYPES[it] }, "Tous les types", Journal.TYPES.toList(), Modifier.weight(1f)) { type = it }
                        val noms = (Journal.machines(lues) + listOfNotNull(machine)).distinct()
                        Choix(machine, "Toutes les machines", noms.map { it to it }, Modifier.weight(1f)) { machine = it }
                    }
                    ChoixPeriode(periode) { periode = it }
                    if (reponses.isNotEmpty()) BandeauParc(ordre) { r -> r.entries.size.let { n -> "$n action${if (n > 1) "s" else ""}" } }
                }
            }
            jours.forEach { (jour, actions) ->
                item(key = "jour-$jour") { TitreSection(jour) }
                items(actions) { LigneAction(it) }
            }
            if (jours.isEmpty()) item {
                val erreur = reponses[""]?.message
                when {
                    enCours -> Chargement("Lecture du journal…")
                    lues.isEmpty() && erreur != null -> EtatErreur(erreur) { essai++ }
                    filtre -> EtatVide("Aucune action avec ces filtres.") {
                        OutlinedButton(onClick = { type = null; machine = null; periode = PeriodeRecherche.Tout }) { Text("Effacer les filtres") }
                    }
                    else -> EtatVide("Rien au journal pour l'instant.")
                }
            }
        }
    }
}

/** Filtre en menu ; la première ligne l'enlève. */
@Composable
private fun Choix(actuel: String?, tous: String, valeurs: List<Pair<String, String>>, modifier: Modifier, choisir: (String?) -> Unit) {
    var ouvert by remember { mutableStateOf(false) }
    Box(modifier) {
        OutlinedButton(onClick = { ouvert = true }, Modifier.fillMaxWidth()) { Text(actuel ?: tous, maxLines = 1, overflow = TextOverflow.Ellipsis) }
        DropdownMenu(expanded = ouvert, onDismissRequest = { ouvert = false }) {
            DropdownMenuItem(text = { Text(tous) }, onClick = { ouvert = false; choisir(null) })
            valeurs.forEach { (cle, nom) -> DropdownMenuItem(text = { Text(nom) }, onClick = { ouvert = false; choisir(cle) }) }
        }
    }
}

@Composable
private fun LigneAction(e: ActionJournal) {
    val discret = MaterialTheme.colorScheme.onSurfaceVariant
    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(Journal.heure(e.at), style = MaterialTheme.typography.labelMedium, color = discret)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(Journal.titre(e), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            e.command?.let { Text(it, style = MaterialTheme.typography.bodySmall, fontFamily = FontFamily.Monospace, maxLines = 4, overflow = TextOverflow.Ellipsis) }
            e.detail?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = discret) }
            Text("${Journal.TYPES[e.type] ?: e.type} · ${e.machine}", style = MaterialTheme.typography.labelSmall, color = discret)
        }
        if (e.result.isNotBlank()) Text(
            e.result, style = MaterialTheme.typography.labelMedium,
            color = when (Journal.ton(e.result)) {
                Journal.Ton.Echec -> MaterialTheme.colorScheme.error
                Journal.Ton.Attente -> Avertissement
                Journal.Ton.Neutre -> discret
            },
        )
    }
    HorizontalDivider()
}
