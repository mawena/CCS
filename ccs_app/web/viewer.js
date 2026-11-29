// Visionneuse (phase 59) : une fenêtre plein écran commune pour lire une image, une vidéo, un son,
// un PDF, un texte ou un code, et proposer le téléchargement des autres fichiers. Plusieurs
// éléments forment une galerie (flèches, clavier, glisser du doigt). Images : zoom à la molette,
// aux boutons, au pincement ou au double toucher, déplacement une fois zoomé ; glisser vers le bas
// ferme. Construit par el() seulement ; le Markdown passe par le rendu nettoyé du pont.
// Aussi : diff avant/après en couleurs (kind « diff »), recherche dans les textes (Ctrl+F),
// documents bureautiques convertis en PDF par le pont (`files.office`, LibreOffice).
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
const KIND_LABEL = { image: "Image", video: "Vidéo", audio: "Son", pdf: "PDF", text: "Texte", file: "Fichier",
  office: "Document", diff: "Modifications" };
// Documents convertis en PDF par le pont (même liste que bridge_office.EXTENSIONS).
const OFFICE = new Set(["doc", "docx", "docm", "dot", "dotx", "odt", "ott", "rtf", "xls", "xlsx", "xlsm", "ods", "ots",
  "ppt", "pptx", "pps", "ppsx", "odp", "otp", "odg"]);
const OFFICE_FALLBACK = new Set(["indisponible", "delai", "echec", "trop_gros", "invalide"]);
const MAX_MARKS = 2000;                        // résultats surlignés au plus

const ext = (name) => {
  const m = /\.([a-z0-9]+)$/i.exec(String(name || "").split(/[?#]/)[0]);
  return m ? m[1].toLowerCase() : "";
};
const baseName = (p) => decodeURIComponent(String(p || "").split(/[?#]/)[0].split("/").filter(Boolean).pop() || "fichier");

// Type MIME d'après le nom ("" si inconnu).
export const mimeOf = (name) => MIME[ext(name)] || "";

// Ce que la visionneuse sait montrer d'après le nom : image, video, audio, pdf, office, text ou file.
export function viewKind(name) {
  if (OFFICE.has(ext(name))) return "office";
  const mime = MIME[ext(name)] || "";
  if (mime === "application/pdf") return "pdf";
  if (mime) return mime.split("/")[0];
  return ["code", "config", "text"].includes(kindOf(baseName(name))) ? "text" : "file";
}

const ICON_OF = { image: "image", video: "media", audio: "media", pdf: "doc", text: "text", office: "doc", diff: "edit" };
const SEARCHABLE = new Set(["text", "diff"]);

// Numéros avant/après des lignes d'un diff (`a`, `b`), repris des en-têtes « @@ -x,y +z,w @@ »
// quand ils manquent.
function numberDiff(lines) {
  let a = 1, b = 1;
  return lines.map((l) => {
    if (l.t === "@") {
      const m = /-(\d+)(?:,\d+)? \+(\d+)/.exec(l.s || "");
      if (m) { a = Number(m[1]); b = Number(m[2]); }
      return { ...l, a: null, b: null };
    }
    const r = { ...l, a: null, b: null };
    if (l.t !== "+") { r.a = l.a ?? a; a = r.a + 1; }
    if (l.t !== "-") { r.b = l.b ?? b; b = r.b + 1; }
    return r;
  });
}

// items : [{ name, kind?, src? (https, blob: ou data:), path? (absolu, lu par le pont), line? }]
// ou, pour un diff : { kind: "diff", name, path?, lines: [{ t: "+"|"-"|" "|"@", s, a?, b? }] }
// opts : { api, onOpenFile(item) — « Ouvrir dans Fichiers », onClose() }
export function openViewer(items, index = 0, opts = {}) {
  const list = (items || []).filter((it) => it && (it.src || it.path || Array.isArray(it.lines))).map((it) => {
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
      find: btn("search", "Chercher", () => this.openFind()),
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
    this.findInput = el("input", { type: "search", class: "viewer-find-input", placeholder: "Chercher dans le texte",
      "aria-label": "Chercher dans le texte", oninput: () => this.search() });
    this.findCount = el("span", { class: "viewer-find-count", "aria-live": "polite" });
    const fbtn = (name, text, onclick, cls) => el("button", { type: "button", class: `viewer-btn ${cls}`, title: text,
      "aria-label": text, onclick }, icon(name));
    this.findBar = el("div", { class: "viewer-find", hidden: true }, icon("search"), this.findInput, this.findCount,
      fbtn("back", "Précédent", () => this.findStep(-1), "find-prev"),
      fbtn("chevron", "Suivant", () => this.findStep(1), "find-next"),
      fbtn("close", "Fermer la recherche", () => this.closeFind(), "find-close"));
    this.marks = [];
    this.markAt = -1;
    this.dlg = el("dialog", { class: "viewer", "aria-label": "Visionneuse" },
      el("header", { class: "viewer-bar" },
        el("div", { class: "viewer-title" }, this.icon, el("div", { class: "viewer-names" }, this.name, this.meta)),
        el("div", { class: "viewer-actions" }, ...Object.values(this.b), close)),
      this.findBar, this.stage, this.dots);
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
    this.img = null;
    this.marks = [];
    this.markAt = -1;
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
    if (!SEARCHABLE.has(it.kind)) this.closeFind();
    else this.findCount.textContent = "";
    const live = () => seq === this.seq && this.dlg.open;
    const run = { image: () => this.showImage(it, live), video: () => this.showMedia(it, live, "video"),
      audio: () => this.showMedia(it, live, "audio"), pdf: () => this.showPdf(it, live),
      text: () => this.showText(it, live), office: () => this.showOffice(it, live),
      diff: async () => this.showDiff(it) }[it.kind];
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

  // `office` : le document converti en PDF par le pont (gardé à part du fichier d'origine).
  blob(it, progress = null, office = false) {
    const key = office ? `office:${it.path}` : it.path;
    if (!this.cache.has(key)) {
      const job = (async () => {
        if (!this.opts.api) throw new Error("Fichier indisponible.");
        const raw = await fetchFile(this.opts.api, it.path, progress, office ? { method: "files.office" } : {});
        const type = office ? "application/pdf" : MIME[ext(it.path)] || "application/octet-stream";
        const blob = new Blob([raw], { type });
        return { blob, url: URL.createObjectURL(blob) };
      })();
      this.cache.set(key, job);
      job.catch(() => this.cache.delete(key));
    }
    return this.cache.get(key);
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

  // Document bureautique : PDF produit par LibreOffice sur la machine du pont, lu par le lecteur
  // PDF du navigateur. Sans LibreOffice (ou conversion trop longue, ratée) : « Télécharger ».
  async showOffice(it, live) {
    if (!it.path || !this.opts.api) { this.showFile(it, "Aperçu indisponible pour ce document."); return; }
    let url;
    try {
      url = (await this.blob(it, this.loading("Conversion en PDF…"), true)).url;
    } catch (e) {
      if (!live()) return;
      if (OFFICE_FALLBACK.has(e?.code) || e?.tooBig) { this.showFile(it, e.message || "Aperçu indisponible."); return; }
      throw e;
    }
    if (!live()) return;
    clear(this.body).append(el("iframe", { class: "viewer-pdf", src: url, title: it.name }));
    this.b.tab.hidden = false;
  }

  // Diff avant/après : lignes ajoutées en vert, retirées en rouge, numéros avant et après.
  showDiff(it) {
    const lines = numberDiff(it.lines || []);
    const add = lines.filter((l) => l.t === "+").length, del = lines.filter((l) => l.t === "-").length;
    this.setMeta(`+${add} −${del}`);
    this.text = lines.map((l) => (l.t === "@" ? l.s : `${l.t}${l.s ?? ""}`)).join("\n");
    this.b.save.hidden = !it.path;
    this.b.wrap.hidden = false;
    this.b.copy.hidden = false;
    this.b.find.hidden = false;
    const cls = { "+": "add", "-": "del", " ": "ctx" };
    const no = (n) => el("span", { class: "viewer-no" }, n ? String(n) : "");
    const code = el("div", { class: "viewer-code viewer-diff" }, ...(lines.length ? lines.map((l) => l.t === "@"
      ? el("div", { class: "viewer-line hunk" }, el("span", { class: "viewer-src" }, l.s || "@@"))
      : el("div", { class: `viewer-line ${cls[l.t] || "ctx"}` }, no(l.a), no(l.b),
        el("span", { class: "viewer-sign" }, l.t === "+" || l.t === "-" ? l.t : " "), el("span", { class: "viewer-src" }, l.s || " ")))
      : [el("p", { class: "subtle" }, "Aucune modification.")]));
    clear(this.body).append(el("div", { class: "viewer-sheet" }, code));
    this.refind();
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
    this.b.find.hidden = false;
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
    if (hit) requestAnimationFrame(() => hit.scrollIntoView?.({ block: "center" }));
    this.refind();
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
    this.refind();
  }

  // ---- recherche dans le texte ----------------------------------------------------------------
  openFind() {
    if (!SEARCHABLE.has(this.item.kind)) return;
    this.findBar.hidden = false;
    this.findInput.focus();
    this.findInput.select?.();
    this.search();
  }

  closeFind() {
    if (this.findBar.hidden) return;
    this.findBar.hidden = true;
    this.unmark();
    this.findCount.textContent = "";
  }

  refind() { if (!this.findBar.hidden) this.search(); }

  // Surligne toutes les occurrences (sans tenir compte de la casse) dans les nœuds texte de la
  // feuille, numéros de ligne et signes de diff exclus ; la première devient la courante.
  search() {
    this.unmark();
    const q = this.findInput.value.toLowerCase();
    const sheet = this.body.querySelector(".viewer-sheet");
    if (!q || !sheet) { this.findCount.textContent = ""; return; }
    const texts = [];
    const walk = (n) => {
      for (const c of [...n.childNodes]) {
        if (c.nodeType === 3) texts.push(c);
        else if (c.nodeType === 1 && !c.matches(".viewer-no, .viewer-sign")) walk(c);
      }
    };
    walk(sheet);
    for (const t of texts) {
      if (this.marks.length >= MAX_MARKS) break;
      const s = t.data, low = s.toLowerCase();
      let from = 0, k = low.indexOf(q);
      if (k < 0) continue;
      const parts = [];
      while (k >= 0 && this.marks.length < MAX_MARKS) {
        if (k > from) parts.push(document.createTextNode(s.slice(from, k)));
        const m = el("mark", { class: "viewer-mark" }, s.slice(k, k + q.length));
        this.marks.push(m);
        parts.push(m);
        from = k + q.length;
        k = low.indexOf(q, from);
      }
      if (from < s.length) parts.push(document.createTextNode(s.slice(from)));
      t.replaceWith(...parts);
    }
    this.markAt = -1;
    if (this.marks.length) this.findStep(1);
    else this.findCount.textContent = "0 / 0";
  }

  findStep(delta) {
    if (!this.marks.length) return;
    this.marks[this.markAt]?.classList.remove("on");
    this.markAt = (this.markAt + delta + this.marks.length) % this.marks.length;
    const m = this.marks[this.markAt];
    m.classList.add("on");
    m.scrollIntoView?.({ block: "center" });
    const more = this.marks.length >= MAX_MARKS ? "+" : "";
    this.findCount.textContent = `${this.markAt + 1} / ${this.marks.length}${more}`;
  }

  // Remet le texte d'origine : chaque marque redevient un nœud texte, fusionné avec ses voisins.
  unmark() {
    const parents = new Set();
    for (const m of this.marks) {
      if (!m.parentNode) continue;
      parents.add(m.parentNode);
      m.replaceWith(document.createTextNode(m.textContent));
    }
    for (const parent of parents) {
      if (parent.normalize) { parent.normalize(); continue; }
      for (let c = parent.firstChild; c; c = c.nextSibling) {
        while (c.nodeType === 3 && c.nextSibling?.nodeType === 3) { c.data += c.nextSibling.data; c.nextSibling.remove(); }
      }
    }
    this.marks = [];
    this.markAt = -1;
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
    const k = e.key;
    // Ctrl+F (Cmd+F) : notre recherche pour les textes et les diffs ; ailleurs (PDF…), celle du navigateur.
    if ((e.ctrlKey || e.metaKey) && !e.altKey && String(k).toLowerCase() === "f" && SEARCHABLE.has(this.item.kind)) {
      e.preventDefault();
      this.openFind();
      return;
    }
    if (e.target === this.findInput) {
      if (k === "Enter") { e.preventDefault(); this.findStep(e.shiftKey ? -1 : 1); }
      else if (k === "Escape") { e.preventDefault(); this.closeFind(); }
      return;
    }
    if (e.target?.closest?.("video, audio, iframe, input, textarea")) return;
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
