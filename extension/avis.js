// Photos des avis Shein et Temu : ce que les clients ont vraiment reçu. Sur clic d'Ethan seulement, un article à la fois, dans TON Chrome.
// Comme à la main : ouvrir la fiche, « Voir plus » d'avis, onglet « Photo », choisir la variante, lire les photos affichées.
// Le nom des clients et leurs commentaires ne sont pas envoyés. Vérification anti-robot : Ethan la résout lui-même, jamais l'extension.

// Injectée dans la fiche Shein (autonome) : va aux avis et clique sur « Voir plus ». S'il n'y a pas ce bouton, les avis sont déjà là.
async function ouvrirAvisShein() {
  var attendre = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  for (var i = 0; i < 16; i++) {
    var plus = document.querySelector(".common-reviews__viewall");
    if (plus) { plus.scrollIntoView({ block: "center" }); await attendre(800); plus.click(); return { clic: true }; }
    if (i > 8 && document.querySelector(".j-expose__common-reviews__list-item-con")) return { clic: false };
    window.scrollBy(0, 700);
    await attendre(600);
  }
  return { clic: false };
}

// Injectée dans la page Shein (autonome) : une vérification « Je suis humain » est-elle affichée par-dessus la page ?
function verificationShein() {
  var t = document.body ? document.body.innerText || "" : "";
  return /captcha|\/risk\//i.test(document.title + " " + location.pathname) ||
    /v[ée]rifier que vous [êe]tes humain|je suis humain|verify (that )?you are (a )?human|i am human/i.test(t);
}

// Injectée dans la page des avis (autonome). noms = valeurs de la variante choisie ([] = tous les avis)
async function lireAvisShein(noms) {
  var ITEM = ".j-expose__common-reviews__list-item-con", MAX = 40;
  var attendre = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  var norme = function (t) { return String(t || "").replace(/\s+/g, " ").trim().toLowerCase(); };
  var bloque = function () {
    return /v[ée]rifier que vous [êe]tes humain|je suis humain|verify (that )?you are (a )?human|i am human/i.test(document.body.innerText || "") || /captcha/i.test(document.title);
  };
  var trouvees = {}, ordre = [];
  var relever = function () {
    document.querySelectorAll(ITEM).forEach(function (e) {
      // « g***d 29 Sep,2026 Couleur: Or, Taille: M Couleur: OrTaille: M Très joli… » : on ne garde que ce qui a été acheté
      var t = (e.innerText || "").replace(/\s+/g, " ").replace(/^.*?\d{1,2} \S+?,? ?\d{4} /, ""), achat = "";
      var cle = /^([^:]{2,30}?) ?:/.exec(t);
      if (cle) {
        var fin = t.indexOf(cle[1], cle[0].length);
        if (fin > 0) achat = t.slice(0, fin).trim().slice(0, 200);
      }
      e.querySelectorAll("img.j-review-img").forEach(function (im) {
        var u = im.getAttribute("data-src") || im.currentSrc || im.src || "";
        if (u.indexOf("//") === 0) u = "https:" + u;
        u = u.replace(/^http:/, "https:");
        if (!/^https:/.test(u) || trouvees[u]) return;
        trouvees[u] = { url: u, achat: achat };
        ordre.push(u);
      });
    });
  };
  var derouler = async function (fois) {
    for (var i = 0; i < fois && ordre.length < MAX; i++) {
      var items = document.querySelectorAll(ITEM), avant = items.length;
      if (!avant) return;
      items[avant - 1].scrollIntoView({ block: "end" });
      window.scrollBy(0, 500);
      await attendre(2500);
      if (bloque()) return;
      relever();
      if (document.querySelectorAll(ITEM).length === avant) return;
    }
  };
  // La photo en grand si elle existe, sinon celle affichée : on ne garde que ce qui se charge vraiment
  var enGrand = function (p) {
    var base = p.url.replace(/_thumbnail_\d*x\d*/, ""), essais = [base.replace(/\.(webp|png|jpeg)$/i, ".jpg"), base, p.url].filter(function (u, i, l) { return l.indexOf(u) === i; });
    var charger = function (u) {
      return new Promise(function (r) {
        var im = new Image();
        im.onload = function () { r(Math.min(im.naturalWidth, im.naturalHeight)); };
        im.onerror = function () { r(0); };
        setTimeout(function () { r(0); }, 8000);
        im.src = u;
      });
    };
    return (async function () {
      for (var i = 0; i < essais.length; i++) {
        var c = await charger(essais[i]);
        if (c > 1) return { url: essais[i], achat: p.achat, cote: c };
      }
      return null;
    })();
  };
  try {
    for (var i = 0; i < 20 && !document.querySelector(ITEM); i++) { if (bloque()) return { bloque: true }; await attendre(500); }
    if (bloque()) return { bloque: true };
    var onglet = document.querySelector(".j-expose__review-image-tab-target");
    if (onglet) { onglet.click(); await attendre(3000); }
    if (bloque()) return { bloque: true };
    relever();
    var filtre = false;
    if (noms.length) {
      for (var n = 0; n < noms.length; n++) {
        var li = [].filter.call(document.querySelectorAll(".review-filter_panel-sizes li"), function (x) { return norme(x.textContent) === norme(noms[n]); })[0];
        if (!li) {      // le menu ne se remplit qu'une fois ouvert
          var menus = document.querySelectorAll(".common-reviews__select-box-input");
          for (var k = 0; k < menus.length && !li; k++) {
            menus[k].click();
            await attendre(700);
            li = [].filter.call(document.querySelectorAll(".review-filter_panel-sizes li"), function (x) { return norme(x.textContent) === norme(noms[n]); })[0];
          }
        }
        if (li) { li.click(); filtre = true; await attendre(3500); }
        if (bloque()) return { bloque: true };
      }
      relever();
    }
    await derouler(3);
    if (bloque()) return { bloque: true };
    var voulu = function (p) { var a = norme(p.achat); return noms.length && noms.every(function (x) { return a.indexOf(norme(x)) >= 0; }) ? 0 : 1; };
    var liste = ordre.map(function (u) { return trouvees[u]; }).sort(function (a, b) { return voulu(a) - voulu(b); }).slice(0, MAX);
    var photos = (await Promise.all(liste.map(enGrand))).filter(Boolean);
    return { pret: true, filtre: filtre, photos: photos };
  } catch (e) {
    return { pret: false, raison: "Avis illisibles : " + e.message };
  }
}

// Injectée dans la fiche Temu (autonome) : les avis s'ouvrent par-dessus la fiche (« Voir tous les avis »), filtre « Photos/Vidéos ».
// Relevé sur le vrai Temu le 2026-12-30. « A acheté : Kaki / Taille de l'étiquette : M » dit la variante de chaque client.
async function lireAvisTemu(noms) {
  var MAX = 40;
  var attendre = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  var norme = function (t) { return String(t || "").replace(/\s+/g, " ").trim().toLowerCase(); };
  var bloque = function () {
    return /login\.html|bgn_verification/i.test(location.pathname) || /v[ée]rification de (la )?s[ée]curit[ée]|security verification/i.test((document.body.innerText || "").slice(-3000) + (document.body.innerText || "").slice(0, 5000));
  };
  var bouton = function (zone, re) { return [].filter.call(zone.querySelectorAll('[role="button"], button'), function (e) { return re.test((e.innerText || "").trim()); })[0]; };
  var ACHAT = /(?:a achet[ée]|achet[ée]|purchased)\s*:\s*([^\n]+)/i;
  var adresse = function (im) { return im.currentSrc || im.src || im.getAttribute("data-src") || ""; };
  var trouvees = {}, ordre = [];
  var relever = function (zone) {
    zone.querySelectorAll("img").forEach(function (im) {
      var u = adresse(im);
      if (!/^https:\/\/[^/]*kwcdn\.com\/review-image\//.test(u)) return;
      u = u.split("?")[0];            // sans paramètre : la photo en grand
      if (trouvees[u]) return;
      var bloc = im, m = null;
      while (bloc && bloc !== zone && !(m = ACHAT.exec(bloc.innerText || ""))) bloc = bloc.parentElement;
      trouvees[u] = { url: u, achat: m ? m[1].trim().slice(0, 200) : "", vue: adresse(im) };
      ordre.push(u);
    });
  };
  var charger = function (u) {
    return new Promise(function (r) {
      var im = new Image();
      im.onload = function () { r(Math.min(im.naturalWidth, im.naturalHeight)); };
      im.onerror = function () { r(0); };
      setTimeout(function () { r(0); }, 8000);
      im.src = u;
    });
  };
  try {
    if (bloque()) return { bloque: true };
    var plus = null;
    for (var i = 0; i < 16 && !plus; i++) {
      plus = bouton(document, /^(voir tous les avis|voir toutes les [ée]valuations|see all reviews)/i);
      if (!plus) { window.scrollBy(0, 700); await attendre(600); }
      if (bloque()) return { bloque: true };
    }
    if (!plus) {
      // Peu d'avis : ceux de l'article sont dans les données de la page. Jamais les images de la page elle-même :
      // Temu y montre aussi les avis d'autres articles du magasin.
      var avis = ((((window.rawData || {}).store || {}).review || {}).reviewData || {}).reviewInfoList;
      if (!Array.isArray(avis)) {
        return ((window.rawData || {}).store || {}).goods ? { pret: true, filtre: false, photos: [] } : { pret: false, raison: "Avis Temu introuvables sur la page." };
      }
      avis.forEach(function (a) {
        var achat = (a.specs || []).map(function (s) { return s.spec_value || s.specValue || ""; }).filter(Boolean).join(" / ");
        (JSON.stringify(a.list || []).match(/https:\/\/[^"?\\]*kwcdn\.com\/review-image\/[^"?\\]+\.(?:jpe?g|png|webp)/gi) || []).forEach(function (u) {
          if (!trouvees[u]) { trouvees[u] = { url: u, achat: achat, vue: u }; ordre.push(u); }
        });
      });
    } else {
      plus.scrollIntoView({ block: "center" });
      await attendre(800);
      plus.click();
      var boite = null;
      for (var j = 0; j < 20 && !boite; j++) {
        await attendre(500);
        if (bloque()) return { bloque: true };
        boite = [].filter.call(document.querySelectorAll('[role="dialog"], [aria-modal="true"]'), function (d) { return ACHAT.test(d.innerText || "") || bouton(d, /^photos?\s*\/\s*vid/i); })[0];
      }
      if (!boite) return { pret: false, raison: "La fenêtre des avis Temu ne s'est pas ouverte." };
      var filtre = bouton(boite, /^photos?\s*\/\s*vid/i);
      if (!filtre) return { pret: true, filtre: false, photos: [] };      // aucun avis avec photo
      filtre.click();
      await attendre(3500);
      if (bloque()) return { bloque: true };
      relever(boite);
      // La liste s'allonge quand on descend dans la fenêtre
      var zone = [].concat(boite, [].slice.call(boite.querySelectorAll("*"))).filter(function (e) {
        return e.scrollHeight > e.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(e).overflowY);
      }).sort(function (a, b) { return b.scrollHeight - a.scrollHeight; })[0];
      for (var k = 0; k < 6 && zone && ordre.length < MAX; k++) {
        var avant = zone.scrollHeight;
        zone.scrollTop = zone.scrollHeight;
        await attendre(2500);
        if (bloque()) return { bloque: true };
        relever(boite);
        if (zone.scrollHeight === avant) break;
      }
    }
    var voulu = function (p) { var a = norme(p.achat); return noms.length && noms.every(function (x) { return a.indexOf(norme(x)) >= 0; }) ? 0 : 1; };
    var liste = ordre.map(function (u) { return trouvees[u]; }).sort(function (a, b) { return voulu(a) - voulu(b); }).slice(0, MAX);
    var photos = (await Promise.all(liste.map(async function (p) {
      var c = await charger(p.url);
      if (c > 1) return { url: p.url, achat: p.achat, cote: c };
      c = await charger(p.vue);
      return c > 1 ? { url: p.vue, achat: p.achat, cote: c } : null;
    }))).filter(Boolean);
    return { pret: true, filtre: !!plus, photos: photos };
  } catch (e) {
    return { pret: false, raison: "Avis illisibles : " + e.message };
  }
}

// p.chemin : où envoyer (recherche de produits, avec la fiche) ; sinon les photos d'avis demandées pour un article
async function lireAvis(p) {
  var temu = estTemu(p.lien), boutique = temu ? "Temu" : "Shein";
  var tab = null, avant = null, puzzle = false;
  var dire = function (d) { return envoyer(p.chemin || "/api/shein/avis/" + p.avis, d); };
  var dans = async function (func, args) {
    var r = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: func, args: args || [] });
    return r && r[0] && r[0].result;
  };
  // Ethan résout la vérification dans l'onglet affiché ; on ne fait que regarder si elle a disparu
  var attendreEthan = async function () {
    await chrome.tabs.update(tab.id, { active: true });
    await dire({ verification: true });
    var limite = Date.now() + 20 * 60 * 1000;
    while (Date.now() < limite) {
      await pause(3000);
      try {
        var t = await chrome.tabs.get(tab.id);
        if (temu && !estTemu(t.url)) continue;
        if (t.status === "complete" && !(temu ? (await dans(extraireFicheTemu)).bloque : await dans(verificationShein))) { await pause(2500); await dire({ reprise: true }); return; }
      } catch (e) {
        if (/no tab/i.test(String(e.message || e))) break;
      }
    }
    puzzle = true;
    throw new Error("La vérification " + boutique + " n'a pas été résolue : relance quand tu veux.");
  };
  try {
    avant = (await chrome.tabs.query({ active: true, lastFocusedWindow: true }))[0];
    // Onglet affiché : les avis ne se chargent que lorsqu'ils sont visibles
    tab = await chrome.tabs.create({ url: p.lien, active: true });
    await attendreChargement(tab.id, 45000);
    var fiche = await lireOnglet(tab.id);
    if (fiche.bloque || (!temu && await dans(verificationShein))) { await attendreEthan(); fiche = await lireOnglet(tab.id); }
    if (!fiche.pret) throw new Error(fiche.raison || "Fiche " + boutique + " illisible.");
    var clic = temu ? null : await dans(ouvrirAvisShein);
    if (clic && clic.clic) {
      for (var i = 0; i < 20; i++) {       // la page des avis s'ouvre dans le même onglet, ou dans un nouveau
        await pause(500);
        var t = await chrome.tabs.get(tab.id);
        if (/-review-\d+/.test(t.url || "")) break;
        var nouveau = (await chrome.tabs.query({ windowId: tab.windowId })).filter(function (x) { return x.openerTabId === tab.id && /-review-\d+/.test(x.url || x.pendingUrl || ""); })[0];
        if (nouveau) { await chrome.tabs.remove(tab.id); tab = nouveau; break; }
      }
      await attendreChargement(tab.id, 45000);
    }
    var res = null;
    for (var essai = 0; essai < 3; essai++) {
      res = await dans(temu ? lireAvisTemu : lireAvisShein, [p.noms || []]);
      if (!res || !res.bloque) break;
      await attendreEthan();
    }
    puzzle = !!(res && res.bloque);
    if (!res || !res.pret) throw new Error(res && res.raison || boutique + " redemande une vérification : réessaie plus tard.");
    await dire(p.chemin ? { fiche: fiche, photos: res.photos } : { photos: res.photos });
  } catch (e) {
    try { await dire({ erreur: String(e.message || e), puzzle: puzzle }); } catch (e2) { /* site fermé */ }
  }
  try { if (tab) await chrome.tabs.remove(tab.id); } catch (e3) { /* déjà fermé */ }
  try { if (avant) await chrome.tabs.update(avant.id, { active: true }); } catch (e4) { /* rien */ }
}
