import QtQuick

// Champ d'un secret : masqué, sans prédiction. Le vider par `text = ""` efface aussi l'historique d'annulation.
Champ {
    echoMode: TextInput.Password
    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
}
