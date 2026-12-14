# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 90, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 91 — Releases plus rapides (en cours)

- [x] Tests en parallèle (`scripts/run-tests.py`, `CCS_TEST_JOBS`) et pas de deuxième passage de la suite sur un arbre déjà testé (tampon `.git/tests-ok`, `CCS_FORCE_TESTS`)
- [x] Tests GTK instables : c'était une course dans `ChatEngine.answer` (état « busy » posé après la fin du tour), corrigée
