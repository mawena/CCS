// Accueil (#/accueil) : tout ce qui compte maintenant, sur un seul écran. Jarvis, sessions de toutes
// les machines (celles qui attendent d'abord), journée (rendez-vous, rappels), messages à lire et
// machines. Deux lectures indépendantes : `jarvis.state` (le réseau, chaque minute) et le brief de
// Jarvis (`accueil`, toutes les 5 min) ; l'une en panne n'empêche pas l'autre de s'afficher.
// Comptes, moteurs et entretien : page « Comptes » (home.js).
import { clear, el, errorState, loading } from "./dom.js";
import { tile } from "./home.js";
import { svgIcon } from "./icons.js";
import { openResult } from "./search-all.js";

const RESEAU_MS = 60000, BRIEF_MS = 300000;
const MAX_REPOS = 5;                 // sessions au repos montrées ; les autres sont dans Sessions
const RANG = { waiting: 0, working: 1, idle: 2, suspended: 3, stopped: 4 };
const NIVEAU = { waiting: "warn", working: "ok" };
const s = (n, mot) => `${n} ${mot}${n > 1 ? "s" : ""}`;

export function salut(date = new Date()) {
  return date.getHours() >= 18 || date.getHours() < 4 ? "Bonsoir" : "Bonjour";
}

// Celles qui attendent, puis au travail, puis quelques-unes au repos (les plus récentes).
export function rangerSessions(sessions, max = MAX_REPOS) {
  const tri = [...(sessions || [])].sort((a, b) => (RANG[a.state] ?? 9) - (RANG[b.state] ?? 9) || (b.started || 0) - (a.started || 0));
  const vives = tri.filter((x) => x.state === "waiting" || x.state === "working");
  const repos = tri.filter((x) => x.state === "idle");
  return { montrees: [...vives, ...repos.slice(0, max)], reste: tri.length - vives.length - Math.min(repos.length, max) };
}

// Une phrase ; rien d'inventé quand une lecture manque.
export function phrase(reseau, brief) {
  const out = [];
  if (reseau) {
    const n = reseau.sessions.filter((x) => x.state === "waiting").length;
    const t = reseau.sessions.filter((x) => x.state === "working").length;
    out.push(n ? `${s(n, "session")} ${n > 1 ? "attendent" : "attend"} ta réponse` : "Aucune session ne t'attend");
    if (t) out.push(`${t} au travail`);
  }
  if (brief?.nombre_rendez_vous) out.push(`${brief.nombre_rendez_vous} rendez-vous aujourd'hui`);
  if (brief?.a_lire) out.push(`${s(brief.a_lire, "message")} à lire`);
  return out.join(" · ");
}

// « Nom <adresse> » → le nom, plus lisible dans une liste.
export function expediteur(de) {
  const m = /^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/.exec(de || "");
  return m ? m[1] || m[2] : de || "Inconnu";
}

export function charge(m) {
  if (!m.online) return "hors ligne";
  if (m.reachable === false) return "en ligne, sessions illisibles";
  const out = [];
  if (Number.isFinite(m.load) && m.cores) out.push(`processeur ${Math.round((m.load / m.cores) * 100)} %`);
  if (m.mem_total) out.push(`mémoire ${Math.round((m.mem_used / m.mem_total) * 100)} %`);
  return out.join(" · ") || "en ligne";
}

function bloc(titre, lien, texteLien) {
  const corps = el("div", { class: "jour-liste" }, loading());
  const node = el("section", { class: "card flat jour-bloc", "aria-label": titre },
    el("header", { class: "jour-tete" }, el("h2", {}, titre), lien ? el("a", { href: lien }, texteLien) : null), corps);
  return { node, corps, mettre: (...x) => clear(corps).append(...x) };
}

const vide = (texte) => el("p", { class: "subtle jour-vide" }, texte);

function ligne({ titre, detail, etat, niveau = "", heure, onclick }) {
  const contenu = [
    heure ? el("time", { class: "jour-heure" }, heure) : el("span", { class: "jour-point", "data-kind": niveau, "aria-hidden": "true" }),
    el("span", { class: "jour-texte" }, el("strong", {}, titre), detail ? el("span", { class: "subtle" }, detail) : null),
    etat ? el("span", { class: "jour-etat" }, etat) : null,
    onclick ? svgIcon("chevron-right", { size: 16 }) : null];
  return onclick ? el("button", { type: "button", class: "flat jour-ligne", onclick }, ...contenu)
    : el("div", { class: "jour-ligne" }, ...contenu);
}

export function ouvrirSession(x) {
  // Une session de terminal tourne déjà ailleurs : la reprendre ici en ouvrirait une seconde.
  if (x.kind !== "chat" || !x.session_id) { location.hash = "#/sessions"; return; }
  openResult({ session_id: x.session_id, cwd: x.cwd, title: x.title || x.name }, null, "", x.local_machine ? "" : x.machine);
}

export function mountAccueil(root, api) {
  root.classList.add("home", "jour");
  let reseau = null, brief = null, parti = false;
  const sous = el("p", { class: "subtle", role: "status" });
  const date = new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  const hero = el("header", { class: "home-hero" },
    el("div", { class: "grow" }, el("p", { class: "jour-date" }, date), el("h1", {}, salut()), sous),
    el("div", { class: "home-hero-actions" },
      el("button", { type: "button", onclick: () => { lireReseau(); lireBrief(true); } }, "Actualiser"),
      el("a", { class: "button primary", href: "#/jarvis" }, svgIcon("mic", { size: 16 }), "Parler à Jarvis")));

  const aller = (hash) => () => { location.hash = hash; };
  const tSessions = tile("Sessions", aller("#/sessions")), tMachines = tile("Machines", aller("#/reseau"));
  const tMessages = tile("Messages", () => bMessages.node.scrollIntoView({ behavior: "smooth", block: "start" }));
  const tCompte = tile("Compte Claude", aller("#/comptes"));
  const kpis = el("div", { class: "home-kpis", role: "region", "aria-label": "Synthèse" },
    tSessions.node, tMessages.node, tMachines.node, tCompte.node);

  const bSessions = bloc("Sessions", "#/sessions", "Toutes les sessions");
  const bJour = bloc("Ta journée"), bMessages = bloc("Messages à lire");
  const bMachines = bloc("Machines", "#/reseau", "Réseau");
  bMachines.node.classList.add("jour-machines");
  root.append(hero, kpis, el("div", { class: "home-duo jour-duo" },
    el("div", { class: "jour-colonne" }, bSessions.node, bMachines.node),
    el("div", { class: "jour-colonne" }, bJour.node, bMessages.node)));

  async function lireReseau() {
    let r;
    try { r = await api.call("jarvis.state"); } catch (e) {
      if (parti || reseau) return;             // déjà affiché : le bandeau « connexion perdue » suffit
      bSessions.mettre(errorState(`Sessions indisponibles : ${e.message}`, lireReseau));
      bMachines.mettre(vide("Machines indisponibles."));
      return;
    }
    if (parti) return;
    reseau = r;
    dessinerReseau();
  }

  function dessinerReseau() {
    const { montrees, reste } = rangerSessions(reseau.sessions);
    const attend = reseau.sessions.filter((x) => x.state === "waiting").length;
    const travail = reseau.sessions.filter((x) => x.state === "working").length;
    tSessions.set(attend ? `${attend} à répondre` : travail ? `${travail} au travail` : "Au repos",
      `${s(reseau.sessions.length, "ouverte")}${attend && travail ? ` · ${travail} au travail` : ""}`, attend ? "warn" : travail ? "ok" : "");
    const lignes = montrees.map((x) => ligne({ titre: x.name, niveau: NIVEAU[x.state], etat: x.state_label,
      detail: [x.name === x.project ? "" : x.project, x.machine_name, x.subagents_running ? s(x.subagents_running, "sous-agent") : ""].filter(Boolean).join(" · "),
      onclick: () => ouvrirSession(x) }));
    if (reste > 0) lignes.push(el("a", { class: "jour-reste", href: "#/sessions" }, `${s(reste, "autre")} en veille ou au repos`));
    bSessions.mettre(...(lignes.length ? lignes : [vide("Aucune session ouverte.")]),
      ...(reseau.errors || []).map((x) => el("p", { class: "form-error" }, `${x.machine} : ${x.message}`)));

    const ici = reseau.machines.filter((m) => m.online).length;
    tMachines.set(`${ici} en ligne`, ici < reseau.machines.length ? `${reseau.machines.length - ici} hors ligne` : "toutes là");
    bMachines.mettre(...reseau.machines.map((m) => ligne({ titre: m.name || m.id, detail: charge(m), niveau: m.online ? "ok" : "",
      etat: m.running || m.waiting ? s((m.running || 0) + (m.waiting || 0), "session") : "" })));
    sous.textContent = phrase(reseau, brief);
  }

  async function lireBrief(frais = false) {
    let r;
    try { r = await api.call("jarvis.live", { chemin: "accueil", corps: { frais } }); } catch (e) {
      if (parti || brief) return;
      bJour.mettre(errorState(e.message, () => lireBrief(true)));
      bMessages.mettre(vide("Messages indisponibles."));
      return;
    }
    if (parti) return;
    brief = r;
    dessinerBrief();
  }

  function dessinerBrief() {
    const manque = new Set(brief.pas_relie || []);
    const relier = (quoi) => el("p", { class: "subtle jour-vide" }, `${quoi} : à relier dans `, el("a", { href: "#/jarvis" }, "Jarvis, Comptes"), ".");
    const jour = [
      ...brief.rendez_vous.map((x) => ({ heure: x.journee_entiere ? "Journée" : x.debut.slice(11, 16), titre: x.titre, detail: x.lieu })),
      ...brief.rappels.map((x) => ({ heure: x.quand.slice(11, 16), titre: x.texte, detail: "Rappel" }))]
      .sort((a, b) => (a.heure === "Journée" ? -1 : b.heure === "Journée" ? 1 : a.heure.localeCompare(b.heure)));
    const nuit = [...brief.sessions_terminees.map((n) => ({ titre: n, etat: "finie", niveau: "ok" })),
      ...brief.travaux.map((t) => ({ titre: t.projet || "Travail planifié", etat: t.etat, niveau: t.etat === "fini" ? "ok" : "error" }))];
    bJour.mettre(...jour.map(ligne),
      ...(jour.length ? [] : [manque.has("agenda") ? relier("Agenda") : vide("Rien de prévu aujourd'hui.")]),
      ...(nuit.length ? [el("h3", {}, "Depuis hier soir"), ...nuit.map(ligne)] : []),
      ...(brief.erreurs || []).map((x) => el("p", { class: "form-error" }, x)));

    const mails = brief.messages_a_lire;
    if (manque.has("boîte mail") && !brief.non_lus) tMessages.set("À relier", "dans Jarvis");
    else tMessages.set(brief.a_lire ? `${brief.a_lire} à lire` : "Rien à lire", `${brief.non_lus} non lu${brief.non_lus > 1 ? "s" : ""}`, brief.a_lire ? "warn" : "ok");
    const ecartes = Object.values(brief.ecartes || {}).reduce((a, b) => a + b, 0);
    bMessages.mettre(...mails.map((m) => ligne(m.par === "courriel"
      ? { titre: m.sujet || "Sans objet", detail: [expediteur(m.de), m.boite].filter(Boolean).join(" · "), etat: "Courriel" }
      : { titre: m.de, detail: m.messages?.at(-1)?.texte, etat: m.par })),
    ...(mails.length ? [] : [manque.has("boîte mail") && !brief.non_lus ? relier("Boîte mail") : vide("Rien qui demande ton attention.")]),
    ...(ecartes ? [el("p", { class: "subtle jour-vide" }, `${s(ecartes, "message")} sans urgence ${ecartes > 1 ? "écartés" : "écarté"}.`)] : []));
    sous.textContent = phrase(reseau, brief);
  }

  async function lireCompte() {
    try {
      const c = (await api.call("accounts.cards")).cards.find((x) => x.active);
      if (parti) return;
      const haut = Math.max(0, ...(c?.main || []).map((g) => g.percent || 0));
      tCompte.set(c?.name || "Aucun compte", (c?.main || []).map((g) => `${g.label} ${Math.round(g.percent)} %`).join(" · ") || "voir les comptes",
        !c || haut >= 70 ? (haut >= 90 ? "error" : "warn") : "ok");
    } catch { /* la page Comptes dira pourquoi */ }
  }

  const reseauEtCompte = () => { lireReseau(); lireCompte(); };
  reseauEtCompte();
  lireBrief();
  const t1 = setInterval(() => { if (!document.hidden) reseauEtCompte(); }, RESEAU_MS);
  const t2 = setInterval(() => { if (!document.hidden) lireBrief(); }, BRIEF_MS);
  const off = api.on("reconnected", () => { reseauEtCompte(); lireBrief(); });
  return () => { parti = true; clearInterval(t1); clearInterval(t2); off(); root.classList.remove("home", "jour"); };
}
