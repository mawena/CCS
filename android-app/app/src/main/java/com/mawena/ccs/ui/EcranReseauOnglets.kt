package com.mawena.ccs.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/** Onglet Réseau : sous-onglets Réseau, Son, Clavier et Souris (comme la version web). */
@Composable
fun EcranReseauOnglets(modele: ModeleAppli) {
    val sous by modele.sousOngletReseau.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize()) {
        TabRow(selectedTabIndex = sous.ordinal, modifier = Modifier.fillMaxWidth()) {
            SousOngletReseau.entries.forEach { o ->
                Tab(
                    selected = o == sous,
                    onClick = { modele.sousOngletReseau.value = o },
                    text = { Text(o.titre, maxLines = 1) },
                )
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when (sous) {
                SousOngletReseau.Reseau -> EcranReseau(modele)
                SousOngletReseau.Son -> EcranSon(modele)
                SousOngletReseau.Clavier -> EcranClavier(modele)
                SousOngletReseau.Souris -> EcranSouris(modele)
            }
        }
    }
}
