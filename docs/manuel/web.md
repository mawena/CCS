# Version web (PWA)

La version web est servie par le paquet `ccs-serveur` à l'adresse `https://ccs.mawena.cloud`.
Elle marche dans tout navigateur récent, se range sur l'écran d'accueil comme une application
et couvre presque tout ce que fait le bureau. C'est la référence des écrans : les sections
Windows, Android et iPhone renvoient ici.

## 1. Prérequis

Il faut un **serveur CCS** : une machine Ubuntu joignable sur Internet.

1. Installer le paquet (sans les paquets graphiques) :
   ```sh
   sudo apt install --no-install-recommends ccs-serveur
   sudo adduser <utilisateur> ccs
   ```
   Seuls les comptes Ubuntu du groupe `ccs` peuvent se connecter ; `root` jamais.
   Les services `ccs-auth`, `ccs-web` et `ccs-bridge@` démarrent seuls.
2. DNS : un enregistrement `A` (nom `ccs`) vers l'adresse IP du serveur.
3. Site et certificat HTTPS, avec lnmp (nginx) :
   ```sh
   sudo lnmp add --id ccs --domain mawena.cloud --sub ccs --proxy 8420
   sudo lnmp add-ssl ccs
   ```
4. Autre domaine : dans `/etc/ccs/web.json`, régler `origin` (l'adresse du site) puis
   `sudo systemctl restart ccs-web`. `listen` (`127.0.0.1:8420` par défaut) ne doit
   pas être ouvert sur Internet.
5. Vérifier : `ccs doctor` contrôle services, port, `/api/health`, certificat, groupe `ccs`.

Le HTTPS est nécessaire pour installer l'appli et recevoir des notifications.

## 2. Se connecter

1. Ouvre le site. L'écran **CCS** demande « Connecte-toi avec ton compte Ubuntu ».
2. Saisis **Identifiant** et **Mot de passe**.
3. **Première connexion** : un QR code s'affiche. Scanne-le avec une application de codes
   (Aegis, Google Authenticator…), puis saisis le **Code à 6 chiffres**. Si tu ne peux pas
   scanner, saisis la clé affichée à la main.
4. Les fois suivantes : mot de passe, puis code à 6 chiffres.
5. Coche **Retenir cet appareil 30 jours** pour ne plus saisir le code (le mot de passe
   reste demandé).
6. Clique sur **Se connecter**.

Faire la première connexion juste après l'installation : tant qu'aucun code n'est enregistré,
le premier qui se connecte avec le mot de passe l'inscrit.

Si le serveur est derrière Portier, un bouton **Se connecter via Portier** apparaît.
Pour se déconnecter : bouton **Déconnexion** en haut.

Code perdu ou téléphone changé : sur le serveur, `sudo ccs totp reset <utilisateur>`.

## 3. Installer comme une application

La navigation est une barre latérale (repliable en icônes) sur ordinateur, et une barre
flottante en bas sur téléphone (Accueil, Sessions, Fichiers, Réseau, « Plus »).

1. **Chrome ou Edge (Android, ordinateur)** : un bandeau « Installer CCS » propose le bouton
   **Installer**. Sinon, menu du navigateur puis « Installer l'application ».
2. **Safari (iPhone)** : touche **Partager**, puis **Sur l'écran d'accueil**. Le bandeau
   propose « Comment ? » pour rappeler la marche.
3. Le rappel est aussi dans **Réglages → Application**.

**Hors ligne** : la charpente du site est gardée par le navigateur. Les 20 derniers chats
ouverts (200 messages chacun au plus) sont copiés sur l'appareil. Sans réseau, la liste et ces
chats s'affichent sous un bandeau « Hors ligne — copie du … ». Un message écrit hors ligne
reste « En attente d'envoi » et part au retour du réseau. La copie est effacée à la déconnexion.
L'API n'est jamais mise en cache : rien d'autre ne marche sans le serveur.

## 4. Guide des écrans

Écrans de la barre : Accueil, Sessions, Réseau, Fichiers, Jarvis, Analyse, Coffre, Réglages.

### Accueil
- Cartes des **comptes** : rythme, prévision, statut lisible. **Basculer** demande une
  confirmation.
- **Pause** : liste de durées ; l'état dit « Bascule et orchestrateur actifs » ou « En pause ».
- **Bilan de santé** (`ccs doctor`) : chaque problème montre la commande qui corrige, avec
  un bouton **Copier**. Rien n'est lancé à ta place.
- **Tâches de nuit** : nouvelle tâche, journal, reprise dans un chat, annulation, suppression.

### Sessions et chat
1. **Sessions** liste « En cours » (la pastille « attend ta réponse » signale une
   autorisation en attente), les projets et les conversations récentes.
2. **Nouvelle session** : dossier récent ou dépôt du disque, compte, modèle, droits.
3. Un projet ouvre son écran : conversations, fichiers, feuille de route, Git, terminal.
4. Menu « ⋯ » d'une conversation : renommer, supprimer (**Corbeille**, restaurable 30 jours),
   lien de partage en lecture seule.
5. Quand d'autres machines sont connues, la liste devient un arbre par machine ; les onglets
   de plusieurs machines restent ouverts côte à côte. Le bouton **◫** affiche deux onglets
   en vue partagée.

Dans le **chat** :
- **Autorisations** : une carte propose **Autoriser**, **Toujours** ou **Refuser**.
  Au clavier, 1 / 2 / 3 répondent.
- **Questions** de Claude : une carte avec les choix ; tu réponds d'un clic.
- **Images** : colle ou glisse une image, elle part avec le message.
- **Saisie** : Entrée envoie, Maj+Entrée va à la ligne, `@` propose les fichiers du projet,
  `/` les commandes de Claude Code, `!` lance une commande.
- **Arrêter** (ou Échap) interrompt Claude. Un message écrit pendant qu'il travaille attend
  dans la file.
- Barre sous la saisie : modèle, effort, droits (Demander, Modifications acceptées, Plan,
  Tout autoriser). Ces options sont gardées par conversation.
- Aussi : recherche dans le fil, Compacter, messages enregistrés, répondre en citant,
  étiquettes, volet « Changements de la session », lecture à voix haute.
- **Recherche dans toutes les conversations** : depuis la palette ou l'écran Sessions.

### Fichiers
Arbre du projet, images, recherche par nom, ouverture à une ligne, édition simple. La
**feuille de route** propose « Faire une tâche » : dans ce chat, un nouveau chat ou la file de nuit.

### Git
État, diff, indexation par fichier et par bloc, commit (amend), derniers commits, fetch,
pull et push. Le push forcé demande une confirmation.

### Réseau
Sept sous-onglets (Bureaux et Pilotage compris), le dernier choisi est retenu :
1. **Réseau** : carte des appareils reliés, fiche par appareil (adresse, trafic, ping),
   « Ajouter un appareil ».
2. **Santé** : bilan du parc (`ccs sante`) : disque, RAM, réseau maillé, machines de calcul,
   Modal, gh. Statuts « Bon », « À regarder », « Problème » ; lecture seule, la commande
   qui corrige est montrée sans être lancée.
3. **Son** : jouer sur un appareil le son d'un autre.
4. **Clavier** et 5. **Souris** : taper et pointer sur un PC à distance (machine cible à
   choisir ; il faut `ccs-entree` sur ce PC).

**Bureaux** : ouvre le bureau d'une machine dans CCS. Choisir la machine, entrer son compte Linux, puis
« Bureau séparé » (invisible sur place) ou « Écran de la machine » (ce qui y est affiché ; il faut y être déjà
connecté). La poignée à droite donne plein écran, son, fichiers et presse-papiers ; Ctrl+Alt+Q quitte le plein écran.

### Analyse
Période de 24 heures, 7, 30 ou 90 jours, avec les gros consommateurs. Dépenses par projet et
par jour, bascule **Abonnement** / **API**. La page Quota en dépend.

### Jarvis
Ouvre l'assistant vocal, qui a sa propre page. Coche « Écouter Hey Jarvis » pour l'appeler sans
toucher l'écran.

### Coffre et Réglages
- **Coffre** : coffre-fort de secrets (détails : à vérifier dans le README).
- **Réglages** : réglages du bureau, **Téléphone** (ntfy), thème, appareils connectés,
  liens de partage, Application (installation).

## 5. Notifications

1. **Réglages → Téléphone (notifications ntfy)**.
2. Active « Envoyer les notifications ». Un **canal secret** est créé : ne le partage pas.
3. Scanne le **QR code** avec l'appli ntfy, ou utilise « Montrer la commande ».
4. Fais un **essai** pour vérifier.
5. L'option d'autorisation affiche la commande exacte dans la notification (sinon : le type
   et le projet seulement).

Le badge de l'onglet et la pastille « attend ta réponse » signalent aussi les autorisations.

## 6. Raccourcis clavier et palette de commandes

**Palette** : Ctrl K (Cmd K sur Mac) ou « / », ou le bouton « Rechercher… ».
1. Tape quelques lettres (accents et casse ignorés).
2. ↑ ↓ pour choisir, Entrée pour ouvrir, Échap pour fermer.
3. Elle mène à une page, à un chat en cours (ceux qui attendent ta réponse en premier), à
   « Nouvelle session » ou à une recherche dans les conversations.

Autres raccourcis :

| Touches | Effet |
|---|---|
| Entrée / Maj+Entrée | Envoyer / aller à la ligne |
| Maj+Tab | Changer les droits |
| 1 / 2 / 3 | Répondre à une autorisation |
| Échap | Arrêter Claude |
| Ctrl+PageUp / PageDown | Onglet de session précédent / suivant |
| Alt+PageUp / PageDown | Idem, quand le navigateur garde Ctrl |
| Maj + clic droit | Garder le menu du navigateur |

Le bouton **Plein écran** de la barre d'onglets (pas F11) laisse CCS recevoir Ctrl+PageUp/PageDown.
Le clic droit ouvre le menu de CCS. Le sous-onglet Réseau → Clavier sert à taper sur un
autre PC, ce n'est pas un raccourci de l'appli.

## 7. Dépannage

| Symptôme | Que faire |
|---|---|
| Impossible de se connecter | Vérifie que ton compte est dans le groupe `ccs` (`sudo adduser <utilisateur> ccs`). `ccs doctor` sur le serveur. |
| Code à 6 chiffres refusé ou perdu | Vérifie l'heure du téléphone, ou `sudo ccs totp reset <utilisateur>` puis rescanne le QR code. |
| Page blanche ou « reconnexion » | Serveur injoignable : `systemctl status ccs-web`, certificat, nginx. Les chats déjà ouverts restent lisibles hors ligne. |
| Pas de bouton Installer | HTTPS requis ; sur iPhone, utilise Safari et Partager → Sur l'écran d'accueil. |
| Ancienne version affichée | Recharge la page (le site prend d'abord la dernière version) ; sinon retire puis réinstalle l'appli. |
| Pas de notification | Réglages → Téléphone : activée ? essai ? canal bien saisi dans ntfy ? |
| Ctrl+PageUp ne change pas d'onglet | Le navigateur le garde : Alt+PageUp, ou le bouton Plein écran. |
