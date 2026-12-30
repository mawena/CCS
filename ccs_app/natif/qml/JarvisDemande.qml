import QtQuick
import QtQuick.Layouts

// Autorisation ou questions d'une session.
Rectangle {
    id: q
    property var d: ({})
    property var choix: ({})
    signal repondu(var plus)
    readonly property bool pret: !!d.questions && d.questions.every(x => [].concat(choix[x.question] ?? []).join("").trim())
    function prendre(question, valeur) { const c = Object.assign({}, choix); c[question] = valeur; choix = c }
    implicitHeight: qc.implicitHeight + 20; radius: 8; color: Theme.teinte(Theme.attente, 0.1)
    ColumnLayout {
        id: qc
        x: 10; y: 10; width: parent.width - 20; spacing: 8
        Texte { visible: !q.d.questions; text: "Autoriser " + (q.d.label || q.d.tool) + " ?"; font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true }
        Texte { visible: !q.d.questions && !!q.d.detail; text: q.d.detail || ""; textFormat: Text.PlainText; font.family: Theme.mono; font.pixelSize: 12; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone; color: Theme.encre2; Layout.fillWidth: true }
        Texte { visible: !!q.d.truncated; text: "Demande coupée : à approuver dans la session."; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true }
        Row { visible: !q.d.questions; spacing: 6; Bouton { visible: !q.d.truncated; petit: true; genre: "primaire"; text: "Autoriser"; onClicked: q.repondu({ decision: "allow" }) } Bouton { petit: true; text: "Refuser"; onClicked: q.repondu({ decision: "deny" }) } }
        Repeater {
            model: q.d.questions || []
            delegate: ColumnLayout {
                id: qu
                required property var modelData
                readonly property var pris: [].concat(q.choix[modelData.question] ?? [])
                Layout.fillWidth: true; spacing: 6
                Texte { text: qu.modelData.question; font.pixelSize: 14; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    Repeater { model: qu.modelData.options; delegate: Bouton { required property string modelData; readonly property bool la: qu.pris.includes(modelData); petit: true; genre: la ? "primaire" : ""; text: modelData; onClicked: { libre.clear(); q.prendre(qu.modelData.question, qu.modelData.multiple ? (la ? qu.pris.filter(o => o !== modelData) : [...qu.pris.filter(o => qu.modelData.options.includes(o)), modelData]) : la ? "" : modelData) } } }
                }
                Champ { id: libre; Layout.fillWidth: true; implicitHeight: 36; placeholderText: "Autre réponse"; onTextEdited: q.prendre(qu.modelData.question, text) }
            }
        }
        Bouton { visible: !!q.d.questions; petit: true; genre: "primaire"; text: "Répondre"; enabled: q.pret; onClicked: q.repondu({ answers: q.choix }) }
    }
}
