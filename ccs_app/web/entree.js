// Pilotage à distance du clavier et de la souris d'un PC (sous-onglets Clavier et Souris de
// l'onglet Réseau) : choix de la machine cible et envoi des événements par le pont.
// `input.list` → { devices: [{ device, label, system, keyboard, mouse, raw, age }] } ;
// `input.send { target, events: [...] }` (voir clavier.js et souris.js pour les événements).
// La machine choisie est commune aux deux sous-onglets et retenue dans le navigateur.
import { clear, el, toast } from "./dom.js";

export const CIBLE_CLE = "ccs.entree.cible";
export const VIDE = "Aucune machine pilotable : sur le PC, installez ccs-desktop et ajoutez ce serveur dans les paramètres de CCS";
const REFRESH_MS = 15_000;

// Machines qui acceptent ce type d'entrée (`keyboard` ou `mouse`), dans l'ordre de leur nom.
export function machinesPour(devices, kind) {
  return (devices || [])
    .filter((d) => d && d.device && (kind ? d[kind] !== false : true))
    .sort((a, b) => String(a.label || a.device).localeCompare(String(b.label || b.device), "fr"));
}

// Cible à garder : celle retenue si elle est encore là, sinon la première de la liste.
export function cibleValide(machines, retenue) {
  if (machines.some((m) => m.device === retenue)) return retenue;
  return machines[0]?.device || "";
}

function lire(cle) { try { return localStorage.getItem(cle) || ""; } catch { return ""; } }
function ecrire(cle, val) { try { localStorage.setItem(cle, val); } catch { /* navigation privée */ } }

// Sélecteur de machine + envoi. `kind` : "keyboard", "mouse" ou null (les deux).
// Renvoie { box, send(events, vers), target(), machine(), ready(), start() → nettoyage }.
export function createCible(api, kind, { onChange } = {}) {
  const select = el("select", { "aria-label": "Machine pilotée" });
  const etat = el("p", { class: "subtle entree-vide", role: "status" });
  const box = el("div", { class: "entree-cible" },
    el("label", { class: "field" }, "Machine", select), etat);
  let machines = [];
  let cible = "";
  let timer = null;
  let alive = true;
  let derniereErreur = 0;

  select.addEventListener("change", () => {
    cible = select.value;
    ecrire(CIBLE_CLE, cible);
    if (onChange) onChange(cible);
  });

  function dessiner() {
    clear(select);
    for (const m of machines) {
      const age = Number(m.age) > 120 ? " (inactive)" : "";
      select.append(el("option", { value: m.device }, `${m.label || m.device}${age}`));
    }
    select.value = cible;
    select.disabled = machines.length < 2;
    select.hidden = machines.length === 0;
    box.classList.toggle("empty-target", machines.length === 0);
    etat.textContent = machines.length ? "" : VIDE;
    if (onChange) onChange(cible);
  }

  async function charger() {
    try {
      const r = await api.call("input.list");
      if (!alive) return;
      machines = machinesPour(r?.devices, kind);
      cible = cibleValide(machines, cible || lire(CIBLE_CLE));
      dessiner();
    } catch (e) {
      if (!alive) return;
      machines = [];
      cible = "";
      dessiner();
      etat.textContent = `Machines indisponibles : ${e.message || e}`;
    }
  }

  // Envoi sans attendre : une erreur s'affiche au plus une fois toutes les 3 s.
  // `vers` : machine figée par l'appelant (pilotage), sinon celle choisie.
  async function send(events, vers = cible) {
    if (!vers || !events?.length) return false;
    try {
      await api.call("input.send", { target: vers, events });
      return true;
    } catch (e) {
      const now = Date.now();
      if (now - derniereErreur > 3000) { derniereErreur = now; toast(`Envoi impossible : ${e.message || e}`, { kind: "error" }); }
      return false;
    }
  }

  function start() {
    charger();
    timer = setInterval(charger, REFRESH_MS);
    return () => { alive = false; clearInterval(timer); };
  }

  return { box, send, start, target: () => cible, machine: () => machines.find((m) => m.device === cible) || null, ready: () => Boolean(cible) };
}
