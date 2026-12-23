/* Vinted Auto : onglet « Comptabilité » (Ethan seul) : ventes Scalency rapprochées des commandes Shein. */
"use strict";

var COMPTA = { ouvert: "", deplies: {}, aRemplir: false, periode: "tout", du: "", au: "" };

function comptaExtensionOk() { var v = versionExtension(); return v[0] > 3 || (v[0] === 3 && (v[1] || 0) >= 6); }

// Une date « AAAA-MM-JJ » à l'heure de l'ordinateur d'Ethan, et les bornes de la période regardée
function comptaDate(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
function comptaPeriode() {
  var j = new Date(); j.setHours(0, 0, 0, 0);
  var du = j, au = j;
  if (COMPTA.periode === "tout") return null;
  if (COMPTA.periode === "semaine") du = new Date(j.getFullYear(), j.getMonth(), j.getDate() - (j.getDay() + 6) % 7);      // la semaine commence le lundi
  if (COMPTA.periode === "mois") du = new Date(j.getFullYear(), j.getMonth(), 1);
  if (COMPTA.periode === "dates") {      // dans un sens ou dans l'autre
    var bornes = [COMPTA.du, COMPTA.au].sort();
    du = new Date(bornes[0] + "T00:00:00"); au = new Date(bornes[1] + "T00:00:00");
  }
  var fin = new Date(au.getFullYear(), au.getMonth(), au.getDate() + 1);
  return { du: comptaDate(du), au: comptaDate(au), de: du.getTime() / 1000, a: fin.getTime() / 1000 };
}

function pageCompta() {
  var minuteur = null, donnees = null, enRendu = false, numero = 0, frappe = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Comptabilité", "Accounting") + '</h1><p class="sous-titre">' +
    L("Tout ce que tu as vendu, le prix que tu l'as payé et ce que tu as gagné. Toi seul vois cette page.", "Everything you sold, what you paid for it, what you earned. Only you can see this page.") + '</p></div>' +
    '<button id="coAchats" class="principal">' + L("Lire mes achats Shein", "Read my Shein orders") + '</button></div>' +
    '<div class="ligne" style="margin-bottom:14px"><div class="segment gros" id="coPeriode"></div><span class="ligne" id="coDates" style="display:none">' + L("du", "from") + ' <input type="date" id="coDu" style="width:auto"> ' + L("au", "to") + ' <input type="date" id="coAu" style="width:auto"></span></div>' +
    '<div id="co"><p class="vide">…</p></div>';
  periodes();
  $("#coDu").onchange = $("#coAu").onchange = function () {
    var du = $("#coDu").value, au = $("#coAu").value;
    if (!du || !au || du < "2020" || au < "2020") return;      // date en cours de frappe
    COMPTA.du = du; COMPTA.au = au;
    clearTimeout(frappe); frappe = setTimeout(changerPeriode, 400);
  };
  $("#coAchats").onclick = lireAchatsShein;

  function periodes() {
    $("#coPeriode").innerHTML = [["jour", L("Aujourd'hui", "Today")], ["semaine", L("Cette semaine", "This week")], ["mois", L("Ce mois", "This month")], ["tout", L("Tout", "All")], ["dates", L("Choisir les dates", "Pick dates")]]
      .map(function (p) { return '<button data-periode="' + p[0] + '" class="' + (COMPTA.periode === p[0] ? "actif" : "") + '">' + p[1] + "</button>"; }).join("");
    $("#coDates").style.display = COMPTA.periode === "dates" ? "" : "none";
    $("#coDu").value = COMPTA.du; $("#coAu").value = COMPTA.au;
    $$("[data-periode]").forEach(function (b) { b.onclick = function () {
      if (b.dataset.periode === "dates" && COMPTA.periode !== "dates") {      // on part de ce qui est affiché
        var p = comptaPeriode(), auj = comptaDate(new Date());
        COMPTA.du = p ? p.du : (donnees && donnees.depuis) || auj; COMPTA.au = p ? p.au : auj;
      }
      COMPTA.periode = b.dataset.periode;
      periodes(); changerPeriode();
    }; });
  }
  function changerPeriode() {
    COMPTA.ouvert = "";
    var p = comptaPeriode();
    // une période d'avant le départ des comptes : il faut d'abord lire plus loin en arrière
    if (p && donnees && donnees.depuis && p.du < donnees.depuis) api("POST", "/api/compta/depuis", { depuis: p.du }).then(function () { charger(); }).catch(function (e) { toast(e.message, 6000); });
    else charger();
  }
  function nomPeriode() { var p = comptaPeriode(); return p ? "nom=" + (p.du === p.au ? p.du : p.du + "-au-" + p.au) : ""; }
  function adresse(chemin, plus) {
    var p = comptaPeriode(), q = plus ? [plus] : [];
    if (p) q.push("de=" + p.de, "a=" + p.a);
    return chemin + (q.length ? "?" + q.join("&") : "");
  }

  function lireAchatsShein() {
    if (!extensionPresente()) { toast(L("Installe d'abord l'extension dans ce Chrome.", "First install the extension in this Chrome.")); location.hash = "#extension"; return; }
    if (!comptaExtensionOk()) { toast(L("Mets d'abord l'extension à jour (version 3.6).", "First update the extension (version 3.6)."), 6000); location.hash = "#extension"; return; }
    var partir = function () {
      window.postMessage({ source: "vinted-auto-site", type: "achats" }, location.origin);
      toast(L("Lecture de tes commandes Shein… Garde Chrome ouvert.", "Reading your Shein orders… Keep Chrome open."), 6000);
      attendre(3000);
    };
    if (ETAT.etat && ETAT.etat.local) return partir();
    // le jeton d'Ethan d'abord : celui de l'employée n'a pas le droit d'écrire ici
    api("GET", "/api/jeton-extension").then(function (r) {
      window.postMessage({ source: "vinted-auto-site", type: "jeton", jeton: r.jeton }, location.origin);
      setTimeout(partir, 500);
    }).catch(function (e) { toast(e.message, 6000); });
  }
  function attendre(ms) { clearTimeout(minuteur); minuteur = setTimeout(function () { if ($("#co")) charger(); }, ms || 4000); }
  function charger(relire) {
    var demande = ++numero;
    api("GET", adresse("/api/compta", relire ? "relire=1" : "")).then(function (r) {
      if (!$("#co") || demande !== numero) return;      // une autre période a été choisie entre-temps
      donnees = r;
      if (r.en_cours || lectureActive(r)) attendre();
      if (!(document.activeElement && document.activeElement.closest && document.activeElement.closest(".co-detail"))) rendre();   // pas pendant une saisie
    }).catch(function (e) { if ($("#co")) $("#co").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  // La lecture donne signe de vie à chaque commande : sans nouvelles depuis 3 minutes, elle s'est arrêtée (Chrome fermé)
  function lectureActive(r) { var l = r.achats && r.achats.lecture; return !!(l && l.en_cours && Date.now() / 1000 - l.maj < 180); }

  function rendre() {
    var r = donnees;
    if (r.sans_cle) { $("#co").innerHTML = '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>"; return; }
    if (!r.pret) {
      $("#co").innerHTML = r.erreur ? alerteErreur(r) : '<div class="carte"><p>' + L("Lecture de tes ventes dans Scalency…", "Reading your sales from Scalency…") + "</p></div>";
      brancherErreur(); return;
    }
    var l = r.achats.lecture, h = alerteErreur(r);
    if (r.perime) h += '<div class="alerte bleu">' + L("Lecture des ventes plus anciennes en cours : les chiffres vont changer.", "Reading older sales: the figures will change.") + "</div>";
    if (lectureActive(r)) h += '<div class="alerte bleu">' + L("Lecture de tes commandes Shein… ", "Reading your Shein orders… ") + (l.total ? l.faites + " / " + l.total : "") + "</div>";
    else if (l.erreur) h += '<div class="alerte rouge">' + esc(l.erreur) + "</div>";
    else if (l.en_cours) h += '<div class="alerte orange">' + L("La lecture de Shein s'est arrêtée avant la fin : relance-la, elle reprendra où elle en était.", "Reading Shein stopped before the end: start it again, it will pick up where it left off.") + "</div>";
    else if (!l.finie_le) h += '<div class="alerte orange">' + L("Tes achats Shein n'ont pas encore été lus : clique sur « Lire mes achats Shein » dans le Chrome où tu es connecté à Shein.", "Your Shein orders haven't been read yet: click “Read my Shein orders” in the Chrome where you're signed in to Shein.") + "</div>";
    else if (r.achats_a_relire) h += '<div class="alerte orange">' + L("Tes achats Shein de cette période n'ont pas encore été lus : clique sur « Lire mes achats Shein ».", "Your Shein orders from this period haven't been read yet: click “Read my Shein orders”.") + "</div>";
    if (l.problemes && l.problemes.length) h += '<div class="alerte orange">' + l.problemes.map(esc).join("<br>") + "</div>";

    function kpi(v, nom, aide, coul) { return '<div class="kpi" style="--k:' + coul + '"><div class="v">' + v + '</div><div class="l">' + nom + '</div><div class="aide" style="order:3">' + aide + "</div></div>"; }
    var c = r.recap;
    h += '<div class="grille3" style="margin-bottom:14px">' +
      kpi(euros(c.recolte), L("Argent récolté", "Money from sales"), c.vendus + L(" article(s) vendu(s)", " item(s) sold") + (c.a_recevoir ? L(", dont ", ", of which ") + euros(c.a_recevoir) + L(" pas encore versés par Vinted", " not paid out by Vinted yet") : ""), "var(--accent)") +
      kpi(euros(c.depense), L("Argent dépensé en achats", "Money spent on purchases"), L("pour ", "for ") + c.complets + L(" article(s) vendu(s), livraison comprise", " sold item(s), shipping included"), "var(--orange)") +
      kpi(euros(c.benefice), L("Bénéfice", "Profit"), L("sur les ", "on the ") + c.complets + L(" article(s) dont le prix d'achat est connu", " item(s) with a known purchase price"), c.benefice >= 0 ? "var(--vert)" : "var(--rouge)") + "</div>";

    var vendus = r.lignes.filter(function (v) { return ["encaissee", "en_cours", "sans_achat", "a_acheter"].indexOf(v.groupe) >= 0; });
    var manquants = vendus.filter(function (v) { return v.cout == null; });
    if (!manquants.length) COMPTA.aRemplir = false;
    if (manquants.length) h += '<div class="alerte orange">' + L("<b>" + c.manquants + " article(s) vendu(s) introuvable(s) dans tes achats Shein</b> (" + euros(c.ventes_manquants) + " de ventes) : Temu, autre SKU, ou pas encore acheté. Tape leur prix d'achat dans la liste, le bénéfice se met à jour.",
      "<b>" + c.manquants + " sold item(s) not found in your Shein orders</b> (" + euros(c.ventes_manquants) + " of sales): Temu, another SKU, or not bought yet. Type their purchase price in the list and the profit updates.") + "</div>";
    h += '<div class="carte"><div class="ligne" style="margin-bottom:10px"><h2 style="margin:0">' + L("Articles vendus", "Items sold") + "</h2>" +
      (manquants.length ? '<div class="segment"><button data-remplir="" class="' + (COMPTA.aRemplir ? "" : "actif") + '">' + L("Tous", "All") + " (" + vendus.length + ')</button><button data-remplir="1" class="' + (COMPTA.aRemplir ? "actif" : "") + '">' + L("À remplir", "To fill in") + " (" + manquants.length + ")</button></div>" : "") +
      '<span class="etire"></span><a class="bouton petit" href="' + esc(adresse("/api/compta/tableur.csv", nomPeriode())) + '" download>' + L("Télécharger pour Excel", "Download for Excel") + "</a></div>" +
      (vendus.length ? table([L("Prix de vente", "Sale price"), L("Prix d'achat", "Purchase price"), L("Bénéfice", "Profit")], (COMPTA.aRemplir ? manquants : vendus).map(ligneVendue)) :
        '<p class="vide">' + L("Aucune vente sur cette période.", "No sales in this period.") + "</p>") + "</div>";

    // Ce qui n'est pas dans la liste reste visible, replié : rien ne disparaît en silence
    h += replie("restants", r.restants, "cout", L("Achetés sur Shein mais pas vendus, pas comptés", "Bought on Shein but not sold, not counted"), L("Prix d'achat", "Purchase price"), ligneAchat) +
      replie("autres", r.lignes.filter(function (v) { return vendus.indexOf(v) < 0; }), "prix", L("Ventes annulées, suspendues ou écartées, pas comptées", "Cancelled, suspended or left-out sales, not counted"), L("Prix de vente", "Sale price"), ligneVente);
    h += '<p class="aide">' + L("Prix d'achat = ce que tu as payé à Shein après bons de réduction, livraison comprise (une carte cadeau compte comme de l'argent). Le bénéfice ne retire pas Scalency, l'IA, les emballages, la publicité ni tes cotisations.", "Purchase price = what you paid Shein after coupons, shipping included (a gift card counts as money). The profit doesn't deduct Scalency, AI, packaging, ads or your taxes.") +
      " " + L("Ventes lues ", "Sales read ") + ilYa(r.age) + (l.finie_le ? L(", achats lus ", ", purchases read ") + ilYa(Date.now() / 1000 - l.finie_le) : "") + '. <a href="#" id="coMaj">' + L("Relire les ventes", "Read sales again") + "</a><br>" +
      L("Mise à jour automatique : les ventes toutes les heures, les achats Shein toutes les 2 heures de 9 h à 21 h (Chrome ouvert et connecté à Shein, extension 3.8).", "Automatic update: sales every hour, Shein orders every 2 hours from 9 am to 9 pm (Chrome open and signed in to Shein, extension 3.8).") + "</p>";
    // une nouvelle lecture ne doit pas effacer le prix en train d'être tapé
    var actif = document.activeElement, saisie = actif && actif.dataset && actif.dataset.prix ? { id: actif.dataset.prix, valeur: actif.value } : null;
    enRendu = true; $("#co").innerHTML = h; enRendu = false;
    brancher();
    if (saisie) $$("[data-prix]").forEach(function (i) { if (i.dataset.prix === saisie.id) { i.value = saisie.valeur; i.focus(); } });
  }
  function alerteErreur(r) { return r.erreur ? '<div class="alerte rouge">' + esc(r.erreur) + ' <a href="#" id="coRelire">' + L("Réessayer", "Try again") + "</a></div>" : ""; }
  function brancherErreur() { if ($("#coRelire")) $("#coRelire").onclick = function (e) { e.preventDefault(); charger(true); attendre(); }; }
  function vignette(u) { return /^https:\/\//.test(u || "") ? '<img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>'; }

  function table(colonnes, lignes) {
    return '<div class="tableau co-table"><table><thead><tr><th>' + L("Article", "Item") + "</th><th>SKU</th>" + colonnes.map(function (x) { return '<th class="n">' + x + "</th>"; }).join("") + "</tr></thead><tbody>" + lignes.join("") + "</tbody></table></div>";
  }
  function replie(nom, liste, champ, titre, colonne, rendu) {
    if (!liste.length) return "";
    var total = liste.reduce(function (s, x) { return s + (x[champ] || 0); }, 0);
    return '<details class="carte" data-replie="' + nom + '"' + (COMPTA.deplies[nom] ? " open" : "") + "><summary>" + titre + " (" + liste.length + ", " + euros(total) + ")</summary>" + table([colonne], liste.map(rendu)) + "</details>";
  }
  function jour(ts) { return new Date(ts * 1000).toLocaleDateString(loc(), { day: "numeric", month: "short" }); }
  function article(photo, titre, info, vente) {
    return '<td><div class="co-article">' + vignette(photo) + '<div><div class="t">' + esc(titre) + '</div><div class="m">' + info.filter(Boolean).join(" · ") +
      (vente ? ' · <a href="#" data-ouvrir="' + esc(vente) + '">' + (COMPTA.ouvert === vente ? L("Fermer", "Close") : L("Corriger", "Edit")) + "</a>" : "") + "</div></div></div></td>";
  }
  function sku(s) { return '<td class="co-sku" data-l="SKU">' + (esc(s) || "–") + "</td>"; }

  function prix(nom, valeur) { return '<td class="n" data-l="' + nom + '">' + valeur + "</td>"; }

  function ligneVendue(v) {
    var tape = v.source === "saisi", manque = v.cout == null;
    var info = [L("vendu le ", "sold ") + dateCourte(v.date), esc(v.compte), v.achat ? L("acheté le ", "bought ") + jour(v.achat.date) : "", v.temu ? "Temu" : "",
      v.achat && v.achat.retour ? L("retour Shein en cours", "being returned to Shein") : "", v.groupe === "a_acheter" ? L("colis pas encore envoyé", "parcel not shipped yet") : ""];
    var achat = manque || tape ? '<input data-prix="' + esc(v.id) + '" inputmode="decimal" placeholder="' + L("à remplir", "fill in") + '" aria-label="' + L("Prix d'achat", "Purchase price") + '" value="' + (tape ? euros(v.cout).replace(/[^0-9.,]/g, "") : "") + '">' +
      (manque ? '<div class="co-manque">' + L("pas trouvé sur Shein", "not found on Shein") + "</div>" : "") : euros(v.cout);
    return "<tr" + (manque ? ' class="co-a-remplir"' : "") + ">" + article(v.photo, v.titre, info, v.id) + sku(v.sku || (v.achat && v.achat.sku)) +
      prix(L("Prix de vente", "Sale price"), v.prix == null ? "?" : euros(v.prix)) + prix(L("Prix d'achat", "Purchase price"), achat) +
      prix(L("Bénéfice", "Profit"), v.benefice == null ? "–" : '<b class="' + (v.benefice >= 0 ? "ok" : "erreur") + '">' + (v.benefice > 0 ? "+" : "") + euros(v.benefice) + "</b>") + "</tr>" + detail(v, 5);
  }
  function ligneVente(v) {
    return "<tr>" + article(v.photo, v.titre, [L("vendu le ", "sold ") + dateCourte(v.date), esc(v.compte), v.ecartee ? L("écartée par toi", "left out by you") : esc(v.statut)], v.ecartee ? v.id : "") + sku(v.sku) +
      prix(L("Prix de vente", "Sale price"), v.prix == null ? "?" : euros(v.prix)) + "</tr>" + detail(v, 3);
  }
  function ligneAchat(a) {
    var etat = { annulee: L("vente annulée", "sale cancelled"), a_verifier: L("vente suspendue ou à vérifier", "sale suspended or to check"), ecartee: L("vente écartée", "sale left out") }[a.vente_etat];
    return "<tr>" + article(a.photo, a.titre, [L("acheté le ", "bought ") + jour(a.date), esc(a.variante), etat, a.suivi === "retour" ? L("retour Shein en cours", "being returned to Shein") : ""], "") + sku(a.sku) +
      prix(L("Prix d'achat", "Purchase price"), euros(a.cout)) + "</tr>";
  }
  function detail(v, colonnes) {
    if (!v || COMPTA.ouvert !== v.id) return "";
    return '<tr class="co-ligne-detail"><td colspan="' + colonnes + '"><div class="co-detail">' +
        '<label>' + L("L'achat Shein qui correspond", "The matching Shein purchase") + '</label><div class="ligne"><select id="coAchat" class="etire"><option value="">' + L("Choisir dans tes achats sans vente…", "Pick from your purchases without a sale…") + "</option>" +
        donnees.libres.map(function (a) { return '<option value="' + esc(a.id) + '">' + esc(new Date(a.date * 1000).toLocaleDateString(loc()) + " · " + euros(a.cout) + " · " + a.titre.slice(0, 70) + (a.variante ? " · " + a.variante : "")) + "</option>"; }).join("") + '</select><button id="coLier">' + L("Relier", "Link") + "</button></div>" +
        (v.prix_scalency ? '<p class="aide">' + L("Scalency indique un prix d'achat de ", "Scalency says the purchase price is ") + euros(v.prix_scalency) + "</p>" : "") +
        '<label style="margin-top:10px">' + L("Ou le prix payé (€)", "Or the price paid (€)") + '</label><div class="ligne"><input id="coPrix" inputmode="decimal" style="width:120px" placeholder="7,50"><button id="coSaisir">' + L("Enregistrer", "Save") + "</button></div>" +
        '<div class="ligne" style="margin-top:12px">' + (v.source === "saisi" || v.source === "choisi" || v.ecartee ? '<button id="coAuto">' + L("Revenir au calcul automatique", "Back to automatic") + "</button>" : "") +
        (v.ecartee ? "" : '<button id="coEcarter">' + L("Ne pas compter cette vente", "Don't count this sale") + "</button>") + "</div></div></td></tr>";
  }
  function brancher() {
    brancherErreur();
    $$("[data-ouvrir]").forEach(function (b) { b.onclick = function (e) { e.preventDefault(); COMPTA.ouvert = COMPTA.ouvert === b.dataset.ouvrir ? "" : b.dataset.ouvrir; rendre(); }; });
    $$("[data-replie]").forEach(function (d) { d.ontoggle = function () { COMPTA.deplies[d.dataset.replie] = d.open; }; });
    $("#coMaj").onclick = function (e) { e.preventDefault(); api("POST", "/api/compta/actualiser").then(function () { toast(L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…")); attendre(2000); }).catch(function (er) { toast(er.message, 6000); }); };
    $$("[data-remplir]").forEach(function (b) { b.onclick = function () { COMPTA.aRemplir = !!b.dataset.remplir; COMPTA.ouvert = ""; rendre(); }; });
    // Le prix tapé dans la liste s'enregistre avec Entrée ou en quittant la case ; vidé, on revient au calcul automatique
    $$("[data-prix]").forEach(function (i) {
      var avant = i.value;
      i.onkeydown = function (e) { if (e.key === "Enter") i.blur(); };
      i.onblur = function () {
        var valeur = i.value.trim();
        if (enRendu || valeur === avant) return;
        api("POST", "/api/compta/vente", valeur ? { vente: i.dataset.prix, cout: valeur } : { vente: i.dataset.prix, auto: true }).then(function () { avant = valeur; charger(); }).catch(function (e) { toast(e.message, 6000); });
      };
    });
    function choix(corps) {
      corps.vente = COMPTA.ouvert;
      api("POST", "/api/compta/vente", corps).then(function () { COMPTA.ouvert = ""; if (document.activeElement) document.activeElement.blur(); toast(L("Enregistré ✔", "Saved ✔")); charger(); }).catch(function (e) { toast(e.message, 6000); });
    }
    if ($("#coLier")) {
      $("#coLier").onclick = function () { var a = $("#coAchat").value; if (!a) return toast(L("Choisis un achat dans la liste.", "Pick a purchase from the list.")); choix({ achat: a }); };
      $("#coSaisir").onclick = function () { choix({ cout: $("#coPrix").value.trim() }); };
      if ($("#coEcarter")) $("#coEcarter").onclick = function () { choix({ ecartee: true }); };
      if ($("#coAuto")) $("#coAuto").onclick = function () { choix({ auto: true }); };
    }
  }
  ETAT.minuteur = setInterval(function () { if (!COMPTA.ouvert) charger(); }, 300000);      // page laissée ouverte (pas pendant une correction)
  charger();
}
