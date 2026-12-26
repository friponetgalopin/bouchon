// Ce que le téléphone garde pour servir sans réseau : la copie de la cave et les gestes à envoyer (IndexedDB).
// Chargé par les pages et par le service worker : ni DOM ni htmx ici.
// Le serveur reconnaît chaque geste à sa clé : le renvoyer dix fois ne le compte qu'une.

const Attente = (() => {
  let ouverture = null;

  const ouvrir = () =>
    (ouverture ??= new Promise((ok, non) => {
      const demande = indexedDB.open("bouchon", 1);
      demande.onupgradeneeded = () => {
        demande.result.createObjectStore("etat");
        demande.result.createObjectStore("gestes", { keyPath: "n", autoIncrement: true });
      };
      demande.onsuccess = () => ok(demande.result);
      demande.onerror = () => {
        ouverture = null;
        non(demande.error);
      };
    }));

  // Une transaction par opération : la page et le service worker peuvent travailler en même temps.
  async function base(mode, action) {
    const bd = await ouvrir();
    return new Promise((ok, non) => {
      const t = bd.transaction(["etat", "gestes"], mode, { durability: "strict" });
      let resultat;
      action(t.objectStore("etat"), t.objectStore("gestes"), (valeur) => (resultat = valeur));
      t.oncomplete = () => ok(resultat);
      t.onabort = () => non(t.error);
    });
  }

  // { cave, vins, etag, le } ou undefined
  const copie = () => base("readonly", (etat, _, rendre) => {
    etat.get("cave").onsuccess = (e) => rendre(e.target.result);
  });
  const effacer = () => base("readwrite", (etat) => etat.delete("cave"));
  const gestes = () => base("readonly", (_, file, rendre) => {
    file.getAll().onsuccess = (e) => rendre(e.target.result);
  });
  const noter = (geste) => base("readwrite", (_, file) => file.add(geste));

  // Change un geste encore en attente ; faux s'il a été retiré entre-temps.
  const changer = (n, valeurs) => base("readwrite", (_, file, rendre) => {
    file.get(n).onsuccess = (e) => {
      rendre(Boolean(e.target.result));
      if (e.target.result) file.put({ ...e.target.result, ...valeurs });
    };
  });

  // Jamais parti, ou refusé : on l'oublie. Déjà tenté : le serveur l'a peut-être, il faut lui dire de le défaire.
  const annuler = (n) => base("readwrite", (_, file) => {
    file.get(n).onsuccess = (e) => {
      const geste = e.target.result;
      if (!geste) return;
      if (geste.tente && !geste.refus) file.put({ ...geste, annule: true });
      else file.delete(n);
    };
  });

  // Le geste quitte la file et la copie prend le nouveau stock, ensemble.
  const confirmer = (geste, reponse) => base("readwrite", (etat, file) => {
    file.get(geste.n).onsuccess = (e) => {
      // Annulé pendant l'envoi : il reste dans la file, l'annulation partira au tour suivant.
      if (e.target.result && Boolean(e.target.result.annule) === Boolean(geste.annule)) file.delete(geste.n);
    };
    if (!reponse.id) return;
    etat.get("cave").onsuccess = (e) => {
      const garde = e.target.result;
      if (!garde || garde.cave !== geste.cave) return;
      const i = garde.vins.findIndex((v) => v.id === reponse.id);
      if (i < 0 && reponse.vin) garde.vins.push(reponse.vin);
      else if (i >= 0) garde.vins.splice(i, 1, ...(reponse.vin ? [reponse.vin] : []));
      etat.put({ ...garde, etag: "" }, "cave");
    };
  });

  const appeler = (url, options) => fetch(url, { ...options, signal: AbortSignal.timeout(10000) });

  // Envoie la file dans l'ordre. reseau est faux si un envoi n'a pas abouti ; perdues : places vidées entre-temps.
  async function envoyer() {
    let envoyes = 0, perdues = 0;
    for (const geste of await gestes()) {
      if (geste.refus) continue;
      if (!(await changer(geste.n, { tente: true }))) continue;
      let reponse, corps;
      try {
        reponse = await appeler("/api/gestes", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(geste),
        });
        if (reponse.status >= 500) return { envoyes, perdues, reseau: false };
        if (reponse.status === 401) return { envoyes, perdues, reseau: true };
        corps = await reponse.json();
      } catch {
        return { envoyes, perdues, reseau: false };
      }
      if (reponse.ok) {
        await confirmer(geste, corps);
        if (!geste.annule) envoyes += 1;
        if (corps.place_perdue) perdues += 1;
      } else if (!corps.autre) {
        const motif = typeof corps.detail === "string" ? corps.detail : "Ce mouvement est illisible.";
        await changer(geste.n, { refus: motif });
      }
    }
    return { envoyes, perdues, reseau: true };
  }

  async function rafraichir() {
    const garde = await copie();
    try {
      const reponse = await appeler("/api/hors-ligne", { headers: garde?.etag ? { "If-None-Match": garde.etag } : {} });
      if (reponse.status === 401) await effacer();
      const donnees = reponse.status === 304 ? garde : reponse.ok ? await reponse.json() : null;
      if (!donnees) return reponse.status < 500;
      const etag = reponse.headers.get("ETag") ?? "";
      await base("readwrite", (etat) => etat.put({ ...donnees, etag, le: Date.now() }, "cave"));
      return true;
    } catch {
      return false;
    }
  }

  // Toujours les gestes d'abord : la copie reçue ensuite les contient, rien n'est compté deux fois à l'écran.
  async function synchroniser() {
    const envoi = await envoyer();
    if (envoi.reseau) envoi.reseau = await rafraichir();
    return envoi;
  }

  return { copie, effacer, gestes, noter, annuler, envoyer, synchroniser };
})();
self.Attente = Attente;
