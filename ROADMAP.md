# Feuille de route — CCS

Claude Code partout : tous les appareils (bureau, web, Android, iPhone), toutes les machines
(réseau maillé, calcul réparti), tous les comptes (comme un seul). Détails de chaque
version : `CHANGELOG.md` ; conceptions et plans : `docs/superpowers/`. Phases terminées
(1 à 86, correctifs) : `docs/ROADMAP-fait.md`.

## Phase 87 — Coffre-fort de secrets (à venir)

- [ ] Coffre chiffré par compte (mot de passe maître, déverrouillé depuis le téléphone comme `ccs root`)
- [ ] `ccs coffre ajouter|lister|supprimer` et une page « Coffre » dans l'application
- [ ] `ccs coffre lancer --env NOM=secret -- <commande>` : le secret entre dans la commande sans passer par le chat
- [ ] Mots de passe root des machines utilisés par `ccs root` (VPS, lp-work)
- [ ] Chaque usage signalé avec un bouton « Révoquer », journal des accès
