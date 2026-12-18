# CCS natif pour Windows

Client Windows **natif** (.NET 8, WPF, C#) de CCS : pas d'Electron, un seul `.exe` autonome. Il parle au
serveur CCS par le même pont WebSocket que l'application Android (`/api/ws?protocol=1`).

**État : première version (0.1), écrite sans pouvoir la compiler ni l'essayer sur Windows.** Elle est
compilée et testée par GitHub Actions (`.github/workflows/windows-natif.yml`). Voir « Limites ».

## Utilisation

1. Télécharger `CCS-Natif-<version>-win-x64.exe` sur la page de la release, puis le lancer.
2. Première connexion : serveur (par défaut `https://ccs.mawena.cloud`), identifiant, mot de passe et
   code à 6 chiffres. Si le compte n'a pas encore d'authentificateur, l'application affiche la clé à
   saisir dans l'application d'authentification, puis demande le premier code.
3. Le jeton d'appareil obtenu est gardé chiffré par DPAPI dans `%APPDATA%\CCS\natif.dat` (illisible
   par un autre compte Windows). « Se déconnecter » l'efface.

Écrans : **Accueil** (comptes et jauges d'usage), **Sessions** (projets, conversations, chat avec
historique, envoi par Ctrl+Entrée, flux de texte, autorisations), **Réseau** (machines et appareils),
**Fichiers** (navigation en lecture seule). Les réponses de l'assistant sont rendues en markdown (titres,
gras, italique, code, listes, liens, citations). Des notifications Windows signalent la fin d'une tâche,
une autorisation ou une demande de root (avec boutons), et les alertes de budget et de connexion ; un clic
ramène la fenêtre ou ouvre la session. Thème clair ou sombre selon Windows, charte « Graphite ».

## Construire

Sur Windows avec le SDK .NET 8 :

```
dotnet test windows-native/CcsNatif.Tests
dotnet publish windows-native/CcsNatif/CcsNatif.csproj -c Release -r win-x64 --self-contained -p:PublishSingleFile=true
```

Sur GitHub : le workflow se lance sur un tag `v*` (ou à la main) et joint l'exécutable à la release.

## Structure

- `CcsNatif.Core/` : sans interface, testable. `Adresse` (URL http/ws), `CodecRpc` (trames
  `{id, method, params}` / `{id, result|error}` / `{event, data}`), `ApiHttp` (`/api/pair`,
  `/api/enroll`), `Markdown` (analyseur de blocs), `Notifications` (`Veilleur`, `AlertesRelevees` : choix et textes des toasts), `CcsClient` (WebSocket, reconnexion 1 s à 30 s, appels corrélés par identifiant).
- `CcsNatif/` : l'application WPF. Écrans construits en code (`*Vue.cs`) avec les petits
  constructeurs de `Ui.cs`, thème dans `Theme.cs`, jeton dans `Stockage.cs`.
- `CcsNatif.Tests/` : tests xUnit du codec JSON, des adresses, du markdown et des notifications.

## Limites connues

- Pas d'images jointes. Notifications : tant que l'application est fermée, rien n'arrive (pas de service) ; les alertes de budget et de connexion sont relevées toutes les 3 à 5 min.
- Fichiers : liste seulement, pas d'aperçu ni d'ouverture (« bientôt »).
- Le flux du chat (`chat.open`, `chat.attach`, événements `chat.event`) a été reproduit d'après le client
  Android, sans essai réel : à vérifier.
