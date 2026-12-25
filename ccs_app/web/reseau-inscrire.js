// Accord pour un nouveau PC : le paquet ccs-desktop affiche un QR code et un code court ; ici, un
// appareil déjà connecté compare le code puis valide (`network.register`, mesh_join.py côté PC).
import { confirmSheet, toast } from "./dom.js";

const CLE = /^[A-Za-z0-9:_-]{8,200}$/;

// Même règle que `mesh_join.short_code` : les 8 derniers signes, « 7F3K-92QD ».
export function codeCourt(cle) {
  const t = String(cle || "").replace(/[^A-Za-z0-9]/g, "").slice(-8).toUpperCase();
  return t.length === 8 ? `${t.slice(0, 4)}-${t.slice(4)}` : t;
}

export async function proposerInscription(api, cle) {
  if (!CLE.test(cle)) { toast("Lien d'inscription invalide.", { kind: "error" }); return false; }
  const ok = await confirmSheet({
    title: "Ajouter ce PC au réseau ?", confirm: "Ajouter",
    body: `Vérifie que le PC affiche bien le code ${codeCourt(cle)}. Il pourra joindre tous tes appareils et recevra tes comptes Claude, tes clés et ta connexion Codex : `
      + "refuse si tu n'es pas en train de l'installer toi-même.",
  });
  if (!ok) return false;
  try {
    const r = await api.call("network.register", { key: cle });
    toast(`${r.name} ajouté au réseau.`, { kind: "success" });
    return true;
  } catch (e) {
    toast(`${e.message} Si le code a changé sur le PC, scanne le nouveau.`, { kind: "error" });
    return false;
  }
}
