# C'est quoi CCS ?

**CCS** (« Claude Code partout ») sert à piloter **Claude Code** depuis n'importe quel appareil :
tes sessions, tes comptes Claude, tes projets et tes machines au même endroit. Tu lances un
travail sur ton PC ou sur un serveur, tu le suis et tu réponds à ses questions depuis ton téléphone.

À quoi ça sert, concrètement :

- voir l'état de tes comptes Claude (consommation, prévision) et **basculer** de l'un à l'autre ;
- discuter avec Claude dans un chat graphique, valider ses autorisations, lui envoyer des images ;
- parcourir les fichiers et le Git d'un projet, lancer des tâches de nuit ;
- retrouver les mêmes sessions d'un écran à l'autre.

## Les cinq façons de l'utiliser

1. **Ubuntu** : application de bureau et commande `ccs` (dépôt APT apt.mawena.cloud).
2. **Windows** : fenêtre Electron qui affiche la version web de ton serveur.
3. **iPhone** : application native, installée avec SideStore.
4. **Android** : application native (APK joint à chaque release).
5. **Web** : `https://ccs.mawena.cloud`, installable comme une appli. C'est la référence
   des écrans : voir [web.md](web.md).

## Schéma d'ensemble

```
   Serveur CCS (Ubuntu, paquet ccs-serveur)
   ┌────────────────────────────────────────────┐
   │ ccs-auth (connexion)  ccs-web (site, API)  │
   │ ccs-bridge (pont vers Claude Code, comptes)│
   └───────▲──────────▲──────────▲──────────▲───┘
           │ HTTPS    │          │          │
        Navigateur  Windows    iPhone     Android
        (web/PWA)   (Electron) (SwiftUI)  (Compose)
```

Le serveur garde les comptes, les sessions et l'historique. Les clients ne font qu'afficher
et envoyer des ordres : c'est pour ça qu'on retrouve la même chose partout.

## Les notions à connaître

- **Compte** : un profil Claude (abonnement ou clé d'API). CCS en gère plusieurs.
- **Session** : une conversation avec Claude Code dans un dossier de projet. Elle continue
  même quand tu fermes l'écran.
- **Machine** : un ordinateur que CCS peut piloter (le serveur, un PC). Un bouton en haut
  du site permet de choisir la machine pilotée.
- **Réseau maillé** : les appareils sont reliés par un réseau privé (Headscale/Tailscale,
  adresses en 100.64.x.x). Onglet **Réseau** de la version web.
- **Bascule automatique** : quand un compte approche de sa limite, CCS peut passer seul
  au meilleur autre compte (ou te le proposer). On peut la mettre en pause.

## Quel client choisir ?

| Ton besoin | Client conseillé |
|---|---|
| Travailler au quotidien sur un PC Ubuntu | Ubuntu (bureau + `ccs`) |
| Suivre CCS dans une fenêtre sur Windows | Windows |
| Répondre vite depuis un iPhone | iPhone (ou Web installé) |
| Notifications avec boutons Autoriser / Refuser | Android |
| Utiliser CCS sans rien installer, sur n'importe quel appareil | Web |
| Terminal par SSH sur le serveur | `ccs tui` |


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
Cinq sous-onglets, le dernier choisi est retenu :
1. **Réseau** : carte des appareils reliés, fiche par appareil (adresse, trafic, ping),
   « Ajouter un appareil ».
2. **Santé** : bilan du parc (`ccs sante`) : disque, RAM, réseau maillé, machines de calcul,
   Modal, gh. Statuts « Bon », « À regarder », « Problème » ; lecture seule, la commande
   qui corrige est montrée sans être lancée.
3. **Son** : jouer sur un appareil le son d'un autre.
4. **Clavier** et 5. **Souris** : taper et pointer sur un PC à distance (machine cible à
   choisir ; il faut `ccs-entree` sur ce PC).

### Analyse
Période de 24 heures, 7, 30 ou 90 jours, avec les gros consommateurs. Dépenses par projet et
par jour, bascule **Abonnement** / **API**. La page Quota en dépend.

### Jarvis
Parler à l'assistant vocal Jarvis. Appairage une fois par navigateur (adresse `jarvis://pair?…`
donnée par `jarvis pair`), puis maintiens le bouton pour parler, ou appuie brièvement (fin au silence).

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



## Les écrans en images

Captures de la **version web** (les clients Windows, Android et iPhone affichent les mêmes écrans ; les captures ci-dessous ont été prises sur un serveur de démonstration, avec de faux comptes).

<figure class=""><img src="img/pc-01-connexion.png"><figcaption>Connexion : identifiant et mot de passe.</figcaption></figure>

<figure class=""><img src="img/pc-02-double-authentification.png"><figcaption>Première connexion : QR code et code à 6 chiffres.</figcaption></figure>

<figure class=""><img src="img/pc-03-accueil.png"><figcaption>Accueil : comptes Claude, bilan de santé, tâches de nuit.</figcaption></figure>

<figure class=""><img src="img/pc-04-sessions.png"><figcaption>Sessions : liste des projets et chat.</figcaption></figure>

<figure class=""><img src="img/pc-05-reseau.png"><figcaption>Réseau : les machines pilotables.</figcaption></figure>

<figure class=""><img src="img/pc-06-fichiers.png"><figcaption>Fichiers : parcourir, créer, envoyer.</figcaption></figure>

<figure class=""><img src="img/pc-07-jarvis.png"><figcaption>Jarvis : pilotage à la voix.</figcaption></figure>

<figure class=""><img src="img/pc-08-analyse.png"><figcaption>Analyse : consommation.</figcaption></figure>

<figure class=""><img src="img/pc-09-coffre.png"><figcaption>Coffre : secrets.</figcaption></figure>

<figure class=""><img src="img/pc-10-reglages.png"><figcaption>Réglages.</figcaption></figure>

### Sur téléphone

La navigation passe en barre flottante en bas ; le bouton **Plus** ouvre Jarvis, Analyse, Coffre, Réglages.

<figure class="tel"><img src="img/tel-01-connexion.png"><figcaption>Connexion.</figcaption></figure>

<figure class="tel"><img src="img/tel-03-accueil.png"><figcaption>Accueil.</figcaption></figure>

<figure class="tel"><img src="img/tel-04-sessions.png"><figcaption>Sessions.</figcaption></figure>

<figure class="tel"><img src="img/tel-05-reseau.png"><figcaption>Réseau.</figcaption></figure>

<figure class="tel"><img src="img/tel-06-fichiers.png"><figcaption>Fichiers.</figcaption></figure>

<figure class="tel"><img src="img/tel-07-plus.png"><figcaption>Menu « Plus ».</figcaption></figure>


# CCS sur Ubuntu

Cette section explique comment installer et utiliser CCS sur un poste Ubuntu :
l'application de bureau `ccs-bureau`, la ligne de commande `ccs` et, si besoin,
le serveur `ccs-serveur`.

## 1. Prérequis

- Ubuntu 24.04 (ou Debian/Ubuntu récent avec GTK 4 et libadwaita 1.5 ou plus).
- Un accès administrateur (`sudo`) pour installer les paquets.
- Un ou plusieurs comptes Claude (abonnement Pro, Max...).
- Claude Code, avec la commande `claude` dans le `PATH`.

Claude Code n'est pas à installer à la main dans la plupart des cas. Le paquet
`ccs` tente de l'installer pour l'utilisateur qui lance l'installation, jamais
pour root (script `debian/ccs.postinst`, qui utilise `https://claude.ai/install.sh`).
Pour vérifier :

```sh
claude --version
```

Si la commande est introuvable, installe-le toi-même :

```sh
curl -fsSL https://claude.ai/install.sh | bash
```

Les bibliothèques graphiques sont tirées automatiquement par le paquet.

## 2. Installation pas à pas

### Quel paquet choisir

| Paquet | Contenu | Pour qui |
|---|---|---|
| `ccs` | Commande `ccs`, service en arrière-plan, `ccs tui` | Le minimum, en terminal |
| `ccs-bureau` | Application GTK (chat, fichiers, Git, icône) | Un poste de bureau |
| `ccs-serveur` | Version web et accès à distance | Un serveur (VPS) |
| `ccs-all` | Les trois ensemble | Poste de bureau complet |

Sur un poste de bureau, `ccs-all` suffit. `ccs` recommande déjà `ccs-bureau`.

### Méthode 1 : l'installateur (le plus simple)

1. Ouvre un terminal.
2. Lance la commande suivante. Elle ajoute la clé et le dépôt APT, puis installe `ccs` :

```sh
curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- ccs
```

3. Pour tout installer d'un coup, remplace `ccs` par `ccs-all` à la fin.

### Méthode 2 : le dépôt APT à la main

1. Télécharge la clé de signature et la source du dépôt :

```sh
sudo curl -fsSL -o /usr/share/keyrings/mawena-depot.gpg https://apt.mawena.cloud/mawena-depot.gpg
sudo curl -fsSL -o /etc/apt/sources.list.d/mawena-depot.sources https://apt.mawena.cloud/mawena-depot.sources
```

2. Installe les paquets voulus :

```sh
sudo apt update
sudo apt install mawena-depot ccs-all
```

La clé s'appelle « mawena APT », empreinte
`60A2 0BB2 21C9 1DAD F39D D55B 456B 0129 30FA 901D`.

### Méthode 3 : un fichier .deb (dernier recours)

Télécharge les `.deb` sur la page Releases de GitHub (`mawena/CCS`) et celui de
`mawena-depot`, puis : `sudo apt install ./mawena-depot_*_all.deb ./ccs_*_all.deb`

### Sur un serveur

Sans les paquets graphiques :

```sh
sudo apt install --no-install-recommends ccs-serveur
sudo adduser <utilisateur> ccs
```

Seuls les comptes Ubuntu du groupe `ccs` peuvent se connecter ; `root` jamais.
La mise en ligne (DNS, certificat, première connexion avec code TOTP) est
décrite dans la section « CCS sur un serveur » du README.

## 3. Premier lancement

1. Démarre le service en arrière-plan :

```sh
systemctl --user daemon-reload
systemctl --user enable --now ccs-daemon
```

2. Affiche l'icône de la barre du haut (sans attendre de te reconnecter) :

```sh
claude-accounts tray &
```

3. Optionnel : affiche l'état des comptes en bas de chaque session Claude Code :

```sh
ccs integration on
```

4. Vérifie que tout va bien. Chaque ligne doit être au vert :

```sh
ccs doctor
```

5. Ouvre l'application : cherche « CCS » dans le menu, ou tape `ccs app`.

L'icône reste invisible ? Active l'extension GNOME « Ubuntu AppIndicators » :

```sh
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

Le service et l'icône démarrent ensuite seuls.

## 4. Utilisation

### Ajouter ses comptes Claude

1. Enregistre le compte déjà connecté dans Claude Code :

```sh
ccs save perso
```

2. Ajoute un autre compte. Le navigateur s'ouvre : choisis bien un autre compte.

```sh
ccs add boulot
```

3. Vérifie la liste (● marque le compte actif) :

```sh
ccs
```

Pour changer de compte à la main : `ccs boulot`. Tes comptes sont aussi copiés
sur les autres machines du réseau maillé, par SSH, toutes les 10 minutes
(`ccs sync` pour le faire tout de suite).

### Lancer une session

1. Ouvre l'application, onglet **Sessions**.
2. Choisis un projet à gauche.
3. Clique sur **Nouvelle session...** : choisis le dossier, le compte, le modèle
   et le mode de permissions.
4. Pour reprendre une ancienne conversation, clique dessus dans la liste ou
   tape `ccs resume <id>`.

Une notification te prévient quand une session a terminé ou attend ta réponse.
Tu peux aussi associer un compte à un dossier : `ccs project ~/Work/App boulot`.

### Le chat

- Tes messages sont à droite, les réponses de Claude à gauche, en Markdown.
- Chaque action de Claude (fichier lu ou modifié, commande, recherche) est une
  carte repliable.
- La barre sous la zone de saisie règle le **modèle**, l'**effort**,
  l'**ultracode** et les **droits** (Demander, Modifications acceptées, Plan,
  Tout autoriser).
- Quand Claude demande une permission, une carte propose **Autoriser**,
  **Toujours** ou **Refuser**.

### Fichiers et Git

- À gauche de chaque session, trois pages : **Fichiers**, **Feuille de route**
  et **Git**.
- Clique sur un fichier pour l'ouvrir à côté du chat (coloration, recherche
  avec Ctrl+F, Ctrl+S pour enregistrer, aperçu Markdown).
- « Voir le diff » sur une carte de modification montre ce que Claude a changé.
- La page **Git** montre la branche et les changements, permet d'indexer
  des fichiers ou des lignes, et de faire un commit (Ctrl+Entrée).

### Bascule automatique entre comptes

- `ccs auto on` : CCS bascule sur un autre compte à 98 % de quota, sans
  interrompre les sessions ouvertes.
- `ccs orchestrator on` : en plus, il garde une fenêtre de 5 h ouverte sur
  chaque compte et les décale entre eux. Les réglages (plage horaire, etc.) sont
  dans **Réglages** (menu ☰).
- `ccs pause 1h` met en pause ; `ccs pause off` reprend. `ccs log` : journal des bascules.

### Les commandes `ccs` les plus utiles

| Commande | Effet |
|---|---|
| `ccs` | Liste les comptes (● = actif) |
| `ccs <nom>` | Bascule sur un compte |
| `ccs best` | Bascule sur le meilleur compte du moment |
| `ccs status` | Compte actif, prévision, orchestrateur, service |
| `ccs sessions` | Sessions Claude Code ouvertes |
| `ccs quota [jours]` | Tableau de bord : comptes, alertes, dépenses par projet |
| `ccs advisor` | Conseille la formule qu'il te faut |
| `ccs doctor` | Bilan de santé, avec la commande qui corrige chaque problème |
| `ccs sante` | Santé du parc : disque, RAM, réseau, machines |
| `ccs pause [1h\|4h\|demain\|off]` | Met en pause la bascule automatique |
| `ccs update [--check]` | Installe (ou vérifie) la dernière version |
| `ccs tui` | CCS en plein écran dans le terminal |
| `ccs app` | Ouvre l'application graphique |

Liste complète : README (section « Commandes ») et `man ccs`.

## 5. Mise à jour et désinstallation

### Mettre à jour

- Par apt, comme le reste du système :

```sh
sudo apt update && sudo apt upgrade
```

- En un clic : le bouton **Installer** du bandeau de l'application, ou
  `ccs update` (`ccs update --check` pour seulement vérifier).
- À la main : `sudo apt install ./ccs_*_all.deb`.

Le service se relance seul avec la nouvelle version dans les 5 minutes, et
l'icône dans les 10 secondes. Ferme et rouvre la fenêtre « CCS ». Tes comptes
sont conservés.

### Désinstaller

```sh
systemctl --user disable --now ccs-daemon
sudo apt purge ccs ccs-bureau ccs-serveur ccs-all
rm -rf ~/.claude-accounts      # optionnel : comptes et historique
```

Le dépôt APT appartient au paquet `mawena-depot`. Retire-le seulement si tu
n'utilises plus aucun paquet mawena : `sudo apt purge mawena-depot`.

## 6. Dépannage

Premier réflexe : `ccs doctor`. Il donne la commande à copier pour chaque
problème, mais ne l'exécute jamais à ta place. Les journaux du service :
`journalctl --user -u ccs-daemon -f`.

| Problème | Solution |
|---|---|
| Message « le compte connecté n'est enregistré dans aucun profil » | Lance `ccs save <nom>` avant de basculer. |
| Message « connexion expirée ou révoquée » | `ccs remove <nom>` puis `ccs add <nom>`. |
| Pas de bascule automatique | `ccs status` : service en marche ? orchestrateur activé ? dans la plage horaire ? en pause (`ccs pause off`) ? |
| Icône absente de la barre du haut | Active l'extension « Ubuntu AppIndicators » (voir plus haut), puis `claude-accounts tray &`. |
| Le chat ou la coloration ne marchent pas | `sudo apt install gir1.2-gtksource-5 python3-markdown-it`, puis rouvre l'application. |
| Les sessions s'ouvrent dans un terminal externe | `sudo apt install gir1.2-vte-3.91`, puis rouvre l'application. |
| Pas de ligne d'état dans Claude Code | `ccs integration status`, puis relance la session. |
| « CCS » introuvable dans le menu | Alt+F2 puis `r` (sous X11), ou reconnecte-toi. |



# CCS pour Windows

L'application de bureau de CCS pour Windows est une fenêtre (Electron) qui affiche la **version
web** de votre serveur CCS. Vous y trouvez les mêmes écrans que sur le téléphone ou dans le
navigateur : sessions, chat, fichiers, Git, réseau, analyse. Elle ajoute ce qu'apporte un vrai
programme de bureau : une icône près de l'horloge, des notifications Windows, la mémorisation de
la fenêtre.

Pour savoir quoi faire dans chaque écran, voir la section Web du manuel : [web.md](web.md).

## 1. Prérequis

- Windows 10 ou Windows 11 (64 bits).
- Un **serveur CCS** déjà installé et joignable (paquet `ccs-serveur` sur Ubuntu). L'application
  ne contient pas le serveur : sans lui, elle n'affiche rien d'utile.
- L'adresse de ce serveur. Celle par défaut proposée est `https://ccs.mawena.cloud`.
- Un compte GitHub qui a accès au dépôt `mawena/CCS` (le dépôt est privé : il faut se connecter à
  GitHub pour télécharger).
- Les identifiants de connexion à CCS (les mêmes que pour la version web).

## 2. Télécharger et installer

1. Ouvrez https://github.com/mawena/CCS/releases/latest et connectez-vous à GitHub si besoin.
2. Dans la liste « Assets », choisissez un des deux fichiers (`<version>` est le numéro de la
   release) :
   - `CCS-<version>-windows-x64.exe` : **installateur** (NSIS). À préférer pour un usage normal.
   - `CCS-<version>-windows-x64-portable.exe` : **version portable**, sans installation (par
     exemple pour une clé USB ou un poste où vous ne pouvez pas installer).
3. Double-cliquez sur le fichier téléchargé.
4. L'application n'est **pas signée** : Windows SmartScreen peut afficher « Windows a protégé
   votre ordinateur ». Cliquez sur **Informations complémentaires**, puis sur **Exécuter quand
   même**.
5. Avec l'installateur, suivez les étapes proposées. Les options exactes de l'assistant sont à
   vérifier lors de la première installation.
6. Avec la version portable, il n'y a rien à installer : l'application démarre directement.

## 3. Premier lancement

1. Lancez CCS. Une page « Bienvenue dans CCS » demande l'**adresse de votre serveur CCS**.
2. Tapez l'adresse, par exemple `ccs.mawena.cloud`. Le début `https://` est ajouté tout seul.
   Pour une adresse locale (`localhost`, `127.…`, `10.…`, `192.168.…`, `100.64.…`), c'est
   `http://` qui est ajouté.
3. Cliquez sur **Se connecter** (ou touche Entrée). Si l'adresse n'est pas valable, un message
   rouge l'indique : corrigez-la.
4. La page de connexion de CCS s'affiche. Entrez vos identifiants, comme sur la version web.
5. L'application garde la session : aux lancements suivants, vous arrivez directement dans CCS.

L'adresse du serveur est mémorisée. La page de bienvenue ne revient que si vous changez de
serveur (voir plus bas).

## 4. Utilisation

### Les écrans

Ce sont ceux de la version web. Pour le détail (créer une session, discuter avec Claude,
fichiers, Git, réseau, analyse), lisez [web.md](web.md).

L'application est sombre ou claire selon le réglage de Windows. Les liens qui mènent hors de
votre serveur s'ouvrent dans votre navigateur habituel, pas dans la fenêtre CCS.

### L'icône près de l'horloge

CCS place une icône dans la **zone de notification** (à côté de l'horloge ; elle peut se cacher
sous la flèche « ^ »).

- Un clic gauche sur l'icône rouvre la fenêtre.
- Un clic droit ouvre le menu :
  - **Ouvrir CCS** ;
  - **Actualiser** : recharge la page ;
  - **Changer de serveur…** ;
  - **Réduire dans la zone de notification à la fermeture** (case à cocher) ;
  - **Quitter**.

### Fermer ou quitter

- **Fermer la fenêtre** (la croix) ne ferme pas CCS : l'application reste active près de l'horloge,
  pour continuer à vous prévenir. C'est le réglage par défaut.
- **Quitter vraiment** : clic droit sur l'icône puis **Quitter**, ou menu CCS > Quitter, ou
  Ctrl+Q.
- Pour que la croix quitte vraiment, **décochez** « Réduire dans la zone de notification à la
  fermeture » dans le menu de l'icône.

### Une seule fenêtre

Relancer CCS (raccourci, menu Démarrer) ne crée pas une deuxième application : la fenêtre
existante revient au premier plan, même si elle était cachée près de l'horloge.

### Notifications Windows

L'application peut envoyer des notifications Windows : fin d'une réponse, autorisation à valider,
quota. Elle est autorisée à le faire pour votre serveur uniquement. Si Windows demande ou si la
page web propose d'activer les notifications, acceptez.

### Menu et raccourcis

La barre de menus est masquée. Appuyez sur **Alt** pour la faire apparaître.

| Menu | Entrée | Raccourci |
|---|---|---|
| CCS | Actualiser | Ctrl+R |
| CCS | Changer de serveur… | aucun |
| CCS | Quitter | Ctrl+Q |
| Édition | Couper, copier, coller, etc. | les raccourcis Windows habituels |
| Affichage | Zoom normal, Zoom avant, Zoom arrière | Ctrl+0, Ctrl++, Ctrl+- (valeurs standard d'Electron, à vérifier) |
| Affichage | Plein écran | F11 (à vérifier) |

La taille et la position de la fenêtre sont mémorisées. Si l'écran où elle se trouvait est
débranché, elle revient sur un écran disponible.

## 5. Changer de serveur

1. Ouvrez le menu : clic droit sur l'icône près de l'horloge > **Changer de serveur…**, ou
   (touche Alt) menu **CCS** > **Changer de serveur…**.
2. La page du serveur s'affiche, avec l'adresse actuelle.
3. Tapez la nouvelle adresse, puis **Se connecter**.
4. Connectez-vous avec les identifiants de ce serveur.

Cette même page apparaît toute seule quand le serveur est injoignable ; le bouton **Réessayer**
retente la connexion avec la même adresse.

## 6. Mise à jour et désinstallation

### Mettre à jour

Il n'y a **aucune mise à jour automatique**. Pour passer à une version plus récente :

1. Quittez CCS (clic droit sur l'icône > **Quitter**).
2. Retéléchargez le fichier de la [dernière release](https://github.com/mawena/CCS/releases/latest).
3. Lancez-le comme à l'installation (installateur, ou nouvelle version portable à la place de
   l'ancienne).

Vos réglages sont conservés (ils sont séparés du programme).

### Où sont les réglages

Un seul fichier, dans le dossier de données de l'application : `%APPDATA%\CCS\reglages.json`
(par exemple `C:\Users\<vous>\AppData\Roaming\CCS`). Il contient l'adresse du serveur, la
position et la taille de la fenêtre, et le choix « réduire à la fermeture ». Le dossier contient
aussi les données de session propres à Electron (connexion gardée).

Pour repartir de zéro, quittez CCS puis supprimez ce dossier.

### Désinstaller

1. Quittez CCS.
2. Version installée : Paramètres Windows > Applications > CCS > Désinstaller. Version
   portable : supprimez simplement le fichier `.exe`.
3. Si vous voulez tout effacer, supprimez aussi `%APPDATA%\CCS`. Le comportement exact du
   désinstalleur vis-à-vis de ce dossier est à vérifier.

## 7. Dépannage

### Le serveur est injoignable

La page « Serveur injoignable » apparaît, avec la raison.
1. Vérifiez votre connexion Internet.
2. Ouvrez l'adresse du serveur dans un navigateur : si elle ne répond pas non plus, le problème
   vient du serveur (voir la section Ubuntu / serveur du manuel).
3. Cliquez sur **Réessayer**. Si l'adresse est fausse, corrigez-la puis **Se connecter**.

### SmartScreen bloque le lancement

L'application n'est pas signée, c'est normal. Cliquez sur **Informations complémentaires** puis
**Exécuter quand même**. Si le bouton n'apparaît pas, clic droit sur le fichier > Propriétés >
cochez **Débloquer** > OK, puis relancez.

### Les notifications n'apparaissent pas

1. Windows : Paramètres > Système > Notifications : activez-les, et vérifiez que CCS n'est pas
   désactivé dans la liste. Vérifiez aussi que le mode « Ne pas déranger » / Assistant de
   concentration est éteint.
2. Dans CCS, vérifiez que les notifications sont activées dans les réglages de la version web
   (voir [web.md](web.md)).
3. Laissez CCS tourner : si vous l'avez quitté vraiment, il ne peut plus prévenir.

### La fenêtre est hors de l'écran

Normalement la fenêtre est ramenée sur un écran visible. Si ce n'est pas le cas :
1. Clic droit sur l'icône près de l'horloge > **Ouvrir CCS**.
2. Sinon, quittez CCS, supprimez `%APPDATA%\CCS\reglages.json` (la position sera oubliée, mais
   aussi l'adresse du serveur : vous la ressaisirez), puis relancez.

### L'application ne s'ouvre pas

1. Regardez près de l'horloge (sous la flèche « ^ ») : CCS tourne peut-être déjà, caché. Clic
   gauche sur son icône.
2. Si rien n'apparaît, ouvrez le Gestionnaire des tâches (Ctrl+Maj+Échap), terminez les
   processus « CCS », puis relancez.
3. Si cela persiste, téléchargez à nouveau la dernière release ; vérifiez que Windows est en
   64 bits.
4. En dernier recours, supprimez `%APPDATA%\CCS` et relancez. Si le problème reste, journaux et
   démarche : à vérifier.


# CCS sur Android

L'application Android de CCS (Kotlin et Jetpack Compose, identifiant `com.mawena.ccs`) met dans
ton téléphone tes sessions Claude Code, tes comptes, tes fichiers, Git, un terminal et la voix.
Elle parle directement au serveur CCS (par défaut https://ccs.mawena.cloud).

## 1. Prérequis

- Un téléphone Android. La version minimale n'est pas indiquée dans le README : à vérifier. Les
  notifications demandent Android 13 ou plus pour la permission dédiée.
- Un serveur CCS joignable depuis le téléphone (par défaut https://ccs.mawena.cloud).
- Un compte du serveur : identifiant et mot de passe Ubuntu, plus une appli d'authentification
  (code TOTP). Si ton serveur utilise Portier, c'est la page de Portier qui s'ouvre à la place.
- Pour joindre un PC par le réseau maillé (VPN), voir la section Web ou la section Ubuntu du manuel.
- Facultatif : l'appli de reconnaissance vocale du téléphone (dictée), l'appareil photo (QR code
  de Jarvis).

## 2. Installer l'APK

L'APK s'appelle `ccs-<version>.apk` (le README racine) ; le dépôt GitHub est privé. Le README dit
qu'il est joint à chaque release GitHub, mais le CHANGELOG de la 2.13.0 ne le mentionne pas : si
la release 2.13.0 porte un APK, à vérifier sur la page des releases.

1. Sur le téléphone, ouvre https://github.com/mawena/CCS/releases/latest (connecte-toi à GitHub,
   le dépôt est privé).
2. Télécharge le fichier `.apk` de la release, et le fichier de sommes `SHA256SUMS` s'il y en a
   un (le README ne dit pas s'il est joint à la release : à vérifier).
3. Vérifie la somme (facultatif mais conseillé). Sur un PC ou dans un terminal, dans le dossier
   des fichiers téléchargés :

   ```sh
   sha256sum ccs-<version>.apk
   ```

   Compare le résultat avec la ligne du fichier `SHA256SUMS`. Elles doivent être identiques.
4. Ouvre le fichier APK depuis les Téléchargements. Android demande d'autoriser l'installation
   d'applis depuis cette source (le navigateur ou le gestionnaire de fichiers utilisé) : accepte
   dans « Paramètres > Sources inconnues » ou le réglage équivalent de ton téléphone.
5. Touche **Installer**, puis **Ouvrir**.

Mise à jour : télécharge le nouvel APK et installe-le par-dessus. L'identifiant est le même
(`com.mawena.ccs`) et ta connexion est gardée. Cela marche seulement si l'APK est signé avec la
même clé que celui déjà installé. Il est signé avec la clé de débogage de la machine qui le
construit (`lp-work`). Si Android refuse la mise à jour, voir le dépannage.

Cette appli remplace l'ancienne coquille Flutter (vue web) et s'installe par-dessus.

## 3. Se connecter au serveur

1. Ouvre CCS. L'écran de connexion propose le serveur par défaut. Pour un autre serveur, touche
   **Changer** et saisis l'adresse.
2. Saisis ton identifiant et ton mot de passe Ubuntu, puis le code TOTP.
3. Première connexion : un secret TOTP s'affiche. Copie-le ou ouvre-le dans ton appli
   d'authentification, puis saisis le premier code qu'elle donne.
4. Avec Portier (si le serveur l'indique) : la page de Portier s'ouvre dans l'appli. Connecte-toi
   dessus ; au retour, l'appli demande un jeton d'appareil à son nom (le modèle du téléphone).

Le serveur donne un **jeton d'appareil**, gardé chiffré dans le téléphone (clé du Keystore
d'Android, pas de sauvegarde). Tu peux le révoquer depuis la version web, ou dans
Plus > Réglages > Appareils.

Si le jeton est révoqué ou la session finie, l'appli revient à l'écran de connexion. Sinon elle
se reconnecte seule, tout de suite quand le réseau revient.

## 4. Utiliser l'application

Cinq onglets en bas : Accueil, Sessions, Fichiers, Git, Plus.

### Accueil
- Le compte actif, le meilleur compte, et les cartes des comptes avec leurs jauges.
- **Basculer sur ce compte** (avec confirmation), Actualiser, pause de la bascule automatique.
- **Analyse** : coûts sur 24 h, 7, 30 ou 90 jours, par projet, modèle, compte, heure.
- **Tâches de nuit** : filtres À venir, Finies, Échouées, Annulées ; Nouvelle tâche (dossier,
  message, quand, droits, modèle) ; Reprendre, Annuler, Supprimer.

### Sessions
- « En cours » : les chats ouverts, avec leur état en direct.
- Les projets, puis les conversations récentes (coût, recherche).
- Menu d'une conversation : Reprendre, Aperçu, Renommer, Supprimer (avec « Annuler »). Corbeille
  et restauration.
- **Nouvelle session** : choisis le dossier (récents, projets, dépôts git), le modèle et les
  droits. Le compte conseillé pour le dossier est proposé.

### Le chat
1. Touche une conversation pour la reprendre. Le fil est en direct ; « Messages plus anciens »
   charge la suite.
2. Écris dans la zone de saisie (le brouillon est gardé). Une commande `/` part seule, avec
   complétion ; `!` lance une commande dans le dossier du projet.
3. Claude demande une autorisation : **Autoriser**, **Toujours** ou **Refuser** (avec un motif).
   Il peut aussi poser une question.
4. **Arrêter** coupe le travail en cours.
5. Appui long sur un message : Répondre, Citer un passage, Copier, Étiqueter.
6. Menu ⋮ : Changements de la session (diff des fichiers, « Annuler ce fichier », « Revenir
   ici »), feuille de route, terminal, Git, Fichiers, options (modèle, effort, droits).
7. Images : joins-les avec le sélecteur d'Android. Messages enregistrés : icône marque-page.

### Fichiers
- Une puce par appareil : « Serveur CCS », puis tes PC du réseau maillé (grisé avec la raison
  s'il est hors ligne).
- Parcours, recherche par nom, nouveau fichier ou dossier, envoi (200 Mo au plus), téléchargement
  dans Téléchargements, partage, renommer, supprimer, copier, couper, coller.
- Un fichier s'ouvre en code coloré, en Markdown rendu ou en image ; on peut le modifier et
  l'enregistrer.

### Git
Branche et suivi, Fetch, Pull, Push (confirmés), fichiers modifiés avec diff, indexer, commit,
historique, branches et tags. Accessible depuis l'onglet Git, l'écran Projet ou le chat.

### Plus
Réseau (fiches des appareils, **Piloter** une autre machine, travaux, lancer une commande),
Terminaux, Parler à Jarvis, Réglages, Coffre-fort (d'après le CHANGELOG).

### Voix
- Micro dans la saisie du chat : dictée par la reconnaissance vocale du téléphone ; le texte
  s'ajoute sans partir.
- Appui long sur une réponse de Claude > **Lire à voix haute** ; « Arrêter » sous la réponse.
- Lecture automatique des réponses : Réglages > Vocal (désactivée par défaut).

### Parler à Jarvis
Plus > Parler à Jarvis. Premier usage : appairage en scannant le QR code de `jarvis pair`
(lien `jarvis://pair?…`), ou en collant l'adresse, ou en saisissant code et empreinte. Puis
maintiens le bouton pour parler (fin au relâché), ou touche une fois (fin au silence). La
permission du micro est demandée au premier appui.

### Notifications
- Fin de tour, autorisation demandée, question de Claude. **Autoriser** et **Refuser** se font
  depuis la notification. Un rappel unique arrive si la réponse tarde.
- Pour les recevoir, l'appli garde une connexion en arrière-plan : une notification discrète
  « CCS connecté » reste affichée (tu peux la masquer dans les réglages du canal).
- Android 13 et plus : accepte la permission des notifications quand elle est demandée.

### Partage vers CCS
Dans une autre appli, touche Partager (texte, images, fichiers) puis choisis **CCS**. Choisis un
chat en cours ou « Nouveau chat… ». Le texte va dans la saisie, les images (5 au plus) en pièces
jointes, les autres fichiers sont envoyés dans le dossier du projet. Rien n'est envoyé à Claude
avant que tu valides.

### Raccourcis
Appui long sur l'icône CCS : « Nouveau chat » et « Sessions ». Le README cite aussi « Jarvis »
(lien `ccs://jarvis`). Le lien `ccs://root` existe aussi (validation des commandes root).

## 5. Réglages utiles

Plus > Réglages :

- **Thème** : automatique, clair ou sombre (propre au téléphone).
- **Serveur** : changer d'adresse (l'appli se reconnecte) ; **Déconnexion**.
- **Notifications** : actives par défaut ; à garder en tête si tu utilises aussi ntfy (un seul
  des deux suffit).
- **Vocal** : lecture des réponses à voix haute ; voix ElevenLabs facultative (CHANGELOG).
- **Téléphone (ntfy)** : canaux et essai.
- **Appareils** : liste des jetons, révocation.
- **Liens de partage** : liste des conversations partagées, révocation.
- Réglages du serveur : mêmes groupes que la version web, chacun enregistré seul.

## 6. Dépannage

1. **« Application non installée » ou mise à jour refusée.** La signature de l'APK ne correspond
   pas à celle de l'appli installée. Désinstalle CCS puis installe l'APK (tu devras te
   reconnecter), ou demande un APK signé avec la même clé.
2. **L'installation est bloquée.** Autorise les sources inconnues pour le navigateur ou le
   gestionnaire de fichiers qui ouvre l'APK, puis recommence.
3. **Retour à l'écran de connexion.** Le jeton a été révoqué (Réglages > Appareils sur le web)
   ou la session a fini. Reconnecte-toi. Vérifie aussi l'adresse du serveur (bouton **Changer**).
4. **Pas de notifications.** Vérifie la permission des notifications (Android 13+), que
   Réglages > Notifications est actif, et que le système n'arrête pas l'appli en arrière-plan
   (économie de batterie : à vérifier selon le téléphone). Si ntfy est aussi actif, les
   réglages le signalent.
5. **Un PC est grisé ou « injoignable » dans Fichiers ou Réseau.** Le PC est hors ligne ou le
   réseau maillé n'est pas connecté. Rouvre Tailscale sur le téléphone, vérifie que le PC est
   allumé, puis touche **Réessayer**. Voir la section Web ou Ubuntu pour le réseau maillé.
6. **Le micro ou la dictée ne marche pas.** La dictée utilise la reconnaissance vocale du
   téléphone : le bouton est caché si le téléphone n'en a pas. Pour Jarvis, accepte la permission
   du micro.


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
