# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 96, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 97 : manuel (terminée, non versionnée)
- [x] `docs/manuel/` : version simple (2 pages) et version complète avec captures (34 pages), PDF joints à la release 2.13.0

## Phase 98 : application Windows native (à venir)
- [ ] Choisir la pile (.NET 8, WPF ou WinUI 3) ; client du pont WebSocket `/api/ws?protocol=1`, comme l'application Android
- [ ] Écrans Accueil, Sessions (chat), Réseau, Fichiers ; charte Graphite ; notifications Windows
- [ ] Build sur GitHub Actions `windows-latest`, `.exe` joints à la release
