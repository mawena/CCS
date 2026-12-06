// Sous-onglet Souris de l'onglet Réseau : piloter le pointeur d'un PC à distance.
// Grand pavé tactile (pointer events) : glisser déplace (avec une légère accélération), un
// toucher fait un clic gauche, deux doigts font défiler, deux doigts touchés ensemble font un
// clic droit, un appui long puis un glisser fait un glisser-déposer. Boutons gauche, milieu et
// droit ; sensibilité retenue dans le navigateur. Les déplacements sont regroupés : un envoi
// toutes les 16 à 30 ms au plus, en cumulant dx et dy.
// Événements `input.send` : move, click, button, scroll (en crans).
import { el } from "./dom.js";
import { createCible } from "./entree.js";
import { icon } from "./reseau.js";

export const SENSIBILITE_CLE = "ccs.souris.sensibilite";
export const SENSIBILITE = { min: 0.5, max: 3, pas: 0.1, defaut: 1.2 };
export const PIXELS_PAR_CRAN = 24;                    // glisser de deux doigts → crans de molette
const TAP_MS = 250;                                   // toucher bref = clic
const APPUI_LONG_MS = 450;                            // appui long = début de glisser-déposer
const SEUIL_PX = 8;                                   // au-delà, le doigt a bougé

export function borner(v, min, max) { return Math.min(max, Math.max(min, v)); }

// Légère accélération : ×1 pour un mouvement lent, jusqu'à ×2,5 pour un geste rapide.
export function accelerer(d, sensibilite = 1) {
  const facteur = 1 + Math.min(Math.abs(d), 24) / 16;
  return d * sensibilite * facteur;
}

export function lireSensibilite(texte) {
  const v = Number.parseFloat(texte);
  return Number.isFinite(v) ? borner(v, SENSIBILITE.min, SENSIBILITE.max) : SENSIBILITE.defaut;
}

// Regroupeur des déplacements : cumule dx et dy, envoie au plus un « move » par intervalle
// (borné à 16–30 ms), en pixels entiers ; le reste fractionnaire attend l'envoi suivant.
// `horloge` et `minuteur` se remplacent dans les tests.
export function creerRegroupeur(envoyer, { intervalle = 24, horloge = () => Date.now(), minuteur = setTimeout, annuler = clearTimeout } = {}) {
  const pas = borner(intervalle, 16, 30);
  let dx = 0;
  let dy = 0;
  let dernier = -Infinity;
  let attente = null;

  function vider() {
    if (attente !== null) { annuler(attente); attente = null; }
    const ix = Math.trunc(dx);
    const iy = Math.trunc(dy);
    if (!ix && !iy) return null;
    dx -= ix;
    dy -= iy;
    dernier = horloge();
    const ev = { t: "move", dx: ix, dy: iy };
    envoyer(ev);
    return ev;
  }

  function ajouter(ddx, ddy) {
    dx += ddx;
    dy += ddy;
    if (attente !== null) return;
    const reste = pas - (horloge() - dernier);
    if (reste <= 0) vider();
    else attente = minuteur(() => { attente = null; vider(); }, reste);
  }

  function arreter() {
    if (attente !== null) { annuler(attente); attente = null; }
    dx = 0;
    dy = 0;
  }

  return { ajouter, vider, arreter, intervalle: pas, cumul: () => ({ dx, dy }) };
}

// Défilement : pixels cumulés → crans entiers (le reste est gardé). Renvoie [crans, reste].
export function crans(pixels, pas = PIXELS_PAR_CRAN) {
  const n = Math.trunc(pixels / pas);
  return [n, pixels - n * pas];
}

// Sous-onglet Souris : `mountSouris(conteneur, api)` → nettoyage.
export function mountSouris(root, api) {
  const cible = createCible(api, "mouse", { onChange: (t) => { page.classList.toggle("no-target", !t); } });
  let sensibilite = SENSIBILITE.defaut;
  try { sensibilite = lireSensibilite(localStorage.getItem(SENSIBILITE_CLE) ?? ""); } catch { /* rien */ }

  const send = (...events) => cible.send(events);
  const regroupeur = creerRegroupeur((ev) => send(ev));
  const clic = (button, count = 1) => { regroupeur.vider(); send({ t: "click", button, count }); };

  // --- pavé tactile ---
  const pave = el("div", {
    class: "mouse-pad", role: "application", tabindex: "0",
    "aria-label": "Pavé tactile : glisser pour déplacer, toucher pour cliquer, deux doigts pour défiler ou clic droit",
  }, el("span", { class: "mouse-pad-hint" }, "Glisser · toucher = clic · 2 doigts = défiler / clic droit · appui long = glisser-déposer"));

  const doigts = new Map();                           // pointerId → { x, y, x0, y0 }
  let geste = null;                                   // { t0, max, bouge, glisser, appuiLong, sx, sy }

  const finAppuiLong = () => { if (geste?.appuiLong) { clearTimeout(geste.appuiLong); geste.appuiLong = null; } };

  pave.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    try { pave.setPointerCapture(e.pointerId); } catch { /* pointeur déjà relâché */ }
    doigts.set(e.pointerId, { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY });
    if (!geste) {
      geste = { t0: Date.now(), max: 1, bouge: false, glisser: false, appuiLong: null, sx: 0, sy: 0 };
      geste.appuiLong = setTimeout(() => {
        if (!geste || geste.bouge || doigts.size !== 1) return;
        geste.glisser = true;                         // appui long : bouton gauche tenu
        pave.classList.add("dragging");
        try { navigator.vibrate?.(20); } catch { /* sans vibreur */ }
        send({ t: "button", button: "left", down: true });
      }, APPUI_LONG_MS);
    } else {
      geste.max = Math.max(geste.max, doigts.size);
      finAppuiLong();
    }
  });

  pave.addEventListener("pointermove", (e) => {
    const d = doigts.get(e.pointerId);
    if (!d || !geste) return;
    e.preventDefault();
    const ddx = e.clientX - d.x;
    const ddy = e.clientY - d.y;
    d.x = e.clientX;
    d.y = e.clientY;
    if (Math.hypot(d.x - d.x0, d.y - d.y0) > SEUIL_PX) { geste.bouge = true; finAppuiLong(); }
    if (doigts.size >= 2) {
      // défilement : moyenne des doigts (chaque doigt compte pour sa part), sens « naturel »
      [geste.sx, geste.sy] = [geste.sx - ddx / doigts.size, geste.sy - ddy / doigts.size];
      const [cx, rx] = crans(geste.sx);
      const [cy, ry] = crans(geste.sy);
      if (cx || cy) { geste.sx = rx; geste.sy = ry; send({ t: "scroll", dx: cx, dy: cy }); }
    } else if (geste.max === 1 || geste.glisser) {
      regroupeur.ajouter(accelerer(ddx, sensibilite), accelerer(ddy, sensibilite));
    }
  });

  const relacher = (e) => {
    if (!doigts.delete(e.pointerId) || !geste) return;
    if (doigts.size) return;                          // attendre que tous les doigts soient levés
    finAppuiLong();
    const g = geste;
    geste = null;
    regroupeur.vider();
    if (g.glisser) { pave.classList.remove("dragging"); send({ t: "button", button: "left", down: false }); return; }
    if (e.type === "pointercancel" || g.bouge) return;
    const duree = Date.now() - g.t0;
    if (g.max >= 2 && duree < TAP_MS * 1.4) clic("right");
    else if (g.max === 1 && duree < TAP_MS) clic("left");
  };
  pave.addEventListener("pointerup", relacher);
  pave.addEventListener("pointercancel", relacher);
  pave.addEventListener("contextmenu", (e) => e.preventDefault());
  // Molette d'une vraie souris (ordinateur) : un cran par geste de molette.
  pave.addEventListener("wheel", (e) => {
    e.preventDefault();
    const sy = Math.sign(e.deltaY);
    const sx = Math.sign(e.deltaX);
    if (sx || sy) send({ t: "scroll", dx: sx, dy: sy });
  });

  // --- boutons ---
  const boutons = el("div", { class: "mouse-buttons", role: "group", "aria-label": "Boutons de la souris" },
    ...[["left", "Gauche"], ["middle", "Milieu"], ["right", "Droit"]].map(([b, label]) => {
      const btn = el("button", { type: "button", class: `mouse-btn mouse-${b}`, "aria-label": `Clic ${label.toLowerCase()}` }, label);
      btn.addEventListener("click", () => clic(b));
      return btn;
    }));
  const double = el("button", { type: "button", class: "small net-btn" }, "Double-clic");
  double.addEventListener("click", () => clic("left", 2));

  // --- sensibilité ---
  const valeur = el("output", { class: "mouse-sens-val" }, `×${sensibilite.toFixed(1)}`);
  const curseur = el("input", {
    type: "range", min: String(SENSIBILITE.min), max: String(SENSIBILITE.max), step: String(SENSIBILITE.pas),
    value: String(sensibilite), "aria-label": "Sensibilité",
  });
  curseur.addEventListener("input", () => {
    sensibilite = lireSensibilite(curseur.value);
    valeur.textContent = `×${sensibilite.toFixed(1)}`;
    try { localStorage.setItem(SENSIBILITE_CLE, String(sensibilite)); } catch { /* navigation privée */ }
  });

  const page = el("div", { class: "settings-wrap net-page entree-page" },
    el("section", { class: "card flat section", "aria-label": "Souris" },
      el("h2", { class: "net-h2" }, icon("mouse", 20), "Souris"),
      cible.box, pave, boutons,
      el("div", { class: "mouse-tools" },
        el("label", { class: "mouse-sens" }, "Sensibilité", curseur, valeur), double)));
  root.append(page);
  const stop = cible.start();
  return () => { stop(); regroupeur.arreter(); finAppuiLong(); };
}
