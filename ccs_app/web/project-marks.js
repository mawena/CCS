// Projets et sessions épinglés ou importants, couleur et étiquette d'un projet (page Sessions).
// Gardés par CCS (« projects.mark », « conversations.mark »), donc les mêmes sur tous les appareils.
// « projects.list » rend les marques des projets dans `marks`, celles d'une session sur sa ligne.

import { choiceSheet, el, promptSheet, toast } from "./dom.js";
import { svgIcon } from "./icons.js";

export const COLORS = { rouge: "#e5484d", orange: "#f76b15", jaune: "#e2a336", vert: "#30a46c", bleu: "#3e63dd", violet: "#8e4ec6", gris: "#8b8d98" };
export const LABEL_MAX = 24;

// Épinglés d'abord (dans l'ordre où ils l'ont été), puis le reste dans l'ordre reçu.
export function sortPinned(projects, marks = {}) {
  const pin = (p) => marks[p.cwd]?.pinned || 0;
  const pinned = projects.filter(pin).sort((a, b) => pin(a) - pin(b));
  return pinned.concat(projects.filter((p) => !pin(p)));
}

// Petits signes devant le nom : punaise (icône pin), pastille de couleur, étiquette.
export function markSigns(mark) {
  if (!mark) return [];
  const out = [];
  if (mark.pinned) out.push(el("span", { class: "project-pin", title: "Épinglé", "aria-label": "Épinglé" },
    svgIcon("pin", { size: 14 })));
  if (mark.important) out.push(el("span", { class: "mark-star", title: "Important", "aria-label": "Important" }, svgIcon("star", { size: 14 })));
  if (COLORS[mark.color]) out.push(el("span", { class: `project-dot dot-${mark.color}`, title: mark.color, "aria-label": `Couleur ${mark.color}` }));
  if (mark.label) out.push(el("span", { class: "project-label" }, mark.label));
  return out;
}

async function send(api, cwd, change, onDone) {
  try {
    await api.call("projects.mark", { cwd, ...change });
    onDone?.();
  } catch (e) {
    toast(e.message || "Modification impossible.", { kind: "error" });
  }
}

// Entrées du menu d'un projet.
export function markItems(api, p, mark = {}, onDone) {
  return [
    { label: mark.pinned ? "Désépingler" : "Épingler en haut", run: () => send(api, p.cwd, { pinned: !mark.pinned }, onDone) },
    { label: mark.important ? "Ne plus marquer important" : "Marquer important", run: () => send(api, p.cwd, { important: !mark.important }, onDone) },
    { label: "Couleur…", run: () => askColor(api, p, mark, onDone) },
    { label: "Étiquette…", run: () => askLabel(api, p, mark, onDone) },
  ];
}

// ---- sessions ---------------------------------------------------------------------------------

// Change la marque d'une session ({ pinned } ou { important }), puis prévient les écrans ouverts
// (« ccs:conv-marked » : liste, onglets, écran Projet).
export async function markSession(api, sessionId, change) {
  let mark;
  try { mark = (await api.call("conversations.mark", { session_id: sessionId, ...change })).mark; } catch (e) {
    toast(e.message || "Modification impossible.", { kind: "error" });
    return;
  }
  document.dispatchEvent(new CustomEvent("ccs:conv-marked", { detail: { session_id: sessionId, mark } }));
}

// Entrées du menu d'une session ; s : { pinned, important }, sessionId absent : pas encore de conversation.
export function sessionMarkItems(api, sessionId, s = {}) {
  return [
    { label: s.pinned ? "Désépingler" : "Épingler en haut", disabled: !sessionId, run: () => markSession(api, sessionId, { pinned: !s.pinned }) },
    { label: s.important ? "Ne plus marquer importante" : "Marquer importante", disabled: !sessionId,
      run: () => markSession(api, sessionId, { important: !s.important }) },
  ];
}

export async function askColor(api, p, mark = {}, onDone) {
  const choices = Object.keys(COLORS).map((c) => ({ value: c, label: c, primary: c === mark.color }));
  if (mark.color) choices.push({ value: "", label: "Aucune" });
  const v = await choiceSheet({ title: `Couleur de ${p.name}`, choices });
  if (v !== null && v !== undefined && v !== mark.color) await send(api, p.cwd, { color: v }, onDone);
}

export async function askLabel(api, p, mark = {}, onDone) {
  const v = await promptSheet({ title: `Étiquette de ${p.name}`, value: mark.label || "", label: "Étiquette (vide : aucune)",
    confirm: "Enregistrer", maxlength: LABEL_MAX });
  if (v !== null && v !== undefined && v.trim() !== (mark.label || "")) await send(api, p.cwd, { label: v.trim() }, onDone);
}
