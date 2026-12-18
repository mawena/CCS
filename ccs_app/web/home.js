// Accueil : comptes Claude (jauges, rythme, prévision, statut lisible, détails repliables),
// bascule avec confirmation, actualisation, pause, bilan de santé, tâches de nuit, ajout d'un
// compte. Rafraîchi chaque minute.
import { session } from "./api.js";
import { ago, clear, confirmSheet, el, errorState, toast } from "./dom.js";
import { connectionsCard } from "./pages-connections.js";
import { openaiCard } from "./pages-openai.js";
import { healthCard } from "./pages-health.js";
import { tasksSection } from "./pages-tasks.js";
import { busy } from "./pages-util.js";
import { TerminalView } from "./terminal.js";

function gauge(g, color) {
  const pct = Math.max(0, Math.min(100, Math.round(g.percent)));
  const level = pct >= 90 ? "danger" : pct >= 70 ? "warn" : "";
  const bar = el("div", { class: `gauge-fill ${level}` });
  bar.style.width = `${pct}%`;
  if (!level) bar.style.background = color;
  return el("div", { class: "gauge" },
    el("div", { class: "gauge-head" }, el("span", {}, g.label), el("strong", {}, `${pct} %`)),
    el("div", { class: "gauge-track", role: "progressbar", "aria-label": g.label, "aria-valuemin": "0",
      "aria-valuemax": "100", "aria-valuenow": String(pct), "aria-valuetext": `${pct} %` }, bar),
    g.reset ? el("div", { class: "subtle" }, g.reset) : null);
}

function skeleton() {
  return el("div", { class: "accounts", "aria-busy": "true", "aria-label": "Chargement des comptes" },
    el("div", { class: "skeleton" }), el("div", { class: "skeleton" }));
}

export function mountHome(root, api) {
  // synchro des connexions entre machines : réservée au super-administrateur (refusée par le serveur sinon)
  const superAdmin = session().then((s) => !!s?.admin).catch(() => false);
  const status = el("div", { class: "card flat status-line" });
  const accounts = el("section", { class: "accounts" });
  const pauseBox = el("div", { class: "card flat pause-box" });
  const addBox = el("section", { class: "card flat section" });
  const apiBox = el("section", { class: "api-profiles" });
  const ctx = { home: "" };
  const opened = new Set();             // « Détails » ouverts, gardés d'un rafraîchissement à l'autre
  let runningChats = 0;
  let addTerm = null;
  const health = healthCard(api);
  const tasks = tasksSection(api, ctx);
  const conns = connectionsCard(api, superAdmin);
  const openai = openaiCard(api, superAdmin);
  root.append(status, accounts, conns.node, openai.node, apiBox, pauseBox, health, tasks.node, addBox);
  clear(accounts).append(skeleton());
  clear(status).append(el("div", { class: "skeleton line" }));

  const nameInput = el("input", { placeholder: "Nom du compte (ex. perso2)", pattern: "[A-Za-z0-9_-]{1,32}",
    autocapitalize: "off", "aria-label": "Nom du compte" });
  const addError = el("p", { class: "form-error", role: "alert" });
  addBox.append(el("h2", {}, "Ajouter un compte Claude"),
    el("p", { class: "subtle" }, "Lance « ccs add » dans un terminal : ouvre le lien de connexion sur ton téléphone ou ton PC, puis colle le code dans le terminal."),
    el("div", { class: "row" }, nameInput, el("button", { class: "small", onclick: () => {
      addError.textContent = "";
      if (!/^[A-Za-z0-9_-]{1,32}$/.test(nameInput.value)) { addError.textContent = "Nom : lettres, chiffres, - et _ seulement."; return; }
      addTerm?.destroy(true);
      const holder = el("div", { class: "term-box" });
      addBox.append(holder);
      addTerm = new TerminalView(holder, api, { cwd: ctx.home, command: "ccs add", name: nameInput.value });
    } }, "Ouvrir le terminal")), addError);

  async function switchTo(card, button) {
    const body = runningChats
      ? `${runningChats} chat(s) tournent en ce moment : ils risquent d'être perturbés par le changement de compte.`
      : "Les nouveaux chats et le terminal utiliseront ce compte.";
    if (!await confirmSheet({ title: `Basculer sur « ${card.name} » ?`, body, confirm: "Basculer" })) return;
    await busy(button, async () => {
      try {
        const r = await api.call("accounts.switch", { name: card.name });
        if (r.ok === false) throw new Error("La bascule a échoué.");
        toast(`Compte actif : ${card.name}.`, { kind: "success" });
      } catch (e) {
        toast(e.message || "La bascule a échoué.", { kind: "error", action: { label: "Réessayer", run: () => switchTo(card, button) } });
      }
    });
    load();
  }

  async function removeAccount(card, button) {
    if (!await confirmSheet({ title: `Supprimer « ${card.name} » ?`, danger: true, confirm: "Supprimer",
      body: (card.active ? "C'est le compte actif : CCS bascule sur un autre compte, ou déconnecte Claude Code si c'est le dernier. " : "")
        + "Le compte disparaît de CCS sur toutes les machines. Il reste valide chez Anthropic : « ccs add » le remet." })) return;
    await busy(button, async () => {
      try {
        await api.call("accounts.remove", { name: card.name });
        toast(`Compte « ${card.name} » supprimé.`, { kind: "success" });
      } catch (e) {
        toast(e.message || "La suppression a échoué.", { kind: "error" });
      }
    });
    load();
  }

  // Profils « API Anthropic » (api, api-2…) : clé collée ici (jamais réaffichée), espace de travail, essai.
  // Sans session : pris d'office quand aucun compte n'est libre, quittés dès qu'un compte se libère.
  async function apiCall(method, params, button, done) {
    let r = null;
    await busy(button, async () => {
      try { r = await api.call(method, params); if (done) toast(done, { kind: "success" }); } catch (e) { toast(e.message, { kind: "error" }); }
    });
    if (r !== null && method !== "apikey.test") loadApi();
    return r;
  }

  function apiCard(s) {
    const name = s.name;
    const keyInput = el("input", { type: "password", placeholder: "sk-ant-…", autocomplete: "off",
      autocapitalize: "off", spellcheck: "false", "aria-label": `Clé d'API (${s.label})` });
    const wsInput = el("input", { type: "text", placeholder: "Workspace ID (wrkspc_…), si la clé l'exige",
      autocomplete: "off", autocapitalize: "off", spellcheck: "false", "aria-label": "Workspace ID" });
    wsInput.value = s.workspace || "";
    const save = el("button", { class: "small", onclick: (e) => apiCall("apikey.set",
      { name, key: keyInput.value, workspace: wsInput.value.trim() }, e.currentTarget, "Enregistré.") },
    s.configured ? "Enregistrer" : "Ajouter la clé");
    const status = s.problem
      ? el("p", { class: "account-status error", role: "alert" }, s.problem)
      : el("p", { class: `account-status ${s.configured ? "success" : "info"}` },
        s.configured ? `Clé enregistrée (${s.hint})${s.workspace ? `, espace ${s.workspace}` : ""}, payée au jeton.`
          : "Aucune clé : colle une clé créée sur la Console Anthropic.");
    keyInput.placeholder = s.configured ? `Nouvelle clé (laisser vide pour garder ${s.hint})` : "sk-ant-…";
    return el("article", { class: "card account api-profile" },
      el("header", { class: "account-head" }, el("span", { class: "dot" }),
        el("div", {}, el("h2", {}, s.label), el("div", { class: "subtle" }, "Profil sans session, payé au jeton")),
        s.configured ? el("span", { class: "badge plan" }, "API") : null),
      status,
      el("div", { class: "row" }, keyInput),
      el("div", { class: "row" }, wsInput, save),
      el("div", { class: "account-actions" },
        s.configured ? el("button", { onclick: async (e) => {
          const r = await apiCall("apikey.test", { name }, e.currentTarget);
          if (r) toast(r.text, { kind: r.ok ? "success" : "error" });
        } }, "Tester la clé") : null,
        el("a", { class: "button", href: s.console, target: "_blank", rel: "noopener" }, "Console"),
        s.configured || name !== "api" ? el("button", { class: "danger", onclick: async (e) => {
          if (!await confirmSheet({ title: `Supprimer « ${s.label} » ?`, danger: true, confirm: "Supprimer",
            body: "La clé est effacée de cette machine. Elle reste valide sur la Console." })) return;
          apiCall("apikey.remove", { name }, e.currentTarget, "Supprimé.");
        } }, "Supprimer") : null));
  }

  function renderApi(r) {
    const profiles = r.profiles || [r];
    clear(apiBox).append(...profiles.map(apiCard),
      el("p", { class: "subtle" }, "Les clés API prennent le relais, dans l'ordre, quand tous les comptes sont à leur limite, et rendent la main dès qu'un compte se libère."),
      el("div", { class: "account-actions" }, el("button", { onclick: (e) =>
        apiCall("apikey.add", {}, e.currentTarget, "Profil ajouté : colle sa clé.") }, "Ajouter une clé API")));
  }

  async function loadApi() {
    try { renderApi(await api.call("apikey.state")); } catch (e) {
      clear(apiBox).append(errorState(`API Anthropic indisponible : ${e.message}`, loadApi));
    }
  }
  loadApi();

  function accountCard(c) {
    const dot = el("span", { class: "dot" });
    dot.style.background = c.color;
    const card = el("article", { class: `card account${c.active ? " active" : ""}` },
      el("header", { class: "account-head" }, dot,
        el("div", {}, el("h2", {}, c.name), el("div", { class: "subtle" }, [c.email, c.org].filter(Boolean).join(" · "))),
        c.plan ? el("span", { class: "badge plan" }, c.plan) : null,
        c.active ? el("span", { class: "badge" }, "Actif") : null),
      ...c.main.map((g) => gauge(g, c.color)),
      !c.has_data && !c.status ? el("p", { class: "subtle" }, "Pas encore de relevé pour ce compte.") : null,
      c.status ? el("p", { class: `account-status ${c.status.kind}`, role: c.status.kind === "error" ? "alert" : null }, c.status.text) : null);
    const extra = [...c.others.map((g) => gauge(g, c.color)),
      ...c.details.map((t) => el("div", { class: "subtle" }, t)),
      c.error_raw ? el("div", { class: "subtle" }, `Message d'origine : ${c.error_raw}`) : null].filter(Boolean);
    if (extra.length) {
      const d = el("details", { class: "details" }, el("summary", {}, "Détails"), el("div", {}, ...extra));
      d.open = opened.has(c.name);
      d.addEventListener("toggle", () => { if (d.open) opened.add(c.name); else opened.delete(c.name); });
      card.append(d);
    }
    card.append(el("div", { class: "account-actions" },
      c.active ? null : el("button", { onclick: (e) => switchTo(c, e.currentTarget) }, "Basculer sur ce compte"),
      el("button", { class: "danger", onclick: (e) => removeAccount(c, e.currentTarget) }, "Supprimer")));
    card.style.setProperty("--account", c.color);
    return card;
  }

  async function refreshAccounts(button) {
    await busy(button, async () => {
      try { await api.call("accounts.refresh"); } catch (e) { toast(e.message, { kind: "error", action: { label: "Réessayer", run: () => refreshAccounts(button) } }); return; }
      toast("Actualisation demandée : les chiffres arrivent dans quelques secondes.");
      setTimeout(async () => { await load(); toast("Comptes actualisés.", { kind: "success" }); }, 4000);
    });
  }

  async function syncAccounts(button) {
    await busy(button, async () => {
      let res;
      try { res = await api.call("accounts.sync"); } catch (e) { toast(e.message, { kind: "error", action: { label: "Réessayer", run: () => syncAccounts(button) } }); return; }
      const lines = (res.lines || []).filter((l) => !l.startsWith("Machines lues"));
      const changed = lines.filter((l) => !/injoignable|hors ligne|pas de SSH|synchro coupée|déjà à jour/.test(l));
      toast(changed.length ? changed.join(" ") : "Connexions déjà à jour sur toutes les machines.", { kind: "success" });
      load();
    });
  }

  async function setPause(choice, button, done) {
    await busy(button, async () => {
      try { await api.call("pause.set", { choice }); toast(done, { kind: "success" }); } catch (e) { toast(e.message, { kind: "error" }); }
    });
    load();
  }

  async function load() {
    let st, cards;
    try { [st, cards] = await Promise.all([api.call("accounts.state"), api.call("accounts.cards")]); } catch (e) {
      clear(accounts).append(errorState(`Comptes indisponibles : ${e.message}`, load));
      clear(status);
      return;
    }
    ctx.home = st.home;
    conns.reload();
    openai.reload();
    runningChats = cards.running_chats || 0;
    const best = cards.best?.name ? `Meilleur compte : ${cards.best.name} (${cards.best.reason})` : "";
    const decision = cards.auto_switch?.decision?.reason ? `Bascule automatique : ${cards.auto_switch.decision.reason}` : "";
    const refresh = el("button", { class: "small flat", onclick: (e) => refreshAccounts(e.currentTarget) }, "Actualiser");
    const sync = el("button", { class: "small flat", title: "Recopier les connexions (Claude, fournisseurs, Codex) sur toutes les machines et reconnecter celles qui sont déconnectées", onclick: (e) => syncAccounts(e.currentTarget), hidden: true }, "Synchroniser les machines");
    superAdmin.then((ok) => { sync.hidden = !ok; });
    clear(status).append(el("strong", {}, `Compte actif : ${st.active || "aucun"}`),
      el("span", { class: "subtle" }, [best, decision, cards.updated_at ? `mis à jour ${ago(cards.updated_at)}` : ""].filter(Boolean).join(" · ")),
      refresh, sync);
    clear(accounts).append(...(cards.cards.length ? cards.cards.map(accountCard)
      : [el("div", { class: "card flat empty" }, "Aucun compte enregistré : ajoute-en un plus bas.")]));
    const select = el("select", { "aria-label": "Mettre en pause" },
      ...(st.pause_choices || []).map(([value, label]) => el("option", { value }, label)));
    clear(pauseBox).append(el("strong", {}, st.pause ? `En pause ${st.pause.label}` : "Bascule et orchestrateur actifs"),
      st.pause
        ? el("button", { class: "small", onclick: (e) => setPause("off", e.currentTarget, "Pause levée.") }, "Reprendre")
        : el("div", { class: "row" }, select,
          el("button", { class: "small", onclick: (e) => setPause(select.value, e.currentTarget, "Bascule et orchestrateur en pause.") }, "Mettre en pause")));
  }

  load();
  const timer = setInterval(() => { if (!document.hidden) load(); }, 60000);
  const off = api.on("reconnected", () => { load(); tasks.reload(); });
  return () => { clearInterval(timer); off(); tasks.destroy(); addTerm?.destroy(false); };
}
