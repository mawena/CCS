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
