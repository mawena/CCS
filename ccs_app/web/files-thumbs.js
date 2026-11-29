// Vignettes paresseuses du gestionnaire de fichiers : les images (3 Mo au plus) et les vidéos
// (4 Mo au plus, première image seulement : preload=metadata) remplacent leur icône quand elles
// arrivent à l'écran (IntersectionObserver ; sans lui, tout de suite). Deux chargements à la fois
// au plus ; les adresses blob: sont rendues à chaque nouveau rendu et à la fermeture.
import { el } from "./dom.js";
import { fetchFile } from "./files-manage.js";
import { mimeOf, viewKind } from "./viewer.js";

export const THUMB_MAX = { image: 3 * 1024 * 1024, video: 4 * 1024 * 1024 };
const PARALLEL = 2;

export class Thumbs {
  // abs(rel) : chemin absolu du fichier pour le pont.
  constructor(api, abs) {
    this.api = api;
    this.abs = abs;
    this.urls = new Set();
    this.queue = [];
    this.busy = 0;
    this.gen = 0;
    this.io = typeof IntersectionObserver === "function"
      ? new IntersectionObserver((seen) => {
        for (const e of seen) if (e.isIntersecting) { this.io.unobserve(e.target); this.push(e.target); }
      }, { rootMargin: "200px" })
      : null;
  }

  // L'icône `fallback`, enveloppée pour être remplacée par la vignette ; l'icône seule si le
  // fichier n'en a pas (dossier, autre type, vide ou trop gros).
  wrap(entry, fallback) {
    if (entry.dir) return fallback;
    const kind = viewKind(entry.name);
    if (!THUMB_MAX[kind] || !(entry.size > 0) || entry.size > THUMB_MAX[kind]) return fallback;
    const box = el("span", { class: `file-thumb t-${kind}`, dataset: { path: entry.path } }, fallback);
    box.thumb = { entry, kind, gen: this.gen };
    if (this.io) this.io.observe(box); else this.push(box);
    return box;
  }

  push(box) { this.queue.push(box); this.pump(); }

  pump() {
    while (this.busy < PARALLEL && this.queue.length) {
      const box = this.queue.shift();
      if (box.thumb?.gen !== this.gen) continue;
      this.busy++;
      this.load(box).finally(() => { this.busy--; this.pump(); });
    }
  }

  async load(box) {
    const { entry, kind, gen } = box.thumb;
    let blob;
    try { blob = await fetchFile(this.api, this.abs(entry.path)); } catch { return; }   // l'icône reste
    if (gen !== this.gen) return;
    const url = URL.createObjectURL(new Blob([blob], { type: mimeOf(entry.name) }));
    this.urls.add(url);
    const media = kind === "image"
      ? el("img", { class: "file-thumb-media", src: url, alt: "", decoding: "async" })
      : el("video", { class: "file-thumb-media", src: url, preload: "metadata", muted: true, playsinline: true });
    const keep = [...box.childNodes];
    media.addEventListener("error", () => box.replaceChildren(...keep));
    box.replaceChildren(media);
    box.classList.add("ready");
  }

  // Nouveau rendu ou fermeture : on oublie ce qui attend et on rend les adresses blob:.
  reset() {
    this.gen++;
    this.queue = [];
    this.io?.disconnect();
    for (const u of this.urls) URL.revokeObjectURL(u);
    this.urls.clear();
  }
}
