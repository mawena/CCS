import QtQuick
import QtQuick.Layouts

// Fiche d'un appareil du réseau (et de sa machine de calcul).
Rectangle {
    id: k
    property var d: ({})
    property var page: null
    readonly property var voie: f.voie(d.path)
    readonly property string ip: (d.ips || [])[0] || ""
    readonly property var ping: page.pings[d.name] || null
    readonly property var compte: page.st && page.st.server && !d.moi ? (page.st.accounts || {})[d.name] || null : null
    // une machine de calcul montre déjà sa charge dans son bloc
    readonly property var charge: d.online && !(d.machine && d.machine.online && d.machine.cores) ? (page.st && page.st.loads || {})[d.name] || null : null
    readonly property var calcul: d.machine || null
    readonly property var adresses: (d.addrs || []).map(f.adresse).filter((a, i, l) => a.kind !== "mesh" && l.findIndex(b => b.ip === a.ip) === i)
    readonly property bool occupe: !!page.occupes[d.name]
    implicitHeight: c.implicitHeight + 32
    radius: 12; color: Theme.surface; border.width: 1; border.color: survol.hovered ? Theme.traitFort : Theme.trait; opacity: d.online ? 1 : 0.7
    HoverHandler { id: survol }
    ReseauFormat { id: f }

    function marquer(v) { const o = Object.assign({}, page.occupes); if (v) o[d.name] = true; else delete o[d.name]; page.occupes = o }
    function pinger() {
        const n = d.name, pg = page
        marquer(true)
        pg.api.appel("network.ping", { name: n }, (r, e) => {
            const o = Object.assign({}, pg.occupes); delete o[n]; pg.occupes = o
            pg.pings = Object.assign({}, pg.pings, { [n]: e ? { ok: false, error: e } : r })
        })
    }
    function renommer() {
        const n = d.name, pg = page
        fen.demander({ titre: "Renommer " + n, valeur: n, libelle: "Nouveau nom", verifier: (v, suite) => { const t = v.trim(); if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(t)) suite("Lettres minuscules, chiffres et tirets."); else suite("", t) } }, nom => {
            if (!nom || nom === n) return
            pg.api.appel("network.rename", { name: n, "new": nom }, (r, e) => { if (e) { fen.dire(e, "error"); return } fen.dire("Renommé."); pg.lireEtat() })
        })
    }
    function retirer() {
        const n = d.name, pg = page
        fen.confirmer({ titre: "Retirer " + n + " du réseau ?", danger: true, bouton: "Retirer", corps: "L'appareil perd l'accès au réseau. Il faudra l'inscrire à nouveau." },
            () => pg.api.appel("network.remove", { name: n }, (r, e) => { if (e) { fen.dire(e, "error"); return } fen.dire("Retiré."); pg.lireEtat() }))
    }
    function partager(actif) {
        const n = d.name, pg = page
        fen.confirmer(actif ? { titre: "Partager tes comptes avec " + n + " ?", bouton: "Partager", corps: "Ce PC pourra utiliser tous tes comptes Claude, tes clés de fournisseurs et ta connexion Codex, et ouvrir ton CCS sans mot de passe ni code. Accepte seulement s'il est à toi." }
                            : { titre: "Ne plus envoyer tes comptes à " + n + " ?", bouton: "Arrêter", danger: true, corps: "Son accès automatique à CCS est retiré. Les comptes déjà reçus restent sur ce PC : supprime-les là-bas si tu ne t'en sers plus." },
            () => pg.api.appel("network.accounts", { name: n, active: actif }, (r, e) => { if (e) { fen.dire(e, "error"); return } fen.dire(actif ? "Comptes partagés : ils arrivent dans les 20 secondes." : "Partage arrêté."); pg.lireEtat() }))
    }
    function limiter(valeur) {
        const pg = page
        pg.api.appel("machines.limit", { machine: calcul.id, limit: Number(valeur) }, (r, e) => { if (e) fen.dire(e, "error"); else fen.dire("Limite enregistrée."); pg.vu = ""; pg.lireCalcul() })
    }

    ColumnLayout {
        id: c
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
        spacing: 10
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Rectangle {
                implicitWidth: 40; implicitHeight: 40; radius: 10; color: ["lan", "direct", "relay", "self"].includes(k.voie.ton) ? Theme.teinte(f.teinte(k.voie.ton), 0.14) : Theme.surface2
                Icone { anchors.centerIn: parent; nom: f.icone(k.d); taille: 24; couleur: ["lan", "direct", "relay", "self"].includes(k.voie.ton) ? f.teinte(k.voie.ton) : Theme.encre2 }
            }
            ColumnLayout {
                spacing: 4; Layout.fillWidth: true
                Texte { text: k.d.name || ""; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Flow {
                    Layout.fillWidth: true; spacing: 8
                    Rectangle {
                        width: pl.implicitWidth + 16; height: 20; radius: 10; color: Theme.teinte(f.teinte(k.voie.ton), 0.14)
                        Row { id: pl; anchors.centerIn: parent; spacing: 4; Icone { nom: k.voie.icone; taille: 13; couleur: f.teinte(k.voie.ton); anchors.verticalCenter: parent.verticalCenter } Texte { text: k.voie.label; font.pixelSize: 12; font.weight: Font.DemiBold; color: f.teinte(k.voie.ton) } }
                    }
                    Texte {
                        height: 20; font.pixelSize: 12; color: Theme.encre2
                        text: [k.d.os, k.d.host && k.d.host !== k.d.name ? k.d.host : "", k.calcul && (k.calcul.name || k.calcul.id) !== k.d.name ? k.calcul.name || k.calcul.id : ""].filter(x => x).join(" · ")
                    }
                }
            }
        }
        RowLayout {
            visible: !k.d.sansMaille; Layout.fillWidth: true; spacing: 6
            Texte { text: k.ip || "—"; font.family: Theme.mono; font.weight: Font.DemiBold }
            Bouton { visible: k.ip !== ""; petit: true; genre: "plat"; icone: "copy"; tailleIcone: 15; bulle: "Copier l'adresse"; onClicked: { pont.copier(k.ip); fen.dire("Copié.") } }
            Texte { text: (k.d.name || "") + "." + (k.page.st ? k.page.st.domain : ""); font.family: Theme.mono; font.pixelSize: 12; color: Theme.encre2; horizontalAlignment: Text.AlignRight; Layout.fillWidth: true }
        }
        RowLayout {
            visible: !!k.d.endpoint && !k.d.moi; Layout.fillWidth: true; spacing: 6
            Icone { nom: "arrow-right-left"; taille: 14 }
            Texte { text: k.d.endpoint || ""; font.pixelSize: 12; color: Theme.encre2; Layout.fillWidth: true }
        }
        Flow {
            visible: k.adresses.length > 0; Layout.fillWidth: true; spacing: 6
            Repeater {
                model: k.adresses
                delegate: Rectangle {
                    id: a
                    required property var modelData
                    width: al.implicitWidth + 10; height: 22; radius: 6; color: Theme.surface2; border.width: 1; border.color: Theme.trait
                    Row {
                        id: al
                        x: 2; anchors.verticalCenter: parent.verticalCenter; spacing: 6
                        Rectangle { width: et.implicitWidth + 10; height: 17; radius: 4; color: a.modelData.kind === "lan" ? Theme.succes : a.modelData.kind === "public" || a.modelData.kind === "v6" ? Theme.encre : Theme.discret
                            Texte { id: et; anchors.centerIn: parent; text: ({ lan: "Local", "public": "Public", v6: "IPv6" })[a.modelData.kind] || "Réseau"; font.pixelSize: 11; font.weight: Font.DemiBold; color: Theme.accentEncre } }
                        Texte { text: a.modelData.ip; font.family: Theme.mono; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
                    }
                }
            }
        }
        RowLayout {
            visible: !!(k.d.rx || k.d.tx); spacing: 6
            Icone { nom: "arrow-down"; taille: 14 } Texte { text: f.octets(k.d.rx); font.pixelSize: 12; color: Theme.encre2 }
            Texte { text: "·"; font.pixelSize: 12; color: Theme.encre2 }
            Icone { nom: "arrow-up"; taille: 14 } Texte { text: f.octets(k.d.tx); font.pixelSize: 12; color: Theme.encre2 }
        }
        Rectangle {
            visible: !!k.ping; Layout.fillWidth: true; implicitHeight: pt.implicitHeight + 12; radius: 6; color: Theme.surface2; border.width: 1; border.color: Theme.trait
            Icone { x: 10; anchors.verticalCenter: parent.verticalCenter; nom: "activity"; taille: 14; couleur: !k.ping ? Theme.encre2 : k.ping.ok ? f.teinte(f.voie(k.ping.path).ton) : Theme.erreur }
            Texte {
                id: pt; x: 30; y: 6; width: parent.width - 40; font.pixelSize: 12; wrapMode: Text.Wrap; elide: Text.ElideNone
                text: !k.ping ? "" : k.ping.ok ? String(k.ping.ms).replace(".", ",") + " ms · " + (f.voies[k.ping.path] ? f.voies[k.ping.path].label : k.ping.path) + " · " + k.ping.via : k.ping.error || ""
            }
        }
        RowLayout {
            visible: !!k.compte; Layout.fillWidth: true; spacing: 8
            Icone { nom: "key"; taille: 14 }
            Texte {
                Layout.fillWidth: true; font.pixelSize: 12; wrapMode: Text.Wrap; elide: Text.ElideNone
                color: k.compte && k.compte.state === "pending" ? Theme.encre : Theme.encre2
                text: !k.compte ? "" : k.compte.state === "approved" ? (k.compte.synced_at ? "Comptes à jour à " + Qt.formatTime(new Date(k.compte.synced_at * 1000), "HH:mm") : "Comptes : bientôt reçus") : k.compte.state === "refused" ? "Ne reçoit pas tes comptes" : "Demande tes comptes Claude"
            }
            Bouton { petit: true; readonly property bool on: !!k.compte && k.compte.state === "approved"; genre: on ? "plat" : "primaire"; text: on ? "Arrêter" : "Partager mes comptes"; onClicked: k.partager(!on) }
        }
        Rectangle { visible: !!k.charge || !!k.calcul; Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
        Repeater { model: k.charge ? f.charges(k.charge) : []; delegate: ReseauCharge { required property var modelData; mesure: modelData } }
        // ---- bloc « calcul » ------------------------------------------------------------
        Repeater { model: k.calcul && k.calcul.online ? f.charges(k.calcul) : []; delegate: ReseauCharge { required property var modelData; mesure: modelData } }
        Flow {
            visible: !!k.calcul; Layout.fillWidth: true; spacing: 6
            Repeater {
                model: k.calcul ? k.calcul.tools || [] : []
                delegate: Rectangle { required property string modelData; width: ct.implicitWidth + 16; height: 22; radius: 11; color: Theme.surface2; border.width: 1; border.color: Theme.trait; Texte { id: ct; anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 12; color: Theme.encre2 } }
            }
            Texte { visible: !!k.calcul && !(k.calcul.tools || []).length; text: "outils pas encore inventoriés"; font.pixelSize: 13; color: Theme.discret }
        }
        RowLayout {
            visible: !!k.calcul; Layout.fillWidth: true; spacing: 8
            Texte { text: k.calcul ? "Places : " + (k.calcul.running || 0) + "/" + (k.calcul.limit || 2) + (k.calcul.waiting ? " · " + k.calcul.waiting + " en attente" : "") : ""; font.pixelSize: 13; Layout.fillWidth: true }
            Texte { text: "Limite"; font.pixelSize: 13; color: Theme.encre2 }
            Choix {
                implicitHeight: 32; implicitWidth: 76
                elements: [1, 2, 3, 4, 5, 6, 7, 8].map(n => [String(n), String(n)])
                valeur: String(k.calcul ? k.calcul.limit || 2 : 2)
                popup.onVisibleChanged: k.page.menus += popup.visible ? 1 : -1
                onChoisi: v => k.limiter(v)
            }
        }
        ReseauNote { visible: !!k.calcul && !k.calcul.tunnel && !k.calcul.local && !k.calcul.mesh_ip; text: "Ni réseau maillé ni tunnel SSH Ricochet sur cette machine." }
        Item { Layout.fillHeight: true; implicitHeight: 0 }
        Rectangle { visible: actions.visible; Layout.fillWidth: true; implicitHeight: 1; color: Theme.trait }
        Flow {
            id: actions
            readonly property bool aPing: !k.d.moi && !!k.d.online
            readonly property bool aBureau: !!k.d.online && k.d.os === "linux" && !k.d.sansMaille
            readonly property bool aGerer: !!(k.page.st && k.page.st.server) && !k.d.sansMaille
            visible: aPing || aBureau || aGerer
            Layout.fillWidth: true; spacing: 8
            Bouton { visible: actions.aPing; petit: true; icone: "activity"; text: "Ping"; enabled: !k.occupe; onClicked: k.pinger() }
            Bouton { visible: actions.aBureau; petit: true; icone: "monitor"; text: "Bureau"; onClicked: k.page.voirBureau(k.d.name) }
            Bouton { visible: actions.aGerer; petit: true; icone: "pencil"; text: "Renommer"; onClicked: k.renommer() }
            Bouton { visible: actions.aGerer && !k.d.moi; petit: true; icone: "trash"; text: "Retirer"; encre: Theme.erreur; onClicked: k.retirer() }
        }
    }
}
