# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 90, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 91 — Releases plus rapides

- [ ] Tests en parallèle (`scripts/run-tests.py`, `CCS_TEST_JOBS`) et pas de deuxième passage de la suite sur un arbre déjà testé (tampon `.tests-ok`, `CCS_FORCE_TESTS`)
- [ ] Tests GTK instables (`tests/test_chat_tab_gui.py` : `test_state_busy_then_waiting`, `test_no_banner_when_claude_checked`) : échec environ 1 fois sur 3 en lançant tout le module
