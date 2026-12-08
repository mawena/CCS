# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 79, correctifs) : `docs/ROADMAP-fait.md`.

## Reste à faire (résumé)

- Phase 80 (en cours) : voix ElevenLabs facultative pour la lecture à voix haute (Android).

## Phase 80 — Voix ElevenLabs à la demande (en cours)

- [x] Pont : `voice.status` et `voice.speak` (`eleven_flash_v2_5`, clé sur le serveur, cache des MP3, refus sous 5 000 crédits), tests sans réseau
- [x] Android : réglage « Voix ElevenLabs », lecture sur « Lire » seulement, repli sur la voix d'Android (hors ligne, sans clé, quota bas), tests
- [x] README, `docs/interfaces.md`
- [x] Release 1.39.0 : deb, APT, GitHub, IPA (installée sur l'iPhone)
- [ ] APK 1.39.0 (lp-home injoignable, limite Modal atteinte) et installation sur le Pixel, le VPS et lp-work
