// Visionneuse (phase 59) : une fenêtre plein écran commune pour lire une image, une vidéo, un son,
// un PDF, un texte ou un code, et proposer le téléchargement des autres fichiers. Plusieurs
// éléments forment une galerie (flèches, clavier, glisser du doigt). Images : zoom à la molette,
// aux boutons, au pincement ou au double toucher, déplacement une fois zoomé ; glisser vers le bas
// ferme. Construit par el() seulement ; le Markdown passe par le rendu nettoyé du pont.
import { el, clear, setHtml, toast } from "./dom.js";
import { icon, label, kindOf, fetchFile, saveBlob, download, size } from "./files-manage.js";

export const MAX_VIEW = 100 * 1024 * 1024;     // au-delà, on propose seulement le téléchargement
const MAX_LINES = 20000;                       // au-delà, le texte s'affiche sans numéros de ligne
const MIME = {
  png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif", webp: "image/webp",
  svg: "image/svg+xml", bmp: "image/bmp", ico: "image/x-icon", avif: "image/avif",
  mp4: "video/mp4", m4v: "video/mp4", webm: "video/webm", mov: "video/quicktime",
  mp3: "audio/mpeg", ogg: "audio/ogg", oga: "audio/ogg", opus: "audio/ogg", wav: "audio/wav",
  m4a: "audio/mp4", aac: "audio/aac", flac: "audio/flac", pdf: "application/pdf",
};
const KIND_LABEL = { image: "Image", video: "Vidéo", audio: "Son", pdf: "PDF", text: "Texte", file: "Fichier" };

const ext = (name) => {
  const m = /\.([a-z0-9]+)$/i.exec(String(name || "").split(/[?#]/)[0]);
  return m ? m[1].toLowerCase() : "";
};
const baseName = (p) => decodeURIComponent(String(p || "").split(/[?#]/)[0].split("/").filter(Boolean).pop() || "fichier");

// Ce que la visionneuse sait montrer d'après le nom : image, video, audio, pdf, text ou file.
export function viewKind(name) {
  const mime = MIME[ext(name)] || "";
  if (mime === "application/pdf") return "pdf";
  if (mime) return mime.split("/")[0];
  return ["code", "config", "text"].includes(kindOf(baseName(name))) ? "text" : "file";
}

const ICON_OF = { image: "image", video: "media", audio: "media", pdf: "doc", text: "text" };

// items : [{ name, kind?, src? (https, blob: ou data:), path? (absolu, lu par le pont), line? }]
// opts : { api, onOpenFile(item) — « Ouvrir dans Fichiers », onClose() }
export function openViewer(items, index = 0, opts = {}) {
  const list = (items || []).filter((it) => it && (it.src || it.path)).map((it) => {
    const name = it.name || baseName(it.path || it.src);
    return { ...it, name, kind: it.kind || viewKind(it.path || name) };
  });
  if (!list.length) return null;
  return new Viewer(list, Math.min(Math.max(0, index), list.length - 1), opts);
}

class Viewer {
  constructor(items, index, opts) {
    this.items = items;
    this.opts = opts;
    this.cache = new Map();                // chemin → Promise<{ blob, url }>
    this.seq = 0;
    this.zoom = { s: 1, x: 0, y: 0 };
    const btn = (name, text, onclick, cls = "") => el("button", { type: "button", class: `viewer-btn ${cls}`.trim(),
      title: text, "aria-label": text, onclick }, icon(name), label(text));
    this.icon = el("span", { class: "viewer-kind" });
    this.name = el("strong", { class: "viewer-name" });
    this.meta = el("span", { class: "viewer-meta" });
    this.b = {
      out: btn("zoom-out", "Réduire", () => this.scale(1 / 1.5), "zoom"),
      in: btn("zoom-in", "Agrandir", () => this.scale(1.5), "zoom"),
      fit: btn("fit", "Taille réelle", () => this.fit(), "zoom"),
      md: btn("eye", "Aperçu", () => this.toggleMarkdown()),
      wrap: btn("wrap", "Retour à la ligne", () => this.body.classList.toggle("wrap")),
      copy: btn("copy", "Copier", () => this.copy()),
      tab: btn("external", "Nouvel onglet", () => this.newTab()),
      files: btn("open", "Ouvrir dans Fichiers", () => this.openInFiles()),
      save: btn("download", "Télécharger", () => this.save()),
    };
    const close = btn("close", "Fermer", () => this.close(), "viewer-close");
    this.body = el("div", { class: "viewer-body" });
    this.prev = el("button", { type: "button", class: "viewer-nav prev", title: "Précédent", "aria-label": "Précédent",
      onclick: () => this.step(-1) }, icon("back"));
    this.next = el("button", { type: "button", class: "viewer-nav next", title: "Suivant", "aria-label": "Suivant",
      onclick: () => this.step(1) }, icon("chevron"));
    this.stage = el("div", { class: "viewer-stage" }, this.body, this.prev, this.next);
    this.dots = el("div", { class: "viewer-dots" });
    this.dlg = el("dialog", { class: "viewer", "aria-label": "Visionneuse" },
      el("header", { class: "viewer-bar" },
        el("div", { class: "viewer-title" }, this.icon, el("div", { class: "viewer-names" }, this.name, this.meta)),
        el("div", { class: "viewer-actions" }, ...Object.values(this.b), close)),
      this.stage, this.dots);
    this.stage.addEventListener("click", (e) => { if (e.target === this.stage || e.target === this.body) this.close(); });
    this.dlg.addEventListener("keydown", (e) => this.key(e));
    this.dlg.addEventListener("close", () => this.cleanup());
    this.gestures();
    document.body.append(this.dlg);
    this.dlg.showModal();
    this.show(index);
  }

  get item() { return this.items[this.index]; }

  // ---- affichage ------------------------------------------------------------------------------
  show(i) {
    this.index = (i + this.items.length) % this.items.length;
    const it = this.item;
    const seq = ++this.seq;
    this.text = null;
    this.zoom = { s: 1, x: 0, y: 0 };
    this.dlg.dataset.kind = it.kind;
    clear(this.icon).append(icon(ICON_OF[it.kind] || kindOf(it.name)));
    this.name.textContent = it.name;
    this.name.title = it.path || it.name;
    this.setMeta();
    const many = this.items.length > 1;
    this.prev.hidden = !many;
    this.next.hidden = !many;
    clear(this.dots).append(...(many && this.items.length <= 12 ? this.items.map((_, k) =>
      el("span", { class: k === this.index ? "dot on" : "dot" })) : []));
    for (const b of Object.values(this.b)) b.hidden = true;
    this.b.save.hidden = false;
    this.b.files.hidden = !(this.opts.onOpenFile && it.path);
    this.body.className = `viewer-body is-${it.kind}`;
    const live = () => seq === this.seq && this.dlg.open;
    const run = { image: () => this.showImage(it, live), video: () => this.showMedia(it, live, "video"),
      audio: () => this.showMedia(it, live, "audio"), pdf: () => this.showPdf(it, live),
      text: () => this.showText(it, live) }[it.kind];
    if (run) run().catch((e) => live() && this.fail(e, () => this.show(this.index)));
    else this.showFile(it);
  }

  setMeta(extra = "") {
    const it = this.item;
    const parts = [KIND_LABEL[it.kind] || "Fichier"];
    if (it.size) parts.push(size(it.size));
    if (it.line) parts.push(`ligne ${it.line}`);
    if (extra) parts.push(extra);
    if (this.items.length > 1) parts.push(`${this.index + 1} / ${this.items.length}`);
    this.meta.textContent = parts.join(" · ");
  }

  loading(text = "Chargement…") {
    const bar = el("span", { class: "viewer-progress-bar" });
    const pct = el("span", { class: "viewer-progress-text" });
    clear(this.body).append(el("div", { class: "viewer-loading", role: "status" },
      el("span", { class: "viewer-spinner" }), el("span", {}, text),
      el("span", { class: "viewer-progress" }, bar), pct));
    return (got, total) => {
      if (total > MAX_VIEW) throw Object.assign(new Error("Fichier trop gros pour être affiché ici."), { tooBig: true });
      if (!total) return;
      this.item.size ||= total;
      bar.style.width = `${Math.round((got / total) * 100)}%`;
      pct.textContent = `${size(got)} / ${size(total)}`;
    };
  }

  fail(e, retry) {
    if (e?.tooBig) { this.showFile(this.item, e.message); return; }
    clear(this.body).append(el("div", { class: "viewer-panel viewer-error" },
      icon("warning", "big"), el("p", {}, e?.message || "Lecture impossible."),
      el("div", { class: "viewer-row" }, el("button", { type: "button", onclick: retry }, "Réessayer"))));
  }

  // Adresse lisible par le navigateur : la source donnée, ou le fichier lu par le pont (avec son
  // vrai type, sinon Safari refuse de lire les vidéos et les PDF).
  async url(it, progress) {
    if (it.src) return it.src;
    return (await this.blob(it, progress)).url;
  }

  blob(it, progress = null) {
    if (!this.cache.has(it.path)) {
      const job = (async () => {
        if (!this.opts.api) throw new Error("Fichier indisponible.");
        const raw = await fetchFile(this.opts.api, it.path, progress);
        const blob = new Blob([raw], { type: MIME[ext(it.path)] || "application/octet-stream" });
        return { blob, url: URL.createObjectURL(blob) };
      })();
      this.cache.set(it.path, job);
      job.catch(() => this.cache.delete(it.path));
    }
    return this.cache.get(it.path);
  }

  async showImage(it, live) {
    const progress = it.src ? null : this.loading();
    const src = await this.url(it, progress);
    if (!live()) return;
    const img = el("img", { class: "viewer-img", alt: it.name, src, draggable: "false" });
    img.addEventListener("load", () => this.setMeta(img.naturalWidth ? `${img.naturalWidth} × ${img.naturalHeight}` : ""));
    img.addEventListener("error", () => live() && this.fail(new Error("Image illisible."), () => this.show(this.index)));
    clear(this.body).append(img);
    this.img = img;
    this.applyZoom();
    for (const k of ["out", "in", "fit"]) this.b[k].hidden = false;
  }

  async showMedia(it, live, tag) {
    const progress = it.src ? null : this.loading();
    const src = await this.url(it, progress);
    if (!live()) return;
    const node = el(tag, { class: `viewer-${tag}`, src, controls: true, autoplay: true, playsinline: true, preload: "metadata" });
    node.addEventListener("error", () => live() && this.fail(new Error("Lecture impossible dans ce navigateur."), () => this.show(this.index)));
    clear(this.body).append(tag === "audio"
      ? el("div", { class: "viewer-panel viewer-audio" }, el("div", { class: "viewer-disc" }, icon("music")),
        el("strong", {}, it.name), node)
      : node);
  }

  async showPdf(it, live) {
    const src = await this.url(it, it.src ? null : this.loading());
    if (!live()) return;
    clear(this.body).append(el("iframe", { class: "viewer-pdf", src, title: it.name }));
    this.b.tab.hidden = false;
  }

  async showText(it, live) {
    if (!it.path || !this.opts.api) { this.showFile(it); return; }
    this.loading();
    const r = await this.opts.api.call("files.read", { path: it.path });
    if (!live()) return;
    if (r.kind !== "text") {
      this.showFile(it, r.kind === "too_big" ? "Fichier trop gros pour être affiché ici." : "Fichier binaire : pas d'aperçu.");
      return;
    }
    this.text = r.text;
    const lines = r.text.split("\n");
    if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
    this.setMeta(`${lines.length} ligne${lines.length > 1 ? "s" : ""}`);
    this.markdown = ["md", "markdown"].includes(ext(it.path));
    this.b.copy.hidden = false;
    this.b.wrap.hidden = false;
    this.b.md.hidden = !this.markdown;
    if (this.markdown && !it.line) await this.renderMarkdown(live);
    else this.renderCode(lines, it.line);
  }

  renderCode(lines, line = null) {
    this.rendered = "code";
    this.b.md.title = "Aperçu";
    this.b.md.querySelector(".btn-label").textContent = "Aperçu";
    const code = el("div", { class: "viewer-code" });
    if (lines.length > MAX_LINES) code.append(el("pre", {}, lines.join("\n")));
    else {
      code.append(...lines.map((t, k) => el("div", { class: k + 1 === Number(line) ? "viewer-line hit" : "viewer-line" },
        el("span", { class: "viewer-no" }, String(k + 1)), el("span", { class: "viewer-src" }, t || " "))));
    }
    clear(this.body).append(el("div", { class: "viewer-sheet" }, code));
    const hit = code.querySelector(".hit");
    if (hit) requestAnimationFrame(() => hit.scrollIntoView({ block: "center" }));
  }

  async renderMarkdown(live) {
    const r = await this.opts.api.call("chat.render", { markdown: this.text });
    if (!live()) return;
    this.rendered = "md";
    this.b.md.title = "Source";
    this.b.md.querySelector(".btn-label").textContent = "Source";
    const doc = el("div", { class: "viewer-markdown markdown" });
    setHtml(doc, r.html || "");
    clear(this.body).append(el("div", { class: "viewer-sheet" }, doc));
  }

  toggleMarkdown() {
    if (!this.text) return;
    const seq = this.seq;
    if (this.rendered === "md") this.renderCode(this.text.replace(/\n$/, "").split("\n"), this.item.line);
    else this.renderMarkdown(() => seq === this.seq).catch((e) => toast(e.message, { kind: "error" }));
  }

  showFile(it, note = "") {
    const family = kindOf(it.name);
    clear(this.body).append(el("div", { class: "viewer-panel viewer-file" },
      el("div", { class: `viewer-file-icon k-${family}` }, icon(family === "file" ? "file" : family, "big")),
      el("strong", { class: "viewer-file-name" }, it.name),
      el("p", { class: "subtle" }, [ext(it.name).toUpperCase() || "Fichier", it.size ? size(it.size) : ""].filter(Boolean).join(" · ")),
      el("p", {}, note || "Pas d'aperçu pour ce type de fichier."),
      el("div", { class: "viewer-row" },
        el("button", { type: "button", class: "primary", onclick: () => this.save() }, icon("download"), label("Télécharger")),
        this.opts.onOpenFile && it.path
          ? el("button", { type: "button", onclick: () => this.openInFiles() }, icon("open"), label("Ouvrir dans Fichiers")) : null)));
    this.b.save.hidden = false;
  }

  // ---- actions --------------------------------------------------------------------------------
  step(delta) { if (this.items.length > 1) this.show(this.index + delta); }

  close() { if (this.dlg.open) this.dlg.close(); }

  cleanup() {
    this.seq++;
    for (const v of this.dlg.querySelectorAll("video, audio")) v.pause?.();
    for (const job of this.cache.values()) job.then(({ url }) => URL.revokeObjectURL(url), () => {});
    this.cache.clear();
    this.dlg.remove();
    this.opts.onClose?.();
  }

  async save() {
    const it = this.item;
    if (it.path && this.opts.api) {
      if (this.cache.has(it.path)) saveBlob((await this.cache.get(it.path)).blob, it.name);
      else download(this.opts.api, it.path);
      return;
    }
    if (/^https:/i.test(it.src)) { window.open(it.src, "_blank", "noopener"); return; }
    const a = el("a", { href: it.src, download: it.name, hidden: true });
    document.body.append(a);
    a.click();
    a.remove();
  }

  async newTab() {
    const url = await this.url(this.item).catch(() => "");
    if (url) window.open(url, "_blank", "noopener");
  }

  openInFiles() {
    const it = this.item;
    this.close();
    this.opts.onOpenFile?.(it);
  }

  async copy() {
    try { await navigator.clipboard.writeText(this.text || ""); toast("Texte copié."); }
    catch { toast("Copie impossible.", { kind: "error" }); }
  }

  key(e) {
    if (e.target?.closest?.("video, audio, iframe, input, textarea")) return;
    const k = e.key;
    if (k === "ArrowLeft") this.step(-1);
    else if (k === "ArrowRight") this.step(1);
    else if (this.item.kind === "image" && (k === "+" || k === "=")) this.scale(1.5);
    else if (this.item.kind === "image" && k === "-") this.scale(1 / 1.5);
    else if (this.item.kind === "image" && k === "0") this.fit();
    else return;
    e.preventDefault();
  }

  // ---- zoom et gestes -------------------------------------------------------------------------
  scale(f) {
    this.zoom.s = Math.min(8, Math.max(1, this.zoom.s * f));
    if (this.zoom.s === 1) { this.zoom.x = 0; this.zoom.y = 0; }
    this.applyZoom();
  }

  fit() { this.zoom = { s: 1, x: 0, y: 0 }; this.applyZoom(); }

  applyZoom(dx = 0, dy = 0) {
    if (!this.img) return;
    const { s, x, y } = this.zoom;
    this.img.style.transform = `translate(${x + dx}px, ${y + dy}px) scale(${s})`;
    this.img.classList.toggle("zoomed", s > 1);
    this.b.out.disabled = s <= 1;
    this.b.fit.disabled = s <= 1;
    this.b.in.disabled = s >= 8;
  }

  // Doigt ou souris sur l'image : pincer pour zoomer, double toucher, déplacer une fois zoomé ;
  // sans zoom, glisser à gauche ou à droite change d'élément, vers le bas ferme.
  gestures() {
    const pts = new Map();
    let start = null, pinch = null, lastTap = 0;
    const onImage = (e) => this.item?.kind === "image" && this.img && e.target === this.img;
    const dist = () => { const [a, b] = [...pts.values()]; return Math.hypot(a.x - b.x, a.y - b.y) || 1; };
    this.body.addEventListener("pointerdown", (e) => {
      if (!onImage(e)) return;
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      e.target.setPointerCapture?.(e.pointerId);
      if (pts.size === 2) pinch = { d: dist(), s: this.zoom.s };
      else start = { x: e.clientX, y: e.clientY, zx: this.zoom.x, zy: this.zoom.y, t: Date.now() };
    });
    this.body.addEventListener("pointermove", (e) => {
      if (!pts.has(e.pointerId) || !start) return;
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && pts.size === 2) {
        this.zoom.s = Math.min(8, Math.max(1, pinch.s * (dist() / pinch.d)));
        if (this.zoom.s === 1) { this.zoom.x = 0; this.zoom.y = 0; }
        this.applyZoom();
        return;
      }
      const dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (this.zoom.s > 1) { this.zoom.x = start.zx + dx; this.zoom.y = start.zy + dy; this.applyZoom(); }
      else this.applyZoom(this.items.length > 1 || Math.abs(dx) < Math.abs(dy) ? dx : 0, Math.max(0, dy));
    });
    const end = (e) => {
      if (!pts.delete(e.pointerId) || !start) return;
      if (pinch) { if (!pts.size) { pinch = null; start = null; } return; }
      const dx = e.clientX - start.x, dy = e.clientY - start.y;
      const moved = Math.hypot(dx, dy);
      if (this.zoom.s === 1 && e.type === "pointerup") {
        if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) && this.items.length > 1) { start = null; this.step(dx < 0 ? 1 : -1); return; }
        if (dy > 90 && dy > Math.abs(dx)) { start = null; this.close(); return; }
      }
      if (moved < 10 && e.type === "pointerup") {
        const now = Date.now();
        if (now - lastTap < 300) { lastTap = 0; if (this.zoom.s > 1) this.fit(); else this.scale(2.5); start = null; return; }
        lastTap = now;
      }
      start = null;
      this.applyZoom();
    };
    this.body.addEventListener("pointerup", end);
    this.body.addEventListener("pointercancel", end);
    this.body.addEventListener("wheel", (e) => {
      if (!onImage(e)) return;
      e.preventDefault();
      this.scale(e.deltaY < 0 ? 1.2 : 1 / 1.2);
    }, { passive: false });
  }
}
