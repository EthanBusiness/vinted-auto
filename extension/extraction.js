// Lit la fiche produit Shein ouverte (dans TON navigateur, connecté à TON compte Shein).
// Cette fonction est injectée dans la page Shein : elle doit rester autonome.
function extraireFicheShein() {
  try {
    var g = window.gbRawData;
    var m = g && g.modules;
    if (!m || !m.productInfo) {
      var bloque = /captcha|verify|vérif|robot|risk/i.test(document.title + " " + location.href);
      return { pret: false, bloque: bloque, raison: bloque ? "Shein demande une vérification (captcha)." : "Page pas encore chargée ou ce n'est pas une fiche produit." };
    }
    var pi = m.productInfo || {};
    var https = function (u) {
      u = String(u || "");
      if (u.indexOf("//") === 0) u = "https:" + u;
      return u.replace(/^http:/, "https:");
    };
    var original = function (u) {
      // ..._thumbnail_900x.webp -> ....jpg (photo en pleine taille)
      return https(u).replace(/_thumbnail_\d+x\d*/, "").replace(/_square(?=\.\w+$)/, "").replace(/\.(webp|png|jpeg)$/i, ".jpg");
    };
    var uniques = function (a) {
      var vu = {}, r = [];
      a.forEach(function (x) { if (x && !vu[x]) { vu[x] = 1; r.push(x); } });
      return r;
    };
    var texte = function (el) { return el ? (el.innerText || "").replace(/\s+/g, " ").trim() : ""; };

    // Photos de la couleur affichée (skcImages). Les spuImages contiennent souvent le tableau des tailles
    // et des images de texte : on ne s'en sert que s'il manque des photos.
    var img = pi.currentSkcImgInfo || {};
    var couleurImgs = uniques((img.skcImages || []).map(original));
    var images = couleurImgs.concat((img.spuImages || []).map(original));
    if (!images.length && pi.goods_img) images.push(original(pi.goods_img));
    images = uniques(images).slice(0, 30);

    // Couleur affichée
    var couleur = "";
    var info = ((m.saleAttr || {}).mainSaleAttribute || {}).info || [];
    for (var i = 0; i < info.length; i++) {
      if (String(info[i].goods_id) === String(pi.goods_id)) couleur = info[i].attr_value || "";
    }

    // Caractéristiques (composition, coupe, col…)
    var desc = pi.productDescriptionInfo || {};
    var details = desc.productDetails || [];
    var parNom = {};
    var ordre = [];
    details.forEach(function (d) {
      if (!d || !d.attr_name) return;
      var nom = String(d.attr_name).trim();
      if (!parNom[nom]) { parNom[nom] = []; ordre.push(nom); }
      if (parNom[nom].indexOf(d.attr_value) < 0) parNom[nom].push(d.attr_value);
    });
    var attributs = ordre.map(function (n) { return n + " : " + parNom[n].join(", "); });
    if (!couleur && parNom["Couleur"]) couleur = parNom["Couleur"].join(", ");

    // Tailles et mesures
    var tailles = [];
    var si = ((m.saleAttr || {}).sizeInfo || {}).sizeInfo || [];
    si.forEach(function (s) {
      var mesures = {};
      Object.keys(s).forEach(function (k) {
        if (/attr_|^id$/i.test(k)) return;
        var v = String(s[k] || "").trim();
        if (/\d/.test(v) && /cm|inch|"/.test(v)) mesures[k.trim()] = v;
      });
      tailles.push({ taille: s.attr_value_name || s.attr_value_name_en || "", mesures: mesures });
    });
    if (!tailles.length) {
      document.querySelectorAll(".product-intro__size-radio").forEach(function (e) { tailles.push({ taille: texte(e), mesures: {} }); });
    }

    // Taille sélectionnée sur la page (si tu en as choisi une)
    var choisie = texte(document.querySelector(".product-intro__size-radio_active, [class*='size-radio_active'], [class*='size-radio--active']"));

    // Toutes les variantes (taille / modèle) avec LEUR prix : Shein ne met pas la taille choisie dans le lien,
    // donc le logiciel doit connaître le prix de chaque variante pour prendre la bonne.
    var variantes = [];
    try {
      var skus = (((m.saleAttr || {}).multiLevelSaleAttribute || {}).sku_list) || [];
      // Le prix d'une variante est rangé à des endroits différents selon les pages Shein : on les essaie tous
      var prixDe = function (k) {
        var cands = [k.priceInfo && k.priceInfo.salePrice, k.price && k.price.salePrice, k.mall_price && k.mall_price[0] && k.mall_price[0].salePrice,
          k.mall_price && k.mall_price[0] && k.mall_price[0].price && k.mall_price[0].price.salePrice, k.salePrice, k.sale_price, k.price];
        for (var c = 0; c < cands.length; c++) {
          var x = cands[c];
          if (!x) continue;
          if (typeof x === "string" || typeof x === "number") { if (/\d/.test(String(x))) return String(x); continue; }
          if (x.amount || x.amountWithSymbol || x.usdAmount) return String(x.amount || x.amountWithSymbol);
        }
        return "";
      };
      // Photo propre à chaque variante (celle que Shein affiche quand on clique dessus) : currentSkcImgInfo.skuImages[sku_code]
      var skuImgs = img.skuImages || {};
      var imageDe = function (code) {
        var x = skuImgs[code];
        if (Array.isArray(x)) x = x[0];
        if (x && typeof x === "object") x = x.origin_image || x.image_url || x.url || x.src || "";
        return x ? original(x) : "";
      };
      // Toutes les photos de cette variante : sur le site, on choisit celles qui montrent le vrai article
      var imagesDe = function (code) {
        return uniques([].concat(skuImgs[code] || []).map(function (x) {
          if (x && typeof x === "object") x = x.origin_image || x.image_url || x.url || x.src || "";
          return x ? original(x) : "";
        })).slice(0, 8);
      };
      // Dimensions de chaque valeur (« Longueur : 40 cm, Hauteur : 40 cm ») : c'est souvent ce qui distingue A, B, C
      var mesuresDe = {};
      ((((m.saleAttr || {}).multiLevelSaleAttribute || {}).skc_sale_attr) || []).forEach(function (a) {
        (a.attr_value_list || []).forEach(function (v) {
          var l = [];
          (v.attrDescPopUp || []).forEach(function (pop) {
            (pop.bindAttrData || []).forEach(function (b) { if (b && b.attrNameKey && b.attrNameValue) l.push(b.attrNameKey + " : " + b.attrNameValue); });
          });
          if (l.length) mesuresDe[String(v.attr_value_id)] = l.join(", ");
        });
      });
      skus.forEach(function (k) {
        var noms = (k.sku_sale_attr || []).map(function (x) { return x.attr_value_name || x.attr_value_name_en || ""; }).filter(Boolean);
        var mes = (k.sku_sale_attr || []).map(function (x) { return mesuresDe[String(x.attr_value_id)] || ""; }).filter(Boolean);
        variantes.push({ nom: noms.join(" / "), prix: prixDe(k), stock: k.stock, id: String(k.sku_code || ""),
          image: imageDe(k.sku_code), images: imagesDe(k.sku_code), mesures: mes.join(" ; ") });
      });
    } catch (e) { /* rien */ }
    // Les autres couleurs : chez Shein chaque couleur a sa propre page (ses photos, son prix)
    var couleursDispo = [];
    info.forEach(function (c) {
      if (!c || !c.goods_id || !c.attr_value) return;
      var l = location.origin + location.pathname.replace(/-p-\d+/, "-p-" + c.goods_id);
      if (l.indexOf("-p-" + c.goods_id) < 0) return;
      couleursDispo.push({ nom: c.attr_value, goods_id: String(c.goods_id), lien: l, image: c.goods_color_image ? https(c.goods_color_image) : "" });
    });
    var nomsVariantes = variantes.map(function (v) { return v.nom; });
    var varianteChoisie = nomsVariantes.indexOf(choisie) >= 0 ? choisie : "";

    // Prix affiché pour TON compte
    var prix = texte(document.querySelector(".productPrice__main, [class*='productPrice__main'], .product-intro__head-mainprice, [class*='from-price']"));
    if (!prix) {
      var ps = ((m.priceInfo || {}).salePrice || {}).amountWithSymbol;
      if (ps) prix = ps;
    }

    // Catégorie Shein
    var cat = pi.cate_name || "";
    try {
      var ci = pi.cateInfos || {};
      if (ci[pi.cat_id] && ci[pi.cat_id].category_name) cat = ci[pi.cat_id].category_name;
    } catch (e) { /* rien */ }

    // Note et nombre d'avis (Shein ne donne pas ses ventes) : bloc « aggregateRating » de la page, relevé le 2026-12-30
    var noteShein = "", nbAvisShein = null;
    document.querySelectorAll('script[type="application/ld+json"]').forEach(function (s) {
      var a = /"aggregateRating"\s*:\s*(\{[^}]*\})/.exec(s.textContent || "");
      if (!a || nbAvisShein !== null) return;
      noteShein = (/"ratingValue"\s*:\s*"?([\d.]+)/.exec(a[1]) || [])[1] || "";
      nbAvisShein = (/"reviewCount"\s*:\s*"?(\d+)/.exec(a[1]) || [])[1] || null;
    });

    var h1 = document.querySelector("h1");
    var lien = location.origin + location.pathname;
    return {
      pret: true,
      lien: lien,
      goods_id: String(pi.goods_id || ""),
      sku: String(pi.goods_sn || ""),
      titre: pi.goods_name || texte(h1) || document.title,
      couleur: couleur,
      categorie: cat,
      cat_id: String(pi.cat_id || ""),
      prix: prix,
      images: images,
      attributs: attributs.slice(0, 60),
      tailles: tailles.slice(0, 30),
      nb_photos_couleur: couleurImgs.length,
      taille_choisie: choisie,
      variantes: variantes.slice(0, 60),
      en_vente: String(pi.is_on_sale == null ? "" : pi.is_on_sale),      // « 0 » = article retiré de la vente
      stock_total: pi.stock,
      variante_choisie: varianteChoisie,
      note: noteShein, nb_avis: nbAvisShein,
      couleurs_dispo: couleursDispo.slice(0, 30),
      description: String(desc.goods_desc || "").replace(/<[^>]+>/g, " ").slice(0, 3000)
    };
  } catch (e) {
    return { pret: false, bloque: false, raison: "Lecture impossible : " + e.message };
  }
}

// Lit la fiche produit Temu ouverte (dans TON navigateur, connecté à TON compte Temu).
// Temu change souvent la forme de ses pages : on cherche les infos à plusieurs endroits
// (données de la page, balises de partage, JSON-LD, puis la page elle-même). Fonction autonome elle aussi.
function extraireFicheTemu() {
  try {
    var url = location.href;
    if (/login\.html/i.test(location.pathname)) {
      return { pret: false, bloque: true, raison: "Temu demande de te connecter : connecte-toi à ton compte Temu dans Chrome, puis clique sur « Relire »." };
    }
    // Vérification de sécurité (puzzle) : Temu la signale dans rawData.store.error (verifyAuthToken) et l'affiche par-dessus la page
    var erreurTemu = (((window.rawData || {}).store || {}).error) || null;
    var puzzle = /v[ée]rification de (la )?s[ée]curit[ée]|security verification|compl[ée]ter le puzzle/i.test((document.body && document.body.innerText || "").slice(0, 5000));
    if ((erreurTemu && (erreurTemu.verifyAuthToken || erreurTemu.errorCode)) || puzzle ||
        // le nom d'un article peut contenir « challenge » ou « vérif » : on ne s'y fie pas sur une fiche
        (!/-g-\d{6,}\.html|goods\.html/.test(location.pathname) && /captcha|verif|challenge/i.test(location.pathname + " " + document.title))) {
      return { pret: false, bloque: true, raison: "Temu demande une vérification de sécurité (puzzle) : résous-la dans l'onglet Temu ouvert, puis clique sur « Relire »." };
    }
    var texte = function (el) { return el ? (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim() : ""; };
    var meta = function (n) {
      var el = document.querySelector('meta[property="' + n + '"], meta[name="' + n + '"]');
      return el ? (el.getAttribute("content") || "").trim() : "";
    };
    var propre = function (u) {
      u = String(u || "").trim();
      if (u.indexOf("//") === 0) u = "https:" + u;
      u = u.replace(/^http:/, "https:");
      return u.split("?")[0];      // ?imageView2/... = miniature : sans paramètre on a la photo en pleine taille
    };
    var estPhoto = function (u) { return /^https:\/\/[^/]*(kwcdn|temu)\.[a-z]+\/.+\.(jpe?g|png|webp)$/i.test(u); };
    var uniques = function (a) {
      var vu = {}, r = [];
      a.forEach(function (x) { if (x && !vu[x]) { vu[x] = 1; r.push(x); } });
      return r;
    };

    // Identifiant du produit : « ...-g-601099512345678.html » ou « goods_id=... »
    var gid = (/-g-(\d{6,})\.html/.exec(location.pathname) || /goods_id=(\d{6,})/.exec(url) || [])[1] || "";

    // 0. Fiche complète dans window.rawData.store (relevée sur le vrai Temu le 2026-12-30) : exacte, sans les photos des articles
    // recommandés plus bas dans la page. Si Temu change cette forme, la recherche large ci-dessous prend le relais.
    var st = (window.rawData || {}).store || {}, art = st.goods || {};
    if (/plus au catalogue|no longer available/i.test(document.title) && !art.goodsName) {
      return { pret: false, bloque: false, raison: "Cet article n'est plus vendu sur Temu." };
    }
    if (art.goodsName && Array.isArray(art.gallery) && art.gallery.length && Array.isArray(st.sku)) {
      // type 18 = vidéo d'un avis client
      var photosDe = function (l) { return uniques((l || []).filter(function (x) { return x && !x.videoUrl && x.type !== 18; }).map(function (x) { return propre(x.url); }).filter(estPhoto)); };
      var parCouleur = {};       // chaque couleur a ses photos, souvent absentes de la galerie principale
      (art.skc || []).forEach(function (c) { if (c && c.specId != null) parCouleur[String(c.specId)] = photosDe(c.gallery); });
      var estTaille = function (cle) { return /taille|size|pointure/i.test(cle || ""); };
      var taillesVues = {}, listeTailles = [], valeurs = {};
      var vs = st.sku.filter(function (k) { return k && k.skuId && Array.isArray(k.specs); }).map(function (k) {
        var image = propre(k.thumbUrl || k.specShowImageUrl || ""), photos = [], mes = [];
        k.specs.forEach(function (x) {
          valeurs[x.specValue] = 1;
          photos = photos.concat(parCouleur[String(x.specValueId)] || []);
        });
        (k.sizeDescHoverLists || []).forEach(function (b) {
          ((b && b.sizeDescList) || []).forEach(function (d) { if (d && d.content) mes.push((d.name ? d.name + " " : "") + d.content); });
        });
        var mesures = mes.join(", ");
        k.specs.forEach(function (x) {
          if (!estTaille(x.specKey) || taillesVues[x.specValue]) return;
          taillesVues[x.specValue] = 1;
          var m = {};
          mesures.split(/,\s+/).forEach(function (t) { var p = t.split(/\s*:\s*/); if (p.length === 2 && /\d/.test(p[1])) m[p[0]] = p[1]; });
          listeTailles.push({ taille: x.specValue, mesures: m });
        });
        var cents = k.salePrice || k.normalPrice;
        return {
          nom: k.specs.map(function (x) { return String(x.specValue || "").replace(/\s+/g, " ").trim(); }).filter(Boolean).join(" / "),
          prix: cents ? (cents / 100).toFixed(2) + " €" : (k.normalPriceStr || ""),
          stock: k.isOnsale === 0 ? 0 : (k.stockQuantity == null ? null : k.stockQuantity), id: String(k.skuId),
          image: estPhoto(image) ? image : "", images: uniques(photos).slice(0, 8), mesures: mesures,
          valeurs: k.specs.map(function (x) { return x.specValue; }), specs: k.specs
        };
      }).filter(function (v) { return v.nom; });
      // Variante du lien (sku_id=…), sinon celle cochée sur la page. Temu coche souvent une couleur d'office
      // (currentSpecIdSelect) : on ne la prend que si tu as coché au moins une option toi-même.
      var idLien = (/[?&]sku_id=(\d+)/.exec(url) || [])[1] || "", laVariante = null;
      vs.forEach(function (v) { if (idLien && v.id === idLien) laVariante = v; });
      var cochees = [].map.call(document.querySelectorAll('[role="radio"][aria-checked="true"]'), function (e) { return e.getAttribute("aria-label") || ""; })
        .filter(function (t) { return valeurs[t]; });
      var office = {};
      Object.keys(st.currentSpecIdSelect || {}).forEach(function (k) { if (st.currentSpecIdSelect[k] != null) office[String(st.currentSpecIdSelect[k])] = 1; });
      if (!laVariante) {
        var possibles = vs.filter(function (v) { return cochees.length && cochees.every(function (t) { return v.valeurs.indexOf(t) >= 0; }); });
        if (possibles.length === 1 && possibles[0].specs.some(function (x) { return cochees.indexOf(x.specValue) >= 0 && !office[String(x.specValueId)]; })) laVariante = possibles[0];
      }
      var deLaVariante = function (test) { return laVariante ? (laVariante.specs.filter(function (x) { return test(x.specKey); })[0] || {}).specValue || "" : ""; };
      var couleursTemu = uniques([].concat.apply([], vs.map(function (v) { return v.specs.filter(function (x) { return /couleur|colou?r/i.test(x.specKey || ""); }).map(function (x) { return x.specValue; }); })));
      var fil = (st.crumbOptList || []).map(function (c) { return c && c.optName; }).filter(Boolean);
      var avisTemu = (st.review || {}).reviewData || {};
      return {
        pret: true, source: "temu",
        note: avisTemu.goodsScore, nb_avis: avisTemu.reviewNum, ventes: art.soldQuantity,
        lien: location.origin + location.pathname + (/-g-\d{6,}\.html/.test(location.pathname) ? "" : "?goods_id=" + (art.goodsId || gid)),
        goods_id: String(art.goodsId || gid), sku: String(art.goodsId || gid),
        titre: String(art.goodsName).trim(),
        couleur: deLaVariante(function (c) { return /couleur|colou?r/i.test(c || ""); }) || (couleursTemu.length === 1 ? couleursTemu[0] : ""),
        categorie: fil.length > 1 ? fil[fil.length - 1] : "",
        prix: laVariante ? laVariante.prix : (art.minOnSalePriceStr || (vs[0] || {}).prix || ""),
        variantes: vs.slice(0, 200).map(function (v) { return { nom: v.nom, prix: v.prix, stock: v.stock, id: v.id, image: v.image, images: v.images, mesures: v.mesures }; }),
        variante_choisie: laVariante ? laVariante.nom : "",
        images: photosDe(art.gallery).slice(0, 30),
        attributs: (st.goodsProperty || art.goodsProperty || []).filter(function (p) { return p && p.key && Array.isArray(p.values); })
          .map(function (p) { return p.key + " : " + p.values.join(", "); }).slice(0, 60),
        tailles: listeTailles.slice(0, 30), nb_photos_couleur: null,
        taille_choisie: deLaVariante(estTaille),
        en_vente: String(art.isOnsale == null ? "" : art.isOnsale),
        stock_total: vs.length ? vs.reduce(function (n, v) { return n + (v.stock || 0); }, 0) : null,
        description: ""
      };
    }

    // 1. Données de la page (window.rawData chez Temu) : parcours prudent, limité en profondeur
    var brut = window.rawData || window.__INITIAL_STATE__ || window.__NEXT_DATA__ || null;
    var titres = [], images = [], prix = [], specs = [], proprietes = [], categories = [], descriptions = [], skusTemu = [];
    var nb = 0;
    var parcourir = function (o, cle, prof) {
      if (!o || prof > 9 || nb > 60000) return;
      nb++;
      if (typeof o === "string") {
        if (/^(goodsName|goods_name|productName)$/.test(cle) && o.length > 5) titres.push(o);
        if (/(priceStr|PriceStr|price_str|salePriceText|priceText)$/.test(cle) && /\d/.test(o)) prix.push(o);
        if (/^(catName|cat_name|categoryName|optName)$/.test(cle) && o.length < 80) categories.push(o);
        if (/^(goodsDesc|goods_desc|description)$/.test(cle) && o.length > 20) descriptions.push(o);
        return;
      }
      if (Array.isArray(o)) {
        if (/^(gallery|galleryList|goodsGallery|imageList|images|imgList|carouselList|skuThumbList)$/i.test(cle)) {
          o.forEach(function (x) {
            var u = typeof x === "string" ? x : (x && (x.url || x.imgUrl || x.img_url || x.thumbUrl || x.src)) || "";
            if (u) images.push(propre(u));
          });
        }
        for (var i = 0; i < o.length && i < 400; i++) parcourir(o[i], cle, prof + 1);
        return;
      }
      if (typeof o === "object") {
        // Couleur / taille d'une déclinaison : { specKey: "Taille", specValue: "M" }
        var k = o.specKey || o.spec_key || o.parentName || o.specName;
        var v = o.specValue || o.spec_value || o.childName || o.specValueName;
        if (typeof k === "string" && typeof v === "string") specs.push([k, v]);
        // Déclinaison vendue (SKU) : { skuId, specs: [{specKey, specValue}], …PriceStr }
        var skuId = o.skuId || o.sku_id;
        var lesSpecs = o.specs || o.specList || o.spec_list;
        if (skuId && Array.isArray(lesSpecs)) {
          var nomSku = lesSpecs.map(function (s) { return s && (s.specValue || s.spec_value || s.specValueName) || ""; }).filter(Boolean).join(" / ");
          var prixSku = "";
          for (var pc in o) {
            if (!prixSku && /price.*(str|text)$/i.test(pc) && !/normal|line|origin|market|retail/i.test(pc) && typeof o[pc] === "string" && /\d/.test(o[pc])) prixSku = o[pc];
          }
          var imgSku = o.thumbUrl || o.skuThumbUrl || o.thumb_url || o.imageUrl || o.imgUrl || "";
          if (nomSku) skusTemu.push({ nom: nomSku, prix: prixSku, stock: o.stockQuantity || o.stock || null, id: String(skuId), image: imgSku ? propre(imgSku) : "" });
        }
        // Caractéristiques : { key: "Matière", values: ["Polyester"] } ou { key, value }
        var pk = o.key || o.propName || o.attrName;
        var pv = o.values || o.value || o.propValue || o.attrValue;
        if (typeof pk === "string" && pk.length < 60 && pv && !o.specKey && /prop|attr|detail|param|character/i.test(cle)) {
          var val = Array.isArray(pv) ? pv.filter(function (x) { return typeof x === "string"; }).join(", ") : (typeof pv === "string" ? pv : "");
          if (val && val.length < 200) proprietes.push(pk + " : " + val);
        }
        for (var c in o) {
          if (Object.prototype.hasOwnProperty.call(o, c)) parcourir(o[c], c, prof + 1);
        }
      }
    };
    if (brut) parcourir(brut, "", 0);

    // 2. JSON-LD (schema.org Product), s'il y en a un
    var ld = null;
    document.querySelectorAll('script[type="application/ld+json"]').forEach(function (s) {
      if (ld) return;
      try {
        var j = JSON.parse(s.textContent);
        (Array.isArray(j) ? j : (j["@graph"] || [j])).forEach(function (x) { if (!ld && x && /Product/i.test(String(x["@type"]))) ld = x; });
      } catch (e) { /* rien */ }
    });
    if (ld) {
      if (ld.name) titres.push(String(ld.name));
      [].concat(ld.image || []).forEach(function (u) { images.push(propre(typeof u === "string" ? u : (u && u.url))); });
      var off = [].concat(ld.offers || [])[0];
      if (off && off.price) prix.push(String(off.price) + " €");
      if (ld.description) descriptions.push(String(ld.description));
      if (!gid && (ld.sku || ld.productID)) gid = String(ld.sku || ld.productID).replace(/\D/g, "");
    }

    // 3. Balises de partage et page elle-même
    titres.push(meta("og:title"), texte(document.querySelector("h1")));
    images.push(propre(meta("og:image")));
    document.querySelectorAll("img").forEach(function (im) {
      var u = propre(im.currentSrc || im.src || im.getAttribute("data-src"));
      if (estPhoto(u) && (im.naturalWidth || 0) >= 350 && (im.naturalHeight || 0) >= 350) images.push(u);
    });
    var prixPage = texte(document.querySelector('[data-type="price"], [aria-label*="prix" i], [class*="goodsPrice"], [class*="salePrice"]'));
    if (prixPage) prix.unshift(prixPage);
    if (!prix.length) {   // dernier recours : premier texte de la page qui ressemble à un prix (« 12,49 € » ou « €12.49 »)
      var feuilles = document.querySelectorAll("main span, main div, span, div");
      for (var f = 0; f < feuilles.length && f < 4000 && !prix.length; f++) {
        if (feuilles[f].children.length) continue;
        var tp = texte(feuilles[f]);
        if (/^(€\s?\d{1,4}([.,]\d{1,2})?|\d{1,4}([.,]\d{1,2})?\s?€)$/.test(tp)) prix.push(tp);
      }
    }
    if (meta("product:price:amount")) prix.push(meta("product:price:amount") + " €");
    descriptions.push(meta("og:description"), meta("description"));

    images = uniques(images.filter(estPhoto)).slice(0, 30);
    var titre = (titres.filter(function (t) { return t && t.length > 5; })[0] || document.title || "")
      .replace(/\s*[-|]\s*Temu.*$/i, "").trim();
    if (!titre || !images.length) {
      return { pret: false, bloque: false, raison: "Page pas encore chargée ou ce n'est pas une fiche produit Temu." };
    }

    // Couleur et tailles d'après les déclinaisons
    var couleurs = [], tailles = [];
    specs.forEach(function (s) {
      if (/couleur|colou?r/i.test(s[0])) couleurs.push(s[1]);
      else if (/taille|size|pointure/i.test(s[0])) tailles.push(s[1]);
    });
    couleurs = uniques(couleurs);
    tailles = uniques(tailles);
    // Déclinaison choisie sur la page (Temu la marque avec aria-checked / aria-selected)
    var choisies = [];
    document.querySelectorAll('[aria-checked="true"], [aria-selected="true"]').forEach(function (e) {
      var t = texte(e); if (t && t.length < 25) choisies.push(t);
    });
    var tailleChoisie = choisies.filter(function (t) { return tailles.indexOf(t) >= 0; })[0] || "";
    var couleur = choisies.filter(function (t) { return couleurs.indexOf(t) >= 0; })[0] || (couleurs.length === 1 ? couleurs[0] : "");

    // Variantes et celle du lien (Temu met souvent « sku_id=… » dans le lien de la déclinaison choisie)
    var vuSku = {}, variantes = [];
    skusTemu.forEach(function (s) { if (!vuSku[s.id]) { vuSku[s.id] = 1; variantes.push(s); } });
    var skuLien = (/[?&]sku_id=(\d+)/.exec(url) || [])[1] || "";
    var varianteChoisie = "";
    variantes.forEach(function (s) { if (skuLien && s.id === skuLien) varianteChoisie = s.nom; });
    if (!varianteChoisie && (tailleChoisie || couleur)) {
      var cand = variantes.filter(function (s) {
        return (!tailleChoisie || s.nom.split(" / ").indexOf(tailleChoisie) >= 0) && (!couleur || couleurs.length < 2 || s.nom.split(" / ").indexOf(couleur) >= 0);
      });
      if (cand.length === 1) varianteChoisie = cand[0].nom;
    }
    var prixChoisi = "";
    variantes.forEach(function (s) { if (s.nom === varianteChoisie && s.prix) prixChoisi = s.prix; });

    return {
      pret: true,
      source: "temu",
      lien: location.origin + location.pathname,
      goods_id: gid,
      sku: gid,
      titre: titre,
      couleur: couleur,
      categorie: uniques(categories).slice(-1)[0] || "",
      prix: prixChoisi || prix.filter(function (p) { return /\d/.test(p); })[0] || "",
      variantes: variantes.slice(0, 60),
      variante_choisie: varianteChoisie,
      images: images,
      attributs: uniques(proprietes).slice(0, 60),
      tailles: tailles.slice(0, 30).map(function (t) { return { taille: t, mesures: {} }; }),
      nb_photos_couleur: null,
      taille_choisie: tailleChoisie,
      description: String(descriptions.filter(Boolean)[0] || "").replace(/<[^>]+>/g, " ").slice(0, 3000)
    };
  } catch (e) {
    return { pret: false, bloque: false, raison: "Lecture impossible : " + e.message };
  }
}
