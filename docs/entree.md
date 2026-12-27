# Clavier et souris à distance (phase 69)

Un téléphone, la version web ou un autre PC du réseau maillé sert de **clavier et de souris**
pour un PC Linux. Le PC reçoit les ordres par le pont CCS (serveur de l'utilisateur sur le VPS)
et les injecte par **uinput**, comme un vrai clavier branché. Même schéma que le son partagé
(`docs/audio.md`) : annonce au pont, puis événements relayés.

## 1. Annonce

Chaque PC pilotable (service utilisateur `ccs-entree`) s'annonce **toutes les 30 s** ; le pont
l'oublie **90 s** après sa dernière annonce.

```json
→ {"method": "input.announce", "params": {
     "device": "pc-salon",           // nom sur le réseau maillé (lettres, chiffres, . _ -)
     "label": "PC de la maison",       // nom affiché (facultatif, 60 caractères au plus)
     "system": "linux",             // linux | macos | windows | autre
     "keyboard": true, "mouse": true}}
← {"ok": true, "every": 30, "forget_after": 90}

→ {"method": "input.forget", "params": {"device": "pc-salon"}}     // retrait immédiat (arrêt)
← {"ok": true}

→ {"method": "input.list"}
← {"devices": [{"device": "pc-salon", "label": "PC du bureau", "system": "linux",
                "keyboard": true, "mouse": true, "raw": true, "age": 12.4}]}   // triés par nom affiché
```

## 2. Envoi

```json
→ {"method": "input.send", "params": {"target": "pc-salon", "events": [ … ]}}
← {"ok": true}
```

Au plus **200 événements** par envoi ; chaque champ est validé (erreur `invalide` sinon). Cible
non annoncée : erreur `introuvable`. Le pont pousse alors à tous les clients l'événement
`input` `{"target": "pc-salon", "events": [ …événements nettoyés… ]}` : seul le PC `target`
l'applique. Les `input.*` sont toujours traités sur le serveur, jamais relayés.

## 3. Événements

| `t` | Champs | Effet |
|---|---|---|
| `text` | `text` (1 à 2000 caractères) | tape le texte selon la disposition du PC (`\n` : Entrée, `\t` : Tab) |
| `key` | `key`, `mods` (`ctrl`, `shift`, `alt`, `meta`) | une touche, modificateurs tenus pendant l'appui |
| `code` | `code` (`KeyboardEvent.code`), `down` | appuie ou relâche une touche physique ; la lettre suit la disposition du PC piloté |
| `alive` | | pilotage en cours : après `code` ou `alive`, 5 s de silence relâchent tout ce qui est tenu |
| `move` | `dx`, `dy` (entiers, ±2000) | déplacement relatif du pointeur |
| `click` | `button` (`left`, `right`, `middle` ; défaut `left`), `count` (1 ou 2) | clic ou double clic |
| `button` | `button`, `down` (`true`/`false`) | appuie ou relâche (glisser-déposer) |
| `scroll` | `dx`, `dy` (crans, ±50) | molette ; `dy` > 0 : vers le bas, `dx` > 0 : vers la droite |

`code` et `alive` demandent un PC qui annonce `"raw": true` (2.39.0). `CODES` de
`ccs_app/server/bridge_input.py` donne la liste des touches physiques.

Noms de touches (façon `KeyboardEvent.key`) : `Enter`, `Backspace`, `Tab`, `Escape`, `Delete`,
`Insert`, `Home`, `End`, `PageUp`, `PageDown`, `ArrowUp`, `ArrowDown`, `ArrowLeft`,
`ArrowRight`, `F1` à `F12`, `" "`, `AudioVolumeUp`, `AudioVolumeDown`, `AudioVolumeMute`, ou une
lettre ou un chiffre seul (`{"t": "key", "key": "c", "mods": ["ctrl"]}` : copier).

### Pilotage web (`#/reseau/pilotage`)

Clavier et souris ensemble : un clic capture le pointeur et le clavier. « Capture complète » ajoute
le plein écran et le Keyboard Lock (Chrome, Edge, Brave, Opera sur ordinateur) : Super, Alt+Tab et
Échap partent aussi vers le PC. **Ctrl+Alt+Q** rend la main et relâche tout. Ctrl+Alt+Suppr
(Windows) et les raccourcis que le système local réserve ne peuvent pas être capturés.

## 4. Côté PC Linux (`ccs_app/entree.py`)

- Périphérique virtuel **« CCS clavier-souris »** créé par ioctl sur `/dev/uinput` (clavier
  complet, souris relative, deux molettes). Les boutons encore tenus sont relâchés à l'arrêt.
- **Disposition** : `localectl status` (X11 Layout/Variant), sinon `/etc/default/keyboard` ;
  première disposition si plusieurs. La touche et les modificateurs (Maj, AltGr) de chaque
  caractère viennent de **libxkbcommon** (ctypes) ; sans elle, tables `fr` (AZERTY) et `us`
  intégrées. Une lettre accentuée absente de la disposition passe par une touche morte (`ê` :
  `^` puis `e`). Un caractère introuvable est ignoré et signalé au journal.
- **Droits** : le paquet installe la règle udev `70-ccs-uinput.rules`
  (`KERNEL=="uinput", GROUP="input", MODE="0660", TAG+="uaccess"`) et charge le module au
  démarrage (`/usr/lib/modules-load.d/ccs-uinput.conf`). Depuis la 1.34.1, `uaccess` donne
  l'accès à l'utilisateur connecté au poste, sans reconnexion. Sans session locale, il faut le
  groupe `input` : sans droit d'écriture sur `/dev/uinput`, l'agent ne s'annonce pas et le dit
  au journal.

```bash
sudo usermod -aG input $USER     # sans session locale seulement, puis nouvelle session
ccs input enable                 # service ccs-entree (systemctl --user)
ccs input status                 # accès à /dev/uinput, disposition, réseau, service
ccs input list                   # PC annoncés
ccs input send pc-salon --text "bonjour" --key Enter
ccs input send pc-salon --key t --mods ctrl,shift
journalctl --user -u ccs-entree  # journal de l'agent
```

Attention : appartenir au groupe `input` permet aussi de lire les claviers physiques. Ne
l'accorder qu'à son propre compte.
