// Palette de commandes (Ctrl K / Cmd K, ou le bouton « Rechercher… ») : aller à une page,
// rouvrir un chat en cours, démarrer une session ou chercher dans toutes les conversations.
import { el } from "./dom.js";
import { svgIcon } from "./icons.js";
import { VIEWS } from "./views.js";

const STATE_LABEL = { permission: "attend ta réponse", working: "travaille", busy: "travaille", idle: "au repos", starting: "démarre" };

// Filtre approximatif : toutes les lettres de la requête, dans l'ordre, sans accents ni casse.
const fold = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function score(text, q) {
  if (!q) return 1;
  const t = fold(text);
  const i = t.indexOf(q);
  if (i >= 0) return 100 - i;                           // sous-chaîne : le mieux classé
  let j = 0;
  for (const ch of t) if (ch === q[j]) j++;
  return j === q.length ? 10 : 0;
}

export function openPalette(api) {
  if (document.querySelector("dialog.palette")) return;
  let chats = [];
  let items = [];
  let sel = 0;

  const input = el("input", { type: "search", class: "palette-input", placeholder: "Aller à une page, un chat, une action…",
    "aria-label": "Rechercher", autocomplete: "off", spellcheck: "false" });
  const list = el("div", { class: "palette-list", role: "listbox" });
  const dlg = el("dialog", { class: "palette", "aria-label": "Palette de commandes" },
    el("div", { class: "palette-field" }, svgIcon("search", { size: 18 }), input, el("kbd", {}, "Échap")),
    list,
    el("div", { class: "palette-foot" }, el("span", {}, el("kbd", {}, "↑"), el("kbd", {}, "↓"), " choisir"),
      el("span", {}, el("kbd", {}, "Entrée"), " ouvrir")));

  function entries() {
    const q = fold(input.value.trim());
    const out = [];
    for (const [name, v] of Object.entries(VIEWS)) {
      const s = score(v.title, q);
      if (s) out.push({ s: s + 5, group: "Pages", icon: v.icon, label: v.title, href: `#/${name}` });
    }
    for (const c of chats) {
      const label = c.title || (c.cwd || "").split("/").pop() || "Chat";
      const s = Math.max(score(label, q), score(c.cwd, q) / 2);
      if (s) out.push({ s: s + (c.state === "permission" ? 20 : 0), group: "Chats en cours", icon: "messages", label,
        hint: STATE_LABEL[c.state] || "", hot: c.state === "permission", href: `#/sessions/${encodeURIComponent(c.chat_id)}` });
    }
    const n = score("Nouvelle session", q);
    if (n) out.push({ s: n, group: "Actions", icon: "plus", label: "Nouvelle session", run: () => {
      location.hash = "#/sessions";
      setTimeout(() => document.querySelector(".new-session-btn")?.click(), 150);
    } });
    if (q) out.push({ s: 0, group: "Actions", icon: "search", label: `Chercher « ${input.value.trim()} » dans les conversations`,
      href: `#/recherche/${encodeURIComponent(input.value.trim())}` });
    // regroupés dans l'ordre Actions/Pages/Chats selon la requête, triés par score dans chaque groupe
    const order = q ? ["Chats en cours", "Pages", "Actions"] : ["Pages", "Chats en cours", "Actions"];
    out.sort((a, b) => order.indexOf(a.group) - order.indexOf(b.group) || b.s - a.s);
    if (q) {                                      // le meilleur résultat d'abord, son groupe ensuite
      const best = out.filter((x) => x.s > 0).sort((a, b) => b.s - a.s)[0];
      if (best) out.sort((a, b) => (b.group === best.group) - (a.group === best.group));
    }
    return out;
  }

  function draw() {
    items = entries();
    sel = Math.min(sel, Math.max(0, items.length - 1));
    list.replaceChildren();
    let group = null;
    items.forEach((it, i) => {
      if (it.group !== group) { group = it.group; list.append(el("div", { class: "palette-group" }, group)); }
      list.append(el("button", { type: "button", role: "option", class: "palette-item" + (i === sel ? " sel" : "") + (it.hot ? " hot" : ""),
        "aria-selected": String(i === sel), onclick: () => choose(i), onmousemove: () => { if (sel !== i) { sel = i; mark(); } } },
        el("span", { class: "palette-ico" }, svgIcon(it.icon, { size: 18 })),
        el("span", { class: "palette-label" }, it.label),
        it.hint ? el("span", { class: "palette-hint" }, it.hint) : ""));
    });
    if (!items.length) list.append(el("p", { class: "palette-empty" }, "Rien ne correspond."));
  }
  function mark() {
    list.querySelectorAll(".palette-item").forEach((b, i) => {
      b.classList.toggle("sel", i === sel);
      b.setAttribute("aria-selected", String(i === sel));
      if (i === sel) b.scrollIntoView({ block: "nearest" });
    });
  }
  function choose(i) {
    const it = items[i];
    if (!it) return;
    dlg.close();
    if (it.run) it.run(); else location.hash = it.href;
  }

  input.addEventListener("input", () => { sel = 0; draw(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); sel = (sel + 1) % Math.max(1, items.length); mark(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = (sel - 1 + items.length) % Math.max(1, items.length); mark(); }
    else if (e.key === "Enter") { e.preventDefault(); choose(sel); }
  });
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });   // clic hors de la boîte
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  draw();
  dlg.showModal();
  input.focus();
  api?.call("chat.list").then((r) => { chats = r.chats || []; draw(); }).catch(() => {});
}

// Raccourci clavier global : Ctrl K ou Cmd K, et « / » hors d'un champ de saisie.
export function installPalette(getApi) {
  document.addEventListener("keydown", (e) => {
    if (!getApi()) return;
    const typing = e.target.closest?.("input, textarea, select, [contenteditable=''], [contenteditable='true'], .xterm");
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(getApi()); }
    else if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey) { e.preventDefault(); openPalette(getApi()); }
  });
}
