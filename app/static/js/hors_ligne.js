// Sur toutes les pages : tient la copie de la cave à jour, envoie les gestes en attente, et prend le relais quand
// un geste fait en ligne n'aboutit pas. Le stockage est dans attente.js, l'écran sans réseau dans cave_sans_reseau.js.

const horsLigne = {
  cave: null, // la cave dont ce téléphone a une copie
  secours: () => Boolean(horsLigne.cave && navigator.serviceWorker?.controller),
  jour: () => new Date().toLocaleDateString("sv"), // AAAA-MM-JJ, à l'heure du téléphone
  toast: (message) => window.dispatchEvent(new CustomEvent("toast", { detail: message })),

  async noter(geste) {
    await Attente.noter({ cave: horsLigne.cave, cle: crypto.randomUUID(), jour: horsLigne.jour(), ...geste });
    navigator.storage?.persist?.(); // demande au navigateur de ne pas faire le ménage ici
    const sw = await navigator.serviceWorker?.getRegistration();
    await sw?.sync?.register("gestes").catch(() => {});
  },

  async synchroniser() {
    const envoi = await Attente.synchroniser();
    const copie = await Attente.copie();
    horsLigne.cave = copie?.cave ?? null;
    if (envoi.envoyes) {
      const fait = envoi.envoyes > 1 ? `${envoi.envoyes} mouvements reportés dans ta cave` : "Mouvement reporté dans ta cave";
      horsLigne.toast(fait + (envoi.perdues ? ". Une place choisie était déjà vide : vérifie tes casiers." : ""));
      document.body.dispatchEvent(new CustomEvent("cave-maj", { bubbles: true }));
    }
    window.dispatchEvent(new CustomEvent("cave-gardee", { detail: { ...envoi, copie } }));
    horsLigne.signaler();
  },

  // Un geste refusé ou encore en attente se voit depuis toutes les pages.
  async signaler() {
    const page = document.querySelector(".entete + main");
    document.querySelector("#en-attente")?.remove();
    const miens = (await Attente.gestes()).filter((g) => g.cave === horsLigne.cave && !g.annule);
    if (!page || !miens.length) return;
    const refuses = miens.filter((g) => g.refus).length;
    const n = refuses || miens.length;
    const bandeau = document.createElement("p");
    bandeau.id = "en-attente";
    bandeau.className = `bandeau attente-bandeau ${refuses ? "bandeau-erreur" : "bandeau-alerte"}`;
    const texte = document.createElement("span");
    texte.textContent = `${n} mouvement${n > 1 ? "s" : ""} ${refuses ? "sans réseau à revoir" : "à reporter"}`;
    const lien = document.createElement("a");
    lien.href = "/hors-ligne";
    lien.textContent = "Voir";
    bandeau.append(texte, lien);
    page.before(bandeau);
  },
};

const GESTE = /^\/vins\/(\d+)\/(boire|ajouter)$/;

// Chaque Boire ou Ajouter fait en ligne porte déjà sa clé : si la réponse se perd, le renvoi garde la même.
document.addEventListener("htmx:configRequest", (e) => {
  // Un repas sort plusieurs vins d'un coup : la clé reste sur le bouton jusqu'à la réponse, réessayer ne compte rien deux fois.
  if (e.detail.path === "/repas/sortir" && crypto.randomUUID) {
    e.detail.headers["X-Geste"] = e.detail.elt.dataset.geste ||= crypto.randomUUID();
  }
  if (!GESTE.test(e.detail.path) || !crypto.randomUUID) return;
  e.detail.headers["X-Geste"] = crypto.randomUUID();
  e.detail.timeout = 10000;
});

// En capture : passe avant le message « réessaie » d'app.js, qui ferait boire deux fois la même bouteille.
function coupure(e) {
  const { requestConfig, elt } = e.detail;
  const [, vin, geste] = requestConfig.path.match(GESTE) ?? [];
  const cle = requestConfig.headers["X-Geste"];
  if (!horsLigne.cave) return;
  if (geste && cle) {
    e.stopPropagation();
    const commentaire = requestConfig.parameters.commentaire ?? "";
    const nom = document.querySelector("#vin h1")?.textContent ?? elt.closest("li")?.querySelector(".liste-nom > span")?.textContent ?? "";
    horsLigne.noter({ cle, geste, vin: Number(vin), commentaire, nom: nom.trim(), tente: true }).then(
      () => {
        const message = `Une bouteille ${geste === "boire" ? "bue" : "ajoutée"}, à reporter au retour du réseau`;
        if (!horsLigne.secours()) return horsLigne.toast(message);
        sessionStorage.setItem("toast", message);
        location.assign(`/hors-ligne#vin-${vin}`);
      },
      () => horsLigne.toast("Pas de réseau, et ce téléphone n'a pas pu garder ce mouvement. Refais-le une fois remonté."),
    );
  } else if (requestConfig.verb === "get" && horsLigne.secours() && !document.querySelector("dialog[open] [data-saisie]")) {
    e.stopPropagation();
    const q = requestConfig.parameters.q ?? "";
    location.assign(requestConfig.path === "/partials/vins/nouveau" ? "/hors-ligne#nouveau" : `/hors-ligne?q=${encodeURIComponent(q)}`);
  }
}
document.addEventListener("htmx:sendError", coupure, true);
document.addEventListener("htmx:timeout", coupure, true);

// Après un changement réussi en ligne, la copie suit.
document.addEventListener("htmx:afterRequest", (e) => {
  if (e.detail.xhr.status) delete e.detail.elt.dataset.geste;
  if (e.detail.successful && e.detail.requestConfig.verb !== "get" && !e.detail.requestConfig.path.startsWith("/partials/")) {
    horsLigne.synchroniser().catch(() => {});
  }
});

// Verrouiller : les gestes partent d'abord. Sans réseau, la cave resterait ouverte : le dire plutôt que le laisser croire.
document.addEventListener("submit", async (e) => {
  if (e.target.getAttribute("action") !== "/verrouiller") return;
  e.preventDefault();
  const reseau = await Attente.synchroniser().then((r) => r.reseau, () => true);
  if (!reseau) return horsLigne.toast("Pas de réseau : la cave reste ouverte. Referme-la une fois remonté.");
  await Attente.effacer().catch(() => {});
  e.target.submit();
});

// PWA : service worker (HTTPS ou localhost uniquement).
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
  navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).catch(() => {});
}

if (location.pathname === "/code") {
  Attente.effacer().catch(() => {});
} else {
  Attente.copie().then((copie) => (horsLigne.cave = copie?.cave ?? null)).catch(() => {});
  const essayer = () => horsLigne.synchroniser().catch(() => {});
  document.addEventListener("DOMContentLoaded", essayer);
  window.addEventListener("online", essayer);
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && essayer());
}

// Profil : la date de la copie et l'installation sur l'écran d'accueil.
let invitation = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  invitation = e;
  window.dispatchEvent(new CustomEvent("installable"));
});

document.addEventListener("alpine:init", () => {
  Alpine.data("telephone", () => ({
    date: "",
    bouton: Boolean(invitation),
    ios: /iPhone|iPad/.test(navigator.userAgent) && !navigator.standalone,
    init() {
      this.dater();
    },
    get utile() {
      return Boolean(this.date || this.bouton || this.ios);
    },
    async dater() {
      const copie = await Attente.copie().catch(() => null);
      this.date = copie ? `Gardée sur cet appareil, à jour ${horsLigne.quand(copie.le)}` : "";
    },
    proposer() {
      this.bouton = true;
    },
    async installer() {
      invitation.prompt();
      const { outcome } = await invitation.userChoice;
      this.bouton = outcome !== "accepted";
    },
  }));
});

horsLigne.quand = (le) => {
  const d = new Date(le);
  const heure = d.toLocaleTimeString("fr", { hour: "2-digit", minute: "2-digit" });
  const jour = d.toDateString() === new Date().toDateString() ? "aujourd'hui" : `le ${d.toLocaleDateString("fr", { day: "numeric", month: "long" })}`;
  return `${jour} à ${heure}`;
};
