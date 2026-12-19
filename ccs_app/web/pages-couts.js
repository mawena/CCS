// Coûts du mois (phase 118) : tous les postes au même endroit (abonnements, Modal, API OpenAI et
// Anthropic, Codemagic), total et part de chacun, saisie des montants fixes, et alertes urgentes
// par SMS (Relais). Réservé au super-administrateur ; la clé de Relais reste sur le serveur.
import { ago, clear, el, errorState, loading, toast } from "./dom.js";

export function dollars(v) {
  return v == null ? "—" : `${v.toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
}

const ETATS = {
  attente: "Relevé en cours…", non_configure: "À renseigner", vide: "Rien à relever", erreur: "Indisponible",
};

function row(p) {
  const known = p.usd != null;
  const orig = known && p.devise !== "USD" ? `${p.montant.toFixed(2)} ${p.devise}` : "";
  return el("li", { class: `cm-row ${p.etat !== "ok" ? "cm-off" : ""} ${p.indicatif ? "cm-ind" : ""}` },
    el("div", { class: "cm-name" }, el("strong", {}, p.nom),
      p.etat === "erreur" ? el("span", { class: "badge cm-bad" }, "Indisponible") : null,
      p.indicatif ? el("span", { class: "badge plan" }, "Indicatif") : null,
      el("span", { class: "subtle" }, p.groupe)),
    el("div", { class: "cm-amount" }, known ? el("strong", {}, dollars(p.usd)) : el("span", { class: "subtle" }, ETATS[p.etat] || "—"),
      orig ? el("span", { class: "subtle" }, orig) : null),
    el("div", { class: "cm-share" },
      p.part != null
        ? [el("div", { class: "oa-track", role: "progressbar", "aria-label": `Part de ${p.nom}`, "aria-valuemin": "0",
          "aria-valuemax": "100", "aria-valuenow": String(Math.round(p.part)) },
        el("div", { class: "oa-fill", style: `width:${p.part}%` })),
        el("span", { class: "subtle cm-pct" }, `${p.part.toFixed(0)} %`)]
        : null),
    p.detail ? el("p", { class: "subtle cm-detail" }, p.detail) : null);
}

function input(attrs) {
  return el("input", { autocomplete: "off", spellcheck: "false", ...attrs });
}

export function mountCouts(root, api) {
  const page = el("div", { class: "cm" });
  root.append(page);
  let alive = true;
  let data = null;
  let relais = null;

  async function load(refresh = false, button = null) {
    if (button) button.disabled = true;
    try {
      data = await api.call("couts.mois", { refresh });
      relais = await api.call("relais.etat");
      if (alive) draw();
      if (refresh) toast("Coûts à jour.", { kind: "success" });
    } catch (e) {
      if (alive) clear(page).append(errorState(e.code === "refuse" ? "Réservé au super-administrateur." : e.message, () => load()));
    } finally {
      if (button) button.disabled = false;
    }
  }

  async function call(method, params, button, done) {
    if (button) button.disabled = true;
    try {
      const r = await api.call(method, params);
      if (done) toast(done, { kind: "success" });
      return r;
    } catch (e) {
      toast(e.message, { kind: "error" });
      return null;
    } finally {
      if (button) button.disabled = false;
    }
  }

  function aboForm() {
    const list = el("div", { class: "cm-abos" });
    const rows = [];
    function add(a = { nom: "", montant: "", devise: "EUR" }) {
      const nom = input({ value: a.nom, placeholder: "Claude Max, ChatGPT Plus…", "aria-label": "Nom de l'abonnement", maxlength: "60" });
      const montant = input({ value: a.montant, type: "number", min: "0", step: "0.01", inputmode: "decimal", placeholder: "Montant par mois", "aria-label": "Montant mensuel" });
      const devise = input({ value: a.devise, maxlength: "5", placeholder: "EUR", "aria-label": "Devise", class: "cm-devise" });
      const node = el("div", { class: "cm-abo" }, nom, montant, devise,
        el("button", { class: "small flat danger", type: "button", "aria-label": "Retirer cet abonnement", onclick: () => {
          rows.splice(rows.indexOf(item), 1); node.remove();
        } }, "Retirer"));
      const item = { nom, montant, devise };
      rows.push(item);
      list.append(node);
    }
    (data.abonnements || []).forEach(add);
    return { list, add, rows };
  }

  function draw() {
    const abos = data.postes.filter((p) => p.id.startsWith("abo"));
    const cfgAbos = abos.map((p) => ({ nom: p.nom, montant: p.montant, devise: p.devise }));
    data.abonnements = cfgAbos;
    const comptes = data.postes.filter((p) => !p.indicatif);
    const none = !comptes.some((p) => p.usd != null);

    const kpi = el("section", { class: "card cm-total", "aria-label": "Total du mois" },
      el("span", { class: "subtle" }, `Total de ${data.mois}`),
      el("strong", { class: "cm-big" }, dollars(data.total)),
      el("span", { class: "subtle" }, data.at ? `Relevé ${ago(data.at)} · toutes les heures` : "Relevé en cours…"));

    const list = data.postes.length
      ? el("ul", { class: "cm-list" }, ...data.postes.map(row))
      : el("p", { class: "subtle" }, "Aucun poste.");
    const table = el("section", { class: "card", "aria-label": "Postes du mois" },
      el("header", { class: "oa-col-head" }, el("h3", {}, "Par poste")),
      none ? el("p", { class: "account-status info" }, "Rien de chiffré pour l'instant : ajoute tes abonnements ci-dessous, ou attends le premier relevé de Modal et d'OpenAI.") : null,
      list,
      el("p", { class: "subtle" }, "Limite de dépense de Modal : non exposée par la CLI (à lire sur modal.com/settings). Les dépenses Modal sont celles facturées après crédits."));

    // saisie des montants fixes
    const form = aboForm();
    const cm = input({ type: "number", min: "0", step: "0.01", inputmode: "decimal", "aria-label": "Codemagic du mois en dollars",
      value: (data.postes.find((p) => p.id === "codemagic")?.usd ?? "") });
    const an = input({ type: "number", min: "0", step: "0.01", inputmode: "decimal", "aria-label": "API Anthropic du mois en dollars",
      value: (data.postes.find((p) => p.id === "anthropic")?.usd ?? "") });
    const save = el("button", { onclick: async (e) => {
      const r = await call("couts.config", {
        abonnements: form.rows.filter((x) => x.nom.value.trim() || x.montant.value).map((x) => ({
          nom: x.nom.value.trim(), montant: Number(x.montant.value), devise: x.devise.value.trim().toUpperCase() || "USD" })),
        codemagic: Number(cm.value || 0), anthropic_api: Number(an.value || 0) }, e.currentTarget, "Montants enregistrés.");
      if (r) load();
    } }, "Enregistrer");
    const saisie = el("section", { class: "card cm-col", "aria-label": "Montants saisis" },
      el("header", { class: "oa-col-head" }, el("h3", {}, "Montants à saisir")),
      el("p", { class: "subtle" }, "Abonnements (par mois) puis ce que Codemagic et l'API Anthropic ne donnent pas automatiquement (en dollars, ce mois-ci)."),
      form.list,
      el("button", { class: "small", type: "button", onclick: () => form.add() }, "Ajouter un abonnement"),
      el("label", { class: "cm-field" }, el("span", { class: "subtle" }, "Codemagic ce mois ($)"), cm),
      el("label", { class: "cm-field" }, el("span", { class: "subtle" }, "API Anthropic ce mois ($)"), an),
      el("div", {}, save));

    page.replaceChildren(
      el("div", { class: "home-head" },
        el("div", {}, el("h2", {}, "Coûts du mois"), el("p", { class: "subtle" }, "Abonnements, Modal, API et Codemagic au même endroit.")),
        el("button", { class: "small", onclick: (e) => load(true, e.currentTarget) }, "Actualiser")),
      kpi, el("div", { class: "oa-grid cm-grid" }, table, el("div", { class: "cm-col" }, saisie, smsCard())));
  }

  function smsCard() {
    const url = input({ value: relais.url, type: "url", inputmode: "url", "aria-label": "Adresse de Relais" });
    const num = input({ value: relais.numero, type: "tel", inputmode: "tel", placeholder: "+228 90 12 34 56", "aria-label": "Numéro à prévenir" });
    const key = input({ type: "password", autocapitalize: "off", placeholder: relais.cle ? "Nouvelle clé (rl_app_…)" : "rl_app_…", "aria-label": "Clé d'appli Relais" });
    const refresh = (r) => { if (r) { relais = r; draw(); } };
    return el("section", { class: "card cm-col", "aria-label": "Alertes par SMS" },
      el("header", { class: "oa-col-head" }, el("h3", {}, "Alertes urgentes par SMS"),
        el("span", { class: `badge ${relais.pret ? "cm-on" : "plan"}` }, relais.pret ? "Actif" : "Inactif")),
      el("p", { class: "subtle" }, "Seules les alertes urgentes partent par SMS, via ta passerelle Relais, au plus une fois chacune. Sans clé enregistrée, rien n'est envoyé."),
      el("label", { class: "cm-field" }, el("span", { class: "subtle" }, "Adresse de Relais"), url),
      el("label", { class: "cm-field" }, el("span", { class: "subtle" }, "Numéro à prévenir"), num),
      el("div", {}, el("button", { class: "small", onclick: async (e) =>
        refresh(await call("relais.config", { url: url.value.trim(), numero: num.value.trim() }, e.currentTarget, "Réglages enregistrés.")) }, "Enregistrer")),
      el("label", { class: "cm-field" }, el("span", { class: "subtle" }, relais.cle ? "Clé d'appli : enregistrée" : "Clé d'appli : absente"), key),
      el("div", { class: "oa-form" },
        el("button", { class: "small", onclick: async (e) => {
          if (!key.value.trim()) { toast("Colle d'abord la clé.", { kind: "error" }); return; }
          refresh(await call("relais.cle", { key: key.value }, e.currentTarget, "Clé enregistrée."));
        } }, relais.cle ? "Remplacer la clé" : "Enregistrer la clé"),
        relais.cle ? el("button", { class: "small flat danger", onclick: async (e) =>
          refresh(await call("relais.cle", { key: "" }, e.currentTarget, "Clé effacée.")) }, "Effacer") : null,
        relais.pret ? el("button", { class: "small flat", onclick: async (e) => {
          const r = await call("relais.essai", {}, e.currentTarget);
          if (r) toast(r.message, { kind: r.ok ? "success" : "error" });
        } }, "Envoyer un SMS d'essai") : null));
  }

  clear(page).append(loading("Relevé des coûts…"));
  load();
  return () => { alive = false; };
}
