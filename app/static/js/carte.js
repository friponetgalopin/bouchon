// Carte des vins : envoyer ou copier le lien, imprimer, et remettre une case que le serveur n'a pas enregistrée.
document.addEventListener("alpine:init", () => {
  const dire = (message) => window.dispatchEvent(new CustomEvent("toast", { detail: message }));

  Alpine.data("lienCarte", () => ({
    envoiPossible: Boolean(navigator.share),
    envoyer() {
      const { value: url, dataset } = this.$refs.lien;
      navigator.share({ title: dataset.titre, url }).catch((e) => {
        if (e.name !== "AbortError") this.copier();
      });
    },
    async copier() {
      try {
        await navigator.clipboard.writeText(this.$refs.lien.value);
        dire("Lien copié");
      } catch {
        this.$refs.lien.select();
        dire("Copie refusée par le navigateur. Le lien est sélectionné, à copier à la main.");
      }
    },
  }));

  Alpine.data("feuille", () => ({
    imprimer() {
      window.print();
    },
  }));
});

for (const echec of ["htmx:sendError", "htmx:responseError"]) {
  document.addEventListener(echec, ({ detail }) => {
    if (detail.elt.matches("[data-bascule]")) detail.elt.checked = !detail.elt.checked;
  });
}
