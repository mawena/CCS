# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 39, 41, 45, 46, 48 à 69, correctifs) : `docs/ROADMAP-fait.md`.

## Reste à faire (résumé)

- **Nouvelles fonctions** (07/12/2026) : phases 70 à 74, dans l'ordre
- **Jarvis** : 40.3 oreilles sur chaque appareil
- **Essais réels par Charles** : 42.6 son partagé, 43.3 sous-agents visibles, 44.5 onglet Réseau

## Phase 40 — Jarvis maître de tout le réseau CCS

Charles (23/11/2026) : Jarvis doit avoir un accès global au réseau CCS (sessions, sous-agents,
machines, travaux), pour des ordres comme « tue le premier sous-agent de la session GliGli ». Et
utiliser Claude (comptes CCS) comme cerveau d'appoint quand les données ne sont pas sensibles, le
cerveau local de laptop-maison prenant le relais quand plus aucun compte n'a de quota.

- [x] 1. Outils de Jarvis côté CCS (CCS 1.8.0 : `jarvis.*` ; côté Jarvis : branche feature/outils-ccs) : méthodes du pont exposées à Jarvis (lister sessions et sous-agents, arrêter, lancer, état des machines et travaux), avec confirmation vocale pour les actions destructrices
- [x] 2. (Jarvis 0.6.0 : `routage = local` par défaut tant que la règle n'est pas validée ; famille, adresse, micros de la maison sans ordre explicite restent locaux) Routage du cerveau : Claude (`ccs meilleur`) si la demande n'est pas sensible et qu'un compte a du quota, sinon le cerveau local ; règle de sensibilité à fixer avec Charles
- [ ] 3. Oreilles partout (iPhone, Pixel, lp-work, lp-home) avec dédoublonnage quand plusieurs entendent la même phrase — dédoublonnage fait côté cerveau (Jarvis 0.6.1 : une phrase traitée une fois, le bouton gagne toujours) ; reste les oreilles sur chaque appareil

## Phase 42 — Son partagé sur le réseau maillé

Charles (24/11/2026) : tout appareil du réseau qui peut jouer du son est détecté automatiquement
comme « sortie audio » par les autres, et on envoie le son dans tous les sens : iPhone → pc-bureau,
iPhone → Pixel, pc-bureau → iPhone, etc.

Conception :
- **Annonce** : pas de multicast sur Tailscale, donc pas de mDNS. Chaque appareil CCS annonce au
  serveur CCS (VPS) ce qu'il sait faire : `{appareil, ip maillée, jouer, capter, port}`, renouvelé
  toutes les 30 s, oublié après 90 s. Méthodes du pont `audio.annoncer`, `audio.lister`,
  `audio.envoyer` (demande à la cible de se préparer, puis à la source d'émettre), `audio.arreter`.
- **Transport** : RTP/Opus (RFC 7587) en UDP direct entre adresses 100.64.x, trames de 20 ms,
  48 kHz stéréo, tampon de gigue 60 à 150 ms. Standard : GStreamer/ffmpeg côté Linux, décodeur
  Opus natif côté Android (MediaCodec) et iOS (AudioToolbox). Port UDP 4010.
- **Capter le son** : Linux, moniteur PipeWire de la sortie choisie ; Android 10+,
  AudioPlaybackCapture (accord MediaProjection à chaque départ ; certaines applis l'interdisent) ;
  iPhone, extension de diffusion ReplayKit (lancée depuis le centre de contrôle ; Apple Music,
  Netflix et autres contenus protégés restent muets).
- **Côté PC** : chaque sortie distante apparaît comme une vraie sortie PipeWire (« iPhone de
  Charles ») : n'importe quelle appli peut l'utiliser depuis les réglages du son.
- **Limites** : retard de 100 à 200 ms en direct, nettement plus par un relais Tailscale ; pas
  pour une vidéo synchro par un relais.

- [x] 1. Serveur : registre des sorties audio (annonce, expiration, liste) et méthodes du pont, tests
- [x] 2. Linux : `ccs audio` (lister, envoyer, recevoir), récepteur RTP/Opus, sorties PipeWire virtuelles pour chaque appareil distant, annonce automatique par le démon ; essai pc-bureau ↔ VPS
- [x] 3. Android : récepteur (service au premier plan) et émetteur (AudioPlaybackCapture), annonce, écran « Son » ; APK sur Codemagic
- [x] 4. iPhone : récepteur (lecture en arrière-plan) et extension ReplayKit émettrice, annonce, écran « Son » ; IPA sur Codemagic
- [x] 5. Web et bureau GTK : liste des sorties et bouton « Envoyer le son vers… »
- [ ] 6. Essais réels dans les six sens, README, CHANGELOG, release — lp-work → iPhone marche (24/11) si l'appli est ouverte à l'écran
- [x] 6b. iPhone : recevoir aussi appli en arrière-plan (iOS la suspend : elle rate l'ordre « receive » du pont) — interrupteur « Rester à l'écoute » (écran Son)
- [x] 6c. Latence réduite (trames 10 ms, tampons adaptatifs)
- [x] 6d. Lecteurs MPRIS (VLC, Firefox…) des PC Linux pilotés depuis tous les clients : agent (`audio.report`), pont (`audio.players`, `audio.control`), `ccs audio players` et `control`, section « Lecteurs » de l'écran Son (web, bureau, iPhone, Android)
- [x] 6e. Onglet Son sur toutes les plateformes
  - [x] iPhone : onglet « Son » après Réseau (retiré de Plus)
  - [x] Android : onglet « Son » après Réseau (retiré de Plus)
  - [x] Web : onglet « Son » (#/son) après Réseau, retiré de Réseau
  - [x] Bureau : onglet « Son » (SonPage, Ctrl+4) après Réseau, retiré de Réseau
- [x] Le téléphone Android comme lecteur piloté (accès aux notifications, rapport au pont). Idée d’origine : iOS l'interdit (aucune appli ne peut piloter la lecture des autres) ; Android le permet avec l'accès aux notifications (`MediaSessionManager.getActiveSessions`), à accorder à la main dans les réglages
- [ ] 7. Autres systèmes, dans l'ordre demandé par Charles (Linux, iPhone, Android, puis le reste) :
  agent portable sur macOS (GStreamer, sortie puis source par BlackHole) et Windows (GStreamer,
  `wasapi2src loopback=true`), sans les sorties virtuelles de Linux

## Phase 43 — Sous-agents visibles dans le chat web

Charles (24/11/2026) : dans le chat web, on ne voit pas les sous-agents travailler.

- [x] 1. Sous-agents de fond : le pont lit leur transcription (`subagents/agent-<id>.jsonl`) toutes les 3 s et envoie leurs étapes dans leur vue (`subagents.Tails`)
- [x] 2. Après un rechargement, une reprise ou un `/compact` : pastilles reconstruites depuis `chat.attach` (`agents`), vue remplie depuis la transcription (`chat.agent_log`)
- [ ] 3. Essai réel par Charles (web au téléphone : sous-agent de fond, puis rechargement et `/compact` pendant qu'il tourne)

## Phase 44 — Onglet Réseau du bureau au niveau du web

Charles (24/11/2026) : dans CCS bureau, la partie Réseau n'affiche pas le réseau maillé comme sur
les versions web et mobile.

- [x] 1. `network.overview` partagé par le pont et le bureau ; le bureau appelle `network.*` par le pont du serveur CCS (comme le son partagé), repli sur ce PC
- [x] 2. « Appareils » : fiche dépliable par appareil (genre, en ligne, chemin, adresse à copier, adresses publiées, trafic, Mesurer, Renommer, Retirer confirmé), machine de calcul rattachée
- [x] 3. « Ajouter un appareil » : PC Linux (lien Ricochet ou clé jetable), Android, iPhone
- [x] 4. Ordre du web : Appareils, Son partagé, Travaux, Lancer une commande, Ajouter un appareil, Secours Ricochet ; tests GTK
- [ ] 5. Essai réel par Charles sur lp-work (fiches, Mesurer, Renommer/Retirer, clé d'inscription)

## Phase 47 — Venice et autres services compatibles OpenAI (proposée)

Venice (modèles « uncensored » avec outils : `glm-5-3-flash-uncensored`,
`deepseek-v4-1-flash-1017-uncensored`, Venice Uncensored 1.2) ne parle que l'API OpenAI.

- [x] 1. Proxy local claude-code-router (ou LiteLLM) lancé à la demande par CCS, traduit `/v1/messages` vers l'API OpenAI
- [x] 2. Préréglage `venice` (clé `~/.config/venice/cle`) pointant sur ce proxy ; vérifier l'appel d'outils de bout en bout
- [x] 3. Arrêt du proxy avec la dernière session (RAM)

## Phase 70 — Chats planifiés (en cours)
- [ ] 1. Envoyer un message à une session à une heure donnée ou chaque jour (pont, stockage, exécution)
- [ ] 2. Réglage depuis le web (liste, ajout, suppression)
- [ ] 3. Tests, README, CHANGELOG

## Phase 71 — Reprise après le quota
- [ ] 1. Repérer une session arrêtée par la limite du quota et l'heure de remise à zéro
- [ ] 2. Relancer la session (« continue ») à la remise à zéro, ou dès qu'un autre compte a du quota
- [ ] 3. Indication dans le web, tests

## Phase 72 — Widget d'avancement sur les téléphones
- [ ] 1. Android : widget d'écran d'accueil avec les barres d'avancement des sessions
- [ ] 2. iPhone : widget et Live Activity
- [ ] 3. Constructions (APK sur lp-home, IPA sur Codemagic)

## Phase 73 — Messages enregistrés
- [ ] 1. Liste de messages tout prêts gardée par le serveur (partagée entre appareils)
- [ ] 2. Boutons d'envoi en un tap : web, bureau, Android, iPhone

## Phase 74 — Export d'une conversation
- [ ] 1. Export Markdown et PDF côté pont
- [ ] 2. Bouton dans le web et les applis
- [ ] 3. Release
