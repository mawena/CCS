import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Arbre en direct de la conversation et de ses sous-agents (chat.works), relu toutes les 2 s.
Flickable {
    id: v
    property var chat
    property var d: null
    property string echec: ""
    signal ouvrir(string id)
    readonly property var etats: ({ running: "en cours", done: "terminé", failed: "échoué", stopped: "arrêté" })
    readonly property var etatsChat: ({ busy: "travaille", idle: "au repos", starting: "démarre", stopped: "arrêtée", suspended: "en veille", permission: "attend ton accord" })
    readonly property var lignes: { const l = []; const pas = (n, p) => { for (const x of n || []) { l.push(Object.assign({ p: p }, x)); pas(x.children, p + 1) } }; pas(d ? d.agents : [], 1); return l }
    readonly property int enCours: lignes.filter(x => x.state === "running").length
    contentHeight: c.implicitHeight + 32; clip: true; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
    function lire() { Api.sur(chat.machine, "chat.works", { chat_id: chat.chatId }, (r, e) => { echec = e; if (!e) d = r }) }
    function duree(s) { if (s === undefined || s === null) return ""; if (s < 60) return Math.max(0, Math.round(s)) + " s"; const m = Math.floor(s / 60); return m < 60 ? m + " min " + String(Math.round(s % 60)).padStart(2, "0") : Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0") }
    onVisibleChanged: if (visible) lire()
    Component.onCompleted: lire()
    Timer { interval: 2000; running: v.visible; repeat: true; onTriggered: v.lire() }
    ColumnLayout {
        id: c
        x: 16; y: 8; width: v.width - 32; spacing: 4
        Vide { visible: !v.d; text: v.echec || "Lecture…" }
        RowLayout {
            visible: !!v.d; Layout.fillWidth: true; spacing: 10; Layout.bottomMargin: 6
            Icone { nom: "message"; taille: 16; couleur: v.d && v.d.state === "busy" ? Theme.succes : Theme.encre2 }
            ColumnLayout { spacing: 2; Layout.fillWidth: true; Texte { text: "Conversation · " + (v.d && v.d.engine === "codex" ? "Codex" : v.d && v.d.engine === "direct" ? "IA locale" : "Claude"); font.weight: Font.DemiBold; font.pixelSize: 14 } Texte { text: !v.d ? "" : [v.etatsChat[v.d.state] || v.d.state, v.d.model || "", v.d.cost_usd ? v.d.cost_usd.toFixed(2) + " $ depuis l'ouverture" : "", v.lignes.length ? Api.s(v.lignes.length, "sous-agent") + (v.enCours ? ", " + v.enCours + " en cours" : "") : "aucun sous-agent"].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } }
        }
        Vide { visible: !!v.d && !v.lignes.length; text: "Les sous-agents lancés par la conversation apparaîtront ici, en arbre, avec leur état, leur durée et leurs étapes." }
        Repeater {
            model: v.lignes.length
            delegate: Rectangle {
                id: n
                required property int index
                readonly property var dt: v.lignes[index] || ({})
                Layout.fillWidth: true; Layout.leftMargin: dt.p * 16; implicitHeight: nc.implicitHeight + 16; radius: 8; color: nh.hovered ? Theme.surface2 : Theme.doux
                HoverHandler { id: nh; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: v.ouvrir(n.dt.id) }
                Icone { x: 10; y: 10; taille: 15; nom: ({ done: "check", failed: "x", stopped: "square" })[n.dt.state] || "circle-dot"; couleur: n.dt.state === "failed" ? Theme.erreur : n.dt.state === "running" ? Theme.succes : Theme.discret }
                ColumnLayout {
                    id: nc
                    x: 34; y: 8; width: parent.width - 44; spacing: 2
                    Texte { text: (n.dt.name || "") + (n.dt.type && n.dt.type !== "general-purpose" ? "  " + n.dt.type : ""); font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true }
                    Texte { text: [v.etats[n.dt.state] || n.dt.state, v.duree(n.dt.duration), n.dt.steps ? Api.s(n.dt.steps, "étape") : "", n.dt.background ? "de fond" : ""].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
                    Texte { visible: n.dt.state === "running" && !!n.dt.last; text: n.dt.last || ""; font.pixelSize: 12; font.family: Theme.mono; color: Theme.encre2; Layout.fillWidth: true }
                }
            }
        }
    }
}
