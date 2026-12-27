// Prise en main : montre l'étape en cours de _guide.html, entoure ce qu'il faut toucher, et avance quand c'est fait.
// Le cookie « guide » porte le numéro de l'étape, posé à 0 par le serveur, puis « fait ».
document.addEventListener("DOMContentLoaded", () => {
  const guide = document.querySelector("#guide");
  const fenetre = document.querySelector("#fenetre");
  const etapes = [...guide.querySelectorAll("li")];
  const place = document.createComment("guide");
  guide.before(place);
  const lu = document.cookie.match(/(?:^|; )guide=(\d+)/);
  if (!lu) return;
  let n = Math.min(Number(lu[1]), etapes.length - 1);

  const retenir = (valeur) => {
    document.cookie = `guide=${valeur}; path=/; max-age=31536000; samesite=lax`;
  };
  const ici = (i) => new RegExp(etapes[i].dataset.page).test(location.pathname + location.search);

  // Entoure la cible, si elle est à l'écran ; sinon propose de revenir là où elle est.
  function viser(defiler) {
    const { cible } = etapes[n].dataset;
    const vue = cible ? document.querySelector(cible) : null;
    if (!vue?.classList.contains("guide-cible")) {
      document.querySelector(".guide-cible")?.classList.remove("guide-cible");
      vue?.classList.add("guide-cible");
      if (vue && defiler) vue.scrollIntoView({ block: "center" });
    }
    const reprendre = etapes[n].querySelector("[data-reprendre]");
    if (reprendre) reprendre.hidden = ici(n) && Boolean(vue);
  }

  function montrer(i) {
    n = i;
    etapes.forEach((etape, j) => (etape.hidden = j !== n));
    const fin = n === etapes.length - 1;
    retenir(fin ? "fait" : n);
    guide.querySelector("#guide-compte").textContent = fin ? "" : `${n + 1} sur ${etapes.length - 1}`;
    if (fin) guide.querySelector("#guide-arret").textContent = "Rester dans la cave garnie";
    viser(!fenetre.open);
  }

  // Une fenêtre ouverte rend la page derrière intouchable : le guide y entre, et en ressort avec elle.
  function suivre() {
    if (fenetre.open && guide.parentElement !== fenetre) fenetre.prepend(guide);
    const { fait } = etapes[n].dataset;
    if (fait && fenetre.open && fenetre.querySelector(fait)) montrer(n + 1);
    else viser(false);
  }

  document.body.classList.add("guidee");
  guide.hidden = false;
  const suivante = etapes[n + 1]?.dataset.page;
  if (suivante && ici(n + 1) && !(etapes[n].dataset.page && ici(n))) n += 1;
  else if (etapes[n].dataset.sinon) n = Number(etapes[n].dataset.sinon);
  montrer(n);

  const vigie = new MutationObserver(suivre);
  vigie.observe(fenetre, { childList: true, subtree: true, attributes: true, attributeFilter: ["open"] });
  fenetre.addEventListener("close", () => {
    place.after(guide);
    if (etapes[n].dataset.sinon) montrer(Number(etapes[n].dataset.sinon));
    else viser(false);
  });
  guide.querySelector("#guide-arret").addEventListener("click", () => {
    vigie.disconnect();
    retenir("fait");
    document.querySelector(".guide-cible")?.classList.remove("guide-cible");
    document.body.classList.remove("guidee");
    guide.remove();
  });
});
