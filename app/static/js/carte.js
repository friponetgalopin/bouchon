// Carte des vins : imprimer, et remettre une case que le serveur n'a pas enregistrée.
document.addEventListener("alpine:init", () => {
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
