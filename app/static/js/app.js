// Utilitaires globaux + composants Alpine.
// Build CSP d'Alpine : les attributs x-* ne contiennent que des noms de propriétés ou de méthodes ;
// toute logique vit ici, dans des composants nommés (Alpine.data). Pas de hx-on, pas de onclick.

document.addEventListener("alpine:init", () => {
  // Toast : window.dispatchEvent(new CustomEvent("toast", { detail: "Enregistré" }))
  // ou, côté serveur, l'en-tête HX-Trigger: {"toast": "Enregistré"} (htmx range alors le texte dans detail.value)
  Alpine.data("toast", () => ({
    message: "",
    timer: null,
    init() {
      const attendu = sessionStorage.getItem("toast");
      sessionStorage.removeItem("toast");
      if (attendu) this.show({ detail: attendu });
    },
    show(event) {
      this.message = event.detail.value ?? event.detail;
      this.$el.hidePopover();
      this.$el.showPopover(); // rouvert à chaque message pour repasser au-dessus de la fenêtre
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.$el.hidePopover(), 3500);
    },
  }));

  // Fenêtre partagée (fiche, formulaire) : s'ouvre dès que le serveur la remplit.
  Alpine.data("fenetre", () => ({
    init() {
      this.$el.addEventListener("htmx:afterSwap", (event) => {
        if (event.detail.target.id !== "fenetre-contenu") return;
        if (!this.$el.open) this.$el.showModal();
        event.detail.target.scrollTop = 0;
      });
    },
    fermer() {
      this.$root.close();
    },
    // Un toucher à côté ferme la fiche, mais jamais un formulaire en cours de saisie.
    fond(event) {
      if (event.target === this.$root && !this.$root.querySelector("[data-saisie]")) this.fermer();
    },
  }));
});

// Erreurs HTMX → toast (le serveur renvoie un texte court pour les requêtes HTMX en erreur).
const toast = (message) => window.dispatchEvent(new CustomEvent("toast", { detail: message }));
document.addEventListener("htmx:responseError", (e) => toast(e.detail.xhr.responseText || "Erreur"));
// Message à montrer après un changement de page (en-tête HX-Trigger avec HX-Redirect).
document.addEventListener("toast-suivant", (e) => sessionStorage.setItem("toast", e.detail.value));
document.addEventListener("htmx:sendError", () => toast("Pas de connexion. Vérifie ton réseau, puis réessaie."));

// PWA : service worker (HTTPS ou localhost uniquement).
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
  navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).catch(() => {});
}
