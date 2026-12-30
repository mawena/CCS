import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Sous-onglet Son (web/son.js) : appareils annoncés, flux, envoi d'un son, lecteurs MPRIS. Télécommande seulement.
ColumnLayout {
    id: s
    property var api: appels
    ReseauAppel { id: appels }
    spacing: 16
    property var lu: ({ devices: [], streams: [] })
    property string echec: ""
    property string source: ""
    property string sortie: ""
    property string vu: ""
    property var appareils: []
    property var flux: []
    property bool envoi: false
    property int tenus: 0                        // curseur de volume tenu : pas de redessin
    property string listesVues: ""
    readonly property var systemes: ({ linux: "PC Linux", macos: "Mac", windows: "PC Windows", android: "Android", ios: "iPhone", web: "Web", autre: "Appareil" })
    readonly property var sources: appareils.filter(d => d.capture)
    readonly property var sorties: appareils.filter(d => d.play)
    readonly property var lecteurs: appareils.filter(d => Array.isArray(d.players))
    function nom(n) { const d = appareils.find(x => x.device === n); return d && d.label || n }
    function ranger() {
        if (tenus > 0) return
        const t = JSON.stringify(lu)
        if (t === vu) return
        vu = t; appareils = lu.devices || []; flux = lu.streams || []
        const l = JSON.stringify([sources.map(d => [d.device, d.label]), sorties.map(d => [d.device, d.label])])
        if (l === listesVues) return
        listesVues = l
        if (!sources.some(d => d.device === source)) source = sources.length ? sources[0].device : ""
        if (!sorties.some(d => d.device === sortie)) { const d = sorties.find(x => x.device !== source) || sorties[0]; sortie = d ? d.device : "" }
        choixSource.elements = sources.map(d => [d.device, d.label])
        choixSortie.elements = sorties.map(d => [d.device, d.label])
    }
    function lire() { appels.appel("audio.list", {}, (r, e) => { echec = e ? e || "Son partagé indisponible." : ""; if (!e) { lu = r; ranger() } }) }
    onTenusChanged: if (tenus === 0) ranger()
    function commander(appareil, lecteur, commande, valeur) {
        const p = { device: appareil, player: lecteur.id, command: commande }
        if (valeur !== undefined && valeur !== null) p.value = valeur
        appels.appel("audio.control", p, (r, e) => { if (e) fen.dire(e, "error"); else bientot.restart() })
    }
    function envoyer() {
        if (!source || !sortie) return
        const a = source, b = sortie
        envoi = true
        appels.appel("audio.send", { source: a, target: b }, (r, e) => { envoi = false; if (e) { fen.dire(e, "error"); return } fen.dire("Son de " + nom(a) + " → " + nom(b) + "."); lire() })
    }
    Component.onCompleted: lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") s.lire() } }
    Timer { interval: 5000; running: true; repeat: true; onTriggered: s.lire() }
    Timer { id: bientot; interval: 600; onTriggered: s.lire() }

    Carte {
        ReseauTitre { icone: "activity"; text: "Son partagé" }
        ReseauNote { visible: s.echec !== ""; text: s.echec; color: Theme.erreur }
        ReseauNote { visible: !s.echec && !s.appareils.length; text: "Aucun appareil annoncé. Ouvre CCS sur le téléphone (écran Son), ou lance `ccs audio enable` sur un PC Linux." }
        ColumnLayout {
            visible: !s.echec; Layout.fillWidth: true; spacing: 8
            Repeater {
                model: s.appareils
                delegate: RowLayout {
                    id: ap
                    required property var modelData
                    Layout.fillWidth: true; spacing: 8
                    Texte { text: ap.modelData.label; font.weight: Font.DemiBold }
                    Texte { text: (s.systemes[ap.modelData.system] || ap.modelData.system) + " · " + ap.modelData.ip + " · " + ([ap.modelData.play && "joue", ap.modelData.capture && "capte"].filter(x => x).join(" · ") || "—"); color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
                }
            }
            Repeater {
                model: s.flux
                delegate: RowLayout {
                    id: fl
                    required property var modelData
                    Layout.fillWidth: true; spacing: 8
                    Icone { nom: "arrow-right-left"; taille: 14 }
                    Texte { text: s.nom(fl.modelData.source) + " → " + s.nom(fl.modelData.target); font.pixelSize: Theme.sm }
                    Bouton { petit: true; genre: "plat"; encre: Theme.erreur; text: "Arrêter"; onClicked: appels.appel("audio.stop", { stream: fl.modelData.stream }, (r, e) => { if (e) fen.dire(e, "error"); else s.lire() }) }
                    Item { Layout.fillWidth: true }
                }
            }
            Flow {
                visible: s.sources.length > 0 && s.sorties.length > 0; Layout.fillWidth: true; Layout.topMargin: 8; spacing: 8
                Texte { height: 44; text: "Envoyer le son de"; font.pixelSize: Theme.sm }
                Choix { id: choixSource; implicitWidth: 240; valeur: s.source; onChoisi: v => s.source = v; Accessible.name: "Source" }
                Texte { height: 44; text: "vers"; font.pixelSize: Theme.sm }
                Choix { id: choixSortie; implicitWidth: 240; valeur: s.sortie; onChoisi: v => s.sortie = v; Accessible.name: "Sortie" }
                Bouton { height: 44; icone: "play"; tailleIcone: 14; text: "Envoyer"; enabled: !s.envoi; onClicked: s.envoyer() }
            }
        }
    }
    Carte {
        ReseauTitre { icone: "play"; text: "Lecteurs" }
        ReseauNote { visible: !s.lecteurs.length; text: "Aucun PC ne rapporte ses lecteurs. Un PC relié au réseau maillé le fait seul avec CCS à jour ; sinon, lance `ccs audio enable` dessus." }
        Repeater {
            model: s.lecteurs
            delegate: ColumnLayout {
                id: pc
                required property var modelData
                Layout.fillWidth: true; Layout.bottomMargin: 8; spacing: 6
                ReseauNote { text: pc.modelData.label }
                ReseauNote { visible: !pc.modelData.players.length; text: "Aucun lecteur ouvert." }
                Repeater {
                    model: pc.modelData.players
                    delegate: ColumnLayout {
                        id: j
                        required property var modelData
                        Layout.fillWidth: true; spacing: 4
                        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 6
                            Icone { nom: j.modelData.status === "Playing" ? "play" : j.modelData.status === "Paused" ? "pause" : "stop"; taille: 14; couleur: Theme.encre }
                            Texte { text: j.modelData.name; font.weight: Font.DemiBold }
                            Texte { text: [j.modelData.artist, j.modelData.title].filter(x => x).join(" — ") || "(rien en cours)"; color: Theme.discret; font.pixelSize: Theme.sm; Layout.fillWidth: true }
                        }
                        Flow {
                            Layout.fillWidth: true; spacing: 4
                            Bouton { genre: "plat"; icone: "skip-back"; tailleIcone: 18; bulle: "Précédent"; enabled: j.modelData.can_prev !== false; onClicked: s.commander(pc.modelData.device, j.modelData, "prev") }
                            Bouton { genre: "plat"; icone: j.modelData.status === "Playing" ? "pause" : "play"; tailleIcone: 18; bulle: j.modelData.status === "Playing" ? "Pause" : "Lecture"; enabled: j.modelData.can_pause !== false || j.modelData.can_play !== false; onClicked: s.commander(pc.modelData.device, j.modelData, "toggle") }
                            Bouton { genre: "plat"; icone: "skip-forward"; tailleIcone: 18; bulle: "Suivant"; enabled: j.modelData.can_next !== false; onClicked: s.commander(pc.modelData.device, j.modelData, "next") }
                            Bouton { visible: !!j.modelData.can_seek; genre: "plat"; text: "−10 s"; bulle: "Reculer de 10 s"; onClicked: s.commander(pc.modelData.device, j.modelData, "seek", -10) }
                            Bouton { visible: !!j.modelData.can_seek; genre: "plat"; text: "+10 s"; bulle: "Avancer de 10 s"; onClicked: s.commander(pc.modelData.device, j.modelData, "seek", 10) }
                            ReseauCurseur {
                                visible: j.modelData.volume !== null && j.modelData.volume !== undefined
                                width: 200; height: 44; from: 0; to: 100; stepSize: 5; value: j.modelData.volume || 0
                                Accessible.name: "Volume de " + j.modelData.name
                                onPressedChanged: {
                                    s.tenus += pressed ? 1 : -1
                                    if (!pressed) s.commander(pc.modelData.device, j.modelData, "volume", Math.round(value))
                                }
                                Component.onDestruction: if (pressed) s.tenus -= 1
                            }
                        }
                    }
                }
            }
        }
    }
}
