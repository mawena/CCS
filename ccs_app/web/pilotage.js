// Sous-onglet Pilotage de l'onglet Réseau : clavier et souris d'un PC en même temps, depuis un
// ordinateur. Un clic sur la surface capture le pointeur (Pointer Lock) et toutes les touches.
// Capture complète : plein écran et Keyboard Lock (Chrome, Edge, Brave, Opera), pour que Super,
// Alt+Tab, Échap ou Ctrl+W partent aussi vers le PC. Ctrl+Alt+Q rend la main dans tous les cas.
// Touches : { t: "code", code, down } (appui et relâchement réels, selon la position physique, donc
// la disposition du PC piloté) ; un PC plus ancien, qui n'annonce pas `raw`, reçoit text et key.
// { t: "alive" } part chaque seconde : sans lui, le PC relâche tout seul ce qui est tenu.
import { el, toast } from "./dom.js";
import { depuisKeydown } from "./clavier.js";
import { createCible } from "./entree.js";
import { icon } from "./reseau.js";
import { SENSIBILITE, borner, creerRegroupeur } from "./souris.js";

export const COMPLET_CLE = "ccs.pilotage.complet";
export const VITESSE_CLE = "ccs.pilotage.vitesse";
const ALIVE_MS = 1000;
const BOUTONS = ["left", "middle", "right"];

// Ctrl+Alt+Q : la lettre Q de la disposition locale (en AZERTY, ce n'est pas la touche `KeyQ`).
// Quand Alt change la lettre (macOS, AltGr), on se fie à la position : Q en QWERTY ou en AZERTY.
export function estSortie(e) {
  if (!e.ctrlKey || !e.altKey) return false;
  if (/^[a-z]$/i.test(e.key || "")) return e.key.toLowerCase() === "q";
  return e.code === "KeyQ" || e.code === "KeyA";
}

// Molette → [crans, reste]. Une vraie molette donne de grands pas (un cran chacun, au moins) ; un
// pavé tactile, beaucoup de petits pas, cumulés.
export function cransMolette(delta, mode = 0, reste = 0) {
  if (!delta) return [0, reste];
  if (mode !== 0) return [borner(Math.sign(delta) * Math.max(1, Math.round(Math.abs(delta) / 3)), -50, 50), 0];
  if (Math.abs(delta) >= 50) return [borner(Math.sign(delta) * Math.max(1, Math.round(Math.abs(delta) / 120)), -50, 50), 0];
  const total = reste + delta;
  const n = Math.trunc(total / 40);
  return [n, total - n * 40];
}

export function lireVitesse(texte) {
  const v = Number.parseFloat(texte);
  return Number.isFinite(v) ? borner(v, SENSIBILITE.min, SENSIBILITE.max) : 1;
}

// Touches et boutons tenus. `touche` et `bouton` renvoient l'événement à envoyer, ou null.
export function creerTenus() {
  const codes = new Set();
  const boutons = new Set();
  const suivre = (set, cle, down, ev) => {
    if (set.has(cle) === down) return null;           // répétition, ou relâchement d'un appui jamais envoyé
    if (down) set.add(cle); else set.delete(cle);
    return ev;
  };
  return {
    touche: (code, down) => (code && code !== "Unidentified" ? suivre(codes, code, down, { t: "code", code, down }) : null),
    bouton: (button, down) => suivre(boutons, button, down, { t: "button", button, down }),
    // Tout relâcher, dans l'ordre inverse des appuis.
    relacher() {
      const evs = [...[...codes].reverse().map((code) => ({ t: "code", code, down: false })),
        ...[...boutons].map((button) => ({ t: "button", button, down: false }))];
      codes.clear();
      boutons.clear();
      return evs;
    },
  };
}

function lire(cle) { try { return localStorage.getItem(cle) ?? ""; } catch { return ""; } }
function ecrire(cle, v) { try { localStorage.setItem(cle, v); } catch { /* navigation privée */ } }

// Sous-onglet Pilotage : `mountPilotage(conteneur, api)` → nettoyage.
export function mountPilotage(root, api) {
  const verrouClavier = Boolean(globalThis.navigator?.keyboard?.lock) && document.fullscreenEnabled !== false;
  const pointeur = "requestPointerLock" in document.documentElement
    && globalThis.matchMedia?.("(any-pointer: fine)").matches !== false;
  const cible = createCible(api, null, { onChange });
  const tenus = creerTenus();
  let capture = null;                                 // { vers, raw, complet, verrou, alive } pendant la capture
  let vitesse = lireVitesse(lire(VITESSE_CLE));
  let resteX = 0;
  let resteY = 0;

  const envoyer = (...evs) => { if (capture) cible.send(evs, capture.vers); };
  const regroupeur = creerRegroupeur((ev) => envoyer(ev), { intervalle: 16 });

  // --- surface de capture ---
  const titre = el("strong", { class: "pilot-title" });
  const aide = el("span", { class: "pilot-help" });
  const surface = el("div", {
    class: "pilot-pad", role: "button", tabindex: "0",
    "aria-label": "Piloter le PC : clavier et souris. Ctrl+Alt+Q pour quitter",
  }, icon("keyboard", 28), titre, aide);

  const complet = el("input", { type: "checkbox", role: "switch" });
  complet.checked = verrouClavier && lire(COMPLET_CLE) !== "non";
  complet.disabled = !verrouClavier;
  complet.addEventListener("change", () => { ecrire(COMPLET_CLE, complet.checked ? "oui" : "non"); dessiner(); });

  const valeur = el("output", { class: "mouse-sens-val" }, `×${vitesse.toFixed(1)}`);
  const curseur = el("input", {
    type: "range", min: String(SENSIBILITE.min), max: String(SENSIBILITE.max), step: String(SENSIBILITE.pas),
    value: String(vitesse), "aria-label": "Vitesse du pointeur",
  });
  curseur.addEventListener("input", () => {
    vitesse = lireVitesse(curseur.value);
    valeur.textContent = `×${vitesse.toFixed(1)}`;
    ecrire(VITESSE_CLE, String(vitesse));
  });
  const ancien = el("p", { class: "subtle", role: "status", hidden: true },
    "Ce PC a une version de CCS plus ancienne : Super seul et les touches maintenues n'y passent pas. Mettez-y ccs-desktop à jour.");

  function dessiner() {
    const m = cible.machine();
    const nom = m ? m.label || m.device : "";
    surface.classList.toggle("active", Boolean(capture));
    ancien.hidden = !m || Boolean(m.raw);
    if (capture) {
      titre.textContent = `Vous pilotez ${nom}`;
      aide.textContent = capture.verrou
        ? "Toutes les touches partent vers ce PC. Ctrl + Alt + Q pour quitter."
        : "Ctrl + Alt + Q ou Échap pour quitter.";
    } else if (!pointeur) {
      titre.textContent = "Il faut un ordinateur avec une souris";
      aide.textContent = "Sur un téléphone, utilisez les onglets Clavier et Souris.";
    } else {
      titre.textContent = nom ? `Cliquer pour piloter ${nom}` : "Aucun PC à piloter";
      aide.textContent = complet.checked
        ? "Plein écran, toutes les touches capturées, même Super et Alt+Tab. Ctrl + Alt + Q pour quitter."
        : "Clavier et souris ensemble. Ctrl + Alt + Q ou Échap pour quitter.";
    }
  }

  // Le PC visé a disparu ou changé pendant la capture : ne jamais envoyer les frappes ailleurs.
  function onChange(t) {
    page.classList.toggle("no-target", !t);
    if (capture && t !== capture.vers) {
      arreter();
      toast("Pilotage arrêté : le PC n'est plus annoncé.", { kind: "error" });
    }
    dessiner();
  }

  async function demarrer() {
    if (capture || !pointeur || !cible.ready()) return;
    const c = { vers: cible.target(), raw: Boolean(cible.machine()?.raw), complet: complet.checked, verrou: false, alive: null };
    capture = c;
    ecouter(true);
    try {
      // Le pointeur d'abord : le plein écran consomme le clic qui autorise les deux demandes.
      const verrou = surface.requestPointerLock();
      if (c.complet) {
        await surface.requestFullscreen({ navigationUI: "hide" });
        await navigator.keyboard.lock();
        c.verrou = true;
      }
      await verrou;
    } catch (e) {
      if (capture !== c) return;
      arreter();
      toast(`Capture impossible : ${e.message || e}`, { kind: "error" });
      return;
    }
    if (capture !== c) { liberer(); return; }          // quitté pendant l'ouverture
    if (c.raw) c.alive = setInterval(() => envoyer({ t: "alive" }), ALIVE_MS);
    dessiner();
  }

  function liberer() {
    try { navigator.keyboard?.unlock?.(); } catch { /* rien à libérer */ }
    if (document.pointerLockElement) document.exitPointerLock();
    if (document.fullscreenElement === surface) document.exitFullscreen().catch(() => {});
  }

  function arreter() {
    if (!capture) return;
    ecouter(false);
    clearInterval(capture.alive);
    regroupeur.arreter();
    const evs = tenus.relacher();
    if (evs.length) envoyer(...evs);
    capture = null;
    resteX = 0;
    resteY = 0;
    liberer();
    dessiner();
  }

  // --- événements pendant la capture (sur window, avant les raccourcis de CCS) ---
  const avaler = (e) => { e.preventDefault(); e.stopImmediatePropagation(); };
  const ecoutes = {
    keydown(e) {
      avaler(e);
      if (estSortie(e)) { arreter(); return; }
      if (!capture.raw) { const ev = depuisKeydown(e); if (ev) envoyer(ev); return; }
      const ev = e.repeat ? null : tenus.touche(e.code, true);   // la répétition est faite par le PC piloté
      if (ev) envoyer(ev);
    },
    keyup(e) {
      avaler(e);
      const ev = capture.raw ? tenus.touche(e.code, false) : null;
      if (ev) envoyer(ev);
    },
    mousemove(e) {
      if (document.pointerLockElement === surface) regroupeur.ajouter(e.movementX * vitesse, e.movementY * vitesse);
    },
    mousedown(e) { boutonSouris(e, true); },
    mouseup(e) { boutonSouris(e, false); },
    contextmenu: avaler,
    auxclick: avaler,
    click: avaler,
    blur() { arreter(); },
  };
  function boutonSouris(e, down) {
    avaler(e);
    if (down && document.pointerLockElement !== surface) return;
    const ev = BOUTONS[e.button] ? tenus.bouton(BOUTONS[e.button], down) : null;
    if (ev) { regroupeur.vider(); envoyer(ev); }
  }
  const molette = (e) => {
    avaler(e);
    let dx;
    let dy;
    [dx, resteX] = cransMolette(e.deltaX, e.deltaMode, resteX);
    [dy, resteY] = cransMolette(e.deltaY, e.deltaMode, resteY);
    if (dx || dy) envoyer({ t: "scroll", dx, dy });
  };
  const pointeurChange = () => { if (!document.pointerLockElement) arreter(); };
  const ecranChange = () => { if (capture?.complet && !document.fullscreenElement) arreter(); };
  const cache = () => { if (document.hidden) arreter(); };
  function ecouter(oui) {
    const f = oui ? "addEventListener" : "removeEventListener";
    for (const [type, fn] of Object.entries(ecoutes)) window[f](type, fn, true);
    window[f]("wheel", molette, { capture: true, passive: false });
    document[f]("pointerlockchange", pointeurChange);
    document[f]("fullscreenchange", ecranChange);
    document[f]("visibilitychange", cache);
  }

  surface.addEventListener("click", demarrer);
  surface.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); demarrer(); }
  });

  const page = el("div", { class: "settings-wrap net-page entree-page" },
    el("section", { class: "card flat section", "aria-label": "Pilotage" },
      el("h2", { class: "net-h2" }, icon("keyboard", 20), "Clavier et souris"),
      cible.box, ancien, surface,
      el("div", { class: "mouse-tools" },
        el("label", { class: "pilot-full" }, complet, el("span", {},
          el("strong", {}, "Capture complète"),
          el("small", { class: "subtle" }, verrouClavier
            ? "Plein écran : Super, Alt+Tab et Échap partent aussi vers le PC"
            : "Indisponible dans ce navigateur : ouvrez CCS dans Chrome, Edge, Brave ou Opera sur un ordinateur"))),
        el("label", { class: "mouse-sens" }, "Vitesse", curseur, valeur))));
  root.append(page);
  dessiner();
  const stop = cible.start();
  return () => { arreter(); stop(); };
}
