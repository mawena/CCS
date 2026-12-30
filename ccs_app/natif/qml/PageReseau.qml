import QtQuick
import QtQuick.Layouts

// Page Réseau (web/reseau-onglets.js) : huit sous-onglets, un seul monté à la fois.
Page {
    id: p
    signal ouvrirBureau(string nom)
    readonly property var onglets: [["reseau", "Réseau", "globe"], ["bureaux", "Bureaux", "monitor"], ["sante", "Santé", "activity"], ["son", "Son", "volume"],
        ["pilotage", "Pilotage", "monitor"], ["clavier", "Clavier", "keyboard"], ["souris", "Souris", "mouse"], ["temporaire", "Temporaire", "plug"]]
    readonly property var fichiers: ({ reseau: "ReseauMachines", bureaux: "ReseauBureaux", sante: "ReseauSante", son: "ReseauSon",
        pilotage: "ReseauPilotage", clavier: "ReseauClavier", souris: "ReseauSouris", temporaire: "ReseauTemporaire" })
    property string onglet: "reseau"
    function choisir(cle) { if (!fichiers[cle]) cle = "reseau"; onglet = cle; Api.retenir("ccs.reseau.onglet", cle) }
    function bureau(nom) { choisir("bureaux"); ouvrirBureau(nom) }
    Component.onCompleted: { const c = Api.memoire("ccs.reseau.onglet", "reseau"); onglet = fichiers[c] ? c : "reseau" }

    ReseauOnglets { Layout.fillWidth: true; onglets: p.onglets; actuel: p.onglet; onChoisi: c => p.choisir(c) }
    Loader {
        id: vue
        Layout.fillWidth: true
        // quitter la page démonte le sous-onglet, comme sur le web (minuteries, accès temporaire)
        active: p.visible
        source: p.fichiers[p.onglet] + ".qml"
    }
    Connections {
        target: vue.item
        ignoreUnknownSignals: true
        function onOuvrirBureau(nom) { p.ouvrirBureau(nom) }
        function onVoirBureau(nom) { p.bureau(nom) }
    }
}
