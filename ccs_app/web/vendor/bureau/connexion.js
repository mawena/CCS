'use strict';
// Page de connexion. Seul le nom d'utilisateur est mémorisé, jamais le mot de passe.
const $ = (id) => document.getElementById(id);
const CLE = 'gnome-web.utilisateur';
const form = $('formulaire'), utilisateur = $('utilisateur'), mdp = $('mot-de-passe');
const bouton = $('ouvrir'), erreur = $('erreur'), etat = $('etat');
let occupe = false, minuteurs = [], decompte = null;

const lire = () => { try { return localStorage.getItem(CLE) || ''; } catch { return ''; } };
const ecrire = (v) => { try { localStorage.setItem(CLE, v); } catch { /* stockage refusé */ } };
// Écran choisi, retenu par machine : dans CCS, plusieurs machines partagent la même origine.
const CLE_ECRAN = 'gnome-web.ecran:' + location.pathname;
const ecranVoulu = () => ($('choix-ecran').hidden ? 'bureau' : form.elements.ecran.value);

function horloge() {
  const d = new Date();
  $('horloge').textContent = d.toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
    + ' · ' + d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

function avatar() {
  const lettre = utilisateur.value.trim().charAt(0);
  $('avatar-lettre').textContent = lettre;
  $('avatar-lettre').hidden = !lettre;
  $('avatar-icone').toggleAttribute('hidden', !!lettre);
}

function chargement(actif) {
  occupe = actif;
  minuteurs.forEach(clearTimeout);
  minuteurs = [];
  utilisateur.readOnly = mdp.readOnly = actif;
  bouton.disabled = actif;
  $('rotation').hidden = !actif;
  $('libelle').textContent = actif ? 'Démarrage du bureau…' : 'Ouvrir le bureau';
  form.setAttribute('aria-busy', String(actif));
  etat.textContent = actif ? 'Vérification du compte, puis ouverture de la session.' : '';
  if (actif) {
    minuteurs.push(setTimeout(() => { etat.textContent = 'Le premier démarrage peut prendre jusqu’à 30 secondes.'; }, 5000));
    minuteurs.push(setTimeout(() => { etat.textContent = 'Toujours en cours, merci de patienter…'; }, 25000));
  }
}

function patienter(secondes, message) {
  clearInterval(decompte);
  const fin = Date.now() + secondes * 1000;
  bouton.disabled = true;
  erreur.textContent = message;
  const tic = () => {
    const reste = Math.ceil((fin - Date.now()) / 1000);
    if (reste <= 0) {
      clearInterval(decompte);
      decompte = null;
      bouton.disabled = false;
      $('libelle').textContent = 'Ouvrir le bureau';
      erreur.textContent = '';
      etat.textContent = 'Vous pouvez réessayer.';
      return;
    }
    const m = Math.floor(reste / 60), s = reste % 60;
    $('libelle').textContent = 'Réessayer dans ' + (m ? `${m} min ${String(s).padStart(2, '0')} s` : `${s} s`);
  };
  tic();
  decompte = setInterval(tic, 500);
}

async function envoyer(ev) {
  ev.preventDefault();
  if (occupe || decompte) return;
  const nom = utilisateur.value.trim();
  erreur.textContent = '';
  if (!nom || !mdp.value) {
    erreur.textContent = 'Saisissez votre nom d’utilisateur et votre mot de passe.';
    (nom ? mdp : utilisateur).focus();
    return;
  }
  ecrire(nom);
  try { localStorage.setItem(CLE_ECRAN, ecranVoulu()); } catch { /* stockage refusé */ }
  chargement(true);
  let reponse;
  try {
    reponse = await fetch('api/connexion', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ utilisateur: nom, mot_de_passe: mdp.value, ecran: ecranVoulu() }),
      signal: AbortSignal.timeout ? AbortSignal.timeout(90000) : undefined,
    });
  } catch {
    chargement(false);
    erreur.textContent = 'Impossible de joindre la machine. Vérifiez le réseau puis réessayez.';
    return;
  }
  let corps = {};
  try { corps = await reponse.json(); } catch { /* réponse sans JSON */ }
  if (reponse.ok && corps.etape) {
    chargement(false);
    mdp.value = '';
    demanderCode(corps);
    return;
  }
  if (reponse.ok && corps.ok) {
    etat.textContent = 'Bureau prêt, affichage…';
    mdp.value = '';
    location.assign('bureau');
    return;
  }
  chargement(false);
  const message = corps.erreur || `La connexion a échoué (erreur ${reponse.status}).`;
  if (reponse.status === 429) {
    patienter(parseInt(reponse.headers.get('Retry-After'), 10) || 60, message);
    return;
  }
  erreur.textContent = message;
  if (reponse.status === 401) { mdp.value = ''; mdp.focus(); }
}

/* ---------- Double authentification ---------- */
const formCode = $('formulaire-code'), code = $('code');
let jeton = null, envoiCode = false;

function demanderCode(e) {
  jeton = e.jeton;
  form.hidden = true;
  formCode.hidden = false;
  const configurer = e.etape === 'configurer';
  $('configurer').hidden = !configurer;
  if (configurer) {
    $('qr').src = e.qr;
    $('cle').textContent = e.secret.replace(/(.{4})(?=.)/g, '$1 ');
    $('lien-appli').href = e.adresse;
  }
  $('code-aide').textContent = configurer
    ? 'Saisissez le code affiché par l’application pour confirmer.'
    : 'Affiché par votre application d’authentification. Un code de secours convient aussi.';
  code.inputMode = configurer ? 'numeric' : 'text';
  code.value = '';
  $('erreur-code').textContent = '';
  if (configurer) formCode.scrollIntoView({ block: 'start' }); else code.focus();
}

function retourConnexion(message = '') {
  jeton = null;
  formCode.hidden = true;
  form.hidden = false;
  erreur.textContent = message;
  mdp.focus();
}

async function envoyerCode(ev) {
  ev?.preventDefault();
  if (envoiCode || !jeton) return;
  if (!code.value.trim()) { $('erreur-code').textContent = 'Saisissez le code.'; code.focus(); return; }
  const charge = (oui) => {
    envoiCode = oui;
    $('valider').disabled = $('annuler').disabled = code.readOnly = oui;
    $('rotation-code').hidden = !oui;
    $('libelle-code').textContent = oui ? 'Démarrage du bureau…' : 'Valider';
  };
  $('erreur-code').textContent = '';
  charge(true);
  let r, corps = {};
  try {
    r = await fetch('api/code', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jeton, code: code.value }),
    });
    corps = await r.json().catch(() => ({}));
  } catch {
    charge(false);
    $('erreur-code').textContent = 'Impossible de joindre la machine. Vérifiez le réseau puis réessayez.';
    return;
  }
  if (r.ok && corps.secours) {
    formCode.hidden = true;
    $('codes-secours').textContent = corps.secours.join('\n');
    $('secours').hidden = false;
    $('secours-titre').focus();
    return;
  }
  if (r.ok) { location.assign('bureau'); return; }
  charge(false);
  const message = corps.erreur || `La vérification a échoué (erreur ${r.status}).`;
  if (r.status === 410 || r.status >= 500 || r.status === 409) { retourConnexion(message); return; }
  $('erreur-code').textContent = message;
  code.value = '';
  code.focus();
}
formCode.addEventListener('submit', envoyerCode);
code.addEventListener('input', () => { if (/^\d{6}$/.test(code.value.replace(/\s/g, ''))) envoyerCode(); });
$('annuler').addEventListener('click', () => retourConnexion());
$('copier-secours').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('codes-secours').textContent);
    $('copier-secours').textContent = 'Copiés';
  } catch { getSelection().selectAllChildren($('codes-secours')); }
});

form.addEventListener('submit', envoyer);
utilisateur.addEventListener('input', avatar);
$('voir').addEventListener('click', () => {
  const visible = mdp.type === 'password';
  mdp.type = visible ? 'text' : 'password';
  $('voir').setAttribute('aria-pressed', String(visible));
  mdp.focus();
});
for (const type of ['keydown', 'keyup', 'mousedown']) {
  document.addEventListener(type, (e) => {
    if (e.getModifierState) $('maj').hidden = !e.getModifierState('CapsLock');
  });
}
// Retour arrière du navigateur : ne pas rester bloqué sur « Démarrage… ».
window.addEventListener('pageshow', (e) => { if (e.persisted) chargement(false); });

utilisateur.value = lire();
avatar();
bouton.disabled = false;
(utilisateur.value ? mdp : utilisateur).focus();
horloge();
setInterval(horloge, 10000);

fetch('api/info').then((r) => (r.ok ? r.json() : Promise.reject())).then((i) => {
  $('machine').textContent = i.machine;
  $('systeme').textContent = i.systeme;
  $('choix-ecran').hidden = !i.ecran_reel;
  try { if (localStorage.getItem(CLE_ECRAN) === 'reel') form.elements.ecran.value = 'reel'; } catch { /* stockage refusé */ }
  document.title = `Connexion · ${i.machine}`;
}).catch(() => { $('systeme').textContent = 'Informations de la machine indisponibles'; });
