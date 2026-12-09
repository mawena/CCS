# Coffre-fort de secrets (phase 87, version 2.5.0)

But : ranger les secrets de Charles (mots de passe root des machines, identifiants de sites,
jetons) pour que CCS et les sessions Claude s'en servent **sans que le secret passe par le chat**.

## Stockage — `ccs_app/coffre.py`
- Fichier `~/.local/state/ccs/coffre.vault` (0600, écriture atomique comme `root_vault._write_private`,
  lecture vérifiée comme `_read_private`). Contenu JSON : `{"v":1, "sel": b64, "n": scrypt n,
  "nonce": b64, "data": b64}`.
- Clé = Scrypt(mot de passe maître, sel 16 octets, n=2**15, r=8, p=1, longueur 32) ; chiffrement
  AES-256-GCM (`cryptography`), AAD = `b"ccs-coffre-1"` + uid. Mot de passe maître : 8 caractères min.
- En clair (seulement en mémoire) : `{"entrees": {nom: {type, identifiant, valeur, note, cree,
  modifie, utilise, usages}}}`. Types : `motdepasse`, `root`, `identifiants`, `jeton`, `note`.
- Nom : `[A-Za-z0-9@._-]{1,64}`. Convention root : `root@<machine>` (nom court de l'hôte,
  `socket.gethostname()`), ex. `root@vps`, `root@lp-work`.
- Journal des accès (sans aucun secret) : `~/.local/state/ccs/coffre.journal` (JSON lignes, 0600,
  500 dernières) : `{at, nom, action, commande, source}` ; actions : `ouvert`, `ferme`, `ajoute`,
  `supprime`, `utilise`, `revele`, `refuse`, `echec`.
- Aucun secret (valeur, mot de passe maître, clé) dans les journaux, exceptions, événements, avis.
  Valeurs et clé gardées dans des `bytearray` effacés à la fermeture (cf. `root_keeper.Secret`).

## Gardien (dans le pont) — `ccs_app/server/bridge_coffre.py`
- Coffre ouvert = clé dérivée gardée en mémoire 1 h (COFFRE_KEEP_S = 3600), puis effacée
  (`coffre.locked {reason:"expired"}`).
- Socket Unix `$XDG_RUNTIME_DIR/ccs/coffre.sock` (0600, SO_PEERCRED = même uid), JSON lignes,
  même modèle que `root_keeper.KeeperServer` (un seul pont propriétaire par utilisateur ; les autres
  relaient ses événements et transmettent leurs appels).
- Ops du socket : `status`, `get {noms, commande, source}` (si fermé : émet `coffre.ask` et attend
  jusqu'à 300 s qu'on l'ouvre depuis un appareil ; renvoie les valeurs et journalise `utilise`),
  `add`, `list`, `delete`, `lock`, `watch`.

## Méthodes RPC (web, applis)
| méthode | params | réponse |
|---|---|---|
| `coffre.status` | `{}` | `{initialise, ouvert, expire_a, restant, nb, demande}` ; `demande` = `{id, noms, commande, expire_a}` ou `null` |
| `coffre.creer` | `{maitre}` | `{ok, error?}` (seulement si pas encore initialisé ; ouvre le coffre) |
| `coffre.ouvrir` | `{maitre, id?}` | `{ok, error?}` ; `error:"maitre"` si mauvais mot de passe ; règle la demande `id` |
| `coffre.refuser` | `{id}` | `{ok}` |
| `coffre.fermer` | `{}` | `{had}` |
| `coffre.lister` | `{}` | `{entrees:[{nom,type,identifiant,note,cree,modifie,utilise,usages}]}` (jamais `valeur`) ; `error:"ferme"` si fermé |
| `coffre.ajouter` | `{nom,type,identifiant?,valeur,note?}` | `{ok, error?}` (remplace si existe) |
| `coffre.supprimer` | `{nom}` | `{ok}` |
| `coffre.reveler` | `{nom}` | `{valeur}` (journalisé `revele`, source `web`) |
| `coffre.journal` | `{limite?}` | `{journal:[…]}` plus récent d'abord |
| `coffre.changer` | `{ancien, nouveau}` | `{ok, error?}` (rechiffre avec un nouveau sel) |

Événements diffusés : `coffre.ask {id, noms, commande, expires_at}`, `coffre.resolved {id, ok}`,
`coffre.used {nom, commande, source, at}`, `coffre.unlocked {expires_at}`, `coffre.locked {reason}`
(`expired`, `fermer`, `revoke`, `stop`), `coffre.changed {}` (liste modifiée).

Avis ntfy (sans secret, via `phone` comme `bridge_root`) : à chaque `coffre.ask`, et à chaque usage
par une commande, avec un bouton « Révoquer » (= fermer le coffre) signé à usage unique (`phone_reply`).

## CLI — `ccs coffre …`
- `ccs coffre` / `etat` ; `lister` ; `journal` ; `fermer`.
- `ajouter NOM [--type T] [--identifiant U] [--note N]` : valeur lue par `getpass` (ou stdin si pas
  un terminal), **jamais en argument**.
- `supprimer NOM`.
- `lancer [--env VAR=NOM]… [--stdin NOM] -- <commande>` : récupère les secrets par le socket (demande
  d'ouverture au téléphone si fermé), les met dans l'environnement / l'entrée de la commande, lance
  la commande, rend son code de sortie. Le secret n'est jamais affiché.
- Sans pont ou sans réponse : message clair, code 2.

## `ccs root` et le coffre
Quand le gardien root reçoit une demande et ne garde aucun mot de passe : si le coffre est ouvert
et contient `root@<machine>` (ou `root`), le pont y répond tout seul (vérification `sudo` comme
d'habitude), journalise `utilise` (source `root`) et diffuse `coffre.used`.

## Page web « Coffre »
Graphite (pas de bleu ni de dégradé). Coffre pas initialisé : créer le mot de passe maître (deux
champs). Fermé : champ mot de passe maître + « Ouvrir ». Ouvert : temps restant, « Fermer », liste
des entrées (nom, type, identifiant, dernier usage ; boutons « Voir » 10 s / « Copier » / « Supprimer »
avec confirmation), formulaire « Ajouter », onglet « Journal ». Fenêtre sur `coffre.ask` (comme celle
de `ccs root`) : « <commande> demande : <noms> », mot de passe maître, « Ouvrir » / « Refuser ».

## Suite (phase 88, 2.6.0)

- **Coffre distant.** `coffre.fetch_distant` lance par SSH (options de `distant`, réseau maillé,
  Ricochet en secours) un petit relais Python sur la machine qui tient le coffre ; il relie
  stdin/stdout à son socket `coffre.sock`. Même protocole qu'en local (en-tête JSON, puis octets
  bruts) ; délai tué par minuterie ; valeurs effacées en cas d'erreur. Le coffre distant journalise
  et signale l'usage comme un usage local (source `cli:<machine>` ou `root:<machine>`).
- **`ccs root` depuis un autre coffre.** Si le coffre local n'a pas `root@<machine>` et que le
  réglage `coffre.distant` désigne une autre machine, le pont essaie `root@<machine_name>` puis
  `root@<keeper.machine>` dans ce coffre.
- **`ccs coffre remplir NOM --cdp PORT`.** Onglet de page du Chrome local (filtre `--onglet`),
  focus du champ par `querySelector` (sélecteur passé en JSON), puis `Input.insertText` : la valeur
  ne passe jamais dans du code exécuté par la page ni dans la sortie. Identifiant pris dans
  `list`, mot de passe par `get` ; valeurs effacées ensuite.
- **Écrans natifs.** Android et iPhone : écran « Coffre » natif sur les mêmes routes que la page web.
