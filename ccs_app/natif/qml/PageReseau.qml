import QtQuick
import QtQuick.Layouts
Page {
    id: p
    property var r: null
    property string echec: ""
    property var pings: ({})
    readonly property var tous: r ? [...(r.self ? [Object.assign({ moi: true }, r.self)] : []), ...(r.peers || [])].sort((a, b) => (b.moi ? 1 : 0) - (a.moi ? 1 : 0) || (b.online ? 1 : 0) - (a.online ? 1 : 0)) : []
    titre: "Réseau"; sous: r ? [(r.url || "").replace("https://", ""), r.state === "Running" ? "connecté" : r.error || "arrêté"].filter(x => x).join(" · ") : "Réseau maillé de tes machines"
    actions: Bouton { text: "Actualiser"; icone: "refresh"; onClicked: p.lire() }
    function lire() { Api.appel("network.status", {}, (v, e) => { echec = e; if (!e) r = v }) }
    function icone(d) { const o = (d.os || "").toLowerCase(), n = (d.name || "").toLowerCase(); return o === "ios" || n.includes("iphone") ? "apple" : o === "android" || n.includes("pixel") ? "smartphone" : /srv|vps|cloud|serv/.test(n) ? "server" : /lp-|laptop|portable/.test(n) ? "laptop" : "monitor" }
    function voie(d) { return d.moi ? "cette machine" : !d.online ? "hors ligne" : d.path === "lan" ? "réseau local" : d.path === "direct" ? "direct" : d.path === "relay" ? "relais " + (d.relay || "") : "en ligne" }
    function pinger(n) { pings = Object.assign({}, pings, { [n]: "…" }); Api.appel("network.ping", { name: n }, (v, e) => { const ms = v.ms !== undefined ? v.ms : v.latency_ms; pings = Object.assign({}, pings, { [n]: e ? "pas de réponse" : ms !== undefined ? Math.round(ms) + " ms" : "répond" }) }) }
    Component.onCompleted: if (pont.etat === "pret") lire()
    onVisibleChanged: if (visible && pont.etat === "pret") lire()
    Connections { target: pont; function onEtatChange() { if (pont.etat === "pret") p.lire(); else if (pont.etat === "connexion") p.r = null } }
    Vide { visible: !p.r; text: p.echec || "Lecture…" }
    RowLayout {
        visible: !!p.r; Layout.fillWidth: true; spacing: 12
        Tuile { libelle: "En ligne"; valeur: p.tous.filter(d => d.online).length; detail: "appareils joignables"; niveau: "ok" }
        Tuile { libelle: "Liaisons directes"; valeur: p.tous.filter(d => d.online && !d.moi && d.path !== "relay").length; detail: "sans passer par un relais"; niveau: "ok" }
        Tuile { libelle: "Hors ligne"; valeur: p.tous.filter(d => !d.online).length; detail: "éteints ou en veille" }
    }
    GridLayout {
        Layout.fillWidth: true; columns: Math.max(1, Math.floor((p.width - 96) / 330)); columnSpacing: 12; rowSpacing: 12
        Repeater {
            model: p.tous
            delegate: Rectangle {
                id: k
                required property var modelData
                readonly property var charge: p.r.loads ? p.r.loads[modelData.name] : null
                Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.fillHeight: true; implicitHeight: kc.implicitHeight + 32; radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.trait; opacity: modelData.online ? 1 : 0.65
                ColumnLayout {
                    id: kc
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 } spacing: 10
                    RowLayout {
                        spacing: 12; Layout.fillWidth: true
                        Rectangle { implicitWidth: 40; implicitHeight: 40; radius: 12; color: Theme.surface2; Icone { anchors.centerIn: parent; nom: p.icone(k.modelData); taille: 22; couleur: Theme.encre } }
                        ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: k.modelData.name; font.weight: Font.DemiBold; Layout.fillWidth: true } Row { spacing: 6; Rectangle { width: 7; height: 7; radius: 4; color: Theme.etat(k.modelData.online ? "ok" : ""); anchors.verticalCenter: parent.verticalCenter } Texte { text: p.voie(k.modelData); font.pixelSize: 12; color: Theme.encre2 } } }
                    }
                    RowLayout { Layout.fillWidth: true; Texte { text: (k.modelData.ips || [""])[0]; font.family: Theme.mono; font.pixelSize: 14; font.weight: Font.Bold; Layout.fillWidth: true } Bouton { petit: true; genre: "plat"; icone: "copy"; tailleIcone: 14; bulle: "Copier l'adresse"; onClicked: { pont.copier(k.modelData.ips[0]); fen.dire("Adresse copiée.") } } }
                    Texte { visible: !!k.charge; text: k.charge ? "processeur " + Math.round(k.charge.load / k.charge.cores * 100) + " % · mémoire " + Math.round(k.charge.mem_used / k.charge.mem_total * 100) + " %" : ""; font.pixelSize: 12; color: Theme.discret }
                    RowLayout { visible: !k.modelData.moi; Bouton { petit: true; text: "Tester"; enabled: k.modelData.online; onClicked: p.pinger(k.modelData.name) } Texte { text: p.pings[k.modelData.name] || ""; font.pixelSize: 13; color: Theme.encre2 } }
                }
            }
        }
    }
}
