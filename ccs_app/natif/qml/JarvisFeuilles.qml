import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Voix, Mémoire et Comptes de Jarvis.
Item {
    id: g
    function ouvrirVoix() { fv.open(); fv.lire() }
    function ouvrirMemoire() { fm.open(); jarvis.demander("souvenirs", "{}", (r, e) => fm.recu(r, e)); jarvis.demander("veille", "{}", (r, e) => { if (!e) fm.veille = JSON.parse(r) }) }
    function ouvrirComptes() { fc.info = ""; fc.open(); fc.lire() }

    Feuille {
        id: fv
        property var d: null
        property string info: ""
        titre: "Voix"; large: 760; onClosed: voix.arreter()
        function lire() { info = ""; jarvis.demander("voix", "{}", (r, e) => { info = e; if (!e) d = JSON.parse(r) }) }
        function choisir(n) { jarvis.demander("voix", JSON.stringify({ voix: n }), (r, e) => { if (!e) d = JSON.parse(r); info = e || n + " : dès la prochaine conversation." }) }
        Texte { text: "La même sur la page, ici et dans l'appli Android. Tu peux aussi dire « prends une voix de femme » ou « une voix plus grave »."; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Texte { visible: fv.info !== ""; text: fv.info; font.pixelSize: 13; Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true; spacing: 24
            Repeater {
                model: [["homme", "Voix d'homme"], ["femme", "Voix de femme"]]
                delegate: ColumnLayout {
                    id: col
                    required property var modelData
                    Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 4
                    Texte { text: col.modelData[1]; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.bottomMargin: 4 }
                    Repeater {
                        model: fv.d ? fv.d.liste.filter(v => v.genre === col.modelData[0]) : []
                        delegate: Rectangle {
                            id: v
                            required property var modelData
                            readonly property bool la: fv.d.voix === modelData.nom
                            Layout.fillWidth: true; implicitHeight: 48; radius: 8; color: la ? Theme.surface2 : vh.hovered ? Theme.doux : "transparent"
                            HoverHandler { id: vh; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: fv.choisir(v.modelData.nom) }
                            RowLayout { anchors { fill: parent; leftMargin: 10; rightMargin: 6 } spacing: 10; Icone { nom: v.la ? "circle-dot" : "circle"; taille: 16; couleur: v.la ? Theme.encre : Theme.discret } ColumnLayout { spacing: 0; Layout.fillWidth: true; Texte { text: v.modelData.nom; font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true } Texte { text: v.modelData.timbre; font.pixelSize: 12; color: Theme.discret; Layout.fillWidth: true } } Bouton { readonly property string cle: "voix-" + v.modelData.nom; petit: true; genre: "plat"; text: voix.cle === cle ? "Arrêter" : "Écouter"; onClicked: voix.cle === cle ? voix.arreter() : voix.extrait(v.modelData.nom, cle) } }
                        }
                    }
                }
            }
        }
        boutons: Bouton { text: "Fermer"; onClicked: fv.close() }
    }
    Feuille {
        id: fm
        property var d: ({})
        property var veille: ({})
        property string info: ""
        titre: "Mémoire"; large: 720
        function recu(r, e) { info = e; if (!e) d = JSON.parse(r) }
        function effacer(quoi, id) { jarvis.demander("souvenirs", JSON.stringify({ effacer: quoi, id: id }), (r, e) => recu(r, e)) }
        Texte { visible: fm.info !== ""; text: fm.info; font.pixelSize: 13; color: Theme.erreur; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        JarvisGarde { titre: "Ce que Jarvis sait de toi"; vide: "Rien pour l'instant. Dis « souviens-toi que… »."; liste: fm.d.faits || []; onEffacer: id => fm.effacer("faits", id) }
        JarvisGarde { titre: "Listes"; vide: "Aucune liste. Dis « ajoute du lait aux courses »."; liste: fm.d.listes || []; onEffacer: id => fm.effacer("listes", id) }
        JarvisGarde { titre: "Rappels"; vide: "Aucun rappel. Dis « rappelle-moi… »."; liste: fm.d.rappels || []; onEffacer: id => fm.effacer("rappels", id) }
        JarvisGarde { titre: "Routines"; vide: "Aucune routine. Dis « crée une routine… »."; liste: fm.d.routines || []; onEffacer: id => fm.effacer("routines", id) }
        ColumnLayout {
            Layout.fillWidth: true; Layout.topMargin: 8; spacing: 6
            Texte { text: "Alertes"; font.pixelSize: 15; font.weight: Font.DemiBold }
            Texte { text: "De 7 h à 22 h. Le reste attend le matin."; font.pixelSize: 13; color: Theme.discret }
            Repeater { model: [["sites", "Site en panne ou certificat qui expire"], ["disque", "Disque du serveur presque plein"], ["quota", "Quota de Claude presque épuisé"]]; delegate: RowLayout { id: al; required property var modelData; Layout.fillWidth: true; Texte { text: al.modelData[1]; font.pixelSize: 14; Layout.fillWidth: true } Interrupteur { checked: !!fm.veille[al.modelData[0]]; Accessible.name: al.modelData[1]; onToggled: jarvis.demander("veille", JSON.stringify({ sujet: al.modelData[0], actif: checked }), (r, e) => { if (e) fm.info = e; else fm.veille = JSON.parse(r) }) } } }
        }
        JarvisGarde { titre: "Nos échanges"; vide: "Aucun échange gardé. Parle à Jarvis : il s'en souviendra ici."; liste: fm.d.echanges || []; onEffacer: id => fm.effacer("echanges", id) }
        boutons: [ JarvisDoux { petit: false; mot: "Effacer tous les échanges"; visible: (fm.d.echanges || []).length > 0; onFaire: fm.effacer("echanges", "tout") }, Bouton { text: "Fermer"; onClicked: fm.close() } ]
    }
    Feuille {
        id: fc
        property var liste: null
        property var messages: null
        property var annonces: ({})
        property string info: ""
        titre: "Comptes de Jarvis"; large: 720
        function lire() {
            jarvis.demander("comptes", "{}", (r, e) => { if (e) info = e; else liste = JSON.parse(r).comptes })
            jarvis.demander("messages/etat", "{}", (r, e) => { if (!e) messages = JSON.parse(r) })
            for (const q of ["brief", "bilan"]) jarvis.demander("brief", JSON.stringify({ quoi: q }), (r, e) => { if (!e) garder(q, JSON.parse(r)) })
        }
        function garder(q, b) { const a = Object.assign({}, annonces); a[q] = b; annonces = a }
        function regler(q, actif, heure) { jarvis.demander("brief", JSON.stringify({ quoi: q, actif: actif, heure: heure }), (r, e) => { info = e; if (!e) garder(q, JSON.parse(r)) }) }
        function dire(m) { if (!m || !m.vu) return "Aucun téléphone relié."; const n = Object.entries(m.applis || {}); return "Relié, dernière nouvelle le " + new Date(m.vu * 1000).toLocaleString(Qt.locale("fr_FR"), "d MMMM à hh:mm") + ". " + (n.length ? "Non lus : " + n.map(x => x[0] + " " + x[1]).join(", ") + "." : "Rien à lire.") }
        Texte { text: "Jarvis lit tes mails sans y répondre. Dans un agenda modifiable, il n'écrit qu'après ton « Confirmer ». Ce qu'il lit passe par Google (Gemini)."; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Texte { visible: fc.info !== ""; text: fc.info; font.pixelSize: 13; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Vide { visible: !!fc.liste && !fc.liste.length; text: "Aucun compte relié." }
        Repeater { model: fc.liste || []; delegate: RowLayout { id: cl; required property var modelData; Layout.fillWidth: true; ColumnLayout { spacing: 0; Layout.fillWidth: true; Texte { text: cl.modelData.nom; font.pixelSize: 14; font.weight: Font.Medium; Layout.fillWidth: true } Texte { text: cl.modelData.type === "agenda" ? "Agenda, " + (cl.modelData.ecriture ? "modifiable" : "lecture seule") : "Boîte mail"; font.pixelSize: 12; color: Theme.discret } } JarvisDoux { mot: "Retirer"; onFaire: jarvis.demander("comptes/retirer", JSON.stringify({ id: cl.modelData.id }), (r, e) => { fc.info = e || cl.modelData.nom + " : retiré."; if (!e) fc.liste = JSON.parse(r).comptes }) } } }
        Texte { text: "Messages du téléphone"; font.pixelSize: 15; font.weight: Font.DemiBold; Layout.topMargin: 12 }
        Texte { text: "WhatsApp, Telegram et Gmail, lus dans les notifications du téléphone Android. À activer dans l'appli CCS : Jarvis, puis « Lire mes messages ». " + fc.dire(fc.messages); font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
        Repeater {
            model: [["brief", "Brief du matin", "Rendez-vous, messages non lus et sessions finies dans la nuit, chaque matin."], ["bilan", "Bilan du soir", "Ce que Claude a fini, ce qui attend ta réponse, les rendez-vous du lendemain."]]
            delegate: RowLayout {
                id: br
                required property var modelData
                readonly property var b: fc.annonces[modelData[0]] || ({ actif: false, heure: "" })
                Layout.fillWidth: true; Layout.topMargin: 8; spacing: 10
                ColumnLayout { spacing: 1; Layout.fillWidth: true; Texte { text: br.modelData[1]; font.pixelSize: 15; font.weight: Font.DemiBold } Texte { text: br.modelData[2]; font.pixelSize: 13; color: Theme.discret; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true } }
                Champ { text: br.b.heure; implicitWidth: 84; implicitHeight: 36; enabled: br.b.actif; placeholderText: "HH:MM"; Accessible.name: "Heure"; onEditingFinished: if (/^([01]\d|2[0-3]):[0-5]\d$/.test(text)) { if (text !== br.b.heure) fc.regler(br.modelData[0], true, text) } else text = br.b.heure }
                Interrupteur { checked: br.b.actif; Accessible.name: br.modelData[1]; onToggled: fc.regler(br.modelData[0], checked, br.b.heure) }
            }
        }
        JarvisAjout { titre: "Ajouter un agenda modifiable"; type: "agenda"; bouton: "Ajouter l'agenda"; lien: "https://account.apple.com/account/manage"; info: "iCloud ou mawena.cloud, avec un mot de passe d'application (« Mots de passe pour app » chez Apple)."; champs: [["nom", "Nom", "Perso", false, false], ["adresse", "Adresse", "toi@icloud.com", false, true], ["mdp", "Mot de passe d'application", "", true, true], ["calendrier", "Calendrier (facultatif)", "Le principal", false, false]]; onRelie: r => fc.liste = JSON.parse(r).comptes }
        JarvisAjout { titre: "Ajouter un agenda en lecture"; type: "agenda"; bouton: "Ajouter l'agenda"; info: "Google Agenda, sur ordinateur : Paramètres, ton agenda, « Adresse secrète au format iCal »."; champs: [["nom", "Nom", "Perso", false, false], ["url", "Adresse iCal", "https://calendar.google.com/…", true, true]]; onRelie: r => fc.liste = JSON.parse(r).comptes }
        JarvisAjout { titre: "Ajouter une boîte mail"; type: "courriel"; bouton: "Ajouter la boîte"; lien: "https://myaccount.google.com/apppasswords"; info: "Gmail, iCloud, Yahoo ou mawena.cloud, avec un mot de passe d'application."; champs: [["adresse", "Adresse", "", false, true], ["mdp", "Mot de passe d'application", "", true, true]]; onRelie: r => fc.liste = JSON.parse(r).comptes }
        boutons: Bouton { text: "Fermer"; onClicked: fc.close() }
    }
}
