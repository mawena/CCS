// Réglages > Secours quand Claude est plein (phase 73) : chaîne ordonnée des fournisseurs pris
// d'office quand aucun compte n'est libre (IA gratuites d'abord, API payante en dernier).
// Pont : fallback.state / fallback.set / fallback.clear / fallback.key / fallback.reset, qui renvoient tous l'état
// complet. La clé collée n'est jamais réaffichée ni gardée dans la page.
import { clear, el, toast } from "./dom.js";
import { busy } from "./pages-util.js";
import { svgIcon } from "./icons.js";

const STATES = { pret: ["Prêt", "done"], epuise: ["Épuisé", "waiting"], sans_cle: ["Sans clé", "failed"] };

function hhmm(ts) {
  return new Date(ts * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function stateLabel(link) {
  const [text] = STATES[link.state] || STATES.sans_cle;
  return link.state === "epuise" && link.until ? `${text} jusqu'à ${hhmm(link.until)}` : text;
}

export function fallbackGroup(api) {
  const list = el("div", { class: "fallback-chain" });
  const result = el("p", { class: "form-error", role: "status" });
  const box = el("section", { class: "card flat settings-group" }, el("h2", {}, "Secours quand Claude est plein"),
    el("p", { class: "subtle" }, "Quand aucun compte n'est libre, la conversation continue sur le premier maillon prêt, "
      + "dans cet ordre, puis revient à l'abonnement dès qu'un compte se libère. Liste vide : secours désactivé."),
    list, result);

  // appel au pont puis nouvel affichage ; message d'erreur sous la liste
  async function call(method, params, done) {
    result.textContent = "";
    try {
      render(await api.call(method, params));
      if (done) toast(done, { kind: "success" });
    } catch (e) { result.textContent = e.message; }
  }

  function render(st) {
    const chain = st.chain.map((l) => l.link);
    const save = (next, done) => call("fallback.set", { chain: next }, done);
    const rows = st.chain.map((link, i) => {
      const [, kind] = STATES[link.state] || STATES.sans_cle;
      const move = (to) => { const next = chain.slice(); next.splice(to, 0, next.splice(i, 1)[0]); return next; };
      const row = el("div", { class: "row fallback-link" },
        el("span", { class: "chip" }, String(i + 1)),
        el("span", { class: "grow" }, el("strong", {}, link.label),
          el("span", { class: "subtle" }, link.free ? " · gratuit" : " · facturé")),
        el("span", { class: `pill ${kind}` }, stateLabel(link)),
        el("button", { class: "small", disabled: i === 0, "aria-label": `Monter ${link.label}`, title: "Monter",
          onclick: (e) => busy(e.currentTarget, () => save(move(i - 1))) }, svgIcon("arrow-up", { size: 16 })),
        el("button", { class: "small", disabled: i === chain.length - 1, "aria-label": `Descendre ${link.label}`, title: "Descendre",
          onclick: (e) => busy(e.currentTarget, () => save(move(i + 1))) }, svgIcon("arrow-down", { size: 16 })),
        el("button", { class: "small", "aria-label": `Retirer ${link.label}`,
          onclick: (e) => busy(e.currentTarget, () => save(chain.filter((n) => n !== link.link), "Maillon retiré.")) }, "Retirer"));
      const extra = [];
      if (link.state === "epuise") {
        extra.push(el("button", { class: "small", onclick: (e) => busy(e.currentTarget,
          () => call("fallback.clear", { name: link.name }, "Remis à prêt.")) }, "Remettre à prêt"));
      }
      if (link.state === "sans_cle" && link.free) {
        const input = el("input", { type: "password", placeholder: "Clé", autocomplete: "off", autocapitalize: "off",
          spellcheck: "false", "aria-label": `Clé de ${link.label}` });
        extra.push(input, el("button", { class: "small primary", onclick: (e) => busy(e.currentTarget, async () => {
          const key = input.value.trim();
          if (!key) { result.textContent = "Colle la clé."; return; }
          await call("fallback.key", { name: link.name, key }, "Clé enregistrée.");
          input.value = "";
        }) }, "Enregistrer la clé"));
        if (link.key_url) {
          extra.push(el("a", { class: "button small", href: link.key_url, target: "_blank", rel: "noopener noreferrer" },
            "Créer une clé"));
        }
      }
      return extra.length ? el("div", {}, row, el("div", { class: "row" }, ...extra)) : row;
    });
    const free = st.choices.filter((c) => !chain.includes(c.name));
    const pick = el("select", { "aria-label": "Fournisseur à ajouter" },
      ...free.map((c) => el("option", { value: c.name }, `${c.label}${c.free ? " (gratuit)" : " (facturé)"}`)));
    const add = el("button", { class: "small", disabled: !free.length, onclick: (e) => busy(e.currentTarget,
      () => save([...chain, pick.value], "Maillon ajouté.")) }, "Ajouter");
    clear(list).append(...(rows.length ? rows : [el("p", { class: "subtle" }, "Secours désactivé.")]));
    if (free.length) list.append(el("div", { class: "row" }, pick, add));
    // ordre recommandé : toutes les IA gratuites, de la plus performante à la moins performante
    const rec = st.recommended || [];
    if (rec.length && chain.join() !== rec.join()) {
      list.append(el("div", { class: "row" }, el("button", { class: "small", onclick: (e) => busy(e.currentTarget,
        () => call("fallback.reset", {}, "Ordre recommandé rétabli.")) }, "Ordre recommandé"),
        el("span", { class: "subtle" }, "Toutes les IA gratuites, de la plus performante à la moins performante, puis l'API.")));
    }
  }

  call("fallback.state", {});
  return box;
}
