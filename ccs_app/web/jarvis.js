// Jarvis, l'assistant vocal : sa page, dans un cadre unique qui reste vivant d'un écran à l'autre.
// - Onglet « Jarvis » (#/jarvis) : la page entière.
// - Bouton des chats : un panneau à droite du chat, dont la largeur se règle (sur un écran étroit : posé
//   au-dessus de la saisie), où Jarvis écoute tout de suite et sait
//   de quelle session on parle (« dis-lui de… », « qu'est-ce qu'il a fait ? »).
// Son adresse vient des réglages (`jarvis.page`) ; la CSP du serveur n'admet que celle de `web.json`.
// Le cadre n'est jamais déplacé dans la page (il se rechargerait) : seule sa présentation change.
import { el } from "./dom.js";
import { svgIcon } from "./icons.js";

const ATTENTE_MS = 12000;
const LARGEUR_CLE = "ccs.jarvis.largeur";
const LARGEUR = { min: 320, defaut: 420 };
let hote = null;                // { bloc, cadre, adresse, secours, delai, pret, demande }
let panneau = null;             // { proprio, onClose, observateur } : panneau ouvert depuis un chat

export const jarvisPossible = () => Boolean(navigator.mediaDevices?.getUserMedia);

globalThis.addEventListener?.("message", (e) => {
  if (!hote || e.source !== hote.cadre.contentWindow || e.origin !== new URL(hote.adresse).origin) return;
  if (e.data?.jarvis === "pret") {
    hote.pret = true;
    clearTimeout(hote.delai);
    hote.secours.hidden = true;
    if (hote.demande) dire(hote.demande);
  }
});

// Présentation, session du chat et écoute ; gardé jusqu'à ce que la page de Jarvis soit prête.
function dire(demande) {
  if (hote.pret) {
    hote.demande = null;
    hote.cadre.contentWindow.postMessage({ ccs: demande }, new URL(hote.adresse).origin);
  } else hote.demande = demande;
}

// Largeur du panneau, retenue dans le navigateur ; 40 % de la fenêtre au plus.
export function largeurPanneau(voulue, fenetre = innerWidth) {
  const v = Number.parseInt(voulue, 10);
  return Math.max(LARGEUR.min, Math.min(Math.round(fenetre * 0.4), Number.isFinite(v) ? v : LARGEUR.defaut));
}

// Poignée entre le chat et le panneau : glisser, ou flèches gauche et droite.
function creerPoignee() {
  const racine = document.documentElement;
  let largeur = LARGEUR.defaut;
  try { largeur = largeurPanneau(localStorage.getItem(LARGEUR_CLE)); } catch { /* navigation privée */ }
  const poignee = el("div", { class: "jarvis-poignee", role: "separator", tabindex: "0", "aria-orientation": "vertical",
    "aria-label": "Largeur du panneau de Jarvis" });
  const poser = (l) => {
    largeur = largeurPanneau(l);
    racine.style.setProperty("--jarvis-l", `${largeur}px`);
    poignee.setAttribute("aria-valuenow", String(largeur));
  };
  const retenir = () => { try { localStorage.setItem(LARGEUR_CLE, String(largeur)); } catch { /* navigation privée */ } };
  let depart = null;
  poignee.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    poignee.setPointerCapture(e.pointerId);           // le cadre avalerait les mouvements
    depart = { x: e.clientX, largeur };
  });
  poignee.addEventListener("pointermove", (e) => { if (depart) poser(depart.largeur + depart.x - e.clientX); });
  poignee.addEventListener("lostpointercapture", () => { if (depart) { depart = null; retenir(); } });
  poignee.addEventListener("keydown", (e) => {
    const pas = { ArrowLeft: 24, ArrowRight: -24 }[e.key];
    if (!pas) return;
    e.preventDefault();
    poser(largeur + pas);
    retenir();
  });
  poser(largeur);
  return poignee;
}

function creer(adresse) {
  hote?.bloc.remove();
  const cadre = el("iframe", { class: "jarvis-cadre", title: "Jarvis",
    allow: "microphone; display-capture; autoplay; screen-wake-lock; clipboard-write" });
  const secours = el("div", { class: "card flat stack jarvis-secours", role: "alert" },
    el("p", {}, "Jarvis ne s'affiche pas ici : la connexion à mawena.cloud a peut-être expiré."),
    el("div", { class: "row" },
      el("a", { class: "button primary", href: adresse, target: "_blank", rel: "noopener" }, "Ouvrir Jarvis et se connecter"),
      el("button", { type: "button", onclick: recharger }, "Réessayer")));
  const tete = el("div", { class: "jarvis-tete" }, el("strong", {}, "Jarvis"), el("span", { class: "jarvis-sujet grow" }),
    el("button", { type: "button", class: "flat icon", title: "Ouvrir en grand", "aria-label": "Ouvrir Jarvis en grand", onclick: agrandir }, svgIcon("maximize", { size: 16 })),
    el("button", { type: "button", class: "flat icon", title: "Fermer", "aria-label": "Fermer Jarvis", onclick: () => fermer() }, svgIcon("x", { size: 18 })));
  const bloc = el("section", { class: "jarvis-hote", "aria-label": "Jarvis" }, creerPoignee(), tete, secours, cadre);
  bloc.hidden = true;
  hote = { bloc, cadre, adresse, secours, delai: null, pret: false, demande: null };
  document.getElementById("view").parentElement.append(bloc);
  charger();
}

function charger() {
  clearTimeout(hote.delai);
  hote.pret = false;
  hote.secours.hidden = true;
  hote.delai = setTimeout(() => { hote.secours.hidden = false; }, ATTENTE_MS);
  hote.cadre.src = hote.adresse;
}

function recharger() {
  hote.demande ||= { compact: Boolean(panneau), session: panneau?.session || null };
  charger();
}

async function preparer(api) {
  const { url } = await api.call("jarvis.page");
  if (!/^https:\/\//.test(url)) throw new Error("Adresse de Jarvis invalide (réglage jarvis.url).");
  if (!hote || hote.adresse !== url) creer(url);
  else if (!hote.pret && !hote.secours.hidden) charger();
}

// ---- panneau d'un chat ----------------------------------------------------------------------

export const jarvisOuvert = (proprio) => panneau?.proprio === proprio;

// `session` : { id, nom, projet, machine } ; `ancre` : la zone de saisie, que le panneau surmonte sur un
// écran étroit.
export async function ouvrirPanneau(api, { proprio, session, ancre, onClose }) {
  if (panneau) fermer();
  const moi = panneau = { proprio, session, onClose, observateur: null };
  try { await preparer(api); } catch (e) { if (panneau === moi) fermer(); throw e; }
  if (panneau !== moi) return;                          // refermé ou quitté entre-temps
  const { bloc } = hote;
  const placer = () => {
    if (!ancre.getClientRects().length) { fermer(proprio); return; }         // le chat n'est plus affiché
    bloc.style.setProperty("--jarvis-bas", `${Math.max(8, innerHeight - ancre.getBoundingClientRect().top + 8)}px`);
  };
  moi.observateur = new ResizeObserver(placer);
  moi.observateur.observe(ancre);
  moi.observateur.observe(document.documentElement);
  placer();
  if (panneau !== moi) return;
  bloc.querySelector(".jarvis-sujet").textContent = session?.nom || "";
  bloc.classList.add("panneau");
  bloc.hidden = false;
  dire({ compact: true, session, parler: true });
}

// Ferme le panneau (de ce chat, ou quel qu'il soit) et arrête la conversation.
export function fermer(proprio = panneau?.proprio) {
  if (!panneau || panneau.proprio !== proprio) return;
  quitter();
  if (hote) { hote.bloc.hidden = true; dire({ compact: false, session: null, parler: false }); }
}

function quitter() {
  const { observateur, onClose } = panneau;
  panneau = null;
  observateur?.disconnect();
  hote?.bloc.classList.remove("panneau");
  onClose?.();
}

// La conversation continue, sur la page entière.
function agrandir() {
  if (!panneau) return;
  const { session } = panneau;
  quitter();
  dire({ compact: false, session });
  location.hash = "#/jarvis";
}

// ---- onglet ---------------------------------------------------------------------------------

export function mountJarvis(root, api) {
  const error = el("p", { class: "form-error", role: "alert" });
  root.append(error);
  let parti = false;
  const montrer = (oui) => {
    root.hidden = oui;
    if (hote) hote.bloc.hidden = !oui;
  };
  if (hote?.pret) montrer(true);
  preparer(api).then(() => { if (!parti) montrer(true); })
    .catch((e) => { if (!parti && !hote) error.textContent = e.message; });
  return () => { parti = true; montrer(false); };
}
