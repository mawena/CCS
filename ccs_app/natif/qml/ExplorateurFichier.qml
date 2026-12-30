import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "ExplorateurOutils.js" as Outils

// Un fichier ouvert (FileView de files.js) : lecture, image, ligne visée, édition, aperçu Markdown.
Item {
    id: f
    property string machine: ""
    property string chemin: ""
    property int ligne: 0
    property bool retourPossible: true
    property string genre: "lecture"        // lecture | texte | image | autre | erreur
    property string message: ""
    property string texte: ""
    property string image: ""
    property var tampon: null
    property bool modifie: false
    property bool edition: false
    property bool apercu: false
    property bool cours: false
    property bool retour: Api.memoire("fichiers_retour", false) === true
    readonly property string nom: chemin.split("/").pop()
    readonly property bool parLignes: genre === "texte" && !edition && ligne > 0 && texte.split("\n").length <= 5000
    signal revenir()
    signal voir()

    Component.onCompleted: charger()
    // suite() tout de suite, ou après accord s'il y a des modifications non enregistrées.
    function quitter(suite) {
        if (!modifie) { suite(); return }
        fen.confirmer({ titre: "Abandonner les modifications ?", corps: "Elles ne sont pas enregistrées.", bouton: "Abandonner", danger: true }, () => { modifie = false; suite() })
    }
    function rater(e) { genre = "erreur"; message = e }
    function charger() {
        genre = "lecture"; edition = false; modifie = false; apercu = false
        const c = chemin
        Api.sur(machine, "files.read", { path: c }, (r, e) => {
            if (e) { rater(e); return }
            tampon = r.stamp
            if (r.kind === "image") {
                Api.sur(machine, "files.image", { path: c }, (i, err) => { if (err) { rater(err); return } image = "data:" + i.mime + ";base64," + i.data; genre = "image" })
                return
            }
            if (r.kind !== "text") {
                const g = Outils.genre(nom), vu = g === "image" || g === "video" || g === "audio" || g === "pdf"
                message = vu ? "Ce fichier s'ouvre dans la visionneuse." : r.kind === "binary" ? "Fichier binaire : il n'est pas affiché." : "Fichier trop gros pour être affiché ici."
                genre = "autre"
                if (vu) voir()
                return
            }
            texte = r.text; zone.text = r.text; modifie = false; genre = "texte"
        })
    }
    function modifier() {
        const visee = parLignes ? ligne : 0
        edition = true; apercu = false
        zone.forceActiveFocus()
        if (visee > 1) {
            const avant = zone.text.split("\n").slice(0, visee - 1).join("\n").length + 1
            zone.cursorPosition = avant
            Qt.callLater(() => { defile.contentItem.contentY = Math.max(0, zone.cursorRectangle.y - 40) })
        }
    }
    function enregistrer() {
        if (cours) return
        cours = true
        const envoye = zone.text
        Api.sur(machine, "files.write", { path: chemin, text: envoye, stamp: tampon }, (r, e) => {
            cours = false
            if (e) {
                const conflit = /a changé depuis/.test(e)
                fen.dire(conflit ? "Le fichier a changé depuis son ouverture (Claude l'a peut-être modifié) : copie tes changements, puis rouvre-le." : e, "error",
                         conflit ? undefined : { label: "Réessayer", run: () => f.enregistrer() })
                return
            }
            tampon = r.stamp; texte = envoye; edition = false; modifie = zone.text !== envoye
            fen.dire("Enregistré.", "success")
        })
    }

    ColumnLayout {
        anchors.fill: parent; spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: f.retourPossible ? 8 : 16; spacing: 6
            Bouton { visible: f.retourPossible; petit: true; genre: "plat"; icone: "arrow-left"; bulle: "Retour"; onClicked: f.quitter(() => f.revenir()) }
            Icone { nom: Outils.icone(f.nom, false); taille: 18 }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 0
                Texte { text: f.nom; font.weight: Font.DemiBold; font.pixelSize: 14; Layout.fillWidth: true }
                Texte { text: Api.court(f.chemin.slice(0, f.chemin.length - f.nom.length - 1)); elide: Text.ElideLeft; font.family: Theme.mono; font.pixelSize: 11; color: Theme.discret; Layout.fillWidth: true }
            }
            Bouton { petit: true; genre: "plat"; icone: "download"; bulle: "Télécharger"; onClicked: pont.telecharger(f.machine, f.chemin) }
            Bouton { visible: f.genre === "texte"; petit: true; genre: "plat"; icone: "wrap-text"; bulle: "Retour à la ligne"; encre: f.retour ? Theme.encre : Theme.discret; onClicked: { f.retour = !f.retour; Api.retenir("fichiers_retour", f.retour) } }
            Bouton { visible: f.genre === "texte" && Outils.markdown(f.nom); petit: true; icone: f.apercu ? "file-code" : "eye"; text: f.width > 520 ? (f.apercu ? "Source" : "Aperçu") : ""; bulle: f.width > 520 ? "" : (f.apercu ? "Source" : "Aperçu"); onClicked: f.apercu = !f.apercu }
            Bouton { visible: f.genre === "texte" && !f.edition; petit: true; icone: "pencil"; text: f.width > 520 ? "Modifier" : ""; bulle: f.width > 520 ? "" : "Modifier"; onClicked: f.modifier() }
            Bouton { visible: f.genre === "texte" && f.edition; enabled: !f.cours; petit: true; genre: "primaire"; icone: "check"; text: "Enregistrer"; onClicked: f.enregistrer() }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.trait }
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            Column {
                visible: f.genre === "lecture" || f.genre === "erreur" || f.genre === "autre"
                anchors.centerIn: parent; spacing: 12; width: Math.min(parent.width - 32, 420)
                Icone { visible: f.genre !== "lecture"; nom: f.genre === "erreur" ? "triangle-alert" : Outils.icone(f.nom, false); taille: 40; anchors.horizontalCenter: parent.horizontalCenter }
                Texte { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; elide: Text.ElideNone; color: Theme.encre2; font.pixelSize: Theme.sm; text: f.genre === "lecture" ? "Lecture…" : f.message }
                Flow {
                    anchors.horizontalCenter: parent.horizontalCenter; spacing: 8
                    Bouton { visible: f.genre === "erreur"; petit: true; text: "Réessayer"; icone: "refresh"; onClicked: f.charger() }
                    Bouton { visible: f.genre === "autre" && /visionneuse/.test(f.message); petit: true; genre: "primaire"; text: "Ouvrir"; icone: "maximize"; onClicked: f.voir() }
                    Bouton { visible: f.genre === "autre"; petit: true; text: "Télécharger"; icone: "download"; onClicked: pont.telecharger(f.machine, f.chemin) }
                }
            }
            Image {
                visible: f.genre === "image"; anchors { fill: parent; margins: 16 } source: f.image; fillMode: Image.PreserveAspectFit; mipmap: true
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: f.voir() }
            }
            Loader {
                anchors.fill: parent; active: f.parLignes && !f.apercu; visible: active
                sourceComponent: Component { VisionneuseCode { texte: f.texte; ligne: f.ligne; retour: f.retour } }
            }
            ScrollView {
                id: defile
                visible: f.genre === "texte" && !f.parLignes && !f.apercu; anchors.fill: parent; clip: true
                TextArea {
                    id: zone
                    readOnly: !f.edition; textFormat: TextEdit.PlainText; color: Theme.encre; selectionColor: Theme.traitFort; selectedTextColor: Theme.encre
                    font.family: Theme.mono; font.pixelSize: 13; padding: 16; selectByMouse: true; wrapMode: f.retour ? TextEdit.Wrap : TextEdit.NoWrap
                    background: Rectangle { color: f.edition ? Theme.fond : "transparent"; border.width: f.edition ? 1 : 0; border.color: Theme.traitFort }
                    onTextChanged: if (f.edition) f.modifie = true
                    Keys.onPressed: e => { if (f.edition && (e.modifiers & Qt.ControlModifier) && e.key === Qt.Key_S) { f.enregistrer(); e.accepted = true } }
                }
            }
            Loader {
                anchors.fill: parent; active: f.apercu; visible: active
                sourceComponent: Component { VisionneuseMarkdown { source: zone.text } }
            }
        }
    }
}
