# CCS pour Android

CCS, c'est Claude Code partout : sur tous tes appareils, toutes tes machines et tous tes comptes.
Cette appli met dans le téléphone Android les sessions de tes PC et de ton serveur (chat, fichiers,
Git, terminal, vocal), le réseau maillé, le calcul réparti, les commandes root à valider et les
comptes Claude Code qui travaillent comme un seul.

Application Android native (Kotlin + Jetpack Compose, Material 3) de CCS. Elle parle directement
à l'API du serveur (par défaut https://ccs.mawena.cloud) : WebSocket `/api/ws?protocol=1` (protocole 1 du pont) pour la RPC et les
événements, routes HTTP pour la connexion. Elle remplace l'ancienne coquille Flutter (vue web),
avec le même identifiant `com.mawena.ccs` : elle s'installe par-dessus.

État : phase 25, tâches 1 à 9 de `ROADMAP.md`. Connexion, client WebSocket, navigation (Accueil,
Sessions, Fichiers, Git, Plus), notifications, partage vers CCS, raccourcis d'appli.

- **Accueil** : compte actif, meilleur compte et décision de la bascule automatique, cartes des
  comptes (jauges, statut, détails repliables, « Basculer sur ce compte » avec confirmation),
  Actualiser, pause de la bascule et de l'orchestrateur, bilan de santé (commande à copier),
  accès à l'**Analyse** (24 h, 7, 30, 90 jours : par projet, modèle, compte, heure). Relu chaque
  minute tant que l'écran est visible et à chaque reconnexion.
- **Sessions** : « En cours » (chats ouverts dans le pont, état en direct par `chat.event`),
  projets (ajouter, retirer de la liste, compte associé), conversations récentes avec coût,
  recherche, menu (Reprendre, Aperçu, Renommer, Supprimer avec « Annuler »), corbeille et
  restauration, **Nouvelle session** (dossier : récents, projets, dépôts git ; compte conseillé
  pour le dossier ; modèle ; droits). Écran **Projet** : compte, « Nouveau chat », conversations.
- **Chat** (comme `web/chat.js`) : toucher une conversation la reprend (`chat.open`) ; fil en direct
  numéroté (`chat.attach` depuis le dernier numéro après chaque reconnexion, carte « Reprendre la
  conversation » si le pont a redémarré), 200 derniers messages du journal puis « Messages plus
  anciens ». Markdown natif (titres, listes, cases, citations, tableaux, liens cliquables, blocs de
  code colorés avec « Copier »), outils repliables avec résultat, regroupés quand ils se suivent,
  diffs des modifications, sous-agents (carte + pastilles et leur vue), autorisations (Autoriser,
  Toujours, Refuser avec motif), questions de Claude, liste de tâches, état (au travail, réflexion,
  attente), Arrêter, séparateurs « Nouvelle conversation » / « Sujet terminé : Claude a effacé la
  conversation » (messages d'avant grisés). Saisie multi-ligne (brouillon gardé), commandes `/`
  envoyées seules avec complétion, commandes `!` dans le dossier du projet (sortie jointe au
  message suivant), images (sélecteur Android, réduites au-delà de 3,5 Mo), appui long sur un
  message : Répondre (citation), Citer un passage, Copier, Étiqueter ; volet Étiquettes ; recherche
  dans le fil (sans accents) ; options modèle / effort / droits ; contexte, alerte « Compacter »,
  coût de la conversation. Liste inversée : seul l'élément qui change se redessine, la vue est
  publiée au plus toutes les 40 ms pendant une réponse.
- **Vocal** : micro dans la saisie du chat (dictée par la reconnaissance vocale du téléphone,
  `RecognizerIntent` en français, sans permission micro ; le texte s'ajoute à la saisie sans
  partir, caché si le téléphone n'en a pas) ; « Lire à voix haute » dans l'appui long sur une
  réponse de Claude (`TextToSpeech`, voix française, Markdown nettoyé : blocs de code annoncés,
  liens réduits à leur texte), « Arrêter » sous la réponse lue ; réglage **Lire les réponses à
  voix haute** (Réglages > Vocal, désactivé par défaut) : chaque réponse terminée du chat affiché
  est lue.
- **Parler à Jarvis** (Plus > Parler à Jarvis, raccourci d'appli « Jarvis », lien `ccs://jarvis`) :
  l'assistant vocal de la maison, par le relais du serveur CCS (`/api/jarvis/oreille`, même jeton
  que l'appli). Appairage une fois : scanner le QR code de `jarvis pair` avec l'appareil photo
  (lien `jarvis://pair?…`, qui ouvre CCS), coller l'adresse, ou saisir code et empreinte ; jeton
  et identifiant d'oreille chiffrés par le Keystore. Puis un bouton : maintenir pour parler (fin
  au relâché), ou toucher une fois (fin au silence) ; micro `AudioRecord` (permission
  `RECORD_AUDIO` demandée au premier appui) rééchantillonné en 16 kHz, texte et voix de la
  réponse (`AudioTrack`), écoute relancée seule si Jarvis pose une question. Le raccourci ouvre
  l'écran déjà en écoute.

- **Fichiers** (comme `web/files*.js`) : onglet Fichiers sur les dossiers permis (Personnel,
  /var/www, /srv) du serveur et de chaque PC du réseau maillé. En haut, une puce par appareil
  (« Serveur CCS », puis les machines de `machines.list`, défilables) ; un PC hors ligne ou sans
  réseau maillé ni tunnel est grisé avec la raison. Choisir un PC ouvre une connexion à part
  (`/api/ws?machine=<id>`) sans changer la machine pilotée ; elle est fermée en quittant l'onglet,
  le dernier appareil choisi est gardé, et « <nom> injoignable : … » s'affiche avec Réessayer.
  Aussi : onglet Fichiers de l'écran Projet et bouton Fichiers du chat. Un
  dossier à la fois (fil d'Ariane, retour : dossier parent), marques git, recherche par nom ;
  nouveau fichier ou dossier, envoi depuis le sélecteur d'Android (par morceaux de 1 Mo, 200 Mo au
  plus, « Remplacer ? » si le nom existe), télécharger vers Téléchargements, partager (feuille de
  partage d'Android), renommer, supprimer (confirmé, avec le nombre d'éléments), copier / couper /
  coller, ajouter aux projets. Fichier ouvert : code coloré numéroté (coloration du chat),
  Markdown rendu (« Aperçu »), images (zoom à deux doigts), retour à la ligne au choix, modifier et
  enregistrer (conflit signalé si le fichier a changé), départ confirmé s'il reste des
  modifications. Dans le chat, les chemins du projet cités par Claude (`chemin` ou `chemin:ligne`)
  et les chemins des diffs ouvrent le fichier (à la ligne).
- **Git** (comme `web/git.js`) : onglet Git de l'écran Projet et
  bouton Git du chat. Branche et suivi (↑ ↓), Fetch / Pull / Push confirmés (Push forcé à part),
  fichiers indexés, modifiés, non suivis, diff dépliable avec numéros (affichage du chat),
  indexer / désindexer par fichier, tout, ou par morceau ; commit (message proposé, amend
  confirmé) ; historique par pages de 50 et détail d'un commit (message, diff de chaque fichier) ;
  branches locales, distantes et tags.

- **Feuille de route** (comme `web/roadmap.js`) : onglet de l'écran Projet et volet du chat
  (menu ⋮). Phases avec progression (repliables ; celles qui ont une case vide ouvertes, la phase
  en cours à l'écran), cases à cocher (mises à jour sur place ; le pont refuse si la ligne a changé
  ailleurs : « Recharger »), « Faire… » sur une tâche : dans ce chat, dans un nouveau chat (le
  message part dès l'ouverture, une seule fois) ou cette nuit (tâche de fond).
- **Tâches de nuit** (comme `web/pages-tasks.js`) sur l'Accueil : filtres À venir, Finies,
  Échouées, Annulées ; journal d'une tâche relu toutes les 3 s tant qu'elle tourne ; Reprendre
  (ouvre la session dans un chat), Annuler, Supprimer (confirmés) ; Nouvelle tâche (dossier,
  message, quand : dès qu'il y a du quota, cette nuit ou à une heure ; droits ; modèle).
- **Travail du chat** (menu ⋮ du chat) : volet **Changements de la session** (comme
  `web/chat-changes.js`) : fichiers changés par Claude avec leur diff numéroté, « Ouvrir le
  fichier », « Annuler ce fichier », « Revenir ici » avant un message (liste des fichiers remis,
  confirmé ; empreintes envoyées pour que le pont refuse si un fichier a bougé). **Messages
  enregistrés** (icône marque-page de la saisie, comme `web/chat-saved.js`) : insérer, enregistrer
  le texte en cours (tous les projets ou ce projet), supprimer.
- **Réglages** (Plus > Réglages, comme `web/settings.js`) : thème de l'appli (automatique, clair,
  sombre ; propre au téléphone), serveur (changer d'adresse = se reconnecter), déconnexion ; tous
  les réglages du serveur, mêmes groupes et bornes que le web (dont l'effacement automatique
  `chat.auto_clear`), chacun enregistré seul (✓ ou Entrée pour les champs) ; **Téléphone (ntfy)**
  (comme `web/pages-phone.js`) : réglages, nouveau canal (confirmé), lien d'abonnement à ouvrir
  dans ntfy ou copier, essai ; **Appareils** (`/api/tokens`, révoquer par `/api/revoke`).
- **Terminal** (Plus > Terminaux, menu ⋮ du chat, icône de l'écran Projet ; comme
  `web/terminal.js`) : un shell du serveur (`term.*` de `bridge_term.py`) dans un émulateur
  VT100/xterm complet (celui de Termux : couleurs 256 et 24 bits, curseur, effacements, régions de
  défilement, écran alternatif, collage entre crochets, réponses au programme). Clavier du
  téléphone sans suggestions, touches physiques ; barre de touches : Échap, Tab, Ctrl et Alt
  collants, flèches (mode « application » respecté), `| ~ / - _ * & $`, Début, Fin, PgPréc,
  PgSuiv ; Coller, Copier tout le texte, taille du texte (menu ou deux doigts, gardée) ; historique
  au doigt (dans less, vim… le doigt envoie les flèches). Taille envoyée au pont (`term.resize`) à
  chaque changement (clavier ouvert, rotation). Plusieurs terminaux à la fois ; ils restent ouverts
  en changeant d'écran, se rattachent après une coupure (fin de la sortie réaffichée) et ceux
  ouverts ailleurs (version web) se reprennent depuis la liste. Fond sombre dans les deux thèmes.
  **Ajouter un compte** sur l'Accueil : `ccs add <nom>` dans un terminal, comme le web.

- **Notifications** (Plus > Réglages > Notifications, actives par défaut) : un chat qui finit son
  tour (retour au repos après un travail, pas après « Arrêter »), une autorisation ou une question
  de Claude. Canaux « Fin de tour » et « Attend ta réponse » ; titre de la conversation, toucher
  ouvre le chat ; **Autoriser** / **Refuser** dans la notification d'une autorisation
  (`chat.answer`). Rien pour le chat affiché à l'écran (ses notifications partent quand on
  l'ouvre) ; une demande réglée ailleurs retire la sienne. **Rappel unique** si la réponse se fait
  attendre, avec le réglage du serveur « Rappel d'attente » (`alerts.waiting_reminder_min`,
  10 min), comme le bureau. Mécanisme : service de premier plan (type `remoteMessaging`, sans
  limite de durée) qui garde le WebSocket en arrière-plan, notification discrète « CCS connecté »
  (canal « Connexion en arrière-plan », à importance minimale, masquable). Il rattache le
  WebSocket à tous les chats du pont (`chat.list` puis `chat.attach`, à chaque connexion ; chaque
  minute pour les chats ouverts ailleurs) ; pas de réveil programmé, Doze respecté (la reconnexion
  suit le réseau). Permission des notifications (Android 13+) demandée au premier chat ouvert, ou
  depuis les réglages. **ntfy** (page Téléphone du serveur) fait la même chose sans l'appli : les
  réglages le signalent s'il est actif, pour ne garder que l'un des deux.
- **Partage vers CCS** (feuille de partage d'Android : texte, images, fichiers, un ou plusieurs) :
  choisir un chat en cours ou « Nouveau chat… » (dossier). Le texte va dans la saisie, les images
  (PNG, JPEG, GIF, WebP ; 5 au plus) en pièces jointes, les autres fichiers sont envoyés dans le
  dossier du projet (`files.upload`, jamais d'écrasement : « nom (2).ext ») puis cités dans la
  saisie. Rien ne part à Claude avant qu'on envoie.
- **Raccourcis d'appli** (appui long sur l'icône) : « Nouveau chat » (feuille Nouvelle session) et
  « Sessions ».
- **Sous-agents** dans le chat : un sous-agent fini quitte la barre des pastilles (sauf celui qu'on
  regarde) ; « Terminés (n) » au bout de la barre liste les finis, le plus récent en tête, et
  rouvre leur vue (comme `tidyPills` de `web/chat.js`).

## Connexion

- **Appairage (recommandé)** : identifiant et mot de passe Ubuntu, puis code TOTP, envoyés à
  `/api/pair`. Première connexion : le secret TOTP s'affiche (copier, ou l'ouvrir dans l'appli
  d'authentification), puis le premier code part à `/api/enroll`. Le serveur rend un **jeton
  d'appareil**, envoyé ensuite en `Authorization: Bearer` ; il est gardé chiffré (AES-GCM, clé du
  Keystore d'Android, sauvegarde désactivée) et se révoque depuis la version web.
- **Portier** (si `/api/portier` le dit actif) : la page de Portier s'ouvre dans une vue web ;
  au retour sur le serveur, l'appli garde les cookies (chiffrés), puis demande un **jeton
  d'appareil** durable (`POST /api/apptoken`, nom : le modèle du téléphone, « Pixel 4 XL ») et
  passe au Bearer ; les cookies restent envoyés à côté (ils servent à `/api/tokens` et
  `/api/revoke`). Si le serveur ne connaît pas encore la route (404), l'appli garde les cookies
  seuls ; une connexion Portier d'avant le jeton le demande une fois au démarrage.

Jeton révoqué ou session finie (401, ou fermeture 4001) : retour à l'écran de connexion. Sinon le
client se reconnecte seul (1 s, 2 s… 30 s ; tout de suite quand le réseau revient).

L'adresse du serveur se change sur l'écran de connexion (**Changer**).

**Onglet Réseau** : tout ce qui touche aux machines y est réuni (plus d'écran Machines à part).
Une fiche par appareil du réseau maillé ; celle d'une machine de calcul (`machines.list`) montre
aussi sa charge, sa mémoire, ses outils, ses places et sa limite de travaux, avec le bouton
**Piloter**. Rattachement : la fiche du serveur ↔ la machine locale ; sinon l'adresse `mesh_ip`
parmi les IP de l'appareil, ou `mesh`, `id` ou `host` égal au nom ou à l'hôte de l'appareil. Les
machines joignables seulement par Ricochet ont leur fiche « Par Ricochet ». Suivent les
**Travaux**, **Lancer une commande**, l'ajout d'un appareil (PC Linux par `machines.add` quand le
relais et ses jetons sont réglés, sinon par la clé du réseau maillé) et, replié, le **Secours
Ricochet** (réglages du relais).

**Machine pilotée** : comme le web, l'appli peut piloter une autre machine (le PC, joint par le
réseau maillé ou le tunnel Ricochet) au lieu du serveur : bouton **Piloter** de sa fiche, dans
l'onglet **Réseau**. Le WebSocket passe alors par `/api/ws?protocol=1&machine=<id>` ; un
bandeau d'accent rappelle la machine pilotée ; si elle est injoignable (fermeture 4010), l'appli
retente comme après une coupure. Les notifications suivent la machine choisie.

## Construire

On construit sur `lp-home` (JDK 17 dans `~/opt/jdk17`, SDK dans `~/Android/Sdk`, exports dans
`~/.profile`), depuis ce dossier. `local.properties` (ignoré par git) est créé par la commande :

```sh
ccs remote run --machine lp-home --fetch app/build/outputs/apk/release -- bash -lc \
  'echo "sdk.dir=$HOME/Android/Sdk" > local.properties; nice -n 10 ./gradlew --no-daemon testReleaseUnitTest assembleRelease'
```

L'APK arrive dans `app/build/outputs/apk/release/app-release.apk`. L'émulateur de Termux vient de
JitPack (`https://jitpack.io`, limité au groupe `com.github.termux.termux-app`). Gradle est bridé
(`gradle.properties` : 2 Go, compilateur Kotlin dans le même processus) pour ne pas réveiller
la surveillance de la mémoire.

**Version** : `versionName` et `versionCode` dans `app/build.gradle.kts` ; le `versionCode` doit
toujours augmenter (33 aujourd'hui pour 0.29.0 ; l'appli Flutter 0.26.1 avait 27).

## Signature

La version de publication doit être signée avec la clé de débogage d'origine, celle de
l'application déjà installée (empreinte SHA-256 `4FDC76…81F5`), sinon la mise à jour ne s'installe
pas par-dessus. Après une construction sur `lp-home`, on re-signe sur le VPS, où se trouve cette clé :

```sh
~/Android/Sdk/build-tools/36.0.0/zipalign -p 4 app-release.apk app-aligne.apk
~/Android/Sdk/build-tools/36.0.0/apksigner sign --ks ~/.android/ccs.keystore \
  --ks-key-alias androiddebugkey app-aligne.apk
```

## Installer sur le téléphone

Par le réseau maillé (débogage sans fil activé sur le téléphone) :

```sh
adb connect 100.64.0.3:5555
adb -s 100.64.0.3:5555 install -r app-aligne.apk
```

## Structure

- `app/src/main/java/com/mawena/ccs/`
  - `reseau/CodecRpc.kt` : format des trames du WebSocket (appel, réponse, erreur, événement).
  - `reseau/CcsClient.kt` : client WebSocket (OkHttp) : appels suspendus, événements en Flow,
    reconnexion, état observable.
  - `reseau/ApiHttp.kt`, `reseau/Modeles.kt` : routes HTTP (`/api/health`, `/api/pair`,
    `/api/enroll`, `/api/portier`, `/api/session`) et modèles kotlinx.serialization.
  - `donnees/` : adresse du serveur, coffre chiffré des identifiants, enregistrement dans
    Téléchargements (MediaStore).
  - `reseau/ModelesComptes.kt`, `reseau/ModelesSessions.kt` : réponses des RPC des comptes, du
    bilan, de l'analyse, des projets, conversations, chats et corbeille.
  - `logique/Format.kt` : textes et calculs sans Android (« il y a… », nombres courts, chemins,
    états des chats, dossiers proposés par « Nouvelle session »).
  - `donnees/Recents.kt` : derniers dossiers ouverts.
  - `reseau/ModelesFichiers.kt` : réponses de `files.*`, `work.files` et `git.*`.
  - `logique/Appareils.kt` (appareils de l'onglet Fichiers, joignables ou non) et
    `reseau/ConnexionFichiers.kt` (seconde connexion fixée sur un appareil).
  - `logique/Fichiers.kt` (chemins, fil d'Ariane, familles, tailles, morceaux), `LiensFichiers.kt`
    (chemins cités dans le chat), `Git.kt` (groupes de fichiers, suivi, diffs en lignes, refs).
  - `ui/Demandes.kt` : confirmations et saisies de nom attendues par une coroutine.
  - `ui/fichiers/` : `PanneauFichiers.kt`, `EcranFichier.kt` (lecture, édition, image),
    `EcransFichiers.kt` (onglet, projet), `Transferts.kt` (téléchargement, envoi, partage par
    FileProvider), `Commun.kt` (icônes, presse-papier des fichiers).
  - `ui/git/` : `PanneauGit.kt`, `EcransGit.kt` (onglet, projet, détail d'un commit).
  - `reseau/ModelesTravail.kt` : réponses de `roadmap.*`, `tasks.*`, `work.changes`,
    `rewind.*`, `saved.*`, `settings.*`, `phone.*`, `term.*` et de `/api/tokens`.
  - `logique/Travail.kt` (feuille de route, tâches de fond, diff unifié, retour arrière),
    `DefReglages.kt` (groupes, bornes et lecture des réglages du serveur), `Touches.kt` (Ctrl et
    Alt collants, flèches, taille du terminal).
  - `donnees/PrefsAppli.kt` : thème, taille du texte du terminal, notifications.
  - `logique/Veilleur.kt` : décision des notifications (fin de tour, attente, rappel, chat
    affiché), sans Android ; `logique/Partage.kt` : analyse d'un partage (texte, images, fichiers),
    noms libres, saisie composée.
  - `notif/` : `ServiceVeille.kt` (service de premier plan), `Veille.kt` (rattachement aux chats,
    file d'événements), `Notifs.kt` (canaux, notifications), `RecepteurActions.kt` (Autoriser /
    Refuser) ; `ui/FeuillePartage.kt` (choix du chat pour un partage), `ui/Notifications.kt`.
  - `ui/travail/` : `PanneauFeuilleDeRoute.kt`, `SectionTaches.kt`, `PanneauChangements.kt`,
    `FeuilleMessages.kt` ; `ui/reglages/EcranReglages.kt`.
  - `terminal/` : `SessionTerminal.kt` (un terminal du pont dans l'émulateur), `Terminaux.kt`
    (sessions, événements `term.output` / `term.exit`, rattachement, saisie dans l'ordre),
    `VueTerminal.kt` (dessin, clavier, gestes) ; `ui/terminal/` : écran d'un terminal (barre de
    touches) et liste.
  - `logique/` (chat) : `EvenementChat.kt` (événements du pont), `FilChat.kt` (fil : réception,
    sous-agents, regroupement), `Markdown.kt`, `Coloration.kt`, `Diff.kt`, `Citation.kt`,
    `Outils.kt`, `Envoi.kt` (commandes `/` et `!`, recherche, étiquettes, alerte de contexte).
  - `ui/` : thème CCS, navigation (`Destinations.kt`), composants communs (`Commun.kt`), écrans
    (connexion, Portier, accueil, bilan, analyse, sessions, projet, plus).
  - `logique/Jarvis.kt` : oreille de Jarvis sans Android (adresse d'appairage, messages du
    protocole des oreilles, trames de son, rééchantillonnage, phrase en cours) ; `jarvis/` :
    `LienJarvis.kt` (WebSocket du relais), `OreilleJarvis.kt` (micro, lien, voix) ;
    `ui/jarvis/EcranJarvis.kt` (appairage, bouton).
  - `ui/chat/` : `ModeleChat.kt` (ViewModel : RPC et événements du chat), `EcranChat.kt`,
    `ElementsChat.kt`, `MarkdownVue.kt`, `Saisie.kt` (saisie, options, images), `Feuilles.kt`.
- `app/src/main/res/` : icône adaptative (motif dans la zone sûre, fond uni, version monochrome),
  petite icône des notifications, raccourcis d'appli (`xml/raccourcis.xml`).
- `app/src/test/` : tests JVM (codec RPC, client contre un faux serveur, adresse, coffre, récents,
  lecture des réponses du pont, textes et filtres, événements et fil du chat, Markdown,
  coloration, diff, citation, envoi, chemins et liens de fichiers, réponses de `files.*` et `git.*`,
  feuille de route, tâches, diff unifié, réglages, touches, émulateur du terminal sur la JVM,
  `/api/apptoken`, `/api/tokens` et `/api/revoke` contre un faux serveur, décision des
  notifications et rappel, analyse du partage, barre des sous-agents, oreille de Jarvis).

## Licence

Celle de CCS (voir `LICENSE` à la racine du dépôt).

L'émulateur du terminal vient des modules `terminal-emulator` et `terminal-view` de Termux
(<https://github.com/termux/termux-app>, version 0.118.0, par JitPack), sous **licence Apache 2.0**
(code issu d'Android-Terminal-Emulator de Jack Palevich ; le reste de Termux est sous GPLv3 et
n'est pas utilisé). L'appli s'en sert tel quel : `TerminalEmulator` pour l'analyse des séquences,
`TerminalRenderer` et `KeyHandler` pour le dessin et les touches.
