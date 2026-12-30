import QtQuick
import QtQuick.Layouts
Page {
    id: p
    titre: "Recherche"; sous: "Dans les conversations et les fichiers des projets de cette machine."
    property var res: null
    property bool cours: false
    property string echec: ""
    onVisibleChanged: if (visible) q.forceActiveFocus()
    Component.onCompleted: q.forceActiveFocus()
    function lancer() {
        const t = q.text.trim(); if (t.length < 2) { res = null; return }
        cours = true; echec = ""
        Api.appel("search.local", { query: t }, (r, e) => { if (t !== q.text.trim()) return; cours = false; echec = e; res = e ? null : r })
    }
    Timer { id: d; interval: 450; onTriggered: p.lancer() }
    Champ { id: q; Layout.fillWidth: true; placeholderText: "Des mots à chercher…"; onTextChanged: d.restart(); onAccepted: p.lancer() }
    Vide { visible: p.cours || p.echec !== "" || !p.res; text: p.echec || (p.cours ? "Recherche…" : "Tape au moins deux lettres.") }
    Carte {
        visible: !!p.res && !p.cours; titre: "Conversations"
        Vide { visible: !!p.res && !(p.res.conversations || []).length; text: "Aucune conversation." }
        Repeater { model: p.res ? p.res.conversations || [] : []; delegate: Ligne { required property var modelData; required property int index; active: true; icone: "message"; titre: (modelData.title || "Sans titre").replace(/\s+/g, " "); detail: modelData.hits && modelData.hits.length ? modelData.hits[0].excerpt.replace(/\s+/g, " ") : Api.court(modelData.cwd); etat: Api.quand(modelData.updated_at); dernier: index === p.res.conversations.length - 1; onOuvrir: fen.ouvrirConversation(modelData) } }
    }
    Carte {
        visible: !!p.res && !p.cours && (p.res.files || []).length > 0; titre: "Fichiers"
        Repeater { model: p.res ? (Array.isArray(p.res.files) ? p.res.files : (p.res.files || {}).results || []) : []; delegate: Ligne { required property var modelData; icone: "file-text"; titre: modelData.path + (modelData.line ? " : " + modelData.line : ""); detail: [Api.court(modelData.root), (modelData.excerpt || "").trim()].filter(x => x).join(" · ") } }
    }
}
