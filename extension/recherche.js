// Onglet « Recherche produits » : lit les pages de résultats Shein et Temu, puis la fiche et les avis des articles retenus. Lancé par
// Ethan, une page à la fois, dans TON Chrome. Vérification anti-robot : Ethan la résout lui-même, jamais l'extension.

// Injectée dans la page de résultats Shein (autonome). Relevé sur le vrai Shein le 2026-12-30 : 20 articles dans gbRawData.
function lireResultatsShein() {
  var t = document.body ? document.body.innerText || "" : "";
  if (/captcha|\/risk\//i.test(document.title + " " + location.pathname) ||
    /v[ée]rifier que vous [êe]tes humain|je suis humain|verify (that )?you are (a )?human|i am human/i.test(t)) return { bloque: true };
  var liste = ((((window.gbRawData || {}).results || {}).bffProductsInfo) || {}).products;
  if (!Array.isArray(liste)) return { pret: false, raison: "Résultats Shein introuvables sur la page." };
  return { pret: true, articles: liste.filter(function (a) { return a && a.goods_id && String(a.is_on_sale) !== "0"; }).map(function (a) {
    var image = String(a.goods_img || "").replace(/^\/\//, "https://").replace(/^http:/, "https:");
    var lien = String(a.detail_url || "").split("?")[0];
    if (!/-p-\d+/.test(lien)) lien = "/article-p-" + a.goods_id + ".html";
    return { goods_id: String(a.goods_id), lien: new URL(lien, location.origin).href, titre: a.goods_name || "", image: image,
      prix: (a.salePrice || {}).amount || "", note: a.comment_rank_average || "", nb_avis: a.comment_num || 0, ventes: null };
  }) };
}

// Injectée dans la page de résultats Temu (autonome). Relevé sur le vrai Temu le 2026-12-30 : 20 articles dans rawData.store.goodsList.
function lireResultatsTemu() {
  var st = (window.rawData || {}).store || {}, debut = (document.body ? document.body.innerText || "" : "").slice(0, 5000);
  if (/login\.html|bgn_verification/i.test(location.pathname) || (st.error && (st.error.verifyAuthToken || st.error.errorCode)) ||
    /v[ée]rification de (la )?s[ée]curit[ée]|security verification|compl[ée]ter le puzzle/i.test(debut)) return { bloque: true };
  if (!Array.isArray(st.goodsList)) return { pret: false, raison: "Résultats Temu introuvables sur la page." };
  // « 5.2K+ », « 95K+ », « 1,2M+ », « 2 140 », « 53 »
  var nombre = function (t) {
    var m = /(\d[\d\s\u00a0\u202f]*(?:[.,]\d+)?)\s*(k|m(?!\w)|mille|millions?)?/i.exec(String(t == null ? "" : t));
    if (!m) return null;
    var u = (m[2] || "").toLowerCase(), n = m[1].replace(/\s/g, "");
    if (!u) return parseInt(n.replace(/[.,]/g, ""), 10);
    return Math.round(parseFloat(n.replace(",", ".")) * (u === "k" || u === "mille" ? 1000 : 1e6));
  };
  return { pret: true, articles: st.goodsList.map(function (g) { return (g && g.data) || {}; }).filter(function (d) { return d.goodsId; }).map(function (d) {
    var c = d.comment || {}, prix = d.priceInfo || {}, lien = String(d.seoLinkUrl || d.linkUrl || "").split("?")[0];
    if (!/-g-\d{6,}\.html/.test(lien)) lien = "/fr/goods.html?goods_id=" + d.goodsId;
    var image = String(d.thumbUrl || (d.image || {}).url || "").split("?")[0];
    return { goods_id: String(d.goodsId), lien: new URL(lien, location.origin + "/fr/").href, titre: d.title || "", image: image,
      prix: prix.price ? (prix.price / 100).toFixed(2) : prix.priceStr || "", note: c.goodsScore || "", nb_avis: nombre(c.commentNumTips) || 0,
      ventes: nombre(d.salesNum || d.salesTip) };
  }) };
}

async function faireRecherche(p) {
  if (p.type === "fiche") return lireAvis(p);       // fiche et photos d'avis d'un coup, comme « Chercher les photos d'avis »
  var temu = estTemu(p.lien), tab = null, avant = null;
  var lire = async function () {
    try {
      var r = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: temu ? lireResultatsTemu : lireResultatsShein });
      return (r && r[0] && r[0].result) || { pret: false, raison: "Page non chargée." };
    } catch (e) { return { pret: false, raison: String(e.message || e), ferme: /no tab/i.test(String(e.message || e)) }; }
  };
  var attendre = async function (fois) {
    var r = null;
    for (var i = 0; i < fois; i++) { r = await lire(); if (r.pret || r.bloque || r.ferme) break; await pause(1500); }
    return r;
  };
  try {
    tab = await chrome.tabs.create({ url: p.lien, active: false });
    await attendreChargement(tab.id, 45000);
    var res = await attendre(14);
    if (res.bloque) {
      avant = (await chrome.tabs.query({ active: true, lastFocusedWindow: true }))[0];
      await chrome.tabs.update(tab.id, { active: true });
      await envoyer(p.chemin, { verification: true });
      var limite = Date.now() + 20 * 60 * 1000;
      while (Date.now() < limite && !res.pret && !res.ferme) { await pause(3000); res = await lire(); }
      if (res.pret) await envoyer(p.chemin, { reprise: true });
      else return await envoyer(p.chemin, { puzzle: true });
    }
    await envoyer(p.chemin, res.pret ? { articles: res.articles } : { erreur: res.raison || "Page illisible." });
  } catch (e) {
    try { await envoyer(p.chemin, { erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
  } finally {
    try { if (tab) await chrome.tabs.remove(tab.id); } catch (e3) { /* déjà fermé */ }
    try { if (avant) await chrome.tabs.update(avant.id, { active: true }); } catch (e4) { /* rien */ }
  }
}
