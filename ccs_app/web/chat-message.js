// Messages du fil : bulle de l'utilisateur (avec ce qu'elle cite), réponse de Claude, et leur rangée
// d'actions (« Répondre »). Les boutons n'ont pas de texte dans la page (icône, libellé posé par la
// feuille de style) : la recherche dans le fil lit le texte des messages.
import { el } from "./dom.js";
import { openViewer } from "./viewer.js";
import { CLAUDE, ME, QUOTE_MAX, SELECTION_MAX, SHOWN, excerpt, sourceText, split } from "./chat-quote.js";

const SVG = "http://www.w3.org/2000/svg";
export function icon(shapes) {                       // petite icône 15 px au trait de 1,75 (comme svgIcon), construite nœud par nœud
  const svg = document.createElementNS(SVG, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: 15, height: 15, fill: "none", stroke: "currentColor",
    "stroke-width": 1.75, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  for (const [tag, attrs] of shapes) {
    const n = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    svg.append(n);
  }
  return svg;
}
export const REPLY_ICON = [["path", { d: "m9 14-5-5 5-5" }], ["path", { d: "M4 9h10.5a5.5 5.5 0 0 1 0 11H11" }]];

// Citation montrée dans une bulle : l'auteur (posé par la feuille de style) et le passage, replié
// sur quelques lignes (un clic le déplie). `render(nœud, markdown)` : rend le passage d'une réponse
// de Claude (du Markdown) ; sans lui, ou en attendant, le texte tel quel. Un message de
// l'utilisateur cité reste tel quel, comme dans sa bulle (ses retours à la ligne comptent).
export function quoteBlock(q, render = null) {
  const text = el("div", { class: "quoted-text" }, q.text);
  if (q.author === CLAUDE) render?.(text, q.text);
  return el("blockquote", { class: "quoted", dataset: { author: SHOWN[q.author], key: q.author } }, text);
}

// Sélection de texte faite en entier dans `node` : { text, quoted } (`quoted` : l'auteur du passage
// cité si la sélection est dans la citation d'une bulle), ou null.
export function selectionIn(node) {
  const sel = window.getSelection?.();
  if (!node || !sel || sel.isCollapsed || !sel.rangeCount) return null;
  const where = sel.getRangeAt(0).commonAncestorContainer;
  const text = where && node.contains(where) ? sel.toString().trim() : "";
  if (!text) return null;
  const inside = where.nodeType === 1 ? where : where.parentElement;
  return { text, quoted: inside?.closest?.(".quoted")?.dataset.key || null };
}

// Rangée d'actions d'un message. `actions` : [{ key, label, icon, run(msg) }].
function actionsRow(msg, actions) {
  const row = el("div", { class: "msg-actions" });
  for (const a of actions) {
    row.append(el("button", { type: "button", class: "msg-act", "aria-label": a.label, title: a.label,
      dataset: { act: a.key, label: a.label }, onclick: () => a.run(msg) }, icon(a.icon)));
  }
  // Le passage sélectionné est relevé à l'appui : le clic sur le bouton peut défaire la sélection.
  row.addEventListener("pointerdown", () => { msg.selected = selectionIn(msg.content); });
  row.addEventListener("mousedown", (e) => e.preventDefault());
  return row;
}

// `msgId` : identifiant stable du message (étiquettes), le même en direct et à la relecture.
export function setMsgId(node, msgId) {
  node.msgId = msgId || "";
  if (msgId) node.dataset.msg = msgId; else delete node.dataset.msg;
}

// Heure d'un message (`ts` en secondes epoch, sinon maintenant) : « 14:05 » aujourd'hui, « hier 14:05 »,
// « 12 déc. 14:05 » avant (année ajoutée si ce n'est pas la même), date complète au survol.
// Le texte est posé par la feuille de style (data-t) : la recherche dans le fil ne le voit pas.
export function timeLabel(ts, now = new Date()) {
  const d = new Date(ts * 1000);
  const hm = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86400000);
  if (diff === 0) return hm;
  if (diff === 1) return `hier ${hm}`;
  const opts = { day: "numeric", month: "short", ...(d.getFullYear() !== now.getFullYear() ? { year: "numeric" } : {}) };
  return `${d.toLocaleDateString("fr-FR", opts)} ${hm}`;
}

export function stampTime(node, ts) {
  const t = typeof ts === "number" && ts > 0 ? ts : Date.now() / 1000;
  node.ts = t;
  const d = new Date(t * 1000);
  const time = el("time", { class: "msg-time", datetime: d.toISOString(),
    title: d.toLocaleString("fr-FR", { dateStyle: "full", timeStyle: "short" }), dataset: { t: timeLabel(t) } });
  node.timeNode?.remove();
  node.timeNode = time;
  node.insertBefore(time, [...node.children].find((c) => c.classList.contains("msg-actions")) || null);
  return node;
}

function messageNode(kind, author, content, actions, msgId = "", ts = null) {
  const node = el("div", { class: `msg ${kind}` }, content);
  node.author = author;          // CLAUDE | ME
  node.content = content;        // ce que le message montre (bulle, Markdown rendu)
  node.raw = "";                 // son texte d'origine
  node.selected = null;
  node.tagsNode = null;          // pastilles des étiquettes, entre le message et ses actions
  setMsgId(node, msgId);
  stampTime(node, ts);
  if (actions?.length) node.append(actionsRow(node, actions));
  return node;
}

// Images jointes à une bulle : `images` est la liste des images ({ media_type, data } en base64)
// ou leur nombre ; avec un nombre, `load()` les relit (journal) et leur place reste réservée.
// Un clic ouvre la visionneuse, avec les autres images de la bulle en galerie.
export function imageStrip(images, load = null) {
  const n = Array.isArray(images) ? images.length : images;
  if (!n) return null;
  const strip = el("div", { class: "bubble-images" });
  const show = list => {
    const ext = (t) => (String(t).split("/")[1] || "png").replace("jpeg", "jpg").replace(/\+.*/, "");
    const items = list.map((img, i) => ({ kind: "image", src: `data:${img.media_type};base64,${img.data}`,
      name: `Image jointe ${i + 1}.${ext(img.media_type)}` }));
    strip.replaceChildren(...items.map((it, i) => {
      const node = el("img", { class: "bubble-image", alt: "Image jointe", loading: "lazy", src: it.src, title: "Agrandir" });
      node.addEventListener("click", () => openViewer(items, i));
      return node;
    }));
  };
  const fallback = () => strip.replaceChildren(el("div", { class: "subtle" }, `${n} image(s) jointe(s)`));
  if (Array.isArray(images)) show(images);
  else if (!load) fallback();
  else {
    strip.append(...Array.from({ length: n }, () => el("div", { class: "bubble-image pending" })));
    load().then(list => (list?.length ? show(list) : fallback()), fallback);
  }
  return strip;
}

// Bulle d'un message de l'utilisateur ; `text` peut commencer par une citation (chat-quote.js).
// `images`, `loadImages` : voir imageStrip.
export function userNode(text, images = 0, actions = [], renderQuote = null, msgId = "", loadImages = null, ts = null) {
  const q = split(text);
  const bubble = el("div", { class: "bubble" }, q ? quoteBlock(q, renderQuote) : null, q ? q.body : text,
    imageStrip(images, loadImages));
  const node = messageNode("user", ME, bubble, actions, msgId, ts);
  node.raw = text;
  return node;
}

// Réponse de Claude : le Markdown rendu va dans `node.content`, son texte d'origine dans `node.raw`.
export function claudeNode(actions = [], msgId = "", ts = null) {
  return messageNode("claude", CLAUDE, el("div", { class: "md" }), actions, msgId, ts);
}

// Ce qu'on cite d'un message : le passage sélectionné dedans, sinon son texte (début d'un long
// message). Pour une bulle qui citait déjà quelque chose : la réponse, pas sa citation.
export function quoteOf(msg) {
  const picked = msg.selected || selectionIn(msg.content);
  msg.selected = null;
  if (picked) return { author: picked.quoted || msg.author, text: excerpt(picked.text, SELECTION_MAX) };
  const text = excerpt(msg.author === ME ? sourceText(msg.raw) : msg.raw, QUOTE_MAX);
  return text ? { author: msg.author, text } : null;
}
