/* Vinted Auto : onglet « À acheter » (Ethan seul) : les articles vendus pas encore achetés, à mettre au panier Shein ou Temu. */
"use strict";

var ACHETER = { sans: {}, deplies: {} };      // ventes décochées, sections ouvertes

function pageAcheter() {
  var minuteur = null, donnees = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("À acheter", "To buy") + '</h1><p class="sous-titre">' +
    L("Les articles vendus que tu n'as pas encore commandés. Un clic les met dans ton panier Shein ou Temu, tu n'as plus qu'à payer.", "Sold items you haven't ordered yet. One click puts them in your Shein or Temu cart, you just pay.") + '</p></div>' +
    '<button id="acLancer" class="principal" disabled>' + L("Mettre au panier", "Add to my cart") + '</button></div><div id="ac"><p class="vide">…</p></div>';
  $("#acLancer").onclick = lancer;

  var NOMS = { shein: "Shein", temu: "Temu" };
  function extensionOk(temu) {
    if (!extensionPresente()) { toast(L("Installe d'abord l'extension dans ce Chrome.", "First install the extension in this Chrome.")); location.hash = "#extension"; return false; }
    var v = versionExtension();
    if (v[0] < 3 || (v[0] === 3 && (v[1] || 0) < 7)) { toast(L("Mets d'abord l'extension à jour (version 3.7).", "First update the extension (version 3.7)."), 6000); location.hash = "#extension"; return false; }
    if (temu && v[0] === 3 && (v[1] || 0) < 15) { toast(L("Pour le panier Temu, mets d'abord l'extension à jour (version 3.15).", "For the Temu cart, first update the extension (version 3.15)."), 6000); location.hash = "#extension"; return false; }
    return true;
  }
  // le jeton d'Ethan d'abord : celui de l'employée n'a pas le droit d'écrire ici
  function direExtension(type) {
    var partir = function () { window.postMessage({ source: "vinted-auto-site", type: type }, location.origin); };
    if (ETAT.etat && ETAT.etat.local) { partir(); return Promise.resolve(); }
    return api("GET", "/api/jeton-extension").then(function (r) {
      window.postMessage({ source: "vinted-auto-site", type: "jeton", jeton: r.jeton }, location.origin);
      setTimeout(partir, 500);
    });
  }
  function lancer() {
    if (!extensionOk(aMettre().some(function (g) { return g.boutique === "temu"; }))) return;
    $("#acLancer").disabled = true;
    api("POST", "/api/panier/lancer", { sans: Object.keys(ACHETER.sans) }).then(function () { return direExtension("panier"); }).then(function () {
      toast(L("C'est parti. Garde Chrome ouvert, ton panier s'affichera à la fin.", "Here we go. Keep Chrome open, your cart will show at the end."), 7000);
      charger();
    }).catch(function (e) { toast(e.message, 7000); charger(); });
  }
  function relireCommandes(e) {
    e.preventDefault();
    if (extensionOk()) direExtension("achats").then(function () { toast(L("Lecture de tes commandes…", "Reading your orders…")); attendre(3000); }).catch(function (er) { toast(er.message, 6000); });
  }
  function attendre(ms) { clearTimeout(minuteur); minuteur = setTimeout(function () { if ($("#ac")) charger(); }, ms || 4000); }
  function charger(relire) {
    api("GET", "/api/panier" + (relire ? "?relire=1" : "")).then(function (r) {
      if (!$("#ac")) return;
      donnees = r;
      if (r.en_cours || (r.etat && r.etat.actif) || (r.achats && r.achats.en_cours)) attendre();
      if (!(document.activeElement && document.activeElement.closest && document.activeElement.closest("#ac input[data-lien], #ac select"))) rendre();     // pas pendant une saisie
    }).catch(function (e) { if ($("#ac")) $("#ac").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  function aMettre() { return donnees.acheter.filter(function (g) { return (g.genre === "pret" || g.genre === "a_lire") && coche(g); }); }
  function coche(g) { return g.ventes.some(function (v) { return !ACHETER.sans[v]; }); }
  function choix(corps, dit) {
    if (document.activeElement) document.activeElement.blur();
    return api("POST", "/api/panier/choix", corps).then(function () { if (dit) toast(dit); charger(); }).catch(function (e) { toast(e.message, 6000); });
  }

  function rendre() {
    var r = donnees, e = r.etat || {}, h = "";
    if (r.sans_cle) { $("#ac").innerHTML = '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>"; return; }
    if (r.erreur) h += '<div class="alerte rouge">' + esc(r.erreur) + ' <a href="#" data-relire>' + L("Réessayer", "Try again") + "</a></div>";
    if (!r.pret) {
      $("#ac").innerHTML = h || '<div class="carte"><p>' + L("Lecture de tes ventes dans Scalency…", "Reading your sales from Scalency…") + "</p></div>";
      brancher(); return;
    }
    var liste = r.acheter.filter(function (g) { return g.genre !== "sans_lien"; }), autres = r.acheter.filter(function (g) { return g.genre === "sans_lien"; });
    var res = e.resultats || {}, nb = aMettre().reduce(function (s, g) { return s + g.qte; }, 0);
    var ou = Object.keys(NOMS).filter(function (b) { return aMettre().some(function (g) { return g.boutique === b; }); });
    ou = ou.length === 1 ? " " + NOMS[ou[0]] : "";
    var b = $("#acLancer");
    b.disabled = !nb || e.actif;
    b.textContent = e.actif ? L("Remplissage en cours…", "Filling the cart…") : nb ? L("Mettre ", "Add ") + nb + L(" article(s) au panier" + ou, " item(s) to my" + ou + " cart") : L("Mettre au panier", "Add to my cart");

    if (e.actif && e.etape === "verification") h += '<div class="alerte orange">' + esc(e.erreur) + "</div>";
    else if (e.actif) h += '<div class="alerte bleu">' + (e.etape === "panier" ? L("Mise au panier : ", "Adding to cart: ") + e.faites + " / " + e.total :
      e.etape === "ventes" ? L("Lecture de tes ventes…", "Reading your sales…") : L("Lecture de tes commandes " + r.achats.boutique + ", pour ne rien racheter en double… ", "Reading your " + r.achats.boutique + " orders, so nothing is bought twice… ") + (r.achats.total ? r.achats.faites + " / " + r.achats.total : "")) + "</div>";
    else if (e.erreur) h += '<div class="alerte rouge">' + esc(e.erreur) + "</div>";
    else if (e.en_cours) h += '<div class="alerte orange">' + L("Le remplissage s'est arrêté avant la fin (Chrome fermé ?). Relance-le : ce qui est déjà au panier ne sera pas remis.", "Filling stopped before the end (Chrome closed?). Start it again: what's already in the cart won't be added twice.") + "</div>";
    else if (e.finie_le) {
      var faits = Object.keys(res).map(function (k) { return res[k].etat; }), bons = faits.filter(function (x) { return x === "ok"; }).length;
      h += '<div class="alerte ' + (bons === faits.length ? "vert" : "orange") + '">' + (faits.length ? bons + " / " + faits.length + L(" ligne(s) au panier, ", " line(s) in the cart, ") : L("Rien à mettre au panier, ", "Nothing to add, ")) + ilYa(Date.now() / 1000 - e.finie_le) + ". " +
        (bons ? (e.boutiques || ["shein"]).map(function (b) { return '<a href="' + (b === "temu" ? "https://www.temu.com/fr/shopping_cart.html" : "https://fr.shein.com/cart") + '" target="_blank" rel="noopener">' + L("Ouvrir mon panier ", "Open my ") + NOMS[b] + L(" et payer", " cart and pay") + "</a>"; }).join(" · ") : "") + (bons < faits.length ? " " + L("Le reste est expliqué dans la liste.", "The rest is explained in the list.") : "") + "</div>";
    }
    if (!e.actif && r.achats.en_cours) h += '<div class="alerte bleu">' + L("Lecture de tes commandes " + r.achats.boutique + "… ", "Reading your " + r.achats.boutique + " orders… ") + (r.achats.total ? r.achats.faites + " / " + r.achats.total : "") + "</div>";
    else if (!e.actif && r.achats.erreur && r.achats.erreur !== e.erreur) h += '<div class="alerte rouge">' + esc(r.achats.erreur) + "</div>";
    if (r.achats.jamais.length && !e.actif) h += '<div class="alerte orange">' + L("Tes commandes " + r.achats.jamais.join(L(" et ", " and ")) + " n'ont pas encore été lues : la liste peut contenir des articles déjà commandés. Elles seront lues au moment de remplir le panier.", "Your " + r.achats.jamais.join(" and ") + " orders haven't been read yet: the list may include items already ordered. They'll be read when the cart is filled.") + "</div>";
    if (r.achats.problemes.length) h += '<div class="alerte orange">' + L("Commandes à vérifier : regarde si elles contiennent un article de la liste :", "Orders to check: see if they include an item of the list:") + "<br>" + r.achats.problemes.map(esc).join("<br>") + "</div>";

    h += '<div class="carte">' + (liste.length ? table([L("Variante", "Variant"), L("Quantité", "Quantity"), L("Panier", "Cart")], liste.map(ligne), true) :
      '<p class="vide">' + L("Rien à acheter sur Shein ou Temu.", "Nothing to buy on Shein or Temu.") + "</p>") + "</div>";
    if (autres.length) h += '<div class="carte"><h2>' + L("À acheter toi-même", "To buy yourself") + '</h2><p class="aide">' + L("Articles vendus sans lien Shein ou Temu connu. Colle le lien pour les faire passer dans la liste du haut.", "Items sold without a known Shein or Temu link. Paste the link to move them to the list above.") + "</p>" +
      table([L("Lien", "Link"), ""], autres.map(ligneAutre)) + "</div>";
    h += replie("stock", r.stock, L("Peut-être déjà en stock : un achat d'avant la vente correspond", "Maybe already in stock: an earlier purchase matches"), function (l) {
      return "<tr>" + article(l, L("acheté le ", "bought ") + new Date(l.achete_le * 1000).toLocaleDateString(loc(), { day: "numeric", month: "short" }) + (l.achat_variante ? " · " + esc(l.achat_variante) : "")) + bouton(l.id, "acheter", L("Il faut l'acheter", "It must be bought")) + "</tr>";
    }) + replie("retires", r.retires, L("Retirés par toi", "Removed by you"), function (l) { return "<tr>" + article(l, "") + bouton(l.id, "", L("Remettre dans la liste", "Put back")) + "</tr>"; });
    h += '<p class="aide">' + L("Ventes lues ", "Sales read ") + ilYa(r.age) + (r.achats.finie_le ? L(", commandes lues ", ", orders read ") + ilYa(Date.now() / 1000 - r.achats.finie_le) : "") +
      '. <a href="#" id="acCommandes">' + L("J'ai payé : relire mes commandes", "I've paid: read my orders again") + "</a></p>";
    $("#ac").innerHTML = h;
    brancher();
  }

  function table(colonnes, lignes, cases) {
    return '<div class="tableau co-table ac-table"><table><thead><tr>' + (cases ? "<th></th>" : "") + "<th>" + L("Article", "Item") + "</th>" + colonnes.map(function (x) { return "<th>" + x + "</th>"; }).join("") + "</tr></thead><tbody>" + lignes.join("") + "</tbody></table></div>";
  }
  function replie(nom, liste, titre, rendu) {
    if (!liste.length) return "";
    return '<details class="carte" data-replie="' + nom + '"' + (ACHETER.deplies[nom] ? " open" : "") + "><summary>" + titre + " (" + liste.length + ")</summary>" + table([""], liste.map(rendu)) + "</details>";
  }
  function article(g, info) {
    var comptes = g.comptes || [g.compte];
    return '<td><div class="co-article">' + (/^https:\/\//.test(g.photo || "") ? '<img src="' + esc(g.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') + '<div><div class="t">' + esc(g.titre) + '</div><div class="m">' +
      [L("vendu le ", "sold ") + dateCourte(g.date), comptes.map(esc).join(", "), info].filter(Boolean).join(" · ") + "</div></div></div></td>";
  }
  function bouton(vente, etat, nom) { return '<td class="n"><button class="petit" data-etat="' + etat + '" data-ventes="' + esc(vente) + '">' + nom + "</button></td>"; }

  function ligne(g) {
    var r = ((donnees.etat || {}).resultats || {})[g.cle], variante, panier = "";
    if (g.genre === "choisir") variante = '<select data-variante="' + esc(g.ventes[0]) + '"><option value="">' + L("Choisir…", "Choose…") + "</option>" + g.variantes.map(function (v) { return '<option value="' + esc(v.nom) + '">' + esc(v.nom) + (v.prix ? " · " + euros(v.prix) : "") + "</option>"; }).join("") + "</select>";
    else variante = g.variante ? esc(g.variante) : '<span class="co-sku">' + L("lue sur ", "read on ") + NOMS[g.boutique] + L(" au moment de remplir", " when filling") + "</span>";
    if (r && r.etat === "ok") panier = '<b class="ok">' + L("Au panier", "In the cart") + "</b>" + (r.prix ? "<div>" + euros(r.prix) + L(" pièce", " each") + "</div>" : "") +
      (r.prix && g.prix_vente != null && r.prix >= g.prix_vente ? '<div class="erreur">' + L("vendu seulement ", "sold for only ") + euros(g.prix_vente) + "</div>" : "");
    else if (r && r.etat !== "choisir") panier = '<span class="erreur">' + esc(r.message) + "</span>";
    else if (g.genre === "choisir") panier = '<span class="co-manque">' + L("choisis la variante", "choose the variant") + "</span>";
    return "<tr><td>" + (g.genre === "choisir" ? "" : '<input type="checkbox" data-coche="' + esc(g.cle) + '" aria-label="' + L("Mettre au panier", "Add to cart") + '"' + (coche(g) ? " checked" : "") + ">") + "</td>" +
      article(g, '<a href="' + esc(g.fiche) + '" target="_blank" rel="noopener">' + NOMS[g.boutique] + '</a> · <a href="#" data-etat="deja" data-ventes="' + esc(g.ventes.join("\n")) + '">' + L("Je l'ai déjà", "I already have it") + "</a>") +
      '<td data-l="' + L("Variante", "Variant") + '">' + variante + '</td><td data-l="' + L("Quantité", "Quantity") + '">' + g.qte + '</td><td data-l="' + L("Panier", "Cart") + '">' + (panier || "–") + "</td></tr>";
  }
  function ligneAutre(g) {
    return "<tr>" + article(g, "") + "<td>" + '<input data-lien="' + esc(g.ventes[0]) + '" placeholder="' + L("Colle le lien Shein ou Temu, puis Entrée", "Paste the Shein or Temu link, then Enter") + '">' + "</td>" + bouton(g.ventes[0], "deja", L("Acheté", "Bought")) + "</tr>";
  }

  function brancher() {
    $$("[data-relire]").forEach(function (a) { a.onclick = function (e) { e.preventDefault(); charger(true); attendre(); }; });
    if ($("#acCommandes")) $("#acCommandes").onclick = relireCommandes;
    $$("#ac [data-replie]").forEach(function (d) { d.ontoggle = function () { ACHETER.deplies[d.dataset.replie] = d.open; }; });
    $$("[data-coche]").forEach(function (c) {
      c.onchange = function () {
        donnees.acheter.filter(function (g) { return g.cle === c.dataset.coche; })[0].ventes.forEach(function (v) { if (c.checked) delete ACHETER.sans[v]; else ACHETER.sans[v] = 1; });
        rendre();
      };
    });
    $$("#ac [data-etat]").forEach(function (b) { b.onclick = function (e) { e.preventDefault(); choix({ ventes: b.dataset.ventes.split("\n"), etat: b.dataset.etat }); }; });
    $$("[data-variante]").forEach(function (s) { s.onchange = function () { if (s.value) choix({ ventes: [s.dataset.variante], variante: s.value }, L("Variante enregistrée ✔", "Variant saved ✔")); }; });
    $$("[data-lien]").forEach(function (i) { i.onkeydown = function (e) { if (e.key === "Enter" && i.value.trim()) choix({ ventes: [i.dataset.lien], lien: i.value.trim() }, L("Lien enregistré ✔", "Link saved ✔")); }; });
  }
  ETAT.minuteur = setInterval(function () { charger(); }, 300000);      // page laissée ouverte
  charger();
}
