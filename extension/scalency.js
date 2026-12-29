// Lit les étapes de tes ventes en cours (« J'ai expédié ») dans Scalency, avec TA session de ce Chrome, pour l'onglet Envoi.
// Seuls le numéro de la vente, le nom de l'étape et sa date sont envoyés à Vinted Auto : ni acheteur, ni adresse, ni mot de passe.
// Rien n'est changé dans Scalency : pour une vente dont la date n'est pas à jour, on demande seulement à la relire (« Actualiser »).

var SCALENCY = "https://app.scalencyai.com";
var scalencyEnCours = false;

// Autonome : peut aussi être injectée dans un onglet Scalency déjà ouvert
async function appelScalency(url, methode) {
  try {
    var r = await fetch(url, { method: methode, credentials: "include", headers: { Accept: "application/json" } });
    if (r.status === 401) return { connexion: true };
    var t = await r.text(), j = null;
    try { j = JSON.parse(t); } catch (e) { /* page de connexion ou de vérification */ }
    if (!r.ok) return { raison: "Scalency a répondu " + r.status + ".", page: !j };
    return j ? { ok: true, donnees: j } : { raison: "Scalency n'a pas répondu avec des données.", page: true };
  } catch (e) { return { raison: "Scalency est injoignable : " + e.message, page: true }; }
}

async function scalency(chemin, methode) {
  var url = SCALENCY + chemin, r = await appelScalency(url, methode || "GET");
  if (!r.ok && (r.connexion || r.page) && (methode || "GET") === "GET") {
    var onglets = await chrome.tabs.query({ url: SCALENCY + "/*" });
    if (onglets.length) {
      try {
        var res = await chrome.scripting.executeScript({ target: { tabId: onglets[0].id }, func: appelScalency, args: [url, "GET"] });
        r = (res && res[0] && res[0].result) || r;
      } catch (e) { /* onglet endormi : on garde la première réponse */ }
    }
  }
  if (r.ok) return r.donnees;
  throw new Error(r.connexion ? "Connecte-toi à Scalency (app.scalencyai.com) dans ce Chrome." : r.raison);
}

async function lireEtapes() {
  var etapes = {};
  for (var etat of ["expired", "active"]) {
    for (var page = 1; ; page++) {
      if (page > 100) throw new Error("Trop de ventes en cours à lire dans Scalency.");
      var r = await scalency("/api/orders/table?state=" + etat + "&page=" + page);
      if (!Array.isArray(r.orders)) throw new Error("Page Commandes de Scalency illisible (elle a peut-être changé).");
      r.orders.forEach(function (o) {
        etapes[o.id] = ((o.flow || {}).steps || []).map(function (e) { return { key: e.key, at: e.at }; });
      });
      if (!r.orders.length || page * (r.per_page || 50) >= (r.total || 0)) break;
      await pause(800);
    }
  }
  return etapes;
}

async function relireVentes(ids) {
  var taches = [], faites = 0;
  for (var id of ids) {
    try {
      var r = await scalency("/api/orders/" + encodeURIComponent(id) + "/refresh", "POST");
      faites++;
      var t = r.task && typeof r.task === "object" ? r.task.id : r.task || r.task_id;
      if (t) taches.push([id, t]);
    } catch (e) { /* cette vente sera redemandée dans 2 heures */ }
    await pause(800);
  }
  for (var tour = 0; taches.length && tour < 12; tour++) {
    await pause(5000);
    for (var x of taches.slice()) {
      var fini = true;
      try {
        var s = await scalency("/api/orders/" + encodeURIComponent(x[0]) + "/refresh/" + encodeURIComponent(x[1]));
        var st = s.status || (s.task && s.task.status) || "";
        fini = ["queued", "pending", "running", "claimed", "in_progress"].indexOf(st) < 0;
      } catch (e) { /* suivi impossible : on n'attend plus */ }
      if (fini) taches.splice(taches.indexOf(x), 1);
    }
  }
  return faites;
}

async function lireScalency() {
  if (scalencyEnCours) return;
  scalencyEnCours = true;
  try {
    var r = await envoyer("/api/envoi/etapes", { etapes: await lireEtapes() });
    if ((r.relire || []).length && await relireVentes(r.relire)) await envoyer("/api/envoi/etapes", { etapes: await lireEtapes(), relues: true });
  } catch (e) {
    try { await envoyer("/api/envoi/etapes", { erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
  } finally { scalencyEnCours = false; }
}
