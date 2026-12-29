// Onglet Réseau de la version web, en huit sous-onglets : Réseau (machines et liens, reseau.js), Bureaux (bureaux.js, GNOME-WEB), Santé (sante.js, `ccs sante`),
// Son (son.js, ancien onglet principal), Pilotage (pilotage.js, clavier et souris ensemble), Clavier (clavier.js), Souris (souris.js) et Temporaire (temporaire.js, machine de passage).
// Adresses : #/reseau, #/reseau/son, #/reseau/clavier, #/reseau/souris ; #/son y mène aussi
// (app.js). Le dernier sous-onglet choisi est retenu et rouvert par #/reseau seul.
// Un seul sous-onglet est monté à la fois : celui qu'on quitte est nettoyé (minuteries arrêtées).
import { clear, el } from "./dom.js";
import { mountBureaux } from "./bureaux.js";
import { mountClavier } from "./clavier.js";
import { icon, mountReseau } from "./reseau.js";
import { mountPilotage } from "./pilotage.js";
import { mountSante } from "./sante.js";
import { mountSon } from "./son.js";
import { mountSouris } from "./souris.js";
import { mountTemporaire } from "./temporaire.js";
import { proposerInscription } from "./reseau-inscrire.js";

export const ONGLET_CLE = "ccs.reseau.onglet";
export const SOUS_ONGLETS = [
  { key: "reseau", title: "Réseau", icon: "globe", mount: mountReseau },
  { key: "bureaux", title: "Bureaux", icon: "desktop", mount: mountBureaux },
  { key: "sante", title: "Santé", icon: "pulse", mount: mountSante },
  { key: "son", title: "Son", icon: "sound", mount: mountSon },
  { key: "pilotage", title: "Pilotage", icon: "monitor", mount: mountPilotage },
  { key: "clavier", title: "Clavier", icon: "keyboard", mount: mountClavier },
  { key: "souris", title: "Souris", icon: "mouse", mount: mountSouris },
  { key: "temporaire", title: "Temporaire", icon: "plug", mount: mountTemporaire },
];
const CLES = new Set(SOUS_ONGLETS.map((o) => o.key));

// Sous-onglet à afficher pour une sous-adresse : celui qu'elle nomme ; sans sous-adresse, le
// dernier retenu ; une sous-adresse inconnue ramène à Réseau.
export function sousOnglet(sub, retenu = "") {
  const premier = String(sub || "").split("/")[0];
  if (premier) return CLES.has(premier) ? premier : "reseau";
  return CLES.has(retenu) ? retenu : "reseau";
}

export function adresseSousOnglet(key) {
  return key === "reseau" || !CLES.has(key) ? "#/reseau" : `#/reseau/${key}`;
}

function retenu() { try { return localStorage.getItem(ONGLET_CLE) || ""; } catch { return ""; } }
function retenir(key) { try { localStorage.setItem(ONGLET_CLE, key); } catch { /* navigation privée */ } }

// Monté par app.js : renvoie { cleanup, route(sub) } pour suivre les sous-adresses sans tout refaire.
export function mountReseauOnglets(root, api, ctx = {}) {
  const tabs = el("div", { class: "net-tabs net-subtabs", role: "tablist", "aria-label": "Sous-onglets du réseau" });
  const panel = el("div", { class: "net-subpanel", role: "tabpanel" });
  const boutons = {};
  let actuel = "";
  let nettoyer = null;
  let suivre = null;                 // sous-onglet qui a ses propres sous-adresses (Bureaux)

  for (const o of SOUS_ONGLETS) {
    const b = el("button", { type: "button", class: "net-tab", role: "tab", id: `net-subtab-${o.key}`, "aria-selected": "false" },
      icon(o.icon, 16), el("span", {}, o.title));
    b.addEventListener("click", () => choisir(o.key));
    boutons[o.key] = b;
    tabs.append(b);
  }
  // Flèches gauche/droite au clavier entre les sous-onglets (motif « tablist »).
  tabs.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = SOUS_ONGLETS.findIndex((o) => o.key === actuel);
    const n = SOUS_ONGLETS.length;
    const next = SOUS_ONGLETS[(i + (e.key === "ArrowRight" ? 1 : n - 1)) % n].key;
    e.preventDefault();
    choisir(next);
    boutons[next].focus();
  });

  function afficher(key, sub) {
    if (key === actuel) { suivre?.(sub); return; }
    if (nettoyer) { try { nettoyer(); } catch (err) { console.error(err); } }
    nettoyer = null;
    suivre = null;
    actuel = key;
    for (const [k, b] of Object.entries(boutons)) {
      b.setAttribute("aria-selected", String(k === key));
      b.tabIndex = k === key ? 0 : -1;
    }
    panel.setAttribute("aria-labelledby", `net-subtab-${key}`);
    clear(panel);
    const o = SOUS_ONGLETS.find((x) => x.key === key);
    const out = o.mount(panel, api, { ...ctx, sub });
    suivre = out?.route || null;
    nettoyer = typeof out === "function" ? out : out?.cleanup || null;
  }

  // Choix d'un sous-onglet : retenu, affiché, et l'adresse suit (sans entrée d'historique).
  function choisir(key, sub = "") {
    retenir(key);
    afficher(key, sub);
    const loc = globalThis.location;
    const voulu = sub.startsWith(`${key}/`) && suivre ? `#/reseau/${sub}` : adresseSousOnglet(key);
    if (loc && loc.hash !== voulu) {
      try { loc.replace(voulu); } catch { loc.hash = voulu; }
    }
  }

  root.append(el("div", { class: "net-subnav" }, tabs), panel);
  // #/reseau/inscrire/<clé> : lien ou QR code affiché par un PC qui demande à entrer dans le réseau.
  function inscription(sub) {
    const [page, ...cle] = String(sub || "").split("/");
    if (page !== "inscrire") return false;
    choisir("reseau");          // l'adresse redevient #/reseau : recharger ne repose pas la question
    proposerInscription(api, decodeURIComponent(cle.join("/")));
    return true;
  }
  if (!inscription(ctx.sub)) choisir(sousOnglet(ctx.sub, retenu()), String(ctx.sub || ""));

  return {
    cleanup() { if (nettoyer) nettoyer(); nettoyer = null; },
    route(sub) { if (!inscription(sub)) choisir(sousOnglet(sub, retenu()), String(sub || "")); },
  };
}
