"use strict";
const path = require("path");
const { app, BrowserWindow, Menu, Tray, shell, ipcMain, nativeImage, screen, session } = require("electron");
const { DEFAUT, normaliser, interne } = require("./serveur");
const etat = require("./etat");

const FICHIER = () => path.join(app.getPath("userData"), "reglages.json");
const ICONE = path.join(__dirname, "..", "build", "icon.png");
let reglages = { serveur: "", fenetre: null, maximisee: false, reduireAuTray: true };
let fenetre = null;
let tray = null;
let quitter = false;

function sauver() { try { etat.ecrire(FICHIER(), reglages); } catch (e) { /* disque plein : tant pis */ } }
function serveur() { return reglages.serveur || ""; }

function pageLocale(params) {
  return fenetre.loadFile(path.join(__dirname, "hors-ligne.html"), { query: params || {} });
}

function charger() {
  if (!fenetre) return;
  if (!serveur()) { pageLocale({ premier: "1" }); return; }
  fenetre.loadURL(serveur()).catch(() => { /* did-fail-load s'en occupe */ });
}

async function changerServeur(texte) {
  const url = normaliser(texte);
  if (!url) return { erreur: "Adresse invalide. Exemple : ccs.mawena.cloud" };
  reglages.serveur = url;
  sauver();
  autoriserSession();
  charger();
  return { ok: true };
}

function autoriserSession() {
  const s = session.defaultSession;
  const ok = (wc, perm) => {
    const origine = wc && wc.getURL ? wc.getURL() : "";
    if (!serveur() || !interne(origine, serveur())) return false;
    return ["notifications", "media", "clipboard-read", "clipboard-sanitized-write", "fullscreen"].includes(perm);
  };
  s.setPermissionRequestHandler((wc, perm, cb) => cb(ok(wc, perm)));
  s.setPermissionCheckHandler((wc, perm) => ok(wc, perm));
}

function creerFenetre() {
  const zones = screen.getAllDisplays().map((d) => d.workArea);
  const b = reglages.fenetre;
  const place = etat.visible(b, zones) ? b : {};
  fenetre = new BrowserWindow({
    width: place.width || 1280, height: place.height || 820, x: place.x, y: place.y,
    minWidth: 420, minHeight: 520,
    title: "CCS", icon: ICONE, show: false, autoHideMenuBar: true,
    backgroundColor: "#0e0e10",
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: false },
  });
  if (reglages.maximisee) fenetre.maximize();
  fenetre.once("ready-to-show", () => fenetre.show());

  const memoriser = () => {
    if (!fenetre || fenetre.isMinimized() || fenetre.isFullScreen()) return;
    reglages.maximisee = fenetre.isMaximized();
    if (!reglages.maximisee) reglages.fenetre = fenetre.getBounds();
  };
  fenetre.on("resize", memoriser);
  fenetre.on("move", memoriser);
  fenetre.on("close", (e) => {
    memoriser(); sauver();
    if (!quitter && reglages.reduireAuTray && tray) { e.preventDefault(); fenetre.hide(); }
  });
  fenetre.on("closed", () => { fenetre = null; });

  // Les liens hors du serveur s'ouvrent dans le navigateur ; jamais une fenêtre Electron de plus.
  fenetre.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) {
      if (serveur() && interne(url, serveur())) fenetre.loadURL(url);
      else shell.openExternal(url);
    }
    return { action: "deny" };
  });
  fenetre.webContents.on("will-navigate", (e, url) => {
    if (url.startsWith("file://")) return;
    if (!serveur() || !interne(url, serveur())) {
      e.preventDefault();
      if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    }
  });
  fenetre.webContents.on("did-fail-load", (_e, code, desc, url, principal) => {
    if (!principal || code === -3 || url.startsWith("file://")) return; // -3 : navigation annulée
    pageLocale({ raison: `${desc} (${serveur()})` });
  });
  fenetre.webContents.on("page-title-updated", (e) => { e.preventDefault(); });
  charger();
}

function afficher() {
  if (!fenetre) { creerFenetre(); return; }
  if (fenetre.isMinimized()) fenetre.restore();
  fenetre.show(); fenetre.focus();
}

function menuTray() {
  return Menu.buildFromTemplate([
    { label: "Ouvrir CCS", click: afficher },
    { label: "Actualiser", click: () => fenetre && fenetre.webContents.reload() },
    { label: "Changer de serveur…", click: () => { afficher(); if (fenetre) pageLocale({}); } },
    { label: "Réduire dans la zone de notification à la fermeture", type: "checkbox", checked: reglages.reduireAuTray,
      click: (i) => { reglages.reduireAuTray = i.checked; sauver(); } },
    { type: "separator" },
    { label: "Quitter", click: () => { quitter = true; app.quit(); } },
  ]);
}

function creerTray() {
  const img = nativeImage.createFromPath(ICONE).resize({ width: 16, height: 16 });
  tray = new Tray(img);
  tray.setToolTip("CCS");
  tray.setContextMenu(menuTray());
  tray.on("click", afficher);
}

function creerMenu() {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "CCS", submenu: [
      { label: "Actualiser", accelerator: "CmdOrCtrl+R", click: () => fenetre && fenetre.webContents.reload() },
      { label: "Changer de serveur…", click: () => fenetre && pageLocale({}) },
      { type: "separator" },
      { label: "Quitter", accelerator: "CmdOrCtrl+Q", click: () => { quitter = true; app.quit(); } },
    ] },
    { label: "Édition", role: "editMenu" },
    { label: "Affichage", submenu: [
      { role: "resetZoom", label: "Zoom normal" }, { role: "zoomIn", label: "Zoom avant" }, { role: "zoomOut", label: "Zoom arrière" },
      { type: "separator" }, { role: "togglefullscreen", label: "Plein écran" },
    ] },
  ]));
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", afficher);
  app.on("before-quit", () => { quitter = true; });
  app.whenReady().then(() => {
    app.setAppUserModelId("com.mawena.ccs.bureau"); // notifications Windows rattachées à CCS
    reglages = etat.lire(FICHIER(), reglages);
    if (!reglages.serveur && process.env.CCS_SERVEUR) reglages.serveur = normaliser(process.env.CCS_SERVEUR) || "";
    ipcMain.handle("serveur:lire", () => serveur() || DEFAUT);
    ipcMain.handle("serveur:changer", (_e, url) => changerServeur(url));
    ipcMain.handle("serveur:reessayer", () => { charger(); });
    autoriserSession();
    creerMenu();
    creerTray();
    creerFenetre();
  });
  app.on("window-all-closed", () => { if (quitter) app.quit(); });
}
