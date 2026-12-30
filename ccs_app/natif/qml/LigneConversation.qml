import QtQuick

// Conversation de l'historique : reprise d'un clic, coût, menu (aperçu, renommer, exporter, partager…).
Item {
    id: e
    property var c: ({})
    property string machine: ""
    property bool ouverte: false
    property bool avecProjet: true
    property string cout: ""
    signal change()
    readonly property string titre: c.title || c.first_prompt || "(sans titre)"
    height: 48; opacity: c.folder_exists === false ? 0.55 : 1
    function reprendre() { if (c.folder_exists !== false) pont.ouvrirSur(machine, c.cwd, c.session_id, titre, "{}") }
    function marquer(m) { Api.sur(machine, "conversations.mark", Object.assign({ session_id: c.session_id }, m), (r, err) => { if (err) fen.dire(err, "error"); else { e.change(); pont.synchroniser() } }) }
    Timer { interval: 400; running: e.visible && !e.cout && !!e.c.path; onTriggered: fen.cout(e.machine, e.c, v => e.cout = v) }
    function menu() {
        fen.menu([
            { label: "Reprendre", icone: "play", disabled: c.folder_exists === false, run: () => reprendre() },
            { label: "Aperçu", icone: "eye", run: () => fen.apercu(machine, c) },
            { label: "Renommer…", icone: "pencil", run: () => fen.renommerConversation(machine, c, () => e.change()) }, null,
            { label: c.pinned ? "Désépingler" : "Épingler en haut", icone: "pin", run: () => marquer({ pinned: !c.pinned }) },
            { label: c.important ? "Ne plus marquer importante" : "Marquer importante", icone: "star", run: () => marquer({ important: !c.important }) }, null,
            { label: "Exporter en Markdown", icone: "download", run: () => fen.exporter(machine, c, "md") },
            { label: "Exporter en PDF", icone: "download", run: () => fen.exporter(machine, c, "pdf") },
            { label: "Partager…", icone: "external-link", run: () => fen.partager(machine, c) },
            { label: "Copier le chemin du projet", icone: "copy", run: () => fen.copier(c.cwd) }, null,
            { label: "Supprimer…", icone: "trash", danger: true, run: () => fen.supprimerConversation(machine, c, () => e.change()) }])
    }
    Rectangle { anchors.fill: parent; radius: 8; color: s.hovered ? Theme.doux : "transparent" }
    HoverHandler { id: s; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: e.reprendre() }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: e.menu() }
    Row {
        x: 8; y: 6; spacing: 5; width: parent.width - (s.hovered ? 44 : 14); clip: true
        Icone { visible: !!e.c.pinned; nom: "pin"; taille: 13; anchors.verticalCenter: parent.verticalCenter }
        Icone { visible: !!e.c.important; nom: "star"; taille: 13; couleur: Theme.attente; anchors.verticalCenter: parent.verticalCenter }
        Rectangle { visible: e.ouverte; width: 7; height: 7; radius: 4; color: Theme.succes; anchors.verticalCenter: parent.verticalCenter }
        Texte { width: Math.min(implicitWidth, e.width - 60); text: e.titre.replace(/\s+/g, " "); font.pixelSize: 14; font.weight: Font.Medium }
    }
    Texte { x: 8; y: 26; width: parent.width - 16; text: [e.avecProjet ? Api.base(e.c.cwd) : "", Api.quand(e.c.updated_at), e.cout].filter(x => x).join(" · "); font.pixelSize: 12; color: Theme.discret }
    Bouton { visible: s.hovered; petit: true; genre: "plat"; icone: "ellipsis"; bulle: "Actions"; anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter } onClicked: e.menu() }
    Accessible.role: Accessible.ListItem; Accessible.name: titre
}
