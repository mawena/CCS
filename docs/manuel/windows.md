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
