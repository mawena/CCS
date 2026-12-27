// Écrans de la version web. Chaque écran : { title, icon, mount(container, api, ctx) → nettoyage }.
// `hidden` : absent de la barre de navigation ; `parent` : l'onglet allumé quand il est ouvert.
import { mountAccueil } from "./accueil.js";
import { mountAnalysis } from "./analysis.js";
import { mountCoffre } from "./coffre.js";
import { mountCouts } from "./pages-couts.js";
import { el } from "./dom.js";
import { mountFiles } from "./files-browser.js";
import { mountHome } from "./home.js";
import { mountJarvis } from "./jarvis.js";
import { mountJournal } from "./journal.js";
import { mountMarket } from "./market.js";
import { mountPremiersPas } from "./premiers-pas.js";
import { mountProjets } from "./projets.js";
import { mountQuota } from "./quota.js";
import { mountReseauOnglets } from "./reseau-onglets.js";
import { mountSearchAll } from "./search-all.js";
import { mountSessions } from "./sessions.js";
import { mountSettings } from "./settings.js";

function placeholder(title) {
  return (root) => { root.append(el("div", { class: "card empty" }, el("h2", {}, title), el("p", { class: "subtle" }, "Bientôt ici."))); };
}

// icon : nom d'une icône d'icons.js (svgIcon).
export const VIEWS = {
  accueil: { title: "Accueil", icon: "house", mount: mountAccueil },
  sessions: { title: "Sessions", icon: "messages", mount: mountSessions },
  recherche: { title: "Recherche", icon: "search", mount: mountSearchAll },
  // Sous-onglets Réseau, Son, Clavier et Souris (#/reseau/son…) ; #/son y mène (app.js).
  reseau: { title: "Réseau", icon: "globe", mount: mountReseauOnglets },
  fichiers: { title: "Fichiers", icon: "folder", mount: mountFiles },
  jarvis: { title: "Jarvis", icon: "mic", mount: mountJarvis },
  comptes: { title: "Comptes", icon: "users", mount: mountHome },
  analyse: { title: "Analyse", icon: "chart-column", mount: mountAnalysis },
  couts: { title: "Coûts", icon: "gauge", mount: mountCouts },
  projets: { title: "Projets", icon: "git-branch", mount: mountProjets },
  market: { title: "Market", icon: "shopping-cart", mount: mountMarket },
  coffre: { title: "Coffre", icon: "lock", mount: mountCoffre },
  journal: { title: "Journal", icon: "activity", mount: mountJournal },
  reglages: { title: "Réglages", icon: "settings", mount: mountSettings },
  configuration: { title: "Première configuration", icon: "list-checks", mount: mountPremiersPas, hidden: true, parent: "reglages" },
  quota: { title: "Quota", icon: "gauge", mount: mountQuota, hidden: true, parent: "analyse" },
};
