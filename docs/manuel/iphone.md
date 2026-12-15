# CCS sur iPhone

L'application iPhone est une appli native (Swift et SwiftUI). Elle parle directement au serveur CCS
et offre les mêmes grandes fonctions que l'appli Android : sessions, chat, fichiers, Git, terminal,
vocal, réseau maillé, son partagé, mot de passe root.

Elle n'est pas sur l'App Store : on l'installe soi-même, avec un identifiant Apple gratuit.

## 1. Prérequis

- Un iPhone sous **iOS 17.0 ou plus** (`deploymentTarget` de `ios-app/project.yml`).
- Un **identifiant Apple gratuit**. Le compte développeur payant n'est pas nécessaire.
- Le serveur CCS, par défaut https://ccs.mawena.cloud, et tes identifiants : mot de passe et code
  à usage unique (TOTP), ou Portier.
- Pour la voie SideStore : SideStore installé sur l'iPhone et l'application LocalDevVPN.
- Pour la voie PC : un ordinateur avec Impactor (ou son outil en ligne de commande `plumesign`) et
  un câble USB.

Il n'y a pas de Mac dans la chaîne. L'IPA est construite sur Codemagic, **sans signature**. Elle est
signée au moment de l'installation avec ton identifiant Apple.

## 2. Installer l'application

Le certificat d'un identifiant gratuit ne dure que **7 jours**. Passé ce délai, l'appli ne s'ouvre
plus tant qu'elle n'est pas re-signée. Les deux voies ci-dessous sont concernées.

### Voie A : SideStore (sur le téléphone)

1. Installe SideStore sur l'iPhone (par exemple avec iloader depuis un PC) et connecte LocalDevVPN.
2. Dans SideStore, ouvre **Sources** puis touche **+**.
3. Colle l'adresse de la source CCS :
   `https://raw.githubusercontent.com/mawena/CCS/main/ios-app/sidestore.json`
4. Ouvre la source CCS, choisis la dernière version de **CCS** et touche **Installer**. SideStore
   signe l'appli avec ton identifiant Apple.
5. Autre possibilité sans la source : ouvre dans Safari le lien de `CCS-<version>.ipa` d'une
   release GitHub du dépôt `mawena/CCS`, puis « Ouvrir dans SideStore ». Ou, dans SideStore :
   My Apps, **+**, puis choisis le fichier.
6. Au premier lancement, si iOS le demande, fais confiance au profil du développeur
   (Réglages, Général, VPN et gestion de l'appareil). À vérifier selon ta version d'iOS.

### Voie B : depuis un PC (Impactor ou plumesign)

1. Télécharge `CCS-<version>.ipa` depuis la dernière release GitHub du dépôt `mawena/CCS`.
2. Branche l'iPhone en USB, déverrouillé, et accepte « Faire confiance à cet ordinateur ».
3. Avec Impactor, glisse l'IPA dans la fenêtre et saisis ton identifiant Apple.
4. En ligne de commande, la signature puis l'installation se font en deux temps :
   `plumesign sign -p CCS-<version>.ipa --apple-id -o CCS-signe.ipa`, puis
   `plumesign device -i CCS-signe.ipa`.
   L'appareil est choisi dans une liste, qui demande un vrai terminal.
5. Le Wi-Fi marche aussi, si l'iPhone est sur le même réseau que le PC et que le PC le voit
   (service `netmuxd` sous Linux). Sinon, utilise le câble. L'installation par le réseau maillé
   Tailscale ne marche pas : iOS coupe la session.

### Renouveler tous les 7 jours

1. Avec SideStore : garde LocalDevVPN connecté. SideStore rafraîchit l'appli en arrière-plan avant
   la fin des 7 jours. Tu peux aussi le faire à la main dans My Apps, touche **Rafraîchir** (ou
   « Refresh All »). Le nom exact du bouton est à vérifier.
2. Avec Impactor : refais la même installation avant l'échéance. Les données de l'appli restent
   si tu installes par-dessus la version existante (à vérifier).

## 3. Se connecter au serveur

1. Ouvre CCS. L'adresse par défaut est https://ccs.mawena.cloud.
2. Pour un autre serveur, change l'adresse sur l'écran de connexion.
3. Connecte-toi par **appairage** (mot de passe, puis code TOTP) ou par **Portier**.
4. Le jeton de l'appareil est gardé dans le trousseau de l'iPhone. Tu peux le révoquer dans
   Réglages, Appareils.

## 4. Utiliser l'application

L'appli parle au serveur en direct (WebSocket). Elle a besoin du réseau.

- **Accueil** : tes comptes Claude (jauges d'usage, bascule d'un compte à l'autre), pause, bilan de
  santé, analyse, tâches de nuit, et « Ajouter un compte Claude ».
- **Sessions et projets** : chats en cours, projets, historique, nouvelle session, corbeille.
  Le bouton des Sessions choisit la **machine pilotée** : le serveur ou un PC joignable. Un bandeau
  la rappelle, et « Ce serveur » y revient d'un toucher.
- **Chat** : fil en direct avec markdown, code, outils et diffs. Tu peux accepter ou refuser les
  autorisations, répondre aux questions de Claude, joindre des fichiers, citer un message, chercher
  dans le fil, voir le coût, utiliser `/clear`, la feuille de route et les messages enregistrés.
- **Vocal** : le bouton micro dicte ton message en français (il s'arrête après 2 secondes de
  silence et n'envoie rien). « Lire », dans le menu d'une réponse, la dit à voix haute. Le réglage
  « Lire les réponses à voix haute » est dans Réglages, Voix.
- **Parler à Jarvis** : Plus, puis Parler à Jarvis. L'appairage se fait une fois, avec le QR code de
  la commande `jarvis pair`. Ensuite, maintiens le bouton pour parler, ou touche une fois. Un
  raccourci Siri, Raccourcis ou bouton Action existe aussi.
- **Fichiers** : lecture colorée, édition, envoi, téléchargement. La barre du haut choisit le
  serveur ou un PC (grisé s'il est hors ligne).
- **Git** : dans l'écran d'un projet. État, diff, commit, journal, pull et push.
- **Terminal** : Plus, Terminaux, ou le bouton du projet. Il a une barre de touches (Échap, Tab,
  Ctrl, flèches) et reprend les terminaux ouverts depuis le web.
- **Réseau** : le réseau maillé (appareils, ping, ajout d'un PC ou d'un téléphone) et le calcul
  réparti (travaux `ccs remote`, arrêt, lancement d'une commande).
- **Son** : Plus, Son. L'iPhone peut être une sortie son pour tes machines, ou envoyer le son de
  ses applis. « Rester à l'écoute » garde l'appli active en arrière-plan, mais use un peu plus la
  batterie.
- **Mot de passe root** : quand une machine demande le mot de passe root, une feuille s'ouvre
  avec la commande. Touche « Envoyer », « Refuser » ou « Plus tard ». Le mot de passe n'est pas
  gardé sur le téléphone.

### Widget WidgetCCS

1. Appuie longuement sur l'écran d'accueil, puis touche **+**.
2. Cherche **CCS** et choisis le widget **Avancement**, en petit ou moyen format.
3. Il montre les sessions Claude en cours avec leurs barres **Tâche** et **Global**. Un toucher
   ouvre la session.
4. La fréquence de mise à jour est à vérifier.

### Notifications

- Elles sont **locales** : fin d'un tour, autorisation ou question en attente, rappel d'une attente
  longue.
- Sur une notification d'autorisation, tu peux toucher « Autoriser » ou « Refuser ». Un toucher
  simple ouvre le chat.
- Aucune notification pour le chat déjà affiché.
- Il n'y a pas de notification push (réservée au compte Apple payant). Elles partent tant que
  l'appli est ouverte, ou une trentaine de secondes après son passage en arrière-plan.

### Partager vers un chat

1. Depuis une autre appli, touche Partager puis **Ouvrir dans CCS** (fichiers de tout type).
2. Pour du texte ou un lien, utilise un raccourci qui ouvre
   `ccs://partager?texte=<texte encodé>`.
3. Les fichiers partent dans le dossier du projet, sans rien écraser. Le chat s'ouvre avec le texte
   et les fichiers cités dans la saisie. **Rien n'est envoyé à Claude sans que tu relises.**

## 5. Dépannage

**L'appli est expirée (elle ne s'ouvre plus, ou se ferme aussitôt).**
1. Le certificat de 7 jours est terminé.
2. Ouvre SideStore, connecte LocalDevVPN, puis rafraîchis CCS dans My Apps.
3. Sans SideStore, réinstalle l'IPA par Impactor depuis le PC.

**SideStore ne rafraîchit pas.**
1. Vérifie que LocalDevVPN est connecté.
2. Ouvre SideStore et lance le rafraîchissement à la main.
3. Vérifie que ton identifiant Apple est toujours connecté dans SideStore.
4. Si rien ne marche, réinstalle par Impactor. Les causes précises sont à vérifier.

**Pas de notification.**
1. Vérifie dans Réglages d'iOS, Notifications, CCS, que tout est autorisé.
2. Garde l'appli ouverte, ou ouverte il y a moins d'une minute : il n'y a pas de push.
3. Pour le chat que tu regardes, aucune notification n'est envoyée : c'est normal.

**Le serveur est injoignable.**
1. Ouvre https://ccs.mawena.cloud dans Safari. S'il ne répond pas, le problème vient du serveur
   ou de ta connexion.
2. Vérifie l'adresse saisie dans l'appli, surtout si tu as changé de serveur.
3. Un PC grisé « hors ligne », ou « injoignable » avec Réessayer, est une machine éteinte ou
   hors du réseau maillé. Ce n'est pas le serveur.
4. Si l'appli te déconnecte, ton jeton est peut-être révoqué : reconnecte-toi.

**Faire une mise à jour.**
1. Avec la source SideStore, chaque release ajoute sa version : ouvre la source CCS et touche
   la mise à jour.
2. Avec Impactor, installe la nouvelle IPA par-dessus l'ancienne.
3. La version la plus récente est celle de la dernière release du dépôt `mawena/CCS`. Le fichier
   `sidestore.json` peut avoir du retard (il listait 2.7.0 comme dernière version au moment de
   cette rédaction).
