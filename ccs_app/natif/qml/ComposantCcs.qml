import QtQuick
import QtQuick.Layouts

// Bloc ```ccs d'une réponse : choix, formulaire, carte ou cartes (docs/chat-riche.md).
Item {
    id: cc                                   // pas « x » : masqué par la position x dans les délégués
    property var spec: ({})
    property var message: null
    property bool parti: false
    property var valeurs: ({})
    function str(v) { return v === undefined || v === null ? "" : String(v) }
    function option(o) { return typeof o === "object" && o ? { label: str(o.label || o.message), message: str(o.message || o.label), lien: str(o.lien) } : { label: str(o), message: str(o), lien: "" } }
    function envoyer(t) { if (!t || parti || !message) return; parti = true; message.vue.chat.envoyerTexte(t) }
    function formulaire() {
        const l = spec.titre ? [str(spec.titre)] : []
        for (const f of champs) { const v = str(valeurs[f.nom || f.label]).trim(); if (v) l.push("- " + str(f.label || f.nom) + " : " + v) }
        return l.join("\n")
    }
    readonly property var champs: spec.type === "formulaire" ? spec.champs.filter(f => f && typeof f === "object") : []
    readonly property var fiches: spec.type === "carte" ? [spec] : spec.type === "cartes" ? spec.items.filter(c => c && typeof c === "object" && c.titre) : []
    Component.onCompleted: { const v = {}; for (const f of champs) v[f.nom || f.label] = f.valeur !== undefined ? str(f.valeur) : f.type === "liste" && Array.isArray(f.options) ? str(f.options[0]) : ""; valeurs = v }
    implicitHeight: col.implicitHeight
    ColumnLayout {
        id: col
        width: parent.width; spacing: 10; opacity: cc.parti ? 0.6 : 1; enabled: !cc.parti
        Texte { visible: text !== "" && cc.fiches.length === 0; text: cc.str(cc.spec.titre || cc.spec.question); font.weight: Font.DemiBold; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Flow {
            visible: cc.spec.type === "choix"; Layout.fillWidth: true; spacing: 8
            Repeater { model: cc.spec.type === "choix" ? cc.spec.options.map(cc.option).filter(o => o.label) : []; delegate: Bouton { required property var modelData; petit: true; text: modelData.label; onClicked: cc.envoyer(modelData.message) } }
        }
        Repeater {
            model: cc.champs
            delegate: ColumnLayout {
                id: ch
                required property var modelData
                readonly property string cle: modelData.nom || modelData.label
                function poser(v) { const t = Object.assign({}, cc.valeurs); t[cle] = v; cc.valeurs = t }
                spacing: 4; Layout.fillWidth: true; Layout.maximumWidth: 420
                Texte { text: cc.str(ch.modelData.label || ch.modelData.nom); font.pixelSize: Theme.sm; color: Theme.encre2 }
                Loader {
                    Layout.fillWidth: true; sourceComponent: ch.modelData.type === "liste" ? liste : champ
                    Component { id: champ; Champ { placeholderText: cc.str(ch.modelData.aide); text: cc.str(ch.modelData.valeur); validator: ch.modelData.type === "nombre" ? nombre : null; onTextEdited: ch.poser(text); DoubleValidator { id: nombre } } }
                    Component { id: liste; Petit { genre: ""; libelles: (ch.modelData.options || []).map(o => [cc.str(o), cc.str(o)]); valeur: cc.str(cc.valeurs[ch.cle]); onChoisi: v => ch.poser(v) } }
                }
            }
        }
        Bouton { visible: cc.champs.length > 0; petit: true; genre: "primaire"; text: cc.str(cc.spec.envoyer || "Envoyer"); onClicked: cc.envoyer(cc.formulaire()) }
        GridLayout {
            visible: cc.fiches.length > 0; Layout.fillWidth: true; columns: cc.fiches.length < 2 ? 1 : Math.max(1, Math.floor(width / 230)); columnSpacing: 12; rowSpacing: 12
            Repeater {
                model: cc.fiches
                delegate: Rectangle {
                    id: fi
                    required property var modelData
                    readonly property string lien: /^https?:\/\//i.test(cc.str(modelData.lien)) ? modelData.lien : ""
                    Layout.fillWidth: true; Layout.maximumWidth: cc.fiches.length < 2 ? 380 : 10000; Layout.alignment: Qt.AlignTop; implicitHeight: fc.implicitHeight; radius: 12; color: Theme.surface; border.width: 1; border.color: Theme.trait; clip: true
                    ColumnLayout {
                        id: fc
                        width: parent.width; spacing: 6
                        Loader { active: !!fi.modelData.image; visible: active; Layout.fillWidth: true; sourceComponent: Component { ImageFil { haut: 180; message: cc.message; ou: /^https:\/\//i.test(fi.modelData.image) ? { url: fi.modelData.image } : { path: fi.modelData.image }; alt: cc.str(fi.modelData.titre) } } }
                        ColumnLayout {
                            Layout.fillWidth: true; Layout.margins: 12; spacing: 4
                            Texte { text: cc.str(fi.modelData.titre); font.weight: Font.DemiBold; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true; font.underline: fi.lien !== "" && fh.hovered; HoverHandler { id: fh; enabled: fi.lien !== ""; cursorShape: Qt.PointingHandCursor } TapHandler { enabled: fi.lien !== ""; onTapped: pont.lien(fi.lien) } }
                            Texte { visible: text !== ""; text: cc.str(fi.modelData.prix); font.weight: Font.Bold; Layout.fillWidth: true }
                            Texte { visible: text !== ""; text: cc.str(fi.modelData.sous_titre); font.pixelSize: 13; color: Theme.discret; Layout.fillWidth: true }
                            Texte { visible: text !== ""; text: cc.str(fi.modelData.description); font.pixelSize: 14; color: Theme.encre2; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                            Flow { visible: ac.count > 0; Layout.fillWidth: true; spacing: 6; Repeater { id: ac; model: (Array.isArray(fi.modelData.actions) ? fi.modelData.actions : []).map(cc.option).filter(o => o.label); delegate: Bouton { required property var modelData; petit: true; text: modelData.label; onClicked: /^https?:\/\//i.test(modelData.lien) ? pont.lien(modelData.lien) : cc.envoyer(modelData.message) } } }
                        }
                    }
                }
            }
        }
    }
}
