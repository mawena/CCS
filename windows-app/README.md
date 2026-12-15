# CCS pour Windows

L'application de bureau de CCS sous Windows 10 et 11. C'est une fenêtre Electron qui affiche la
version web de votre serveur CCS (par défaut https://ccs.mawena.cloud) : mêmes écrans que sur le
téléphone et le navigateur (sessions, chat, fichiers, Git, réseau, analyse), avec en plus ce
qu'apporte un vrai programme de bureau.

- **Zone de notification** : fermer la fenêtre la réduit à côté de l'horloge (menu : Ouvrir,
  Actualiser, Changer de serveur, Quitter) ; une option permet de quitter vraiment à la fermeture.
- **Notifications Windows** de CCS (fin de réponse, autorisation à valider, quota).
- **Une seule instance** : relancer CCS ramène la fenêtre existante.
- **Position et taille mémorisées**, écran débranché géré.
- **Serveur au choix** : première ouverture ou serveur injoignable, une page propose l'adresse
  (menu CCS > Changer de serveur).
- **Liens externes** ouverts dans le navigateur ; la fenêtre ne navigue que sur votre serveur.
- Thème clair ou sombre selon Windows (charte « Graphite »).

La connexion et le mot de passe sont ceux de la version web ; la session est gardée par l'appli.

## Installer
Récupérez dans la [dernière release](https://github.com/mawena/CCS/releases/latest) :
- `CCS-<version>-windows-x64.exe` : installateur ;
- `CCS-<version>-windows-x64-portable.exe` : version portable, sans installation.

Windows SmartScreen peut avertir (application non signée) : « Informations complémentaires », puis
« Exécuter quand même ».

## Développer
```
cd windows-app
npm install
npm test            # réglages et validation de l'adresse (sans Electron)
npm start           # lance l'appli (CCS_SERVEUR=adresse pour la première fois)
npm run dist        # installateur + portable dans dist/ (sur Windows)
```
La construction se fait par GitHub Actions (`.github/workflows/windows.yml`) à chaque tag `v*` :
les `.exe` sont joints à la release. Pas besoin de Windows pour publier.

## Structure
- `src/main.js` : fenêtre, tray, menu, permissions, liens.
- `src/serveur.js`, `src/etat.js` : validation de l'adresse, réglages (purs, testés).
- `src/hors-ligne.html` : première ouverture et serveur injoignable.
- `src/preload.js` : pont minimal (`window.ccsBureau`).
