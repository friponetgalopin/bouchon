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

  // Envoyer ou copier ce que porte x-ref="source" : un champ (le lien de la carte) ou un texte (le code de la cave).
  Alpine.data("partage", () => ({
    envoiPossible: Boolean(navigator.share),
    envoyer() {
      const { value: url = location.origin, dataset } = this.$refs.source;
      navigator.share({ title: dataset.titre, text: dataset.texte, url }).catch((e) => {
        if (e.name !== "AbortError") this.copier();
      });
    },
    async copier() {
      const { source } = this.$refs;
      const { quoi } = source.dataset;
      try {
        await navigator.clipboard.writeText(source.value ?? source.textContent);
        toast(`${quoi} copié`);
      } catch {
        if (source.select) source.select();
        else getSelection().selectAllChildren(source);
        toast(`Copie refusée par le navigateur. ${quoi} sélectionné, à copier à la main.`);
      }
    },
  }));

  // Fenêtre partagée (fiche, formulaire) : s'ouvre dès que le serveur la remplit.
  Alpine.data("fenetre", () => ({
    perimee: false,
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
    // Fermée par le serveur, avec un message qu'un rechargement effacerait.
    terminer() {
      this.perimee = false;
      this.fermer();
    },
    // Une cave qui débute change de page en page : elle se recharge une fois la fenêtre fermée, pour montrer la suite.
    remplie() {
      this.perimee ||= Boolean(document.querySelector("[data-cave-vide], [data-etape]"));
    },
    fermee() {
      if (this.perimee) location.reload();
    },
    // Un toucher à côté ferme la fiche, mais jamais un formulaire en cours de saisie.
    fond(event) {
      if (event.target === this.$root && !this.$root.querySelector("[data-saisie]")) this.fermer();
    },
  }));
});

// Un vin connu touché remplit la fiche ; « Annuler » est le même bouton, avec ce qui était écrit avant.
document.addEventListener("click", (event) => {
  const bouton = event.target.closest("[data-connu]");
  if (!bouton) return;
  const { elements } = bouton.form;
  const vin = JSON.parse(bouton.dataset.connu);
  const avant = {};
  for (const [champ, valeur] of Object.entries(vin)) {
    if (!elements[champ]) continue;
    avant[champ] = elements[champ].value;
    elements[champ].value = valeur;
  }
  if (vin.cuvee) elements.cuvee.closest("details").open = true; // ce qui vient d'être rempli se voit
  const annulable = "choix" in bouton.dataset;
  const zone = bouton.closest("#connus");
  zone.replaceChildren();
  if (annulable) {
    const fait = document.getElementById("connu-choisi").content.cloneNode(true);
    fait.querySelector("button").dataset.connu = JSON.stringify(avant);
    zone.append(fait);
  }
  elements[annulable ? "millesime" : "domaine"].focus();
  elements.millesime.dispatchEvent(new Event("input", { bubbles: true })); // recalcule « D'après l'appellation »
});

// « Voir les vins » referme « Filtrer et trier » ; la liste, dessous, suit déjà chaque choix.
document.addEventListener("click", (event) => {
  const tiroir = event.target.closest("[data-refermer]")?.closest("details.tiroir");
  if (!tiroir) return;
  tiroir.open = false;
  tiroir.querySelector("summary").focus();
});

// Autres bouteilles : une catégorie touchée s'écrit dans « Ce que c'est ».
document.addEventListener("click", (event) => {
  const bouton = event.target.closest("[data-genre]");
  if (bouton) bouton.form.elements.genre.value = bouton.textContent;
});

// Erreurs HTMX → toast (le serveur renvoie un texte court pour les requêtes HTMX en erreur).
const toast = (message) => window.dispatchEvent(new CustomEvent("toast", { detail: message }));
document.addEventListener("htmx:responseError", (e) => toast(e.detail.xhr.responseText || "Erreur"));
// Message à montrer après un changement de page (en-tête HX-Trigger avec HX-Redirect).
document.addEventListener("toast-suivant", (e) => sessionStorage.setItem("toast", e.detail.value));
document.addEventListener("htmx:sendError", () => toast("Pas de réseau. Réessayer une fois la connexion revenue."));
