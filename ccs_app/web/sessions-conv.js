// Conversations de l'historique : ligne (reprise d'un tap, marque « ouverte », coût), menu « ⋯ »
// avec aperçu sans ouvrir et renommage. Utilisé par la liste de Sessions et par l'écran Projet.
import { ago, clear, contextMenu, el, errorState, loading, promptSheet, toast } from "./dom.js";
import { quoteBlock } from "./chat-message.js";
import { split } from "./chat-quote.js";
import { fromBase64, saveBlob } from "./files-manage.js";
import { svgIcon } from "./icons.js";
import { markSigns, sessionMarkItems } from "./project-marks.js";

const base = (p) => (p || "").split("/").filter(Boolean).pop() || p;
export const titleOf = (c) => c.title || c.first_prompt || "(sans titre)";

// Feuille modale : titre, contenu, boutons. Renvoie { dlg, close }.
export function sheet(title, content, actions = []) {
  const dlg = el("dialog", { class: "sheet wide", "aria-label": title });
  const close = () => { if (dlg.open) dlg.close(); dlg.remove(); };
  dlg.append(el("h2", {}, title), content, el("div", { class: "sheet-actions" }, ...actions));
  dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(dlg);
  dlg.showModal();
  return { dlg, close };
}

// ---- coût : demandé quand la ligne est visible, une requête à la fois -----------------------

const costs = new Map();             // chemin + date → { short, text }
let queue = Promise.resolve();

function loadCost(api, c, node) {
  const key = `${c.path}:${c.updated_at}`;
  const show = (r) => { if (r.short) { node.textContent = r.short; node.title = `Coût de la conversation (équivalent API) : ${r.text}`; } };
  if (costs.has(key)) { show(costs.get(key)); return; }
  queue = queue.then(async () => {
    if (!node.isConnected) return;
    try { const r = await api.call("conversations.cost", { path: c.path }); costs.set(key, r); show(r); } catch { /* le coût est un plus : on l'omet */ }
  });
}

function whenVisible(node, run) {
  if (!("IntersectionObserver" in window)) { run(); return; }
  const io = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) { io.disconnect(); run(); }
  });
  io.observe(node);
}

// ---- ligne ----------------------------------------------------------------------------------

// ctx : { api, opened: Set de session_id, resume(c), changed() }
export function convRow(c, ctx, { showProject = true } = {}) {
  const cost = el("span", { class: "conv-cost subtle" });
  const name = el("strong", {}, titleOf(c));
  const meta = [showProject ? base(c.cwd) : null, ago(c.updated_at)].filter(Boolean).join(" · ");
  const main = el("button", { class: "conv-main", disabled: !c.folder_exists, onclick: () => ctx.resume(c) },
    el("span", { class: "conv-title" }, ...markSigns(c), name, ctx.opened.has(c.session_id) ? el("span", { class: "badge open" }, "ouverte") : null),
    el("span", { class: "subtle conv-meta" }, meta, " ", cost));
  const more = el("button", { class: "flat conv-more", "aria-label": `Actions pour ${titleOf(c)}`, title: "Actions",
    onclick: () => convMenu(c, ctx, name) }, svgIcon("ellipsis", { size: 18 }));
  const row = el("div", { class: `item conv${c.pinned ? " pinned" : ""}` }, main, more);
  row.addEventListener("contextmenu", (e) => contextMenu(e, [
    { label: "Reprendre", disabled: !c.folder_exists, run: () => ctx.resume(c) },
    { label: "Aperçu", run: () => preview(c, ctx) },
    { label: "Renommer…", run: () => rename(c, ctx, name) },
    null,
    ...sessionMarkItems(ctx.api, c.session_id, c),
    null,
    { label: "Exporter en Markdown", run: () => exportConversation(ctx.api, c, "md") },
    { label: "Exporter en PDF", run: () => exportConversation(ctx.api, c, "pdf") },
    { label: "Partager…", run: () => shareConversation(ctx.api, c.path, titleOf(c)) },
    { label: "Copier le chemin du projet", run: () => copy(c.cwd) },
    ...(ctx.trash ? [null, { label: "Supprimer…", danger: true, run: () => ctx.trash(c) }] : []),
  ]));
  whenVisible(row, () => loadCost(ctx.api, c, cost));
  return row;
}

function convMenu(c, ctx, nameNode) {
  const { close } = sheet(titleOf(c), el("p", { class: "subtle" }, base(c.cwd)), [
    ...sessionMarkItems(ctx.api, c.session_id, c).map((it) => el("button", { type: "button", onclick: () => { close(); it.run(); } }, it.label)),
    el("button", { type: "button", onclick: () => { close(); preview(c, ctx); } }, "Aperçu"),
    el("button", { type: "button", onclick: () => { close(); rename(c, ctx, nameNode); } }, "Renommer"),
    el("button", { type: "button", onclick: () => { close(); exportConversation(ctx.api, c, "md"); } }, "Exporter en Markdown"),
    el("button", { type: "button", onclick: () => { close(); exportConversation(ctx.api, c, "pdf"); } }, "Exporter en PDF"),
    el("button", { type: "button", onclick: () => { close(); shareConversation(ctx.api, c.path, titleOf(c)); } }, "Partager"),
    ctx.trash ? el("button", { type: "button", class: "danger", onclick: () => { close(); ctx.trash(c); } }, "Supprimer") : null,
    el("button", { type: "button", class: "primary", disabled: !c.folder_exists, onclick: () => { close(); ctx.resume(c); } }, "Reprendre"),
  ]);
}

// ---- aperçu sans ouvrir ---------------------------------------------------------------------

const PREVIEW_MESSAGES = 12;

function preview(c, ctx) {
  const body = el("div", { class: "preview-body" });
  const { close } = sheet(titleOf(c), body, [
    el("button", { type: "button", onclick: () => close() }, "Fermer"),
    el("button", { type: "button", class: "primary", disabled: !c.folder_exists, onclick: () => { close(); ctx.resume(c); } }, "Reprendre"),
  ]);
  const load = async () => {
    clear(body).append(loading());
    let r;
    try { r = await ctx.api.call("conversations.messages", { path: c.path, limit: PREVIEW_MESSAGES * 3 }); } catch (e) {
      clear(body).append(errorState(e.message, load));
      return;
    }
    // le pont envoie « utilisateur » / « assistant » (preview.py) ; les majuscules restent acceptées
    const kind = (m) => { const role = String(m.role || "").toLowerCase(); return role === "user" ? "user" : role === "assistant" ? "claude" : null; };
    const shown = (r.messages || []).filter((m) => kind(m) && m.text).slice(-PREVIEW_MESSAGES);
    clear(body);
    if (!shown.length) { body.append(el("p", { class: "subtle" }, "Rien à afficher dans cette conversation.")); return; }
    for (const m of shown) {
      // réponse à un message cité : la citation à part (repliée), puis la réponse
      const q = kind(m) === "user" ? split(m.text) : null;
      const full = q ? q.body : m.text;
      const text = full.length > 700 ? `${full.slice(0, 700)}…` : full;
      body.append(el("div", { class: `pv ${kind(m)}` },
        el("span", { class: "subtle" }, kind(m) === "user" ? "Toi" : "Claude"),
        el("div", { class: "pv-text" }, q ? quoteBlock(q) : null, text)));
    }
  };
  load();
}

// ---- exporter (Markdown ou PDF) ---------------------------------------------------------------

// Le pont produit le fichier (`conversations.export`) puis le livre morceau par morceau ; le
// navigateur l'enregistre dans ses téléchargements. Le PDF peut prendre quelques secondes.
export async function exportConversation(api, c, format) {
  const label = format === "pdf" ? "PDF" : "Markdown";
  const note = toast(`Export en ${label} de « ${titleOf(c)} »…`, { timeout: 600000 });
  try {
    const parts = [];
    let got = 0, r;
    do {
      r = await api.call("conversations.export", { path: c.path, format, offset: got });
      const bytes = fromBase64(r.data);
      parts.push(bytes);
      got += bytes.length;
      if (!bytes.length) break;
    } while (!r.done);
    saveBlob(new Blob(parts, { type: r.mime }), r.name);
    toast(`« ${r.name} » téléchargé.`);
  } catch (e) {
    toast(e.message || "Export impossible.", { kind: "error" });
  } finally {
    note();
  }
}

// ---- partager (lien public en lecture seule) --------------------------------------------------

export const SHARE_DURATIONS = [[1, "1 h"], [24, "24 h"], [168, "7 jours"], [720, "30 jours"]];

// Date d'expiration lisible (horodatage Unix en secondes).
export const shareExpiry = (ts) => new Date(ts * 1000).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" });

// Copie le lien ; si le presse-papiers est refusé (page non sécurisée, vieux navigateur), sélectionne
// le texte du champ `field` pour une copie à la main.
export async function copyLink(url, field = null) {
  try { await navigator.clipboard.writeText(url); toast("Lien copié.", { kind: "success" }); return true; } catch {
    if (field) { field.focus(); field.select(); toast("Lien sélectionné : copie-le avec Ctrl+C (ou appui long).", { kind: "error" }); }
    else toast("Copie impossible ici.", { kind: "error" });
    return false;
  }
}

// Champ du lien (lecture seule) et son bouton « Copier ».
export function linkField(url) {
  const field = el("input", { type: "text", readonly: true, value: url, "aria-label": "Lien de partage", class: "share-url" });
  field.addEventListener("focus", () => field.select());
  return el("div", { class: "row share-link" }, field,
    el("button", { type: "button", class: "small", onclick: () => copyLink(url, field) }, "Copier"));
}

// Feuille « Partager » : durée au choix, `share.create` sur le journal `path`, puis le lien à copier.
export function shareConversation(api, path, title) {
  let hours = 24;
  const choice = el("div", { class: "theme-choice", role: "group", "aria-label": "Durée du lien" });
  const drawChoice = () => clear(choice).append(...SHARE_DURATIONS.map(([h, label]) =>
    el("button", { type: "button", "aria-pressed": String(hours === h), onclick: () => { hours = h; drawChoice(); } }, label)));
  drawChoice();
  const result = el("div", { class: "share-result" });
  const body = el("div", {}, el("p", { class: "subtle" }, `« ${title || "(sans titre)"} » : lien public en lecture seule. Qui a le lien peut lire la conversation jusqu'à son expiration.`),
    el("p", { class: "subtle" }, "Durée du lien"), choice, result);
  const create = el("button", { type: "button", class: "primary", onclick: async () => {
    create.disabled = true;
    clear(result).append(loading("Création du lien…"));
    try {
      const r = await api.call("share.create", { conversation: path, hours });
      clear(result).append(linkField(r.url), el("p", { class: "subtle" }, `Expire le ${shareExpiry(r.expires)}.`));
      create.hidden = true;
      choice.hidden = true;
    } catch (e) {
      clear(result).append(el("p", { class: "form-error" }, e.message || "Création du lien impossible."));
      create.disabled = false;
    }
  } }, "Créer le lien");
  const { close } = sheet("Partager la conversation", body, [el("button", { type: "button", onclick: () => close() }, "Fermer"), create]);
}

// ---- renommer -------------------------------------------------------------------------------

export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast("Copié.", { kind: "success" }); } catch { toast("Copie impossible ici.", { kind: "error" }); }
}

// Renomme une conversation (journal de Claude Code) ; prévient les onglets ouverts par
// l'événement « ccs:conv-renamed ». Promesse : le nouveau titre, ou null.
export async function renameConversation(api, c) {
  const title = await promptSheet({ title: "Renommer la conversation", value: titleOf(c), label: "Nouveau titre", confirm: "Renommer",
    check: async (v) => (await api.call("conversations.rename", { session_id: c.session_id, title: v, path: c.path })).title });
  if (title === null) return null;
  c.title = title;
  document.dispatchEvent(new CustomEvent("ccs:conv-renamed", { detail: { session_id: c.session_id, title } }));
  toast("Conversation renommée.", { kind: "success" });
  return title;
}

async function rename(c, ctx, nameNode) {
  const title = await renameConversation(ctx.api, c);
  if (title !== null) nameNode.textContent = title;
}
