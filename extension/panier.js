// Met au panier Shein les articles vendus qu'il reste à acheter (onglet « À acheter »), dans TON navigateur et TA session.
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
  var i = m.index + m[0].length, prof = 0, chaine = false, j;
  for (j = i; j < html.length; j++) {
    var c = html[j];
    if (chaine) { if (c === "\\") j++; else if (c === '"') chaine = false; }
    else if (c === '"') chaine = true;
    else if (c === "{") prof++;
    else if (c === "}" && --prof === 0) break;
  }
  var infos;
  try { infos = JSON.parse(html.slice(i, j + 1)).originCartInfo; } catch (e) { return null; }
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

var panierEnCours = false;

async function remplirPanier() {
  if (panierEnCours) return;
  panierEnCours = true;
  var tab = null;
  var dire = function (d) { return envoyer("/api/panier/suivi", d); };
  var dansPage = async function (func, args) {
    var res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: func, args: args || [] });
    return (res && res[0] && res[0].result) || { ok: false, raison: "Shein ne répond pas." };
  };
  var lirePanier = async function () {
    for (var essai = 0; essai < 3; essai++) {
      var r = await dansPage(telechargerPanierShein);
      var q = r.ok ? quantitesPanier(r.html) : null;
      if (q) return q;
      await pause(3000);
    }
    throw new Error("Ton panier Shein est illisible (vérification demandée, ou page changée) : ouvre-le, regarde s'il est bon, puis relance.");
  };
  try {
    // 1. Tes commandes Shein d'abord : ce qui est déjà commandé ne doit pas être racheté
    while (achatsEnCours) await pause(2000);
    var lu = await lireAchats();
    if (lu !== true) throw new Error(lu);
    // 2. La liste, une fois les ventes relues
    var base = await site(), j = {};
    for (var tour = 0; ; tour++) {
      var rep = await fetch(base + "/api/panier/a-mettre", { headers: await entetes(base) });
      j = await rep.json();
      if (!rep.ok) throw new Error(j.erreur || "Le site a répondu " + rep.status + ".");
      if (j.articles) break;
      if (tour >= 80) throw new Error("Tes ventes Scalency n'ont pas pu être relues : réessaie.");
      await pause(3000);
    }
    if (!j.articles.length) { await dire({ fini: true }); return; }
    tab = await chrome.tabs.create({ url: "https://fr.shein.com/cart", active: false });
    await attendreChargement(tab.id, 45000);
    var panier = await lirePanier(), voulus = {};

    // 3. Un article après l'autre, doucement (Shein affiche une vérification si on va trop vite)
    for (var i = 0; i < j.articles.length; i++) {
      var a = j.articles[i];
      if (i) await pause(5000 + Math.random() * 5000);
      var resultat = await mettreAuPanier(a);
      await dire({ resultat: Object.assign({ cle: a.cle, gid: a.gid }, resultat) });
    }
    await dire({ fini: true });
    await chrome.tabs.update(tab.id, { url: "https://fr.shein.com/cart", active: true });
  } catch (e) {
    try { await dire({ erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
    try { if (tab) await chrome.tabs.update(tab.id, { active: true }); } catch (e3) { /* onglet fermé */ }
  } finally {
    panierEnCours = false;
  }

  async function mettreAuPanier(a) {
    await chrome.tabs.update(tab.id, { url: a.lien });
    await pause(1500);                       // laisse la page d'avant disparaître
    await attendreChargement(tab.id, 45000);
    var fiche = await lireOnglet(tab.id);
    if (fiche.bloque) {
      await chrome.tabs.update(tab.id, { active: true });
      await dire({ verification: "Shein demande une vérification : résous-la dans l'onglet Shein ouvert, la suite reprendra toute seule." });
      fiche = await attendreDeblocage(tab.id, 20 * 60 * 1000);
      if (!fiche) throw new Error("La vérification Shein n'a pas été résolue : relance quand tu veux, ce qui est déjà au panier ne sera pas remis.");
    }
    if (!fiche.pret || String(fiche.goods_id) !== a.gid) return { etat: "erreur", message: "Fiche Shein introuvable (article retiré ?)." };
    var vs = fiche.variantes || [];
    var nom = function (x) { return String(x || "").slice(0, 60).trim().toLowerCase().replace(/\s+/g, " "); };
    var v = vs.length === 1 && !a.variante ? vs[0]
      : vs.filter(function (x) { return a.variante_id && x.id === a.variante_id; })[0]
      || vs.filter(function (x) { return a.variante && nom(x.nom) === nom(a.variante); })[0];
    if (!v && a.variante) return { etat: "erreur", message: "La variante « " + a.variante + " » n'existe plus sur Shein." };
    if (!v) return vs.length ? { etat: "choisir", message: "Choisis la variante, puis relance.", variantes: vs } : { etat: "erreur", message: "Variantes illisibles sur la fiche Shein." };
    if (Number(v.stock) === 0 && v.stock != null && v.stock !== "") return { etat: "erreur", message: "Épuisé sur Shein." };

    // Déjà au panier (clic précédent, ou mis à la main) : on ne met que ce qui manque
    var avant = voulus[v.id] || 0;
    voulus[v.id] = avant + a.qte;
    var manque = Math.min(a.qte, voulus[v.id] - (panier[v.id] || 0));
    if (manque <= 0) return { etat: "ok", message: "Déjà dans ton panier.", prix: v.prix };
    var raison = "";
    for (var essai = 0; essai < 2 && manque > 0; essai++) {
      if (essai) { await chrome.tabs.update(tab.id, { active: true }); await pause(2000); }   // 2e essai avec l'onglet affiché
      var r = await dansPage(cliquerAjouterShein, [v.id, manque]);
      raison = r.ok ? "" : r.raison;
      panier = await lirePanier();
      manque = Math.min(a.qte, voulus[v.id] - (panier[v.id] || 0));
    }
    if (manque > 0) return { etat: "erreur", prix: v.prix, message: (a.qte > 1 ? "Au panier : " + (a.qte - manque) + " sur " + a.qte + ". " : "") + (raison || "Shein ne l'a pas ajouté : essaie à la main.") };
    return { etat: "ok", message: "", prix: v.prix };
  }
}
