import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T

// Palette de commandes (Ctrl K ou « / ») : pages, chats en cours de toutes les machines, actions.
Popup {
    id: p
    property var items: []
    property int at: 0
    readonly property var etats: ({ permission: "attend ta réponse", busy: "travaille", idle: "au repos", starting: "démarre" })
    parent: T.Overlay.overlay; modal: true; focus: true; padding: 0
    x: (parent ? parent.width - width : 0) / 2; y: Math.round((parent ? parent.height : 800) * 0.12); width: Math.min(620, parent ? parent.width - 48 : 620); height: 440
    T.Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.5) }
    background: Rectangle { radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
    function montrer() { champ.text = ""; at = 0; calculer(); open(); champ.forceActiveFocus() }
    function plie(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
    function note(texte, q) { if (!q) return 1; const t = plie(texte), i = t.indexOf(q); if (i >= 0) return 100 - i; let j = 0; for (const c of t) if (c === q[j]) j++; return j === q.length ? 10 : 0 }
    function calculer() {
        const brut = champ.text.trim(), q = plie(brut), out = []
        for (const v of fen.pages) { const n = note(v[2], q); if (n) out.push({ n: n + 5, groupe: "Pages", icone: v[1], label: v[2], run: () => fen.aller(v[0]) }) }
        for (const c of pont.discussions) { const n = Math.max(note(c.titre, q), note(c.cwd, q) / 2); if (n) out.push({ n: n + (c.etat === "permission" ? 20 : 0), groupe: "Chats en cours", icone: c.genre === "term" ? "terminal" : "messages", label: c.titre, detail: [c.machine ? c.machineNom : "", etats[c.etat] || ""].filter(x => x).join(" · "), chaud: c.etat === "permission", run: () => pont.montrer(c) }) }
        for (const a of [["Nouvelle session", "plus", () => fen.nouvelle()], ["Changer de machine", "monitor", () => fen.changerMachine()], ["Raccourcis clavier", "keyboard", () => fen.raccourcis()]]) { const n = note(a[0], q); if (n) out.push({ n: n, groupe: "Actions", icone: a[1], label: a[0], run: a[2] }) }
        if (q) out.push({ n: 0, groupe: "Actions", icone: "search", label: "Chercher « " + brut + " » partout", run: () => fen.chercher(brut) })
        const ordre = q ? ["Chats en cours", "Pages", "Actions"] : ["Pages", "Chats en cours", "Actions"]
        const mieux = q ? [...out].filter(x => x.n > 0).sort((a, b) => b.n - a.n)[0] : null
        out.sort((a, b) => (mieux ? (b.groupe === mieux.groupe) - (a.groupe === mieux.groupe) : 0) || ordre.indexOf(a.groupe) - ordre.indexOf(b.groupe) || b.n - a.n)
        items = out; at = Math.min(at, Math.max(0, out.length - 1))
    }
    function lancer(i) { const e = items[i]; if (e) { close(); e.run() } }
    contentItem: ColumnLayout {
        spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: false; Layout.preferredHeight: 56; Layout.leftMargin: 18; Layout.rightMargin: 14; spacing: 10
            Icone { nom: "search"; taille: 18 }
            TextField {
                id: champ
                Layout.fillWidth: true; background: null; color: Theme.encre; placeholderText: "Aller à une page, un chat, une action…"; placeholderTextColor: Theme.discret; font.family: Theme.police; font.pixelSize: 16; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre
                onTextChanged: { p.at = 0; p.calculer() }
                Keys.onPressed: e => { const n = p.items.length || 1; if (e.key === Qt.Key_Down) p.at = (p.at + 1) % n; else if (e.key === Qt.Key_Up) p.at = (p.at - 1 + n) % n; else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) p.lancer(p.at); else return; e.accepted = true }
            }
            Touche { text: "Échap" }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
        ListView {
            id: liste
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.margins: 6; clip: true; model: p.items; currentIndex: p.at; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: Barre { }
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: Column {
                id: li
                required property var modelData
                required property int index
                width: ListView.view.width
                Texte { visible: li.index === 0 || p.items[li.index - 1] && p.items[li.index - 1].groupe !== li.modelData.groupe; text: li.modelData.groupe.toUpperCase(); font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6; color: Theme.discret; leftPadding: 12; topPadding: 10; bottomPadding: 4 }
                Rectangle {
                    width: parent.width; height: 40; radius: 8; color: p.at === li.index ? Theme.surface2 : "transparent"
                    Icone { x: 12; nom: li.modelData.icone; taille: 18; anchors.verticalCenter: parent.verticalCenter; couleur: li.modelData.chaud ? Theme.attente : Theme.encre2 }
                    Texte { x: 42; width: parent.width - 60 - dt.implicitWidth; text: li.modelData.label; font.pixelSize: 14; anchors.verticalCenter: parent.verticalCenter }
                    Texte { id: dt; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } text: li.modelData.detail || ""; font.pixelSize: 12; color: li.modelData.chaud ? Theme.attente : Theme.discret }
                    HoverHandler { cursorShape: Qt.PointingHandCursor; onPointChanged: if (hovered) p.at = li.index }
                    TapHandler { onTapped: p.lancer(li.index) }
                }
            }
            Texte { visible: !p.items.length; anchors.centerIn: parent; text: "Rien ne correspond."; color: Theme.discret; font.pixelSize: Theme.sm }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
        Row { Layout.margins: 10; Layout.leftMargin: 16; spacing: 6; Touche { text: "↑" } Touche { text: "↓" } Texte { text: "choisir"; font.pixelSize: 12; color: Theme.discret; rightPadding: 10; anchors.verticalCenter: parent.verticalCenter } Touche { text: "Entrée" } Texte { text: "ouvrir"; font.pixelSize: 12; color: Theme.discret; anchors.verticalCenter: parent.verticalCenter } }
    }
}
