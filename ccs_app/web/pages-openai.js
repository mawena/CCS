// OpenAI et Codex (phase 105) : jetons et limites de l'abonnement Codex, dépenses de l'API OpenAI
// (lues avec une clé d'administration saisie ici, gardée sur le serveur et jamais renvoyée) et
// budget mensuel avec alerte. Réservé au super-administrateur.
import { ago, clear, el, toast } from "./dom.js";

function tokens(n) {
  return n >= 1e6 ? `${(n / 1e6).toFixed(2)} M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} k` : String(n || 0);
}

function dollars(v) {
  return v == null ? "—" : `${v.toFixed(2)} $`;
}

function when(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return d.toLocaleString("fr-FR", { weekday: "short", hour: "2-digit", minute: "2-digit" });
}

function gauge(label, pct, detail) {
  const p = Math.max(0, Math.min(100, pct ?? 0));
  const kind = p >= 100 ? "error" : p >= 80 ? "warn" : "";
  return el("div", { class: `oa-gauge ${kind}` },
    el("div", { class: "oa-gauge-head" }, el("span", {}, label),
      el("strong", {}, pct == null ? "—" : `${Math.round(pct)} %`)),
    el("div", { class: "oa-track", role: "progressbar", "aria-label": label, "aria-valuemin": "0",
      "aria-valuemax": "100", "aria-valuenow": String(Math.round(p)) },
    el("div", { class: "oa-fill", style: `width:${p}%` })),
    detail ? el("div", { class: "subtle" }, detail) : null);
}

function stat(label, value, sub) {
  return el("div", { class: "oa-stat" }, el("span", { class: "subtle" }, label),
    el("strong", {}, value), sub ? el("span", { class: "subtle" }, sub) : null);
}

export function openaiCard(api, allowed) {
  const node = el("section", { class: "card flat section oa-card", hidden: true, "aria-label": "OpenAI et Codex" });

  async function call(method, params, button, done) {
    if (button) button.disabled = true;
    try {
      render(await api.call(method, params));
      if (done) toast(done, { kind: "success" });
    } catch (e) {
      toast(e.message, { kind: "error" });
    } finally {
      if (button) button.disabled = false;
    }
  }

  function render(s) {
    node.hidden = false;
    const c = s.codex, a = s.api, b = s.budget;
    const limits = c.limits.length
      ? c.limits.map((l) => gauge(`Limite ${l.name}`, l.used_pct, l.resets_at ? `remise à zéro ${when(l.resets_at)}` : ""))
      : [el("p", { class: "subtle" }, "Limites de l'abonnement inconnues : elles apparaissent après une première session Codex.")];
    const codex = el("div", { class: "oa-col" }, el("h3", {}, "Codex (abonnement)"),
      el("div", { class: "oa-stats" },
        stat("Aujourd'hui", tokens(c.today.total), "jetons"),
        stat("Ce mois", tokens(c.month.total), `${c.sessions} session${c.sessions > 1 ? "s" : ""}`)),
      ...limits);

    const keyInput = el("input", { type: "password", autocomplete: "off", autocapitalize: "off", spellcheck: "false",
      placeholder: a.key ? "Nouvelle clé (sk-admin-…)" : "sk-admin-…", "aria-label": "Clé d'administration OpenAI" });
    const saveKey = el("button", { class: "small", onclick: (e) => {
      if (!keyInput.value.trim()) { toast("Colle d'abord la clé.", { kind: "error" }); return; }
      call("openai.key", { key: keyInput.value }, e.currentTarget, "Clé enregistrée.");
    } }, a.key ? "Remplacer" : "Enregistrer");
    const apiBody = a.key
      ? [el("div", { class: "oa-stats" }, stat("Ce mois", dollars(a.month)), stat("Aujourd'hui", dollars(a.today))),
        b.monthly ? gauge("Budget du mois", b.pct, `${dollars(a.month)} sur ${dollars(b.monthly)}`) : null,
        a.error ? el("p", { class: "account-status error", role: "alert" }, a.error) : null,
        el("p", { class: "subtle" }, a.at ? `Relevé ${ago(a.at)} (toutes les heures).` : "")]
      : [el("p", { class: "account-status info" },
        "Aucune clé : crée une clé d'administration sur platform.openai.com (Organisation → Admin keys) et colle-la ici. Elle reste sur le serveur.")];
    const budgetInput = el("input", { type: "number", min: "0", step: "1", inputmode: "decimal",
      placeholder: "Budget mensuel en $", "aria-label": "Budget mensuel en dollars" });
    budgetInput.value = b.monthly ?? "";
    const saveBudget = el("button", { class: "small", onclick: (e) => {
      const v = budgetInput.value.trim() === "" ? null : Number(budgetInput.value);
      if (v !== null && !(v >= 0)) { toast("Montant invalide.", { kind: "error" }); return; }
      call("openai.budget", { amount: v || null }, e.currentTarget, v ? "Budget enregistré." : "Budget retiré.");
    } }, "Fixer");
    const apiCol = el("div", { class: "oa-col" }, el("h3", {}, "API OpenAI (à l'usage)"), ...apiBody,
      el("div", { class: "oa-form" }, keyInput, saveKey,
        a.key ? el("button", { class: "small danger", onclick: (e) => call("openai.key", { key: "" }, e.currentTarget, "Clé effacée.") }, "Effacer") : null),
      el("span", { class: "subtle" }, "Budget mensuel (dollars, vide pour aucun)"),
      el("div", { class: "oa-form" }, budgetInput, saveBudget),
      el("p", { class: "subtle" }, "Alerte à 80 % et 100 % du budget, et quand une limite Codex dépasse 90 %."));

    clear(node).append(
      el("div", { class: "conn-head" }, el("h2", {}, "OpenAI et Codex"),
        el("button", { class: "small", onclick: (e) => call("openai.usage", { refresh: true }, e.currentTarget) }, "Actualiser")),
      el("div", { class: "oa-grid" }, codex, apiCol));
  }

  async function reload() {
    if (!(await allowed)) return;
    try { render(await api.call("openai.usage")); } catch { /* serveur ancien : carte cachée */ }
  }

  return { node, reload };
}
