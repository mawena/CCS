"use strict";
// Réglages et position de la fenêtre, gardés dans un petit fichier JSON.
const fs = require("fs");
const path = require("path");

function lire(fichier, defaut) {
  try { return Object.assign({}, defaut, JSON.parse(fs.readFileSync(fichier, "utf8"))); }
  catch (e) { return Object.assign({}, defaut); }
}

function ecrire(fichier, valeur) {
  fs.mkdirSync(path.dirname(fichier), { recursive: true });
  const tmp = fichier + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify(valeur, null, 2));
  fs.renameSync(tmp, fichier);
}

// Ramène une fenêtre mémorisée dans l'écran (écran débranché depuis).
function visible(b, zones) {
  if (!b || !Number.isFinite(b.x) || !Number.isFinite(b.y)) return false;
  return zones.some((z) => b.x + 80 > z.x && b.x < z.x + z.width - 80 && b.y >= z.y - 10 && b.y < z.y + z.height - 80);
}

module.exports = { lire, ecrire, visible };
