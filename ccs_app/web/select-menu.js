// Listes déroulantes aux couleurs de la charte « Graphite », par amélioration progressive.
//
// Chaque <select> simple (ni `multiple`, ni `size` > 1, ni `data-native`) reste dans le DOM comme
// source de vérité : le code de l'appli continue de lire et d'écrire `select.value`, d'écouter
// `change`, d'ajouter des <option>. Il est seulement caché visuellement ; juste après lui, un
// bouton déclencheur (mêmes classes, plus `sm-trigger`) affiche l'option choisie et ouvre une
// liste (role=listbox) en position fixe, au-dessus du déclencheur s'il n'y a pas de place dessous.

import { svgIcon } from "./icons.js";

const DONE = "smOn";                 // select.dataset.smOn : déjà pris en charge
const triggers = new WeakMap();      // select → bouton déclencheur
let installed = false;
let uid = 0;

// Menu ouvert (un seul à la fois).
const menu = { select: null, trigger: null, box: null, items: [], active: -1, typed: "", typedAt: 0 };

function eligible(node) {
  return node instanceof HTMLSelectElement && !node.multiple && !(node.size > 1)
    && !node.hasAttribute("data-native");
}

// Texte comparable pour la saisie de lettres : minuscules, sans accents.
function plain(text) {
  return String(text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

function labelOf(select) {
  const own = select.getAttribute("aria-label") || select.title;
  if (own) return own;
  return [...(select.labels || [])].map((l) => l.textContent.trim()).filter(Boolean).join(" ");
}

// ---- déclencheur ----

function sync(select) {
  const trigger = triggers.get(select);
  if (!trigger) return;
  const option = select.options[select.selectedIndex];
  const text = option ? (option.label || option.textContent).trim() : "";
  trigger.className = ["sm-trigger", select.className].filter(Boolean).join(" ");
  trigger.firstChild.textContent = text || " ";
  trigger.disabled = select.disabled;
  trigger.hidden = select.hidden || select.style.display === "none";
  const label = labelOf(select);
  if (label) trigger.setAttribute("aria-label", text ? `${label} : ${text}` : label);
  else trigger.removeAttribute("aria-label");
  if (select.title) trigger.title = select.title; else trigger.removeAttribute("title");
  if (menu.select === select) renderItems();
}

// Plusieurs mutations d'un coup (options remplacées une à une) : une seule mise à jour.
const pending = new Set();
function later(select) {
  if (!pending.size) queueMicrotask(() => { for (const s of pending) sync(s); pending.clear(); });
  pending.add(select);
}

function enhance(select) {
  if (!eligible(select)) return;
  let trigger = triggers.get(select);
  if (select.dataset[DONE] && trigger) {
    if (trigger.previousElementSibling !== select) select.after(trigger);   // select déplacé
    sync(select);
    return;
  }
  trigger = document.createElement("button");
  trigger.type = "button";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  trigger.append(document.createElement("span"));
  trigger.firstChild.className = "sm-value";
  trigger.addEventListener("click", () => (menu.select === select ? close(true) : open(select)));
  trigger.addEventListener("keydown", (e) => onTriggerKey(e, select));
  triggers.set(select, trigger);
  select.dataset[DONE] = "1";
  select.tabIndex = -1;
  select.setAttribute("aria-hidden", "true");
  select.after(trigger);
  // focus programmatique, <label for> : le focus passe au déclencheur
  select.addEventListener("focus", () => {
    if (trigger.disabled !== select.disabled || trigger.hidden) sync(select);   // changement pas encore reporté
    if (!trigger.disabled && !trigger.hidden) trigger.focus();
  });
  select.addEventListener("change", () => sync(select));
  select.addEventListener("input", () => sync(select));
  new MutationObserver(() => later(select)).observe(select, {
    childList: true, subtree: true, characterData: true, attributes: true,
    attributeFilter: ["class", "disabled", "hidden", "style", "title", "aria-label", "selected", "label", "value"],
  });
  sync(select);
}

function release(select) {
  const trigger = triggers.get(select);
  if (menu.select === select) close(false);
  trigger?.remove();
}

function onTriggerKey(e, select) {
  const k = e.key;
  if (k === "Enter" || k === " " || k === "ArrowDown" || k === "ArrowUp" || (e.altKey && k === "ArrowDown")) {
    e.preventDefault();
    open(select);
  }
}

// ---- liste ----

function box() {
  if (menu.box) return menu.box;
  const b = document.createElement("div");
  b.className = "sm-menu";
  b.id = "sm-menu";
  b.setAttribute("role", "listbox");
  b.tabIndex = -1;
  b.hidden = true;
  // Couche supérieure : sinon une fenêtre modale (<dialog>) la recouvre et la rend inerte.
  if (typeof b.showPopover === "function") b.popover = "manual";
  b.addEventListener("keydown", onMenuKey);
  b.addEventListener("mousedown", (e) => e.preventDefault());   // le focus reste sur la liste
  b.addEventListener("click", (e) => {
    const item = e.target.closest(".sm-option");
    if (item && item.getAttribute("aria-disabled") !== "true") choose(Number(item.dataset.index));
  });
  b.addEventListener("pointermove", (e) => {
    const item = e.target.closest(".sm-option");
    if (item && item.getAttribute("aria-disabled") !== "true") setActive(Number(item.dataset.index), false);
  });
  document.body.append(b);
  menu.box = b;
  return b;
}

function checkIcon() {
  return svgIcon("check", { size: 15, cls: "sm-check" });
}

function renderItems() {
  const b = menu.box;
  const select = menu.select;
  while (b.firstChild) b.firstChild.remove();
  menu.items = [];
  const label = labelOf(select);
  if (label) b.setAttribute("aria-label", label); else b.removeAttribute("aria-label");
  const opts = [...select.options];
  let group = null;
  opts.forEach((option, index) => {
    const parent = option.parentElement;
    if (parent instanceof HTMLOptGroupElement && parent !== group) {
      group = parent;
      const head = document.createElement("div");
      head.className = "sm-group";
      head.setAttribute("role", "presentation");
      head.textContent = parent.label;
      b.append(head);
    } else if (!(parent instanceof HTMLOptGroupElement)) group = null;
    if (option.hidden) return;
    const item = document.createElement("div");
    item.className = "sm-option" + (group ? " sm-in-group" : "");
    item.id = `sm-opt-${++uid}`;
    item.setAttribute("role", "option");
    item.dataset.index = String(index);
    const selected = index === select.selectedIndex;
    item.setAttribute("aria-selected", String(selected));
    const disabled = option.disabled || (group && group.disabled);
    if (disabled) item.setAttribute("aria-disabled", "true");
    const text = document.createElement("span");
    text.className = "sm-text";
    text.textContent = (option.label || option.textContent).trim() || " ";
    item.append(text);
    if (selected) item.append(checkIcon());
    b.append(item);
    menu.items.push(item);
  });
  const current = menu.items.findIndex((i) => Number(i.dataset.index) === menu.active);
  setActive(current >= 0 ? menu.active : select.selectedIndex, true);
}

function itemAt(optionIndex) {
  return menu.items.find((i) => Number(i.dataset.index) === optionIndex) || null;
}

function setActive(optionIndex, scroll = true) {
  const prev = itemAt(menu.active);
  prev?.classList.remove("sm-active");
  const item = itemAt(optionIndex) || null;
  menu.active = item ? optionIndex : -1;
  if (!item) { menu.box.removeAttribute("aria-activedescendant"); return; }
  item.classList.add("sm-active");
  menu.box.setAttribute("aria-activedescendant", item.id);
  if (scroll) reveal(item);
}

// Fait défiler la liste (et elle seule : pas la page) jusqu'à l'option.
function reveal(item) {
  const b = menu.box;
  const top = item.offsetTop;
  const bottom = top + item.offsetHeight;
  if (top < b.scrollTop) b.scrollTop = top - 4;
  else if (bottom > b.scrollTop + b.clientHeight) b.scrollTop = bottom - b.clientHeight + 4;
}

function enabledItems() {
  return menu.items.filter((i) => i.getAttribute("aria-disabled") !== "true");
}

function move(step) {
  const list = enabledItems();
  if (!list.length) return;
  let pos = list.findIndex((i) => Number(i.dataset.index) === menu.active);
  if (step === "first") pos = 0;
  else if (step === "last") pos = list.length - 1;
  else if (pos < 0) pos = step > 0 ? 0 : list.length - 1;
  else pos = Math.max(0, Math.min(list.length - 1, pos + step));
  setActive(Number(list[pos].dataset.index));
}

// Saisie de lettres : saute à l'option qui commence par ce qui a été tapé (0,6 s de mémoire).
function typeahead(ch) {
  const now = Date.now();
  menu.typed = now - menu.typedAt > 600 ? ch : menu.typed + ch;
  menu.typedAt = now;
  const list = enabledItems();
  const start = Math.max(0, list.findIndex((i) => Number(i.dataset.index) === menu.active));
  const same = menu.typed.split("").every((c) => c === menu.typed[0]);
  const needle = plain(same ? menu.typed[0] : menu.typed);
  const from = menu.typed.length === 1 || same ? start + 1 : start;
  for (let k = 0; k < list.length; k++) {
    const item = list[(from + k) % list.length];
    if (plain(item.textContent).startsWith(needle)) { setActive(Number(item.dataset.index)); return; }
  }
}

function onMenuKey(e) {
  const k = e.key;
  if (k === "ArrowDown") { e.preventDefault(); move(1); }
  else if (k === "ArrowUp") { e.preventDefault(); if (e.altKey) choose(menu.active); else move(-1); }
  else if (k === "Home") { e.preventDefault(); move("first"); }
  else if (k === "End") { e.preventDefault(); move("last"); }
  else if (k === "PageDown") { e.preventDefault(); move(8); }
  else if (k === "PageUp") { e.preventDefault(); move(-8); }
  else if (k === "Enter") { e.preventDefault(); choose(menu.active); }
  else if (k === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
  else if (k === "Tab") { close(true); }     // le Tab continue depuis le déclencheur
  else if (k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
    if (k === " " && Date.now() - menu.typedAt > 600) { e.preventDefault(); choose(menu.active); return; }
    e.preventDefault();
    typeahead(k);
  }
}

function choose(optionIndex) {
  const select = menu.select;
  if (!select || optionIndex < 0) { close(true); return; }
  const option = select.options[optionIndex];
  if (!option || option.disabled) return;
  const changed = select.selectedIndex !== optionIndex;
  close(true);
  if (!changed) return;
  select.selectedIndex = optionIndex;
  sync(select);
  select.dispatchEvent(new Event("input", { bubbles: true }));
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

function place() {
  const { trigger, box: b } = menu;
  const r = trigger.getBoundingClientRect();
  const vw = document.documentElement.clientWidth || innerWidth;
  const vh = window.visualViewport?.height || innerHeight;
  const gap = 4;
  const margin = 8;
  b.style.minWidth = `${Math.round(r.width)}px`;
  b.style.maxWidth = `${vw - 2 * margin}px`;
  b.style.maxHeight = "none";
  b.style.left = "0px";
  b.style.top = "0px";
  const natural = Math.min(b.scrollHeight, 360);
  const below = vh - r.bottom - gap - margin;
  const above = r.top - gap - margin;
  const down = below >= natural || below >= above;
  const height = Math.max(80, Math.min(natural, down ? below : above));
  b.style.maxHeight = `${height}px`;
  const top = down ? r.bottom + gap : r.top - gap - Math.min(b.offsetHeight, height);
  const width = b.offsetWidth;
  const left = Math.max(margin, Math.min(r.left, vw - margin - width));
  b.style.left = `${Math.round(left)}px`;
  b.style.top = `${Math.round(Math.max(margin, top))}px`;
  b.dataset.side = down ? "below" : "above";
}

function open(select) {
  if (menu.select) close(false);
  const trigger = triggers.get(select);
  if (!trigger || select.disabled) return;
  const b = box();
  menu.select = select;
  menu.trigger = trigger;
  menu.active = select.selectedIndex;
  menu.typed = "";
  // Dans la fenêtre modale qui contient la liste, pour ne pas être inerte.
  const host = trigger.closest("dialog[open]") || document.body;
  if (b.parentNode !== host) host.append(b);
  b.hidden = false;
  if (b.popover) { try { b.showPopover(); } catch { /* déjà ouverte */ } }
  renderItems();
  place();
  setActive(menu.active, true);
  trigger.setAttribute("aria-expanded", "true");
  trigger.setAttribute("aria-controls", b.id);
  b.focus({ preventScroll: true });
  document.addEventListener("pointerdown", onOutside, true);
  window.addEventListener("scroll", onScroll, true);
  window.addEventListener("resize", onResize);
}

function close(refocus) {
  if (!menu.select) return;
  const trigger = menu.trigger;
  if (menu.box.popover) { try { menu.box.hidePopover(); } catch { /* déjà fermée */ } }
  menu.box.hidden = true;
  menu.box.removeAttribute("aria-activedescendant");
  trigger.setAttribute("aria-expanded", "false");
  trigger.removeAttribute("aria-controls");
  menu.select = null;
  menu.trigger = null;
  menu.items = [];
  document.removeEventListener("pointerdown", onOutside, true);
  window.removeEventListener("scroll", onScroll, true);
  window.removeEventListener("resize", onResize);
  if (refocus && trigger.isConnected) trigger.focus({ preventScroll: true });
}

function onOutside(e) {
  if (menu.box.contains(e.target) || menu.trigger?.contains(e.target)) return;
  close(false);
}

function onScroll(e) {
  if (e.target === menu.box || menu.box.contains(e.target)) return;   // défilement dans la liste
  close(false);
}

function onResize() { close(false); }

// ---- valeur changée par le code (select.value = …, select.selectedIndex = …) ----

function patchSetters() {
  for (const prop of ["value", "selectedIndex"]) {
    const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
    if (!desc?.set) continue;
    Object.defineProperty(HTMLSelectElement.prototype, prop, {
      ...desc,
      set(v) { desc.set.call(this, v); if (triggers.has(this)) later(this); },
    });
  }
  const sel = Object.getOwnPropertyDescriptor(HTMLOptionElement.prototype, "selected");
  if (sel?.set) {
    Object.defineProperty(HTMLOptionElement.prototype, "selected", {
      ...sel,
      set(v) { sel.set.call(this, v); const s = this.closest("select"); if (s && triggers.has(s)) later(s); },
    });
  }
}

// ---- installation ----

function scan(node) {
  if (!(node instanceof Element)) return;
  if (node instanceof HTMLSelectElement) enhance(node);
  else for (const s of node.querySelectorAll("select")) enhance(s);
}

function drop(node) {
  if (!(node instanceof Element)) return;
  const list = node instanceof HTMLSelectElement ? [node] : node.querySelectorAll("select");
  for (const s of list) if (!s.isConnected && triggers.has(s)) release(s);
}

export function installSelectMenus(root = document) {
  if (!installed) {
    installed = true;
    patchSetters();
    new MutationObserver((records) => {
      for (const r of records) {
        for (const n of r.removedNodes) drop(n);
        for (const n of r.addedNodes) scan(n);
      }
    }).observe(document.documentElement, { childList: true, subtree: true });
    // clic sur un <label> du select caché : le navigateur ne le focalise pas toujours
    document.addEventListener("click", (e) => {
      const label = e.target instanceof Element ? e.target.closest("label") : null;
      const select = label?.control;
      if (!select || !triggers.has(select) || triggers.get(select).contains(e.target)) return;
      e.preventDefault();
      if (!select.disabled) triggers.get(select).focus();
    }, true);
    document.addEventListener("reset", (e) => {
      for (const s of e.target.querySelectorAll?.("select") || []) if (triggers.has(s)) later(s);
    }, true);
  }
  scan(root instanceof Document ? root.documentElement : root);
}
