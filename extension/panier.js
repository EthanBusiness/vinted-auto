// Met au panier Shein ou Temu les articles vendus qu'il reste à acheter (onglet « À acheter »), dans TON navigateur et TA session.
// Comme à la main : ouvrir la fiche, choisir la variante, cliquer « Ajouter au panier », puis relire le panier pour vérifier.
// S'arrête au panier : ne passe jamais commande, ne paie jamais, ne retire rien de ton panier.

// Injectée dans la page Shein (autonome) : choisit la variante « sku » et clique « clics » fois sur « Ajouter au panier »
async function cliquerAjouterShein(sku, clics) {
  try {
    var attendre = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
    var m = (window.gbRawData || {}).modules || {};
    var liste = ((m.saleAttr || {}).multiLevelSaleAttribute || {}).sku_list || [];
    var k = liste.filter(function (x) { return String(x.sku_code) === sku; })[0];
    if (!k) return { ok: false, raison: "Variante introuvable sur la fiche Shein." };
    var attrs = k.sku_sale_attr || [];
    for (var i = 0; i < attrs.length; i++) {
      var sel = '.product-intro__size-radio[data-attr_id="' + attrs[i].attr_id + '"][data-size-radio="' + attrs[i].attr_value_id + '"]';
      var choisi = function () { var e = document.querySelector(sel); return !!e && e.getAttribute("aria-checked") === "true"; };
      var bouton = document.querySelector(sel);
      if (!bouton && liste.length === 1) continue;          // une seule version : rien à choisir
      if (!bouton) return { ok: false, raison: "La variante ne s'affiche pas sur la fiche Shein." };
      if (bouton.getAttribute("aria-disabled") === "true") return { ok: false, raison: "Cette variante est épuisée sur Shein." };
      if (!choisi()) bouton.click();
      for (var t = 0; t < 20 && !choisi(); t++) await attendre(300);
      if (!choisi()) return { ok: false, raison: "La variante n'a pas pu être choisie sur la fiche Shein." };
    }
    for (var n = 0; n < clics; n++) {
      var ajouter = document.querySelector("#ProductDetailAddBtn");
      if (!ajouter || ajouter.disabled) return { ok: false, raison: "Shein ne propose pas « Ajouter au panier » (article épuisé ou retiré)." };
      ajouter.click();
      await attendre(2500);
    }
    return { ok: true };
  } catch (e) {
    return { ok: false, raison: "Ajout impossible : " + e.message };
  }
}

// Injectée dans la page Shein (autonome)
async function telechargerPanierShein() {
  try {
    var r = await fetch("/cart", { credentials: "include" });
    return { ok: r.ok && !/\/risk\/|captcha|challenge/i.test(r.url), html: r.ok ? await r.text() : "" };
  } catch (e) { return { ok: false, html: "" }; }
}

// {code de variante: quantité} d'après la page du panier (données dans « gbCartSsrData = {…} »), ou null si elle est illisible
function quantitesPanier(html) {
  var m = /gbCartSsrData\s*=\s*(?=\{)/.exec(html || "");
  if (!m) return null;
  var infos;
  try { infos = JSON.parse(objetJson(html, m.index + m[0].length)).originCartInfo; } catch (e) { return null; }
  if (!infos || typeof infos !== "object") return null;
  var q = {};
  ((infos.mallCartInfo || {}).mallCarts || []).forEach(function (mall) {
    (mall.shops || []).forEach(function (s) {
      (s.contentData || []).forEach(function (bloc) {
        (bloc.productLineInfoList || []).forEach(function (l) {
          if (String(l.isInvalid) === "1" || !l.itemSku) return;      // épuisé depuis : ne compte pas
          q[l.itemSku] = (q[l.itemSku] || 0) + (Number(l.quantity) || 0);
        });
      });
    });
  });
  return q;
}

// Injectée dans la page Temu (autonome) : même travail que cliquerAjouterShein. Relevé sur la vraie fiche le 2026-12-30.
async function cliquerAjouterTemu(sku, clics) {
  try {
    var attendre = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
    var liste = ((window.rawData || {}).store || {}).sku || [];
    var k = liste.filter(function (x) { return String(x.skuId) === sku; })[0];
    if (!k) return { ok: false, raison: "Variante introuvable sur la fiche Temu." };
    var specs = k.specs || [];
    for (var i = 0; i < specs.length; i++) {
      var valeur = specs[i].specValue;
      var bouton = function () { return [].filter.call(document.querySelectorAll('[role="radio"]'), function (e) { return e.getAttribute("aria-label") === valeur; })[0]; };
      var choisi = function () { var e = bouton(); return !!e && e.getAttribute("aria-checked") === "true"; };
      if (!bouton() && liste.length === 1) continue;          // une seule version : rien à choisir
      if (!bouton()) return { ok: false, raison: "La variante ne s'affiche pas sur la fiche Temu." };
      if (bouton().getAttribute("aria-disabled") === "true") return { ok: false, raison: "Cette variante est épuisée sur Temu." };
      if (!choisi()) bouton().click();
      for (var t = 0; t < 20 && !choisi(); t++) await attendre(300);
      if (!choisi()) return { ok: false, raison: "La variante n'a pas pu être choisie sur la fiche Temu." };
    }
    await attendre(800);
    var boutons = function () { return [].slice.call(document.querySelectorAll('[role="button"], button')); };
    for (var n = 0; n < clics; n++) {
      // Déjà au panier : le bouton est remplacé par « - 1 Ajouté + ». Jamais « Commander » ni « Aller au panier ».
      var plus = boutons().filter(function (e) { return e.getAttribute("aria-label") === "augmenter la quantité" && e.parentElement.querySelector('[aria-label*="dans le panier"]'); })[0];
      var ajouter = boutons().filter(function (e) { return /^ajouter au panier$/i.test((e.innerText || "").trim()); })[0];
      if (!plus && !ajouter) return { ok: false, raison: "Temu ne propose pas « Ajouter au panier » (article épuisé ou retiré)." };
      (plus || ajouter).click();
      await attendre(2500);
    }
    return { ok: true };
  } catch (e) {
    return { ok: false, raison: "Ajout impossible : " + e.message };
  }
}

// Injectée dans la page Temu (autonome)
async function telechargerPanierTemu() {
  try {
    var r = await fetch("/fr/shopping_cart.html", { credentials: "include" });
    return { ok: r.ok && /shopping_cart/.test(r.url), html: r.ok ? await r.text() : "" };
  } catch (e) { return { ok: false, html: "" }; }
}

// Comme quantitesPanier, pour Temu (« rawData = {…} »). partiel : la page annonce plus d'articles qu'elle n'en montre
function quantitesPanierTemu(html) {
  var m = /rawData\s*=\s*(?=\{)/.exec(html || "");
  if (!m) return null;
  var st;
  try { st = JSON.parse(objetJson(html, m.index + m[0].length)).store; } catch (e) { return null; }
  if (!st || !Array.isArray(st.originalList)) return null;
  var q = {}, vus = 0;
  st.originalList.forEach(function (l) {
    var s = l.skuInfo || {}, n = Number(s.amount) || 0;
    vus += n;
    if (s.skuId && s.skuQuantity !== 0) q[s.skuId] = (q[s.skuId] || 0) + n;      // épuisé depuis : ne compte pas
  });
  var tout = (((st.cartFilterVo || {}).filterItems) || []).filter(function (f) { return f.filterType === "all"; })[0];
  return { q: q, partiel: !!tout && Number(tout.filterNum) > vus };
}

// L'objet JSON qui commence à la position i du texte
function objetJson(html, i) {
  var prof = 0, chaine = false, j;
  for (j = i; j < html.length; j++) {
    var c = html[j];
    if (chaine) { if (c === "\\") j++; else if (c === '"') chaine = false; }
    else if (c === '"') chaine = true;
    else if (c === "{") prof++;
    else if (c === "}" && --prof === 0) break;
  }
  return html.slice(i, j + 1);
}

var PANIERS = {
  shein: { nom: "Shein", url: "https://fr.shein.com/cart", telecharger: telechargerPanierShein, cliquer: cliquerAjouterShein, nomMax: 60,
    quantites: function (html) { var q = quantitesPanier(html); return q && { q: q, partiel: false }; } },
  temu: { nom: "Temu", url: "https://www.temu.com/fr/shopping_cart.html", telecharger: telechargerPanierTemu, cliquer: cliquerAjouterTemu, nomMax: 160,
    quantites: quantitesPanierTemu }
};
var panierEnCours = false;

async function remplirPanier() {
  if (panierEnCours) return;
  panierEnCours = true;
  var tab = null, P = null, partiel = false;       // P : la boutique en cours
  var dire = function (d) { return envoyer("/api/panier/suivi", d); };
  var dansPage = async function (func, args) {
    var res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: func, args: args || [] });
    return (res && res[0] && res[0].result) || { ok: false, raison: P.nom + " ne répond pas." };
  };
  var lirePanier = async function () {
    for (var essai = 0; essai < 3; essai++) {
      var r = await dansPage(P.telecharger);
      var lu = r.ok ? P.quantites(r.html) : null;
      if (lu) { partiel = lu.partiel; return lu.q; }
      await pause(3000);
    }
    throw new Error("Ton panier " + P.nom + " est illisible (vérification demandée, ou page changée) : ouvre-le, regarde s'il est bon, puis relance.");
  };
  try {
    // 1. Tes commandes d'abord : ce qui est déjà commandé ne doit pas être racheté. Une boutique illisible n'arrête pas l'autre
    var bs = await boutiquesDuSite("/api/panier/boutiques"), rates = [];
    for (var n = 0; n < bs.length; n++) {
      while (achatsEnCours) await pause(2000);
      var lues = await lireAchats(false, bs[n]);
      if (lues !== true) rates.push(lues);
    }
    if (rates.length === bs.length) throw new Error(rates.join(" "));
    // 2. La liste, une fois les ventes relues
    var base = await site(), j = {};
    for (var tour = 0; ; tour++) {
      var rep = await fetch(base + "/api/panier/a-mettre", { headers: await entetes(base, { "X-Vinted-Extension": chrome.runtime.getManifest().version }) });
      j = await rep.json();
      if (!rep.ok) throw new Error(j.erreur || "Le site a répondu " + rep.status + ".");
      if (j.articles) break;
      if (tour >= 80) throw new Error("Tes ventes Scalency n'ont pas pu être relues : réessaie.");
      await pause(3000);
    }
    if (!j.articles.length) { await dire({ fini: true }); return; }
    var panier, voulus, pannes = [], ouverts = [];
    var aRemplir = Object.keys(PANIERS).filter(function (b) { return j.articles.some(function (a) { return (a.boutique || "shein") === b; }); });
    for (var x = 0; x < aRemplir.length; x++) await remplir(aRemplir[x], j.articles.filter(function (a) { return (a.boutique || "shein") === aRemplir[x]; }));
    if (pannes.length === aRemplir.length) throw new Error(pannes.join(" "));
    await dire({ fini: true });
    for (x = ouverts.length - 1; x >= 0; x--) await chrome.tabs.update(ouverts[x].id, { url: ouverts[x].url, active: true });
  } catch (e) {
    try { await dire({ erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
    try { if (tab) await chrome.tabs.update(tab.id, { active: true }); } catch (e3) { /* onglet fermé */ }
  } finally {
    panierEnCours = false;
  }

  // 3. Un article après l'autre, doucement (une vérification s'affiche si on va trop vite)
  async function remplir(b, articles) {
    P = PANIERS[b];
    var i = 0;
    try {
      tab = await chrome.tabs.create({ url: P.url, active: false });
      await attendreChargement(tab.id, 45000);
      panier = await lirePanier();
      voulus = {};
      for (; i < articles.length; i++) {
        if (i) await pause(5000 + Math.random() * 5000);
        await rendre(articles[i], await mettreAuPanier(articles[i]));
      }
      ouverts.push({ id: tab.id, url: P.url });
    } catch (e) {
      // Cette boutique s'arrête là : ses articles restants le disent, l'autre continue
      pannes.push(String(e.message || e));
      if (aRemplir.length > 1) for (; i < articles.length; i++) await rendre(articles[i], { etat: "erreur", message: String(e.message || e) });
    }
    function rendre(a, resultat) { return dire({ resultat: Object.assign({ cle: a.cle, gid: a.gid, boutique: b }, resultat) }); }
  }

  async function mettreAuPanier(a) {
    await chrome.tabs.update(tab.id, { url: a.lien });
    await pause(1500);                       // laisse la page d'avant disparaître
    await attendreChargement(tab.id, 45000);
    var fiche = await lireOnglet(tab.id);
    if (fiche.bloque) {
      await chrome.tabs.update(tab.id, { active: true });
      await dire({ verification: (/connecte/i.test(fiche.raison || "") ? "Connecte-toi à ton compte " + P.nom : P.nom + " demande une vérification : résous-la") + " dans l'onglet " + P.nom + " ouvert, la suite reprendra toute seule." });
      fiche = await attendreDeblocage(tab.id, 20 * 60 * 1000);
      if (!fiche) throw new Error("La vérification " + P.nom + " n'a pas été résolue : relance quand tu veux, ce qui est déjà au panier ne sera pas remis.");
    }
    if (!fiche.pret || String(fiche.goods_id) !== a.gid) return { etat: "erreur", message: "Fiche " + P.nom + " introuvable (article retiré ?)." };
    var vs = fiche.variantes || [];
    var nom = function (x) { return String(x || "").slice(0, P.nomMax).trim().toLowerCase().replace(/\s+/g, " "); };
    var v = vs.length === 1 && !a.variante ? vs[0]
      : vs.filter(function (x) { return a.variante_id && x.id === a.variante_id; })[0]
      || vs.filter(function (x) { return a.variante && nom(x.nom) === nom(a.variante); })[0];
    if (!v && a.variante) return { etat: "erreur", message: "La variante « " + a.variante + " » n'existe plus sur " + P.nom + "." };
    if (!v) return vs.length ? { etat: "choisir", message: "Choisis la variante, puis relance.", variantes: vs } : { etat: "erreur", message: "Variantes illisibles sur la fiche " + P.nom + "." };
    if (Number(v.stock) === 0 && v.stock != null && v.stock !== "") return { etat: "erreur", message: "Épuisé sur " + P.nom + "." };

    if (partiel && !panier[v.id]) return { etat: "erreur", prix: v.prix, message: "Ton panier " + P.nom + " est trop long pour être relu en entier : regarde si cet article y est déjà, sinon ajoute-le à la main." };
    // Déjà au panier (clic précédent, ou mis à la main) : on ne met que ce qui manque
    var avant = voulus[v.id] || 0;
    voulus[v.id] = avant + a.qte;
    var manque = Math.min(a.qte, voulus[v.id] - (panier[v.id] || 0));
    if (manque <= 0) return { etat: "ok", message: "Déjà dans ton panier.", prix: v.prix };
    var raison = "";
    for (var essai = 0; essai < 2 && manque > 0; essai++) {
      if (essai) { await chrome.tabs.update(tab.id, { active: true }); await pause(2000); }   // 2e essai avec l'onglet affiché
      var r = await dansPage(P.cliquer, [v.id, manque]);
      raison = r.ok ? "" : r.raison;
      panier = await lirePanier();
      manque = Math.min(a.qte, voulus[v.id] - (panier[v.id] || 0));
    }
    if (manque > 0) return { etat: "erreur", prix: v.prix, message: (a.qte > 1 ? "Au panier : " + (a.qte - manque) + " sur " + a.qte + ". " : "") + (raison || P.nom + " ne l'a pas ajouté : essaie à la main.") };
    return { etat: "ok", message: "", prix: v.prix };
  }
}
