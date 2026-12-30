# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 119, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 101 : moteur Codex (ChatGPT Team) (en cours)
- [x] Connexion Codex (`~/.codex/auth.json`) partagée entre les machines (2.16.0)
- [ ] Connexion au compte Team « MawenaLand » (code d'appareil à autoriser dans l'espace de travail, ou `codex login` dans un navigateur)
- [x] Codex comme moteur de chat : fournisseur « codex » (`codex_engine.py`, `codex exec --json`), dans tous les clients
- [x] Historique d'un fil Codex relu depuis `~/.codex/sessions` (après redémarrage du pont) ; fils Codex dans la liste des sessions (2.33.0)

## Phase 110 : recherche globale (2.33.0, 2.45.0) (terminée)
- [x] Une seule recherche dans les sessions, les fichiers des projets et les tâches de toutes les machines, avec ouverture directe : web, Android, iPhone, bureau

## Phase 111 : journal commun des actions (2.33.0, 2.45.0) (terminée)
- [x] Un journal unique, sans aucun secret, filtrable par type, machine et date : web, Android, iPhone, bureau, `ccs journal`

## Phase 112 : première configuration guidée (terminée)
- [x] Assistant au premier lancement (web, bureau, `ccs setup`) : outils avec la commande qui corrige, compte Claude ou Codex, réseau maillé, première session
- [x] Relançable depuis les Réglages ; relit la machine, donc reprend où il s'était arrêté

## Phase 120 : conversation vocale façon ChatGPT (en cours)
- [x] Web : écran plein cadre, envoi au silence, lecture de la réponse, réécoute, coupure de parole, micro coupé (2.24.0)
- [x] iPhone : même boucle avec la reconnaissance et la voix d'iOS (`Dictee.swift`, `Lecteur.swift`), écran dédié (à vérifier sur l'appareil)
- [x] Android : même boucle (`Lecteur.kt`, reconnaissance du téléphone) (APK compilé sur Kaggle ; à essayer sur le Pixel)
- [x] Voix neuronale gratuite du pont (edge-tts), lecture phrase par phrase sur le web et l'iPhone
- [x] Lire les phrases dès qu'elles arrivent, sans attendre la fin du tour (2.33.0)
- [ ] Bureau : conversation avec Whisper local

## Phase 121 : coffre central, une seule demande de mot de passe (en cours)
- [x] Mode permanent du coffre : clé d'appareil (`~/.config/ccs/coffre.key`) qui ouvre le coffre seul au démarrage, sans expiration ; `coffre.permanent {actif}` ; bouton dans la version web
- [x] Un mot de passe root donné par un appareil (vérifié par sudo) est rangé dans le coffre (`root@<machine>`), local ou dans le coffre distant (`coffre.distant`, ex. lp-work → VPS) ; il n'est plus jamais redemandé
- [x] Migration : le mot de passe déjà gardé dans `root.vault` est copié dans le coffre au démarrage
- [x] Applis iOS et Android : afficher « Ouvert en permanence » (`permanent`, `restant` nul) et le bouton du mode permanent
- [x] Secret quelconque (site web, jeton) : si l'entrée manque, demander la valeur aux appareils puis la ranger (`coffre.ask` de type valeur)
- [ ] Activer le mode permanent sur le VPS (2.33.0 installée) : demande le mot de passe maître, donc par Charles dans la page Coffre

## Phase 122 : CCS sans lp-work, Market depuis le VPS (terminée)
- [x] Décision de Charles (24/12/2026) : CCS n'utilise plus lp-work (ni `pc-bureau`)
- [x] Market : retirer le tunnel `ssh -D lp-work` ; requêtes depuis le VPS, connexion dans le Firefox de `bureau.mawena.cloud` (projet Bureau)
- [x] `ccs market login` : connexion depuis le VPS, cookies toujours dans `~/.config/ccs/market/session.json`
- [x] Coffre : `coffre.distant` ne doit plus viser lp-work (phase 121)
- [x] Retirer lp-work des machines par défaut (`ccs remote`, installation après release, adb/Impactor) et mettre README et docs à jour
- [x] Première connexion par Charles (`ccs market login`) puis une recherche d'essai (vérification d'identité possible)
- [x] Bureau retiré le 25/12/2026, remplacé par Navi (réglé sur le VPS par `firefox_profile`) : mettre `https://navi.mawena.cloud` et `~/Work/Navi` par défaut dans `market.py`, `market_cli.py` et le README

## Phase 123 : Jarvis dans les applis (2.28.0 à 2.30.0) (en cours)
- [x] Pont : relais vers le nouveau Jarvis, annonces, dernière réponse et message d'une session ; ancienne oreille retirée
- [x] Android : conversation en direct, « Hey Jarvis » écran éteint, notifications et confirmations
- [x] Bureau, iPhone : le bouton ouvre la page de Jarvis
- [x] Web : Jarvis en entier dans l'onglet, vivant d'un onglet à l'autre (2.29.0)
- [x] Suivi en direct, réponses aux questions et autorisations, interruption, étapes des sous-agents (2.29.0)
- [x] Android : radio demandée à Jarvis, commandes multimédias (2.29.0)
- [x] iPhone : Jarvis en entier dans l'appli ; Android : panneaux sessions, médias et comptes (2.30.0)
- [ ] Essai réel sur l'iPhone (micro, écho, conversation gardée d'un écran à l'autre)
- [ ] Essai réel sur le Pixel (réaction au mot d'éveil, écho, batterie sur une journée)

## Phase 124 : Market sur tous les sites de Lomé (2.31.0) (terminée)
- [x] Recherche en même temps sur Facebook, CoinAfrique, Assigamé, Togo Goo, Assivito, Achetia, Nicelia, LKM Boutique et Shop Blokode
- [x] Boutiques des vendeurs Facebook de nouveau lisibles (annonces chargées au défilement)
- Écartés : Togo Papel, Loozap, Jumia, Afribaba (robots bloqués) ; Expat (aucune annonce au Togo) ; Coind'Occasion, Faitchap, ReferenciaShop (hors service) ; DCN, Togolese Shop, KaiiDEM, Computer Pro (résultats illisibles sans leur API privée) ; O-Market (à l'abandon)

## Phase 125 : relier un PC en installant `ccs-desktop` (2.32.0) (terminée)
- [x] Paquet `ccs-desktop` : application de bureau et client du réseau maillé, sans aucune clé d'entrée
- [x] Accord donné par un appareil déjà connecté (QR code, code court à comparer), essayé contre le vrai serveur
- [x] Paramètres → Réseau maillé : relier ou couper ; `ccs network join` / `leave`

## Phase 126 : alerte bonnes affaires et comparateur du Market (2.33.0) (terminée)
- [x] Recherches enregistrées, relancées à rythme très bas (accord de Charles du 25/12/2026 : Facebook compris, CoinAfrique exclu), notification des nouveautés et des baisses de prix
- [x] Comparateur : photo, prix, état et lien côte à côte, doublons entre sites regroupés

## Phase 127 : brief du matin par Jarvis (Jarvis 0.11.0) (en cours)
- [x] Rendez-vous, mails importants et sessions terminées dans la nuit, à 7 h 30, réglable (Jarvis → Comptes)
- [ ] Relier l'agenda dans Jarvis → Comptes (Charles)

## Phase 128 : comptes automatiques sur un nouveau PC (2.34.0, 2.34.1) (terminée)
- [x] Le PC relié va chercher les comptes sur le VPS par le réseau maillé, sans SSH ; accord unique, secret par PC
- [x] Page Réseau (« Partager mes comptes »), réglage du bureau, `ccs network accounts`
- [x] Vérifié sur `srv-home-mawena-1` le 25/12/2026 : `mawena3` reçu ; faux « attend ton accord » corrigé (2.34.1)

## Phase 129 : charge des PC, Jarvis dans les chats (2.35.0, Jarvis 0.13.0) (en cours)
- [x] Charge et mémoire de chaque PC envoyées au VPS, affichées page Réseau et par Jarvis
- [x] Jarvis annonce un PC qui tombe ou revient (jamais la nuit ; réglable)
- [x] Web : Jarvis remplace la conversation vocale des chats ; `hidden = true` masque une machine
- [x] `srv-mawena-home-1` pilotable depuis la liste des sessions (26/12/2026)
- [x] Applis iPhone et Android : le même bouton Jarvis dans les chats (2.37.0)

## Phase 130 : `ccs-desktop` règle tout (2.36.0) (terminée)
- [x] Toutes les dépendances installées, service CCS dès le démarrage du PC ; test qui l'impose
- [x] PC accepté : clé du VPS autorisée et machine déclarée d'elles-mêmes ; réglage pour refuser
- [x] « Connexion perdue » s'efface seul au retour d'une machine ; vraie cause d'un pont qui ne démarre pas
- [x] Clavier et souris à distance activés d'office, et après un redémarrage (2.38.0)
- [x] Web : pilotage clavier et souris ensemble, capture complète (Super, Alt+Tab), sortie par Ctrl+Alt+Q (2.39.0)
- [x] Web : Jarvis dans un panneau à droite du chat (2.39.0)
- [x] Lecteurs du PC (musique, vidéo) annoncés d'office à CCS et à Jarvis (2.40.0)
- [x] PC accepté : serveur CCS ajouté sans mot de passe ni code, accès révocable (2.41.0)
- [x] Jarvis réveille une session en veille (2.41.0, Jarvis 0.15.0)
- [x] Mot de passe root d'un autre PC demandé dans CCS web (2.42.0)

## Phase 131 : messages, voix et écho de Jarvis (2.43.0, Jarvis 0.16.0) (en cours)
- [x] Android : WhatsApp, Telegram et Gmail lus dans les notifications, triés par Jarvis (« n non lus, n à lire »)
- [x] Jarvis ne s'entend plus parler, web et Android ; 12 voix au choix
- [x] Android : « Hey Jarvis » entendu après une mise en veille à la main
- [ ] Activer « Lire mes messages » sur le Pixel et essayer l'écho au haut-parleur (Charles)
- [x] « Hey Jarvis » à la française : web (Jarvis 0.18.0) et Android (3.2.0), un essai sur deux reconnu, sans plus de faux réveils
- [ ] L'essayer avec sa vraie voix (Charles)

## Phase 132 : bureaux des machines dans Réseau, première étape de la 3.0 (2.44.0, GNOME-WEB 0.4.0) (terminée)
- [x] Bureau séparé d'une machine dans CCS, relayé par le réseau maillé (interface servie par CCS, données seulement)
- [x] Écran réel de la machine : vu, piloté, verrouillé et déverrouillé ; partage coupé en quittant
- [x] Capture complète du clavier en plein écran, Ctrl+Alt+Q pour quitter
- [x] Essai réel sur `srv-mawena-home-1` : écran 1920×1080 reçu, première image en 0,3 s, partage arrêté seul (27/12/2026)
- [x] Proposer GNOME-WEB à l'installation de `ccs-desktop` (avec accord : son service tourne en root) (3.1.0)

## Phase 133 : suite de la 3.0 (3.0.0) (terminée)
- [x] Première configuration guidée (phase 112)
- [x] Mêmes fonctions partout (2.45.0) : recherche globale et Journal sur iPhone, Android et bureau (phases 110 et 111)
- [x] Accueil autour de Jarvis sur le web, Android et iPhone : sessions, machines, messages et brief sur un seul écran ; comptes dans leur page (2.45.0, Jarvis 0.17.0)
- [x] Ménage : restes de lp-work et compatibilités 1.x retirés (les données et réglages déjà écrits restent lus) ; publication de la 3.0.0

## Phase 134 : 3.1 (3.1.0) (terminée)
- [x] Changer d'onglet par Alt+← et Alt+→ (web et bureau)
- [x] Bureaux : connexion refusée « origine inconnue » sur le port 443, corrigée et essayée sur les deux PC
- [x] « Hey Jarvis » à la française reporté à la 3.2.0 (phase 131)

## Phase 135 : PC injoignable (3.1.1) (terminée)
- [x] L'écran de connexion (`gdm-greeter`) ne lance plus CCS et ne remplace plus l'utilisateur du PC

## Phase 136 : adresses des machines dans Réseau (3.2.1) (terminée)
- [x] Adresses IP de chaque machine affichées de nouveau (plus données par les clients Tailscale récents)

## Phase 137 : épingler et marquer important (3.3.0) (terminée)
- [x] Projets et sessions épinglés en tête ou marqués importants, partagés entre tous les appareils
- [x] Filtre « Importants » sur le web, le bureau, Android et iPhone
- [x] Épingle conservée après un `/clear`

## Phase 138 : Jarvis se souvient (3.4.0, Jarvis 0.20.0) (terminée)
- [x] Mémoire des échanges commune à tous les appareils ; listes, météo et Claude en renfort
- [x] APK et paquets publiés ; serveur à jour
- [x] Pixel à jour ; IPA 3.4.0 publiée

## Phase 139 : onglets dans Firefox (3.4.1) (terminée)
- [x] Déplacer un onglet ou une session pendant que d'autres travaillent ; lâché à côté, la page reste

## Phase 140 : accès temporaire au réseau maillé (3.5.0) (terminée)
- [x] Réseau → Temporaire : une machine Linux reste dans le réseau tant que la page est ouverte, sans rien installer

## Phase 141 : noms des machines et droits par défaut (3.6.0) (en cours)
- [x] Noms `mawena-<lp|srv|desk>-<indicatif>-<numéro>` ; réglages conservés quand une machine est renommée
- [x] « Tout autoriser » par défaut pour les nouvelles sessions, sur tous les appareils
- [x] Charge des PC du réseau maillé dans le calcul réparti
- [ ] VPS renommé `mawena-srv-cloud-1` quand tous les PC auront la 3.6.0 (les versions d'avant cherchent l'ancien nom)
- [x] Compactage au seuil de CCS pendant un long tour, moins de demandes en « Tout autoriser » (3.7.2)
- [x] Demande d'un sous-agent : fausse attente et compactage bloqué corrigés (3.8.2)

## Phase 142 : application native Qt (3.7.0 à 3.9.2) (en cours)
- [x] Paquet `ccs-natif` : premiers écrans fidèles au web (3.7.0) ; peut remplacer `ccs-bureau` (3.7.1)
- [x] Parité avec le web : toutes les pages, toutes les machines à la fois, terminaux, vue partagée, Jarvis et dictée, coffre, root, notifications, raccourcis (3.8.0)
- [x] Longs chats sur réseau lent (historique, temps réel) ; toutes les machines dépliées d'office pour un administrateur (3.8.1)
- [x] Déplacement des onglets, boutons des réponses et fichiers cités ; essai des gestes à la souris (3.9.1)
- [x] Copies et sessions sur deux connexions SSH : plus de « connexion coupée » pendant un envoi (3.9.2)
- [ ] Essai réel sur mawena-lp-perso-1 : micro et son, notifications, capture d'écran, pilotage
- [ ] Écarts restants : bureaux à distance dans la fenêtre, icône de barre, mode hors ligne, PDF dans la fenêtre

## Phase 143 : les administrateurs voient tout, sur toutes les plateformes (3.9.0)
- [x] Android et iPhone : toutes les machines à la fois dans Sessions et « Voir en tant que » (3.9.0)

## Phase 144 : mode direct, sans Claude Code (3.10.0)
- [x] Moteur `direct_engine.py` : Ollama en direct, historique tenu par CCS, reprise, images, interruption
- [x] Fournisseur « IA locale directe » sur tous les appareils ; nom du moteur affiché
- [x] Publié et installé sur les machines
