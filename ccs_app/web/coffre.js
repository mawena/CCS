// Coffre-fort (docs/superpowers/specs/2026-12-09-coffre-fort.md), version web : la page « Coffre »
// (création du mot de passe maître, ouverture, entrées, journal) et la fenêtre globale de demande
// (`coffre.ask` : ouvrir le coffre, ou donner la valeur d'une entrée absente), modèle root.js.
//
// Les secrets ne font que passer : lus dans le champ, champ vidé aussitôt, envoyés par l'Api.
// Jamais dans localStorage, sessionStorage, la console ni l'adresse ; jamais confiés à la file
// d'attente de l'Api hors ligne (on vérifie `api.online` avant chaque envoi). Une valeur révélée
// (« Voir ») quitte le DOM au bout de 10 s ; « Copier » ne l'affiche pas.
import { el, clear, toast, ago, confirmSheet, loading, emptyState, errorState } from "./dom.js";
import { svgIcon } from "./icons.js";

export const ASK_MS = 5 * 60_000;
export const KEEP_MS = 60 * 60_000;
export const SHOW_MS = 10_000;
const MARGIN_MS = 30_000;
const CALL_MS = 45_000;
export const MIN_MAITRE = 8;
export const NOM_RE = /^[A-Za-z0-9@._-]{1,64}$/;

export const TYPES = [
  ["motdepasse", "Mot de passe"],
  ["root", "Root"],
  ["identifiants", "Identifiants"],
  ["jeton", "Jeton"],
  ["note", "Note"],
];
export const typeText = (t) => (TYPES.find(([k]) => k === t)?.[1] || String(t || ""));

const ACTIONS = {
  ouvert: "Ouvert", ferme: "Fermé", ajoute: "Ajouté", supprime: "Supprimé", utilise: "Utilisé",
  revele: "Révélé", refuse: "Refusé", echec: "Échec",
  permanent: "Mode permanent", temporaire: "Mode temporaire",
};
export const actionText = (a) => ACTIONS[a] || String(a || "");

const text = (v) => (typeof v === "string" ? v.trim() : "");

export function deadline(expiresAt, nowMs, defMs) {
  const delta = typeof expiresAt === "number" ? Math.round(expiresAt * 1000) - nowMs : null;
  return delta === null || delta <= 0 || delta > defMs + MARGIN_MS ? nowMs + defMs : nowMs + delta;
}

// Lit un `coffre.ask` (ou la `demande` de `coffre.status`) ; null sans identifiant.
export function readAsk(d, nowMs) {
  const id = text(d?.id);
  if (!id) return null;
  const noms = Array.isArray(d.noms) ? d.noms.map(text).filter(Boolean) : [];
  const valeur = d.type === "valeur" && Boolean(text(d.nom));
  return {
    id,
    noms,
    ...(valeur ? { valeur: true, nom: text(d.nom), source: text(d.source), entree: text(d.entree), note: text(d.note) } : {}),
    commande: text(d.commande) || "Une commande",
    until: deadline(d.expires_at ?? d.expire_a, nowMs, ASK_MS),
  };
}

export function askTitle(ask) {
  if (ask.valeur) return `Valeur de « ${ask.nom} » demandée`;
  return `${ask.commande} demande : ${ask.noms.join(", ") || "le coffre"}`;
}

// Qui demande, pourquoi, et ce que deviendra la valeur.
export function askDetail(ask) {
  const de = ask.source?.startsWith("cli:") ? `Demande venue de ${ask.source.slice(4)}. ` : "";
  return `${de}${ask.note ? `Motif : ${ask.note}. ` : ""}La valeur sera rangée dans le coffre (${typeText(ask.entree)}) et les commandes qui la demandent s'en serviront.`;
}

export function clock(ms) {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function errorText(code, message) {
  switch (code) {
    case "maitre": return "Mot de passe maître incorrect.";
    case "ferme": return "Coffre fermé.";
    case "court": return `Au moins ${MIN_MAITRE} caractères.`;
    case "differents": return "Les deux mots de passe ne sont pas identiques.";
    case "introuvable": return "Demande expirée ou déjà réglée.";
    case "existe": return "Une entrée porte déjà ce nom.";
    case "nom": return "Nom invalide (lettres, chiffres, @ . _ -, 64 au plus).";
    case "valeur": return "Valeur vide ou trop longue.";
    case "delai": return "Pas de réponse du serveur.";
    case "hors_ligne": return "Connexion perdue : réessaie une fois reconnecté.";
    default: return text(message) || text(code) || "Action impossible.";
  }
}

export function lockedText(reason) {
  switch (reason) {
    case "expired": return "Coffre refermé (1 h passée).";
    case "revoke": return "Coffre refermé (révoqué).";
    case "stop": return "Coffre refermé (pont arrêté).";
    default: return "Coffre fermé.";
  }
}

export function withTimeout(promise, ms) {
  let timer;
  const late = new Promise((_, reject) => {
    timer = setTimeout(() => reject(Object.assign(new Error("délai"), { code: "delai" })), ms);
  });
  return Promise.race([promise, late]).finally(() => clearTimeout(timer));
}

// Appel portant un secret : jamais hors ligne (il resterait dans la file de l'Api).
async function secretCall(api, method, params) {
  if (!api.online) throw Object.assign(new Error("hors ligne"), { code: "hors_ligne" });
  return withTimeout(api.call(method, params), CALL_MS);
}

function secretInput(attrs = {}) {
  return el("input", {
    type: "password", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
    "data-lpignore": "true", "data-1p-ignore": "true", ...attrs,
  });
}

// ---- fenêtre globale de demande d'ouverture -------------------------------------------------

export class CoffreWatch {
  constructor(api, { now = () => Date.now(), tick = 1000 } = {}) {
    this.api = api;
    this.now = now;
    this.tickMs = tick;
    this.ask = null;
    this.sending = false;
    this.notice = null;
    this.gen = 0;
    this.dialog = null;
    this.offs = [];
    this.timer = null;
  }

  start() {
    const api = this.api;
    this.offs = [
      api.on("coffre.ask", (d) => this.onAsk(d)),
      api.on("coffre.resolved", (d) => this.onResolved(d)),
      api.on("online", () => { if (!api.machine) this.refresh(); }),
      api.on("machines.ready", () => this.refresh()),
      api.on("machine", () => this.reset()),
    ];
    this.timer = setInterval(() => this.tick(), this.tickMs);
    if (api.online && !api.machine) this.refresh();
    return this;
  }

  stop() {
    for (const off of this.offs) off();
    this.offs = [];
    clearInterval(this.timer);
    this.timer = null;
    this.closeDialog();
  }

  reset() {
    this.gen++;
    this.ask = null;
    this.sending = false;
    this.notice = null;
    this.closeDialog();
  }

  async refresh() {
    const gen = this.gen;
    let st;
    try { st = await this.api.call("coffre.status", {}); } catch { return; }
    if (gen !== this.gen) return;
    const ask = readAsk(st?.demande, this.now());
    if (ask && (!this.ask || this.ask.id !== ask.id)) this.show(ask);
    else if (!ask && this.ask && !this.sending) this.closeDialog();
  }

  onAsk(d) {
    const ask = readAsk(d, this.now());
    if (ask) this.show(ask);
  }

  onResolved(d) {
    if (!this.ask || text(d?.id) !== this.ask.id) return;
    this.closeDialog();
  }

  tick() {
    if (!this.ask) return;
    const left = this.ask.until - this.now();
    if (left <= 0) { this.closeDialog(); return; }
    if (this.dialog) this.dialog.parts.timer.textContent = `Expire dans ${clock(left)}`;
  }

  show(ask) {
    // Une autre demande ne reprend jamais ce qui était tapé pour la précédente.
    if (this.dialog && this.dialog.askId !== ask.id) this.closeDialog();
    this.ask = ask;
    this.notice = null;
    this.sending = false;
    if (!this.dialog) this.dialog = this.buildDialog(ask);
    const p = this.dialog.parts;
    p.title.textContent = askTitle(ask);
    p.error.textContent = "";
    p.error.hidden = true;
    this.setSending(false);
    this.tick();
    if (!this.dialog.open) {
      try { this.dialog.showModal(); } catch { this.dialog.setAttribute("open", ""); }
    }
    p.input.focus?.();
  }

  setSending(on) {
    this.sending = on;
    if (!this.dialog) return;
    const p = this.dialog.parts;
    p.open.disabled = on;
    p.refuse.disabled = on;
    p.input.disabled = on;
    if (p.ident) p.ident.disabled = on;
  }

  showError(msg) {
    if (!this.dialog) return;
    this.dialog.parts.error.textContent = msg;
    this.dialog.parts.error.hidden = false;
  }

  async answer(refuse) {
    const ask = this.ask;
    if (!ask || this.sending || !this.dialog) return;
    const { input, ident } = this.dialog.parts;
    const saisi = input.value;
    input.value = "";
    if (!refuse && !saisi) { this.showError(ask.valeur ? "Saisis la valeur." : "Saisis le mot de passe maître."); return; }
    const gen = this.gen;
    this.setSending(true);
    let r = null, err = null;
    try {
      if (refuse) r = await secretCall(this.api, "coffre.refuser", { id: ask.id });
      else if (ask.valeur) r = await secretCall(this.api, "coffre.fournir", { id: ask.id, valeur: saisi, identifiant: ident.value.trim() });
      else r = await secretCall(this.api, "coffre.ouvrir", { maitre: saisi, id: ask.id });
    } catch (e) { err = e; }
    if (gen !== this.gen || this.ask !== ask) return;
    this.setSending(false);
    if (err) { this.showError(errorText(err.code, err.message)); return; }
    if (r && r.ok === false) { this.showError(errorText(r.error)); return; }
    if (!refuse) toast(ask.valeur ? "Rangé dans le coffre." : "Coffre ouvert.", { kind: "success" });
    this.closeDialog();
  }

  buildDialog(ask) {
    const title = el("h2", { class: "coffre-ask-title" });
    const timer = el("p", { class: "subtle root-info" });
    const error = el("p", { class: "root-error", role: "alert", hidden: true });
    const libelle = ask.valeur ? `Valeur de « ${ask.nom} »` : "Mot de passe maître";
    const input = secretInput({ name: ask.valeur ? "valeur" : "maitre", "aria-label": libelle, placeholder: libelle });
    const ident = ask.valeur ? el("input", { type: "text", name: "identifiant", autocomplete: "off", autocapitalize: "none", spellcheck: "false",
      "aria-label": "Identifiant (facultatif)", placeholder: "Identifiant (facultatif)" }) : null;
    const detail = ask.valeur ? el("p", { class: "subtle coffre-ask-detail" }, askDetail(ask)) : null;
    const refuse = el("button", { type: "button", onclick: () => this.answer(true) }, "Refuser");
    const open = el("button", { type: "submit", class: "primary" }, ask.valeur ? "Ranger" : "Ouvrir");
    const form = el("form", {
      class: "root-form",
      onsubmit: (e) => { e.preventDefault(); this.answer(false); },
    },
    el("div", { class: "coffre-ask-head" }, el("span", { class: "coffre-ask-icon", "aria-hidden": "true" }, svgIcon("lock")), title),
    ask.valeur ? el("code", { class: "coffre-ask-cmd", "aria-label": "Commande qui demande" }, ask.commande) : null,
    detail, timer, input, ident, error, el("div", { class: "sheet-actions" }, refuse, open));
    const dlg = el("dialog", { class: "sheet root-sheet coffre-sheet", "aria-label": ask.valeur ? "Valeur demandée" : "Ouverture du coffre" }, form);
    dlg.addEventListener("cancel", (e) => e.preventDefault());
    dlg.askId = ask.id;
    dlg.parts = { title, timer, error, input, ident, refuse, open };
    document.body.append(dlg);
    return dlg;
  }

  closeDialog() {
    this.ask = null;
    this.sending = false;
    const dlg = this.dialog;
    this.dialog = null;
    if (!dlg) return;
    dlg.parts.input.value = "";
    if (dlg.parts.ident) dlg.parts.ident.value = "";
    try { if (dlg.open) dlg.close(); } catch { /* déjà fermée */ }
    dlg.remove();
  }
}

// ---- page « Coffre » --------------------------------------------------------------------------

export function mountCoffre(root, api) {
  let alive = true;
  let tab = "entrees";
  let status = null;
  let gen = 0;
  const revealed = new Map();   // nom -> { node, timer }
  let ticker = null;

  const wrap = el("div", { class: "coffre-wrap" });
  clear(root).append(wrap);

  function hideAll() {
    for (const { node, timer } of revealed.values()) { clearTimeout(timer); node.remove(); }
    revealed.clear();
  }

  function stopTicker() { clearInterval(ticker); ticker = null; }

  async function refresh() {
    if (!alive) return;
    const g = ++gen;
    hideAll();
    stopTicker();
    clear(wrap).append(loading());
    let st;
    try { st = await withTimeout(api.call("coffre.status", {}), CALL_MS); } catch (e) {
      if (!alive || g !== gen) return;
      clear(wrap).append(errorState(errorText(e.code, e.message), refresh));
      return;
    }
    if (!alive || g !== gen) return;
    status = { ...st, until: st?.ouvert ? (st.permanent ? Infinity : deadline(st.expire_a, Date.now(), KEEP_MS)) : 0 };
    if (!st?.initialise) renderCreate();
    else if (!st.ouvert) renderClosed();
    else await renderOpen(g);
  }

  function head(...actions) {
    return el("div", { class: "page-head" }, el("h2", {}, "Coffre"), ...actions);
  }

  function formError() { return el("p", { class: "form-error", role: "alert", hidden: true }); }
  function showErr(node, msg) { node.textContent = msg; node.hidden = !msg; }

  function renderCreate() {
    const a = secretInput({ name: "maitre", placeholder: "Mot de passe maître", "aria-label": "Mot de passe maître" });
    const b = secretInput({ name: "maitre2", placeholder: "Confirmer", "aria-label": "Confirmer le mot de passe maître" });
    const err = formError();
    const btn = el("button", { type: "submit", class: "primary" }, "Créer le coffre");
    const form = el("form", { class: "coffre-form card flat", onsubmit: async (e) => {
      e.preventDefault();
      const v1 = a.value, v2 = b.value;
      a.value = ""; b.value = "";
      if (v1.length < MIN_MAITRE) { showErr(err, errorText("court")); return; }
      if (v1 !== v2) { showErr(err, errorText("differents")); return; }
      btn.disabled = true;
      try {
        const r = await secretCall(api, "coffre.creer", { maitre: v1 });
        if (r && r.ok === false) { showErr(err, errorText(r.error)); return; }
        toast("Coffre créé et ouvert.", { kind: "success" });
        refresh();
      } catch (ex) { showErr(err, errorText(ex.code, ex.message)); } finally { btn.disabled = false; }
    } },
    el("p", { class: "subtle" }, `Choisis le mot de passe maître (${MIN_MAITRE} caractères au moins). Il ne peut pas être retrouvé.`),
    el("label", { class: "field" }, "Mot de passe maître", a),
    el("label", { class: "field" }, "Confirmer", b),
    err, btn);
    clear(wrap).append(head(), form);
  }

  function renderClosed() {
    const input = secretInput({ name: "maitre", placeholder: "Mot de passe maître", "aria-label": "Mot de passe maître" });
    const err = formError();
    const btn = el("button", { type: "submit", class: "primary" }, "Ouvrir");
    const form = el("form", { class: "coffre-form card flat", onsubmit: async (e) => {
      e.preventDefault();
      const v = input.value;
      input.value = "";
      if (!v) { showErr(err, "Saisis le mot de passe maître."); return; }
      btn.disabled = true;
      try {
        const r = await secretCall(api, "coffre.ouvrir", { maitre: v });
        if (r && r.ok === false) { showErr(err, errorText(r.error)); return; }
        refresh();
      } catch (ex) { showErr(err, errorText(ex.code, ex.message)); } finally { btn.disabled = false; }
    } },
    el("div", { class: "coffre-state" }, svgIcon("lock"), el("span", {}, `Coffre fermé${status?.nb ? ` · ${status.nb} entrée${status.nb > 1 ? "s" : ""}` : ""}`)),
    el("label", { class: "field" }, "Mot de passe maître", input),
    err, btn);
    clear(wrap).append(head(), form);
  }

  async function renderOpen(g) {
    const left = el("span", { class: "coffre-left" });
    const upd = () => {
      const ms = status.until - Date.now();
      left.textContent = status.permanent ? "Ouvert en permanence" : ms > 0 ? `Ouvert, ${clock(ms)}` : "Ouvert";
    };
    upd();
    ticker = setInterval(upd, 1000);
    const closeBtn = el("button", { type: "button", onclick: async () => {
      closeBtn.disabled = true;
      try { await withTimeout(api.call("coffre.fermer", {}), CALL_MS); refresh(); } catch (e) {
        toast(errorText(e.code, e.message), { kind: "error" });
      } finally { closeBtn.disabled = false; }
    } }, svgIcon("lock"), "Fermer");
    const permBtn = el("button", { type: "button", title: status.permanent
      ? "Le coffre ne s'ouvrira plus seul : il faudra le mot de passe maître."
      : "Le coffre s'ouvre seul au démarrage et reste ouvert : plus de mot de passe à donner, CCS range et réutilise les secrets (sudo des machines, sites…).",
    onclick: async () => {
      permBtn.disabled = true;
      try {
        const r = await withTimeout(api.call("coffre.permanent", { actif: !status.permanent }), CALL_MS);
        if (r?.ok === false) toast(errorText(r.error), { kind: "error" });
        else toast(status.permanent ? "Mode permanent retiré." : "Coffre gardé ouvert en permanence.");
        refresh();
      } catch (e) { toast(errorText(e.code, e.message), { kind: "error" }); } finally { permBtn.disabled = false; }
    } }, svgIcon("lock"), status.permanent ? "Retirer le mode permanent" : "Garder ouvert en permanence");
    const tabs = el("div", { class: "seg coffre-tabs", role: "group", "aria-label": "Vue" },
      ...[["entrees", "Entrées"], ["journal", "Journal"]].map(([k, label]) =>
        el("button", { type: "button", "aria-pressed": String(tab === k), onclick: () => { if (tab !== k) { tab = k; refresh(); } } }, label)));
    const body = el("div", { class: "coffre-body" }, loading());
    clear(wrap).append(head(left, closeBtn), permBtn, tabs, body);
    if (tab === "journal") await renderJournal(g, body);
    else await renderEntries(g, body);
  }

  async function renderEntries(g, body) {
    let r;
    try { r = await withTimeout(api.call("coffre.lister", {}), CALL_MS); } catch (e) {
      if (!alive || g !== gen) return;
      if (e.code === "ferme") { refresh(); return; }
      clear(body).append(errorState(errorText(e.code, e.message), refresh));
      return;
    }
    if (!alive || g !== gen) return;
    if (r?.error === "ferme") { refresh(); return; }
    const entrees = Array.isArray(r?.entrees) ? r.entrees : [];
    const list = entrees.length
      ? el("ul", { class: "coffre-list" }, ...entrees.map(entryRow))
      : emptyState("Aucune entrée pour l'instant.");
    clear(body).append(list, addForm());
  }

  function entryRow(e) {
    const nom = String(e.nom || "");
    const slot = el("div", { class: "coffre-reveal" });
    const meta = [typeText(e.type), e.identifiant ? String(e.identifiant) : "",
      e.utilise ? `utilisé ${ago(e.utilise)}` : "jamais utilisé"].filter(Boolean).join(" · ");
    const voir = el("button", { type: "button", class: "small", onclick: () => reveal(nom, slot, voir) }, svgIcon("eye"), "Voir");
    const copier = el("button", { type: "button", class: "small", onclick: () => copy(nom, copier) }, svgIcon("copy"), "Copier");
    const suppr = el("button", { type: "button", class: "small danger", onclick: () => remove(nom, suppr) }, svgIcon("trash"), "Supprimer");
    return el("li", { class: "coffre-entry card flat", dataset: { nom } },
      el("div", { class: "coffre-entry-text" },
        el("strong", { class: "coffre-name" }, nom),
        el("span", { class: "subtle coffre-meta" }, meta),
        e.note ? el("span", { class: "subtle coffre-note" }, String(e.note)) : null),
      slot,
      el("div", { class: "coffre-actions" }, voir, copier, suppr));
  }

  async function fetchValue(nom) {
    const r = await withTimeout(api.call("coffre.reveler", { nom }), CALL_MS);
    if (r?.error) throw Object.assign(new Error(r.error), { code: r.error });
    return typeof r?.valeur === "string" ? r.valeur : "";
  }

  async function reveal(nom, slot, btn) {
    const old = revealed.get(nom);
    if (old) { clearTimeout(old.timer); old.node.remove(); revealed.delete(nom); return; }
    btn.disabled = true;
    try {
      const valeur = await fetchValue(nom);
      if (!alive) return;
      const node = el("code", { class: "coffre-value" }, valeur);
      slot.append(node);
      const timer = setTimeout(() => { node.remove(); revealed.delete(nom); }, SHOW_MS);
      revealed.set(nom, { node, timer });
    } catch (e) {
      if (e.code === "ferme") { refresh(); return; }
      toast(errorText(e.code, e.message), { kind: "error" });
    } finally { btn.disabled = false; }
  }

  async function copy(nom, btn) {
    btn.disabled = true;
    try {
      const valeur = await fetchValue(nom);
      await navigator.clipboard.writeText(valeur);
      toast("Copié.", { kind: "success" });
    } catch (e) {
      if (e.code === "ferme") { refresh(); return; }
      toast(e.code ? errorText(e.code, e.message) : "Copie impossible.", { kind: "error" });
    } finally { btn.disabled = false; }
  }

  async function remove(nom, btn) {
    const ok = await confirmSheet({ title: `Supprimer « ${nom} » ?`, body: "L'entrée sera effacée du coffre.", confirm: "Supprimer", danger: true });
    if (!ok || !alive) return;
    btn.disabled = true;
    try {
      const r = await withTimeout(api.call("coffre.supprimer", { nom }), CALL_MS);
      if (r && r.ok === false) { toast(errorText(r.error), { kind: "error" }); return; }
      toast("Entrée supprimée.");
      refresh();
    } catch (e) { toast(errorText(e.code, e.message), { kind: "error" }); } finally { btn.disabled = false; }
  }

  function addForm() {
    const nom = el("input", { type: "text", name: "nom", autocomplete: "off", autocapitalize: "none", spellcheck: "false", maxlength: "64", placeholder: "root@machine" });
    const type = el("select", { name: "type" }, ...TYPES.map(([k, label]) => el("option", { value: k }, label)));
    const ident = el("input", { type: "text", name: "identifiant", autocomplete: "off", autocapitalize: "none", spellcheck: "false" });
    const valeur = secretInput({ name: "valeur" });
    const note = el("textarea", { name: "note", rows: "2" });
    const err = formError();
    const btn = el("button", { type: "submit", class: "primary" }, svgIcon("plus"), "Ajouter");
    const form = el("form", { class: "coffre-form coffre-add card flat", onsubmit: async (e) => {
      e.preventDefault();
      const params = { nom: nom.value.trim(), type: type.value, valeur: valeur.value };
      if (ident.value.trim()) params.identifiant = ident.value.trim();
      if (note.value.trim()) params.note = note.value.trim();
      valeur.value = "";
      if (!NOM_RE.test(params.nom)) { showErr(err, errorText("nom")); return; }
      if (!params.valeur) { showErr(err, "Saisis la valeur."); return; }
      btn.disabled = true;
      try {
        const r = await secretCall(api, "coffre.ajouter", params);
        if (r && r.ok === false) { showErr(err, errorText(r.error)); return; }
        nom.value = ""; ident.value = ""; note.value = ""; type.value = TYPES[0][0];
        showErr(err, "");
        toast("Entrée ajoutée.", { kind: "success" });
        refresh();
      } catch (ex) { showErr(err, errorText(ex.code, ex.message)); } finally { btn.disabled = false; params.valeur = ""; }
    } },
    el("h3", {}, "Ajouter"),
    el("label", { class: "field" }, "Nom", nom),
    el("label", { class: "field" }, "Type", type),
    el("label", { class: "field" }, "Identifiant (facultatif)", ident),
    el("label", { class: "field" }, "Valeur", valeur),
    el("label", { class: "field" }, "Note (facultative)", note),
    err, btn);
    return form;
  }

  async function renderJournal(g, body) {
    let r;
    try { r = await withTimeout(api.call("coffre.journal", { limite: 100 }), CALL_MS); } catch (e) {
      if (!alive || g !== gen) return;
      clear(body).append(errorState(errorText(e.code, e.message), refresh));
      return;
    }
    if (!alive || g !== gen) return;
    const lignes = Array.isArray(r?.journal) ? r.journal : [];
    clear(body).append(lignes.length
      ? el("ul", { class: "coffre-journal" }, ...lignes.map((l) => el("li", { class: "coffre-log" },
        el("span", { class: `pill coffre-action ${l.action === "echec" || l.action === "refuse" ? "failed" : ""}` }, actionText(l.action)),
        el("span", { class: "coffre-log-text" },
          el("strong", {}, String(l.nom || "")),
          l.commande ? el("code", { class: "coffre-cmd" }, String(l.commande)) : null,
          el("span", { class: "subtle" }, [ago(l.at), l.source].filter(Boolean).join(" · "))))))
      : emptyState("Journal vide."));
  }

  const offs = [
    api.on("coffre.changed", () => refresh()),
    api.on("coffre.locked", (d) => { if (status?.ouvert) toast(lockedText(d?.reason)); refresh(); }),
    api.on("coffre.unlocked", () => refresh()),
    api.on("online", () => refresh()),
    api.on("machine", () => refresh()),
  ];

  refresh();

  return () => {
    alive = false;
    gen++;
    for (const off of offs) off();
    stopTicker();
    hideAll();
    clear(wrap);
  };
}
