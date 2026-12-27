// Jeu d'icônes unique de l'interface web : icônes au trait recopiées de Lucide (https://lucide.dev,
// licence ISC, © Lucide Contributors). Les tracés sont écrits ici à la main : ni réseau, ni npm.
//
// Style commun : grille 24 × 24, trait de 1,75 px à la couleur du texte (currentColor), extrémités et
// jointures arrondies, sans remplissage, 18 px par défaut, aria-hidden="true" (icône décorative :
// le nom accessible est porté par le bouton, par aria-label et title).
//
// Utilisation :
//   import { svgIcon } from "./icons.js";
//   el("button", { class: "flat icon-btn", "aria-label": "Fermer", title: "Fermer" }, svgIcon("x"));
//   svgIcon("folder", { size: 20, cls: "big" });  // → <svg class="ico big" width="20" …>
//   svgIcon("inconnue", { fallback: "file" });    // nom absent → icône de repli
//   svgIcon([["path", { d: "M4 12h16" }]]);       // formes données directement
//
// Le SVG est construit nœud par nœud (createElementNS, jamais innerHTML). Chaque icône est une
// liste de formes [[balise, attributs], ...], le format qu'utilise déjà chat-message.js (icon(shapes)) :
// les fichiers chat*.js pourront passer sur svgIcon sans changer leurs données. hasIcon(name) dit
// si un nom existe ; ICON_NAMES liste les noms (alias compris).

const NS = "http://www.w3.org/2000/svg";

const p = (d) => ["path", { d }];
const c = (cx, cy, r) => ["circle", { cx, cy, r }];
const r = (x, y, width, height, rx = 2) => ["rect", { x, y, width, height, rx }];

const FILE = [p("M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"), p("M14 2v4a2 2 0 0 0 2 2h4")];
const FOLDER = p("M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z");
const TRAY = p("M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4");
const LENS = [c(11, 11, 8), p("m21 21-4.3-4.3")];

const ICONS = {
  // navigation et écrans
  house: [p("M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"),
    p("M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z")],
  messages: [p("M14 9a2 2 0 0 1-2 2H6l-4 4V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z"), p("M18 9h2a2 2 0 0 1 2 2v11l-4-4h-6a2 2 0 0 1-2-2v-1")],
  message: [p("M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z")],
  globe: [c(12, 12, 10), p("M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"), p("M2 12h20")],
  folder: [FOLDER],
  "folder-plus": [FOLDER, p("M12 10v6"), p("M9 13h6")],
  "folder-open": [p("m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2")],
  waves: [p("M2 10v3"), p("M6 6v11"), p("M10 3v18"), p("M14 8v8"), p("M18 5v14"), p("M22 10v3")],
  mic: [p("M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"), p("M19 10v2a7 7 0 0 1-14 0v-2"), p("M12 19v3")],
  "chart-column": [p("M3 3v16a2 2 0 0 0 2 2h16"), p("M18 17V9"), p("M13 17V5"), p("M8 17v-3")],
  "chart-pie": [p("M21 12c.552 0 1.005-.449.95-.998a10 10 0 0 0-8.953-8.951c-.55-.055-.998.398-.998.95v8a1 1 0 0 0 1 1z"),
    p("M21.21 15.89A10 10 0 1 1 8 2.83")],
  gauge: [p("m12 14 4-4"), p("M3.34 19a10 10 0 1 1 17.32 0")],
  users: [p("M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"), c(9, 7, 4), p("M22 21v-2a4 4 0 0 0-3-3.87"), p("M16 3.13a4 4 0 0 1 0 7.75")],
  settings: [p("M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"),
    c(12, 12, 3)],
  search: LENS,
  "zoom-in": [...LENS, p("M11 8v6"), p("M8 11h6")],
  "zoom-out": [...LENS, p("M8 11h6")],
  menu: [p("M4 6h16"), p("M4 12h16"), p("M4 18h16")],
  "panel-left": [r(3, 3, 18, 18), p("M9 3v18")],
  columns: [r(3, 3, 18, 18), p("M12 3v18")],
  "layout-grid": [r(3, 3, 7, 7, 1), r(14, 3, 7, 7, 1), r(14, 14, 7, 7, 1), r(3, 14, 7, 7, 1)],
  list: [p("M3 6h.01"), p("M3 12h.01"), p("M3 18h.01"), p("M8 6h13"), p("M8 12h13"), p("M8 18h13")],
  help: [c(12, 12, 10), p("M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"), p("M12 17h.01")],
  ellipsis: [c(12, 12, 1), c(19, 12, 1), c(5, 12, 1)],

  // flèches et chevrons
  "arrow-left": [p("m12 19-7-7 7-7"), p("M19 12H5")],
  "arrow-down": [p("M12 5v14"), p("m19 12-7 7-7-7")],
  "arrow-up": [p("m5 12 7-7 7 7"), p("M12 19V5")],
  "arrow-up-down": [p("m21 16-4 4-4-4"), p("M17 20V4"), p("m3 8 4-4 4 4"), p("M7 4v16")],
  "arrow-right-left": [p("m16 3 4 4-4 4"), p("M20 7H4"), p("m8 21-4-4 4-4"), p("M4 17h16")],
  "chevron-down": [p("m6 9 6 6 6-6")],
  "chevron-up": [p("m18 15-6-6-6 6")],
  "chevron-left": [p("m15 18-6-6 6-6")],
  "chevron-right": [p("m9 18 6-6-6-6")],
  refresh: [p("M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"), p("M21 3v5h-5"),
    p("M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"), p("M8 16H3v5")],
  "external-link": [p("M15 3h6v6"), p("M10 14 21 3"), p("M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6")],
  maximize: [p("M8 3H5a2 2 0 0 0-2 2v3"), p("M21 8V5a2 2 0 0 0-2-2h-3"), p("M3 16v3a2 2 0 0 0 2 2h3"), p("M16 21h3a2 2 0 0 0 2-2v-3")],
  minimize: [p("M8 3v3a2 2 0 0 1-2 2H3"), p("M21 8h-3a2 2 0 0 1-2-2V3"), p("M3 16h3a2 2 0 0 1 2 2v3"), p("M16 21v-3a2 2 0 0 1 2-2h3")],

  // actions
  plus: [p("M5 12h14"), p("M12 5v14")],
  x: [p("M18 6 6 18"), p("m6 6 12 12")],
  check: [p("M20 6 9 17l-5-5")],
  copy: [r(8, 8, 14, 14), p("M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2")],
  pencil: [p("M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z"),
    p("m15 5 4 4")],
  trash: [p("M3 6h18"), p("M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"), p("M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"), p("M10 11v6"), p("M14 11v6")],
  reply: [p("m9 14-5-5 5-5"), p("M4 9h10.5a5.5 5.5 0 0 1 0 11H11")],
  tag: [p("M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"),
    ["circle", { cx: 7.5, cy: 7.5, r: 0.5, fill: "currentColor" }]],
  paperclip: [p("m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48")],
  star: [p("M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.123 2.123 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.123 2.123 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.122 2.122 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.122 2.122 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.122 2.122 0 0 0 1.597-1.16z")],
  pin: [p("M12 17v5"), p("M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z")],
  send: [p("M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"),
    p("m21.854 2.147-10.94 10.939")],
  download: [p("M12 15V3"), TRAY, p("m7 10 5 5 5-5")],
  upload: [p("M12 3v12"), p("m17 8-5-5-5 5"), TRAY],
  paste: [r(8, 2, 8, 4, 1), p("M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2")],
  scissors: [c(6, 6, 3), c(6, 18, 3), p("M20 4 8.12 15.88"), p("M14.47 14.48 20 20"), p("M8.12 8.12 12 12")],
  eye: [p("M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"), c(12, 12, 3)],
  "wrap-text": [p("M3 6h18"), p("M3 12h15a3 3 0 1 1 0 6h-4"), p("m16 16-2 2 2 2"), p("M3 18h7")],

  // lecture
  play: [p("M6 3l14 9-14 9z")],
  pause: [r(14, 4, 4, 16, 1), r(6, 4, 4, 16, 1)],
  stop: [r(5, 5, 14, 14)],
  "skip-back": [p("M19 20 9 12l10-8z"), p("M5 19V5")],
  "skip-forward": [p("M5 4l10 8-10 8z"), p("M19 5v14")],
  volume: [p("M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z"),
    p("M16 9a5 5 0 0 1 0 6"), p("M19.364 18.364a9 9 0 0 0 0-12.728")],
  music: [p("M9 18V5l12-2v13"), c(6, 18, 3), c(18, 16, 3)],

  // états
  "circle-check": [c(12, 12, 10), p("m9 12 2 2 4-4")],
  "circle-x": [c(12, 12, 10), p("m15 9-6 6"), p("m9 9 6 6")],
  "shopping-cart": [c(8, 21, 1), c(19, 21, 1), p("M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12")],
  "triangle-alert": [p("m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"), p("M12 9v4"), p("M12 17h.01")],
  dot: [["circle", { cx: 12, cy: 12, r: 3, fill: "currentColor" }]],

  // machines, réseau, système
  terminal: [p("m4 17 6-6-6-6"), p("M12 19h8")],
  "git-branch": [p("M6 3v12"), c(18, 6, 3), c(6, 18, 3), p("M18 9a9 9 0 0 1-9 9")],
  server: [r(2, 2, 20, 8), r(2, 14, 20, 8), p("M6 6h.01"), p("M6 18h.01")],
  monitor: [r(2, 3, 20, 14), p("M8 21h8"), p("M12 17v4")],
  laptop: [p("M18 5a2 2 0 0 1 2 2v8.526a2 2 0 0 0 .212.897l1.068 2.127a1 1 0 0 1-.9 1.45H3.62a1 1 0 0 1-.9-1.45l1.068-2.127A2 2 0 0 0 4 15.526V7a2 2 0 0 1 2-2z"),
    p("M20.054 15.987H3.946")],
  smartphone: [r(5, 2, 14, 20), p("M12 18h.01")],
  // iPhone : téléphone à encoche (dérivé de smartphone)
  apple: [r(5, 2, 14, 20, 3), p("M10 5h4"), p("M11 19h2")],
  cloud: [p("M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z")],
  user: [p("M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"), c(12, 7, 4)],
  cpu: [r(4, 4, 16, 16), r(9, 9, 6, 6, 1), p("M15 2v2"), p("M15 20v2"), p("M2 15h2"), p("M2 9h2"), p("M20 15h2"), p("M20 9h2"), p("M9 2v2"), p("M9 20v2")],
  key: [p("m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"), p("m21 2-9.6 9.6"), c(7.5, 15.5, 5.5)],
  lock: [r(3, 11, 18, 11), p("M7 11V7a5 5 0 0 1 10 0v4")],
  "log-out": [p("M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"), p("M16 17l5-5-5-5"), p("M21 12H9")],
  shield: [p("M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z")],
  network: [r(16, 16, 6, 6, 1), r(2, 16, 6, 6, 1), r(9, 2, 6, 6, 1), p("M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3"), p("M12 12V8")],
  // relais : un nœud central relié aux quatre côtés
  relay: [r(9, 9, 6, 6, 1), p("M4 12h5"), p("M15 12h5"), p("M12 4v5"), p("M12 15v5")],
  zap: [p("M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z")],
  activity: [p("M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2")],
  keyboard: [r(2, 4, 20, 16), p("M6 8h.01"), p("M10 8h.01"), p("M14 8h.01"), p("M18 8h.01"), p("M8 12h.01"), p("M12 12h.01"), p("M16 12h.01"), p("M7 16h10")],
  mouse: [r(5, 2, 14, 20, 7), p("M12 6v4")],
  "life-buoy": [c(12, 12, 10), c(12, 12, 4), p("m4.93 4.93 4.24 4.24"), p("m14.83 9.17 4.24-4.24"), p("m14.83 14.83 4.24 4.24"), p("m9.17 14.83-4.24 4.24")],

  // fichiers
  file: FILE,
  "file-text": [...FILE, p("M10 9H8"), p("M16 13H8"), p("M16 17H8")],
  "file-doc": [...FILE, p("M16 13H8"), p("M12 17H8")],
  "file-code": [...FILE, p("m10 12.5-2 2.5 2 2.5"), p("m14 12.5 2 2.5-2 2.5")],
  "file-config": [...FILE, p("M8 13h2"), p("M14 13h2"), p("M8 17h5")],
  "file-plus": [...FILE, p("M9 15h6"), p("M12 18v-6")],
  image: [r(3, 3, 18, 18), c(9, 9, 2), p("m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21")],
  archive: [r(2, 3, 20, 5, 1), p("M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"), p("M10 12h4")],
  media: [r(3, 3, 18, 18), p("m9 8 6 4-6 4Z")],
  // Outils du fil (cartes d'outil de Claude) et états des tâches.
  "file-pen": [p("M12.5 22H18a2 2 0 0 0 2-2V7l-5-5H6a2 2 0 0 0-2 2v9.5"), p("M14 2v4a2 2 0 0 0 2 2h4"),
    p("M13.378 15.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z")],
  "file-search": [...FILE, c(11.5, 14.5, 2.5), p("M13.3 16.3 15 18")],
  "folder-search": [p("M10.7 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v4.1"),
    c(17, 17, 3), p("m21 21-1.9-1.9")],
  bot: [p("M12 8V4H8"), r(4, 8, 16, 12), p("M2 14h2"), p("M20 14h2"), p("M15 13v2"), p("M9 13v2")],
  "list-checks": [p("m3 17 2 2 4-4"), p("m3 7 2 2 4-4"), p("M13 6h8"), p("M13 12h8"), p("M13 18h8")],
  plug: [p("M12 22v-5"), p("M9 8V2"), p("M15 8V2"), p("M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z")],
  "notebook-pen": [p("M13.4 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7.4"), p("M2 6h4"), p("M2 10h4"),
    p("M2 14h4"), p("M2 18h4"), p("M21.378 5.626a1 1 0 1 0-3.004-3.004l-5.01 5.012a2 2 0 0 0-.506.854l-.837 2.87a.5.5 0 0 0 .62.62l2.87-.837a2 2 0 0 0 .854-.506z")],
  sparkles: [p("M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"),
    p("M20 3v4"), p("M22 5h-4")],
  "message-question": [p("M7.9 20A9 9 0 1 0 4 16.1L2 22Z"), p("M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"), p("M12 17h.01")],
  wrench: [p("M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z")],
  circle: [c(12, 12, 10)],
  "circle-dot": [c(12, 12, 10), c(12, 12, 1)],
  "circle-play": [c(12, 12, 10), p("m10 8 6 4-6 4Z")],
  square: [r(5, 5, 14, 14)],
};

// Anciens noms (volet Fichiers, page Réseau) et synonymes → nom du jeu.
const ALIASES = {
  home: "house", chat: "messages", "help-circle": "help", more: "ellipsis", close: "x", save: "check", edit: "pencil",
  back: "chevron-left", chevron: "chevron-right", dir: "folder", open: "folder-open", "new-dir": "folder-plus",
  "new-file": "file-plus", text: "file-text", doc: "file-doc", code: "file-code", config: "file-config",
  cut: "scissors", grid: "layout-grid", wrap: "wrap-text", fit: "maximize", external: "external-link",
  warning: "triangle-alert", error: "circle-x", ok: "circle-check", bolt: "zap", pulse: "activity",
  sound: "volume", life: "life-buoy", arrows: "arrow-right-left", mesh: "network", desktop: "monitor",
  phone: "smartphone", chart: "chart-column", "git": "git-branch", trash2: "trash", sidebar: "panel-left",
  split: "columns", gear: "settings", pending: "circle", running: "circle-play", stopped: "square", done: "circle-check",
};

export const ICON_NAMES = Object.freeze([...Object.keys(ICONS), ...Object.keys(ALIASES)].sort());

function shapesOf(name) {
  if (Array.isArray(name)) return name;
  return ICONS[name] || ICONS[ALIASES[name]] || null;
}

export function hasIcon(name) { return Boolean(shapesOf(name)); }

// SVG d'une icône ; size en px (18 par défaut), cls : classes ajoutées à base (« ico » par défaut ;
// base: "" pour une icône dont la taille vient seulement de ses attributs ou de sa propre classe).
export function svgIcon(name, { size = 18, cls = "", base = "ico", fallback = "dot", strokeWidth = 1.75 } = {}) {
  const svg = document.createElementNS(NS, "svg");
  const klass = [base, cls].filter(Boolean).join(" ");
  const attrs = { ...(klass ? { class: klass } : {}), viewBox: "0 0 24 24", width: String(size), height: String(size),
    fill: "none", stroke: "currentColor", "stroke-width": String(strokeWidth), "stroke-linecap": "round",
    "stroke-linejoin": "round", "aria-hidden": "true", focusable: "false" };
  for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
  for (const [tag, a] of shapesOf(name) || shapesOf(fallback) || ICONS.dot) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(a)) node.setAttribute(k, String(v));
    svg.append(node);
  }
  return svg;
}

// Icône d'un outil de Claude dans le fil (carte d'outil, commande « ! », carte de sous-agent).
// Outils MCP (mcp__serveur__outil) → prise ; outil inconnu → clé à molette.
const TOOL_ICONS = {
  Bash: "terminal", BashOutput: "terminal", KillShell: "terminal", Shell: "terminal", Read: "file-text",
  Edit: "file-pen", MultiEdit: "file-pen", Write: "file-plus", NotebookEdit: "notebook-pen", NotebookRead: "notebook-pen",
  Grep: "file-search", Glob: "folder-search", LS: "folder", WebFetch: "globe", WebSearch: "search",
  Task: "bot", Agent: "bot", TodoWrite: "list-checks", Skill: "sparkles", AskUserQuestion: "message-question",
  ExitPlanMode: "list-checks", ToolSearch: "search",
};
export function toolIcon(name, { size = 15, cls = "tool-ico" } = {}) {
  const key = String(name || "");
  const icon = TOOL_ICONS[key] || (key.startsWith("mcp__") ? "plug" : "wrench");
  return svgIcon(icon, { size, cls });
}
