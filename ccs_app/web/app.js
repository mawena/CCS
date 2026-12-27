// Charpente de la version web : connexion, navigation, bandeau de reconnexion, thème.
import { Api, bindMachinesTo, post, session } from "./api.js";
import { clear, confirmSheet, el, installContextMenus, toast } from "./dom.js";
import { offerInstall } from "./install.js";
import { showLogin } from "./login.js";
import { machineName, machineSheet, otherMachines, pickMachine } from "./machines.js";
import { QuotaBadge } from "./quota-badge.js";
import { RootWatch } from "./root.js";
import { CoffreWatch } from "./coffre.js";
import { proposerPremiersPas } from "./premiers-pas.js";
import { VIEWS } from "./views.js";
import { svgIcon } from "./icons.js";
import { installPalette, openPalette } from "./palette.js";
import { installSelectMenus } from "./select-menu.js";
import { clearAll, lastUser, setUser } from "./offline-store.js";

// Onglets toujours visibles dans la barre flottante du téléphone ; les autres passent sous « Plus ».
const PRIMARY = new Set(["accueil", "sessions", "fichiers", "reseau"]);

const state = { api: null, user: null, cleanup: null, view: null, route: null, title: "CCS", waiting: 0, root: null };

function banner(text, kind = "info") {
  const b = document.getElementById("banner");
  b.textContent = text || "";
  b.className = `banner ${kind}`;
  b.hidden = !text;
}

// Adresse « #/<page>/<sous-adresse> » : la sous-adresse (un chat ouvert…) va à la page sans la
// remonter ; ainsi le bouton Retour du téléphone ferme le chat au lieu de quitter CCS.
function route() {
  let [name, ...rest] = location.hash.replace(/^#\/?/, "").split("/");
  if (name === "machines") name = "reseau";          // ancienne page, fondue dans l'onglet Réseau
  if (name === "son") { name = "reseau"; rest = ["son"]; }   // ancien onglet, devenu sous-onglet de Réseau
  return { name: VIEWS[name] ? name : "accueil", sub: rest.join("/") };
}

function updateTitle() {
  document.title = (state.waiting ? `(${state.waiting}) ` : "") + state.title;
}

function render() {
  const { name, sub } = route();
  if (name === state.view && state.route) { state.route(sub); return; }
  const tab = VIEWS[name].parent || name;
  for (const a of document.querySelectorAll("#nav a[data-view]")) {
    a.classList.toggle("active", a.dataset.view === tab);
    if (a.dataset.view === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  document.querySelector("#nav .nav-more")?.classList.toggle("active", !PRIMARY.has(tab));
  if (state.cleanup) { try { state.cleanup(); } catch (e) { console.error(e); } }
  const view = clear(document.getElementById("view"));
  view.dataset.view = name;
  state.view = name;
  state.title = `${VIEWS[name].title} · CCS`;
  updateTitle();
  // mount() renvoie une fonction de nettoyage, ou { cleanup, route(sub) } pour suivre les sous-adresses
  const out = VIEWS[name].mount(view, state.api, { user: state.user, banner, sub }) || null;
  state.cleanup = typeof out === "function" ? out : out?.cleanup || null;
  state.route = out && typeof out === "object" ? out.route || null : null;
}

// Pastille sur « Sessions » : chats qui attendent ta réponse (autorisation, question), sur
// tous les appareils ; rafraîchie à chaque événement de chat et toutes les 20 s.
async function refreshWaiting() {
  if (!state.api) return;
  let r;
  try { r = await state.api.call("chat.list"); } catch { return; }
  state.waiting = (r.chats || []).filter((c) => c.state === "permission").length;
  const link = document.querySelector('#nav a[data-view="sessions"]');
  if (link) {
    let badge = link.querySelector(".nav-badge");
    if (!badge) { badge = el("span", { class: "nav-badge" }); link.append(badge); }
    badge.textContent = String(state.waiting);
    badge.hidden = !state.waiting;
    badge.setAttribute("aria-label", `${state.waiting} chat(s) attendent ta réponse`);
  }
  updateTitle();
}
let waitingTimer = null;
function soonRefreshWaiting() {
  clearTimeout(waitingTimer);
  waitingTimer = setTimeout(refreshWaiting, 400);
}

// Bouton de la machine pilotée (barre du haut) : caché tant qu'il n'y a pas d'autre machine.
function showMachine() {
  const b = document.getElementById("machine");
  const api = state.api;
  if (!b || !api) return;
  clear(b);
  if (api.as) b.append(svgIcon("user", { size: 16 }), el("span", {}, `${api.as} ·`));
  b.append(svgIcon(api.machine ? "monitor" : "cloud", { size: 16 }), el("span", {}, machineName(api)));
  b.classList.toggle("elsewhere", Boolean(api.machine || api.as));
  b.title = api.as ? `Tu regardes les sessions de ${api.as} (changer)`
    : api.machine ? `Tu pilotes ${machineName(api)} (changer de machine)` : "Changer de machine";
  document.body.classList.toggle("on-machine", Boolean(api.machine));
  document.body.classList.toggle("as-user", Boolean(api.as));
  if (state.admin?.admin) b.hidden = false;
}

// Super-administrateur : passer sur les sessions d'un autre compte ("" = revenir au sien).
function switchUser(user) {
  announced = null;
  state.api.setAs(user);
  showMachine();
  toast(user ? `Tu regardes les sessions de ${user}.` : "Retour à ton compte.");
  state.view = null;
  render();
  soonRefreshWaiting();
}

async function offerMachines() {
  const b = document.getElementById("machine");
  if (!b) return;
  if (state.api.machine || state.admin?.admin) { b.hidden = false; return; }
  const { machines } = await otherMachines(state.api);
  b.hidden = !machines.length && !state.api.machine;
}

let announced = null;
function switchMachine(id, name) {
  announced = null;
  pickMachine(state.api, id, name);
  showMachine();
  banner(id ? `Connexion à ${name}…` : "", "info");
  state.view = null;                 // chaque page repart de zéro sur la nouvelle machine
  render();
  soonRefreshWaiting();
}

function navLink(name, v) {
  return el("a", { href: `#/${name}`, dataset: { view: name }, class: PRIMARY.has(name) ? "" : "nav-secondary", title: v.title },
    el("span", { class: "nav-icon", "aria-hidden": "true" }, svgIcon(v.icon, { size: 20 })), el("span", { class: "nav-label" }, v.title));
}

function buildNav() {
  const nav = clear(document.getElementById("nav"));
  for (const [name, v] of Object.entries(VIEWS)) if (!v.hidden) nav.append(navLink(name, v));
  // téléphone seulement : les pages secondaires, la machine et la déconnexion dans une feuille
  nav.append(el("button", { type: "button", class: "nav-more", "aria-haspopup": "dialog", onclick: moreSheet },
    el("span", { class: "nav-icon", "aria-hidden": "true" }, svgIcon("ellipsis", { size: 20 })), el("span", { class: "nav-label" }, "Plus")));
}

function moreSheet() {
  const dlg = el("dialog", { class: "sheet more-sheet", "aria-label": "Plus" });
  const go = (fn) => () => { dlg.close(); fn(); };
  const item = (icon, label, fn, extra = "") => el("button", { type: "button", class: `more-item ${extra}`, onclick: go(fn) },
    el("span", { class: "more-ico" }, svgIcon(icon, { size: 22 })), el("span", {}, label));
  const tiles = Object.entries(VIEWS).filter(([n, v]) => !v.hidden && !PRIMARY.has(n))
    .map(([n, v]) => item(v.icon, v.title, () => { location.hash = `#/${n}`; }, route().name === n ? "current" : ""));
  const machine = document.getElementById("machine");
  if (!machine.hidden) tiles.push(item(state.api?.machine ? "monitor" : "cloud", machineName(state.api), () => machine.click()));
  tiles.push(item("search", "Rechercher", () => openPalette(state.api)));
  tiles.push(item("log-out", "Déconnexion", () => document.getElementById("logout").click(), "danger"));
  dlg.append(el("div", { class: "sheet-grip", "aria-hidden": "true" }), el("div", { class: "more-grid" }, ...tiles));
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
}

// Barre latérale repliable (ordinateur) : l'état reste d'une visite à l'autre.
function setCollapsed(on) {
  document.body.classList.toggle("side-collapsed", on);
  const b = document.getElementById("side-toggle");
  b.setAttribute("aria-expanded", String(!on));
  b.title = on ? "Déplier le menu" : "Réduire le menu";
  try { localStorage.setItem("ccs.side", on ? "repli" : ""); } catch { /* navigation privée */ }
}

function stopRoot() {
  state.root?.stop();
  state.root = null;
  state.coffre?.stop();
  state.coffre = null;
  state.quota?.stop();
  state.quota = null;
}

// `info` : réponse de /api/session (admin, users) ; absente juste après la connexion.
function start(user, info) {
  // reconnexion après « logged-out » : la vue affichée est liée à l'ancienne Api, fermée
  if (state.cleanup) { try { state.cleanup(); } catch (e) { console.error(e); } }
  state.view = null;
  state.route = null;
  state.cleanup = null;
  state.user = user;
  setUser(user).catch(() => {});             // copies hors ligne : liées à ce compte
  state.admin = info?.admin ? info : null;
  document.getElementById("login").hidden = true;
  document.getElementById("shell").hidden = false;
  let as = "";
  try { as = localStorage.getItem("ccs.as") || ""; } catch { /* navigation privée */ }
  bindMachinesTo(as ? `${user}>${as}` : user);   // liste des machines : celle de ce compte seulement
  state.api = new Api();
  // plus super-administrateur (ou nouvelle connexion) : on revient à son propre compte
  if (state.api.as && (!state.admin || !state.admin.users.includes(state.api.as))) {
    state.api.setAs("", { reconnect: false });
  }
  if (!info) session().then((s) => { if (s?.admin) { state.admin = s; showMachine(); } }).catch(() => {});
  state.api.on("offline", () => banner("Connexion perdue : reconnexion…", "warning"));
  // vers une autre machine, le WebSocket s'ouvre avant le tunnel : « machines.ready » le confirme
  state.api.on("online", () => {
    banner(state.api.machine ? `Connexion à ${machineName(state.api)}…` : "", "info");
    checkVersion();
  });
  state.api.on("machines.ready", (d) => {
    banner("");
    if (announced !== d.machine) toast(`Tu pilotes ${d.name || d.machine}.`);   // pas à chaque reconnexion
    announced = d.machine;
  });
  state.api.on("machine-down", (d) => banner(`${machineName(state.api)} injoignable : ${d.reason || "sans détail"}. `
    + "Nouvel essai bientôt ; bouton machine en haut pour revenir au serveur.", "error"));
  state.api.on("logged-out", () => { stopRoot(); state.api.close(); clearAll().catch(() => {}); showLogin(start); });
  state.api.on("notice", (d) => banner(d.text, "info"));
  state.api.on("chat.event", soonRefreshWaiting);
  state.api.on("reconnected", soonRefreshWaiting);
  // mot de passe root demandé par la machine pilotée : fenêtre au premier plan, bandeau « gardé »
  stopRoot();
  state.root = new RootWatch(state.api).start();
  state.coffre = new CoffreWatch(state.api).start();
  state.quota = new QuotaBadge(state.api).start();
  state.api.connect();
  showMachine();
  buildNav();
  render();
  refreshWaiting();
  offerInstall();
  offerMachines();
  if (state.view === "accueil" && !state.api.machine && !state.api.as) proposerPremiersPas(state.api);
}

// Version du serveur : une page restée ouverte pendant une mise à jour garde l'ancien code en
// mémoire (nouveautés absentes, comme le séparateur après `/clear`) ; on propose de recharger.
let loadedVersion = null, offeredVersion = null;
async function checkVersion() {
  let v = null;
  try { v = (await (await fetch("/api/health", { cache: "no-store" })).json()).version; } catch { return; }
  if (!v) return;
  if (loadedVersion === null) { loadedVersion = v; return; }
  if (v === loadedVersion || v === offeredVersion) return;
  offeredVersion = v;
  toast(`CCS ${v} est installé sur le serveur : recharge la page pour en profiter.`,
    { action: { label: "Recharger", run: () => location.reload() }, timeout: 24 * 3600 * 1000 });
}
checkVersion();

setInterval(() => { if (!document.hidden) refreshWaiting(); }, 20000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) { refreshWaiting(); checkVersion(); } });

window.addEventListener("hashchange", () => { if (state.api) render(); });

document.getElementById("machine").addEventListener("click", () => {
  if (!state.api) return;
  machineSheet(state.api, switchMachine,
    state.admin ? { me: state.user, users: state.admin.users, onUser: switchUser } : null);
});

document.getElementById("logout").addEventListener("click", async () => {
  if (!await confirmSheet({ title: "Se déconnecter ?", body: "Les chats continuent sur le serveur.",
    confirm: "Se déconnecter" })) return;
  const r = await post("/api/logout");
  await clearAll().catch(() => {});      // plus aucune copie hors ligne sur l'appareil
  stopRoot();
  state.api?.close();
  state.api = null;
  if (r?.redirect) {                     // mode Portier : la déconnexion se fait sur Portier
    location.href = r.redirect;
    return;
  }
  location.hash = "";
  showLogin(start);
});

document.getElementById("side-toggle").append(svgIcon("panel-left", { size: 18 }));
document.querySelector(".palette-btn-ico").append(svgIcon("search", { size: 16 }));
document.getElementById("logout").prepend(svgIcon("log-out", { size: 18 }));
document.getElementById("side-toggle").addEventListener("click", () => setCollapsed(!document.body.classList.contains("side-collapsed")));
document.getElementById("palette-open").addEventListener("click", () => openPalette(state.api));
document.getElementById("brand-search")?.addEventListener("click", () => openPalette(state.api));
try { if (localStorage.getItem("ccs.side") === "repli") setCollapsed(true); } catch { /* navigation privée */ }
if (/Mac|iPhone|iPad/.test(navigator.platform)) document.querySelector(".palette-btn kbd").textContent = "⌘ K";
installPalette(() => state.api);

installContextMenus();
installSelectMenus();     // listes déroulantes « Graphite » à la place des listes natives
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

session().then((s) => (s ? start(s.user, s) : showLogin(start)))
  .catch(() => {
    // serveur injoignable : le dernier compte relit ses chats copiés ; le reste attend le réseau
    if (lastUser()) { start(lastUser(), null); banner("Serveur injoignable : lecture des chats copiés sur cet appareil.", "warning"); return; }
    banner("Serveur injoignable.", "error");
    showLogin(start);
  });
