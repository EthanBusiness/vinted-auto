// Lit les fiches Shein et Temu une par une dans des onglets en arrière-plan, puis les envoie au site.
importScripts("extraction.js", "achats.js", "panier.js", "avis.js", "recherche.js", "scalency.js");

var file = [];
var enCours = false;
var dejaVus = {};

function pause(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

// Adresse du site : la dernière page Vinted Auto ouverte dans ce Chrome, sinon celle du ZIP téléchargé
// depuis le site en ligne (site.json), sinon le site sur ce PC.
async function site() {
  var d = await chrome.storage.local.get("site");
  if (d.site) return d.site;
  try {
    var j = await (await fetch(chrome.runtime.getURL("site.json"))).json();
    if (j && /^https?:\/\//.test(j.site || "")) return j.site;
  } catch (e) { /* pas de site.json */ }
  return "http://localhost:8000";
}

// Site en ligne : l'extension ne voit pas la connexion du site, elle joint le jeton que la page lui a donné.
async function entetes(base, extra) {
  var h = Object.assign({ "X-Vinted-Auto": "1" }, extra || {});
  var d = await chrome.storage.local.get("jetons");
  var jeton = (d.jetons || {})[base];
  if (jeton) h["X-Vinted-Session"] = jeton;
  var pc = ((await chrome.storage.local.get("pcs")).pcs || {})[base];
  if (pc) h["X-Vinted-Pc"] = pc;         // numéro de ce Chrome : une tâche lancée ici s'ouvre ici, pas sur l'autre PC
  return h;
}

async function envoyer(chemin, donnees) {
  var base = await site();
  var r = await fetch(base + chemin, {
    method: "POST",
    headers: await entetes(base, { "Content-Type": "application/json" }),
    body: JSON.stringify(donnees)
  });
  var t = await r.text();
  var j = {};
  try { j = JSON.parse(t); } catch (e) { /* rien */ }
  if (!r.ok) throw new Error(j.erreur || ("Le site a répondu " + r.status));
  return j;
}

function attendreChargement(tabId, maxMs) {
  return new Promise(function (resolve) {
    var fini = false;
    function fin() { if (!fini) { fini = true; chrome.tabs.onUpdated.removeListener(ecoute); resolve(); } }
    function ecoute(id, info) { if (id === tabId && info.status === "complete") fin(); }
    chrome.tabs.onUpdated.addListener(ecoute);
    chrome.tabs.get(tabId, function (t) { if (t && t.status === "complete") fin(); });
    setTimeout(fin, maxMs);
  });
}

function estTemu(url) { return /(^|\.)temu\.com$/i.test((/^https?:\/\/([^/]+)/i.exec(url || "") || [])[1] || ""); }
function estBoutique(url) { return /shein\./i.test(url || "") || estTemu(url); }

async function lireOnglet(tabId) {
  var dernier = { pret: false, raison: "Page non chargée." };
  for (var i = 0; i < 20; i++) {
    try {
      var t = await chrome.tabs.get(tabId);
      var lecteur = estTemu(t.url) ? extraireFicheTemu : extraireFicheShein;
      var res = await chrome.scripting.executeScript({ target: { tabId: tabId }, world: "MAIN", func: lecteur });
      dernier = (res && res[0] && res[0].result) || dernier;
      if (dernier.pret || dernier.bloque) return dernier;
    } catch (e) {
      dernier = { pret: false, raison: e.message };
    }
    await pause(1500);
  }
  return dernier;
}

// Vérification (puzzle) affichée : on attend que tu la résolves dans l'onglet, puis on lit la fiche toute seule.
// Pendant ce temps, les autres liens attendent : les ouvrir tomberait aussi sur la vérification.
async function attendreDeblocage(tabId, maxMs) {
  var fin = Date.now() + maxMs;
  while (Date.now() < fin) {
    await pause(3000);
    try {
      var t = await chrome.tabs.get(tabId);
      if (t.status !== "complete") continue;
      var lecteur = estTemu(t.url) ? extraireFicheTemu : extraireFicheShein;
      var res = await chrome.scripting.executeScript({ target: { tabId: tabId }, world: "MAIN", func: lecteur });
      var f = res && res[0] && res[0].result;
      if (f && f.pret) return f;
    } catch (e) {
      if (/no tab/i.test(String(e.message || e))) return null;    // onglet fermé
    }
  }
  return null;
}

async function traiter() {
  if (enCours) return;
  enCours = true;
  try {
    while (file.length) {
      var p = file.shift();
      if (p.avis) {              // photos des avis, demandées par Ethan
        await lireAvis(p);
        delete dejaVus[p.id];
        await pause(6000 + Math.random() * 6000);
        continue;
      }
      if (p.type === "page" || p.type === "fiche") {      // onglet « Recherche produits », lancé par Ethan
        await faireRecherche(p);
        delete dejaVus[p.id];
        await pause(6000 + Math.random() * 6000);
        await chercherALire();       // la page suivante tout de suite ; les liens collés entre-temps passent aussi
        continue;
      }
      var tab = null;
      try {
        tab = await chrome.tabs.create({ url: p.lien, active: false });
        await attendreChargement(tab.id, 45000);
        var fiche = await lireOnglet(tab.id);
        if (fiche.pret) {
          await envoyer("/api/shein/" + p.id, fiche);
          await chrome.tabs.remove(tab.id);
        } else if (fiche.bloque && /^cat-/.test(String(p.id))) {
          // Simple lecture de catégorie d'un best-seller : on ne dérange personne avec un puzzle, le site réessaiera
          await chrome.tabs.remove(tab.id);
          await envoyer("/api/shein/" + p.id, { bloque: true });
        } else if (fiche.bloque) {
          // On laisse l'onglet ouvert : il suffit de résoudre la vérification puis de cliquer sur l'icône de l'extension.
          await chrome.tabs.update(tab.id, { active: true });
          var boutique = estTemu(p.lien) ? "Temu" : "Shein";
          await envoyer("/api/shein/" + p.id, { erreur: (fiche.raison && /connecte/i.test(fiche.raison)) ? fiche.raison
            : boutique + " demande une vérification : résous-la dans l'onglet " + boutique + " ouvert, la lecture reprendra toute seule." });
          var apres = await attendreDeblocage(tab.id, 20 * 60 * 1000);
          if (apres) {
            await envoyer("/api/shein/" + p.id, apres);
            try { await chrome.tabs.remove(tab.id); } catch (e4) { /* rien */ }
          }
        } else {
          await chrome.tabs.remove(tab.id);
          await envoyer("/api/shein/" + p.id, { erreur: fiche.raison || "Lecture impossible." });
        }
      } catch (e) {
        try { if (tab) await chrome.tabs.remove(tab.id); } catch (e2) { /* rien */ }
        try { await envoyer("/api/shein/" + p.id, { erreur: String(e.message || e) }); } catch (e3) { /* rien */ }
      }
      delete dejaVus[p.id];
      // Shein repère les lectures trop rapides et affiche alors une vérification anti-robot : on va doucement.
      if (estTemu(p.lien)) await pause(2000 + Math.random() * 2000);
      else await pause(6000 + Math.random() * 6000);
    }
  } finally {
    enCours = false;
  }
}

// L'extension va chercher elle-même les fiches à lire (toutes les 30 s environ), sans dépendre de l'onglet du site :
// après une mise à jour de l'extension, l'onglet du site déjà ouvert ne peut plus lui parler tant qu'on ne l'a pas rechargé.
async function chercherALire() {
  try {
    var base = await site();
    // Version envoyée au site : il ne demande la catégorie des best-sellers qu'aux extensions qui savent la lire
    var extra = { "X-Vinted-Extension": chrome.runtime.getManifest().version };
    if (await librePourAchats("shein")) extra["X-Vinted-Achats"] = "1";
    if (await librePourAchats("temu")) extra["X-Vinted-Achats-Temu"] = "1";
    var r = await fetch(base + "/api/a-lire", { headers: await entetes(base, extra) });
    if (!r.ok) return;
    var j = await r.json();
    (j.produits || []).concat(j.avis || [], j.recherche || []).forEach(function (p) {
      if (p && p.id && p.lien && !dejaVus[p.id]) { dejaVus[p.id] = 1; file.push(p); }
    });
    traiter();
    if (j.etapes) lireScalency();        // « J'ai expédié » de tes ventes en cours, pour l'onglet Envoi
    if (j.achats) lireAchats(true);      // relecture automatique de tes commandes, plusieurs fois par jour
    if (j.achats_temu) lireAchats(true, "temu");
  } catch (e) { /* site fermé : on réessaiera */ }
}

// Après installation ou mise à jour : on recharge les onglets du site (pour rebrancher le pont) et on regarde tout de suite
chrome.runtime.onInstalled.addListener(function () {
  chrome.tabs.query({ url: ["http://localhost/*", "http://127.0.0.1/*", "https://*.up.railway.app/*"] }, function (tabs) {
    (tabs || []).forEach(function (t) { chrome.tabs.reload(t.id); });
  });
  chercherALire();
});
chrome.runtime.onStartup.addListener(chercherALire);
chrome.alarms.create("a-lire", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(function (a) { if (a.name === "a-lire") chercherALire(); });

chrome.runtime.onMessage.addListener(function (msg, sender) {
  if (msg && msg.site) chrome.storage.local.set({ site: msg.site });
  if (msg && msg.type === "site" && msg.site && msg.pc) {
    chrome.storage.local.get("pcs", function (d) {
      var p = d.pcs || {};
      p[msg.site] = msg.pc;
      chrome.storage.local.set({ pcs: p });
    });
  }
  if (msg && msg.type === "jeton" && msg.site && msg.jeton) {
    chrome.storage.local.get("jetons", function (d) {
      var j = d.jetons || {};
      j[msg.site] = msg.jeton;          // un jeton par site : il n'est jamais envoyé à un autre site
      chrome.storage.local.set({ jetons: j });
    });
  }
  if (msg && msg.type === "achats") lireAchatsDemande();      // onglet Comptabilité : lire tes commandes Shein et Temu
  if (msg && msg.type === "panier") remplirPanier();   // onglet À acheter : mettre au panier Shein et Temu
  if (msg && msg.type === "scalency") lireScalency();  // onglet Envoi : lire les étapes maintenant
  if (msg && msg.type === "avis") chercherALire();     // photos des avis demandées : on va les chercher tout de suite
  if (msg && msg.type === "lire") {
    (msg.produits || []).forEach(function (p) {
      if (p && p.id && p.lien && !dejaVus[p.id]) { dejaVus[p.id] = 1; file.push(p); }
    });
    traiter();
  }
});

// Clic sur l'icône de l'extension depuis une fiche Shein ou Temu : on l'envoie au site.
chrome.action.onClicked.addListener(async function (tab) {
  var base = await site();
  if (!tab.url || !estBoutique(tab.url)) {
    chrome.tabs.create({ url: base + "/#ajouter" });
    return;
  }
  var fiche = await lireOnglet(tab.id);
  if (!fiche.pret) {
    chrome.tabs.create({ url: base + "/#ajouter?erreur=" + encodeURIComponent(fiche.raison || "Lecture impossible") });
    return;
  }
  try {
    var r = await envoyer("/api/shein/brouillon", fiche);
    chrome.tabs.create({ url: base + "/#ajouter?brouillon=" + r.id });
  } catch (e) {
    chrome.tabs.create({ url: base + "/#ajouter?erreur=" + encodeURIComponent("Le site Vinted Auto ne répond pas (" + base + "). Ouvre le site une fois dans ce Chrome, puis réessaie. " + e.message) });
  }
});
