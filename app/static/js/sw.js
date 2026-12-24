// Service worker : garde les fichiers statiques versionnés (immuables) et une page de secours, /hors-ligne.
// Les pages passent toujours par le réseau ; s'il manque, la page de secours prend leur place et se remplit avec
// la copie de la cave (attente.js). Aucune page contenant des données n'est gardée ici.
// Reçoit aussi les notifications push (référence pwa-push).
importScripts("/static/js/attente.js");

const CACHE = "static-v2";
const SECOURS = "/hors-ligne";
const PATIENCE = 5000; // ms : au fond d'une cave, le téléphone croit souvent avoir du réseau

// Garde la page de secours et ses fichiers. Les fichiers d'abord : jamais une page sans son style.
async function garderSecours() {
  const cache = await caches.open(CACHE);
  const reponse = await fetch(SECOURS, { cache: "no-store" });
  if (!reponse.ok) return;
  const texte = await reponse.clone().text();
  if (texte === (await (await cache.match(SECOURS))?.text())) return;
  const fichiers = new Set(texte.match(/\/static\/[^"\s]+\?v=\w+/g));
  await Promise.all([...fichiers].map(async (f) => (await cache.match(f)) || cache.add(f)));
  await cache.put(SECOURS, reponse);
}

self.addEventListener("install", (event) => {
  event.waitUntil(garderSecours().catch(() => {}).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function fichier(request, versionne) {
  const cache = await caches.open(CACHE);
  const hit = versionne && (await cache.match(request));
  if (hit) return hit;
  try {
    const response = await fetch(request);
    if (versionne && response.ok) cache.put(request, response.clone());
    return response;
  } catch (erreur) {
    // Les polices sont demandées sans version par la feuille de style.
    const garde = await cache.match(request, { ignoreSearch: true });
    if (garde) return garde;
    throw erreur;
  }
}

async function page(event, porte) {
  if (porte) await Attente.effacer().catch(() => {}); // la cave se ferme : sa copie part avec elle
  const copie = await Attente.copie().catch(() => null);
  // Sans copie à montrer, mieux vaut attendre un réseau lent.
  const trop = new Promise((_, non) => copie && setTimeout(() => non(new Error("trop lent")), PATIENCE));
  try {
    const response = await Promise.race([fetch(event.request), trop]);
    if ([502, 503, 504].includes(response.status)) throw new Error("serveur injoignable");
    event.waitUntil(garderSecours().catch(() => {}));
    return response;
  } catch {
    return (await caches.match(SECOURS)) ?? Response.error();
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/static/")) event.respondWith(fichier(request, url.searchParams.has("v")));
  else if (request.mode !== "navigate" || url.pathname === "/cave.xlsx") return;
  else if (url.pathname === SECOURS) event.respondWith(caches.match(SECOURS).then((r) => r ?? fetch(request)));
  else event.respondWith(page(event, url.pathname === "/code"));
});

// Android : le système réveille ceci au retour du réseau, même si l'application est fermée.
self.addEventListener("sync", (event) => {
  if (event.tag !== "gestes") return;
  event.waitUntil(Attente.synchroniser().then(({ reseau }) => {
    if (!reseau) throw new Error("toujours pas de réseau"); // le navigateur réessaiera plus tard
  }));
});

self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  event.waitUntil(
    self.registration.showNotification(data.title || "Notification", {
      body: data.body || "",
      icon: "/static/icons/icon-192.png",
      data: { url: data.url || "/" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.openWindow(event.notification.data.url));
});
