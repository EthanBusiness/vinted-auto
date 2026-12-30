// Lit TES commandes Shein et Temu (page « Mes commandes », dans ton navigateur et ta session) pour l'onglet Comptabilité.
// Lecture seule : rien n'est acheté, modifié ou annulé. Ni adresse, ni moyen de paiement, ni mot de passe ne sont envoyés.

// Injectée dans la page Shein : elle doit rester autonome. quoi = { page: 1 } (liste) ou { no: "GSO…" } (détail d'une commande)
async function lireCommandesShein(quoi) {
  try {
    var chemin = quoi.no ? "/user/orders/detail/" + encodeURIComponent(quoi.no) : "/user/orders/list?status_type=0&page=" + quoi.page;
    var rep = await fetch(chemin, { credentials: "include" });
    if (/\/(login|auth)/i.test(new URL(rep.url).pathname)) return { ok: false, connexion: true };
    if (/\/risk\/|captcha|challenge/i.test(rep.url)) return { ok: false, bloque: true };
    if (!rep.ok) return { ok: false, raison: "Shein a répondu " + rep.status + "." };
    var html = await rep.text();
    // Les données de la page sont dans « gbRawData = {…} » : on isole l'objet en suivant les accolades
    var donnees = null, re = /gbRawData\s*=\s*/g, m;
    while (!donnees && (m = re.exec(html))) {
      var i = m.index + m[0].length;
      if (html[i] !== "{") continue;
      var prof = 0, chaine = false;
      for (var j = i; j < html.length; j++) {
        var c = html[j];
        if (chaine) { if (c === "\\") j++; else if (c === '"') chaine = false; }
        else if (c === '"') chaine = true;
        else if (c === "{") prof++;
        else if (c === "}" && --prof === 0) break;
      }
      try { donnees = JSON.parse(html.slice(i, j + 1)); } catch (e) { /* pas celui-là */ }
    }
    if (!donnees || (quoi.no ? !donnees.orderInfo : !Array.isArray(donnees.order_list))) {
      if (/captcha|risk\/challenge/i.test(html.slice(0, 20000))) return { ok: false, bloque: true };
      return { ok: false, raison: "Page « Mes commandes » illisible (Shein l'a peut-être changée)." };
    }
    var montant = function (x) { return x && x.amount != null && x.amount !== "" ? Number(x.amount) : null; };
    if (!quoi.no) {
      return {
        ok: true, reste: donnees.order_list.length > 0 && quoi.vues + donnees.order_list.length < (Number(donnees.sum) || 0),
        commandes: donnees.order_list.map(function (o) {
          var arts = o.orderGoodsList || [];
          return {
            no: String(o.billno || ""), date: Number(o.addTime) || 0,
            articles: arts.length,
            // change dès qu'un article est envoyé, retourné ou remboursé : la commande est alors relue
            signature: [o.orderStatus].concat(arts.map(function (a) {
              return a.goods_id + ":" + (a.goods_sn_relation_goods_list || [a]).map(function (x) { return x.status; }).join(",");
            })).join("|")
          };
        })
      };
    }
    var info = donnees.orderInfo;
    var frais = 0;
    [info.finalShippingPrice || info.shippingPrice, info.handling_fee, (info.orderExtend || {}).insurancePrice].forEach(function (x) { frais += montant(x) || 0; });
    return {
      ok: true,
      commande: {
        no: String(info.billno || quoi.no), devise: info.currency_code || "", frais: Math.round(frais * 100) / 100,
        articles: (info.orderGoodsList || []).map(function (a) {
          var p = a.product || {};
          var img = String(p.goods_thumb || p.goods_img || a.goods_thumb || a.goods_img || "");
          return {
            goods_id: String(a.goods_id || p.goods_id || ""),
            skus: [p.goods_sn, a.display_goods_sn, a.goods_sn].filter(Boolean).map(String),
            titre: String(p.goods_name || a.goods_name || ""), variante: String(a.goods_attr || a.sku_attrs_contact_str || ""),
            photo: img.indexOf("//") === 0 ? "https:" + img : img,
            quantite: Number(a.quantity) || 0, prix: montant(a.avgPrice),       // payé par article, bons de réduction déduits
            etat: a.status != null ? Number(a.status) : null
          };
        })
      }
    };
  } catch (e) {
    return { ok: false, raison: "Lecture impossible : " + e.message };
  }
}

// Injectée dans la page Temu : elle doit rester autonome. quoi = { page: 1, suite } (liste) ou { no: "PO-…" } (détail).
// Relevé sur une vraie commande le 2026-12-30. Temu ne donne un état que pour la commande entière.
async function lireCommandesTemu(quoi) {
  try {
    if (/login/i.test(location.pathname)) return { ok: false, connexion: true };
    if (!quoi.no) {
      var rep = await fetch("/fr/api/bg/aristotle/user_order_list", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json;charset=UTF-8" },
        body: JSON.stringify({ type: "all", page: quoi.page, size: 10, need_has_next_page: true, offset_map: quoi.suite || null }) });
      var j = {};
      try { j = await rep.json(); } catch (e) { /* pas du JSON : traité comme illisible */ }
      if (!Array.isArray(j.view_orders)) {
        if (j.verify_auth_token || j.error_code === 54001) return { ok: false, bloque: true };
        if (rep.status === 401 || j.error_code === 40001) return { ok: false, connexion: true };
        return { ok: false, raison: "Page « Vos commandes » de Temu illisible (Temu l'a peut-être changée, ou tu n'es plus connecté)." };
      }
      return {
        ok: true, reste: !!j.has_next_page && j.view_orders.length > 0, suite: j.offset_map || null,
        commandes: j.view_orders.map(function (o) {
          var arts = o.order_list || [], nb = 0;
          arts.forEach(function (a) { nb += Number((a.order_goods || {}).goods_number) || 0; });
          // demande de retour ou de remboursement : les champs « after_sales » se remplissent
          var apres = JSON.stringify(arts.map(function (a) { return Object.keys(a).filter(function (k) { return /after_sales|refund/i.test(k) && a[k]; }).map(function (k) { return a[k]; }); }));
          return {
            no: String(o.parent_order_sn || ""), date: Number(o.parent_order_time) || 0, nb: nb, devise: (o.price_desc || {}).currency || "",
            articles: Number(o.parent_status) === 0 ? 0 : arts.length,          // 0 = pas encore payée
            signature: [o.parent_status, nb, (o.price_desc || {}).display_amount, apres.length].join("|")
          };
        })
      };
    }
    var r = await fetch("/fr/bgt_order_detail.html?parent_order_sn=" + encodeURIComponent(quoi.no), { credentials: "include" });
    if (/login/i.test(new URL(r.url).pathname)) return { ok: false, connexion: true };
    if (!r.ok) return { ok: false, raison: "Temu a répondu " + r.status + "." };
    var html = await r.text(), st = null, re = /rawData\s*=\s*/g, m;
    while (!st && (m = re.exec(html))) {
      var i = m.index + m[0].length;
      if (html[i] !== "{") continue;
      var prof = 0, chaine = false;
      for (var k = i; k < html.length; k++) {
        var c = html[k];
        if (chaine) { if (c === "\\") k++; else if (c === '"') chaine = false; }
        else if (c === '"') chaine = true;
        else if (c === "{") prof++;
        else if (c === "}" && --prof === 0) break;
      }
      try { st = JSON.parse(html.slice(i, k + 1)).store || null; } catch (e) { /* pas celui-là */ }
    }
    if (st && st.error && st.error.verifyAuthToken) return { ok: false, bloque: true };
    var arts = (st || {}).orderInfoList;
    if (!Array.isArray(arts) || !arts.length) return { ok: false, raison: "Détail d'une commande Temu illisible (Temu l'a peut-être changé)." };
    // Payé = le total de la commande (frais d'importation compris, réductions déduites), réparti entre les articles, en centimes
    var total = Math.round(Number((((st.paymentInfo || {}).paymentOrderItem || {}).value || {}).displayAmount) * 100), base = 0;
    arts.forEach(function (a) { base += Number(a.goodsPrice) * Number(a.goodsNumber); });
    var reduction = total < base ? total / base : 1, compte = 0;
    var prix = arts.map(function (a) { var p = Math.floor(Number(a.goodsPrice) * reduction); compte += p * Number(a.goodsNumber); return p; });
    // États de Temu (leur propre liste) : 1, 2, 8, 9 en préparation, 3 expédiée, 4 reçue, 5 remboursement en cours, 6 remboursée,
    // 7 annulée, 10 et 11 en partie expédiée ou reçue. Ramenés à ceux de Shein, que le site connaît.
    var etat = { 1: 23, 2: 23, 3: 16, 4: 18, 5: 126, 6: 7, 7: 7, 8: 23, 9: 23, 10: 23, 11: 16 }[st.parentStatus];
    return {
      ok: true,
      commande: {
        no: quoi.no, frais: isNaN(total) ? (etat === 7 ? 0 : null) : Math.round(total - compte) / 100,
        apres_vente: etat !== 7 && etat !== 126 && arts.some(function (a) { return (a.afterSalesInfoList || []).length > 0; }),
        articles: arts.map(function (a, n) {
          return {
            goods_id: String(a.goodsId || ""), skus: [], titre: String(a.goodsName || ""), variante_id: String(a.skuId || ""),
            variante: String(a.spec || "").replace(/Taille de l['’]étiquette\s*:\s*/gi, ""), photo: String(a.thumbUrl || ""),
            quantite: Number(a.goodsNumber) || 0, prix: isNaN(prix[n]) ? null : prix[n] / 100, etat: etat == null ? null : etat
          };
        })
      }
    };
  } catch (e) {
    return { ok: false, raison: "Lecture impossible : " + e.message };
  }
}

var ACHATS = {
  shein: { nom: "Shein", url: "https://fr.shein.com/user/orders/list", lire: lireCommandesShein, pause: "achatsPause" },
  temu: { nom: "Temu", url: "https://www.temu.com/fr/bgt_orders.html", lire: lireCommandesTemu, pause: "achatsPauseTemu" }
};
var achatsEnCours = false, achatsAuto = false, achatsDemandes = false;
var PAUSE_ACHATS = 4 * 3600 * 1000;      // relecture automatique ratée (pas connecté, vérification…) : ce Chrome n'insiste pas

// Ce Chrome peut-il relire les commandes de cette boutique maintenant ? Pas pendant une autre lecture, ni juste après un échec.
async function librePourAchats(b) {
  if (achatsEnCours || panierEnCours || enCours || file.length) return false;
  var cle = ACHATS[b].pause, d = await chrome.storage.local.get(cle);
  return !(d[cle] > Date.now());
}

// Clic d'Ethan pendant une lecture automatique : on relit juste après, elle a pu passer avant son dernier achat.
async function lireAchatsDemande() {
  if (achatsDemandes || (achatsEnCours && !achatsAuto)) return;
  achatsDemandes = true;
  while (achatsEnCours) await pause(1000);
  achatsDemandes = false;
  var bs = ["shein"];
  try { bs = await boutiquesDuSite("/api/compta/boutiques"); } catch (e) { /* au moins Shein */ }
  for (var i = 0; i < bs.length; i++) await lireAchats(false, bs[i]);       // l'échec de l'une n'empêche pas l'autre
}

async function boutiquesDuSite(chemin) {
  var base = await site(), rep = await fetch(base + chemin, { headers: await entetes(base) });
  if (!rep.ok) throw new Error("Le site a répondu " + rep.status + ".");
  return (await rep.json()).boutiques.filter(function (b) { return ACHATS[b]; });
}

// Renvoie true si tout a été lu, sinon le message d'erreur (déjà envoyé au site).
// auto : lecture lancée toute seule. Elle ne met jamais l'onglet devant et ne le laisse pas ouvert.
async function lireAchats(auto, b) {
  b = b || "shein";
  var B = ACHATS[b], nom = B.nom;
  var dire = function (d) { return envoyer("/api/compta/achats", Object.assign({ boutique: b }, d)); };
  if (achatsEnCours) return "Une lecture de tes commandes est déjà en cours.";
  achatsEnCours = true;
  achatsAuto = !!auto;
  var tab = null;
  var lire = async function (quoi) {
    for (var essai = 0; ; essai++) {
      var res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: B.lire, args: [quoi] });
      var r = (res && res[0] && res[0].result) || { ok: false, raison: nom + " ne répond pas." };
      if (r.ok) return r;
      if (auto && r.connexion) throw new Error("Relecture automatique impossible : connecte-toi à ton compte " + nom + " dans Chrome, puis clique sur « Lire mes achats ».");
      if (auto && r.bloque) throw new Error("Relecture automatique impossible : " + nom + " demande une vérification. Clique sur « Lire mes achats » pour la résoudre.");
      if (r.connexion) throw new Error("Connecte-toi à ton compte " + nom + " dans ce Chrome, puis relance la lecture.");
      if (r.bloque) {
        await chrome.tabs.update(tab.id, { active: true });
        throw new Error(nom + " demande une vérification : résous-la dans l'onglet " + nom + " ouvert, puis relance la lecture.");
      }
      if (essai >= 2) throw new Error(r.raison);
      await pause(4000);
    }
  };
  var garderOnglet = false;
  try {
    await dire({ debut: true });
    var base = await site();
    var rep = await fetch(base + "/api/compta/a-lire?boutique=" + b, { headers: await entetes(base) });
    if (!rep.ok) throw new Error("Le site a répondu " + rep.status + ".");
    var aLire = await rep.json();
    tab = await chrome.tabs.create({ url: B.url, active: false });
    await attendreChargement(tab.id, 45000);

    // 1. La liste, de la commande la plus récente à la plus ancienne
    var liste = {}, vues = 0, suite = null;
    for (var page = 1; page <= 200; page++) {
      var l = await lire({ page: page, vues: vues, suite: suite });
      suite = l.suite || null;
      vues += l.commandes.length;
      l.commandes.forEach(function (c) { if (c.no && c.articles && c.date >= aLire.depuis) liste[c.no] = c; });
      var derniere = l.commandes[l.commandes.length - 1];
      if (!derniere || !l.reste || derniere.date < aLire.depuis) break;
      await pause(1500 + Math.random() * 1500);
    }
    // Temu déconnecté peut répondre « aucune commande » : on ne croit pas une liste vide quand on en connaissait
    if (b === "temu" && !vues && Object.keys(aLire.connues).length) throw new Error("Temu ne montre plus aucune commande : vérifie que tu es connecté à ton compte Temu dans ce Chrome, puis relance la lecture.");
    // 2. Le détail (prix payé par article) des commandes nouvelles ou qui ont changé
    var aFaire = Object.keys(liste).filter(function (no) { return aLire.connues[no] !== liste[no].signature; });
    await dire({ total: aFaire.length, faites: 0 });
    for (var i = 0; i < aFaire.length; i++) {
      var no = aFaire[i];
      var c = (await lire({ no: no })).commande;
      c.date = liste[no].date;
      c.signature = liste[no].signature;
      if (liste[no].devise) c.devise = liste[no].devise;
      if (liste[no].nb != null) c.nb = liste[no].nb;
      await dire({ commandes: [c], total: aFaire.length, faites: i + 1 });
      await pause(1500 + Math.random() * 1500);
    }
    await dire({ fini: true });
    await chrome.storage.local.remove(B.pause);
    return true;
  } catch (e) {
    if (auto) { var p = {}; p[B.pause] = Date.now() + PAUSE_ACHATS; await chrome.storage.local.set(p); }
    garderOnglet = !auto && /vérification|onnecte-toi|connecté/.test(String(e.message));
    try { await dire({ erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
    return String(e.message || e);
  } finally {
    achatsEnCours = achatsAuto = false;
    try { if (tab && !garderOnglet) await chrome.tabs.remove(tab.id); } catch (e3) { /* déjà fermé */ }
  }
}
