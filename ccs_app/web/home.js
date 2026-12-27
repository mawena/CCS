// Comptes (#/comptes), de haut en bas : en-tête (actualiser, synchroniser), tuiles de synthèse (compte Claude
// actif, Codex, API OpenAI, connexions, bascule automatique avec pause), comptes Claude (jauges,
// statut, détails repliables, bascule, ajout), OpenAI et Codex, relais par clés API Anthropic,
// machines et connexions, entretien (bilan de santé, tâches de nuit). Rafraîchi chaque minute.
import { session } from "./api.js";
import { ago, clear, confirmSheet, el, errorState, toast } from "./dom.js";
import { connectionsCard } from "./pages-connections.js";
import { dollars, openaiCard, tokens } from "./pages-openai.js";
import { healthCard } from "./pages-health.js";
import { backupCard, vigieCard } from "./pages-entretien.js";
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

const SVG = "http://www.w3.org/2000/svg";

// Courbe des 7 derniers jours (le dernier point = aujourd'hui), sans axe : la tendance seule.
function sparkline(values) {
  const w = 120, h = 28, max = Math.max(...values, 0);
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "kpi-spark");
  svg.setAttribute("aria-hidden", "true");
  const pts = values.map((v, i) => [i * w / (values.length - 1), h - 2 - (max ? v / max : 0) * (h - 4)]);
  const line = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const area = document.createElementNS(SVG, "polygon");
  area.setAttribute("points", `0,${h} ${line} ${w},${h}`);
  area.setAttribute("class", "kpi-spark-area");
  const poly = document.createElementNS(SVG, "polyline");
  poly.setAttribute("points", line);
  poly.setAttribute("class", "kpi-spark-line");
  poly.setAttribute("vector-effect", "non-scaling-stroke");
  const [lx, ly] = pts[pts.length - 1];
  const dot = document.createElementNS(SVG, "circle");
  dot.setAttribute("cx", lx); dot.setAttribute("cy", ly); dot.setAttribute("r", "2.5");
  dot.setAttribute("class", "kpi-spark-dot");
  svg.append(area, poly, dot);
  return svg;
}

// Tuile de synthèse : un clic mène au bloc détaillé (`target` : le bloc, ou une fonction). kind : ok | warn | error | "" (pastille d'état).
// trend(valeurs, formater[, court]) ajoute la courbe des 7 jours (rien si tout est à zéro).
export function tile(label, target) {
  const value = el("strong", { class: "kpi-value" }, "—");
  const sub = el("span", { class: "kpi-sub" });
  const spark = el("span", { class: "kpi-trend" });
  const node = el("button", { type: "button", class: "kpi", hidden: true,
    onclick: () => (typeof target === "function" ? target() : target.scrollIntoView({ behavior: "smooth", block: "start" })) },
  el("span", { class: "kpi-label" }, label), value, sub, spark);
  let text = "", trendText = "";
  const describe = () => node.setAttribute("aria-label",
    `${label} : ${value.textContent}${text ? `, ${text}` : ""}${trendText}. Voir le détail.`);
  return { node,
    set(v, t, kind = "") {
      node.hidden = false;
      value.textContent = v;
      text = t || "";
      sub.textContent = text;
      node.dataset.kind = kind;
      describe();
    },
    trend(values, fmt, short = fmt) {
      const ok = Array.isArray(values) && values.length > 1 && values.some((v) => v > 0);
      clear(spark);
      trendText = "";
      if (ok) {
        const total = values.reduce((a, b) => a + b, 0);
        spark.title = `7 derniers jours : ${fmt(total)} (dernier point : aujourd'hui)`;
        spark.append(sparkline(values), el("span", { class: "kpi-trend-label" }, `7 j : ${short(total)}`));
        trendText = `, ${fmt(total)} sur 7 jours`;
      }
      spark.hidden = !ok;
      describe();
    } };
}

// [[horodatage du début du jour, montant]] (relevé OpenAI) → 7 valeurs, aujourd'hui en dernier.
function lastWeek(days) {
  const out = [];
  const now = new Date();
  for (let i = 6; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    const key = d.toDateString();
    out.push((days || []).filter(([ts]) => new Date(ts * 1000).toDateString() === key)
      .reduce((a, [, v]) => a + (Number(v) || 0), 0));
  }
  return out;
}

function blockHead(title, hint, ...actions) {
  return el("div", { class: "home-head" },
    el("div", {}, el("h2", {}, title), hint ? el("p", { class: "subtle" }, hint) : null), ...actions);
}

const levelOf = (pct) => (pct >= 90 ? "error" : pct >= 70 ? "warn" : "ok");

export function mountHome(root, api) {
  // synchro des connexions entre machines : réservée au super-administrateur (refusée par le serveur sinon)
  const superAdmin = session().then((s) => !!s?.admin).catch(() => false);
  root.classList.add("home");
  const heroSub = el("p", { class: "subtle" });
  const heroActions = el("div", { class: "home-hero-actions" });
  const hero = el("header", { class: "home-hero" },
    el("div", { class: "grow" }, el("h1", {}, "Comptes"), heroSub), heroActions);
  const accounts = el("div", { class: "accounts" });
  const addBox = el("article", { class: "card flat account-add" });
  const addTermBox = el("div");
  const claudeBlock = el("section", { class: "home-block", "aria-label": "Comptes Claude" },
    blockHead("Comptes Claude", "Abonnements Claude : utilisation de chaque compte, compte actif et bascule."),
    accounts, addTermBox);
  const apiBox = el("div", { class: "home-grid" });
  const apiBlock = el("section", { class: "home-block", "aria-label": "Relais : clés API Anthropic" });
  const ctx = { home: "" };
  const opened = new Set();             // « Détails » ouverts, gardés d'un rafraîchissement à l'autre
  let runningChats = 0;
  let addTerm = null;
  const health = healthCard(api);
  const tasks = tasksSection(api, ctx);

  // tuiles de synthèse
  const tClaude = tile("Claude", claudeBlock);
  const oaTarget = el("span");
  const tCodex = tile("Codex", oaTarget);
  const tOpenai = tile("API OpenAI", oaTarget);
  const connTarget = el("span");
  const tConn = tile("Connexions", connTarget);
  const careTarget = el("span");
  const tVigie = tile("Serveur", careTarget);
  const pauseBox = el("div", { class: "kpi kpi-pause" });
  const kpis = el("div", { class: "home-kpis", role: "region", "aria-label": "Synthèse" },
    tClaude.node, tCodex.node, tOpenai.node, tConn.node, tVigie.node, pauseBox);

  const conns = connectionsCard(api, superAdmin, (b) => {
    if (!b) { tConn.set("En attente", "premier relevé sous 3 min"); return; }
    const alerts = b.alerts || [];
    const n = alerts.filter((a) => a.level !== "info").length;
    const machines = (b.machines || []).length;
    const away = (b.unreachable || []).length;
    tConn.set(n ? `${n} alerte${n > 1 ? "s" : ""}` : "En ordre",
      `${machines} machine${machines > 1 ? "s" : ""}${away ? `, ${away} injoignable${away > 1 ? "s" : ""}` : ""} · ${ago(b.at)}`,
      alerts.some((a) => a.level === "error") ? "error" : n ? "warn" : "ok");
  });
  const openai = openaiCard(api, superAdmin, (s) => {
    const c = s.codex, a = s.api, b = s.budget;
    const top = c.limits.reduce((m, l) => (l.used_pct ?? 0) > (m?.used_pct ?? -1) ? l : m, null);
    tCodex.set(`${tokens(c.today.total)} jetons`,
      top ? `aujourd'hui · limite ${top.name} : ${Math.round(top.used_pct ?? 0)} %` : "aujourd'hui",
      top ? levelOf(top.used_pct ?? 0) : "");
    tCodex.trend((c.by_day || []).map(([, v]) => v), (v) => `${tokens(v)} jetons`, tokens);
    if (!a.key) tOpenai.set("Pas de clé", "ajoute une clé d'administration", "");
    else tOpenai.set(dollars(a.month), b.monthly ? `ce mois · ${Math.round(b.pct ?? 0)} % du budget de ${dollars(b.monthly)}` : "ce mois · sans budget",
      a.error ? "error" : b.monthly ? (b.pct >= 100 ? "error" : b.pct >= 80 ? "warn" : "ok") : "");
    tOpenai.trend(a.key ? lastWeek(a.days) : [], dollars);
  });
  openai.node.prepend(oaTarget);
  conns.node.prepend(connTarget);
  const vigie = vigieCard(api, superAdmin, (v) => {
    if (!v) return;
    tVigie.set(v.titre, v.texte, v.niveau);
  });
  vigie.node.prepend(careTarget);
  const saves = backupCard(api, superAdmin);
  const care = el("section", { class: "home-block", "aria-label": "Entretien" },
    blockHead("Entretien", "Santé du serveur, bilan de l'installation, sauvegardes et tâches lancées la nuit."),
    el("div", { class: "home-duo" }, vigie.node, health),
    el("div", { class: "home-duo" }, saves.node, tasks.node));
  root.append(hero, kpis, claudeBlock, openai.node, apiBlock, conns.node, care);
  clear(accounts).append(skeleton());
  clear(heroSub).append(el("span", { class: "skeleton line" }));

  const nameInput = el("input", { placeholder: "Nom du compte (ex. perso2)", pattern: "[A-Za-z0-9_-]{1,32}",
    autocapitalize: "off", "aria-label": "Nom du compte" });
  const addError = el("p", { class: "form-error", role: "alert" });
  addBox.append(el("h3", {}, "Ajouter un compte Claude"),
    el("p", { class: "subtle" }, "Ouvre un terminal avec « ccs add » : ouvre le lien de connexion sur ton téléphone ou ton PC, puis colle le code dans le terminal."),
    el("div", { class: "row" }, nameInput, el("button", { class: "small", onclick: () => {
      addError.textContent = "";
      if (!/^[A-Za-z0-9_-]{1,32}$/.test(nameInput.value)) { addError.textContent = "Nom : lettres, chiffres, - et _ seulement."; return; }
      addTerm?.destroy(true);
      const holder = el("div", { class: "term-box" });
      clear(addTermBox).append(holder);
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
    const form = el("div", { class: "stack" }, keyInput, el("div", { class: "row" }, wsInput, save));
    return el("article", { class: "card account api-profile" },
      el("header", { class: "account-head" }, el("span", { class: "dot" }),
        el("div", {}, el("h3", {}, s.label), el("div", { class: "subtle" }, "Sans session, payé au jeton")),
        s.configured ? el("span", { class: "badge plan" }, "Prête") : el("span", { class: "badge" }, "À configurer")),
      status,
      s.configured ? el("details", { class: "details" }, el("summary", {}, "Changer la clé ou l'espace de travail"), form) : form,
      el("div", { class: "account-actions" },
        s.configured ? el("button", { class: "small", onclick: async (e) => {
          const r = await apiCall("apikey.test", { name }, e.currentTarget);
          if (r) toast(r.text, { kind: r.ok ? "success" : "error" });
        } }, "Tester la clé") : null,
        el("a", { class: "button small flat", href: s.console, target: "_blank", rel: "noopener" }, "Console Anthropic"),
        s.configured || name !== "api" ? el("button", { class: "small flat danger", onclick: async (e) => {
          if (!await confirmSheet({ title: `Supprimer « ${s.label} » ?`, danger: true, confirm: "Supprimer",
            body: "La clé est effacée de cette machine. Elle reste valide sur la Console." })) return;
          apiCall("apikey.remove", { name }, e.currentTarget, "Supprimé.");
        } }, "Supprimer") : null));
  }

  function renderApi(r) {
    const profiles = r.profiles || [r];
    clear(apiBox).append(...profiles.map(apiCard));
    clear(apiBlock).append(blockHead("Relais : clés API Anthropic",
      "Prennent le relais, dans l'ordre, quand tous les comptes Claude sont à leur limite, et rendent la main dès qu'un compte se libère.",
      el("button", { class: "small", onclick: (e) => apiCall("apikey.add", {}, e.currentTarget, "Profil ajouté : colle sa clé.") }, "Ajouter une clé")),
    apiBox);
  }

  async function loadApi() {
    try { renderApi(await api.call("apikey.state")); } catch (e) {
      clear(apiBlock).append(blockHead("Relais : clés API Anthropic"), errorState(`API Anthropic indisponible : ${e.message}`, loadApi));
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
      c.active ? null : el("button", { class: "small", onclick: (e) => switchTo(c, e.currentTarget) }, "Basculer sur ce compte"),
      el("button", { class: "small flat danger", onclick: (e) => removeAccount(c, e.currentTarget) }, "Supprimer")));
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
      clear(heroSub);
      return;
    }
    ctx.home = st.home;
    conns.reload();
    openai.reload();
    runningChats = cards.running_chats || 0;
    const best = cards.best?.name ? `Meilleur compte : ${cards.best.name} (${cards.best.reason})` : "";
    clear(heroSub).append([cards.updated_at ? `Mis à jour ${ago(cards.updated_at)}` : "", best].filter(Boolean).join(" · "));
    const refresh = el("button", { class: "small", onclick: (e) => refreshAccounts(e.currentTarget) }, "Actualiser");
    const sync = el("button", { class: "small flat", title: "Recopier les connexions (Claude, fournisseurs, Codex) sur toutes les machines et reconnecter celles qui sont déconnectées", onclick: (e) => syncAccounts(e.currentTarget), hidden: true }, "Synchroniser les machines");
    superAdmin.then((ok) => { sync.hidden = !ok; });
    clear(heroActions).append(sync, refresh);

    const active = cards.cards.find((c) => c.active);
    const peak = active?.main?.length ? Math.max(...active.main.map((g) => g.percent || 0)) : null;
    tClaude.set(st.active || "Aucun compte",
      active?.main?.length ? active.main.map((g) => `${g.label} ${Math.round(g.percent)} %`).join(" · ")
        : st.active ? "compte actif" : "ajoute un compte ci-dessous",
      st.active ? (peak == null ? "" : levelOf(peak)) : "warn");

    clear(accounts).append(...cards.cards.map(accountCard), addBox);
    // équivalent API de l'usage Claude sur 7 jours : calcul lent, gardé 5 min par le pont,
    // chargé après le reste pour ne pas retarder la page
    api.call("costs.by_project_day", { days: 7 }).then((r) => {
      const byDay = r.subscription?.by_day || {};
      tClaude.trend((r.dates || []).map((d) => Object.values(byDay[d] || {}).reduce((a, b) => a + b, 0)),
        (v) => `${dollars(v)} éq. API`, dollars);
    }).catch(() => {});

    const decision = cards.auto_switch?.decision?.reason || "";
    const select = el("select", { "aria-label": "Durée de la pause" },
      ...(st.pause_choices || []).map(([value, label]) => el("option", { value }, label)));
    pauseBox.dataset.kind = st.pause ? "warn" : "ok";
    clear(pauseBox).append(el("span", { class: "kpi-label" }, "Bascule automatique"),
      el("strong", { class: "kpi-value" }, st.pause ? "En pause" : "Active"),
      el("span", { class: "kpi-sub", title: decision }, st.pause ? st.pause.label : (decision || "bascule et orchestrateur actifs")),
      st.pause
        ? el("div", { class: "row" }, el("button", { class: "small", onclick: (e) => setPause("off", e.currentTarget, "Pause levée.") }, "Reprendre"))
        : el("div", { class: "row" }, select,
          el("button", { class: "small", onclick: (e) => setPause(select.value, e.currentTarget, "Bascule et orchestrateur en pause.") }, "Pause")));
  }

  load();
  const timer = setInterval(() => { if (!document.hidden) load(); }, 60000);
  const off = api.on("reconnected", () => { load(); tasks.reload(); });
  return () => { clearInterval(timer); off(); tasks.destroy(); addTerm?.destroy(false); root.classList.remove("home"); };
}
