# CCS : installer et utiliser (version courte)

**CCS** pilote Claude Code depuis n'importe quel appareil : sessions, comptes Claude, fichiers, machines.
Le serveur est sur https://ccs.mawena.cloud ; chaque appareil s'y connecte avec le **compte Ubuntu**
(identifiant + mot de passe) puis un **code à 6 chiffres** (application de codes : Aegis, Google Authenticator…).

## Se connecter (partout pareil)
1. Ouvre l'application ou le site, saisis **Identifiant** et **Mot de passe**.
2. Première fois : scanne le QR code avec ton application de codes, saisis le code à 6 chiffres.
3. Ensuite : mot de passe, puis code. Coche « Retenir cet appareil 30 jours » pour ne plus saisir le code.

## Web (rien à installer)
- Ouvre https://ccs.mawena.cloud et connecte-toi.
- Installer comme une appli : Chrome/Edge → bouton **Installer** ; Safari iPhone → **Partager → Sur l'écran d'accueil**.

## Ubuntu
```sh
curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- ccs
sudo apt install ccs-all        # bureau + commande ccs
```
Lance **CCS** depuis le menu des applications, ou `ccs` dans un terminal. Mise à jour : `sudo apt update && sudo apt upgrade`.

## Windows
1. Télécharge `CCS-<version>-windows-x64.exe` dans la dernière release GitHub du dépôt `mawena/CCS` (connexion GitHub requise, dépôt privé).
2. Lance-le. Si SmartScreen bloque (application non signée) : **Informations complémentaires → Exécuter quand même**.
3. Au premier lancement, entre l'adresse du serveur (`https://ccs.mawena.cloud`) puis connecte-toi.
   Version sans installation : `…-portable.exe`.

## Android
1. Télécharge `ccs-<version>.apk` dans la dernière release GitHub.
2. Autorise les « sources inconnues » pour ton navigateur, ouvre l'APK, installe.
3. Saisis l'adresse du serveur, connecte-toi, autorise les notifications.

## iPhone
1. Installe **SideStore** (et LocalDevVPN).
2. SideStore → Sources → **+** → `https://raw.githubusercontent.com/mawena/CCS/main/ios-app/sidestore.json`.
3. Choisis **CCS** → Installer. Garde LocalDevVPN connecté pour que SideStore renouvelle l'appli (tous les 7 jours).

## Utiliser CCS
- **Accueil** : état de tes comptes Claude, bilan de santé, tâches de nuit, bascule de compte.
- **Sessions** : **Nouvelle session**, choisis un projet, discute avec Claude, autorise ou refuse ses actions.
- **Réseau** : les machines pilotables. **Fichiers** : parcourir et envoyer des fichiers.
- **Jarvis** (voix), **Analyse** (consommation), **Coffre** (secrets), **Réglages**.
- Palette de commandes : `Ctrl K`.

## En cas de souci
| Problème | Solution |
|---|---|
| Code refusé | Vérifie l'heure du téléphone ; code perdu : `sudo ccs totp reset <utilisateur>` sur le serveur |
| Connexion refusée | Ton compte doit être dans le groupe `ccs` : `sudo adduser <utilisateur> ccs` |
| Site injoignable | Sur le serveur : `ccs doctor` |

Manuel complet avec captures d'écran : `MANUEL-COMPLET.pdf`.
