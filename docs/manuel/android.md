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
même clé que celui déjà installé. Il est signé avec la clé de débogage d'origine de l'application.
Si Android refuse la mise à jour, voir le dépannage.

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
Plus > Parler à Jarvis : touche le bouton rond et parle. « Écouter Hey Jarvis » le garde à
l'écoute même écran éteint (une notification le montre ; « Ne plus écouter » l'arrête). Après un
redémarrage du téléphone, ouvre CCS une fois. Pour arrêter une session, touche « Confirmer ».

**Lire mes messages** (même écran) : Jarvis lit WhatsApp, Telegram et Gmail dans leurs notifications. Active
l'interrupteur, puis accorde à CCS l'accès aux notifications dans l'écran Android qui s'ouvre. Dis ensuite « trie mes
messages » ou « qu'est-ce que Awa m'a écrit ? ». Il ne répond à personne. Les codes de connexion sont masqués sur le
téléphone ; éteindre l'interrupteur efface ce que le serveur a reçu.

Pour couper la parole à Jarvis, parle un peu plus fort que lui, ou touche le bouton.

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
