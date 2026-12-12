# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 89, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 90 — Releases rapides, mises à jour sans coupure, lecture hors ligne (en cours)

- [ ] Releases plus rapides : tests en parallèle et pas de deuxième passage de la suite sur un commit déjà testé
- [ ] Mises à jour sans couper les chats : redémarrage du pont différé après dpkg, `ccs maj` pour mettre à jour depuis un chat
- [ ] Lecture hors ligne sur téléphone : derniers chats lisibles sans réseau
- [ ] Fichiers hors des dossiers autorisés : /var/tmp et /dev/shm de l'utilisateur lisibles, message d'erreur clair
- [x] IA peu filtrées : Mistral gratuit dans la chaîne de secours, GLM 4.7 Flash Heretic chez Venice
