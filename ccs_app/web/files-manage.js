// Gestion des fichiers d'un projet : télécharger, envoyer, créer, renommer, supprimer, copier,
// couper et coller.
// Les transferts passent par le pont, morceau par morceau (une ligne RPC est bornée).
import { confirmSheet, el, toast } from "./dom.js";
import { svgIcon } from "./icons.js";

export const CHUNK = 1024 * 1024;                 // octets par morceau, comme côté pont
export const MAX_TRANSFER = 200 * 1024 * 1024;

export function toBase64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

export function fromBase64(text) {
  const s = atob(text);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export function size(n) {
  if (n < 1024) return `${n} o`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} Ko`;
  return `${(n / 1024 / 1024).toFixed(1).replace(".", ",")} Mo`;
}

// Icônes : jeu commun d'icons.js (Lucide), partagé par le volet Fichiers, le gestionnaire de
// fichiers et leurs feuilles d'actions. Les anciens noms (dir, new-file, cut…) y sont des alias.
// Icône de chaque action des feuilles d'actions (clés de FileManager.menu et du gestionnaire).
const ACTION_ICONS = { file: "new-file", dir: "new-dir", upload: "upload", paste: "paste", open: "open",
  project: "new-dir", download: "download", copy: "copy", move: "cut", rename: "edit", delete: "trash" };

export function icon(name, cls = "") {
  return svgIcon(name, { size: 20, cls, fallback: "file" });
}

// Libellé d'un bouton à icône : le texte reste dans le bouton (lecteurs d'écran, tests) ; au
// téléphone, la feuille de style peut le replier.
export const label = (text) => el("span", { class: "btn-label" }, text);

const KINDS = {
  image: "png jpg jpeg gif webp svg bmp ico avif heic tif tiff",
  code: "js mjs cjs ts tsx jsx py rb go rs c h cc cpp hpp java kt swift php sh bash zsh fish lua pl r sql css scss less html htm vue svelte dart cs",
  config: "json yaml yml toml ini cfg conf env xml lock service desktop gitignore editorconfig",
  text: "txt md markdown rst log csv tsv tex org adoc",
  archive: "zip tar gz tgz bz2 xz zst 7z rar deb rpm jar war iso",
  media: "mp3 wav ogg flac m4a opus mp4 mkv webm avi mov",
  doc: "pdf odt ods odp doc docx xls xlsx ppt pptx epub",
};
const BY_EXT = new Map(Object.entries(KINDS).flatMap(([kind, exts]) => exts.split(" ").map((e) => [e, kind])));
const BY_NAME = { makefile: "code", dockerfile: "code", license: "text", readme: "text", changelog: "text" };

// Famille d'un fichier d'après son nom : son icône et sa couleur.
export function kindOf(name, dir = false) {
  if (dir) return "dir";
  const low = name.toLowerCase();
  const dot = low.lastIndexOf(".");
  return BY_EXT.get(dot >= 0 ? low.slice(dot + 1) : "") || BY_NAME[low] || (dot === 0 ? "config" : "file");
}

// Tout le fichier, morceau par morceau ; `progress(reçu, total)` après chaque morceau.
// `archive` : jeton d'une archive préparée par `files.archive` (au lieu d'un chemin) ; `method` :
// autre route au même format (« files.office » : le document converti en PDF).
export async function fetchFile(api, path, progress = null, { archive = null, method = "files.download" } = {}) {
  const parts = [];
  let got = 0;
  for (;;) {
    const r = await api.call(method, archive ? { archive, offset: got } : { path, offset: got });
    const bytes = fromBase64(r.data);
    parts.push(bytes);
    got += bytes.length;
    progress?.(got, r.size);
    if (r.done || !bytes.length) return new Blob(parts);
  }
}

// Attentes avant chaque nouvel essai d'un morceau dont l'envoi a échoué en route.
const RETRY_WAITS = [500, 1000, 2000];

// Un morceau, renvoyé jusqu'à 3 fois si la connexion a lâché (code « hors_ligne ») ; les refus du
// pont (trop gros, chemin interdit, existe déjà…) sont définitifs. Ni après la fermeture de l'Api
// ni après un changement de machine : le morceau n'irait plus au bon endroit.
async function sendChunk(api, params) {
  const machine = api.machine;
  for (let attempt = 0; ; attempt++) {
    try {
      return await api.call("files.upload", params);
    } catch (e) {
      // l'essai précédent a pu arriver avant la coupure : le pont refuse alors le doublon (le
      // morceau suivant revérifie la taille reçue, une vraie erreur ne passe donc pas inaperçue)
      if (attempt > 0 && (e?.code === "conflit" || (params.last && e?.code === "existe"))) return null;
      if (e?.code !== "hors_ligne" || attempt >= RETRY_WAITS.length || api.stopped || api.machine !== machine) throw e;
      await new Promise((r) => setTimeout(r, RETRY_WAITS[attempt]));
    }
  }
}

// `file` : un File (ou Blob) du navigateur. Le dernier morceau porte `last` : le pont donne alors
// au fichier son vrai nom. `progress(envoyé, total)` après chaque morceau.
export async function sendFile(api, dir, name, file, { replace = false, progress = null } = {}) {
  if (file.size > MAX_TRANSFER) throw new Error("Fichier trop gros pour être envoyé (200 Mo au plus).");
  let offset = 0;
  do {
    const bytes = new Uint8Array(await file.slice(offset, offset + CHUNK).arrayBuffer());
    const last = offset + bytes.length >= file.size;
    await sendChunk(api, { dir, name, offset, data: toBase64(bytes), last, replace });
    offset += bytes.length;
    progress?.(offset, file.size);
  } while (offset < file.size);
}

// Remet le fichier au navigateur, qui l'enregistre dans ses téléchargements.
export function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = el("a", { href: url, download: name, hidden: true });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export async function download(api, path) {
  const name = path.split("/").pop();
  const note = toast(`Téléchargement de « ${name} »…`, { timeout: 600000 });
  try {
    saveBlob(await fetchFile(api, path), name);
    toast(`« ${name} » téléchargé.`);
  } catch (e) {
    toast(e.message, { kind: "error" });
  } finally {
    note();
  }
}

// Un dossier entier : le pont en fait une archive .zip, téléchargée comme un fichier.
export async function downloadFolder(api, path) {
  const name = path.split("/").pop() || "dossier";
  const note = toast(`Archive de « ${name} » en préparation…`, { timeout: 600000 });
  try {
    const a = await api.call("files.archive", { path });
    saveBlob(await fetchFile(api, null, null, { archive: a.archive }), a.name);
    toast(`« ${a.name} » téléchargé.`);
  } catch (e) {
    toast(e.message, { kind: "error" });
  } finally {
    note();
  }
}

// Demande un nom ; renvoie le texte saisi, ou null si l'utilisateur annule.
export function nameSheet({ title, value = "", confirm = "Valider" }) {
  return new Promise((resolve) => {
    const dlg = el("dialog", { class: "sheet", "aria-label": title });
    const input = el("input", { type: "text", value, "aria-label": "Nom", autocapitalize: "off", autocomplete: "off", spellcheck: "false" });
    const done = (v) => { if (dlg.open) dlg.close(); dlg.remove(); resolve(v); };
    const form = el("form", { onsubmit: (e) => { e.preventDefault(); const v = input.value.trim(); if (v) done(v); } },
      el("h2", {}, title), input,
      el("div", { class: "sheet-actions" },
        el("button", { type: "button", onclick: () => done(null) }, "Annuler"),
        el("button", { type: "submit", class: "primary" }, confirm)));
    dlg.append(form);
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); done(null); });
    document.body.append(dlg);
    dlg.showModal();
    input.focus();
    const dot = value.lastIndexOf(".");
    input.setSelectionRange?.(0, dot > 0 ? dot : value.length);
  });
}

// Feuille d'actions d'une entrée ; renvoie l'action choisie (sa clé) ou null.
export function actionSheet(title, actions) {
  return new Promise((resolve) => {
    const dlg = el("dialog", { class: "sheet", "aria-label": title });
    const done = (v) => { if (dlg.open) dlg.close(); dlg.remove(); resolve(v); };
    dlg.append(el("h2", { class: "sheet-name" }, title),
      el("div", { class: "sheet-list" }, ...actions.map(([key, label, danger]) =>
        el("button", { type: "button", class: `menu-item${danger ? " danger-text" : ""}`, onclick: () => done(key) },
          ACTION_ICONS[key] ? icon(ACTION_ICONS[key]) : null, label))),
      el("div", { class: "sheet-actions" }, el("button", { type: "button", onclick: () => done(null) }, "Fermer")));
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); done(null); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

// Choix de fichiers sur l'appareil ; renvoie la liste (vide si rien n'est choisi).
export function pickFiles() {
  return new Promise((resolve) => {
    const input = el("input", { type: "file", multiple: true, hidden: true });
    input.addEventListener("change", () => { const files = [...input.files]; input.remove(); resolve(files); });
    input.addEventListener("cancel", () => { input.remove(); resolve([]); });
    document.body.append(input);
    input.click();
  });
}

// Ce qui attend d'être collé : { path, name, mode: "copy" | "move" }. Commun à tous les volets : on
// copie dans un dossier, on colle dans un autre.
let clip = null;
export const clipboard = () => clip;

// Actions de gestion, pour le volet Fichiers. `root` : dossier du projet ; chaque méthode renvoie
// true si quelque chose a changé (le volet recharge alors le dossier touché). `extra` : actions en
// plus sur un dossier, { actions(entry) → [[clé, libellé]], run(clé, entry) → { changed, … } }.
export class FileManager {
  constructor(api, root, extra = null) { this.api = api; this.root = root; this.extra = extra; }

  abs(rel) { return rel ? `${this.root}/${rel}` : this.root; }

  async guard(work) {
    try { return await work(); } catch (e) { toast(e.message, { kind: "error" }); return false; }
  }

  async create(rel, kind) {
    const name = await nameSheet({ title: kind === "dir" ? "Nouveau dossier" : "Nouveau fichier", confirm: "Créer" });
    if (!name) return false;
    return this.guard(async () => {
      await this.api.call(kind === "dir" ? "files.mkdir" : "files.create", { dir: this.abs(rel), name });
      return true;
    });
  }

  async upload(rel) {
    const files = await pickFiles();
    let changed = false;
    for (const file of files) {
      const note = toast(`Envoi de « ${file.name} »…`, { timeout: 600000 });
      const send = (replace) => sendFile(this.api, this.abs(rel), file.name, file, { replace });
      try {
        try { await send(false); } catch (e) {
          if (e.code !== "existe") throw e;
          if (!await confirmSheet({ title: `Remplacer « ${file.name} » ?`, body: "Un fichier de ce nom existe déjà dans ce dossier.",
            confirm: "Remplacer", danger: true })) continue;
          await send(true);
        }
        changed = true;
        toast(`« ${file.name} » envoyé (${size(file.size)}).`);
      } catch (e) {
        toast(e.message, { kind: "error" });
      } finally {
        note();
      }
    }
    return changed;
  }

  async rename(entry) {
    const name = await nameSheet({ title: `Renommer « ${entry.name} »`, value: entry.name, confirm: "Renommer" });
    if (!name || name === entry.name) return false;
    return this.guard(async () => {
      await this.api.call("files.rename", { path: this.abs(entry.path), name, root: this.root });
      return true;
    });
  }

  async remove(entry) {
    return this.guard(async () => {
      const info = await this.api.call("files.info", { path: this.abs(entry.path) });
      const body = info.dir
        ? (info.count ? `Ce dossier et les ${info.count} éléments qu'il contient seront supprimés pour de bon.` : "Ce dossier vide sera supprimé.")
        : `Ce fichier (${size(info.size)}) sera supprimé pour de bon.`;
      if (!await confirmSheet({ title: `Supprimer « ${entry.name} » ?`, body, confirm: "Supprimer", danger: true })) return false;
      await this.api.call("files.delete", { path: this.abs(entry.path), root: this.root });
      toast(`« ${entry.name} » supprimé.`);
      return true;
    });
  }

  hold(entry, mode) {
    clip = { path: this.abs(entry.path), name: entry.name, mode };
    toast(`« ${entry.name} » ${mode === "move" ? "coupé" : "copié"} : ouvre le menu « ⋯ » d'un dossier, puis « Coller ici ».`);
  }

  // Colle dans le dossier `rel` ce qui a été copié ou coupé.
  async paste(rel) {
    const held = clip;
    if (!held) return false;
    return this.guard(async () => {
      await this.api.call("files.paste", { path: held.path, dir: this.abs(rel), mode: held.mode, root: this.root });
      if (held.mode === "move") clip = null;
      toast(`« ${held.name} » ${held.mode === "move" ? "déplacé" : "copié"}.`);
      return true;
    });
  }

  // Menu d'une entrée de l'arbre. Renvoie { changed, inside } : `inside` dit que c'est le contenu
  // du dossier (et non son parent) qui a changé.
  async menu(entry) {
    const own = [["copy", "Copier"], ["move", "Couper"], ["rename", "Renommer"], ["delete", "Supprimer", true]];
    const extra = entry.dir && this.extra ? this.extra.actions(entry) : [];
    const actions = entry.dir
      ? [["file", "Nouveau fichier ici"], ["dir", "Nouveau dossier ici"], ["upload", "Envoyer un fichier ici"],
        ...(clip ? [["paste", `Coller « ${clip.name} » ici`]] : []), ...extra, ["zip", "Télécharger (.zip)"], ...own]
      : [["download", "Télécharger"], ...own];
    const pick = await actionSheet(entry.name, actions);
    if (extra.some(([key]) => key === pick)) return this.extra.run(pick, entry);
    if (pick === "copy" || pick === "move") { this.hold(entry, pick); return { changed: false, clip: true }; }
    if (pick === "paste") { const moved = clip?.mode === "move"; const changed = await this.paste(entry.path); return { changed, inside: true, all: changed && moved }; }
    if (pick === "zip") { await downloadFolder(this.api, this.abs(entry.path)); return { changed: false }; }
    if (pick === "download") { await download(this.api, this.abs(entry.path)); return { changed: false }; }
    if (pick === "file" || pick === "dir") return { changed: await this.create(entry.path, pick), inside: true };
    if (pick === "upload") return { changed: await this.upload(entry.path), inside: true };
    if (pick === "rename") return { changed: await this.rename(entry) };
    if (pick === "delete") return { changed: await this.remove(entry) };
    return { changed: false };
  }
}
