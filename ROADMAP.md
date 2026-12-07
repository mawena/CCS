# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 72, correctifs) : `docs/ROADMAP-fait.md`.

## Reste à faire (résumé)

- **Nouvelles fonctions** (07/12/2026) : phases 73 à 79, dans l'ordre

## Phase 73 — IA gratuites de secours
Charles (07/12/2026) : quand l'abonnement Claude est plein, passer d'abord par des IA gratuites,
l'API payante (avec son plafond) en dernier recours.
- [x] 1. Vérifier les offres gratuites actuelles (limites, appel d'outils, usage des données)
- [x] 2. Préréglages : OpenRouter gratuit (modèles `:free`), Gemini et Groq (par le proxy OpenAI)
- [x] 3. Ordre de secours réglable (gratuits puis API payante) ; passage au suivant quand un quota gratuit est épuisé ; retour à l'abonnement dès qu'il revient
- [x] 4. Réglage dans le web, Android et iPhone ; tests, README, CHANGELOG

## Phase 74 — Compte rendu du matin par mail
- [x] 1. Résumé de la nuit (chats, tâches, échecs, coûts, ce qui attend une réponse) envoyé par claude@mawena.cloud
- [x] 2. Heure et destinataire réglables ; tests, README, CHANGELOG

## Phase 75 — Modèles de chat (en cours)
- [x] 1. Modèles enregistrés : message de départ, dossier, machine, compte ou fournisseur
- [ ] 2. « Nouveau chat depuis un modèle » dans le web, Android et iPhone ; tests, README, CHANGELOG (web fait)

## Phase 76 — Recherche dans les conversations sur les téléphones
`conversations.search` existe dans le pont. À faire :
- [ ] 1. Écran de recherche Android et iPhone, filtres par projet et par date ; tests

## Phase 77 — Coûts par projet et par jour
- [x] 1. Agrégation des coûts par projet et par jour (abonnement et API séparés)
- [ ] 2. Graphique dans l'onglet Analyse (web, bureau, téléphones) ; tests (web fait)

## Phase 78 — Lien de partage en lecture seule
- [x] 1. Lien signé vers une conversation, avec date d'expiration et révocation
- [ ] 2. Page publique en lecture seule ; bouton « Partager » partout ; tests (pont et web faits)

## Phase 79 — Relance d'un chat bloqué
- [x] 1. Détecter un chat qui ne bouge plus depuis X minutes sans attendre de permission ni de réponse
- [x] 2. Prévenir Charles, puis relancer (réglable) ; tests, README, CHANGELOG
