package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.mawena.ccs.logique.Entree

/**
 * Clavier à distance : saisie envoyée au fil de la frappe, bloc de texte, touches spéciales,
 * flèches et modificateurs collants (Ctrl, Alt, Maj, Super), relâchés après la touche suivante.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun EcranClavier(modele: ModeleAppli) {
    val etat = rememberEtatEntree(modele, Entree.Genre.Clavier)
    val mods = remember { mutableStateListOf<String>() }
    var direct by remember { mutableStateOf("") }
    var bloc by remember { mutableStateOf("") }

    /** Envoie avec les modificateurs collants, puis les relâche s'ils ont servi. */
    fun envoyer(evenements: List<Entree.Evenement>) {
        if (evenements.isEmpty()) return
        if (mods.isEmpty()) return etat.envoyer(evenements)
        etat.envoyer(evenements.map { Entree.avecMods(it, mods) })
        mods.clear()
    }

    fun touche(nom: String) = envoyer(listOf(Entree.touche(nom)))

    Column(Modifier.fillMaxSize()) {
        BarreHaut("Clavier", sousTitre = "Saisie sur une autre machine")
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            ChoixCibleEntree(etat, Modifier.fillMaxWidth())
            val actif = etat.cible != null

            Text("Saisie directe", style = MaterialTheme.typography.titleSmall)
            OutlinedTextField(
                value = direct,
                onValueChange = { nouveau ->
                    envoyer(Entree.saisie(direct, nouveau))
                    direct = nouveau
                },
                enabled = actif,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("Chaque frappe part tout de suite") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Text, imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { touche("Enter"); direct = "" }),
            )

            Text("Modificateurs", style = MaterialTheme.typography.titleSmall)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Entree.LIBELLES_MODS.forEach { (nom, libelle) ->
                    FilterChip(
                        selected = nom in mods,
                        onClick = { if (nom in mods) mods.remove(nom) else mods.add(nom) },
                        label = { Text(libelle) },
                        enabled = actif,
                    )
                }
            }

            Text("Touches", style = MaterialTheme.typography.titleSmall)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                (Entree.SPECIALES + Entree.FLECHES).forEach { (nom, libelle) ->
                    OutlinedButton(onClick = { touche(nom) }, enabled = actif) { Text(libelle) }
                }
            }

            Text("Bloc de texte", style = MaterialTheme.typography.titleSmall)
            OutlinedTextField(
                value = bloc,
                onValueChange = { bloc = it },
                enabled = actif,
                modifier = Modifier.fillMaxWidth(),
                placeholder = { Text("Texte envoyé d'un coup") },
                minLines = 3,
            )
            Button(
                onClick = { etat.envoyer(Entree.Texte(bloc)); bloc = "" },
                enabled = actif && bloc.isNotEmpty(),
            ) { Text("Envoyer") }
        }
    }
}
