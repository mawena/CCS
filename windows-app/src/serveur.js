"use strict";
// Adresse du serveur CCS : validation et normalisation (pur, testé sans Electron).
const DEFAUT = "https://ccs.mawena.cloud";

function normaliser(texte) {
  let t = String(texte || "").trim();
  if (!t) return null;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(t)) {
    const local = /^(localhost|127\.|10\.|192\.168\.|100\.64\.)/.test(t);
    t = (local ? "http://" : "https://") + t;
  }
  let u;
  try { u = new URL(t); } catch (e) { return null; }
  if (u.protocol !== "https:" && u.protocol !== "http:") return null;
  if (!u.hostname) return null;
  return u.origin;
}

// Une adresse est « interne » si elle reste sur le serveur configuré (le reste s'ouvre dans le navigateur).
function interne(url, serveur) {
  try { return new URL(url).origin === new URL(serveur).origin; } catch (e) { return false; }
}

module.exports = { DEFAUT, normaliser, interne };
