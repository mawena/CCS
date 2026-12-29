// Service worker : la charpente reste disponible hors ligne (la page affiche alors
// « reconnexion »). L'API n'est jamais mise en cache.
// Le serveur remplace ce nom par « ccs-<empreinte des fichiers web> » (server/web.py).
const CACHE = "ccs-dev";
const SHELL = ["/", "/style.css", "/chat.css", "/sessions.css", "/pages.css", "/viewer.css", "/select-menu.css", "/select-menu.js",
  "/app.js", "/api.js", "/dom.js", "/login.js", "/views.js", "/accueil.js", "/home.js", "/sessions.js", "/chat.js", "/offline-store.js", "/offline-view.js",
  "/files.js", "/files-manage.js", "/viewer.js", "/chat-gallery.js", "/files-thumbs.js", "/search-all.js", "/fanout.js", "/journal.js", "/project-marks.js", "/quota.js", "/quota-badge.js", "/files-browser.js", "/roadmap.js", "/terminal.js", "/analysis.js", "/analysis-costs.js", "/settings.js", "/git.js",
  "/chat-changes.js", "/chat-complete.js", "/chat-context.js", "/chat-diff.js", "/chat-history.js", "/chat-links.js", "/chat-rich.js", "/chat-message.js", "/chat-quote.js", "/chat-saved.js", "/chat-tags.js", "/chat-works.js",
  "/chat-search.js", "/voice.js",
  "/project.js", "/install.js", "/machines.js", "/sessions-conv.js", "/sessions-new.js", "/sessions-manage.js", "/sessions-order.js", "/progress.js", "/sessions-tree.js",
  "/pages-util.js", "/pages-health.js", "/pages-entretien.js", "/pages-connections.js",
  "/pages-openai.js", "/pages-couts.js", "/pages-tasks.js", "/pages-phone.js", "/pages-fallback.js", "/chat-templates.js", "/calcul.js", "/reseau.js", "/reseau-onglets.js", "/bureaux.js", "/temporaire.js", "/reseau-inscrire.js", "/market.js", "/sante.js", "/moteur-local.js", "/son.js",
  "/entree.js", "/clavier.js", "/souris.js", "/pilotage.js", "/root.js", "/coffre.js", "/projets.js", "/icons.js", "/palette.js",
  "/jarvis.js", "/premiers-pas.js",
  "/vendor/xterm/xterm.js", "/vendor/xterm/xterm.css", "/vendor/xterm/addon-fit.js",
  "/icons/ccs.svg", "/manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")
      || url.pathname.startsWith("/partage/") || url.pathname.startsWith("/bureau/")) return;
  // réseau d'abord (toujours la dernière version), cache si hors ligne
  e.respondWith(fetch(e.request)
    .then((r) => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return r; })
    .catch(() => caches.match(e.request).then((r) => r || caches.match("/"))));
});
