// Bureau distant : noVNC sur un WebSocket créé ici, pour connaître le code de fermeture.
const $ = (id) => document.getElementById(id);
const ecran = $('ecran'), voile = $('voile'), bandeau = $('bandeau');
const panneau = $('panneau'), poignee = $('poignee'), saisie = $('saisie');

const QUALITES = { fluide: [3, 6], equilibre: [6, 2], net: [9, 1] };
const DELAIS = [1, 2, 4, 8, 15, 30];

let RFB, rfb = null, essais = 0, minuteur = null, termine = false, dejaConnecte = false;
let reel = false; // écran de la machine, et non bureau séparé

const lire = (c, d) => { try { return localStorage.getItem('gnome-web.' + c) ?? d; } catch { return d; } };
const ecrire = (c, v) => { try { localStorage.setItem('gnome-web.' + c, v); } catch { /* stockage refusé */ } };
// Adresses relatives : le portail peut être servi sous un sous-dossier (dans CCS, par exemple).
const adresseWs = (chemin) => new URL(chemin, location.href).href.replace(/^http/, 'ws');
let qualite = QUALITES[lire('qualite')] ? lire('qualite') : 'equilibre';

/* ---------- Connexion et reconnexion ---------- */

let actionVoile = null; // geste proposé par le bouton du voile ; par défaut, revenir à la connexion
function montrerVoile(titre, texte = '', bouton = false, action = null) {
  voile.hidden = false;
  $('voile-titre').textContent = titre;
  $('voile-texte').textContent = texte;
  $('voile-rotation').hidden = bouton;
  $('voile-bouton').hidden = !bouton;
  $('voile-bouton').disabled = false;
  $('voile-bouton').textContent = action ? action.libelle : 'Se reconnecter';
  $('voile-retour').hidden = !action;
  actionVoile = action;
  if (bouton) $('voile-bouton').focus();
}

function connecter() {
  clearTimeout(minuteur);
  minuteur = null;
  if (termine) return;
  if (dejaConnecte || essais) $('bandeau-texte').textContent = 'Reconnexion en cours…';
  $('reessayer').hidden = true;
  ecran.replaceChildren();

  const canal = new WebSocket(adresseWs('ws'));
  // Enregistré avant noVNC : notre écouteur reçoit le code de fermeture.
  canal.addEventListener('close', (e) => setTimeout(() => ferme(e.code), 0));
  try {
    rfb = new RFB(ecran, canal);
  } catch (e) {
    console.warn(e);
    canal.close();
    return;
  }
  // Taille demandée au bureau : celle de la fenêtre, agrandie sur un petit écran puis réduite à l'affichage.
  const tailleEcran = rfb._screenSize.bind(rfb), demander = rfb._requestRemoteResize.bind(rfb);
  rfb._requestRemoteResize = () => {
    const t = tailleEcran(), f = facteur();
    // Largeur paire : certaines tailles impaires laissent une bande noire.
    rfb._screenSize = () => ({ w: Math.round(t.w * f / 2) * 2, h: Math.round(t.h * f / 2) * 2 });
    try { demander(); } finally { rfb._screenSize = tailleEcran; }
  };
  rfb.background = '#0e0e10';
  rfb.resizeSession = true;
  rfb.scaleViewport = true; // repli si le serveur refuse de changer de taille
  rfb.focusOnClick = document.activeElement !== saisie;
  appliquerQualite();
  rfb.addEventListener('connect', () => {
    essais = 0;
    dejaConnecte = true;
    voile.hidden = true;
    bandeau.hidden = true;
    if (panneau.hidden && document.activeElement !== saisie) rfb.focus();
    envoyerPresseLocal();
  });
  rfb.addEventListener('clipboard', (e) => presseDistant(e.detail.text));
}

async function ferme(code) {
  rfb = null;
  if (termine) return;
  if (code === 4001) { location.replace('./'); return; }
  if (code === 4000) { sessionTerminee(); return; }
  if (code === 4002 || code === 4003) { ecranIndisponible(code === 4003); return; }
  // Une poignée de main refusée ne donne que 1006 : vérifier que l'on est encore connecté.
  try {
    const r = await fetch('api/moi', { cache: 'no-store' });
    if (r.status === 401) { location.replace('./'); return; }
  } catch { /* machine injoignable : on réessaie */ }
  if (termine) return;
  const delai = DELAIS[Math.min(essais, DELAIS.length - 1)];
  essais += 1;
  if (dejaConnecte) voile.hidden = true;
  else montrerVoile('Connexion au bureau…', 'Le bureau ne répond pas encore.');
  bandeau.hidden = false;
  $('reessayer').hidden = false;
  let reste = delai;
  const tic = () => {
    if (reste <= 0) { connecter(); return; }
    $('bandeau-texte').textContent = `Liaison coupée. Nouvel essai dans ${reste} s.`;
    reste -= 1;
    minuteur = setTimeout(tic, 1000);
  };
  tic();
}

// Écran de la machine verrouillé, ou partage arrêté sur place : rien ne repart sans un geste.
function ecranIndisponible(verrouille) {
  bandeau.hidden = true;
  fermerPanneau(false);
  if (!verrouille) {
    montrerVoile('Écran non partagé', 'Le partage a été arrêté sur la machine, ou sa session n’est pas GNOME.', true,
      { libelle: 'Réessayer', faire: async () => { montrerVoile('Connexion à l’écran…'); connecter(); } });
    return;
  }
  montrerVoile('Écran verrouillé', 'Le déverrouiller le rend aussi visible et utilisable par quiconque se trouve devant la machine.', true,
    { libelle: 'Déverrouiller l’écran', faire: async () => { await verrou('deverrouiller'); montrerVoile('Connexion à l’écran…'); connecter(); } });
}

async function verrou(action) {
  const r = await fetch('api/verrou', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action }),
  });
  if (r.status === 401) { location.replace('./'); return; }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || `Erreur ${r.status}.`);
}
$('verrouiller').addEventListener('click', async () => {
  $('session-erreur').textContent = '';
  try { await verrou('verrouiller'); } catch (e) { $('session-erreur').textContent = 'Verrouillage impossible : ' + e.message; }
});

function sessionTerminee() {
  termine = true;
  clearTimeout(minuteur);
  bandeau.hidden = true;
  fermerPanneau(false);
  fermerClavier();
  poignee.hidden = true;
  $('clavier-rapide').hidden = true;
  couperSon();
  if (rfb) rfb.disconnect();
  ecran.replaceChildren();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  montrerVoile('Session terminée', reel ? 'La session ouverte sur l’écran de la machine a été fermée.' : 'Le bureau et ses applications ont été fermés.', true);
}

async function poster(chemin) {
  const r = await fetch(chemin, { method: 'POST' });
  if (!r.ok && r.status !== 401) {
    const corps = await r.json().catch(() => ({}));
    throw new Error(corps.erreur || `Erreur ${r.status}.`);
  }
}

$('reessayer').addEventListener('click', connecter);
const reveil = () => { if (minuteur && !document.hidden) connecter(); };
window.addEventListener('online', reveil);
document.addEventListener('visibilitychange', reveil);
async function revenir() {
  termine = true;
  await poster('api/deconnexion').catch(() => {});
  location.assign('./');
}
$('voile-retour').addEventListener('click', revenir);
$('voile-bouton').addEventListener('click', async () => {
  if (!actionVoile) { revenir(); return; }
  $('voile-bouton').disabled = true;
  try { await actionVoile.faire(); } catch (e) { $('voile-texte').textContent = e.message; $('voile-bouton').disabled = false; }
});
$('deconnexion').addEventListener('click', async () => {
  try {
    await poster('api/deconnexion');
    termine = true;
    location.replace('./');
  } catch (e) {
    $('session-erreur').textContent = 'Déconnexion impossible : ' + e.message;
  }
});
$('fermer-session').addEventListener('click', () => {
  $('confirmation').returnValue = '';
  $('confirmation').showModal();
});
$('confirmation').addEventListener('close', async () => {
  if ($('confirmation').returnValue !== 'oui') return;
  const b = $('fermer-session');
  b.disabled = true;
  b.textContent = 'Fermeture…';
  try {
    await poster('api/fermer-session');
    if (!termine) sessionTerminee();
  } catch (e) {
    $('session-erreur').textContent = 'Fermeture impossible : ' + e.message;
  }
  b.disabled = false;
  b.textContent = 'Fermer la session';
});

/* ---------- Panneau et poignée ---------- */

function ouvrirPanneau() {
  panneau.hidden = false;
  poignee.setAttribute('aria-expanded', 'true');
  poignee.hidden = true;
  $('fermer-panneau').focus();
  envoyerPresseLocal();
}

function fermerPanneau(rendreFocus = true) {
  if (panneau.hidden) return;
  panneau.hidden = true;
  poignee.hidden = termine;
  poignee.setAttribute('aria-expanded', 'false');
  if (rendreFocus && rfb) rfb.focus();
}

// La poignée se fait glisser verticalement pour ne pas gêner une fenêtre.
let glisse = null, aGlisse = false;
function placer(fraction) {
  const f = Math.min(.92, Math.max(.08, fraction));
  poignee.style.top = `${f * 100}%`;
  $('clavier-rapide').style.top = `calc(${f * 100}% + ${f > .8 ? -84 : 40}px)`;
  return f;
}
placer(parseFloat(lire('poignee', '0.5')) || .5);
poignee.addEventListener('pointerdown', (e) => {
  glisse = e.clientY;
  aGlisse = false;
  poignee.setPointerCapture(e.pointerId);
});
poignee.addEventListener('pointermove', (e) => {
  if (glisse === null || (!aGlisse && Math.abs(e.clientY - glisse) < 8)) return;
  aGlisse = true;
  ecrire('poignee', placer(e.clientY / window.innerHeight));
});
poignee.addEventListener('pointerup', () => { glisse = null; });
poignee.addEventListener('pointercancel', () => { glisse = null; });
poignee.addEventListener('click', () => { if (!aGlisse) ouvrirPanneau(); aGlisse = false; });
$('fermer-panneau').addEventListener('click', () => fermerPanneau());
ecran.addEventListener('pointerdown', () => fermerPanneau(false), true);
// En phase de capture, avant que noVNC n'absorbe les touches.
window.addEventListener('keydown', (e) => {
  // Ctrl+Alt+Q : la lettre Q de la disposition locale ; si Alt change la lettre, sa position (QWERTY ou AZERTY).
  if (e.ctrlKey && e.altKey && !e.shiftKey && document.fullscreenElement
      && (/^[a-z]$/i.test(e.key) ? e.key.toLowerCase() === 'q' : e.code === 'KeyQ' || e.code === 'KeyA')) {
    e.preventDefault();
    e.stopPropagation();
    // Ctrl et Alt sont déjà partis vers le bureau : les y relâcher.
    for (const [m, codes] of [['ctrl', ['ControlLeft', 'ControlRight']], ['alt', ['AltLeft', 'AltRight']]]) {
      for (const c of codes) touche(K[m], c, false);
    }
    document.exitFullscreen().catch(() => {});
  } else if (e.ctrlKey && e.altKey && e.shiftKey && e.code === 'KeyM') {
    e.preventDefault();
    e.stopPropagation();
    if (panneau.hidden) ouvrirPanneau(); else fermerPanneau();
  } else if (e.key === 'Escape' && !panneau.hidden && !document.querySelector('dialog[open]')) {
    e.preventDefault();
    fermerPanneau();
  }
}, true);

/* ---------- Affichage ---------- */

function appliquerQualite() {
  document.querySelectorAll('[data-qualite]').forEach((b) =>
    b.setAttribute('aria-pressed', String(b.dataset.qualite === qualite)));
  if (!rfb) return;
  [rfb.qualityLevel, rfb.compressionLevel] = QUALITES[qualite];
}
document.querySelectorAll('[data-qualite]').forEach((b) => b.addEventListener('click', () => {
  qualite = b.dataset.qualite;
  ecrire('qualite', qualite);
  appliquerQualite();
}));

let taille = ['auto', '1', '1.5', '2'].includes(lire('taille')) ? lire('taille') : 'auto';
const tactile = matchMedia('(pointer: coarse)').matches;
document.body.classList.toggle('tactile', tactile);
function facteur() {
  if (taille !== 'auto') return parseFloat(taille);
  return Math.min(window.innerWidth, window.innerHeight) < 600 ? 1.5 : 1;
}
function appliquerTaille() {
  document.querySelectorAll('[data-taille]').forEach((b) =>
    b.setAttribute('aria-pressed', String(b.dataset.taille === taille)));
}
document.querySelectorAll('[data-taille]').forEach((b) => b.addEventListener('click', () => {
  taille = b.dataset.taille;
  ecrire('taille', taille);
  appliquerTaille();
  rfb?._requestRemoteResize();
}));
appliquerTaille();

const racine = document.documentElement;
// Dans un cadre de même origine (CCS), seule la page du dessus peut capturer Super, Alt+Tab, etc.
const verrouClavier = (() => { try { return (window.top.navigator || navigator).keyboard; } catch { return undefined; } })();
$('plein-aide').hidden = !racine.requestFullscreen || !verrouClavier?.lock;
if (!racine.requestFullscreen) {
  $('plein-ecran').disabled = true;
  $('plein-libelle').textContent = 'Plein écran indisponible ici';
}
$('plein-ecran').addEventListener('click', async () => {
  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else {
      await racine.requestFullscreen();
      // Transmet aussi Super, Alt+Tab, etc. au bureau (Chromium).
      await verrouClavier?.lock?.();
      fermerPanneau();
    }
  } catch (e) { console.warn(e); }
});
document.addEventListener('fullscreenchange', () => {
  const plein = !!document.fullscreenElement;
  $('plein-libelle').textContent = plein ? 'Quitter le plein écran' : 'Plein écran';
  if (!plein) verrouClavier?.unlock?.();
});

/* ---------- Touches ---------- */

const K = {
  retour: 0xff08, tab: 0xff09, entree: 0xff0d, echap: 0xff1b, suppr: 0xffff,
  debut: 0xff50, gauche: 0xff51, haut: 0xff52, droite: 0xff53, bas: 0xff54, fin: 0xff57,
  alt: 0xffe9, ctrl: 0xffe3, super: 0xffeb,
};
const touche = (sym, code, enfoncee) => rfb?.sendKey(sym, code, enfoncee);

document.querySelectorAll('[data-touche]').forEach((b) => b.addEventListener('click', () => {
  switch (b.dataset.touche) {
    case 'super': touche(K.super, 'MetaLeft'); break;
    case 'echap': touche(K.echap, 'Escape'); break;
    case 'tab': touche(K.tab, 'Tab'); break;
    case 'alt-tab':
      touche(K.alt, 'AltLeft', true);
      touche(K.tab, 'Tab');
      touche(K.alt, 'AltLeft', false);
      break;
  }
  fermerPanneau();
}));

const CODES = {
  echap: 'Escape', tab: 'Tab', super: 'MetaLeft', gauche: 'ArrowLeft', haut: 'ArrowUp', bas: 'ArrowDown',
  droite: 'ArrowRight', ctrl: 'ControlLeft', alt: 'AltLeft',
};
// Ctrl et Alt restent enfoncés jusqu'à la frappe suivante.
const modifs = new Set();
function frapper(sym, code) {
  for (const m of modifs) touche(K[m], CODES[m], true);
  touche(sym, code);
  for (const m of modifs) touche(K[m], CODES[m], false);
  modifs.clear();
  document.querySelectorAll('[data-modif]').forEach((b) => b.setAttribute('aria-pressed', 'false'));
}
// Garder le focus sur le champ caché : sinon le clavier du téléphone se ferme.
$('touches').addEventListener('pointerdown', (e) => { if (e.target.id !== 'clavier-ferme') e.preventDefault(); });
$('touches').addEventListener('mousedown', (e) => { if (e.target.id !== 'clavier-ferme') e.preventDefault(); });
document.querySelectorAll('[data-frappe]').forEach((b) =>
  b.addEventListener('click', () => frapper(K[b.dataset.frappe], CODES[b.dataset.frappe])));
document.querySelectorAll('[data-modif]').forEach((b) => b.addEventListener('click', () => {
  const m = b.dataset.modif;
  if (!modifs.delete(m)) modifs.add(m);
  b.setAttribute('aria-pressed', String(modifs.has(m)));
}));

/* ---------- Clavier virtuel ---------- */
// Un champ caché rempli de caractères de garde : on compare avant/après pour en
// déduire les effacements et les caractères saisis (accents et correction compris).

const GARDE = '_'.repeat(100);
let ancien = [], compose = false;

function reinitialiser() {
  saisie.value = GARDE;
  saisie.setSelectionRange(GARDE.length, GARDE.length);
  ancien = Array.from(GARDE);
}

// Latin-1 : keysym identique au code ; au-delà, keysym Unicode X11.
const keysym = (c) => {
  if (c === '\n') return K.entree;
  if (c === '\t') return K.tab;
  const u = c.codePointAt(0);
  return u >= 0x20 && u <= 0xff ? u : 0x01000000 | u;
};

saisie.addEventListener('input', () => {
  const neuf = Array.from(saisie.value);
  let i = 0;
  while (i < ancien.length && i < neuf.length && ancien[i] === neuf[i]) i += 1;
  for (let n = ancien.length - i; n > 0; n -= 1) frapper(K.retour, 'Backspace');
  for (const c of neuf.slice(i)) frapper(keysym(modifs.size ? c.toLowerCase() : c));
  ancien = neuf;
  if (!compose && (neuf.length < 20 || neuf.length > 300)) reinitialiser();
});
saisie.addEventListener('compositionstart', () => { compose = true; });
saisie.addEventListener('compositionend', () => { compose = false; });
const SPECIALES = {
  Escape: K.echap, Tab: K.tab, Delete: K.suppr, Home: K.debut, End: K.fin,
  ArrowLeft: K.gauche, ArrowUp: K.haut, ArrowRight: K.droite, ArrowDown: K.bas,
};
saisie.addEventListener('keydown', (e) => {
  if (!SPECIALES[e.key]) return;
  e.preventDefault();
  e.stopPropagation();
  frapper(SPECIALES[e.key], e.code || e.key);
});

// Clavier ouvert : la barre de touches se pose au-dessus, et le bureau remonte pour garder
// visible l'endroit touché en dernier.
let dernierY = 0;
ecran.addEventListener('pointerdown', (e) => {
  dernierY = e.clientY - ecran.getBoundingClientRect().top;
  placerClavier();
}, true);
function placerClavier() {
  const v = window.visualViewport;
  const barre = $('touches');
  if (!v || barre.hidden) { ecran.style.transform = ''; return; }
  const bas = v.offsetTop + v.height;
  barre.style.top = `${bas - barre.offsetHeight}px`;
  const visible = v.height - barre.offsetHeight;
  const cache = ecran.offsetHeight - visible;
  const decalage = cache > 20 ? Math.min(cache, Math.max(0, dernierY - visible * .6)) - v.offsetTop : 0;
  ecran.style.transform = decalage ? `translateY(${-decalage}px)` : '';
}
window.visualViewport?.addEventListener('resize', placerClavier);
window.visualViewport?.addEventListener('scroll', placerClavier);
saisie.addEventListener('focus', () => {
  if (rfb) rfb.focusOnClick = false; // toucher l'écran ne doit pas fermer le clavier
  $('touches').hidden = false;
  $('clavier-rapide').hidden = true;
  placerClavier();
});
saisie.addEventListener('blur', () => {
  if (rfb) rfb.focusOnClick = true;
  $('touches').hidden = true;
  $('clavier-rapide').hidden = termine;
  modifs.clear();
  document.querySelectorAll('[data-modif]').forEach((b) => b.setAttribute('aria-pressed', 'false'));
  placerClavier();
});
function fermerClavier() { saisie.blur(); }
function ouvrirClavier() {
  fermerPanneau(false);
  reinitialiser();
  saisie.focus({ preventScroll: true });
}
$('clavier').addEventListener('click', ouvrirClavier);
$('clavier-rapide').addEventListener('click', ouvrirClavier);
$('clavier-ferme').addEventListener('click', () => { fermerClavier(); rfb?.focus(); });

/* ---------- Presse-papiers ---------- */

const zone = $('presse');
let synchro = false, dernier = null;

function etatPresse(texte) {
  $('presse-etat').textContent = texte;
}

function majSynchro(active) {
  synchro = active;
  $('presse-activer').hidden = active || !navigator.clipboard?.readText;
  etatPresse(active
    ? 'Synchronisation automatique active dans les deux sens.'
    : 'Synchronisation automatique inactive : utilisez la zone ci-dessous.');
}

async function envoyerPresseLocal() {
  if (!synchro || !rfb || !document.hasFocus()) return;
  try {
    const texte = await navigator.clipboard.readText();
    if (texte && texte !== dernier) {
      dernier = texte;
      zone.value = texte;
      rfb.clipboardPasteFrom(texte);
    }
  } catch { /* refus ou page sans focus */ }
}

async function presseDistant(texte) {
  dernier = texte;
  zone.value = texte;
  try {
    await navigator.clipboard.writeText(texte);
  } catch {
    etatPresse('Texte copié dans le bureau : bouton « Copier » pour le récupérer ici.');
  }
}

majSynchro(false);
// La permission « clipboard-read » n'existe que sur Chromium : ailleurs, mode manuel.
navigator.permissions?.query({ name: 'clipboard-read' }).then((p) => {
  majSynchro(p.state === 'granted');
  p.onchange = () => majSynchro(p.state === 'granted');
}).catch(() => {});
$('presse-activer').addEventListener('click', async () => {
  try {
    await navigator.clipboard.readText();
    majSynchro(true);
    envoyerPresseLocal();
  } catch {
    etatPresse('Le navigateur a refusé l’accès : utilisez la zone ci-dessous.');
  }
});
$('presse-envoyer').addEventListener('click', () => {
  if (!rfb) { etatPresse('Bureau non connecté.'); return; }
  dernier = zone.value;
  rfb.clipboardPasteFrom(zone.value);
  etatPresse('Envoyé : collez dans le bureau avec Ctrl+V.');
});
$('presse-copier').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(zone.value);
    etatPresse('Copié sur cet appareil.');
  } catch {
    zone.select();
    etatPresse('Texte sélectionné : copiez-le avec le menu du navigateur.');
  }
});
window.addEventListener('focus', envoyerPresseLocal);
ecran.addEventListener('pointerenter', envoyerPresseLocal);

/* ---------- Son ---------- */
// PCM 16 bits reçu par WebSocket et joué par un AudioWorklet (statique/son.js).
let audio = null, canalSon = null, sonVoulu = lire('son') === 'oui', essaiSon = null, essaisSon = 0;

function etatSon(texte = '') {
  $('son').setAttribute('aria-pressed', String(sonVoulu));
  $('son-libelle').textContent = sonVoulu ? 'Couper le son' : 'Activer le son';
  $('son-etat').textContent = texte;
}

function couperSon() {
  clearTimeout(essaiSon);
  essaiSon = null;
  canalSon?.close();
  audio?.close();
  canalSon = audio = null;
}

// À appeler pendant un geste : les navigateurs refusent le son sinon.
async function lancerSon() {
  if (audio || !sonVoulu || termine) return;
  if (!window.AudioWorkletNode) { etatSon('Ce navigateur ne permet pas le son.'); return; }
  const leger = qualite === 'fluide';
  const contexte = audio = new AudioContext({ sampleRate: leger ? 24000 : 48000, latencyHint: 'interactive' });
  contexte.resume();
  try {
    await contexte.audioWorklet.addModule('statique/son.js');
  } catch (e) {
    console.warn(e);
    if (audio === contexte) couperSon();
    etatSon('Le son n’a pas pu démarrer.');
    return;
  }
  if (audio !== contexte) return;
  const noeud = new AudioWorkletNode(contexte, 'lecteur', {
    numberOfInputs: 0, outputChannelCount: [2], processorOptions: { voies: leger ? 1 : 2 },
  });
  noeud.connect(contexte.destination);
  const canal = canalSon = new WebSocket(adresseWs('son' + (leger ? '?debit=leger' : '')));
  canal.binaryType = 'arraybuffer';
  canal.onmessage = (e) => { essaisSon = 0; noeud.port.postMessage(e.data, [e.data]); };
  canal.onopen = () => etatSon('Son activé.');
  canal.onclose = (e) => {
    if (canalSon !== canal) return;
    couperSon();
    if (e.code === 4000 || e.code === 4001 || essaisSon >= 5) { etatSon('Son interrompu.'); return; }
    essaisSon += 1;
    etatSon('Son interrompu, nouvel essai…');
    essaiSon = setTimeout(() => { essaiSon = null; lancerSon(); }, 3000);
  };
}
$('son').addEventListener('click', () => {
  sonVoulu = !sonVoulu;
  essaisSon = 0;
  ecrire('son', sonVoulu ? 'oui' : 'non');
  couperSon();
  etatSon();
  lancerSon();
});
etatSon();
const geste = () => {
  if (audio?.state === 'suspended' || audio?.state === 'interrupted') audio.resume();
  else if (sonVoulu && !$('section-son').hidden && !essaiSon) lancerSon();
};
window.addEventListener('pointerup', geste, true);
window.addEventListener('keydown', geste, true);

/* ---------- Fichiers ---------- */

let tailleMax = Infinity, fichiersPermis = false;
const lisible = (n) => {
  const u = ['o', 'Ko', 'Mo', 'Go'];
  let i = 0;
  while (n >= 1000 && i < 3) { n /= 1000; i += 1; }
  return `${n.toLocaleString('fr-FR', { maximumFractionDigits: i ? 1 : 0 })} ${u[i]}`;
};
const creer = (balise, classe, texte) => {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  if (texte !== undefined) e.textContent = texte;
  return e;
};

let file = Promise.resolve();
function envoyerFichiers(liste) {
  if (!fichiersPermis) return;
  for (const f of liste) {
    const ligne = creer('div', 'envoi'), nom = creer('span', 'nom', f.name), etat = creer('span', 'discret', 'En attente');
    const barre = creer('progress'), stop = creer('button', 'bouton carre', '✕');
    stop.type = 'button';
    stop.setAttribute('aria-label', `Annuler l’envoi de ${f.name}`);
    barre.max = 1; barre.value = 0;
    ligne.append(nom, stop, barre, etat);
    $('envois').append(ligne);
    $('envois').hidden = false;
    let xhr = null, annule = false;
    const retirer = () => { ligne.remove(); $('envois').hidden = !$('envois').childElementCount; };
    stop.addEventListener('click', () => { annule = true; xhr?.abort(); retirer(); });
    file = file.then(() => new Promise((suite) => {
      if (annule) { suite(); return; }
      const fin = (texte, ok) => {
        etat.textContent = texte;
        ligne.classList.toggle('echec', !ok);
        barre.hidden = true;
        if (ok) setTimeout(retirer, 6000);
        suite();
      };
      if (f.size > tailleMax) { fin(`Trop gros : ${lisible(tailleMax)} au plus.`, false); return; }
      xhr = new XMLHttpRequest();
      xhr.open('POST', `api/fichiers?chemin=@&nom=${encodeURIComponent(f.name)}`);
      xhr.setRequestHeader('Content-Type', 'application/octet-stream');
      xhr.upload.onprogress = (e) => {
        if (!e.lengthComputable || !e.total) return;
        barre.value = e.loaded / e.total;
        etat.textContent = `${lisible(e.loaded)} sur ${lisible(e.total)}`;
      };
      xhr.onload = () => {
        let r = {};
        try { r = JSON.parse(xhr.responseText); } catch { /* réponse du mandataire */ }
        if (xhr.status === 200) fin(`Reçu dans ${r.dossier}${r.nom !== f.name ? ` sous le nom ${r.nom}` : ''}.`, true);
        else fin(r.erreur || `Échec de l’envoi (erreur ${xhr.status}).`, false);
      };
      xhr.onerror = () => fin('Liaison coupée pendant l’envoi.', false);
      xhr.onabort = () => suite();
      xhr.send(f);
    }));
  }
}
$('fichiers-envoyer').addEventListener('click', () => $('fichiers-choix').click());
$('fichiers-choix').addEventListener('change', (e) => {
  envoyerFichiers([...e.target.files]);
  e.target.value = '';
  fermerPanneau(false);
});
const porteFichiers = (e) => fichiersPermis && !termine && e.dataTransfer?.types.includes('Files');
window.addEventListener('dragenter', (e) => { if (porteFichiers(e)) { e.preventDefault(); $('depot').hidden = false; } });
window.addEventListener('dragover', (e) => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); });
$('depot').addEventListener('dragleave', () => { $('depot').hidden = true; });
window.addEventListener('drop', (e) => {
  if (!e.dataTransfer?.types.includes('Files')) return;
  e.preventDefault();
  $('depot').hidden = true;
  // Un dossier déposé n'a pas de contenu lisible ici.
  const elements = [...e.dataTransfer.items].filter((i) => i.kind === 'file' && !i.webkitGetAsEntry?.()?.isDirectory);
  envoyerFichiers(elements.map((i) => i.getAsFile()).filter(Boolean));
});

const explorateur = $('explorateur');
let demande = 0;
async function parcourir(chemin) {
  const numero = ++demande;
  $('explorateur-etat').textContent = 'Lecture du dossier…';
  let r, d;
  try {
    r = await fetch(`api/fichiers?chemin=${encodeURIComponent(chemin)}`, { cache: 'no-store' });
    d = await r.json();
  } catch { d = { erreur: 'Impossible de joindre la machine.' }; }
  if (numero !== demande) return;
  if (r?.status === 401) { location.replace('./'); return; }
  if (d.erreur) { $('explorateur-etat').textContent = d.erreur; return; }
  const fil = $('fil'), morceaux = d.chemin ? d.chemin.split('/') : [];
  fil.replaceChildren();
  ['Dossier personnel', ...morceaux].forEach((m, i) => {
    if (i) fil.append(creer('span', 'discret', '/'));
    const b = creer('button', '', m);
    b.type = 'button';
    if (i === morceaux.length) b.setAttribute('aria-current', 'page');
    b.addEventListener('click', () => parcourir(morceaux.slice(0, i).join('/')));
    fil.append(b);
  });
  $('entrees').replaceChildren(...d.entrees.map((e) => {
    const complet = [...morceaux, e.nom].join('/'), li = creer('li');
    const lien = `api/fichiers/contenu?chemin=${encodeURIComponent(complet)}`;
    const infos = e.dossier ? 'Dossier' : `${lisible(e.taille)} · ${new Date(e.date * 1000).toLocaleDateString('fr-FR')}`;
    const principal = creer(e.dossier ? 'button' : 'a', 'entree');
    principal.append(creer('span', 'nom', e.nom), creer('span', 'discret', infos));
    li.append(principal);
    if (e.dossier) {
      principal.type = 'button';
      principal.addEventListener('click', () => parcourir(complet));
      const zip = creer('a', 'bouton', 'Zip');
      zip.href = lien;
      zip.download = `${e.nom}.zip`;
      zip.setAttribute('aria-label', `Télécharger le dossier ${e.nom} en zip`);
      li.append(zip);
    } else {
      principal.href = lien;
      principal.download = e.nom;
    }
    return li;
  }));
  $('explorateur-etat').textContent = d.tronque ? `Seuls les ${d.entrees.length} premiers éléments sont affichés.`
    : d.entrees.length ? '' : 'Ce dossier est vide.';
}
$('fichiers-recuperer').addEventListener('click', () => {
  fermerPanneau(false);
  explorateur.showModal();
  parcourir('@');
});
$('explorateur-fermer').addEventListener('click', () => explorateur.close());

/* ---------- Double authentification ---------- */

const da = $('double-auth');
let actionDa = 'activer';
function etatSecurite({ politique, active }) {
  $('section-securite').hidden = politique === 'non';
  $('securite-etat').textContent = active
    ? 'Un code à 6 chiffres est demandé à chaque connexion.'
    : 'Votre compte n’est protégé que par son mot de passe.';
  actionDa = active ? 'retirer' : 'activer';
  $('securite').hidden = active && politique === 'obligatoire';
  $('securite').textContent = active ? 'Retirer la double authentification' : 'Activer la double authentification';
}
async function posterDa(action, code = '') {
  const r = await fetch('api/double-auth', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, code }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.erreur || `Erreur ${r.status}.`);
  return d;
}
$('securite').addEventListener('click', async () => {
  $('da-form').hidden = false;
  $('da-secours').hidden = true;
  $('da-code').value = $('da-erreur').textContent = '';
  $('da-configurer').hidden = actionDa === 'retirer';
  try {
    if (actionDa === 'activer') {
      const d = await posterDa('preparer');
      $('da-qr').src = d.qr;
      $('da-lien').href = d.adresse;
      $('da-cle').textContent = d.secret.replace(/(.{4})(?=.)/g, '$1 ');
    }
    fermerPanneau(false);
    da.showModal();
  } catch (e) { $('securite-etat').textContent = e.message; }
});
$('da-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('da-valider').disabled = true;
  $('da-erreur').textContent = '';
  try {
    const d = await posterDa(actionDa, $('da-code').value);
    etatSecurite({ politique: 'facultative', active: actionDa === 'activer' });
    if (d.secours) {
      $('da-codes').textContent = d.secours.join('\n');
      $('da-form').hidden = true;
      $('da-secours').hidden = false;
    } else da.close();
  } catch (err) { $('da-erreur').textContent = err.message; }
  $('da-valider').disabled = false;
});
$('da-annuler').addEventListener('click', () => da.close());
$('da-fin').addEventListener('click', () => da.close());

/* ---------- Démarrage ---------- */

fetch('api/moi', { cache: 'no-store' }).then(async (r) => {
  if (r.status === 401) { location.replace('./'); return; }
  const moi = await r.json();
  tailleMax = moi.taille_max;
  reel = Boolean(moi.reel);
  if (reel) { // la définition est celle de l'écran, et la session se ferme sur place
    for (const id of ['taille-titre', 'tailles', 'fermer-session']) $(id).hidden = true;
    $('verrouiller').hidden = false;
    $('deconnexion').textContent = 'Se déconnecter (l’écran n’est plus partagé)';
  }
  fichiersPermis = moi.fichiers;
  $('section-fichiers').hidden = !moi.fichiers;
  $('section-son').hidden = !moi.son;
  etatSecurite(moi.double_auth);
  $('qui').textContent = moi.nom && moi.nom !== moi.utilisateur ? `${moi.nom} (${moi.utilisateur})` : moi.utilisateur;
}).catch(() => {});
fetch('api/info').then((r) => r.json()).then((i) => { document.title = `Bureau · ${i.machine}`; }).catch(() => {});

try {
  ({ default: RFB } = await import('../novnc/core/rfb.js'));
  connecter();
} catch (e) {
  console.error(e);
  montrerVoile('Affichage indisponible', 'Le composant noVNC n’a pas pu être chargé. Vérifiez que le paquet novnc est installé sur la machine.', true);
  $('voile-bouton').textContent = 'Retour à la connexion';
}
