// Galerie de la conversation : tous les médias (images et vidéos des réponses, images jointes,
// sons) et les fichiers cités, en grille. Un clic ouvre la visionneuse, qui fait défiler toute
// la liste. Construit par el() seulement.
import { el } from "./dom.js";
import { icon, kindOf } from "./files-manage.js";
import { resolveSrc, viewItem } from "./chat-rich.js";
import { openViewer, viewKind } from "./viewer.js";

const MEDIA = "img.rich-img, video.rich-video, audio.rich-audio, img.bubble-image, a.file-link[data-path]";
const FILTERS = [["all", "Tout"], ["media", "Médias"], ["file", "Fichiers"]];

// Les éléments de la conversation `thread`, dans l'ordre du fil, sans doublon (même chemin ou même source).
export function collectMedia(thread, cwd = "") {
  const seen = new Map();
  for (const n of thread.querySelectorAll(MEDIA)) {
    let it;
    if (n.classList.contains("file-link")) {
      const p = n.dataset.path;
      it = { name: p.split("/").pop(), path: resolveSrc(p, cwd)?.path || p, rel: p, line: Number(n.dataset.line) || null };
      it.kind = viewKind(it.name);
    } else if (n.classList.contains("bubble-image")) {
      const src = n.getAttribute("src");
      if (!src) continue;
      it = { kind: "image", src, name: n.getAttribute("alt") || "Image jointe" };
    } else if (n.tagName === "AUDIO") {
      const base = viewItem(n);
      it = { ...base, kind: "audio" };
    } else {
      it = viewItem(n);
    }
    if (!it.src && !it.path) continue;
    const key = it.path || it.src;
    if (!seen.has(key)) seen.set(key, it);
  }
  return [...seen.values()];
}

const isMedia = (it) => ["image", "video", "audio"].includes(it.kind);

function cell(it, onclick) {
  const label = it.name || (it.path || it.src || "").split("/").pop() || "Sans nom";
  const btn = el("button", { type: "button", class: "gallery-cell", title: label, "aria-label": label, onclick });
  if (it.kind === "image" && it.src) {
    btn.append(el("img", { src: it.src, alt: "", loading: "lazy" }));
  } else if (it.kind === "video" && it.src) {
    btn.append(el("video", { src: it.src, preload: "metadata", muted: true, playsinline: true }),
      el("span", { class: "gallery-badge" }, "Vidéo"));
  } else {
    const ico = { image: "image", video: "media", audio: "music", pdf: "doc", office: "doc", text: "text" }[it.kind];
    btn.append(icon(ico || kindOf(label)), el("span", { class: "gallery-name" }, label));
  }
  return btn;
}

// Ouvre la galerie de `thread`. opts : { cwd, api, openFile(rel, {line}) }.
export function openGallery(thread, opts = {}) {
  const all = collectMedia(thread, opts.cwd);
  const grid = el("div", { class: "gallery-grid" });
  const tabs = el("div", { class: "gallery-tabs", role: "tablist" });
  const count = el("span", { class: "subtle gallery-count" });
  const viewerOpts = { api: opts.api, onOpenFile: opts.openFile
    ? (it) => { dlg.close(); opts.openFile(it.rel || it.path, { line: it.line }); } : null };
  let filter = "all";
  const draw = () => {
    const list = all.filter((it) => filter === "all" || (filter === "media") === isMedia(it));
    for (const b of tabs.children) b.classList.toggle("on", b.dataset.f === filter);
    count.textContent = `${list.length} élément${list.length > 1 ? "s" : ""}`;
    grid.replaceChildren(...(list.length ? list.map((it, i) => cell(it, () => openViewer(list, i, viewerOpts)))
      : [el("p", { class: "subtle" }, filter === "file" ? "Aucun fichier cité dans cette conversation."
        : "Aucun média dans cette conversation.")]));
  };
  for (const [f, text] of FILTERS) {
    tabs.append(el("button", { type: "button", class: "small flat", role: "tab", dataset: { f },
      onclick: () => { filter = f; draw(); } }, text));
  }
  const dlg = el("dialog", { class: "gallery", "aria-label": "Galerie de la conversation" },
    el("div", { class: "gallery-bar" }, el("h2", {}, "Galerie"), count,
      el("button", { type: "button", class: "flat small", "aria-label": "Fermer", title: "Fermer",
        onclick: () => dlg.close() }, icon("close"))),
    tabs, grid);
  dlg.addEventListener("close", () => dlg.remove());
  draw();
  document.body.append(dlg);
  dlg.showModal();
  return { dlg, items: all };
}
