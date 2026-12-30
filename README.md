# CCS — Claude Code partout : tous tes appareils, toutes tes machines, tous tes comptes

CCS est un **poste de travail complet autour de Claude Code** :

- **Partout** : application de bureau GNOME (chat graphique, fichiers, feuille de route,
  Git, terminal), version web et applications **Android** et **iPhone** pour piloter les
  sessions de tes PC et de ton serveur depuis le téléphone, notifications, vocal
  (dictée et lecture des réponses).
- **Toutes tes machines** : un **réseau maillé** privé relie PC, serveur et téléphones
  comme sur un réseau local (fichiers, son partagé), le **calcul réparti** envoie
  un build ou une longue suite de tests sur une autre machine, les commandes **root**
  se valident depuis le téléphone.
- **Tous tes comptes** : 2 ou 3 comptes Claude Code travaillent comme un seul — bascule
  en une commande, usage de tous les comptes d'un coup d'œil, bascule automatique avant
  la coupure, **orchestrateur** des fenêtres de 5 h.
- **Des outils autour** : assistant vocal Jarvis, Market (recherche sur Facebook
  Marketplace, CoinAfrique et les boutiques en ligne de Lomé).

```sh
ccs save perso        # enregistre le compte connecté
ccs add boulot        # connecte et enregistre un deuxième compte
ccs orchestrator on        # l'orchestrateur gère le reste
ccs integration on      # l'état des comptes en bas de chaque session Claude Code
ccs status            # où j'en suis, quel compte utiliser
ccs advisor           # la formule qu'il te faut, d'après ton usage réel
```

**Site :** [mawena.github.io/CCS](https://mawena.github.io/CCS/) ·
**Installation sur Ubuntu** (dépôt APT signé [apt.mawena.cloud](https://apt.mawena.cloud/), mises à jour par `apt upgrade`) :

```sh
curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- ccs
```

Les autres façons d'installer sont dans [Installation](#installation).

CCS est aussi une **application de bureau** (GTK 4 / libadwaita) : les sessions
Claude s'y travaillent dans un **chat graphique** (modèle, effort, ultracode et droits
en un clic), à côté des **fichiers** du projet et de sa **feuille de route**, avec une
couleur par compte. Voir [Chat graphique](#chat-graphique).


## Windows

`windows-app/` : application de bureau pour Windows 10 et 11 (Electron). Elle affiche la version
web de votre serveur CCS dans une vraie fenêtre, avec zone de notification, notifications Windows,
instance unique, position mémorisée et choix du serveur. Installateur et version portable dans les
[releases](https://github.com/mawena/CCS/releases/latest) (`CCS-<version>-windows-x64.exe`),
construits par GitHub Actions. Détails : `windows-app/README.md`.

## Plusieurs comptes : le palier qui manque

**Pro (20 $) ne te suffit plus, mais Max (100 $) c'est trop ?** CCS fait
travailler 2 ou 3 comptes Claude Code ensemble.

| Formule | Prix / mois* | Capacité (Pro = 1×) |
|---|---|---|
| 1 compte Pro | 20 $ | 1× |
| **2 comptes Pro + CCS** | **40 $** | **≈ 2×** |
| **3 comptes Pro + CCS** | **60 $** | **≈ 3×** |
| Max | 100 $ | 5× |
| Ultra (l'ancien Max 20×) | 200 $ | 10× par semaine, sans limite de 5 h |

\* Facturation mensuelle, hors taxes, relevée sur claude.com/pricing le
6 novembre 2026 (Pro : 17 $/mois en annuel). Les prix peuvent changer :
vérifie-les avant de t'abonner.

Soyons clairs : à capacité égale, Max n'est pas plus cher que plusieurs comptes
Pro. CCS sert quand ton besoin se situe **entre** les formules — deux ou trois
fois Pro — ou quand tu as déjà plusieurs comptes (perso et travail, par
exemple). Pas sûr de ton palier ? Le [conseiller de formule](#conseils) mesure
ton usage et te dit quelle combinaison prendre. Ce que CCS apporte, c'est que
ces comptes se comportent comme un seul :

- tu ne te reconnectes jamais, tu ne surveilles rien ;
- la bascule se fait **avant** la coupure, sans interrompre les sessions ouvertes ;
- l'orchestrateur évite les temps morts : avec 2 comptes décalés, une recharge
  arrive toutes les 2 h 30 au lieu de toutes les 5 h ;
- le quota qui va expirer est utilisé en premier, pour en perdre le moins possible.

> **À lire avant de multiplier les comptes.** Les conditions d'utilisation
> d'Anthropic peuvent encadrer l'usage de plusieurs comptes par une même
> personne : vérifie qu'elles autorisent ton usage. CCS ne relève aucune
> limite : chaque compte garde ses propres limites, CCS aide seulement à bien
> les utiliser. CCS n'est pas un produit Anthropic ; il s'appuie sur les
> fichiers et l'API d'usage de Claude Code, qui peuvent évoluer.

### Les mêmes connexions sur toutes tes machines

Une connexion faite sur une machine (compte Claude par `ccs add` ou `claude`,
clé d'un fournisseur, connexion Codex) arrive toute seule sur les autres
machines du réseau maillé (celles de `ccs remote machines`), par SSH. Le démon
synchronise toutes les 3 minutes, et dans les 20 secondes quand une connexion
change sur la machine ; `ccs sync` (ou le bouton « Synchroniser les machines »
de l'accueil web) le fait à la demande (`--machine M` pour une seule machine).

**Un nouveau PC n'a rien à régler** : une fois `ccs-desktop` installé et le PC accepté depuis CCS,
son service vient chercher les comptes sur le VPS par le réseau maillé (`mesh_accounts.py`, port 8791
de l'adresse 100.64.x seulement, chiffré par WireGuard), sans SSH. Il vérifie toutes les 20 secondes,
dans les deux sens : un jeton renouvelé sur le PC revient au VPS. Le VPS reconnaît l'appareil par
`tailscale whois` ; un appareil entré autrement dans le réseau (clé jetable) doit être autorisé une
fois, page Réseau → « Partager mes comptes ».

```bash
ccs network accounts               # VPS : PC autorisés, en attente ; PC : état de la réception
ccs network accounts pc-salon on   # VPS : autoriser un appareil (off : arrêter)
ccs network accounts off           # PC : ne plus recevoir les comptes
ccs network control off            # PC : ne plus être piloté depuis les autres appareils
```

Arrêter le partage n'efface pas les comptes déjà reçus par le PC.

À chaque passage, un PC autorisé joint sa charge et sa mémoire (`mesh_load.py`) : la page Réseau et Jarvis
les affichent, et les oublient après 75 secondes sans nouvelles. Couper la réception des comptes coupe aussi
cet envoi.

Chaque synchronisation complète laisse aussi un **tableau des connexions**
(`~/.claude-accounts/.tableau.json`, sans aucun jeton) : pour chaque machine,
la connexion Claude (compte, expiration), Codex et les clés des fournisseurs.
Il s'affiche sur l'accueil (web, bureau, Android, iPhone, Windows), alertes en
tête ; une connexion morte ou qui expire dans moins de 3 jours est notifiée une
fois par jour.

### OpenAI et Codex : usage et budget

La carte **OpenAI et Codex** de l'accueil (et `ccs openai`) montre les jetons
Codex du jour et du mois et les limites de l'abonnement (fenêtre de 5 h et
semaine), lus dans `~/.codex/sessions`, puis les dépenses de l'API OpenAI du mois,
lues avec une **clé d'administration** de l'organisation (platform.openai.com,
Organisation → Admin keys). La clé se colle dans la carte ou par
`ccs openai cle` ; elle reste sur le serveur (`~/.config/ccs/openai-admin.json`,
600) et n'est jamais renvoyée aux appareils. `ccs openai budget 20` fixe un
budget mensuel : alerte à 80 % et 100 %, et quand une limite Codex dépasse 90 %.

- Deux copies d'un même compte : le jeton le plus récent l'emporte partout, y
  compris pour le compte actif de chaque machine.
- Une machine déconnectée de Claude (jeton refusé ou effacé) est reconnectée
  toute seule : avec le même compte si une autre machine en a un jeton valide,
  sinon avec celui de la machine connectée la plus fraîche (en pratique le
  VPS). Une machine sans Claude Code n'est pas touchée.
- Clés des fournisseurs (`~/.config/<fournisseur>/cle`, `providers.json`) et
  connexion Codex (`~/.codex/auth.json`) : le fichier le plus récent l'emporte,
  écrit en `0600`.
- Les applications (web, Android, iPhone, Windows) passent par le serveur :
  elles n'ont rien à synchroniser.
- Deux comptes différents sous le même nom ne s'écrasent jamais.
- Supprimer un compte (`ccs remove`, ou le bouton « Supprimer » de la version
  web) le supprime aussi sur les autres machines, sauf là où il est actif. Le
  reconnecter plus tard le fait revenir.
- Une machine éteinte est simplement sautée et rattrapée au passage suivant.

## Coûts du mois et alertes par SMS

La page **Coûts** (version web, super-administrateur) et `ccs couts` réunissent tout ce que le mois
a coûté, en dollars, avec le total et la part de chaque poste :

- **Abonnements** (Claude, ChatGPT…) : montants saisis (réglage `couts.abonnements`, liste de
  `{nom, montant, devise}`), convertis avec `couts.taux` (par défaut `EUR` : 1,08).
- **Modal** : un poste par profil de `~/.modal.toml` (`modal billing summary`), dépense facturée
  après crédits. Seuls les noms de profils sont lus, jamais les jetons. La limite de dépense n'est
  pas exposée par la CLI : elle se lit sur modal.com.
- **API OpenAI** : relevé par la clé d'administration de la carte « OpenAI et Codex ».
- **Codemagic** et **API Anthropic** : aucune API de facturation exploitable, montants saisis à la
  main (`couts.codemagic`, `couts.anthropic_api`).
- **Indicatif, hors total** : l'équivalent API de l'usage Claude Code du mois.

Le relevé distant tourne en fond et se garde une heure (`~/.cache/ccs/couts.json`) : la page et
l'accueil ne sont jamais bloqués par le réseau. `ccs couts` (ou `ccs couts actualiser`) force un
nouveau relevé.

**Alertes urgentes par SMS** : par la passerelle SMS Relais. Réglages `relais.url` et
`relais.numero` ; la clé d'appli (`rl_app_…`) se colle dans la page Coûts ou se range par
`ccs relais cle` (`ccs relais cle aucune` l'efface, `ccs relais essai` envoie un SMS d'essai). Elle
reste seule dans `~/.config/ccs/relais-cle.json` (600), jamais dans `settings.json`, jamais
renvoyée aux appareils (ils voient « enregistrée » oui ou non). Seules les alertes urgentes partent
par SMS, une même alerte au plus toutes les 6 h et 5 SMS par heure au plus ; sans clé, rien n'est envoyé.

## L'orchestrateur

Pendant ta plage horaire (par défaut 8 h → 2 h), il applique quatre règles :

1. **Enchaîner** — chaque compte a toujours une fenêtre de 5 h ouverte : dès
   qu'une fenêtre se termine, une requête minimale (Haiku) démarre la suivante.
2. **Décaler** — les fenêtres des comptes sont espacées de 5 h ÷ nombre de
   comptes : un compte au repos attend que l'écart avec la dernière fenêtre
   démarrée soit atteint (il reste utilisable à tout moment entre-temps) :

   ```
   perso   08:00 ━━━━━━━━━ 13:00 ━━━━━━━━━ 18:00 ━━━━━━━━━ 23:00 ━━━
   boulot        10:30 ━━━━━━━━━ 15:30 ━━━━━━━━━ 20:30 ━━━━━━━━━ 01:30
   recharges           13:00     15:30     18:00     20:30     23:00
   ```

3. **Quota qui expire d'abord** — si un compte va perdre plus de 30 % de son
   quota dans moins d'une heure, CCS bascule dessus avant (au plus toutes les
   30 min).
4. **Répartir la semaine** — un compte en avance sur son rythme hebdomadaire
   passe en réserve : les bascules le choisissent en dernier. Un compte à 95 %
   de sa semaine n'est plus démarré.

Le service se réveille pile à chaque fin de fenêtre. Hors plage horaire, rien
n'est démarré et aucune bascule anticipée n'a lieu ; la bascule anticipée
respecte aussi l'interrupteur « bascule automatique ». Tout se règle dans la fenêtre **Réglages** (menu ☰), et la section
**Planning** de l'Accueil montre la frise du jour et les recharges à venir.

## Mettre en pause

Besoin de rester sur un compte précis le temps d'une démo ou d'un gros
travail ? `ccs pause 1h` (ou `4h`, `demain` = jusqu'au début de la prochaine
plage horaire, `manuel` = jusqu'à ce que tu reprennes) suspend la bascule
automatique et l'orchestrateur. Pendant une pause, **CCS ne change plus de
compte tout seul**, même quand une session est bloquée par la limite ; les
bascules que tu fais toi-même, les alertes et les warm-up continuent. La pause
se lève seule à l'échéance (notification « Pause terminée ») ; `ccs pause off`
reprend tout de suite.

Aussi dans le menu de l'icône (« Mettre en pause ») et par le bouton **Pause** du
bandeau **Meilleur compte** de l'Accueil. Pendant la pause, l'en-tête de la fenêtre affiche
« Auto ⏸ jusqu'à 14:00 » (un clic propose « Reprendre maintenant ») ;
`ccs status`, la section Planning de l'Accueil, l'icône et la ligne d'état de Claude Code la
rappellent aussi.

## Ménage de la mémoire

`ccs menage` repère les processus oubliés par les sessions Claude et rend la RAM : serveurs de
dev (vite, `npm run dev`, `python -m http.server`, uvicorn, flask), démons Gradle et Kotlin,
navigateurs de test (Chromium de Playwright, `chrome --headless`), émulateurs Android, tests node.
Un processus est « oublié » s'il tourne depuis plus de 2 h sans CPU notable, ou si la session
qui l'a lancé est terminée (processus orphelin).

```
ccs menage              # liste : nom, PID, mémoire, âge, raison
ccs menage --sec --arreter   # simule l'arrêt, sans rien toucher
ccs menage --arreter    # arrête les oubliés (SIGTERM, puis SIGKILL après 10 s)
ccs menage --tout       # montre aussi les processus repérés mais encore actifs
```

Jamais touchés : les processus d'un autre utilisateur (root compris), les services systemd
(nginx, php-fpm, mysql, docker, libvirt, ccs-bridge, ccs-serveur…), sauf ce qui descend d'un
processus `claude` ou `ccs`. Les arrêts sont notés dans `~/.local/state/ccs/menage.jsonl`.
Réglage `menage.auto` (désactivé par défaut) : le service fait ce passage tout seul toutes les
30 min ; `menage.hours` règle le seuil. La page **Réseau > Santé** liste les oubliés avec un
bouton « Arrêter » par ligne et « Tout arrêter » (super-administrateur).

## Moteur local (Atelier)

[Atelier](https://github.com/mawena/atelier) sert des modèles open source (Llama, Qwen, Mistral…) derrière
une API compatible OpenAI. CCS peut s'en servir pour **de petites tâches seulement**, jamais pour Claude
Code lui-même. Tout est désactivé par défaut.

```
sudo atelier install            # installe la pile (Docker) et un premier modèle
atelier model pull <modèle>     # un modèle plus adapté, si besoin
ccs local                       # état : activé ou non, joignable, modèle, latence
ccs local essai "Bonjour"       # envoie un texte court et mesure la latence
```

- Réglages : `moteur_local.actif` (désactivé par défaut), `moteur_local.url` (défaut
  `http://127.0.0.1:8080/v1`), `moteur_local.modele` (défaut `default`). Si Atelier exige une clé
  (`atelier key create`), mets-la dans `~/.config/ccs/moteur-local-cle` (droits 600) : elle n'est jamais
  renvoyée au navigateur.
- Usages, avec repli automatique sur le comportement d'avant si le moteur est coupé ou injoignable :
  message de commit proposé d'après le diff indexé (page Git ; calculé en arrière-plan, la proposition
  s'affiche à l'actualisation suivante), résumé en fin de `ccs recap`, et mention dans l'alerte « comptes
  presque épuisés » quand le moteur peut prendre le relais de ces petites tâches.
- La page **Réseau > Santé** montre l'état (joignable, modèle, latence), l'adresse, le bouton d'essai et,
  si rien ne répond, comment installer Atelier. Réservé au super-administrateur (méthodes de pont
  `moteur_local.etat` et `moteur_local.essai`).

## Conseils

En haut de l'onglet **Analyse**, et dans le terminal :

- **Conseiller de formule** (`ccs advisor`) : combien de comptes Pro, Max ou
  Ultra pour ton usage réel. CCS mesure ton besoin sur les 4 dernières semaines
  de relevés, en « unités Pro » (1 = la limite d'un compte Pro), ajoute 20 % de
  marge et cherche la combinaison la moins chère qui le couvre, jusqu'à
  3 comptes. Il montre son raisonnement — usage moyen et maximal, limites
  atteintes, capacité inutilisée, économie ou surcoût par rapport à ce que tu
  paies — et ce que le même usage aurait coûté **au tarif de l'API** :

  ```
  Conseil : 2 Pro — 40 $/mois
  ```

- **Conseil de modèle près des limites** : quand le compte actif dépasse 80 %
  (session ou semaine) avec un modèle cher, une notification — une par fenêtre
  de 5 h — propose la famille suivante (Fable → Opus → Sonnet → Haiku) et le
  gain en ordre de grandeur (« ferait durer ce qui reste environ ×1,7 ») ; la
  ligne d'état de Claude Code ajoute « → sonnet ? ».
- **Bilan de la semaine** (`ccs week`) : usage de chaque compte,
  conversations, sessions, tokens et équivalent API, modèles, projets, bascules
  et alertes, comparés à la semaine précédente. Une notification le résume au
  début de chaque semaine ; la carte de l'onglet Analyse laisse choisir la
  semaine (aussi « Bilan de la semaine » dans le menu de l'icône).
- **Rapport mensuel** (`ccs month`) : le même exercice sur le mois civil, mois en
  cours comparé au même nombre de jours du mois précédent, avec les 10 premiers
  projets et, à partir de 3 mois d'activité, la tendance sur 3 à 6 mois. Une
  notification le résume le 1er du mois ; la carte **Rapport mensuel** de
  l'onglet Analyse laisse choisir le mois.
- **Compte rendu du matin par mail** (`ccs morning`) : chaque matin, un résumé de
  la nuit envoyé de `claude@mawena.cloud` (par l'outil `mailcow envoyer`) : chats
  actifs, chats qui attendent une réponse ou une permission, tâches lancées ou
  finies, travaux distants, échecs, coût de la nuit et premiers projets. Désactivé
  par défaut (`morning_report.enabled`) ; `ccs morning --dry-run` l'affiche sans
  l'envoyer, `--to ADRESSE` change le destinataire. Rattrapé jusqu'à 6 h après
  l'heure prévue si le service ne tournait pas, nouvel essai 30 min après un échec.

Tout se règle dans **Réglages → Conseils** (conseil de modèle et son seuil,
bilan, jour et heure du bilan, rapport mensuel et son heure) et **Réglages → Conseiller de formule**
(semaines analysées, marge, nombre de comptes, formule d'un compte mal
reconnue, tarifs). Les prix des formules sont ceux du 6 novembre 2026, signalés
« à vérifier » après 120 jours. Le bilan et l'équivalent API ne voient que les
journaux Claude Code **de ce PC** : claude.ai et tes autres appareils n'y
figurent pas.

## Meilleur moment pour une grosse tâche

Une refonte, une migration, une longue session d'agents : **quand la lancer ?**
La carte « Meilleur moment pour une grosse tâche » de la section **Planning** de l'Accueil
(et `ccs best-time --duration 3h`) compte, pour chaque heure de départ possible sur
24 h, les **fenêtres de 5 h** disponibles tous comptes confondus (le reste de la
fenêtre en cours, une fenêtre neuve à chaque réinitialisation, une fenêtre
fraîche démarrée au départ), plafond hebdomadaire compris. Elle dit « Lance-la
maintenant » quand maintenant est à 10 % du meilleur départ, sinon le meilleur
moment et jusqu'à 3 alternatives espacées de 90 min, avec une frise des 24 h. Le
plafond hebdomadaire est une **estimation** (une semaine pleine vaut environ
10 fenêtres) ; les comptes en erreur sont ignorés et la pause est signalée.

## Ne pas déranger

**Réglages → Ne pas déranger** : une plage de silence (22:00 à 08:00 par défaut,
jours au choix, passage de minuit) pendant laquelle les notifications sont
retenues, puis un seul résumé « Fin du silence » dit combien il y en a eu. Le
menu de l'icône (« Ne pas déranger » : 1 heure, 4 heures, Jusqu'à demain 08:00,
Reprendre les notifications), `ccs quiet 1h` et le raccourci clavier
Super+Alt+D (désactivé au départ) posent un silence temporaire ; l'indicateur
affiche 🔕 pendant un silence. Restent **toujours** affichées : une session qui attend ta réponse
(sauf si tu le décides dans les Réglages), une session bloquée par une limite, le
résumé et les retours des raccourcis. Une alerte retenue n'est pas renvoyée
après : seulement résumée.

## Mise à jour en un clic

Quand une nouvelle version est annoncée, le bandeau de la fenêtre (et l'entrée
« Installer CCS x.y.z… » de l'icône) ouvre un dialogue : notes de la release,
téléchargement, **vérification de la somme SHA-256**, installation (fenêtre de
mot de passe de `pkexec`), puis « Redémarrer l'application ». Détails et
sécurité : [docs/utilisation.md](docs/utilisation.md#mises-à-jour) ; en
ligne de commande : `ccs update`.

**Sessions gardées pendant les mises à jour** : le pont (celui du poste comme le service
`ccs-bridge@` du serveur) attend qu'aucun chat ne travaille pour se relancer sur le nouveau code.
Avant de s'arrêter (mise à jour, `systemctl stop`, redémarrage), il note ses chats ouverts dans
`~/.local/state/ccs/chats-*.json` ; au démarrage il les rouvre avec les mêmes identifiants et
options (les onglets se rebranchent seuls), et renvoie « continue » à ceux qui travaillaient.

## Dans Claude Code

`ccs integration on` ajoute deux choses à Claude Code (dans `~/.claude/settings.json`,
avec une sauvegarde ; une ligne d'état que tu aurais déjà n'est jamais remplacée) :

- **une ligne d'état** en bas de chaque session :
  `◑ perso 53 % ↻17:20 · ⏱14:21 · sem. 51 % · 2 comptes` — compte actif,
  session, recharge, limite estimée, semaine, et le meilleur compte quand il
  faut changer (« → sonnet ? » près des limites avec un modèle cher) ;
- **la bascule après blocage** : si une session atteint malgré tout la limite,
  CCS bascule aussitôt sur le meilleur autre compte et te prévient — tape
  « continue » et la session repart (dans le terminal intégré, CCS peut
  l'envoyer pour toi). En pause, la notification le dit et rien ne bascule.
- **la relance quand la limite est levée** : si aucun autre compte n'est libre
  (ou pendant une pause), CCS calcule quand la limite se lève (fin de la fenêtre
  de 5 h ou de la semaine, ou retour d'un autre compte sous les seuils) et
  affiche « relance prévue à HH:MM » dans l'onglet ou le chat. À l'heure dite,
  il vérifie, change de compte si c'est un autre qui s'est libéré, et envoie
  « continue » : onglets du terminal et chats du bureau, chats du web,
  d'Android, de l'iPhone et de la TUI, et `claude` lancé à la main dans un
  terminal de la version web. Une seule bascule et une seule notification pour
  toutes les sessions bloquées ensemble, un seul « continue » par session (au
  plus 3 par heure), rien si tu as écrit dans la session entre-temps. Une
  session ouverte ailleurs reçoit une notification ; une conversation fermée
  peut être relancée en arrière-plan (`claude --resume … -p continue`, sortie
  dans `~/.claude-accounts/limits/<id>.log`). Réglages : « Relance après une
  limite » (bureau) ou « Chat et sessions » (web, téléphone), clé
  `limit_resume` de `settings.json` :
  `{"enabled": true, "outside": "notify"}` (`"resume"` pour la relance en
  arrière-plan, `"fallback": "api"` pour continuer sur l'API Anthropic, voir plus bas).
- **la relance d'un chat bloqué** : un chat (web, Android, iPhone, TUI) en plein
  tour qui ne bouge plus depuis 15 min (aucune ligne de Claude, aucun événement)
  te vaut un avis (notification et note dans le fil), puis un second avis s'il
  est toujours bloqué une période plus tard. Ne comptent pas : un chat qui
  attend une permission ou ta réponse, ni un chat en pause de quota (c'est
  `limit_resume` qui s'en charge). Avec `"action": "nudge"`, CCS envoie aussi
  « Continue. » comme un message normal, une seule fois par blocage. Clé
  `stuck_chat` de `settings.json` :
  `{"enabled": true, "minutes": 15, "action": "notify"}` (`minutes` de 1 à 1440,
  `action` : `"notify"` ou `"nudge"` ; une valeur invalide reprend le défaut).
  Les onglets du terminal ne sont pas surveillés.

`ccs integration off` retire tout ce que CCS a ajouté, et seulement cela.

## Sessions Claude sur le PC

L'onglet **Sessions** réunit les sessions ouvertes et l'historique des
conversations. À gauche, tes projets (« Tous les projets » en tête, ceux où une
session tourne d'abord) : un point vert quand une session y est ouverte, bleu
quand elle attend ta réponse, le nombre de conversations et le compte du
projet. À droite, le projet choisi : les sessions **ouvertes maintenant** —
terminal ou VS Code : état (*travaille*, *attend ta réponse*, *au repos*),
depuis quand, modèle, consommation et coût — puis **ses conversations**,
groupées par date. La recherche et le filtre d'origine (VS Code ou terminal),
en haut, valent pour tout, liste des projets comprise ; ☰ masque ou affiche
les projets (repliés d'office en fenêtre étroite). `ccs sessions` et le
sous-menu de l'icône listent aussi les sessions ouvertes.

Tu peux ouvrir un terminal ou le dossier du projet, terminer une session
oubliée, reprendre une conversation ou en démarrer une nouvelle dans un
projet. Une notification te prévient quand une session **a terminé** ou
**attend ta réponse** — pratique quand plusieurs tournent en parallèle ; un clic
dessus (ou « Afficher ») ouvre l'application sur l'onglet de la session, et un
rappel unique part si ta réponse se fait attendre plus de 10 min. Le badge de
l'onglet Sessions compte les sessions qui t'attendent.

Le menu de l'icône a aussi un sous-menu **Sessions** (« Sessions (1 attend ta
réponse) » ou « Sessions (n) ») : une entrée par session (titre, état, depuis
quand), celles qui attendent d'abord ; un clic l'ouvre dans l'application. Il
propose aussi « Toutes les sessions… » et « Terminal ou dossier d'une
session », et l'indicateur affiche « · 💬 n » quand n sessions attendent.

**Nouvelle session…** (bouton de l'onglet Sessions, menu ☰ de la fenêtre,
« Avec des options… » dans le menu « Nouvelle session » d'un projet, ou
`claude-accounts app --new-session`) ouvre un dialogue : dossier,
compte (celui du projet est présélectionné), modèle (`--model`) et mode de
permissions (`--permission-mode`). Si tu choisis un autre compte que le compte
actif, CCS bascule avant de lancer la session — et toutes les sessions ouvertes
suivent, le dialogue te le rappelle. Le mode « Aucune vérification »
(`bypassPermissions`) reste proposé, avec un avertissement en rouge.

## Compte par projet

Le compte « boulot » pour les projets du travail, « perso » pour le reste ?
Associe un dossier à un compte : `ccs project ~/Work/App boulot`, ou « Compte de
ce projet… » en tête d'un projet de l'onglet Sessions. Les sous-dossiers
héritent du compte de leur dossier parent.

Quand tu ouvres une session ou reprends une conversation de ce projet depuis
l'application alors qu'un autre compte est actif, CCS demande : **Basculer et
ouvrir**, **Ouvrir sans basculer** ou **Annuler** (case « Ne plus demander pour
ce projet »). Le compte actif est commun à toutes les sessions : basculer les
fait toutes passer sur ce compte. « Nouvelle session… » présélectionne le
compte du projet. Pendant une pause, rien n'est proposé ni présélectionné.

## Chat graphique

Une session Claude de CCS est un **chat** : tes messages à droite, les réponses
de Claude à gauche en Markdown mis en forme (titres, listes, tableaux, code
coloré, liens), qui arrivent au fil de l'eau. Chaque action de Claude (fichier
lu ou modifié avec son `+12 −3`, commande lancée, recherche, sous-agent) est une
**carte repliable** ; sa liste de tâches reste épinglée au-dessus de la saisie, comme
dans l'extension VS Code. Quand Claude lance des **sous-agents**, chacun a sa pastille
au-dessus du fil et sa propre vue (ce qu'il lit, lance et répond), sur le bureau comme
sur le web. Au bureau, la pastille reste avec ✓ quand il a fini ; sur le web, elle quitte
la barre et le bouton « Terminés (n) » garde l'historique des sous-agents finis. Sa carte
dans le fil garde un bouton « Voir ».

Le volet **« Travaux »** (en-tête du chat sur le web, menu « Plus » sur Android et
iPhone, bouton de la barre des sous-agents au bureau, bouton au-dessus du fil sur Windows
natif) montre l'arbre en direct de la conversation : la conversation (moteur Claude ou
Codex, état, coût depuis l'ouverture), puis ses sous-agents et ceux qu'ils lancent
eux-mêmes, avec l'état, la durée, le nombre d'étapes et la dernière étape en cours. Il est
relu toutes les 2 s tant qu'il est ouvert ; un appui sur un sous-agent ouvre sa vue.

- **Barre cliquable** sous la zone de saisie : **modèle**, **effort** (faible à
  max ; les niveaux que le modèle n'accepte pas sont grisés), **ultracode**
  (bouton à bascule) et **droits** (Demander, Modifications acceptées, Plan,
  Tout autoriser, ce dernier avec un avertissement). À droite : le contexte
  utilisé et le compte, avec sa couleur.
- **Autorisations** : quand Claude demande la permission, une carte propose
  **Autoriser**, **Toujours** (écrit la règle exacte dans le
  `.claude/settings.local.json` du projet) ou **Refuser** (motif facultatif).
  Le badge de l'onglet et l'alerte « attend ta réponse » se déclenchent.
- **Saisie** : Entrée envoie, Maj+Entrée va à la ligne, Maj+Tab change les droits,
  1 / 2 / 3 répondent à une autorisation, `@` propose les fichiers
  du projet, `/` les commandes de Claude Code, une image collée ou glissée
  s'ajoute au message, un fichier glissé depuis l'arbre insère `@chemin`.
  **Arrêter** (ou Échap) interrompt Claude ; un message écrit pendant qu'il
  travaille rejoint la **file de messages** et part quand il a fini.
- **Répondre en citant** : comme dans une messagerie, « Répondre » sur un message (le tien
  ou celui de Claude) le cite au-dessus de la saisie ; Claude le reçoit avec ta réponse. Si
  du texte est sélectionné dans le message, seul ce passage est cité.
- **Étiquettes sur les messages** : « Étiqueter » pose un ou plusieurs mots-clés
  (« important », « à revoir »…) sur un message ; ils s'affichent sous le message, et le
  volet « Étiquettes » liste les messages par étiquette et ramène à chacun.
- **Chercher dans le fil** : Ctrl+F ouvre une barre de recherche dans la conversation.
- **Aller en bas** (web) : le fil suit la réponse tant que tu restes en bas ; si tu remontes lire,
  un bouton rond apparaît en bas à droite pour y revenir d'un appui.
- **Messages enregistrés** : des textes que tu envoies souvent, communs à tous les projets
  ou propres au projet ; le menu ☆ de la saisie les insère, et `/` les propose aussi.
- **Compacter** : l'alerte de contexte lourd du chat a un bouton « Compacter » qui envoie
  `/compact`. Avec le réglage **Compacter automatiquement** (désactivé par défaut), CCS
  l'envoie tout seul au-delà du seuil, entre deux tours, et le dit dans le fil.
- **`/clear`** : une ligne « Nouvelle conversation » sépare les anciens messages, gardés
  lisibles mais grisés (Claude ne les voit plus). Une commande `/…` part toujours seule : une
  citation ou la sortie d'une commande `!` en attente restent pour le message suivant (sinon
  Claude Code n'y verrait que du texte).
- **Effacement automatique** (réglage `chat.auto_clear`, activé par défaut) : quand un sujet
  est vraiment fini (travail commité et publié, mémoire et feuille de route à jour), Claude
  lance `ccs chat clear` ; CCS envoie `/clear` dès la fin de son tour (jamais pendant qu'un
  sous-agent de fond tourne), et le séparateur dit « Sujet terminé : Claude a effacé la
  conversation ». Moins de contexte, donc moins de quota par message.
- **Avancement des sessions** (réglage `chat.progress`, activé par défaut) : Claude annonce
  où il en est avec `ccs chat avancement <tâche> <global> "<libellé>"` (pourcentages de 0 à
  100). La liste « En cours » affiche deux barres, « Tâche » et « Global », et le libellé ;
  sans annonce, la liste de tâches de Claude (TodoWrite) donne le % de la tâche. Relu toutes
  les 20 s tant qu'une session travaille.
- **Nouvelle version du serveur** (web) : une page restée ouverte pendant une mise à jour
  propose « Recharger », pour ne pas garder l'ancien code.
- **Commande `!`** : un message qui commence par `!` lance la commande dans le dossier du
  projet (elle ne part pas chez Claude). Sa sortie s'affiche dans une carte et s'ajoute en
  tête du prochain message envoyé à Claude.
- Un chat qui reste **30 minutes** au repos met son processus `claude` en veille
  (réglage `chat.idle_suspend_min`, 0 = jamais) ; il repart tout seul au message
  suivant, sur la même conversation. Rien n'est fermé : l'onglet, l'historique
  et la file restent.
- **Ouvrir cette conversation dans un terminal** (menu de l'onglet) : sortie de
  secours pour les commandes interactives de Claude Code ; « Revenir au chat »
  rouvre le chat ensuite. Les onglets **shell** restent de vrais terminaux.

## Fichiers et feuille de route d'un projet

Chaque onglet de session a, à gauche, deux pages : **Fichiers** et **Feuille de
route**. L'arbre montre le dossier du projet avec les marques git (`M`, `A`, `?`,
`D`) et se met à jour quand des fichiers changent. Un clic ouvre le fichier à
côté du chat : coloration, numéros de ligne, recherche (Ctrl+F), images, et pour
le Markdown une bascule **Source / Aperçu**. Ctrl+S enregistre. Quand Claude
modifie un fichier ouvert, il se recharge ; si tu avais des changements non
enregistrés, un bandeau te laisse choisir. « Voir le diff » sur une carte de
modification montre ce que Claude a changé. Deux dispositions (bouton de la
page Sessions) : **B**, arbre | chat | fichier (par défaut), ou **A**, arbre |
fichier | chat, comme VS Code. Les séparations se tirent à la souris ; Ctrl+B
replie l'arbre.

Dans la **version web**, le volet Fichiers sert aussi à gérer les fichiers du projet :

- **+ Fichier**, **+ Dossier** et **Envoyer** (un ou plusieurs fichiers du téléphone ou du PC)
  agissent à la racine du projet ;
- le bouton **⋯** d'un fichier propose Télécharger, Renommer et Supprimer ; celui d'un dossier
  propose d'y créer un fichier ou un dossier, d'y envoyer un fichier, de le télécharger en entier
  (.zip), de le renommer ou de le supprimer ;
- chaque fichier de l'arbre, et le fichier ouvert, a son bouton **⤓** pour le télécharger d'un appui ;
- **Copier** ou **Couper** dans le menu **⋯**, puis **Coller ici** sur le dossier de destination
  (ou le bouton **Coller** en haut) : copie ou déplace un fichier ou un dossier.

L'onglet **Fichiers** de la barre de navigation est un **gestionnaire de fichiers** : il parcourt
ton dossier personnel et les dossiers web du serveur (`/var/www`, `/srv`) avec les mêmes actions,
sans passer par un projet. Le bouton **Ajouter aux projets** (ou « Ajouter aux projets de CCS »
dans le menu **⋯** d'un dossier) met un dossier dans la liste des projets de CCS.

**Tous les appareils** : en haut de l'onglet, une puce par appareil — le serveur CCS et chaque PC
du réseau maillé où CCS est installé (grisé s'il est hors ligne). Choisir un PC ouvre ses dossiers
par une connexion à part, relayée par le serveur (SSH par le réseau maillé, Ricochet en secours),
sans changer la machine pilotée. Le dernier appareil choisi est gardé ; adresse
`#/fichiers/@<machine>/<chemin>`. Les téléphones n'ont pas de CCS : on n'y parcourt pas de
dossiers. Le trafic est chiffré de bout en bout (WireGuard, puis SSH ou TLS par-dessus).

Un transfert va jusqu'à 200 Mo. Une suppression demande toujours confirmation et elle est
définitive (pas de corbeille) ; le dossier du projet lui-même ne peut être ni renommé ni
supprimé d'ici.

La **feuille de route** lit le `ROADMAP.md` du projet : phases avec barre de
progression, tâches en cases à cocher. Un clic sur une case la coche dans le
fichier, en ne changeant que ce caractère. Le bouton ▶ d'une tâche propose **Faire
maintenant** (Claude la fait dans le chat) ou **Mettre dans la file de nuit**. Si Claude
finit son tour sans avoir coché la case, un bandeau « Tâche finie ? » propose de la cocher.

Le bouton « Changements de la session » ouvre le volet des **fichiers que Claude a modifiés**
depuis le début de la conversation, d'après les copies que Claude Code garde de chaque
fichier. Tu y vois le diff de chaque fichier, tu peux **annuler un fichier** ou **revenir à
avant un message**. Ces copies n'ont pas de format documenté : si Claude Code le change, le
volet n'offre plus rien et `ccs doctor` le signale (ligne « Historique des fichiers »).

## Release en un clic et page Projets

La page **Projets** (réservée au super-admin) liste les dépôts de `~/Work/perso`, `~/Work/pro` et
`~/Work/Mawena` : branche, fichiers modifiés, dernier tag, phase en cours, état du déploiement
(paquet installé comparé au dernier tag) et filtres « À publier », « Non commités », « En retard ».
Le bouton **Publier** ouvre un panneau : plan à blanc, version proposée d'après le CHANGELOG
(modifiable), puis journal en direct. La release tourne dans un processus détaché : redémarrer
`ccs-serveur` ne l'interrompt pas.

En ligne de commande : `ccs release [<dossier>] [--version x.y.z] [--sec]` (`--sec` = à blanc).
Étapes : vérifications, worktree détaché, CHANGELOG, tests, construction, fusion dans `main` et
`develop`, tag poussé et vérifié, `gh release create`, dépôt APT, déploiement. Arrêt à la première
erreur, rien n'est détruit. La recette d'un projet est `.ccs/release.toml` (clés `nom`, `version`,
`tests`, `construire`, `fichiers`, `apt`, `deployer`) ; celle de CCS en est l'exemple.

## Page Git

Une troisième page à gauche, **Git**, inspirée de GiGit :
elle montre la branche (avance / retard) et les changements en cours du dépôt du projet.

- **Indexer** un fichier, un bloc ou des lignes choisies ; **Tout indexer** ; annuler les
  modifications d'un fichier ou des lignes choisies (après confirmation) ; ajouter au
  `.gitignore`.
- **Commit** (Ctrl+Entrée), avec **Proposer** pour un message suggéré et « Modifier le dernier
  commit » (amend).
- **Fetch**, **Pull** et **Push** par la commande `git` de ton système (ta configuration, tes
  clés SSH et tes hooks comptent comme dans un terminal). Le **push forcé** est gardé : il
  demande confirmation et refuse d'écraser un commit distant que tu n'as pas vu.
- **git flow** : démarrer et finir une `feature`, une `release` ou un `hotfix` depuis le menu de
  la branche (grisé si git flow n'est pas installé).
- **Graphe des commits**, chargé par pages ; un clic ouvre le détail d'un commit (diff,
  parents). Avatars des auteurs d'après GitHub ou Gravatar, gardés en cache.
- **Trois dispositions** : A (changements puis graphe compact à gauche), B (changements à
  gauche, graphe en cartes dans l'onglet « Historique » à droite) et C (comme A avec le
  graphe en cartes, panneau de gauche élargi).

Réglages dans `settings.json` (`git`) : `layout` (`A`, `B` ou `C`), `fetch_minutes` (fetch
automatique, 5 par défaut, 0 = jamais) et `avatars` (faux : aucune image demandée sur le
réseau).

## Navigation et apparence

Six onglets en haut, comme la version web : **Accueil** (comptes, derniers événements,
planning et file de tâches), **Sessions**, **Réseau** (sous-onglets Réseau : appareils du réseau
maillé, machines, travaux distants, secours Ricochet ; Santé, les mêmes vérifications que `ccs sante` ; Son ; Clavier et Souris pour piloter un PC
Linux qui fait tourner `ccs-entree`), **Fichiers** (arbre d'un dossier et éditeur), **Jarvis**
(ouvre l'assistant vocal dans le navigateur) et **Analyse** (analyse et historique) ;
**Réglages** est dans le menu ☰. Raccourcis : Ctrl+1 à Ctrl+6 pour les onglets,
Ctrl+virgule pour les réglages. Le thème suit le système (ou clair, sombre au
choix) et chaque compte a **sa couleur**, reprise sur les cartes, les jauges, les
courbes et la barre du chat (Réglages → Apparence). Les anciens noms de page
(`comptes`, `planning`, `terminaux`, `historique`…) restent acceptés par
`claude-accounts app --page`.

## Terminal intégré et onglets de session

Reprendre une conversation ou démarrer une session l'ouvre **dans la fenêtre de
l'application**, dans un onglet de l'onglet Sessions : un chat pour Claude (voir
plus haut), un terminal pour un shell (« Terminal ici ») ou pour « Ouvrir cette
conversation dans un terminal ». Plusieurs sessions tiennent en onglets ; chaque onglet porte le titre de la conversation
et montre si Claude **travaille**, **attend ta réponse** ou s'est arrêté.

- **Ctrl+Maj+C / Ctrl+Maj+V** pour copier et coller (ou clic droit),
  **Ctrl+clic** sur un lien (adresse de connexion de Claude, par exemple),
  Ctrl+plus / Ctrl+moins pour la taille du texte ; police à chasse fixe du
  bureau, couleurs qui suivent le thème clair ou sombre.
- Quand Claude s'arrête, un bandeau propose **Reprendre** (la même
  conversation) ou **Fermer**. Fermer un onglet ou la fenêtre pendant qu'une
  session tourne demande confirmation : la conversation est enregistrée, tu
  pourras la reprendre.
- Une session déjà ouverte dans l'application se retrouve par **Afficher**
  depuis l'onglet Sessions. Le terminal externe reste
  disponible dans les menus « ⋮ », et « Terminal ici » ouvre un shell dans un
  onglet.
- **Reprise automatique après une limite** (avec `ccs integration on`) : quand
  une session d'un onglet est bloquée, CCS bascule sur un autre compte puis
  tape « continue » à ta place, une seule fois, dès que Claude attend une
  nouvelle demande — jamais si tu as écrit dans l'onglet entre-temps, ni
  pendant une pause. Interrupteur dans le menu « ⋮ » de la page Terminaux.
- **Côte à côte** (Ctrl+Maj+E) : deux sessions dans la même vue, séparation
  réglable.
- **Messages en attente** (Ctrl+Maj+M) : prépare la suite pendant que Claude
  travaille ; chaque message part quand il a fini son tour, un par tour.
- **Onglets rouverts** : au redémarrage de l'application, un bandeau propose de
  rouvrir les sessions de la dernière fois (conversations reprises avec leurs
  options et leurs messages en attente), ou c'est automatique si tu l'as
  choisi dans le menu « ⋮ ».

Le terminal intégré utilise VTE (`gir1.2-vte-3.91`, dépendance du paquet). S'il
manque, tout s'ouvre dans un terminal externe comme avant et l'onglet Sessions
indique la commande à lancer : `sudo apt install gir1.2-vte-3.91`.

## Renommer une conversation

« Renommer… » (onglet Sessions, menu d'un onglet du terminal, clic droit sur un onglet de la
version web)
ou `ccs title <identifiant> <titre>` donne un titre à une conversation, comme
`/rename` dans Claude Code : le titre est enregistré dans la conversation et
s'affiche partout, VS Code compris.

## Partager une conversation (lecture seule)

Dans la version web, « Partager » (en-tête du chat, menu ⋯ ou clic droit sur une conversation)
crée un lien `https://<serveur>/partage/<jeton>` valable 1 h, 24 h, 7 jours ou 30 jours, copié
dans le presse-papiers. Qui a le lien lit la conversation sans se connecter : messages seulement,
sans les outils, les chemins ni aucun accès au pont ; la page n'est ni indexée ni gardée en cache.
Réglages → « Liens de partage » liste les liens actifs ; « Révoquer » coupe un lien aussitôt.
Un lien expiré, révoqué ou inconnu renvoie une simple page 404.

## Modèles de chat

Dans la version web, la feuille « Nouvelle session » garde ses choix comme modèle :
**Enregistrer comme modèle** reprend le dossier, la machine, le compte, le fournisseur, le
modèle, l'effort et les droits, et demande un nom et un message de départ (facultatif). La liste
**Depuis un modèle**, en haut de la même feuille, ouvre le chat d'un clic et lui envoie le message
de départ. Les applis Android et iPhone proposent la même liste **Depuis un modèle** dans leur
feuille « Nouvelle session » (le crayon retouche le premier message avant de lancer ; un chat
lancé sur une autre machine la fait piloter avant de s'ouvrir), sans édition des modèles.
**Réglages > Modèles de chat** (web) sert à les renommer ou les supprimer. Les modèles sont
gardés sur le serveur (`~/.local/state/ccs/modeles-chat.json`), communs à tous les appareils ;
les applis y accèdent par les méthodes `templates.*` du pont (voir `docs/interfaces.md`).

## Historique des conversations

L'onglet **Sessions** (« Tous les projets » pour tout voir) et `ccs conversations` listent
**toutes** les conversations Claude Code du PC, comme la liste des conversations
passées de l'extension VS Code, mais tous projets confondus : titre (celui que
tu as donné, sinon le titre automatique de Claude Code, sinon ta première
demande), projet, origine (VS Code ou terminal), branche, nombre de demandes,
date. Recherche sans accents ni majuscules, filtres par projet et par origine,
groupes *Aujourd'hui*, *Hier*, *7 derniers jours*…

Un clic reprend la conversation **dans VS Code** (la fenêtre du projet s'ouvre et
l'extension Claude Code y rouvre la conversation) ou **dans l'application**
(`claude --resume` dans un onglet du terminal intégré ; un terminal externe reste
au menu « … »). Une conversation déjà ouverte ailleurs n'est pas relancée
une seconde fois. Si le projet a été **déplacé**, CCS propose le dossier du même
nom qu'il retrouve et, après confirmation, y copie le journal de la conversation
pour qu'elle reprenne depuis là (l'original reste en place).

**Aperçu…** (menu « ⋮ » d'une conversation ou d'une session) relit une
conversation sans la reprendre : tes demandes, les réponses de Claude, les
outils utilisés en une ligne. Tu peux la copier ou l'**exporter en Markdown** ; depuis le web, Android ou l'iPhone, le bouton « Exporter » donne aussi un **PDF**.
Chaque conversation affiche aussi son **coût** (« ≈ 3,40 $ », tokens au
survol) : tokens consommés (sous-agents compris) et ce qu'elle aurait coûté au
tarif de l'API. Ton abonnement ne facture pas au token : ce montant sert
seulement à comparer les conversations.

```bash
ccs conversations                 # les 30 dernières conversations, groupées par date
ccs conversations export csv      # recherche
ccs conversations -p Portail      # un projet
ccs resume 4f3a          # reprend ici (4 premiers caractères de l'identifiant)
ccs resume 4f3a --vscode # ou dans VS Code
ccs title 4f3a Export CSV des prêts   # renomme la conversation
ccs preview 4f3a | less  # relit la conversation (Markdown, coût en en-tête)
ccs export 4f3a          # l'enregistre en Markdown (<titre>.md ici)
```

## Journal des bascules

Pourquoi CCS a-t-il changé de compte ? L'onglet **Historique** (et
`ccs log`) raconte chaque bascule, groupée par jour, avec sa raison en
clair :

```
Aujourd'hui
  16:40    boulot → perso  Bascule après un blocage (limite atteinte dans Portail)
  14:02    perso → boulot  Bascule automatique avant la coupure (perso à 98 %)
  11:30    boulot → perso  Bascule anticipée de l'orchestrateur : perso allait perdre 42 % de quota dans 35 min
  09:15  ✗ perso → boulot  Échec de la bascule manuelle vers boulot : …
```

Bascules automatiques, anticipées par l'orchestrateur, après un blocage (avec
le projet de la session bloquée), manuelles (et d'où elles viennent :
application, icône, notification, commande `ccs`, raccourci clavier, nouvelle
session, compte du projet), échecs, limites atteintes sans bascule et
démarrages de fenêtre. Filtre 7 jours, 30 jours ou tout ; aussi « Journal des
bascules » dans le menu de l'icône.

## Vocal : dicter et écouter les réponses

Sur toutes les interfaces, un **micro** dans la saisie dicte le message : le texte
s'écrit dans la saisie, tu relis puis tu envoies. **« Lire »** sur une réponse de
Claude la lit à voix haute (sans le code ni les adresses) ; un second appui arrête.
Le réglage **« Lire les réponses à voix haute »** lit chaque réponse à la fin du
tour de Claude.

| Interface | Dictée | Lecture | Réglage |
|---|---|---|---|
| Web | reconnaissance du navigateur (Chrome, Edge, Safari ; pas Firefox) | voix du système | Réglages → Voix (gardé dans le navigateur) |
| Bureau | Whisper en local (`pip install --user faster-whisper` ; modèle `small` téléchargé à la première dictée, `CCS_WHISPER_MODEL` pour en changer) | speech-dispatcher (`spd-say`) | Réglages → Chat et fichiers (`chat.read_aloud`) |
| Android | reconnaissance vocale du téléphone | voix française d'Android | Réglages → Vocal |
| iPhone | reconnaissance d'iOS (autorisations micro et reconnaissance) | voix française d'iOS | Réglages → Voix |

**Voix ElevenLabs (Android, facultative).** Le réglage **« Voix ElevenLabs »** (Réglages →
Vocal) fait lire les réponses, sur appui de « Lire » seulement, par une voix ElevenLabs
plus naturelle. La synthèse se fait sur le pont CCS (modèle `eleven_flash_v2_5`, un
demi-crédit par caractère) : la clé reste sur le serveur et n'entre jamais dans l'appli.
La lecture automatique de chaque réponse garde la voix d'Android. L'appli revient aussi à
la voix d'Android hors ligne, si le pont n'a pas de clé ou si le quota du mois tombe sous
5 000 crédits. Configuration sur la machine du pont :

- clé : fichier `~/.config/elevenlabs/cle` (droits `0600`) ou variable `CCS_ELEVENLABS_KEY` ;
- voix : fichier `~/.config/elevenlabs/voix` ou variable `CCS_ELEVENLABS_VOICE` (identifiant
  ElevenLabs ; Sarah par défaut) ;
- les sons produits sont gardés un jour dans un cache privé : relire une réponse ne coûte rien.

Au bureau, le bouton micro n'apparaît que si `faster-whisper` et un outil
d'enregistrement (`pw-record`, `parecord` ou `arecord`) sont présents ; rien ne
quitte la machine.

**Parler à Jarvis depuis un chat (web).** Le bouton « vagues » à côté du micro ouvre Jarvis dans un panneau
au-dessus de la saisie : il écoute tout de suite et sait de quelle session tu parles (« qu'est-ce qu'il a
fait ? », « dis-lui de lancer les tests », « réponds oui »). La fin du travail confié est annoncée à voix
haute. Le chat reste utilisable pendant ce temps ; « Ouvrir en grand » continue la conversation dans l'onglet
Jarvis, « Fermer » l'arrête. Il faut être connecté à mawena.cloud, comme pour l'onglet.

**Conversation vocale (iPhone, Android).** Le bouton « vagues » ouvre un écran plein cadre pour parler sans
toucher au clavier : le message part après un silence, la réponse est lue à voix haute puis l'écoute reprend.
Appuie sur la bulle pour couper la parole. La réponse est lue avec une voix neuronale gratuite fournie par le
pont, phrase par phrase pendant qu'elle s'écrit (edge-tts, `CCS_EDGE_VOICE` pour en changer, `CCS_EDGE=0` pour
la couper) ; si elle est injoignable, ElevenLabs puis la voix du système prennent le relais.

## Commandes root sans terminal

Claude (ou toi) lance une commande root par CCS, sans rester bloqué sur une invite de `sudo` :

```bash
ccs root -- apt install ripgrep
ccs root status       # mot de passe gardé ? combien de temps encore ?
ccs root forget    # l'effacer tout de suite
```

- Si CCS n'a pas le mot de passe, une fenêtre le demande sur **tous tes appareils** connectés :
  version web, application de bureau, TUI, Android, iPhone. Une notification ntfy prévient
  (sans aucun secret) ; la toucher ouvre la fenêtre dans l'appli, sur la bonne machine. Le premier
  appareil qui répond l'emporte, les autres fenêtres se ferment. « Refuser » abandonne la commande.
- Le mot de passe est vérifié par `sudo`, puis gardé **pour toujours, chiffré** (AES-256-GCM) par
  le pont de la machine : clé dans `~/.config/ccs/root.key`, chiffré dans
  `~/.local/state/ccs/root.vault` (0600 tous les deux, dossiers séparés), lié à la machine
  (`/etc/machine-id`) et au compte. Il survit aux redémarrages ; relu, il est revérifié par `sudo`
  avant le premier usage (redemandé s'il a changé). Jamais en clair sur disque ni dans un journal.
  Limite : un programme lancé sous ton compte peut lire la clé ; le chiffrement protège le disque,
  les sauvegardes et les copies. 3 essais par demande ; une demande sans réponse abandonne après
  5 minutes.
- Chaque commande root est signalée sur tes appareils, avec un bouton « Révoquer » qui efface le
  mot de passe et le coffre (`ccs root forget` aussi).
- Chaque machine (VPS, PC…) garde son propre mot de passe. Les chats lancés par CCS ont
  `SUDO_ASKPASS` : `sudo -A` y marche aussi, mais `ccs root` reste préférable (chaque commande
  y est signalée).

## Coffre-fort de secrets

Un coffre chiffré par compte pour ranger mots de passe root des machines, identifiants de sites,
jetons… CCS et les sessions Claude s'en servent **sans que le secret passe par le chat**.

```sh
ccs coffre ajouter root@vps --type root          # la valeur est demandée, jamais en argument
ccs coffre ajouter facebook --type identifiants --identifiant moi@exemple.org
ccs coffre lister                                # noms, types, derniers usages (jamais les valeurs)
ccs coffre lancer --env MDP=facebook -- ./script.sh   # le secret entre dans l'environnement
ccs coffre lancer --stdin root@pc-salon -- ssh pc-salon sudo -S true
ccs coffre demander github.com --type jeton --note "publier"   # valeur saisie sur un appareil, puis rangée
ccs coffre journal                               # qui a utilisé quoi, quand
ccs coffre fermer
```

- Chiffré par AES-256-GCM avec une clé tirée du **mot de passe maître** (Scrypt) ; fichier
  `~/.local/state/ccs/coffre.vault` (0600). Le mot de passe maître n'est enregistré nulle part.
- Ouvert depuis la page « Coffre » de l'application (ou la fenêtre qui s'affiche quand une commande
  en a besoin), puis gardé en mémoire 1 h. Chaque usage par une commande est signalé sur le
  téléphone avec un bouton « Révoquer » qui referme le coffre.
- `ccs root` s'en sert tout seul : si le coffre est ouvert et contient `root@<machine>`, le mot
  de passe root n'est plus demandé.
- **Entrée absente** : `lancer` et `remplir` la demandent aux appareils connectés (commande, machine et
  motif affichés, 5 min pour répondre ou refuser), puis la rangent. La valeur ne passe ni par le chat,
  ni par les journaux, les avis ou les arguments. Les mots de passe root restent demandés par `ccs root`.
- **Coffre d'une autre machine** (réseau maillé) : `ccs coffre lancer --depuis vps …` prend les
  secrets dans le coffre ouvert du VPS, par SSH. Réglage `coffre.distant` (par exemple `vps` sur
  pc-salon) : `ccs root` y cherche `root@<machine>` quand le coffre local ne l'a pas. La valeur
  `lp-work` est ignorée.
- **Connexion à un site** dans le navigateur de test : `ccs coffre remplir facebook --cdp 9222`
  remplit l'identifiant et le mot de passe de l'onglet ouvert (Chrome lancé avec
  `--remote-debugging-port=9222`) ; la valeur est tapée, jamais injectée dans du script.
- Les applis Android et iPhone ont leur propre écran « Coffre » (ouvrir, lister, voir 10 s, copier,
  ajouter, journal, fermer).

## Tâches récurrentes

Une tâche à heure fixe peut se répéter : `ccs task add "Fais la revue du jour" --when 08:00 --repeat daily`,
ou seulement certains jours avec `--repeat lun,mer,ven` (`mon,wed,fri` et `0,2,4` marchent aussi).
À la fin de chaque passage, réussi ou non, la tâche revient en file pour l'occurrence suivante. La
liste montre le dernier passage (état, durée, coût), `ccs task show` le journal du dernier passage,
et `ccs task cancel` arrête la répétition. La version web et l'application proposent le même choix
(une fois, chaque jour, certains jours) dès qu'une heure est donnée.

## Codex (ChatGPT) comme moteur de chat

Un chat CCS peut tourner sur **Codex** (OpenAI) au lieu de Claude : choisir le fournisseur
« Codex (ChatGPT) » à la création du chat (web, Android, iPhone, Windows, bureau), puis le
modèle (GPT-6.3 Astra par défaut, GPT-6.2 Sol, GPT-6 Luna…). L'abonnement ChatGPT (Plus, Pro,
Team) paie : pas de clé d'API, coût affiché 0 $, jetons comptés.

Connexion : `codex login` (ou `codex login --device-auth`) sur une machine ; `ccs sync` copie
`~/.codex/auth.json` sur les autres.

Ce qui change par rapport à Claude :

| | Claude | Codex |
|---|---|---|
| Processus | un `claude -p` vit entre les messages | un `codex exec --json` par message (`resume` ensuite) |
| Autorisations | demandées outil par outil | bac à sable : « Demander » et « Plan » = lecture seule, « Modifications acceptées » = écriture dans le projet, « Tout autoriser » = sans bac à sable |
| Message pendant un tour | lu par Claude en cours de route | attend la fin du tour |
| Effort | low à max, ultracode | low à max ; ultracode = « ultra » (délégation automatique) |

Le moteur ne change pas en cours de conversation (les fils Claude et Codex sont incompatibles).

## IA locale directe (sans Claude Code)

Le fournisseur « IA locale directe » envoie les messages tels quels à **Ollama** (`127.0.0.1:11434`),
sur la machine choisie à la création du chat. Rien d'autre n'est envoyé : un petit modèle répond
presque tout de suite, là où Claude Code lui fait d'abord lire ses consignes et ses outils.

- Les modèles proposés sont ceux qu'Ollama a installés sur cette machine (`ollama pull <modèle>`
  pour en ajouter). Sans Ollama, le chat le dit et garde le message.
- Aucun outil : le modèle ne lit pas de fichier et ne lance pas de commande.
- L'historique est tenu par CCS (`direct/<id>.jsonl` dans son dossier de données) : liste, recherche
  et reprise comme les autres conversations. `/clear` repart à vide ; `/compact` n'existe pas ici.
- Jamais pris par la chaîne de secours. Ollama n'est pas ouvert au réseau : depuis un téléphone,
  ouvrir le chat sur la machine qui a le modèle.
- Essai : `ccs provider test direct`.

## Autres fournisseurs de modèles (OpenRouter, DeepSeek…)

Claude Code peut tourner sur un autre service que Claude, pour des modèles ouverts moins filtrés
ou moins chers. CCS le lance avec `claude --settings '<json>' --model <id>` : adresse du service
(`ANTHROPIC_BASE_URL`), même modèle derrière opus, sonnet, haiku et les sous-agents, et
`apiKeyHelper` qui lit la clé dans son fichier. La clé n'apparaît jamais dans la ligne de commande.
Les comptes Claude ne sont pas concernés (pas de bascule ni de quota pour ces sessions).

```sh
ccs provider                      # fournisseurs connus et état de leur clé
ccs provider key openrouter       # enregistre la clé (sans écho) dans ~/.config/openrouter/cle, droits 600
ccs provider test openrouter      # envoie « ok » au modèle par défaut (quelques jetons)
ccs provider models openrouter glm   # catalogue du moment, filtré (« free » : gratuits)
ccs task add "…" --provider openrouter --model x-ai/grok-4.7
```

Dans l'appli (Nouvelle session) et sur le web (nouvelle session, options du chat), choisir le
fournisseur puis le modèle. Un fournisseur sans clé est signalé et refusé avant le lancement.

Préréglages (modèles avec appel d'outils, indispensable à Claude Code ; prix du 24/11/2026,
$ par million de jetons entrée/sortie) :

| Fournisseur | Modèles | Clé |
|---|---|---|
| `openrouter` (compatible Anthropic) | DeepSeek V4.1 Flash 1017 `:floor` (défaut, le moins cher : hébergeur le moins cher choisi par OpenRouter, ~0,03-0,05/0,10-0,50 avec cache), GLM 5.3 (~1,40/4,40 selon l'hébergeur), Grok 4.7 (2/6), Kimi K3.1 Pro, Qwen3 Coder Next… | `~/.config/openrouter/cle` |
| `deepseek` (API directe compatible Anthropic) | `deepseek-flash` (0,30/1,20, -50 % en heures creuses), `deepseek-v4-pro` | `~/.config/deepseek/cle` |
| `venice` (compatible OpenAI, par le proxy intégré) | `deepseek-v4-1-flash-1017-uncensored` (défaut), `qwen-3-6-plus`, `glm-5-3-flash-uncensored`, `venice-uncensored-1-2`, `olafangensan-glm-4.7-flash-heretic` (non censuré le moins cher, 0,07/0,40 $) | `~/.config/venice/cle` |

Budget : plafonner la clé chez le fournisseur (sur OpenRouter, « limit » de la clé, par exemple
50 $). Claude Code réserve 32 000 jetons de sortie par requête : avec très peu de crédit, une
requête peut être refusée (402) ; `ccs provider test` se limite à 256.

Ajouter ou modifier un fournisseur : `~/.config/ccs/providers.json`, par exemple

```json
{"ollama": {"label": "Ollama", "base_url": "http://100.64.0.5:11434", "key_file": null,
            "models": [["Qwen3 Coder 30B", "qwen3-coder:30b"]]},
 "openrouter": {"default_model": "x-ai/grok-4.7"}}
```

`key_file` null : service sans clé. Le service doit parler l'API Anthropic (`/v1/messages`),
ou, avec `"api": "openai"`, l'API OpenAI (`/chat/completions`, `base_url` sans `/chat/completions`) ;
`extra_body` ajoute des champs à chaque requête (Venice : `venice_parameters`).

Services compatibles OpenAI (Venice…) : CCS lance à la demande un petit proxy local
(`ccs_app/openai_proxy.py`, sans dépendance) sur `127.0.0.1:47447` (variable
`CCS_OPENAI_PROXY_PORT`), qui traduit `/v1/messages` en `/chat/completions` (outils et streaming
compris). La clé n'est jamais lue par le proxy : Claude l'envoie, le proxy la transmet. Il s'arrête
seul 90 s après la dernière session qui l'utilise. `ccs provider proxy` : état ;
`ccs provider proxy stop` : l'arrêter. Journal : `~/.cache/ccs/openai-proxy.log`.

Dépenses : `ccs provider depenses [jours]` (journal `~/.local/state/ccs/depenses-api.jsonl`),
`ccs provider budget <nom> [dollars]` (plafond du jour, Venice 3 $) et
`ccs provider budget-session <nom> [dollars]` (plafond par session, Venice 1 $) ; 0 enlève le
plafond. Au-delà le proxy refuse (402) ; une alerte part au téléphone à 80 %. Le web affiche le
coût de chaque session, le total du jour et le crédit restant de
Venice et d'OpenRouter (relu toutes les 10 min). Pour économiser : cache par session, raisonnement bas,
sortie plafonnée à 8 000 jetons, petit modèle pour les appels annexes, compactage à 60 000 jetons,
outils lourds et connecteurs MCP de claude.ai coupés.

### Profil « API Anthropic » (sans session)

Le fournisseur `api` utilise l'API Anthropic directe (vrais modèles Claude, facturés à l'usage ou
sur les crédits API de l'organisation). Clé à créer sur console.anthropic.com, puis
`ccs provider key api` (fichier `~/.config/anthropic/cle`, droits 600).

La clé se gère comme un profil, depuis la carte « API Anthropic » sous les comptes (web, bureau,
Android, iPhone) : coller une clé (`sk-ant-…`) pour l'ajouter ou la remplacer, « Tester la clé »
(une requête d'un seul jeton), lien vers la Console, « Supprimer ». Seuls les 4 derniers
caractères de la clé sont affichés. Méthodes du pont : `apikey.state`, `apikey.set`,
`apikey.test`, `apikey.remove`.

Ce profil n'a pas de session : il entre dans la bascule habituelle. Quand une conversation web
atteint la limite et qu'aucun compte Claude n'est libre, CCS la passe d'office sur l'API (si une
clé est enregistrée) et la relance ; dès qu'un compte à session se libère (contrôle chaque minute),
elle revient dessus. Sans clé, CCS attend la levée de la limite comme avant.

### Secours gratuit quand l'abonnement est plein

Avant l'API payante, CCS essaie toutes les IA gratuites connues, de la plus performante à la
moins performante, dans l'ordre de `limit_resume.fallback_chain`. Sans réglage, la chaîne par
défaut est :

| Rang | Maillon | Modèle | Clé gratuite |
|---|---|---|---|
| 0 | `codex` | Codex (abonnement ChatGPT, déjà payé) | `codex login` (pas de clé) |
| 1 | `gemini-hydrogen` | Gemini 4 Hydrogen | aistudio.google.com/apikey |
| 2 | `nim-kimi` | Kimi K3.1 Pro (NVIDIA NIM) | build.nvidia.com/settings/api-keys |
| 3 | `gemini` | Gemini (modèle par défaut) | même clé que Gemini |
| 4 | `openrouter-free` | Muse Ember 1.1 `:free` | openrouter.ai/settings/keys |
| 5 | `freemodel` | Claude Haiku 5.5 (FreeModel, 1 M de jetons/mois) | freemodel.in/dashboard |
| 6 | `nim-glm` | GLM 5.3 Flash (NIM) | même clé que NIM |
| 7 | `nim-minimax` | MiniMax M3.1 Flash (NIM) | même clé que NIM |
| 8 | `nim-mistral` | Mistral Large 4 (NIM) | même clé que NIM |
| 9 | `gemini-36` | Gemini 3.6 Flash | même clé que Gemini |
| 10 | `openrouter-nemotron` | Nemotron 3 Ultra `:free` | même clé qu'OpenRouter |
| 11 | `zai` | GLM 4.7 Flash (Z.ai, API Anthropic) | z.ai/manage-apikey/apikey-list |
| 12 | `groq` | Groq (8 000 jetons/min) | console.groq.com/keys |
| — | `api` | API Anthropic, facturée à l'usage | console.anthropic.com/settings/keys |

Non censuré : aucune offre gratuite sérieuse ne l'est (12/2026). Peu filtré et presque gratuit :
`mistral` (sans modération par défaut, payant à l'usage depuis 12/2026) ; vraiment non censuré : `venice` avec
`--model olafangensan-glm-4.7-flash-heretic` coûte quelques centimes par jour.

Seuls les maillons dont la clé est enregistrée comptent ; quatre clés gratuites (Gemini, NVIDIA,
OpenRouter, Z.ai) suffisent pour la plupart d'entre eux :

```
ccs provider key gemini            # puis nim-kimi, openrouter-free, zai, groq (~/.config/<nom>/cle)
ccs provider chain                 # état de chaque maillon, et l'adresse où créer la clé qui manque
ccs provider chain reset           # revenir à l'ordre recommandé
```

Quand le quota gratuit d'un maillon est épuisé (erreur 429 du service), il est noté jusqu'à son
renouvellement (`~/.local/state/ccs/free_quota.json`) et la conversation est relancée sur le maillon
suivant ; le message indique « gratuit » ou « facturé à l'usage ». Dès qu'un compte Claude se libère,
la conversation revient sur l'abonnement, quel que soit le maillon. Groq gratuit limite une requête
à 8 000 jetons par minute : une conversation plus longue le fait sauter pour la journée.

**Codex en premier.** Un fil Claude ne se reprend pas chez Codex : quand Codex est connecté (`codex
login`, partagé par `ccs sync`) et que tous les comptes Claude sont pleins, le pont ouvre un nouveau
fil Codex et lui envoie le contexte récent de la conversation Claude (messages et outils, 16 000
caractères au plus) avec la consigne de continuer. Le fil affiche « Reprise sur Codex avec le
contexte de la conversation Claude ». Dès qu'un compte Claude se libère (ou au bouton « Revenir sur
le compte »), la conversation Claude d'origine est rouverte et son prochain message commence par le
résumé de ce que Codex a fait entre-temps. Les deux restent dans le même chat, sur tous les clients.

Ancien réglage `"fallback": "api"` toujours accepté. Dans le web, **Réglages > Secours quand Claude
est plein** règle la même chaîne (ordre, état, « Remettre à prêt », clé d'une IA gratuite,
« Créer une clé », « Ordre recommandé ») ; les applis Android et iPhone aussi.

## Raccourcis clavier

Des raccourcis **globaux**, qui marchent même application fermée, tous
désactivés au départ : **Réglages → Raccourcis clavier**, ou
`ccs shortcuts on`.

| Action | Raccourci | Commande |
|---|---|---|
| Ouvrir CCS | Super+Alt+C | `claude-accounts app` |
| Afficher les sessions | Super+Alt+V | `claude-accounts app --page sessions` |
| Nouvelle session | Super+Alt+N | `claude-accounts app --new-session` |
| Basculer sur le compte suivant | Super+Alt+B | `ccs next --notify` |
| Basculer sur le meilleur compte | Super+Alt+M | `ccs best --notify` |
| Pause 1 h | Super+Alt+P | `ccs pause 1h --notify` |
| Reprendre (lever la pause) | Super+Alt+R | `ccs pause off --notify` |
| Ne pas déranger 1 h | Super+Alt+D | `ccs quiet 1h --notify` |

Dans la fenêtre : Ctrl+1 à Ctrl+3 (onglets), Ctrl+virgule (réglages), Ctrl+B
(replie l'arbre des fichiers), Ctrl+S (enregistre le fichier ouvert), Ctrl+F
(cherche dans le fichier), Ctrl+Maj+E (côte à côte), Ctrl+Maj+M (messages en attente).

Sans terminal pour le lire, le résultat s'affiche en notification passagère
(« Bascule sur boulot », « Déjà sur perso », « Pause jusqu'à 14:00 »,
« Bascule impossible »…) : c'est l'option `--notifier`. « Modifier » change la
combinaison (ou
`ccs shortcuts set suivant Super+Alt+B`) ; une combinaison déjà prise par le
bureau ou par un autre raccourci est signalée. Ce sont des raccourcis
personnalisés de GNOME (Paramètres › Clavier › Raccourcis personnalisés) : CCS
ne touche qu'aux siens, jamais aux tiens. Sur un autre bureau, CCS affiche les
commandes, à associer toi-même à un raccourci. Des raccourcis activés avec une
version précédente (sans `--notifier`) sont signalés « à mettre à jour » :
bouton **Mettre à jour les commandes** des Réglages, ou `ccs shortcuts on`.

## Bilan de santé

Quelque chose ne marche pas ? `ccs doctor` (ou « Bilan de santé… » dans le menu
☰ de l'application) vérifie le service et ses relevés, la version installée et
celle qui tourne, l'extension et l'icône de la barre du haut, l'intégration
dans Claude Code, la connexion de chaque compte, `claude`, `jq` et le terminal
intégré. Pour chaque problème, il donne **la commande à copier** ; il ne
l'exécute jamais à ta place. Code de sortie : 0 si tout va bien, 1 au moindre
avertissement. L'application fait le bilan à chaque ouverture et affiche un
bandeau « Un problème a été détecté… — Voir le bilan » en cas d'erreur.

## Fonctionnalités

| | |
|---|---|
| **Profils** | Un profil par compte claude.ai. Bascule instantanée ; réglages, historique, plugins et serveurs MCP restent communs. |
| **Usage de tous les comptes** | Session de 5 h et limites hebdomadaires de chaque compte, sans basculer. |
| **Prévisions** | Fin de session estimée au rythme actuel, fin de semaine prévue au rythme moyen de la semaine, marge sur le rythme de la semaine, budget par jour, capacité restante tous comptes confondus. |
| **Meilleur compte** | Recommandation expliquée : d'abord le quota qui expire le plus tôt, les comptes en réserve en dernier. |
| **Bascule automatique** | À 98 % (réglable) ou si le prochain relevé dépasserait 100 %, vers un compte sous 80 % aux données fraîches. Pas de va-et-vient, bascule manuelle récente respectée. |
| **Orchestrateur** | Enchaînement et décalage des fenêtres, quota qui expire d'abord, réserve hebdomadaire (voir plus haut). |
| **Pause** | Bascule automatique et orchestrateur suspendus 1 h, 4 h, jusqu'à la prochaine plage horaire ou jusqu'à reprise ; levée automatique. |
| **Alertes** | 80 % et 95 % (avec un bouton « Basculer sur … »), fin de session imminente, semaine épuisée dans 2 jours ou moins, bascule effectuée, tous comptes épuisés, compte réinitialisé, connexion expirée, session terminée ou en attente (avec un rappel après 10 min), pause terminée, nouvelle version, conseil de modèle près des limites, bilan de la semaine. Une fois par seuil et par fenêtre. |
| **Conseils** | Conseiller de formule (combinaison Pro / Max / Ultra la moins chère pour ton usage, équivalent API), conseil de modèle près des limites, bilan de la semaine. |
| **Rapport mensuel** | Le mois civil : comptes, activité, tokens, équivalent API, modèles, projets, évolution et tendance ; carte Analyse, notification le 1er du mois, `ccs month`. |
| **Meilleur moment** | Quand lancer une grosse tâche : fenêtres de 5 h disponibles par heure de départ, alternatives, frise des 24 h (section Planning de l'Accueil, `ccs best-time`). |
| **Ne pas déranger** | Plage de silence et silence temporaire : notifications retenues puis résumées en une seule ; les sessions qui attendent et les blocages passent toujours. |
| **Mise à jour en un clic** | Bouton « Installer » du bandeau : téléchargement, SHA-256, `pkexec`, redémarrage de l'application. |
| **Intégration Claude Code** | Ligne d'état dans chaque session, bascule automatique quand une session est bloquée. |
| **Sessions** | Un onglet « Toutes les sessions » : projets à gauche, sessions ouvertes et conversations du projet à droite ; consommation, reprise, nouvelle session (dossier, compte, modèle, permissions), terminal / dossier du projet. |
| **Compte par projet** | Un compte préféré par dossier (sous-dossiers compris), bascule proposée à l'ouverture d'une session, compte présélectionné dans « Nouvelle session ». |
| **Chat graphique** | Les sessions Claude dans des chats : réponses en Markdown, cartes d'actions repliables, demandes d'autorisation (Autoriser / Toujours / Refuser), barre modèle / effort / ultracode / droits, `@` fichiers, `/` commandes, images, file de messages, bouton Arrêter, mise en veille après 30 min, « Ouvrir dans un terminal ». |
| **Panneau Fichiers** | Arbre du projet avec marques git, fichiers ouverts à côté du chat (coloration, aperçu Markdown, édition Ctrl+S, diff des modifications de Claude, conflits signalés), dispositions A et B, volets redimensionnables, Ctrl+B. |
| **Feuille de route** | Le `ROADMAP.md` du projet dans l'onglet de session : phases, barres de progression, cases cliquables ; la case que Claude coche s'allume. |
| **Terminal intégré** | Onglets shell (VTE) et sortie de secours des chats ; deux sessions côte à côte, messages en attente, onglets rouverts au redémarrage (chats compris), reprise après une limite (aussi quand `claude` est lancé à la main dans un onglet shell), copier/coller, liens, confirmation avant fermeture. |
| **Conversations** | Historique de toutes les conversations du PC (onglet Sessions), recherche, aperçu, export Markdown, coût, reprise dans l'application, VS Code ou un terminal externe, renommage, projets déplacés. |
| **Recherche globale** | Un seul champ (web, Android, iPhone, bureau) pour les conversations, les fichiers des projets (noms et contenu) et les tâches, sur toutes les machines. `.env`, clés et jetons ne sont jamais lus. |
| **Journal des actions** | Bascules, synchronisations, commandes root, coffre et tâches, avec leur résultat, sans aucun secret (page Journal du web, des téléphones et du bureau, `ccs journal`). |
| **Journal des bascules** | Chaque changement de compte avec sa raison en clair, groupé par jour (partie Historique de l'onglet Analyse, `ccs log`). |
| **Raccourcis clavier** | Raccourcis globaux GNOME, même application fermée : ouvrir, sessions, nouvelle session, compte suivant ou meilleur, pause. |
| **Analyse** | Où part l'usage : par projet, modèle, heure et compte, avec des conseils concrets ; gros consommateurs (conversations et cause probable) ; bilan de la semaine et conseiller de formule. |
| **Tokens de chaque réponse** | Sous chaque réponse d'un chat : tokens lus, écrits, produits et coût du tour ; indicateur de contexte coloré ; à l'expiration du cache (5 min ou 1 h), note « Cache expiré » avec Compacter / Nouvelle session et confirmation avant d'envoyer. Bureau, web, Android, iPhone, TUI. |
| **File de tâches** | Des tâches pour Claude quand tu n'es pas là : « dès qu'il y a du quota », « cette nuit » ou à une heure. Exécutées sans fenêtre, une à la fois, par la file de Gagarine quand elle existe ; reprise après une limite ; notification à la fin (section Planning de l'Accueil, `ccs task`). |
| **Notifications sur le téléphone** | Optionnel, désactivé par défaut : via ntfy, le nom du projet et l'état (session qui attend, tâche finie, bascule, comptes épuisés), jamais le contenu ; lien et QR code dans les Réglages, `ccs phone`. Une demande d'autorisation du chat porte les boutons **Autoriser** et **Refuser** (réponse signée, à usage unique, valable 10 min). |
| **Archive des conversations** | Claude Code efface les conversations de plus de 30 jours : CCS en garde une copie compressée, cherchable, avec aperçu, export et reprise comme les autres. |
| **Fiche « où j'en étais »** | En un coup d'œil : dernière demande, début de la dernière réponse, fichiers modifiés, liste de tâches, branche, compte. Lue dans le journal, sans appeler Claude (`ccs recap <id>`, aperçu d'une conversation). |
| **Sauvegarde chiffrée** | Comptes (jetons compris), réglages, comptes par projet et budgets dans un seul fichier chiffré par gpg ; restauration avec confirmation (Réglages, `ccs backup`, `ccs restore`). |
| **Mémoire des sessions** | RAM de chaque session ouverte, total, sessions inactives, bouton « Fermer » avec confirmation ; rien n'est jamais fermé tout seul (onglet Sessions, `ccs sessions`). |
| **Alerte de contexte lourd** | Une notification par session quand son contexte dépasse 150 000 tokens (réglable), avec le coût d'un message ; badge dans l'onglet Sessions et la ligne d'état. **Compactage automatique** des chats au-delà du seuil (activé par défaut, désactivable). |
| **Budget par projet** | Un budget hebdomadaire en équivalent dollars par projet, alertes à 80 % et 100 % ; ne bloque jamais rien (onglet Analyse, `ccs budget`). |
| **Bilan de santé** | `ccs doctor` : service, versions, barre du haut, intégration, comptes, Claude Code, terminal ; une commande à copier par problème. |
| **CCS sur un serveur** | Paquet `ccs-serveur` : version web pour le téléphone (`https://ccs.mawena.cloud`), `ccs tui` dans le terminal, bureau GTK connecté ; connexion par compte Ubuntu et double authentification (TOTP), appareil retenu 30 jours (voir plus haut). |
| **Page Git** | Indexation par fichier, bloc ou ligne, commit et amend, fetch / pull / push (forcé avec garde), git flow, graphe des commits, trois dispositions (voir plus haut). |
| **Changements de la session** | Les fichiers que Claude a modifiés, diff, annulation d'un fichier, retour à avant un message ; « Faire une tâche » depuis la feuille de route. |
| **Application** | « CCS » (GTK 4 / libadwaita) : trois onglets (Accueil, Sessions, Analyse), Réglages dans le menu ☰ ; thème clair ou sombre, couleur par compte. |
| **Icône dans la barre du haut** | Jauge du compte actif (vert / orange / rouge, ⏸ en pause) ; au clic : comptes, recharges, prévisions, sessions, interrupteurs, pause, nouvelle version, journal des bascules, bilan de la semaine. |
| **Service** | Unité systemd utilisateur : relevé toutes les 5 min, toutes les minutes près des limites ; avec l'orchestrateur, réveil précis aux fins de fenêtre ; nouvelle version cherchée une fois par jour. |

## CCS sur un serveur (VPS)

CCS peut tourner sur un serveur pour piloter Claude Code sans être devant le PC :

- **depuis le téléphone ou n'importe quel navigateur** : `https://ccs.mawena.cloud` (version web, installable sur l'écran d'accueil) ; elle fait presque tout ce que fait le bureau (voir plus bas) ;
- **depuis un terminal** : `ccs tui`, par SSH sur le serveur, ou `ccs tui --server <nom>` depuis un autre poste ;
- **depuis l'application GTK du bureau**, connectée aux projets du serveur.

Le même chat, les mêmes sessions : on les retrouve d'un écran à l'autre.

### Ce que fait la version web

Sur ordinateur, la navigation passe par une barre latérale qui se replie en icônes. Sur
téléphone, c'est une barre flottante en bas (Accueil, Sessions, Fichiers, Réseau, « Plus »).
La **palette de commandes** (Ctrl K, Cmd K ou « / ») mène à toute page, à tout chat en cours
ou à une recherche dans les conversations.

Elle est pensée pour le téléphone (chat en plein écran, bouton Retour du téléphone qui
revient d'un chat à la liste, confirmations par cartes, messages brefs en bas) et couvre les
mêmes fonctions que le bureau :

- **Accueil** : sessions de toutes les machines (celles qui attendent d'abord), journée (rendez-vous,
  rappels), messages à lire triés par Jarvis, machines, bouton « Parler à Jarvis ».
- **Comptes** : comptes avec rythme, prévision et statut lisible, bascule avec confirmation,
  pause, **bilan de santé** (`ccs doctor` avec la commande qui corrige et un bouton Copier),
  **tâches de nuit** (nouvelle tâche, journal, reprise dans un chat, annulation, suppression).
- **Sessions** : section « En cours » (la pastille « attend ta réponse » signale une
  autorisation en attente), écran **Projet** (conversations, fichiers, feuille de route, Git,
  nouveau chat, terminal), **nouvelle session** complète (dossiers récents, dépôts du disque,
  compte, modèle, droits), conversations avec aperçu, renommage, coût et « voir plus ».
  **Projets** : « + Ajouter » (dossier existant ou nouveau, `git init` en option), « ⋯ » permet
  de l'**épingler en haut**, de le **marquer important** (étoile), de lui donner une couleur ou une
  étiquette, de le renommer ou de le retirer de la liste sans rien effacer. Les sessions s'épinglent
  et se marquent de même (menu « ⋯ » ou clic droit) ; « Importants » ne montre que les étoiles. **Supprimer** (menu « ⋯ » d'une conversation) la met
  à la **Corbeille** (en bas de la liste) : restaurable 30 jours, puis effacée.
  **Clic droit** (grand écran) sur un onglet ou une ligne « En cours » : Renommer, nouveau chat
  ou terminal dans le projet, ouvrir le projet, copier le chemin, fermer, fermer les autres ;
  sur un projet ou une conversation : ses actions habituelles. Renommer un chat renomme sa
  conversation, et l'onglet suit (titre automatique de Claude Code compris).
  **Menus de l'appli partout** : le clic droit ouvre le menu de CCS, jamais celui du navigateur.
  Sur un message du chat : Copier (le passage sélectionné), Répondre en citant (ce passage),
  Copier le message, Étiqueter, Lire à voix haute ; dans le terminal : Copier, Coller, Tout
  sélectionner, Effacer l'écran ; dans un champ : Couper, Copier, Coller, Tout sélectionner ; sur
  un lien ou une image : l'ouvrir ou copier son adresse. **Maj+clic droit** garde le menu du
  navigateur. **Alt+← / Alt+→** passent d'un onglet de session à l'autre, sur le web comme dans
  l'application de bureau.
  **Arbre des machines** : quand d'autres machines sont connues, la liste devient un arbre, les
  machines à la racine (la machine pilotée d'abord, dépliée ; puis « Ce serveur » et les autres).
  Déplier une machine montre ses projets et conversations ; « + » y ouvre une nouvelle session.
  Les onglets de plusieurs machines restent ouverts côte à côte, chacun sur sa propre connexion
  et marqué du nom de sa machine, sans changer la machine pilotée. Les nœuds dépliés sont gardés
  dans le navigateur. Un clic sur le titre « Projets » ou « Conversations récentes » replie ou
  déplie la section (gardé aussi).
  **Vue partagée** : le bouton « ◫ » de la barre d'onglets, ou « Ouvrir à côté » dans le menu
  d'un onglet, affiche deux onglets côte à côte (l'un sous l'autre sur téléphone). Un clic dans
  un volet en fait l'onglet courant ; choisir un autre onglet remplace le volet courant ; la
  poignée entre les volets règle le partage (gardé, double-clic : moitié-moitié). On peut aussi
  glisser un onglet sur la zone de chat, comme dans VS Code : sur un bord, il s'ouvre de ce côté ;
  au milieu, à la place ; en vue partagée, dans le volet visé (la zone surlignée le montre).
  La **poignée** au bord du panneau latéral règle sa largeur (gardée, double-clic : par défaut).
- **Chat** : options (modèle, effort, droits) repliées et **gardées par conversation** (reprises
  à la réouverture, même après l'arrêt du chat), brouillon gardé par chat, diff
  lisible des modifications de Claude, chemins cités ouverts dans le volet Fichiers, complétion
  `@` et `/`, messages enregistrés, Compacter, commande `!`, recherche dans le fil, volet
  « Changements de la session », **répondre en citant un message** (touche le message, puis
  « Répondre »), **étiquettes sur les messages** (« Étiqueter », volet « Étiquettes »).
- **Terminal** : barre de touches (Échap, Tab, Ctrl, flèches, symboles), Coller et Copier.
- **Fichiers** : images, recherche par nom, ouverture à une ligne, édition simple ; **feuille
  de route** avec « Faire une tâche » (dans ce chat, un nouveau chat ou la file de nuit).
- **Git** : état, diff, indexation par fichier et par bloc, commit (amend), derniers commits,
  fetch, pull et push (le push forcé demande confirmation).
- **Analyse** sur 24 heures, 7, 30 ou 90 jours, avec les **gros consommateurs**.
- **Dépenses par projet et par jour** (onglet Analyse) : barres empilées, une couleur par projet
  (les six plus chers, le reste en « Autres »), bascule **Abonnement** (ce que les réponses
  auraient coûté au tarif de l'API) / **API** (dépenses réelles des fournisseurs passés par le
  proxy, Venice…, rattachées au projet par la session), légende et total ; méthode
  `costs.by_project_day` du pont.
- **Ordre des sessions** : tri de « En cours » et des onglets (ordre manuel, activité récente,
  nom, projet, état), glisser-déposer, « Monter » / « Descendre ».
- **Réglages** : les réglages du bureau, le **téléphone** (ntfy, QR code, essai, « Montrer la
  commande »), le thème et les appareils connectés.
- **Installer comme une application** : un bandeau le propose (bouton Installer sur Chrome ;
  sur iPhone, Partager puis « Sur l'écran d'accueil »), rappelé dans Réglages → Application.
- **Lecture hors ligne** : les 20 derniers chats ouverts (200 messages chacun au plus) sont copiés
  sur l'appareil (IndexedDB), mis à jour à l'ouverture et à chaque message. Sans réseau ou serveur
  injoignable, la liste et ces chats s'affichent depuis la copie, sous un bandeau « Hors ligne —
  copie du … » ; un chat sans copie le dit. Un message écrit hors ligne reste « En attente
  d'envoi » et part au retour du réseau. La copie est liée au compte et effacée à la déconnexion.

### Installer sur le serveur

```sh
sudo apt install --no-install-recommends ccs-serveur   # sans les paquets graphiques
sudo adduser <utilisateur> ccs                          # qui a le droit de se connecter
```

Seuls les comptes Ubuntu du groupe `ccs` peuvent se connecter ; `root` jamais. Le paquet
installe Claude Code pour l'utilisateur qui installe (jamais en root ; s'il manque
encore, le pont le reprend au premier démarrage). Les services `ccs-auth`, `ccs-web` et
`ccs-bridge@` démarrent seuls.

### Mettre en ligne

1. DNS (Hostinger) : un enregistrement `A`, nom `ccs`, valeur l'adresse IP du serveur.
2. Le site et le certificat, avec lnmp :

   ```sh
   sudo lnmp add --id ccs --domain mawena.cloud --sub ccs --proxy 8420
   sudo lnmp add-ssl ccs
   ```

3. Si le domaine est autre, `/etc/ccs/web.json` : `listen` (par défaut `127.0.0.1:8420`,
   à ne pas ouvrir sur Internet) et `origin` (l'adresse du site, par défaut
   `https://ccs.mawena.cloud`). Puis `sudo systemctl restart ccs-web`.

`ccs doctor` vérifie le tout : services, port, `/api/health`, certificat, groupe `ccs`, Claude Code.

### Première connexion

Ouvre le site, connecte-toi avec ton compte Ubuntu (mot de passe), puis scanne le **QR code**
avec une application d'authentification (TOTP) et saisis le premier code. Ensuite : mot de
passe puis code ; la case « Retenir cet appareil 30 jours » dispense du code, jamais du
mot de passe.

> **Fais cette première connexion juste après l'installation.** Tant qu'aucun code n'est
> enregistré pour un utilisateur, le premier qui se connecte avec son mot de passe l'inscrit.

Code perdu ou téléphone changé : `sudo ccs totp reset <utilisateur>` efface le code,
le prochain accès affiche un nouveau QR code.

### Super-administrateur : voir les sessions des autres comptes

Les comptes listés dans `/etc/ccs/admins` (un par ligne, `#` pour commenter, fichier de root)
peuvent passer sur les sessions des autres utilisateurs de CCS (groupe `ccs`) : bouton de la
machine en haut, section « Voir en tant que », puis l'utilisateur. La barre affiche
« 👤 bob » tant qu'on regarde ses sessions ; choisir son propre compte pour revenir.

```bash
echo charles | sudo tee /etc/ccs/admins
```

Le droit est vérifié par `ccs-auth` (root) à chaque connexion ; chaque bascule est écrite dans
le journal (`journalctl -u ccs-auth -u ccs-web | grep super-admin`).

### Machines partagées

Une machine ajoutée (Ricochet, réseau maillé) est privée : elle vit dans le dossier personnel de
celui qui l'a ajoutée, seul le serveur qui héberge CCS est visible de tous. Un super-administrateur
peut ouvrir une de ses machines à un autre compte : Réglages, section « Machines partagées »
(machine, compte, Partager ; Retirer pour reprendre l'accès). Le compte la voit dans le choix de
machine (« partagée par … ») et y travaille avec les identifiants du propriétaire ; il n'a pas
accès à ses réglages locaux (`machines.*`, Jarvis, modèles) ni à ses liens de partage. Les
partages sont dans `/var/lib/ccs/machine-grants.json` (600) ; chaque ouverture est journalisée
(`journalctl -u ccs-auth | grep "machine partagée"`), et un partage tombe si son propriétaire cesse
d'être super-administrateur.

### Isolement des comptes

Seuls les super-administrateurs voient les données des autres comptes. Le pont de tout autre
compte tourne dans `ccs-bridge-isole@<compte>` : depuis le chat, Claude n'y voit que les
processus de ce compte (`ProtectProc=invisible`), un `/tmp` à lui (`PrivateTmp`), un `/home`
vide sauf son propre dossier (`ProtectHome=tmpfs`), et ni `/var/www`, `/srv`, `/var/backups`,
`/etc/ccs` ni `/var/lib/ccs`. `ccs-auth` choisit le service d'après `/etc/ccs/admins` au
démarrage du pont ; les deux services sont en conflit, un seul tourne par compte.

### Mode Portier (connexion unique)

Derrière [Portier](https://portier.mawena.cloud) (connexion unique et double facteur pour les
services de mawena.cloud), la version web peut se passer de sa propre page de connexion :
nginx vérifie l'identité auprès de Portier et transmet le nom dans l'en-tête
`X-Portier-Utilisateur`. **Désactivé par défaut.** Dans `/etc/ccs/web.json`, ajoute la clé
`portier` :

```json
{
  "listen": "127.0.0.1:8420",
  "origin": "https://ccs.mawena.cloud",
  "portier": {
    "enabled": true,
    "users": ["charles-gamligo"],
    "url": "https://portier.mawena.cloud",
    "logout": "https://portier.mawena.cloud/"
  }
}
```

| Clé | Rôle |
|---|---|
| `enabled` | `true` pour activer (tout autre valeur : désactivé) |
| `users` | comptes Ubuntu acceptés par l'en-tête (ils doivent aussi être dans le groupe `ccs`, jamais `root`) |
| `url` | adresse de Portier : bouton « Se connecter via Portier » sur la page de connexion, vers `<url>/connexion?retour=<adresse de CCS>` |
| `logout` | facultatif : où renvoie « Déconnexion » (par défaut `<url>/`) |

Les anciennes clés (`actif`, `utilisateurs`, `deconnexion`, avant la 1.0.0) sont encore lues
dans les configurations déjà en place.

Puis `sudo systemctl restart ccs-auth ccs-web`. Une requête (HTTP ou WebSocket) est alors
authentifiée sans la page de CCS **seulement si** elle arrive de nginx (`127.0.0.1` / `::1`) et
que l'en-tête porte un nom de la liste ; `ccs-auth` revérifie l'option et la liste avant
d'ouvrir le pont. Sinon, la connexion habituelle (mot de passe et code) reste là : rien ne
casse si Portier est retiré. Les jetons d'appareil (`Authorization: Bearer`, appairage du
bureau et du terminal) passent toujours avant l'en-tête.

Côté nginx, chaque `location` de la version web inclut `snippets/portier-proteger.conf`, qui
écrase l'en-tête : un client ne peut pas le forger. Contrat complet :
`docs/integration.md` du projet Portier.

### Depuis un terminal

```sh
ccs tui                        # sur le serveur (par SSH) : projets, chat, feuille de route, comptes
ccs tui --server <nom>        # depuis un autre poste, serveur appairé
ccs server add ccs.mawena.cloud   # appairage (mot de passe et code) ; ccs server list, ccs server remove <nom>
```

### Depuis le bureau

Réglages → **Serveurs CCS** : ajouter le serveur (adresse, identifiant, mot de passe, code).
La page Sessions a alors une liste de machines en haut à gauche : **Ce poste**, puis chaque
serveur. Sur un serveur :
- **En cours** : les chats qui tournent (lancés du téléphone, du web ou d'un autre PC) ;
  « Rejoindre » ouvre l'onglet, rejoue le fil et le suit en direct, autorisations comprises ;
- **Projets** : Chat, Terminal, « − » pour retirer de la liste ; « + » en haut pour en ajouter
  un (dossier existant ou nouveau, `git init` en option) ;
- **Conversations récentes** : Reprendre, ou la corbeille pour la supprimer ;
- la corbeille du serveur (icône en haut) : restaurer pendant 30 jours.

Sur **Ce poste**, mêmes outils : « Ajouter un projet » et « Corbeille » dans la barre,
« Retirer de la liste… » dans le menu de « Nouvelle session », « Supprimer… » dans le menu
« ⋮ » d'une conversation. Un onglet distant a le panneau de gauche (Fichiers, Feuille de route,
Git) comme un onglet local.

**Renommer un projet** : « Renommer… » dans le menu du projet (web et bureau). Le dossier change
de nom avec ses conversations et la mémoire de Claude ; listes, comptes, budget, terminaux,
tâches, archive, `~/.claude.json` et worktrees git suivent. Refusé tant qu'un chat, un terminal
ou un processus utilise le projet ; en cas d'erreur, tout est remis en état.

Réseau coupé : un bandeau l'indique, la reconnexion est automatique et les messages tapés
attendent. Après un redémarrage du serveur (mise à jour), l'onglet se rebranche tout seul ;
une autorisation donnée ailleurs (web, téléphone) se fige aussi au bureau.

### Application native Qt

`sudo apt install ccs-natif`, puis « CCS natif » dans le menu des applications (ou `ccs-natif`).
Les écrans de la version web, dessinés par Qt 6 (Qt Quick) : ni GTK, ni navigateur caché. Elle
s'installe à côté de l'application GTK et montre les mêmes sessions. Elle peut aussi la remplacer :
`sudo apt purge ccs-bureau` une fois `ccs-natif` installé (`ccs-desktop` reste en place).

- **Machine affichée** : menu en bas à gauche (ce PC, un serveur CCS, ou une machine reliée à ce
  serveur). « Ajouter un serveur CCS » demande l'adresse, l'identifiant, le mot de passe et le code.
  Un administrateur y trouve aussi « Voir en tant que » ; Sessions réunit toutes les machines à la fois.
- **Mêmes écrans que le web** : Accueil, Sessions (onglets, vue partagée, terminaux, modèles, volets
  git, tâches et changements), Recherche, Réseau (carte, santé, son, pilotage au clavier et à la
  souris, accès temporaire), Fichiers, Jarvis, Comptes, Analyse, Coûts, Projets, Market, Coffre,
  Journal, Réglages ; clair ou sombre.
- **Jarvis** : conversation vocale en direct, « Hey Jarvis » reconnu sur le PC même (rien n'est envoyé
  avant le réveil), panneau à droite du chat, dictée dans la zone de saisie. Il faut un micro, et
  `python3-numpy` et `python3-onnxruntime` pour le réveil (recommandés par le paquet ; Ubuntu 24.04 ne
  fournit pas le second : Jarvis y marche, sans « Hey Jarvis »).
- **Notifications du bureau** quand Claude attend ou a terminé (réglable), et mot de passe root demandé
  dans la fenêtre.
- **Raccourcis** : Ctrl+K recherche, Ctrl+N nouvelle session, Alt+← et Alt+→ (ou Ctrl+Tab) changent
  d'onglet, Ctrl+W ferme l'onglet, Ctrl+F cherche dans la conversation, « / » va à la saisie, Ctrl+/
  affiche la liste complète, F11 plein écran, Ctrl+Q quitte.
- **Différences avec le web** : les bureaux à distance s'ouvrent dans le navigateur, les PDF et
  documents dans le lecteur du PC (60 Mo au plus) ; pas de mode hors ligne ni d'icône de barre. Sous
  Wayland, le bureau garde Super et Alt+Tab pendant un pilotage.

Développement : `scripts/natif-essai.py` prend des captures sans écran ; code dans `ccs_app/natif`.

### Piloter le PC depuis le web

Avec le [calcul réparti](#calcul-réparti--lancer-un-travail-sur-une-autre-machine) réglé sur le
serveur, le bouton **☁ Ce serveur** de la barre du haut de la version web ouvre « Machine
pilotée » : ce serveur, puis les autres machines du relais Ricochet (en ligne ou non, charge).
Choisir le PC fait passer **tout** le web sur lui : sessions et chats, fichiers, feuille de
route, Git, terminal. Le bouton prend alors la couleur d'accent et le nom du PC ; le choix est
gardé dans le navigateur. Retour au serveur : même bouton, « Ce serveur ».

Comment : le pont du serveur ouvre `ssh` par le tunnel Ricochet et branche la connexion sur le
pont CCS local du PC (celui de l'application de bureau, lancé s'il ne tourne pas) : les chats
sont donc les mêmes qu'au bureau. Il faut le PC allumé, CCS installé dessus et le tunnel SSH
du calcul réparti. Si le PC ne répond pas, un bandeau donne la raison et le web réessaie seul.

### Parler à Jarvis

[Jarvis](https://github.com/mawena/Jarvis) est l'assistant vocal du serveur : il répond de vive
voix, lit les sessions, confie un travail à Claude et annonce sa fin, écrit à une session, gère
rappels et minuteurs.

- **Android** : Plus → **Parler à Jarvis**. « Écouter Hey Jarvis » le garde à l'écoute, même écran
  éteint : le mot est reconnu sur le téléphone, rien n'est envoyé avant. **Sessions, médias et comptes** ouvre
  les panneaux de Jarvis dans l'appli. Android demande de rouvrir
  l'appli une fois après un redémarrage du téléphone. Processeur 64 bits (arm64) pour « Hey Jarvis ».
- **Web** : Jarvis s'affiche en entier dans l'onglet et y reste ouvert quand on change d'onglet (« Hey Jarvis »
  continue). Il faut être connecté à Portier ; nginx doit permettre le micro à ce cadre
  (`Permissions-Policy: microphone=(self "https://jarvis…")`). Autre adresse : clé `jarvis` de `web.json`.
- **iPhone** : Plus → **Parler à Jarvis** affiche Jarvis en entier dans l'appli (voix, sessions, médias, comptes) ;
  la conversation reste ouverte quand on change d'écran. Portier demande de se connecter la première fois.
  « Hey Jarvis » marche tant que l'appli est ouverte : iOS ne permet pas l'écoute écran éteint.
- **Bureau** : le bouton ouvre la page de Jarvis (réglage `jarvis.url`).
- Jarvis suit les sessions en direct, répond aux questions de Claude, interrompt, pilote la musique du téléphone
  (accès aux notifications, Plus → Son) et joue des radios.
- Une action qui arrête quelque chose attend toujours le bouton **Confirmer** (écran ou
  notification, téléphone déverrouillé).

L'appli passe par le pont (`jarvis.live`), qui joint le service de Jarvis de la même machine par sa
socket Unix (`jarvis.socket`) ; la voix, elle, va directement au modèle avec un jeton éphémère.
Méthodes du pont dont Jarvis se sert : [docs/jarvis.md](docs/jarvis.md). Les modèles du mot d'éveil
viennent d'[openWakeWord](https://github.com/dscripka/openWakeWord) (CC BY-NC-SA 4.0, usage non
commercial).

### Limites à connaître

- Retirer un serveur dans le bureau **ne révoque pas** son jeton sur le serveur : fais-le dans la version web, Réglages → Appareils.
- La Git de la version web liste les derniers commits sans graphe ni avatars, et indexe par fichier et par bloc (pas par ligne) ; git flow, l'annulation d'un fichier et le `.gitignore` restent au bureau.

Fonctionnement et sécurité : [docs/architecture.md](docs/architecture.md) ; pas à pas : [docs/utilisation.md](docs/utilisation.md).

## Réseau : tous les appareils comme sur un réseau local

Tous les appareils (VPS, PC, téléphones) sont reliés par un réseau maillé WireGuard. Le serveur de
coordination est **Headscale**, sur le VPS (`https://network.mawena.cloud`), et chaque appareil
fait tourner le client `tailscale`. Chacun reçoit une adresse fixe (100.64.x.x) et un nom
`<appareil>.mesh.mawena.cloud`.

Chaque liaison prend toute seule le meilleur chemin, et le revoit quand un appareil change de
réseau :
1. **réseau local**, si les deux appareils y sont ensemble ;
2. sinon **direct par internet** (percement de NAT) ;
3. sinon le **relais** du VPS (DERP, STUN sur UDP 3478).

**Onglet « Réseau »** (version web à droite de Sessions, même contenu dans l'appli de bureau, qui
demande l'état au serveur CCS comme le web) :
- une carte du réseau, avec un trait par liaison coloré selon le chemin (web) ;
- une fiche par appareil : adresse, adresses publiées (locales, publiques, IPv6), trafic, ping
  réel (chemin et latence), renommer, retirer ; la machine de calcul Ricochet s'y rattache ;
- « Ajouter un appareil » :
  - **PC de bureau, le plus simple** : `curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- ccs-desktop`,
    puis ouvrir CCS et scanner le QR code (voir plus bas) ;
  - **PC Linux** : une ligne à coller, avec une clé jetable valable 15 min (ou le lien Ricochet,
    si le jeton opérateur est enregistré) ;
  - **Android et iPhone** : l'appli Tailscale avec le serveur personnalisé
    `https://network.mawena.cloud`, puis la clé `hskey-authreq-…` affichée, à valider dans
    l'onglet.

**Relier un PC avec `ccs-desktop`** : ce paquet installe l'application de bureau et le client
`tailscale`, et autorise l'utilisateur qui l'installe à le piloter. À l'ouverture, CCS demande
l'inscription et affiche « Autoriser » : le QR code ouvre CCS sur un téléphone déjà connecté, qui
compare le code court puis valide. Le paquet étant public, il ne contient aucune clé : sans cet
accord, un PC n'entre pas dans le réseau. **Paramètres → Réseau maillé** relie ce PC ou coupe la
liaison (l'inscription est gardée). Un PC déjà relié à un autre réseau Tailscale n'est pas modifié.

**Rien d'autre à régler.** Le paquet installe tout ce dont CCS se sert (serveur SSH, git, rsync, son,
voix, bibliothèques Python) et fait tourner le service CCS de l'utilisateur dès le démarrage du PC.
Une fois le PC accepté, il reçoit les comptes, autorise la clé SSH du VPS (seulement depuis l'adresse
du VPS dans le réseau maillé) et apparaît dans la liste des sessions de CCS web : on le pilote de
partout (`mesh_pilot.py`). Il reçoit aussi l'accès au serveur CCS, sans mot de passe ni code
(`mesh_server.py`) : clavier, souris et lecteurs sont pilotables aussitôt. N'accepte donc que tes propres PC. Il n'est jamais choisi d'office pour un travail lourd (`auto = false` dans
`machines.toml`). Pour refuser : Paramètres → Réseau maillé → « Piloter ce PC depuis mes appareils »,
ou `ccs network control off`, qui retire la clé.

**En ligne de commande** :

```bash
ccs network join            # relier cette machine (lien et QR code à valider)
ccs network leave           # couper la liaison sans désinscrire la machine
ccs network                 # appareils et chemin de chaque liaison
ccs network ping pc-salon  # chemin et latence réels
ccs network key --name pc-x  # clé jetable et lignes d'inscription (sur le VPS)
ccs network server         # appareils connus du serveur
```

Sur le VPS, le compte qui fait tourner CCS doit être dans le groupe `headscale` (clés, renommage,
retrait).

## Son partagé : le son d'un appareil joué sur un autre

Chaque appareil CCS du réseau maillé qui sait jouer du son devient une **sortie audio** pour les
autres, et le son part dans tous les sens : iPhone → PC, PC → Pixel, Pixel → iPhone… Le serveur CCS
ne fait que la mise en relation ; le son passe en direct entre les appareils (RTP/Opus en UDP sur
les adresses 100.64.x, 48 kHz stéréo, 100 à 200 ms de retard en direct, plus par un relais).
Protocole : [`docs/audio.md`](docs/audio.md).

- **PC Linux** : `ccs audio enable` (ou l’interrupteur « Son partagé sur ce PC » de l’onglet
  Son du bureau) lance le service utilisateur `ccs-audio`. Le PC est annoncé, et chaque autre
  appareil apparaît comme une **vraie sortie son** (« iPhone de Charles ») dans les réglages du son
  de Linux : choisis-la pour une appli et le son part vers l'appareil ; muette 10 s, l'envoi
  s'arrête. Il faut GStreamer et pactl (`gstreamer1.0-tools gstreamer1.0-plugins-good
  gstreamer1.0-pulseaudio pulseaudio-utils`, recommandés par `ccs-bureau`).
- **Android** (10 ou plus pour envoyer) et **iPhone** : onglet « Son » de l'appli (après Réseau). Le téléphone
  reçoit dès que CCS est ouvert ; pour envoyer son propre son, « Envoyer le son de ce téléphone
  vers… » (Android demande l'accord de capture à chaque fois ; l'iPhone passe par la diffusion
  d'écran ReplayKit, et les contenus protégés comme Apple Music ou Netflix y restent muets).
- **Web et bureau** : sous-onglet « Son » de l'onglet Réseau : appareils, flux en cours,
  « Envoyer le son de … vers … » entre deux appareils quelconques.
- **Lecteurs** : les lecteurs audio des PC Linux (VLC, Firefox… par MPRIS) se pilotent depuis
  tous les clients (section « Lecteurs » de l'écran Son) : lecture/pause, précédent, suivant,
  ±10 s, volume. Un PC accepté dans le réseau maillé les annonce sans rien régler, son partagé éteint.

```bash
ccs audio players pc-salon      # lecteurs d'un appareil (sans nom : ce PC)
ccs audio control --device pc-salon vlc toggle   # ou : seek -10, volume 40, next, prev
ccs audio list                    # appareils annoncés et flux en cours
ccs audio send here iphone       # le son de ce PC vers l'iPhone
ccs audio send pixel pc-salon   # télécommande : du Pixel vers pc-salon
ccs audio stop                   # arrête les flux de ce PC (ou : ccs audio stop a3)
ccs audio receive                  # sans le service : au premier plan, pour essayer
ccs audio status                   # diagnostic : outils, serveur de son, sorties, service
ccs audio disable
```

**Clavier et souris à distance** : un téléphone, le web ou un autre PC du réseau maillé tape et
pilote la souris d'un PC Linux (service `ccs-entree`, uinput ; accès donné à l'utilisateur connecté) :
sur le web, Réseau → Pilotage réunit les deux et capture même Super et Alt+Tab (Ctrl+Alt+Q pour quitter) ; activé d'office avec `ccs-desktop`, sinon `ccs input enable` ; `ccs input send pc-salon --text "bonjour" --key Enter`, `ccs input status`.
Protocole : [`docs/entree.md`](docs/entree.md).

**Accès temporaire** : sur le web, Réseau → Temporaire donne une ligne à coller dans le terminal d'une
machine Linux. Elle reste dans le réseau maillé tant que la page est ouverte, puis en sort (`mesh_temp.py`,
`web/temporaire.sh`). Rien n'est installé ; sans root, elle est joignable mais ne joint pas les autres.

**Bureau d'une machine dans CCS** : sur le web, Réseau → Bureaux ouvre le bureau GNOME d'une machine du
réseau maillé, à part ou tel qu'affiché sur son écran, avec son et fichiers. La machine doit avoir
[GNOME-WEB](https://github.com/mawena/GNOME-WEB) (paquet `gnome-web-desktop` de https://apt.mawena.cloud) ;
on s'y connecte avec son compte Linux. Réservé aux super-administrateurs.

## Chat riche

Dans le chat (web et bureau), les réponses de Claude peuvent contenir :
- des **images** : sur le web, un clic les ouvre dans la **visionneuse** ;
- des **lecteurs** pour les liens et chemins de sons et de vidéos ;
- des **liens de fichiers** : un clic ouvre le fichier dans la visionneuse, à la ligne citée.

La **visionneuse** de la version web est une fenêtre plein écran sombre, commune au chat et à
l'onglet Fichiers. Elle montre les images (zoom, glisser), les vidéos, les sons, les PDF, les
textes et le code (numéros de ligne, ligne visée surlignée), et propose pour le reste
« Télécharger ». Les médias d'une même réponse forment une galerie (flèches, points, touches ←
et →) ; « Ouvrir dans Fichiers » mène au fichier, Échap ferme.
Elle affiche aussi les diffs (avant/après en couleurs, depuis le chat et le panneau Git), cherche
dans les textes et les diffs (Ctrl+F), et convertit les documents Word, Excel, PowerPoint et
OpenDocument en PDF par LibreOffice sur le serveur (`soffice`, paquet `libreoffice` conseillé).
Le menu « Galerie » du chat rassemble les médias et fichiers cités dans la conversation ;
l'onglet Fichiers montre des vignettes des images et vidéos.

Autres aides de la version web : recherche dans toutes les conversations, projets épinglés
(couleur et étiquette, partagés entre appareils), notifications « questions seulement » ou
« longs travaux », tableau de bord du quota et indicateur compact à droite de Déconnexion.

Les réponses peuvent aussi contenir :
- des **composants** écrits en blocs de code `ccs` (JSON) :
  - `choix` : boutons qui envoient un message ;
  - `carte` ou `cartes` : fiches avec photo, prix, lien et actions ;
  - `formulaire` : web seulement.

Claude en est averti à chaque lancement. Formats et limites : [docs/chat-riche.md](docs/chat-riche.md).
Les applis iOS et Android ne les rendent pas encore.

## Market : acheter à Lomé (Facebook, CoinAfrique, boutiques)

Option **Market (Facebook, CoinAfrique, boutiques de Lomé)** de la nouvelle session (web et bureau ; il n'y a plus
d'onglet Market) : un chat où l'on pose une question — « le routeur le moins cher
compatible WireGuard à Lomé » — ou colle le lien d'un vendeur. Market cherche sur Facebook
Marketplace et sur les sites de Lomé, et répond **dans le chat** par un classement au meilleur rapport qualité-prix :
prix en CFA, lien de l'annonce, raisons (caractéristiques vérifiées sur le web), alternatives
écartées.
Le classement s'affiche en **cartes** (titre, prix, lieu, lien, photo si connue) suivies de
boutons de **choix** pour la suite (voir [Chat riche](#chat-riche)).

- C'est un chat Claude dédié (dossier `~/.local/share/ccs/market/`, avec son `CLAUDE.md`) : l'option
  ouvre la session dans ce dossier, sur tous les appareils. Claude y lance `ccs market …`.
- **Sites interrogés en même temps** (`--site` pour en choisir) :

  | Site | Clé | Ce qu'on y trouve |
  |---|---|---|
  | Facebook Marketplace | `facebook` | annonces et boutiques de vendeurs (compte Facebook requis) |
  | [CoinAfrique](https://tg.coinafrique.com) | `coinafrique` | petites annonces, le plus fourni après Facebook |
  | [Assigamé](https://www.assigame.com) | `assigame` | petites annonces |
  | [Togo Goo](https://tggoo.tg) | `togogoo` | petites annonces |
  | [Assivito](https://www.assivito.com) | `assivito` | boutique généraliste |
  | [Achetia](https://achetia.com) | `achetia` | électroménager, télés, motos, vente à crédit |
  | [Nicelia](https://nicelia.com) | `nicelia` | boutique généraliste |
  | [LKM Boutique](https://www.lkmboutique.store) | `lkm` | téléphones, jeux, pièces détachées |
  | [Shop Blokode](https://shop.blokode.com) | `blokode` | informatique, téléphonie, maison |

  Un site en panne, ou Facebook déconnecté, n'empêche pas les autres de répondre. Les sites qui
  bloquent les robots (Togo Papel, Loozap, Jumia, Afribaba) ne sont pas interrogés. Ajouter un
  site : une classe dans `ccs_app/market_sites.py`.
- Les autres sites sont lus sans compte ni navigateur, une à trois pages par question. Le
  `robots.txt` de CoinAfrique déconseille sa page de recherche aux robots : CCS ne l'ouvre que pour
  une question posée, jamais en boucle.
- Les requêtes vers Facebook partent **du VPS**, avec son adresse IP, par un Chrome sans interface
  (navigateurs de Playwright). Aucune autre machine ni tunnel SSH n'intervient.
- Rythme humain (6 à 8 s par page, peu de pages par question), images bloquées, Chrome fermé après
  chaque commande. Messenger n'est jamais lu.
- Compte Facebook personnel. La lecture automatique est contraire aux conditions de Facebook.

**Alertes** (page « Market » ou en ligne de commande) : une recherche enregistrée est relancée par le pont
et signale les nouveautés et les baisses de prix, par ntfy s'il est réglé, sinon par courriel.

```sh
ccs market alert add "macbook" --max 300000   # voir `ccs market alert add --help`
ccs market alert list                          # aussi : show, pause, resume, remove
```

Rythme très bas : boutiques deux fois par jour, Facebook une fois par jour au plus, à heure variable. Le premier
passage est silencieux. Si Facebook déconnecte la session, ses passages s'arrêtent jusqu'à
`ccs market login`. CoinAfrique n'est jamais interrogé par une alerte. La page « Market » compare aussi les
annonces côte à côte (photo, prix, état, lien), doublons entre sites regroupés.

**Première fois** : connecte-toi à Facebook dans le Firefox web du VPS
(<https://navi.mawena.cloud>, projet Navi, protégé par Portier), puis lance `ccs market login`
sur le VPS. CCS lit les cookies Facebook du profil Firefox (`cookies.sqlite`) et les garde dans
`~/.config/ccs/market/session.json` (600, jamais affichés). À refaire si Market dit que la session
a expiré. Une ancienne session venue d'une autre machine est refusée : relance `ccs market login`.
Le VPS ayant une IP de centre de données, Facebook peut demander une vérification d'identité.

```bash
ccs market status                                   # session et Chrome
ccs market search "routeur wireguard" --max 30000   # partout ; prix | titre | ville | lien
ccs market search "iphone 13" --site coinafrique,assigame
ccs market seller https://www.facebook.com/marketplace/profile/100058059515617/
ccs market item https://www.facebook.com/marketplace/item/2421778705023492/   # ou un lien des autres sites
```

Réglages facultatifs dans `~/.config/ccs/market/config.json` (ville par défaut, chemin de Chrome,
profils Firefox `firefox_profiles`, pauses, limites).

## Calcul réparti : lancer un travail sur une autre machine

Avec [Ricochet](https://github.com/mawena/Ricochet) (0.3.0 ou plus), CCS se sert des autres
machines : un build Flutter part sur un PC quand Flutter n'est pas sur le VPS, une
longue suite de tests tourne ailleurs pendant que le VPS reste tranquille.

```sh
ccs remote machines                       # machines en ligne, charge, outils trouvés
ccs remote run -- flutter build apk    # la machine qui a flutter, la moins chargée
ccs remote run --machine pc-salon --fetch build/app/outputs -- flutter build apk
```

`ccs remote run`, depuis le dossier du projet :

1. choisit la machine : `--machine`, sinon celle qui a l'outil (le premier mot de la commande,
   ou `--outil`), la moins chargée d'abord ;
   `lp-work` n'est jamais choisie automatiquement (`--machine lp-work` reste possible ;
   `auto = true` dans son `[machines.lp-work]` de `machines.toml` la réintègre, `auto = false`
   exclut de même une autre machine) ; `hidden = true` retire une machine (ou `[machines.modal]`) des listes
   des applis et de Jarvis, sans empêcher `--machine` ;
2. y copie le projet avec `rsync` (seuls les fichiers changés repartent ; ce que git ignore et
   `.git` restent ici, sauf `--inclure <chemin>` et `--avec-git`) dans
   `~/.cache/ccs-distant/<projet>` ;
3. lance la commande dans le même sous-dossier, avec le `PATH` d'un terminal de la machine ;
   la sortie s'affiche au fil de l'eau et le code de retour est celui de la commande ;
4. rapporte ici chaque `--rapatrier <chemin>` si la commande a réussi.

**Par le réseau maillé d'abord** : si la machine est en ligne dans le réseau maillé (voir
« Réseau » plus haut), SSH va directement à son adresse 100.64.x, par le réseau local quand les
deux machines y sont ensemble ; sinon le tunnel Ricochet sert comme avant. Nom cherché dans le
réseau : `reseau = "pc-salon"` dans `[machines.<id>]` de `machines.toml` (`reseau = false` pour
toujours passer par Ricochet), puis l'identifiant de la machine. `ccs remote machines` affiche
le chemin pris.

Interrompre `ccs remote run` (Ctrl+C, arrêt de Claude, connexion perdue) arrête aussi la
commande sur l'autre machine, avec tout ce qu'elle a lancé : signal TERM, puis KILL 5 s plus
tard. Le code de retour est alors 130.

Les chats de CCS le savent : quand le calcul réparti est réglé, Claude reçoit la consigne de
passer par `ccs remote run` si un outil manque ou pour un travail lourd.

**Plusieurs travaux, file d'attente et nuit.** Chaque machine a un nombre de places (`limite`,
2 par défaut) : le choix saute les machines pleines, et quand toutes sont pleines le travail
attend qu'une place se libère. On peut lancer plusieurs commandes à la fois (tests d'un côté,
build de l'autre).

```sh
ccs remote run --detach -- npm test          # en arrière-plan, journal gardé
ccs remote run --when night -- make test-long # au début de la plage de nuit des tâches
ccs remote run --when 02:30 -- cargo bench   # à une heure donnée
ccs remote jobs                               # en cours, en attente, programmés, finis
ccs remote log <id>                          # fin du journal d'un travail
ccs remote stop <id>                          # arrêt (la commande distante s'arrête aussi)
```

**Machine « modal » : GPU à la demande.** Si [Modal](https://modal.com) est installé (son python
dans `~/.local/opt/modal/bin/python3`, ou `modal` dans le PATH) et connecté (`modal setup`),
`ccs remote` gagne la machine `modal` : la commande tourne dans un bac à sable Modal, avec la
carte demandée, puis le bac à sable est détruit.

```sh
ccs remote run --gpu H100 --fetch sortie/ -- python3 entraine.py
ccs remote run --gpu best -- nvidia-smi       # la meilleure carte (B200)
ccs remote run --machine modal -- make test   # carte par défaut, ou processeur seul
```

Le projet part en archive (fichiers suivis par git et non ignorés, plus `--include`), la commande
tourne dans `/projet`, et `--fetch` revient comme pour les autres machines. Cartes : T4, L4, A10,
A10G, L40S, A100, A100-40GB, A100-80GB, H100, H200, B200, et `H100:2` pour plusieurs. Réglages
facultatifs dans `~/.config/ccs/machines.toml` :

```toml
[machines.modal]
gpu = "L4"           # carte par défaut
python = "3.12"      # python de l'image
apt = ["git"]        # paquets Debian de l'image
pip = ["torch"]      # paquets python de l'image
timeout = 3600       # durée maximale (s)
limit = 2            # commandes en même temps
```

Le registre des travaux est dans `~/.cache/ccs/machines/jobs/` (les 30 derniers finis et ceux
de moins de 24 h sont gardés).

**Calcul dans l'onglet « Réseau ».** Dans le web et les applis (l'ancienne page « Machines » y est
fondue ; `#/machines` y mène) : chaque fiche d'appareil montre sa charge, sa mémoire, ses outils,
ses places et sa limite ; sous les appareils, les travaux avec « Journal » et « Arrêter », le
formulaire pour lancer une commande (dossier, machine, maintenant / cette nuit / à une heure) et,
replié, « Secours Ricochet » (adresse et jeton du relais, le jeton n'est jamais réaffiché). Le
calcul se recharge toutes les 5 s tant que la page est visible. Dans l'appli du PC : onglet
Réseau (avec « Ajouter un PC »).

**Ajouter un PC au réseau** (le plus simple) : onglet Réseau → Ajouter un appareil → « PC Linux » (identifiant,
ton compte sur ce PC ; case « Installer aussi CCS et Claude Code » pour ouvrir des sessions
entières sur ce PC), ou

```sh
ccs remote add pc-salon --user charles [--name "PC du salon"] [--limit 2] [--full]
```

Avec `--complet` (ou la case), la ligne installe ensuite CCS depuis le dépôt APT et Claude Code
(`curl -fsSL https://claude.ai/install.sh | bash`).

CCS déclare la machine dans Ricochet et donne **une ligne à coller** dans un terminal du PC
(Ubuntu ou Debian) : `curl -fsSL https://<relais>/rejoindre/<code> | sudo sh`. Elle installe
l'agent Ricochet et le serveur SSH, autorise la clé SSH de ce serveur pour ce compte, ouvre le
port 22 aux tunnels, active terminal et fichiers, puis démarre l'agent : la machine apparaît en
ligne et `ccs remote` peut s'en servir tout de suite. Lancée depuis le serveur du réseau
maillé (le VPS), la ligne inscrit aussi le PC au réseau maillé sous son identifiant (clé jetable,
15 min). Le lien ne sert qu'une fois, pendant
15 minutes, et le jeton de la machine n'est jamais affiché. Il faut Ricochet 0.6.0 ou plus et
le jeton opérateur du relais dans `~/.config/ricochet/client.toml` (`jeton_operateur = "…"`, son
empreinte dans `jeton_operateur_sha256` de `/etc/ricochet/serveur.toml`).

**Mise en place à la main** (une fois) :

- relais Ricochet : un jeton des tunnels (`ricochet-serveur jeton`, empreinte dans
  `jeton_tunnel_sha256`) ;
- cette machine : `ricochet-agent` 0.3.0 ou plus, et `~/.config/ricochet/client.toml`
  (droits 600) avec `relais = "https://…"`, `jeton = "…"` et, pour ajouter des PC d'ici,
  `jeton_operateur = "…"` ;
- chaque machine de calcul : `[tunnel]` avec `ports = [22]` dans `/etc/ricochet/agent.toml`, un
  serveur SSH, et la clé publique de cette machine dans son `~/.ssh/authorized_keys` ;
- si l'utilisateur ou le port SSH diffèrent : `~/.config/ccs/machines.toml` (avant la 1.0.0 :
  `distant.toml` avec `utilisateur` et `limite`, renommé et lu tout seul)

```toml
[machines.pc-salon]
user = "charles"
port = 22
limit = 3         # travaux à la fois sur cette machine (1 à 8, 2 par défaut)
```

Ricochet ne fait que le tunnel : c'est le serveur SSH de la machine qui décide qui entre, et
chaque tunnel est dans le journal d'audit de Ricochet.

## Application Android

`android-app/` contient l'application **native** (Kotlin + Jetpack Compose, Material 3, paquet
`com.mawena.ccs`) : tout ce que fait la version web — accueil et comptes, sessions et projets,
chat complet (sous-agents, autorisations, questions, pièces jointes, `/clear`), fichiers, Git,
feuille de route, tâches de nuit, réglages, terminal (émulateur de Termux) — plus des
notifications de fin de tour et d'attente (avec Autoriser / Refuser), le partage Android vers un
chat, des raccourcis d'appli et un **widget d'écran d'accueil** (avancement des sessions en
cours, barres de la tâche et du travail global). Connexion par appairage (mot de passe + code) ou par Portier,
puis jeton d'appareil gardé chiffré, révocable dans Réglages → Appareils.

Dans les deux applis mobiles : **recherche dans toutes les conversations** (bouton de l'écran
Sessions, filtre par projet et par date, extraits surlignés), **dépenses par projet et par jour**
dans Analyse (barres empilées, bascule Abonnement / API, totaux par projet) et **lien de partage
en lecture seule** d'une conversation (menu de la conversation, 1 h, 24 h ou 7 jours, feuille de
partage du système ; liste et révocation dans Réglages → Liens de partage).

L'APK est joint à chaque release GitHub (`ccs-<version>.apk`). Pour le construire : voir
[android-app/README.md](android-app/README.md). Une mise à jour ne s'installe par-dessus
l'application en place que si elle est signée avec la même clé.

## Application iPhone

`ios-app/` contient l'application **native** pour iPhone (Swift + SwiftUI, iOS 17, identifiant
`com.mawena.ccs`) : le même périmètre que l'appli Android — accueil et comptes, sessions et
projets, chat complet, fichiers, Git, feuille de route, tâches de nuit, réglages, terminal
(émulateur SwiftTerm), choix de la **machine pilotée** (le PC par le relais Ricochet, comme
sur le web et Android) et page des **travaux distants** — avec des notifications **locales** de fin de tour et d'attente
(Autoriser / Refuser depuis la notification) et le partage vers un chat (« Ouvrir dans CCS »
pour les fichiers, `ccs://partager?texte=…` pour le texte et les liens), plus un **widget**
d'écran d'accueil qui montre l'avancement des sessions (mis à jour quand l'appli tourne).

Gratuite, sans compte développeur payant : l'`.ipa` non signé est construit sur Codemagic et
installé avec **SideStore**, qui le signe avec ton identifiant Apple. Limites d'Apple : appli à
rafraîchir dans SideStore tous les 7 jours, pas de notifications push (elles ne partent que
tant que l'appli est ouverte ou vient de passer en arrière-plan). L'`.ipa` est joint à chaque
release GitHub (`CCS-<version>.ipa`) ; installation et construction :
[ios-app/README.md](ios-app/README.md).

## Installation

Ubuntu 24.04 (ou Debian/Ubuntu récent avec GTK 4, libadwaita ≥ 1.5 et, pour le
terminal intégré, VTE pour GTK 4 : `gir1.2-vte-3.91` ; pour le chat et les fichiers,
GtkSourceView 5 : `gir1.2-gtksource-5`, et `python3-markdown-it`). Le paquet `.deb`
les installe tout seul.
Claude Code doit être installé
(`claude` dans le `PATH`).

### Par le dépôt APT (recommandé)

CCS est publié dans le dépôt APT signé unique de mawena, <https://apt.mawena.cloud/>
(un seul dépôt pour tous ses paquets Ubuntu). Une fois CCS installé, **les nouvelles
versions arrivent avec les mises à jour du système** (`sudo apt update && sudo apt upgrade`,
ou la Logithèque). Trois façons de faire la première installation :

```sh
# 1. l'installateur : ajoute la clé et le dépôt, puis installe CCS
curl -fsSL https://apt.mawena.cloud/installer.sh | sudo sh -s -- ccs

# 2. à la main, les mêmes étapes
sudo curl -fsSL -o /usr/share/keyrings/mawena-depot.gpg https://apt.mawena.cloud/mawena-depot.gpg
sudo curl -fsSL -o /etc/apt/sources.list.d/mawena-depot.sources https://apt.mawena.cloud/mawena-depot.sources
sudo apt update && sudo apt install mawena-depot ccs

# 3. en dernier recours, le .deb d'une release GitHub (avec celui de mawena-depot)
gh release download -R mawena/CCS -p '*.deb'      # ou depuis la page Releases
curl -fsSLO https://apt.mawena.cloud/pool/main/depot/mawena-depot_0.2.1_all.deb
sudo apt install ./mawena-depot_0.2.1_all.deb ./ccs_*_all.deb
```

Le site du projet <https://mawena.github.io/CCS/> et celui du dépôt
<https://apt.mawena.cloud/> donnent les mêmes commandes, à copier. Clé de signature
« mawena APT », empreinte `60A2 0BB2 21C9 1DAD F39D D55B 456B 0129 30FA 901D`.
Le paquet `ccs` dépend de `mawena-depot`, qui installe la source
(`/etc/apt/sources.list.d/mawena-depot.sources`) et la clé
(`/usr/share/keyrings/mawena-depot.gpg`).

**Machines installées avant la 0.20.1** (ancien dépôt `https://mawena.github.io/CCS/apt`) :
rien à faire, `sudo apt update && sudo apt upgrade` installe `mawena-depot` et retire
l'ancienne source `ccs.sources`. L'ancien dépôt reste en ligne jusqu'à mai 2027.

### Les paquets

CCS se découpe en six paquets : `ccs` (commandes, service, `ccs tui`), `ccs-bureau`
(l'application GTK, recommandée par `ccs`), `ccs-natif` (l'[application native
Qt](#application-native-qt), à installer à côté), `ccs-serveur` (la version web et l'accès à
distance, voir [CCS sur un serveur](#ccs-sur-un-serveur-vps)), `ccs-desktop` (`ccs-bureau` ou `ccs-natif`,
et le réseau maillé) et `ccs-all`, qui installe `ccs`, `ccs-bureau` et `ccs-serveur`. Sur un poste
de bureau, `sudo apt install ccs-desktop` suffit ; sur un serveur,
`sudo apt install --no-install-recommends ccs-serveur`.

### Après la première installation

```sh
systemctl --user daemon-reload
systemctl --user enable --now ccs-daemon
claude-accounts tray &            # l'icône, sans attendre de te reconnecter
ccs integration on                  # optionnel : ligne d'état et bascule après blocage dans Claude Code
ccs doctor                        # tout doit être au vert
```

Le service démarre ensuite seul à chaque session, l'icône de la barre du haut
aussi.

**Indicateur invisible ?** Active l'extension GNOME « Ubuntu AppIndicators » :
`gnome-extensions enable ubuntu-appindicators@ubuntu.com` (ou bouton dans
Réglages).

### Mettre à jour

- **Par apt** (dépôt ajouté par `mawena-depot`) : `sudo apt update && sudo apt upgrade`.
- **En un clic** : CCS te prévient quand une nouvelle version est publiée
  (notification, icône, bandeau de la fenêtre, Réglages ; vérification sur
  GitHub au plus une fois par jour). Le bouton **Installer** du bandeau, ou
  `ccs update`, télécharge, vérifie et installe le paquet. `ccs update` demande le
  mot de passe par `ccs root` (sur tes appareils, même sans écran) et lance apt dans
  une unité systemd à part : lancé depuis un chat, il ne coupe pas les chats quand
  les ponts redémarrent sur la nouvelle version (journal : `journalctl -u 'ccs-maj-*'`).
- **À la main** : installe le nouveau `.deb` avec `sudo apt install ./ccs_*_all.deb`.

Le service se relance seul avec la nouvelle version (dans les 5 min), l'icône
aussi (dans les 10 s) ; ferme et rouvre la fenêtre « CCS ». En
venant de la 0.4.0 ou d'avant, l'icône ne sait pas encore le faire : relance-la
une fois (`pkill -f 'claude-accounts tray'; setsid -f claude-accounts tray`) ;
en venant d'une version antérieure à 0.2.1, lance aussi une fois
`systemctl --user restart ccs-daemon`. Tes profils sont conservés.

### Depuis les sources

```sh
git clone https://github.com/mawena/CCS.git && cd CCS
make test                 # tests unitaires + bout en bout
bin/ccs                   # utilisable directement depuis le dépôt
make deb                  # construit dist/ccs_<version>_all.deb
```

## Démarrage rapide

1. **Enregistre le compte déjà connecté** : `ccs save perso`
2. **Ajoute les autres** : `ccs add boulot` ouvre la connexion dans le
   navigateur ; choisis bien un *autre* compte (`--email` pré-remplit).
3. **Démarre le service** : `systemctl --user enable --now ccs-daemon`
4. **Active l'orchestrateur** : `ccs orchestrator on`, puis règle ta plage horaire dans
   l'application (« CCS » dans le menu, ou `ccs app`).

## Commandes

| Commande | Effet |
|---|---|
| `ccs` | Liste les profils (● = actif) |
| `ccs <nom>` | Bascule sur un profil (ou `ccs use <nom>`) |
| `ccs next` / `ccs best` | Profil suivant / meilleur compte du moment |
| `ccs status` | Compte actif, prévision, meilleur compte, capacité, orchestrateur, pause, service |
| `ccs plan` | Planning des fenêtres et recharges à venir |
| `ccs sessions` | Sessions Claude Code ouvertes : projet, état, consommation, RAM par session et totale, sessions inactives, contexte lourd |
| `ccs conversations [mots]` | Historique des conversations du PC, recherche, `-p <projet>`, `--vscode`/`--terminal` |
| `ccs resume <id>` | Reprend une conversation ici, `--vscode`, `--new-terminal`, `--dir <dossier>` |
| `ccs title <id> <titre>` | Renomme une conversation (comme `/rename`) |
| `ccs preview <id>` | Affiche la conversation en Markdown, coût en en-tête |
| `ccs export <id> [fichier.md]` | Enregistre la conversation en Markdown (défaut : `<titre>.md` dans le dossier courant) |
| `ccs integration on\|off\|status` | Ligne d'état et bascule après blocage dans Claude Code |
| `ccs usage` | Usage détaillé de tous les comptes, prévisions, rythme hebdo |
| `ccs orchestrator on\|off` | Orchestrateur |
| `ccs auto on\|off` | Bascule automatique à 98 % |
| `ccs pause [1h\|4h\|demain\|manuel\|off\|status]` | Met en pause la bascule automatique et l'orchestrateur (`status` par défaut) |
| `ccs doctor` | Bilan de santé, avec la commande qui corrige chaque problème |
| `ccs analyze [--days N]` | Consommation par projet, modèle, heure, compte + conseils |
| `ccs advisor` | Conseiller de formule : combinaison conseillée, raisonnement, équivalent API |
| `ccs week [--previous N]` | Bilan de la semaine (`--previous N` : N semaines plus tôt) |
| `ccs month [--previous N]` | Rapport mensuel (dernier mois terminé par défaut ; `--previous N` : N mois plus tôt, 0 à 120) |
| `ccs morning [--dry-run] [--to ADRESSE]` | Compte rendu de la nuit par mail (`--dry-run` : l'afficher sans l'envoyer ; ancien nom `ccs matin`) |
| `ccs best-time [--duration 3h] [--within 24h]` | Meilleur moment pour une grosse tâche (durée 1 à 10 h, horizon 1 à 72 h) |
| `ccs quiet [1h\|4h\|demain\|off\|reprendre\|status]` | Ne pas déranger : silence temporaire des notifications (`status` par défaut) |
| `ccs update [--check]` | Installe la dernière version de CCS (ou seulement la vérifie) |
| `ccs journal [--type T] [--machine M] [--since 2h\|7d\|AAAA-MM-JJ] [--limit N]` | Journal commun des actions |
| `ccs log [--days N\|--all]` | Journal des bascules (7 derniers jours par défaut) |
| `ccs project [<dossier>] [<compte>\|aucun]` | Compte par projet : liste, compte d'un dossier, association (`aucun` la retire) |
| `ccs shortcuts [status\|on\|off\|set]` | Raccourcis clavier globaux (GNOME) : état, activer, retirer, changer |
| `… --notify` | Avec `ccs <nom>`, `ccs use`, `ccs next`, `ccs best`, `ccs pause`, `ccs quiet` : résultat aussi en notification (option des raccourcis clavier) |
| `ccs save <nom>` / `ccs add <nom>` | Enregistre le compte connecté / connecte un nouveau compte |
| `ccs rename <a> <b>` / `ccs remove <nom>` | Renomme / supprime un profil (le compte actif aussi : bascule sur un autre, ou déconnexion si c'est le dernier) |
| `ccs task` | File de tâches pour Claude : liste ; `add "<message>" [-C dossier] [--model m] [--rights read\|edit\|all] [--when quota\|night\|HH:MM] [--provider nom]`, `show <id>`, `cancel <id>`, `remove <id>` |
| `ccs provider [list\|show\|models\|key\|test] [nom]` | Autres fournisseurs de modèles (OpenRouter, DeepSeek…) : liste, détail, catalogue, clé (600), essai |
| `ccs budget [<dossier> <montant>\|aucun]` | Budgets hebdomadaires par projet : état, définition (en dollars, équivalent API) ou retrait |
| `ccs quota [jours]` | Tableau de bord : comptes, alertes avant la limite, dépenses par projet sur la période (7 jours par défaut) |
| `ccs sante` | Santé du parc : disque, RAM, réseau maillé, machines, Modal, gh ; code de sortie 1 au moindre problème |
| `ccs recap <id>` | Fiche « où j'en étais » d'une conversation, sans appeler Claude |
| `ccs backup [fichier]` / `ccs restore <fichier> [--yes]` | Sauvegarde chiffrée (gpg) des comptes et réglages / restauration |
| `ccs phone [test]` | Notifications sur le téléphone (ntfy) : état et lien d'abonnement, ou message d'essai (`test`) |
| `ccs tui [--server <nom>]` | CCS en plein écran dans le terminal (ce poste, ou un serveur appairé) |
| `ccs server add <adresse> [--name n]` / `list` / `remove <nom>` | Serveurs CCS distants : appairage (mot de passe et code), liste, retrait |
| `sudo ccs totp reset <utilisateur>` | Sur le serveur : efface le code de double authentification d'un utilisateur |
| `ccs audio list` / `send <source> <sortie>` / `stop [flux\|appareil]` / `receive` / `status` / `enable [--name n]` / `disable` | Son partagé sur le réseau maillé : appareils, envois, service `ccs-audio` de ce PC |
| `ccs remote machines [--fast]` | Calcul réparti : machines du réseau Ricochet, charge et outils (`--fast` : sans les interroger) |
| `ccs remote run [--machine m] [--tool o] [--fetch chemin] [--include chemin] [--with-git] [--when night\|HH:MM] [--detach] -- <commande>` | Lance la commande sur une autre machine : envoi du projet, sortie en direct, fichiers produits rapportés |
| `ccs market search "<mots>" [--min N] [--max N] [--city lome] [--site s1,s2]` / `seller <lien>` / `item <lien>` / `status` / `login` | Market : annonces de Facebook Marketplace et des sites de Lomé, vendeur Facebook, détails d'une annonce, état, connexion (une fois) ; `--json` |
| `ccs chat clear` | Dans un chat de CCS (lancé par Claude) : vide la conversation (`/clear`) à la fin du tour en cours |
| `ccs app` | Application graphique |

Détails : `man ccs`, `man claude-accounts`, [docs/utilisation.md](docs/utilisation.md).

## Configuration

Tout se règle dans la fenêtre **Réglages** (menu ☰) de l'application — Bascule
automatique, Orchestrateur, Alertes, Ne pas déranger, Conseils, Conseiller de formule,
Intégration, Terminal intégré, Raccourcis clavier, Warm-up, Service — ou par
les commandes `ccs auto`, `ccs orchestrator`, `ccs pause`, `ccs integration`,
`ccs project`, `ccs shortcuts`, `ccs task`, `ccs budget`, `ccs phone`. Les réglages vivent dans
`~/.claude-accounts/settings.json`, fusionnés avec les valeurs par défaut :
bascule automatique (`auto_switch`), alertes (`alerts` : seuils, fin de semaine
prévue `weekly_forecast` / `weekly_forecast_days`, rappel d'attente
`waiting_reminder` / `waiting_reminder_min`, conseil de modèle `model_advice` /
`model_advice_pct`, bilan de la semaine `weekly_report` / `weekly_report_day` /
`weekly_report_hour`, rapport mensuel `monthly_report` /
`monthly_report_hour`, ne pas déranger `quiet` : `enabled`, `start`, `end`,
`days`, `allow_waiting`…), conseiller de formule (`advisor` : semaines analysées,
marge, tarifs, formule d'un profil), orchestrateur et plage horaire
(`orchestrator`), warm-up (`warmup`), nouvelles versions (`updates.enabled`),
compte rendu du matin (`morning_report` : `enabled`, heure d'envoi `time` « HH:MM »,
début de la nuit `night_start`, destinataire `to` (plusieurs adresses séparées par
des virgules), expéditeur `from`).
Depuis la 0.8.0 : file de tâches (`tasks` : `enabled`, plage de la nuit `night.start` /
`night.end`, `max_attempts`), téléphone (`phone` : `enabled`, `server`, `topic`,
`events`, `show_content` : « Montrer la commande » dans la notification d'autorisation, faux par défaut ;
`reply_topic` : canal secret des réponses, tiré par CCS), page Git (`git` : `layout`,
`fetch_minutes`, `avatars`), archive (`archive` : `enabled`, `idle_days`, `max_age_days`),
sessions inactives (`sessions.idle_hours`), alerte de contexte lourd
(`context_alert` : `enabled`, `threshold_tokens`, `auto_compact` : compactage automatique
des chats, faux par défaut), budgets (`budget` : `enabled`,
`alert_pcts`). Une valeur invalide (mauvais type,
hors bornes, heure impossible) ou un fichier illisible n'empêche rien : la clé
fautive reprend sa valeur par défaut, le fichier n'est pas modifié, et
`ccs doctor` la signale.
Les deux interrupteurs du terminal intégré (**Réglages → Terminal intégré**, ou
menu « ⋮ » de la page Terminaux) sont gardés dans
`~/.claude-accounts/terminals.json`, les comptes par projet dans
`~/.claude-accounts/project-accounts.json`, les budgets dans
`~/.claude-accounts/budgets.json`, les tâches dans `~/.claude-accounts/tasks.json`
(leurs journaux dans `~/.claude-accounts/tasks/<id>.jsonl`), les copies de
l'archive des conversations dans `~/.local/share/ccs/archive`, les raccourcis
clavier dans les réglages de GNOME. `CCS_HOME` change le dossier des profils (défaut `~/.claude-accounts`).

## Comment ça marche

**Bascule.** Chaque profil conserve le jeton OAuth et l'identité du compte dans
`~/.claude-accounts/<nom>/`. Basculer réécrit, de façon atomique et sous verrou,
la partie « compte » de `~/.claude/.credentials.json` et `~/.claude.json` ; le
reste (jetons MCP, réglages) est conservé.

**Sessions ouvertes.** Avant chaque requête, Claude Code vérifie si son fichier
de connexion a changé et le relit : une session en cours passe sur le nouveau
compte à son message suivant. La première requête après une bascule renvoie le
contexte au nouveau compte (cache non partagé) : un coût ponctuel.

**Usage sans se reconnecter.** Le service interroge l'API d'usage avec le jeton
de chaque profil et renouvelle lui-même les jetons des comptes inactifs ; celui
du compte actif est laissé à Claude Code tant qu'il tourne.

**Démarrer une fenêtre.** Une requête `claude -p` minimale sur Haiku, dans un
dossier de configuration temporaire qui ne contient que le compte visé : le
compte actif et tes sessions ne sont pas touchés.

Architecture : [docs/architecture.md](docs/architecture.md).

## Données et confidentialité

Tout reste sur la machine, dans `~/.claude-accounts/` (dossier 700, fichiers
600). CCS contacte les serveurs d'Anthropic et, au plus une fois par jour, l'API
publique de GitHub pour savoir si une nouvelle version de CCS est sortie (sans
authentification ; à couper dans **Réglages → Nouvelles versions**).
Il lit les conversations de
`~/.claude/projects` sans les modifier, à deux exceptions près : la reprise d'un
projet déplacé y ajoute une copie du journal, et renommer une conversation ajoute
une ligne de titre à la fin de son journal (comme `/rename`). L'aperçu, l'export,
le coût, les conseils et le bilan de la semaine ne font que lire. Les
raccourcis clavier s'écrivent dans les réglages de GNOME, sous les seuls
chemins de CCS. Depuis la 0.8.0, le service copie aussi les
conversations dans l'archive (`~/.local/share/ccs/archive`, dossier 700), et
les tâches lancent `claude` en ton nom. Les notifications sur le téléphone
(désactivées par défaut) n'envoient que le nom du projet et l'état, jamais un
titre, un message, un chemin ni un nom de compte. La sauvegarde contient les
jetons, mais chiffrés : garde la phrase de passe. Aucun jeton n'apparaît dans
les journaux, l'état partagé, les notifications ou le bilan de santé (qui n'en
retient que la présence et les dates d'expiration).

## Dépannage

Premier réflexe : `ccs doctor`, qui donne la commande à lancer pour chaque
problème trouvé.

| Symptôme | Solution |
|---|---|
| « le compte connecté n'est enregistré dans aucun profil » | `ccs save <nom>` avant de basculer. |
| « connexion expirée ou révoquée » | `ccs remove <nom>` puis `ccs add <nom>`. |
| Pas de bascule / pas de démarrage | `ccs status` : service en marche ? orchestrateur activé ? dans la plage horaire ? en pause (`ccs pause off`) ? |
| L'icône garde l'ancienne version après une mise à jour | Mise à jour en venant de la 0.4.0 ou d'avant : `pkill -f 'claude-accounts tray'; setsid -f claude-accounts tray`. |
| L'ancienne version s'ouvre | Supprime `~/.local/bin/ccs`, `~/.local/bin/claude-accounts` et `~/.local/share/applications/io.ccs.ClaudeAccounts.desktop`. |
| « CCS » introuvable dans le menu | Alt+F2 puis `r` (X11), ou reconnecte-toi. |
| Icône absente de la barre du haut | Extension « Ubuntu AppIndicators » (voir Installation), puis `claude-accounts tray &`. |
| Pas de ligne d'état dans Claude Code | `ccs integration status`, puis relance la session. |
| Le chat, la coloration ou l'aperçu Markdown ne marchent pas | Bibliothèques manquantes (`ccs doctor` : « Chat graphique ») : `sudo apt install gir1.2-gtksource-5 python3-markdown-it`. |
| Les sessions s'ouvrent dans un terminal externe | Terminal intégré indisponible : `sudo apt install gir1.2-vte-3.91`, puis rouvre l'application. |
| Une session bloquée n'est pas relancée dans l'onglet | `ccs integration on` (le hook est nécessaire), interrupteur « Reprise automatique après une limite » du menu « ⋮ » de la page Terminaux, pas de pause en cours ; une touche tapée dans l'onglet après la limite annule la reprise. |
| Pas de proposition de bascule pour un projet | `ccs project <dossier>` ; rien n'est proposé pendant une pause ni si « Ne plus demander pour ce projet » a été coché (réactive « Proposer la bascule » dans « Compte de ce projet… »). |
| Un raccourci clavier ne fait rien | `ccs shortcuts status` : activé ? combinaison déjà prise (⚠) ? Bureau GNOME seulement ; « commande à mettre à jour » (déplacement du dépôt, installation du paquet, raccourci activé avant la 0.6.0) : « Mettre à jour les commandes » (Réglages) ou `ccs shortcuts on`. |
| « Pas encore assez de relevés pour conseiller une formule » | Le conseiller a besoin d'au moins 3 jours de relevés du service. |

Journaux du service : `journalctl --user -u ccs-daemon -f`.

## Désinstallation

```sh
systemctl --user disable --now ccs-daemon
sudo apt purge ccs             # le dépôt reste : sudo apt purge mawena-depot pour le retirer
rm -rf ~/.claude-accounts      # optionnel : profils et historique
```

Le dépôt APT (`/etc/apt/sources.list.d/mawena-depot.sources`) appartient au paquet
`mawena-depot`, partagé par tous les paquets de mawena : le retirer seulement si plus
aucun d'eux n'est installé (`purge`, pour retirer aussi la source).

## Développement

Projet en **git flow** (`main` / `develop`, tags `vX.Y.Z`), commits
conventionnels en français. Python 3 (bibliothèque standard + PyGObject) et
bash ; hors bibliothèques GTK, seul `python3-markdown-it` (rendu Markdown) est requis.

| Dossier / module | Rôle |
|---|---|
| `bin/ccs`, `bin/claude-accounts` | commande `ccs` (bash) : profils et bascule ; lanceur Python de `ccs_app` |
| `ccs_app/` | service, prévisions, alertes, pause, conversations, conseils, journal, raccourcis, tâches, archive, sauvegarde, budgets… |
| `ccs_app/cli.py`, `cli_audio.py` | analyseur de la ligne de commande et ses commandes ; les commandes volumineuses sortent peu à peu dans leur propre module (`cli_audio.py` : `ccs audio`) |
| `ccs_app/chat_protocol.py` | protocole stream-json de Claude Code : lignes de `claude` en événements, messages à lui écrire (sans GTK) |
| `ccs_app/chat_engine.py` | moteur du chat : processus `claude`, états, autorisations, veille, `--resume` (sans GTK) |
| `ccs_app/chat_options.py` | modèle, effort, ultracode, droits d'un chat (sans GTK) |
| `ccs_app/markdown_render.py` | Markdown analysé en blocs simples, pour le chat et l'aperçu (sans GTK) |
| `ccs_app/roadmap.py` | lecture et cochage de `ROADMAP.md` ; feuille de route citée par les outils de Claude (`path_in_tool`) |
| `ccs_app/file_tree.py` | marques git, type de fichier, lecture et écriture sûres (sans GTK) |
| `ccs_app/account_colors.py` | couleur de chaque compte (sans GTK) |
| `ccs_app/gui/` | application GTK 4 / libadwaita et ses dialogues |
| `ccs_app/gui/chat_tab.py`, `chat_messages.py`, `chat_composer.py`, `chat_bar.py`, `markdown_view.py` | le chat : onglet, messages et cartes, saisie, barre cliquable, rendu Markdown |
| `ccs_app/gui/session_workspace.py`, `file_panel.py`, `file_editor.py`, `roadmap_view.py` | l'espace de session : arbre des fichiers, fichiers ouverts, feuille de route |
| `ccs_app/gui/home_page.py`, `analysis_hub.py`, `prefs_dialog.py`, `style.py` | onglets Accueil, Analyse, fenêtre des Réglages, style commun |
| `data/`, `debian/` | unité systemd, entrées de menu, icône, paquet |
| `scripts/` | construction du .deb |
| `docs/` | guide, architecture, pages man |
| `tests/` | tests unitaires et scénario de bout en bout |

```sh
make test     # tests unitaires + scénario de bout en bout de ccs, en parallèle
make unit     # les mêmes tests unitaires, en série et en détail
make deb      # tests, paquet, SHA256SUMS et lintian dans dist/
```

`make test` lance `scripts/run-tests.py` : un processus par module de tests (`xvfb-run`
pour les tests graphiques), les plus longs d'abord, et n'affiche que les modules en échec
puis un bilan. `CCS_TEST_JOBS` fixe le nombre de modules lancés à la fois (par défaut, la
moitié des cœurs). Un arbre de travail déjà testé avec succès n'est pas retesté (empreinte
gardée dans `.git/tests-ok`, partagée par les worktrees) : `make deb` juste après
`make test` ne relance donc pas la suite. `CCS_FORCE_TESTS=1` force un nouveau passage ;
`scripts/run-tests.py test_tasks test_roadmap` ne lance que ces modules.

Essayer une copie de développement sans réveiller l'application installée :
`CCS_APP_ID=io.ccs.ClaudeAccounts.Dev bin/claude-accounts app` ;
`CCS_NO_VTE=1` force le repli sur le terminal externe.

## Licence

[MIT](LICENSE) © 2026 mawena
