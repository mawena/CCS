// Sous-onglet Clavier de l'onglet Réseau : taper sur un PC à distance.
// Champ de saisie envoyé au fil de l'eau (keydown sur ordinateur, beforeinput et fin de
// composition pour le clavier virtuel du téléphone, qui annonce souvent « Unidentified »),
// ou texte envoyé d'un bloc ; touches spéciales, F1–F12 repliables, modificateurs à bascule
// (Ctrl, Alt, Maj, Super, appliqués à la touche suivante) et raccourcis courants.
// Événements `input.send` : { t: "text", text } et { t: "key", key, mods }.
import { el } from "./dom.js";
import { createCible } from "./entree.js";
import { icon } from "./reseau.js";

export const MODS = ["ctrl", "shift", "alt", "meta"];          // ordre canonique du protocole
export const MOD_LABELS = { ctrl: "Ctrl", alt: "Alt", shift: "Maj", meta: "Super" };
const MOD_KEYS = new Set(["Control", "Shift", "Alt", "AltGraph", "Meta", "OS", "Super", "Hyper", "CapsLock", "Fn"]);

// Touches spéciales : [nom KeyboardEvent.key, libellé, libellé accessible].
export const SPECIALES = [
  ["Escape", "Échap", "Échap"], ["Tab", "Tab ⇥", "Tabulation"], ["Enter", "Entrée ⏎", "Entrée"],
  ["Backspace", "⌫", "Effacer à gauche"], ["Delete", "Suppr", "Supprimer"],
  ["Home", "Début", "Début"], ["End", "Fin", "Fin"], ["PageUp", "PgPréc", "Page précédente"],
  ["PageDown", "PgSuiv", "Page suivante"],
];
export const FLECHES = [["ArrowUp", "↑", "Haut"], ["ArrowLeft", "←", "Gauche"], ["ArrowDown", "↓", "Bas"], ["ArrowRight", "→", "Droite"]];
export const FONCTIONS = Array.from({ length: 12 }, (_, i) => `F${i + 1}`);
export const RACCOURCIS = [
  { label: "Ctrl+C", title: "Copier", key: "c", mods: ["ctrl"] },
  { label: "Ctrl+V", title: "Coller", key: "v", mods: ["ctrl"] },
  { label: "Ctrl+Z", title: "Annuler", key: "z", mods: ["ctrl"] },
  { label: "Alt+Tab", title: "Changer de fenêtre", key: "Tab", mods: ["alt"] },
  { label: "Volume −", title: "Baisser le volume", key: "AudioVolumeDown", mods: [] },
  { label: "Volume +", title: "Monter le volume", key: "AudioVolumeUp", mods: [] },
  { label: "Muet", title: "Couper le son", key: "AudioVolumeMute", mods: [] },
];

// Modificateurs dans l'ordre du protocole, sans doublon ni inconnu.
export function normaliserMods(mods) {
  const set = new Set(mods || []);
  return MODS.filter((m) => set.has(m));
}

export function evenementTouche(key, mods = []) {
  return { t: "key", key, mods: normaliserMods(mods) };
}

// Applique les modificateurs à bascule à un événement : un texte d'un caractère devient une
// touche (Ctrl + c…) ; un texte plus long part tel quel (les bascules ne s'y appliquent pas).
export function avecMods(ev, mods) {
  const m = normaliserMods(mods);
  if (!ev || !m.length) return ev;
  if (ev.t === "key") return evenementTouche(ev.key, [...ev.mods, ...m]);
  if (ev.t === "text" && [...ev.text].length === 1) return evenementTouche(ev.text, m);
  return ev;
}

// keydown d'ordinateur → événement, ou null (composition en cours, touche inconnue ou
// modificateur seul : le texte arrivera par beforeinput ou à la fin de la composition).
export function depuisKeydown(e) {
  if (!e || e.isComposing || e.keyCode === 229) return null;
  const key = e.key;
  if (!key || key === "Unidentified" || key === "Process" || key === "Dead" || MOD_KEYS.has(key)) return null;
  const mods = [e.ctrlKey && "ctrl", e.shiftKey && "shift", e.altKey && "alt", e.metaKey && "meta"].filter(Boolean);
  // Caractère imprimable sans Ctrl/Alt/Super : du texte (Maj est déjà dans le caractère).
  if ([...key].length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) return { t: "text", text: key };
  return evenementTouche(key, mods);
}

// beforeinput (clavier virtuel du téléphone) → événement, ou null s'il faut laisser faire
// (composition : le mot part à compositionend).
export function depuisSaisie(e) {
  if (!e) return null;
  switch (e.inputType) {
    case "insertText": case "insertReplacementText": case "insertFromPaste":
      return e.data ? { t: "text", text: e.data } : null;
    case "insertLineBreak": case "insertParagraph": return evenementTouche("Enter");
    case "deleteContentBackward": case "deleteWordBackward": return evenementTouche("Backspace");
    case "deleteContentForward": case "deleteWordForward": return evenementTouche("Delete");
    default: return null;
  }
}

// Sous-onglet Clavier : `mountClavier(conteneur, api)` → nettoyage.
export function mountClavier(root, api) {
  const actives = new Set();                          // modificateurs à bascule
  const modBtns = {};
  const cible = createCible(api, "keyboard", { onChange: (t) => { page.classList.toggle("no-target", !t); } });

  function relacherMods() {
    actives.clear();
    for (const b of Object.values(modBtns)) b.setAttribute("aria-pressed", "false");
  }
  function envoyer(ev) {
    if (!ev) return;
    const final = avecMods(ev, [...actives]);
    if (final !== ev || ev.t === "key") relacherMods();
    cible.send([final]);
  }
  const touche = (key, mods = []) => envoyer(evenementTouche(key, mods));

  // --- saisie au fil de l'eau ---
  const live = el("input", {
    type: "text", class: "kbd-live", autocomplete: "off", autocapitalize: "off", spellcheck: "false",
    "aria-label": "Taper au fil de l'eau", placeholder: "Touchez ici et tapez…", enterkeyhint: "send",
  });
  live.setAttribute("autocorrect", "off");
  live.addEventListener("keydown", (e) => {
    const ev = depuisKeydown(e);
    if (!ev) return;
    e.preventDefault();
    envoyer(ev);
  });
  live.addEventListener("beforeinput", (e) => {
    const ev = depuisSaisie(e);
    if (!ev) return;                                  // composition : attendre compositionend
    e.preventDefault();
    envoyer(ev);
  });
  live.addEventListener("compositionend", (e) => {
    if (e.data) envoyer({ t: "text", text: e.data });
    setTimeout(() => { live.value = ""; }, 0);
  });
  live.addEventListener("input", (e) => { if (!e.isComposing) live.value = ""; });

  // --- texte d'un bloc ---
  const bloc = el("textarea", { class: "kbd-block", rows: "4", "aria-label": "Texte à envoyer", placeholder: "Texte à envoyer d'un coup…" });
  const envoyerBloc = el("button", { type: "button", class: "small primary net-btn" }, icon("play", 14), "Envoyer le texte");
  envoyerBloc.addEventListener("click", async () => {
    if (!bloc.value) return;
    envoyerBloc.disabled = true;
    try { if (await cible.send([{ t: "text", text: bloc.value }])) bloc.value = ""; } finally { envoyerBloc.disabled = false; }
  });
  const liveBox = el("div", { class: "kbd-mode" }, live,
    el("p", { class: "subtle kbd-hint" }, "Chaque touche part aussitôt. Les bascules Ctrl, Alt, Maj et Super s'appliquent à la touche suivante."));
  const blocBox = el("div", { class: "kbd-mode", hidden: true }, bloc, el("div", { class: "kbd-row" }, envoyerBloc));
  const modeLive = el("button", { type: "button", class: "small", "aria-pressed": "true" }, "Au fil de l'eau");
  const modeBloc = el("button", { type: "button", class: "small", "aria-pressed": "false" }, "D'un bloc");
  const choisirMode = (bloc_) => {
    modeLive.setAttribute("aria-pressed", String(!bloc_));
    modeBloc.setAttribute("aria-pressed", String(bloc_));
    liveBox.hidden = bloc_;
    blocBox.hidden = !bloc_;
  };
  modeLive.addEventListener("click", () => { choisirMode(false); live.focus(); });
  modeBloc.addEventListener("click", () => { choisirMode(true); bloc.focus(); });

  // --- modificateurs, touches et raccourcis ---
  const modsRow = el("div", { class: "kbd-grid kbd-mods", role: "group", "aria-label": "Modificateurs" });
  for (const m of ["ctrl", "alt", "shift", "meta"]) {
    const b = el("button", { type: "button", class: "kbd-key kbd-mod", "aria-pressed": "false" }, MOD_LABELS[m]);
    b.addEventListener("click", () => {
      if (actives.has(m)) actives.delete(m); else actives.add(m);
      b.setAttribute("aria-pressed", String(actives.has(m)));
    });
    modBtns[m] = b;
    modsRow.append(b);
  }
  const bouton = ([key, label, aria], cls = "") => {
    const b = el("button", { type: "button", class: `kbd-key ${cls}`.trim(), "aria-label": aria, title: aria }, label);
    b.addEventListener("click", () => touche(key));
    return b;
  };
  const speciales = el("div", { class: "kbd-grid", role: "group", "aria-label": "Touches spéciales" }, ...SPECIALES.map((k) => bouton(k)));
  const fleches = el("div", { class: "kbd-arrows", role: "group", "aria-label": "Flèches" },
    ...FLECHES.map((k) => bouton(k, `kbd-${k[0].slice(5).toLowerCase()}`)));
  const fonctions = el("details", { class: "kbd-fn" },
    el("summary", {}, "Touches F1 à F12"),
    el("div", { class: "kbd-grid" }, ...FONCTIONS.map((f) => bouton([f, f, f]))));
  const raccourcis = el("div", { class: "kbd-grid kbd-shortcuts", role: "group", "aria-label": "Raccourcis" },
    ...RACCOURCIS.map((r) => {
      const b = el("button", { type: "button", class: "kbd-key", title: r.title }, r.label);
      b.addEventListener("click", () => touche(r.key, r.mods));
      return b;
    }));

  const page = el("div", { class: "settings-wrap net-page entree-page" },
    el("section", { class: "card flat section", "aria-label": "Clavier" },
      el("h2", { class: "net-h2" }, icon("keyboard", 20), "Clavier"),
      cible.box,
      el("div", { class: "seg kbd-modes", role: "group", "aria-label": "Mode de saisie" }, modeLive, modeBloc),
      liveBox, blocBox),
    el("section", { class: "card flat section", "aria-label": "Touches" },
      el("h2", { class: "net-h2" }, icon("key", 20), "Touches"),
      modsRow, speciales, fleches, fonctions),
    el("section", { class: "card flat section", "aria-label": "Raccourcis" },
      el("h2", { class: "net-h2" }, icon("bolt", 20), "Raccourcis"), raccourcis));
  root.append(page);
  return cible.start();
}
