// Moteur local (Atelier) : section de la page Santé. État (joignable, modèle, latence), activation,
// URL, modèle et bouton d'essai ; si rien ne répond, comment installer Atelier. Réservé au
// super-administrateur : la section reste cachée si le serveur ne connaît pas « moteur_local.etat ».
import { clear, el, toast } from "./dom.js";
import { settingRow } from "./pages-util.js";

export function moteurLocalSection(api) {
  const body = el("div", { class: "ml-body" });
  const section = el("section", { class: "card section ml", hidden: true },
    el("div", { class: "page-head" }, el("h3", {}, "Moteur local (Atelier)"),
      el("button", { type: "button", class: "small", onclick: (e) => load(e.currentTarget) }, "Actualiser")),
    body);
  let gone = false;

  function statut(e) {
    if (e.joignable) {
      const detail = [e.modele ? `modèle ${e.modele}` : "", e.latence_ms != null ? `${e.latence_ms} ms` : ""]
        .filter(Boolean).join(" · ");
      return el("p", { class: "ml-statut good", role: "status" }, "Joignable", detail ? el("span", { class: "subtle" }, ` · ${detail}`) : null);
    }
    return el("p", { class: "ml-statut bad", role: "status" }, "Injoignable");
  }

  function vide(e) {
    return el("div", { class: "ml-vide" },
      el("p", { class: "subtle" }, e.erreur || "Aucune réponse."),
      el("p", {}, "Atelier sert des modèles open source derrière une API compatible OpenAI. Pour l'installer sur cette machine :"),
      el("code", { class: "sante-cmd" }, "sudo atelier install"),
      el("code", { class: "sante-cmd" }, "atelier model pull <modèle>"),
      el("p", { class: "subtle" }, "Puis renseigne l'adresse ci-dessous si ce n'est pas celle par défaut."));
  }

  function essai(e) {
    const texte = el("input", { type: "text", autocomplete: "off", autocapitalize: "off", placeholder: "Texte d'essai (facultatif)",
      "aria-label": "Texte d'essai" });
    const sortie = el("pre", { class: "ml-sortie", hidden: true, "aria-live": "polite" });
    const go = el("button", { type: "button", class: "small", disabled: !e.joignable, onclick: async () => {
      go.disabled = true;
      sortie.hidden = true;
      try {
        const r = await api.call("moteur_local.essai", { texte: texte.value });
        if (gone) return;
        sortie.hidden = false;
        sortie.textContent = r.ok ? `${r.reponse}\n(${r.latence_ms} ms)` : `Échec : ${r.erreur}`;
        sortie.classList.toggle("bad", !r.ok);
      } catch (err) {
        toast(err?.message || "Essai impossible.", { kind: "error" });
      } finally { go.disabled = !e.joignable; }
    } }, "Essayer");
    return el("div", { class: "ml-essai" }, el("div", { class: "ml-essai-ligne" }, texte, go), sortie);
  }

  async function render(e) {
    let s = {};
    try { s = (await api.call("settings.get", {})).settings || {}; } catch { /* réglages illisibles : champs vides */ }
    if (gone) return;
    clear(body).append(
      statut(e),
      e.joignable ? null : vide(e),
      el("div", { class: "ml-champs" },
        settingRow(api, s, { path: "moteur_local.actif", type: "bool", label: "Utiliser le moteur local",
          hint: "Pour les petites tâches seulement : message de commit, résumé d'une fiche, secours quand les comptes sont épuisés. Jamais pour Claude Code." }),
        settingRow(api, s, { path: "moteur_local.url", type: "text", label: "Adresse de l'API" }),
        settingRow(api, s, { path: "moteur_local.modele", type: "text", label: "Modèle" }),
        el("p", { class: "subtle" }, e.cle ? "Une clé d'API est enregistrée sur le serveur." : "Sans clé d'API. Si Atelier en exige une, mets-la dans ~/.config/ccs/moteur-local-cle (droits 600).")),
      essai(e));
  }

  async function load(btn) {
    if (btn) btn.disabled = true;
    try {
      const e = await api.call("moteur_local.etat", {});
      if (gone) return;
      await render(e);
      section.hidden = false;
    } catch (err) {
      if (btn) toast(err?.message || "Lecture impossible.", { kind: "error" });
    } finally { if (btn) btn.disabled = false; }
  }

  load(null);
  section.dispose = () => { gone = true; };
  return section;
}
