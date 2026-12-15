"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { normaliser, interne, DEFAUT } = require("../src/serveur");
const etat = require("../src/etat");
const fs = require("fs"); const os = require("os"); const path = require("path");

test("normaliser ajoute https et retire le chemin", () => {
  assert.strictEqual(normaliser("ccs.mawena.cloud"), "https://ccs.mawena.cloud");
  assert.strictEqual(normaliser("  https://ccs.mawena.cloud/api/x  "), "https://ccs.mawena.cloud");
  assert.strictEqual(normaliser("100.64.0.1:8080"), "http://100.64.0.1:8080");
  assert.strictEqual(normaliser("localhost:3000"), "http://localhost:3000");
});
test("normaliser refuse le vide et les autres protocoles", () => {
  for (const v of ["", "   ", null, "ftp://x.fr", "file:///c:/a", "javascript:alert(1)", "http://"]) assert.strictEqual(normaliser(v), null, String(v));
});
test("interne compare les origines", () => {
  assert.ok(interne("https://ccs.mawena.cloud/a?b", DEFAUT));
  assert.ok(!interne("https://ccs.mawena.cloud.evil.fr/", DEFAUT));
  assert.ok(!interne("http://ccs.mawena.cloud/", DEFAUT));
  assert.ok(!interne("n'importe quoi", DEFAUT));
});
test("etat : aller-retour, défaut si fichier absent ou cassé", () => {
  const d = fs.mkdtempSync(path.join(os.tmpdir(), "ccs-"));
  const f = path.join(d, "sous", "r.json");
  assert.deepStrictEqual(etat.lire(f, { a: 1 }), { a: 1 });
  etat.ecrire(f, { a: 2, b: 3 });
  assert.deepStrictEqual(etat.lire(f, { a: 1 }), { a: 2, b: 3 });
  fs.writeFileSync(f, "{cassé");
  assert.deepStrictEqual(etat.lire(f, { a: 1 }), { a: 1 });
});
test("visible rejette une fenêtre hors des écrans", () => {
  const z = [{ x: 0, y: 0, width: 1920, height: 1080 }];
  assert.ok(etat.visible({ x: 100, y: 100 }, z));
  assert.ok(!etat.visible({ x: 3000, y: 100 }, z));
  assert.ok(!etat.visible(null, z));
});
