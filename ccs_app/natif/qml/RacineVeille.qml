import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Templates as T

// Mot de passe root demandé (RootWatch du web), pour toutes les machines reliées : fenêtre au premier
// plan et bandeau « root gardé ». Porte aussi la veille du coffre. À poser en haut de la zone de contenu.
Item {
    id: v
    implicitHeight: bandeaux.implicitHeight
    property var demandes: []                    // [{ cle, id, machine, commande, jusque, essais, erreur }]
    property var gardes: []                      // [{ cle, machine, jusque, toujours }]
    property var envois: ({})                    // cle → true : réponse envoyée
    property var notes: ({})                     // cle → erreur locale de la dernière réponse
    property var recus: ({})                     // cle → nombre de `root.ask` reçus
    property var lus: ({})                       // cle → `root.status` déjà demandé sur cette connexion
    property var oublis: ({})                    // cle → « Oublier » cliqué ici
    property int gen: 0
    property double maintenant: Date.now()
    readonly property var demande: demandes.length ? demandes[0] : null
    readonly property string cleDemande: demande ? demande.cle + "\n" + demande.id : ""

    CoffreOutils { id: o }
    Component { id: minuteur; Timer { running: true } }

    function texte(x) { return typeof x === "string" ? x.trim() : "" }
    function avec(objet, cle, valeur) { const c = Object.assign({}, objet); if (valeur === undefined) delete c[cle]; else c[cle] = valeur; return c }
    function lireDemande(cle, d) {
        const id = d ? texte(d.id) : ""
        if (!id) return null
        return { cle: cle, id: id, machine: texte(d.machine) || "Une machine", commande: texte(d.command), jusque: o.echeance(d.expires_at, 300000), essais: Number.isInteger(d.tries_left) ? d.tries_left : 0, erreur: texte(d.error) }
    }
    function poserDemande(cle, a) {
        const i = demandes.findIndex(x => x.cle === cle), l = demandes.slice()
        if (i >= 0) { if (a) l[i] = a; else l.splice(i, 1) } else if (a) l.push(a); else return
        demandes = l
    }
    function poserGarde(cle, g) { gardes = [...gardes.filter(x => x.cle !== cle), ...(g ? [g] : [])] }
    // `root.status` : garde et demande en cours ; silencieux en cas d'échec (ancien pont…).
    function relire(cle) {
        const g = gen
        Api.sur(cle, "root.status", {}, (r, e) => {
            if (e || g !== gen) return
            if (r.kept) {
                const reste = Number(r.remaining)
                poserGarde(cle, { cle: cle, machine: texte(r.machine), toujours: !!r.forever, jusque: r.forever ? Infinity : reste > 0 ? Date.now() + Math.min(reste, 3600) * 1000 : o.echeance(r.expires_at, 3600000) })
            } else poserGarde(cle, null)
            const a = lireDemande(cle, r.pending)
            const avant = demandes.find(x => x.cle === cle)
            if (a && envois[cle] && avant && avant.id === a.id) return      // une réponse en cours reste affichée
            if (!a || !avant || avant.id !== a.id) notes = avec(notes, cle)
            envois = avec(envois, cle)
            poserDemande(cle, a)
        })
    }
    function suivre() {
        const prets = JSON.parse(pont.machines).filter(m => m.etat === "pret").map(m => m.id)
        const l = {}
        for (const k of prets) { l[k] = true; if (!lus[k]) relire(k) }
        lus = l
    }
    function raz() { gen += 1; champ.text = ""; demandes = []; gardes = []; envois = ({}); notes = ({}); recus = ({}); lus = ({}); oublis = ({}) }
    function horsLigne(cle) { const m = JSON.parse(pont.machines).find(x => x.id === cle); return !m || m.etat !== "pret" }

    // Envoie la réponse : mot de passe, ou refus. Le mot de passe n'est gardé nulle part.
    function repondre(refus) {
        const a = demande
        if (!a || envois[a.cle]) return
        let mdp = champ.text
        champ.text = ""                                  // vidé dès la lecture
        if (!refus && !mdp) return
        if (horsLigne(a.cle)) { notes = avec(notes, a.cle, "Connexion perdue : réessaie une fois reconnecté."); return }
        const cle = a.cle, g = gen, n = recus[cle] || 0
        envois = avec(envois, cle, true); notes = avec(notes, cle)
        let fini = false
        const t = minuteur.createObject(v, { interval: 45000 })
        const rendre = (r, e) => {
            if (fini) return
            fini = true; t.destroy()
            const la = demandes.find(x => x.cle === cle)
            if (g !== gen || !la || la.id !== a.id) return
            envois = avec(envois, cle)
            if (e) { notes = avec(notes, cle, e); relire(cle) }          // demande expirée ou réglée : l'état fait foi
            else if (r.ok || refus) { poserDemande(cle, null); if (r.ok) relire(cle) }
            else if (n === (recus[cle] || 0)) notes = avec(notes, cle, texte(r.error) || "Mot de passe refusé.")
        }
        t.triggered.connect(() => rendre({}, "Pas de réponse du serveur."))
        Api.sur(cle, "root.answer", refus ? { id: a.id, cancel: true } : { id: a.id, password: mdp }, rendre)
        mdp = ""
    }
    function oublier(cle) {
        oublis = avec(oublis, cle, true)
        Api.sur(cle, "root.forget", {}, (r, e) => {
            oublis = avec(oublis, cle)
            if (e) { fen.dire("Impossible d'effacer : " + e, "error"); return }
            poserGarde(cle, null)
            fen.dire(r.had ? "Mot de passe root effacé." : "Aucun mot de passe root gardé.")
        })
    }
    function evenement(cle, nom, d) {
        if (nom === "root.ask") {
            const a = lireDemande(cle, d)
            if (!a) return
            recus = avec(recus, cle, (recus[cle] || 0) + 1); envois = avec(envois, cle); notes = avec(notes, cle)
            poserDemande(cle, a)
        } else if (nom === "root.resolved") {
            const a = demandes.find(x => x.cle === cle)
            if (!a || a.id !== texte(d.id)) return
            envois = avec(envois, cle); notes = avec(notes, cle)
            poserDemande(cle, null)
            relire(cle)                                 // la demande d'une autre machine attend peut-être
        } else if (nom === "root.used") {
            const machine = texte(d.machine) || "La machine", commande = texte(d.command)
            fen.dire(commande ? machine + " a lancé en root : " + commande : machine + " a lancé une commande root.")
            relire(cle)
        } else if (nom === "root.forgotten") {
            const avait = gardes.some(x => x.cle === cle)
            poserGarde(cle, null)
            if (d.reason === "forget" || d.reason === "stop") { envois = avec(envois, cle); notes = avec(notes, cle); poserDemande(cle, null) }
            if (avait && !oublis[cle]) fen.dire(d.reason === "expired" ? "Mot de passe root effacé (1 h passée)." : d.reason === "revoke" ? "Mot de passe root révoqué." : d.reason === "stop" ? "Mot de passe root effacé (pont arrêté)." : "Mot de passe root oublié.")
        } else if (nom === "reconnected" || nom === "machines.ready") relire(cle)
    }
    onCleDemandeChanged: {
        champ.text = ""
        if (!demande) { feuille.close(); return }
        feuille.open(); champ.forceActiveFocus()
        const w = v.Window.window
        if (w) { w.raise(); w.requestActivate(); w.alert(0) }
    }
    Component.onCompleted: suivre()
    Connections {
        target: pont
        function onEvenementDe(machine, nom, d) { if (nom.startsWith("root.") || nom === "reconnected" || nom === "machines.ready") v.evenement(machine, nom, JSON.parse(d)) }
        function onMachinesChange() { v.suivre() }
        function onSourceChange() { v.raz() }
    }
    Timer {
        interval: 1000; repeat: true; running: v.demandes.length > 0 || v.gardes.length > 0
        onTriggered: {
            v.maintenant = Date.now()
            const d = v.demandes.filter(a => v.maintenant < a.jusque), g = v.gardes.filter(a => v.maintenant < a.jusque)
            if (d.length !== v.demandes.length) v.demandes = d
            if (g.length !== v.gardes.length) v.gardes = g
        }
    }

    Column {
        id: bandeaux
        width: parent.width
        Repeater {
            model: v.gardes
            delegate: Rectangle {
                id: b
                required property var modelData
                readonly property int min: Math.max(0, Math.ceil((modelData.jusque - v.maintenant) / 60000))
                width: bandeaux.width; height: 40; color: Qt.tint(Theme.surface, Theme.teinte(Theme.erreur, 0.1))
                Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: Theme.teinte(Theme.erreur, 0.3) }
                RowLayout {
                    anchors { fill: parent; leftMargin: 16; rightMargin: 8 } spacing: 12
                    Icone { nom: "lock"; taille: 16; couleur: Theme.encre }
                    Texte {
                        Layout.fillWidth: true; font.pixelSize: Theme.sm
                        text: b.modelData.toujours ? (b.modelData.machine ? "Root gardé sur " + b.modelData.machine + " (chiffré)" : "Root gardé (chiffré)")
                            : b.modelData.machine ? "Root gardé sur " + b.modelData.machine + ", " + b.min + " min" : "Root gardé, " + b.min + " min"
                    }
                    Bouton { petit: true; genre: "plat"; text: "Oublier"; onClicked: v.oublier(b.modelData.cle) }
                }
            }
        }
    }
    // Ni Échap ni clic à côté : on répond (Envoyer ou Refuser), ou la demande expire.
    Popup {
        id: feuille
        parent: T.Overlay.overlay; anchors.centerIn: parent; z: 50
        modal: true; focus: true; closePolicy: Popup.NoAutoClose; padding: 24
        width: parent ? Math.min(480, parent.width - 48) : 480
        T.Overlay.modal: Rectangle { color: Qt.rgba(0, 0, 0, 0.5) }
        background: Rectangle { radius: 16; color: Theme.surface; border.width: 1; border.color: Theme.traitFort }
        contentItem: ColumnLayout {
            readonly property bool envoi: !!(v.demande && v.envois[v.demande.cle])
            readonly property string erreur: v.demande ? v.notes[v.demande.cle] || v.demande.erreur : ""
            spacing: 12
            Texte { text: v.demande ? v.demande.machine + " demande le mot de passe root" : ""; font.family: Theme.titre; font.pixelSize: 20; font.weight: Font.DemiBold; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Rectangle {
                visible: !!(v.demande && v.demande.commande); Layout.fillWidth: true; implicitHeight: Math.min(rc.implicitHeight + 16, 130); radius: 8; color: Theme.surface2; border.width: 1; border.color: Theme.trait; clip: true
                Flickable {
                    anchors { fill: parent; margins: 8 } contentHeight: rc.implicitHeight; clip: true; boundsBehavior: Flickable.StopAtBounds
                    Texte { id: rc; width: parent.width; text: v.demande ? v.demande.commande : ""; font.family: Theme.mono; font.pixelSize: Theme.sm; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
                }
            }
            Texte { text: "Mot de passe"; font.pixelSize: Theme.sm; font.weight: Font.Medium }
            CoffreSecret { id: champ; Layout.fillWidth: true; enabled: !parent.envoi; Accessible.name: "Mot de passe root"; onAccepted: v.repondre(false) }
            Texte { visible: parent.erreur !== ""; text: parent.erreur; color: Theme.erreur; font.pixelSize: Theme.sm; wrapMode: Text.Wrap; elide: Text.ElideNone; Layout.fillWidth: true }
            Texte {
                Layout.fillWidth: true; font.pixelSize: Theme.sm; color: Theme.encre2; wrapMode: Text.Wrap; elide: Text.ElideNone
                text: !v.demande ? "" : parent.envoi ? "Vérification…" : [v.demande.essais <= 0 ? "" : v.demande.essais === 1 ? "Dernier essai." : v.demande.essais + " essais restants.", "Expire dans " + o.horloge(v.demande.jusque - v.maintenant) + "."].filter(x => x).join(" ")
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight; spacing: 8
                Bouton { text: "Refuser"; enabled: !parent.parent.envoi; onClicked: { champ.text = ""; v.repondre(true) } }
                Bouton { genre: "primaire"; text: "Envoyer"; enabled: !parent.parent.envoi; onClicked: v.repondre(false) }
            }
        }
    }
    CoffreVeille { }
}
