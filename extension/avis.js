// Photos des avis Shein : ce que les clients ont vraiment reçu. Sur clic d'Ethan seulement, un article à la fois, dans TON Chrome.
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

async function lireAvis(p) {
  var tab = null, avant = null;
  var dire = function (d) { return envoyer("/api/shein/avis/" + p.avis, d); };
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
        if (t.status === "complete" && !(await dans(verificationShein))) { await pause(2500); await dire({ reprise: true }); return; }
      } catch (e) {
        if (/no tab/i.test(String(e.message || e))) break;
      }
    }
    throw new Error("La vérification Shein n'a pas été résolue : relance quand tu veux.");
  };
  try {
    avant = (await chrome.tabs.query({ active: true, lastFocusedWindow: true }))[0];
    // Onglet affiché : Shein ne charge les avis que lorsqu'ils sont visibles
    tab = await chrome.tabs.create({ url: p.lien, active: true });
    await attendreChargement(tab.id, 45000);
    var fiche = await lireOnglet(tab.id);
    if (fiche.bloque || await dans(verificationShein)) { await attendreEthan(); fiche = await lireOnglet(tab.id); }
    if (!fiche.pret) throw new Error(fiche.raison || "Fiche Shein illisible.");
    var clic = await dans(ouvrirAvisShein);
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
      res = await dans(lireAvisShein, [p.noms || []]);
      if (!res || !res.bloque) break;
      await attendreEthan();
    }
    if (!res || !res.pret) throw new Error(res && res.raison || "Shein redemande une vérification : réessaie plus tard.");
    await dire({ photos: res.photos });
  } catch (e) {
    try { await dire({ erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
  }
  try { if (tab) await chrome.tabs.remove(tab.id); } catch (e3) { /* déjà fermé */ }
  try { if (avant) await chrome.tabs.update(avant.id, { active: true }); } catch (e4) { /* rien */ }
}
