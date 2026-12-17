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
