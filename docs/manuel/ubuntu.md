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

