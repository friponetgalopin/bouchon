// L'écran sans réseau : la copie de la cave, corrigée des gestes en attente. Aucune requête ici, sauf « Réessayer ».
// Le lieu vient du # (#vin-12, #nouveau, #cave), sinon de l'adresse demandée quand le réseau a manqué (/vins/12).

const cle = (texte) => (texte ?? "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim().replace(/\s+/g, " ");
const bouteilles = (n) => `${n} bouteille${n > 1 ? "s" : ""}`;
const DELTA = { boire: -1, ajouter: 1 };

// Les bouteilles encore en place après les gestes en attente. Même règle que casiers.ajuster : sans place choisie,
// une bouteille à ranger part la première, sinon la dernière rangée (le plus grand id).
function ranger(w, gestes) {
  let places = w.places ?? [], libres = w.a_ranger ?? 0;
  for (const g of gestes) {
    if (g.vin !== w.id || g.refus) continue;
    if (g.geste === "ajouter") libres += 1;
    else if (places.some((p) => p.id === g.place)) places = places.filter((p) => p.id !== g.place);
    else if (libres > 0) libres -= 1;
    else places = places.filter((p) => p.id !== Math.max(...places.map((x) => x.id)));
  }
  return { places, libres };
}

// « Mur du fond B4, B5, Caisse (6) », comme casiers.dire.
function dire(places) {
  const comptes = new Map();
  for (const p of places) comptes.set(p.place, { ...p, n: (comptes.get(p.place)?.n ?? 0) + 1 });
  let precedent = null;
  return [...comptes.values()].map((p) => {
    const mot = p.nom === precedent ? p.place.replace(`${p.nom} `, "") : p.place;
    precedent = p.nom;
    return mot + (p.n > 1 ? ` (${p.n})` : "");
  }).join(", ");
}

document.addEventListener("alpine:init", () => {
  Alpine.data("sansReseau", () => ({
    copie: null,
    gestes: [],
    pret: false,
    enLigne: false,
    essai: false,
    lieu: "#cave",
    q: new URLSearchParams(location.search).get("q") ?? "",
    commentaire: "",
    place: null, // choisie à l'écran ; null : celle que l'appli libérerait d'elle-même
    fait: "",
    erreurs: {},
    connu: "",

    async init() {
      this.situer();
      await this.relire();
      // « online » ne se déclenche pas toujours, surtout quand le téléphone se croyait déjà connecté.
      setInterval(() => document.visibilityState === "visible" && !this.enLigne && this.essayer(), 20000);
    },
    situer() {
      const vin = location.pathname.match(/^\/vins\/(\d+)$/);
      this.lieu = location.hash || (vin ? `#vin-${vin[1]}` : "#cave");
      this.fait = this.commentaire = this.connu = "";
      this.erreurs = {};
      this.place = null;
      window.scrollTo(0, 0);
    },
    async relire() {
      this.copie = (await Attente.copie().catch(() => null)) ?? null;
      const tous = await Attente.gestes().catch(() => []);
      this.gestes = tous.filter((g) => g.cave === this.copie?.cave && !g.annule);
      this.pret = true;
    },
    // Après chaque synchronisation, réussie ou non (hors_ligne.js).
    async actualiser(event) {
      this.enLigne = event.detail.reseau;
      await this.relire();
    },
    async essayer() {
      this.essai = true;
      await horsLigne.synchroniser().catch(() => {});
      this.essai = false;
    },

    // ——— état du réseau ———
    get horsReseau() { return !this.enLigne; },
    get classeReseau() { return this.enLigne ? "revenu" : ""; },
    get etatReseau() {
      if (this.enLigne) return this.copie && !this.aFile ? "Réseau revenu, ta cave est à jour" : "Réseau revenu";
      if (!this.copie) return "Sans réseau";
      const d = new Date(this.copie.le);
      const heure = d.toLocaleTimeString("fr", { hour: "2-digit", minute: "2-digit" });
      const jour = d.toLocaleDateString("fr", { day: "numeric", month: "long" });
      return `Sans réseau, copie ${d.toDateString() === new Date().toDateString() ? `de ${heure}` : `du ${jour}`}`;
    },
    get retour() { return this.lieu.startsWith("#vin-") ? `/vins/${this.lieu.slice(5)}` : "/"; },
    get sansCopie() { return this.pret && !this.copie; },
    get aCopie() { return Boolean(this.copie); },

    // ——— la liste ———
    get surListe() { return !this.vin && !this.surNouveau; },
    get vins() {
      return (this.copie?.vins ?? []).map((w) => {
        const delta = this.gestes.reduce((n, g) => n + (g.vin === w.id && !g.refus ? DELTA[g.geste] : 0), 0);
        const stock = Math.max(0, w.quantite + delta);
        return {
          ...w,
          stock,
          domaine: w.domaine || "Domaine à compléter",
          millesime: w.millesime ?? "",
          suite: w.cuvee ? `– ${w.cuvee}` : "",
          lien: `#vin-${w.id}`,
          urgence: ["passe", "vite"].includes(w.classe) ? "urgent" : "",
          cherche: cle([w.domaine, w.cuvee, w.appellation, w.region, w.couleur, w.millesime, w.notes].join(" ")),
        };
      });
    },
    get groupes() {
      const mots = cle(this.q).split(" ");
      const groupes = new Map();
      for (const w of this.vins) {
        if (!mots.every((m) => w.cherche.includes(m))) continue;
        if (!groupes.has(w.groupe)) groupes.set(w.groupe, []);
        groupes.get(w.groupe).push(w);
      }
      return [...groupes].map(([titre, vins]) => {
        const n = vins.reduce((s, w) => s + w.stock, 0);
        return { titre, vins, compte: n ? bouteilles(n) : "" };
      });
    },
    get rienTrouve() { return this.aCopie && this.q.trim() !== "" && !this.groupes.length; },

    // ——— les gestes en attente ———
    get aFile() { return this.gestes.length > 0; },
    get titreFile() { return this.gestes.every((g) => g.refus) ? "Pas enregistré" : "À reporter"; },
    get compteFile() { return `${this.gestes.length} mouvement${this.gestes.length > 1 ? "s" : ""}`; },
    get file() {
      const verbes = { boire: "Boire", ajouter: "Ajouter", nouveau: "Nouveau vin" };
      return this.gestes.map((g) => ({
        n: g.n,
        titre: `${verbes[g.geste]} : ${this.nommer(g)}`,
        detail: g.refus ? `Refusé. ${g.refus}` : `Noté le ${g.jour.split("-").reverse().join("/")}`,
        classe: g.refus ? "urgent" : "",
        bouton: g.refus ? "Retirer" : "Annuler",
        libelle: `${g.refus ? "Retirer" : "Annuler"} ${verbes[g.geste]} ${this.nommer(g)}`,
      }));
    },
    // Depuis le conseil, le geste part sans nom : la copie le connaît.
    nommer(g) {
      const w = this.vins.find((v) => v.id === g.vin);
      return g.nom || (w ? [w.domaine, w.suite, w.millesime].filter(Boolean).join(" ") : "un vin");
    },
    async retirer(event) {
      await this.annuler(Number(event.target.dataset.n));
    },
    async annuler(n) {
      await Attente.annuler(n);
      await this.relire();
      this.essayer();
    },
    async noter(geste) {
      try {
        await horsLigne.noter({ ...geste, cave: this.copie.cave });
      } catch {
        horsLigne.toast("Cet appareil n'a pas pu garder ce mouvement. Vérifie qu'il lui reste de la place.");
        return false;
      }
      await this.relire();
      this.essayer(); // le réseau est peut-être déjà revenu
      return true;
    },

    // ——— une bouteille ———
    get vin() {
      const w = this.lieu.startsWith("#vin-") && this.vins.find((v) => v.id === Number(this.lieu.slice(5)));
      if (!w) return null;
      const rang = ranger(w, this.gestes);
      const sorties = this.sorties(rang);
      const lignes = [
        ["En cave", bouteilles(w.stock)], ["Place", dire(rang.places)], ["Type", w.couleur.charAt(0).toUpperCase() + w.couleur.slice(1)], ["En bouche", w.gout], ["À table", w.avec], ["Service", w.servir], ["Notes", w.notes],
      ];
      return {
        ...w,
        teinte: `s-${w.classe}`,
        vide: w.stock < 1,
        sorties,
        aChoisir: sorties.length > 1,
        lieu: [w.appellation, w.region].filter(Boolean).join(", "),
        lignes: lignes.filter(([, texte]) => texte).map(([titre, texte]) => ({ titre, texte })),
      };
    },
    // D'où peut venir la bouteille : une entrée par place, et les bouteilles à ranger. 0 = pas rangée.
    sorties({ places, libres }) {
      const parNom = new Map(places.map((p) => [p.place, p.id]));
      const choix = [...parNom].map(([nom, id]) => ({ nom, id }));
      if (libres > 0) choix.unshift({ nom: "Pas rangée", id: 0 });
      const defaut = libres > 0 ? 0 : Math.max(...places.map((p) => p.id));
      const voulue = choix.some((c) => c.id === this.place) ? this.place : parNom.get(places.find((p) => p.id === defaut)?.place) ?? 0;
      return choix.map((c) => ({ ...c, choisie: c.id === voulue }));
    },
    choisirPlace(event) { this.place = Number(event.target.value); },
    boire() {
      const choisie = this.vin.aChoisir && this.vin.sorties.find((c) => c.choisie);
      const place = (choisie && choisie.id) || null;
      return this.bouger("boire", choisie ? `Une bouteille bue, ${choisie.id ? `prise en ${choisie.nom}` : "pas rangée"}` : "Une bouteille bue", place);
    },
    ajouter() { return this.bouger("ajouter", "Une bouteille ajoutée"); },
    async bouger(geste, message, place = null) {
      const w = this.vin;
      const nom = [w.domaine, w.suite, w.millesime].filter(Boolean).join(" ");
      if (!(await this.noter({ geste, vin: w.id, nom, place, commentaire: this.commentaire }))) return;
      this.commentaire = "";
      this.place = null;
      this.fait = message;
    },
    async defaire() {
      // Le dernier geste noté ici ; s'il est déjà parti, on ne peut plus le rattraper depuis cet écran.
      const dernier = this.gestes.findLast((g) => g.vin === this.vin.id && !g.refus);
      this.fait = "";
      if (dernier) await this.annuler(dernier.n);
      else horsLigne.toast("Ce mouvement est déjà enregistré. Reviens à la cave pour le corriger.");
    },

    // ——— un nouveau vin ———
    get surNouveau() { return this.lieu === "#nouveau" && this.aCopie; },
    get domaines() { return [...new Set((this.copie?.vins ?? []).map((w) => w.domaine))].filter(Boolean).sort(); },
    get appellations() { return [...new Set((this.copie?.vins ?? []).map((w) => w.appellation))].filter(Boolean).sort(); },
    reconnaitre(event) {
      this.erreurs = { ...this.erreurs, [event.target.name]: "" };
      const c = Object.fromEntries(new FormData(event.currentTarget));
      const meme = (this.copie?.vins ?? []).some(
        (w) => cle(w.domaine) === cle(c.domaine) && cle(w.cuvee) === cle(c.cuvee) && String(w.millesime ?? "") === c.millesime.trim(),
      );
      this.connu = meme ? "Tu as déjà ce vin : ces bouteilles s'y ajouteront." : "";
    },
    async rentrer(event) {
      const form = event.target;
      const champs = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, v.trim()]));
      const annee = Number(champs.millesime);
      const max = new Date().getFullYear() + 1;
      this.erreurs = {
        domaine: champs.domaine ? "" : "Indique le domaine.",
        millesime: !champs.millesime || (annee >= 1900 && annee <= max) ? "" : `Entre une année de 1900 à ${max}.`,
        quantite: /^[1-9]\d*$/.test(champs.quantite) ? "" : "Indique au moins 1 bouteille.",
      };
      if (Object.values(this.erreurs).some(Boolean)) return;
      const nom = [champs.domaine, champs.cuvee && `– ${champs.cuvee}`, champs.millesime].filter(Boolean).join(" ");
      const n = Number(champs.quantite);
      if (!(await this.noter({ geste: "nouveau", champs, nom: `${nom}, ${bouteilles(n)}` }))) return;
      form.reset();
      location.hash = "#cave";
      horsLigne.toast("Vin noté, à reporter au retour du réseau");
    },
  }));
});
