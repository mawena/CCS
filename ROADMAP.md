# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 96, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 97 : manuel (terminée, non versionnée)
- [x] `docs/manuel/` : version simple (2 pages) et version complète avec captures (34 pages), PDF joints à la release 2.13.0

## Phase 98 : application Windows native (2.14.0, correctifs 2.14.1)
- [x] Pile choisie : .NET 8 + WPF (`windows-native/`) ; client du pont WebSocket `/api/ws?protocol=1`, comme l'application Android
- [x] Écrans Accueil, Sessions (chat), Réseau, Fichiers ; charte Graphite (écrits, non compilés ni essayés)
- [ ] Notifications Windows ; aperçu des fichiers ; rendu markdown du chat
- [x] Workflow `windows-natif.yml` (`windows-latest`, `.exe` joint à la release) ; [ ] première compilation réelle à valider

## Phase 99 : machines partagées (2.15.0)
- [x] Machine ajoutée = privée à son propriétaire ; le super-administrateur l'ouvre à un compte (Réglages > Machines partagées), accès par les identifiants du propriétaire, retirable ; le partage tombe si le propriétaire n'est plus super-administrateur

## Phase 100 : connexions universelles (2.16.0)
- [x] Machine déconnectée de Claude reconnectée toute seule (même compte, sinon celui de la machine la plus fraîche) ; clés des fournisseurs et connexion Codex synchronisées ; 3 min + 20 s après un changement ; bouton « Synchroniser les machines »

## Phase 101 : moteur Codex (ChatGPT Team) (en cours)
- [x] Connexion Codex (`~/.codex/auth.json`) partagée entre les machines (2.16.0)
- [ ] Connexion au compte Team « MawenaLand » (code d'appareil à autoriser dans l'espace de travail, ou `codex login` dans un navigateur)
- [x] Codex comme moteur de chat : fournisseur « codex » (`codex_engine.py`, `codex exec --json`), dans tous les clients
- [ ] Historique d'un fil Codex relu depuis `~/.codex/sessions` (après redémarrage du pont) ; fils Codex dans la liste des sessions

## Phase 102 : panneau « Travaux » (2.18.0)
- [x] Arbre conversation → sous-agents → sous-agents, avec état, durée, étapes et coût, en direct, sur tous les clients

## Phase 103 : secours automatique Claude → Codex (2.18.0)
- [x] Codex premier maillon de la chaîne de secours : nouveau fil Codex avec le contexte, retour sur Claude avec le résumé

## Phase 104 : tableau des connexions (2.19.0)
- [x] Machines × fournisseurs (Claude, clés, Codex) : connecté, expiré, absent ; alerte avant expiration (web, applis)

## Phase 105 : coûts OpenAI et Codex (2.19.0)
- [x] Usage Codex (jetons, limites de l'abonnement) et dépenses de l'API OpenAI (clé admin saisie par Charles) ; budget mensuel avec alerte

## Phase 106 : application Windows native, suite (2.20.0)
- [x] Compilation validée par la CI ; notifications toast ; rendu markdown du chat

## Phase 107 : horodatage des messages du chat (2.21.0)
- [x] Heure sous chaque bulle (« 14:05 », « hier 14:05 », « 12 déc. 14:05 ») sur toutes les versions : web, bureau GTK, Windows natif, Android, iOS

## Phase 108 : Codex, modèles du compte (2.21.1)
- [x] Modèles et défaut lus dans le cache de la CLI Codex ; libellés « Codex » dans les chats Codex

## Phase 109 : accueil réorganisé (2.22.0)
- [x] Tuiles de synthèse en haut, bloc OpenAI et Codex dédié, clés du relais compactes, entretien côte à côte

## Phase 110 : recherche globale
- [ ] Une seule recherche (web, bureau, applis) dans les sessions, les fichiers des projets et les résultats des tâches, sur toutes les machines du réseau maillé
- [ ] Résultats groupés par type et par machine, ouverture directe (session, fichier, tâche)

## Phase 111 : journal commun des actions
- [ ] Un journal unique (sans aucun secret) : bascules de comptes, synchronisations, commandes root, accès au coffre, tâches déléguées, avec leur résultat
- [ ] Page « Journal » filtrable (type, machine, date) sur tous les clients ; `ccs journal` en ligne de commande

## Phase 112 : première configuration guidée
- [ ] Assistant au premier lancement : dépendances vérifiées (avec la commande qui corrige), compte Claude ou Codex connecté, machine ajoutée au réseau maillé, première session
- [ ] Relançable depuis les Réglages ; reprend où il s'était arrêté

## Phase 113 : outillage de release
- [x] `make version V=x.y.z` : un seul geste pour tous les numéros (Python, Debian, Android, iOS, Windows) et l'entrée du CHANGELOG
- [x] Cache hors ligne nommé d'après l'empreinte des fichiers web, calculée par le serveur (plus de `ccs-vNN` à la main)

## Phase 114 : accueil plus rapide et plus parlant
- [x] ~~Une seule requête `home.summary`~~ : abandonné, chaque appel de l'accueil répond déjà en moins de 40 ms ; seul le bilan de santé est lent, et il se lance au clic
- [x] Courbe des 7 derniers jours dans les tuiles (usage Claude, jetons Codex, dépenses OpenAI)

## Phase 115 : release en un clic et page « Projets »
- [x] Release d'un projet de bout en bout : version, tests, paquets, git flow, release GitHub, dépôt APT, déploiement programmé
- [x] Page « Projets » : version, changements non commités, phase en cours, déployé ou non

## Phase 116 : ménage de la mémoire
- [x] Repérer ce qu'une session a laissé tourner (serveurs de dev, démons Gradle et Kotlin, navigateurs de test, émulateurs) et l'arrêter proprement, avec réglage et journal

## Phase 117 : santé du VPS et sauvegarde dans « Entretien »
- [x] État de Vigie (disque, certificats, conteneurs, sauvegardes) sur l'accueil
- [x] Sauvegarde de CCS (comptes et réglages, chiffrés) et restauration depuis l'accueil

## Phase 118 : coûts complets et alertes SMS
- [x] Tous les coûts du mois au même endroit : abonnements Claude et ChatGPT, Modal (3 comptes et limites), Codemagic, API
- [x] Alertes urgentes par SMS via Relais quand le téléphone n'a plus Internet

## Phase 119 : moteur local (Atelier)
- [x] Modèle local d'Atelier en secours de Claude et Codex, et pour les petites tâches (message de commit, résumé)


## Phase 120 : conversation vocale façon ChatGPT (en cours)
- [x] Web : écran plein cadre, envoi au silence, lecture de la réponse, réécoute, coupure de parole, micro coupé (2.24.0)
- [x] iPhone : même boucle avec la reconnaissance et la voix d'iOS (`Dictee.swift`, `Lecteur.swift`), écran dédié (à vérifier sur l'appareil)
- [x] Android : même boucle (`Lecteur.kt`, reconnaissance du téléphone) (APK compilé sur Kaggle ; à essayer sur le Pixel)
- [x] Voix neuronale gratuite du pont (edge-tts), lecture phrase par phrase sur le web et l'iPhone
- [ ] Lire les phrases dès qu'elles arrivent, sans attendre la fin du tour
- [ ] Bureau : conversation avec Whisper local

## Phase 121 : coffre central, une seule demande de mot de passe (en cours)
- [x] Mode permanent du coffre : clé d'appareil (`~/.config/ccs/coffre.key`) qui ouvre le coffre seul au démarrage, sans expiration ; `coffre.permanent {actif}` ; bouton dans la version web
- [x] Un mot de passe root donné par un appareil (vérifié par sudo) est rangé dans le coffre (`root@<machine>`), local ou dans le coffre distant (`coffre.distant`, ex. lp-work → VPS) ; il n'est plus jamais redemandé
- [x] Migration : le mot de passe déjà gardé dans `root.vault` est copié dans le coffre au démarrage
- [ ] Applis iOS et Android : afficher « Ouvert en permanence » (`permanent`, `restant` nul) et le bouton du mode permanent
- [ ] Secret quelconque (site web, jeton) : si l'entrée manque, demander la valeur aux appareils puis la ranger (`coffre.ask` de type valeur)
- [ ] Après déploiement : activer le mode permanent sur le VPS, régler `coffre.distant` sur lp-work et vérifier
