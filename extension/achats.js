// Lit TES commandes Shein (page « Mes commandes », dans ton navigateur et ta session) pour l'onglet Comptabilité.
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
        ok: true, total: Number(donnees.sum) || 0,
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

var achatsEnCours = false, achatsAuto = false, achatsDemandes = false;
var PAUSE_ACHATS = 4 * 3600 * 1000;      // relecture automatique ratée (pas connecté à Shein, vérification…) : ce Chrome n'insiste pas

// Ce Chrome peut-il relire les commandes Shein maintenant ? Pas pendant une autre lecture, ni juste après un échec.
async function librePourAchats() {
  if (achatsEnCours || panierEnCours || enCours || file.length) return false;
  var d = await chrome.storage.local.get("achatsPause");
  return !(d.achatsPause > Date.now());
}

// Clic d'Ethan pendant une lecture automatique : on relit juste après, elle a pu passer avant son dernier achat.
async function lireAchatsDemande() {
  if (achatsDemandes || (achatsEnCours && !achatsAuto)) return;
  achatsDemandes = true;
  while (achatsEnCours) await pause(1000);
  achatsDemandes = false;
  await lireAchats();
}

// Renvoie true si tout a été lu, sinon le message d'erreur (déjà envoyé au site).
// auto : lecture lancée toute seule. Elle ne met jamais l'onglet Shein devant et ne le laisse pas ouvert.
async function lireAchats(auto) {
  if (achatsEnCours) return "Une lecture de tes commandes Shein est déjà en cours.";
  achatsEnCours = true;
  achatsAuto = !!auto;
  var tab = null;
  var lire = async function (quoi) {
    for (var essai = 0; ; essai++) {
      var res = await chrome.scripting.executeScript({ target: { tabId: tab.id }, world: "MAIN", func: lireCommandesShein, args: [quoi] });
      var r = (res && res[0] && res[0].result) || { ok: false, raison: "Shein ne répond pas." };
      if (r.ok) return r;
      if (auto && r.connexion) throw new Error("Relecture automatique impossible : connecte-toi à ton compte Shein dans Chrome, puis clique sur « Lire mes achats Shein ».");
      if (auto && r.bloque) throw new Error("Relecture automatique impossible : Shein demande une vérification. Clique sur « Lire mes achats Shein » pour la résoudre.");
      if (r.connexion) throw new Error("Connecte-toi à ton compte Shein dans ce Chrome, puis relance la lecture.");
      if (r.bloque) {
        await chrome.tabs.update(tab.id, { active: true });
        throw new Error("Shein demande une vérification : résous-la dans l'onglet Shein ouvert, puis relance la lecture.");
      }
      if (essai >= 2) throw new Error(r.raison);
      await pause(4000);
    }
  };
  var garderOnglet = false;
  try {
    await envoyer("/api/compta/achats", { debut: true });
    var base = await site();
    var rep = await fetch(base + "/api/compta/a-lire", { headers: await entetes(base) });
    if (!rep.ok) throw new Error("Le site a répondu " + rep.status + ".");
    var aLire = await rep.json();
    tab = await chrome.tabs.create({ url: "https://fr.shein.com/user/orders/list", active: false });
    await attendreChargement(tab.id, 45000);

    // 1. La liste, de la commande la plus récente à la plus ancienne
    var liste = {}, vues = 0;
    for (var page = 1; page <= 200; page++) {
      var l = await lire({ page: page });
      vues += l.commandes.length;
      l.commandes.forEach(function (c) { if (c.no && c.articles && c.date >= aLire.depuis) liste[c.no] = c; });
      var derniere = l.commandes[l.commandes.length - 1];
      if (!derniere || vues >= l.total || derniere.date < aLire.depuis) break;
      await pause(1500 + Math.random() * 1500);
    }
    // 2. Le détail (prix payé par article) des commandes nouvelles ou qui ont changé
    var aFaire = Object.keys(liste).filter(function (no) { return aLire.connues[no] !== liste[no].signature; });
    await envoyer("/api/compta/achats", { total: aFaire.length, faites: 0 });
    for (var i = 0; i < aFaire.length; i++) {
      var no = aFaire[i];
      var c = (await lire({ no: no })).commande;
      c.date = liste[no].date;
      c.signature = liste[no].signature;
      await envoyer("/api/compta/achats", { commandes: [c], total: aFaire.length, faites: i + 1 });
      await pause(1500 + Math.random() * 1500);
    }
    await envoyer("/api/compta/achats", { fini: true });
    await chrome.storage.local.remove("achatsPause");
    return true;
  } catch (e) {
    if (auto) await chrome.storage.local.set({ achatsPause: Date.now() + PAUSE_ACHATS });
    garderOnglet = !auto && /vérification|Connecte-toi/.test(String(e.message));
    try { await envoyer("/api/compta/achats", { erreur: String(e.message || e) }); } catch (e2) { /* site fermé */ }
    return String(e.message || e);
  } finally {
    achatsEnCours = achatsAuto = false;
    try { if (tab && !garderOnglet) await chrome.tabs.remove(tab.id); } catch (e3) { /* déjà fermé */ }
  }
}
