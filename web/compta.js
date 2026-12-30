/* Vinted Auto : onglet « Comptabilité » (Ethan seul) : ventes Scalency rapprochées des commandes Shein et Temu. */
"use strict";

var COMPTA = { ouvert: "", deplies: {}, aRemplir: false, periode: "tout", du: "", au: "", onglet: "ventes", fixe: true, modifier: null };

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
    L("Tes ventes, tes achats, tes dépenses, tes impôts et ce qui reste dans ta poche. Toi seul vois cette page.", "Your sales, purchases, expenses, taxes and what's left in your pocket. Only you can see this page.") + '</p></div>' +
    '<button id="coAchats" class="principal">' + L("Lire mes achats", "Read my orders") + '</button></div>' +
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
      toast(L("Lecture de tes commandes… Garde Chrome ouvert.", "Reading your orders… Keep Chrome open."), 6000);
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
    if (lectureActive(r)) h += '<div class="alerte bleu">' + L("Lecture de tes commandes " + l.boutique + "… ", "Reading your " + l.boutique + " orders… ") + (l.total ? l.faites + " / " + l.total : "") + "</div>";
    else if (l.erreur) h += '<div class="alerte rouge">' + esc(l.erreur) + (pcAutre() ? " " + L("À faire sur le PC des tâches automatiques.", "Do this on the PC for automatic tasks.") : "") + "</div>";
    else if (l.en_cours) h += '<div class="alerte orange">' + L("La lecture de " + l.boutique + " s'est arrêtée avant la fin : relance-la, elle reprendra où elle en était.", "Reading " + l.boutique + " stopped before the end: start it again, it will pick up where it left off.") + "</div>";
    else if (l.jamais.length) h += '<div class="alerte orange">' + L("Tes achats " + l.jamais.join(" et ") + " n'ont pas encore été lus : clique sur « Lire mes achats » dans le Chrome où tu es connecté à " + l.jamais.join(" et ") + (l.jamais.indexOf("Temu") >= 0 ? " (extension 3.15)" : "") + ".", "Your " + l.jamais.join(" and ") + " orders haven't been read yet: click “Read my orders” in the Chrome where you're signed in to " + l.jamais.join(" and ") + (l.jamais.indexOf("Temu") >= 0 ? " (extension 3.15)" : "") + ".") + "</div>";
    else if (r.achats_a_relire) h += '<div class="alerte orange">' + L("Tes achats de cette période n'ont pas encore été lus : clique sur « Lire mes achats ».", "Your orders from this period haven't been read yet: click “Read my orders”.") + "</div>";
    if (l.problemes && l.problemes.length) h += '<div class="alerte orange">' + l.problemes.map(esc).join("<br>") + "</div>";

    function kpi(v, nom, aide, coul) { return '<div class="kpi" style="--k:' + coul + '"><div class="v">' + v + '</div><div class="l">' + nom + '</div><div class="aide" style="order:3">' + aide + "</div></div>"; }
    var c = r.recap, n = r.net, d = r.depenses;
    h += '<div class="co-totaux">' +
      kpi(euros(c.recolte), L("Argent récolté", "Money from sales"), c.vendus + L(" article(s) vendu(s)", " item(s) sold") + (c.a_recevoir ? L(", dont ", ", of which ") + euros(c.a_recevoir) + L(" pas encore versés par Vinted", " not paid out by Vinted yet") : ""), "var(--accent)") +
      kpi(euros(c.depense), L("Achats des articles", "Item purchases"), L("pour ", "for ") + c.complets + L(" article(s), livraison comprise", " item(s), shipping included"), "var(--orange)") +
      kpi(euros(d.total), L("Dépenses", "Expenses"), L("fixes ", "fixed ") + euros(d.fixes) + L(", ponctuelles ", ", one-off ") + euros(d.ponctuelles), "var(--orange)") +
      kpi(euros(n.prelevements), L("Cotisations et impôt", "Contributions and tax"), pourcent(n.taux) + L(" des ventes comptées", " of the sales counted"), "var(--violet)") +
      kpi(euros(n.net), L("Vrai bénéfice", "Real profit"), L("ce qui reste dans ta poche", "what's left in your pocket") + (c.manquants ? L(", sans les ", ", without the ") + c.manquants + L(" vente(s) au prix d'achat inconnu", " sale(s) with an unknown purchase price") : ""), n.net >= 0 ? "var(--vert)" : "var(--rouge)") + "</div>";
    h += '<details class="carte" data-replie="calcul"' + (COMPTA.deplies.calcul ? " open" : "") + "><summary>" + L("Comment c'est calculé", "How it's calculated") + '</summary><table class="co-calcul"><tbody>' +
      calcul(L("Ventes dont le prix d'achat est connu", "Sales with a known purchase price") + " (" + c.complets + ")", n.ventes) +
      calcul(L("Achats de ces articles", "Purchases of these items"), -n.achats) +
      calcul(L("Cotisations sociales, formation, chambre de commerce", "Social, training and chamber of commerce contributions") + " (" + pourcent(n.taux_cotisations) + ")", -n.cotisations) +
      calcul(L("Impôt sur le revenu, versement libératoire", "Income tax, flat-rate option") + " (" + pourcent(n.taux_impot) + ")", -n.impot) +
      calcul(L("Dépenses fixes et ponctuelles", "Fixed and one-off expenses"), -n.depenses) +
      '<tr class="total"><td>' + L("Vrai bénéfice", "Real profit") + "</td><td>" + euros(n.net) + '</td></tr></tbody></table><p class="aide">' +
      (c.manquants ? c.manquants + L(" vente(s) sans prix d'achat (", " sale(s) without a purchase price (") + euros(c.ventes_manquants) + L(") ne sont pas dans ce calcul. ", ") are not in this calculation. ") : "") +
      L("Micro-entreprise, achat-revente, sans ACRE : cotisations et impôt se calculent sur le prix de vente, pas sur le bénéfice. L'Urssaf les demande quand Vinted te verse l'argent : sur ces ventes, ", "Micro-entreprise, resale, no ACRE: contributions and tax are based on the sale price, not the profit. Urssaf asks for them once Vinted pays you: on these sales, ") +
      euros(n.encaisse) + L(" déjà versés, soit environ ", " already paid out, so about ") + euros(n.a_payer) + L(" à payer. La CFE (impôt local annuel) n'est pas calculée : ajoute-la en dépense ponctuelle si tu la paies.", " to pay. The CFE (yearly local tax) isn't calculated: add it as a one-off expense if you pay it.") + "</p></details>";
    h += '<div class="segment gros" style="margin-bottom:14px">' + [["ventes", L("Ventes", "Sales") + " (" + c.vendus + ")"], ["depenses", L("Dépenses", "Expenses") + " (" + euros(d.total) + ")"]].map(function (o) {
      return '<button data-onglet="' + o[0] + '" class="' + (COMPTA.onglet === o[0] ? "actif" : "") + '">' + o[1] + "</button>"; }).join("") + "</div>";
    h += COMPTA.onglet === "depenses" ? pageDepenses(d) : pageVentes(r, c, l);
    // une nouvelle lecture ne doit pas effacer le prix en train d'être tapé
    var actif = document.activeElement, saisie = actif && actif.dataset && actif.dataset.prix ? { id: actif.dataset.prix, valeur: actif.value } : null;
    enRendu = true; $("#co").innerHTML = h; enRendu = false;
    brancher();
    if (saisie) $$("[data-prix]").forEach(function (i) { if (i.dataset.prix === saisie.id) { i.value = saisie.valeur; i.focus(); } });
  }
  function pourcent(x) { return String(x).replace(".", L(",", ".")) + " %"; }
  function calcul(nom, montant) { return "<tr><td>" + nom + "</td><td>" + (montant < 0 ? "− " + euros(-montant) : euros(montant)) + "</td></tr>"; }

  function pageVentes(r, c, l) {
    var h = "";
    var vendus = r.lignes.filter(function (v) { return ["encaissee", "en_cours", "sans_achat", "a_acheter"].indexOf(v.groupe) >= 0; });
    var manquants = vendus.filter(function (v) { return v.cout == null; });
    if (!manquants.length) COMPTA.aRemplir = false;
    if (manquants.length) h += '<div class="alerte orange">' + L("<b>" + c.manquants + " article(s) vendu(s) introuvable(s) dans tes achats</b> (" + euros(c.ventes_manquants) + " de ventes) : autre SKU, ou pas encore acheté. Tape leur prix d'achat dans la liste, le bénéfice se met à jour.",
      "<b>" + c.manquants + " sold item(s) not found in your orders</b> (" + euros(c.ventes_manquants) + " of sales): another SKU, or not bought yet. Type their purchase price in the list and the profit updates.") + "</div>";
    h += '<div class="carte"><div class="ligne" style="margin-bottom:10px"><h2 style="margin:0">' + L("Articles vendus", "Items sold") + "</h2>" +
      (manquants.length ? '<div class="segment"><button data-remplir="" class="' + (COMPTA.aRemplir ? "" : "actif") + '">' + L("Tous", "All") + " (" + vendus.length + ')</button><button data-remplir="1" class="' + (COMPTA.aRemplir ? "actif" : "") + '">' + L("À remplir", "To fill in") + " (" + manquants.length + ")</button></div>" : "") +
      '<span class="etire"></span><a class="bouton petit" href="' + esc(adresse("/api/compta/tableur.csv", nomPeriode())) + '" download>' + L("Télécharger pour Excel", "Download for Excel") + "</a></div>" +
      (vendus.length ? table([L("Prix de vente", "Sale price"), L("Prix d'achat", "Purchase price"), L("Bénéfice", "Profit")], (COMPTA.aRemplir ? manquants : vendus).map(ligneVendue)) :
        '<p class="vide">' + L("Aucune vente sur cette période.", "No sales in this period.") + "</p>") + "</div>";

    // Ce qui n'est pas dans la liste reste visible, replié : rien ne disparaît en silence
    h += replie("restants", r.restants, "cout", L("Achetés mais pas vendus, pas comptés", "Bought but not sold, not counted"), L("Prix d'achat", "Purchase price"), ligneAchat) +
      replie("autres", r.lignes.filter(function (v) { return vendus.indexOf(v) < 0; }), "prix", L("Ventes annulées, suspendues ou écartées, pas comptées", "Cancelled, suspended or left-out sales, not counted"), L("Prix de vente", "Sale price"), ligneVente);
    h += '<p class="aide">' + L("Prix d'achat = ce que tu as payé à Shein ou Temu après bons de réduction, livraison et frais d'importation compris (une carte cadeau compte comme de l'argent). Le bénéfice de chaque ligne est avant dépenses, cotisations et impôt.", "Purchase price = what you paid Shein or Temu after coupons, shipping and import fees included (a gift card counts as money). Each line's profit is before expenses, contributions and tax.") +
      " " + L("Ventes lues ", "Sales read ") + ilYa(r.age) + (l.finie_le ? L(", achats lus ", ", purchases read ") + ilYa(Date.now() / 1000 - l.finie_le) : "") + '. <a href="#" id="coMaj">' + L("Relire les ventes", "Read sales again") + "</a><br>" +
      L("Mise à jour automatique : les ventes toutes les heures, les achats toutes les 2 heures de 9 h à 21 h (Chrome ouvert et connecté à Shein et Temu, extension 3.15 pour Temu).", "Automatic update: sales every hour, orders every 2 hours from 9 am to 9 pm (Chrome open and signed in to Shein and Temu, extension 3.15 for Temu).") + "</p>";
    return h;
  }

  // ------------------------------------------------ dépenses
  var CATEGORIES = {
    fixe: [["scalency", L("Abonnement Scalency", "Scalency subscription")], ["claude", L("Abonnement Claude", "Claude subscription")], ["site", L("Site en ligne (Railway)", "Online site (Railway)")], ["autre", L("Autre", "Other")]],
    ponctuelle: [["emails", "Emails"], ["telephone", L("Numéros de téléphone", "Phone numbers")], ["api", "API"], ["emballages", L("Emballages", "Packaging")], ["boost", L("Boosts Vinted", "Vinted boosts")], ["autre", L("Autre", "Other")]]
  };
  function nomDepense(d) {
    var c = CATEGORIES[d.fixe ? "fixe" : "ponctuelle"].filter(function (x) { return x[0] === d.categorie; })[0];
    return d.categorie === "autre" ? d.nom : (c ? c[1] : d.titre) + (d.nom ? " · " + d.nom : "");
  }
  function nomMois(m) { return new Date(m.slice(0, 7) + "-15T12:00:00").toLocaleDateString(loc(), { month: "long", year: "numeric" }); }
  function pageDepenses(d) {
    var m = COMPTA.modifier && d.liste.filter(function (x) { return x.id === COMPTA.modifier; })[0], fixe = m ? !!m.fixe : COMPTA.fixe, auj = comptaDate(new Date());
    var h = '<div class="carte" id="coForme"><div class="co-detail"><h2>' + (m ? L("Modifier la dépense", "Edit the expense") : L("Ajouter une dépense", "Add an expense")) + "</h2>" +
      (m ? "" : '<div class="segment" style="margin-bottom:12px"><button data-fixe="1" class="' + (fixe ? "actif" : "") + '">' + L("Tous les mois", "Every month") + '</button><button data-fixe="" class="' + (fixe ? "" : "actif") + '">' + L("Une seule fois", "One-off") + "</button></div>") +
      '<div class="co-forme"><div><label for="deCategorie">' + L("Quoi", "What") + '</label><select id="deCategorie">' + CATEGORIES[fixe ? "fixe" : "ponctuelle"].map(function (c) { return '<option value="' + c[0] + '"' + (m && m.categorie === c[0] ? " selected" : "") + ">" + c[1] + "</option>"; }).join("") + "</select></div>" +
      '<div><label for="deNom">' + L("Précision (facultatif)", "Details (optional)") + '</label><input id="deNom" maxlength="80" value="' + esc(m ? m.nom : "") + '"></div>' +
      '<div><label for="deMontant">' + (fixe ? L("Montant par mois (€)", "Amount per month (€)") : L("Montant (€)", "Amount (€)")) + '</label><input id="deMontant" inputmode="decimal" placeholder="19,90" value="' + (m ? m.montant.toFixed(2).replace(".", L(",", ".")) : "") + '"></div>' +
      '<div><label for="deDebut">' + (fixe ? L("À partir de", "Starting in") : L("Date", "Date")) + '</label><input id="deDebut" type="' + (fixe ? "month" : "date") + '" value="' + (m ? m.debut.slice(0, fixe ? 7 : 10) : fixe ? auj.slice(0, 7) : auj) + '"></div>' +
      '<div class="ligne"><button class="principal" id="deOk">' + (m ? L("Enregistrer", "Save") : L("Ajouter", "Add")) + "</button>" + (m ? '<button id="deAnnuler">' + L("Annuler", "Cancel") + "</button>" : "") + "</div></div>" +
      (m && fixe ? '<p class="aide">' + L("Le nouveau montant s'applique à tous les mois. Si le prix de l'abonnement a changé en cours de route, arrête celui-ci et ajoutes-en un nouveau.", "The new amount applies to every month. If the subscription price changed along the way, stop this one and add a new one.") + "</p>" : "") +
      (!fixe && d.api_mesuree ? '<p class="aide">' + L("Pour t'aider : Vinted Auto a utilisé environ ", "To help: Vinted Auto used about ") + euros(d.api_mesuree) + L(" d'API sur la période affichée. Ce n'est pas compté tant que tu ne l'ajoutes pas.", " of API over the period shown. It isn't counted until you add it.") + "</p>" : "") + "</div></div>";
    var fixes = d.liste.filter(function (x) { return x.fixe; }), ponctuelles = d.liste.filter(function (x) { return !x.fixe; });
    var dedans = ponctuelles.filter(function (x) { return x.fois; }), dehors = ponctuelles.filter(function (x) { return !x.fois; });
    h += '<div class="carte"><h2>' + L("Tous les mois", "Every month") + "</h2>" +
      '<p class="aide">' + L("Chaque abonnement compte en entier le 1er du mois.", "Each subscription counts in full on the 1st of the month.") + (d.mois ? "" : " " + L("La période affichée ne contient pas de 1er du mois : ils n'y sont pas comptés.", "The period shown has no 1st of the month: they aren't counted in it.")) + "</p>" +
      (fixes.length ? tableDepenses(fixes, d.fixes) : '<p class="vide">' + L("Aucun abonnement pour l'instant.", "No subscription yet.") + "</p>") + "</div>";
    h += '<div class="carte"><h2>' + L("Une seule fois", "One-off") + "</h2>" + (dedans.length ? tableDepenses(dedans, d.ponctuelles) : '<p class="vide">' + L("Aucune dépense ponctuelle sur cette période.", "No one-off expense in this period.") + "</p>") + "</div>";
    if (dehors.length) h += '<details class="carte" data-replie="dehors"' + (COMPTA.deplies.dehors ? " open" : "") + "><summary>" + L("À d'autres dates, pas comptées ici", "On other dates, not counted here") + " (" + dehors.length + ")</summary>" + tableDepenses(dehors, null) + "</details>";
    return h;
  }
  function tableDepenses(liste, total) {
    return '<div class="tableau co-depenses"><table><tbody>' + liste.map(function (x) {
      var quand = x.fixe ? L("depuis ", "since ") + nomMois(x.debut) + (x.fin ? L(", arrêté après ", ", stopped after ") + nomMois(x.fin) : "") : new Date(x.debut + "T12:00:00").toLocaleDateString(loc(), { day: "numeric", month: "long", year: "numeric" });
      return '<tr><td><div class="t">' + esc(nomDepense(x)) + '</div><div class="m">' + quand + ' · <a href="#" data-de="modifier" data-id="' + x.id + '">' + L("Modifier", "Edit") + "</a>" +
        (x.fixe ? ' · <a href="#" data-de="' + (x.fin ? "reprendre" : "arreter") + '" data-id="' + x.id + '">' + (x.fin ? L("Reprendre", "Resume") : L("Arrêter", "Stop")) + "</a>" : "") + ' · <a href="#" data-de="supprimer" data-id="' + x.id + '">' + L("Supprimer", "Delete") + "</a></div></td>" +
        '<td class="n"><b>' + euros(x.fixe ? x.compte : x.montant) + "</b>" + (x.fixe ? '<div class="m">' + x.fois + " × " + euros(x.montant) + "</div>" : "") + "</td></tr>";
    }).join("") + (total == null ? "" : '<tr class="total"><td>' + L("Total sur la période", "Total for the period") + '</td><td class="n">' + euros(total) + "</td></tr>") + "</tbody></table></div>";
  }
  function brancherDepenses() {
    $$("[data-fixe]").forEach(function (b) { b.onclick = function () { COMPTA.fixe = !!b.dataset.fixe; rendre(); }; });
    function envoyer(chemin, corps, message) {
      api("POST", chemin, corps).then(function () { COMPTA.modifier = null; if (document.activeElement) document.activeElement.blur(); toast(message); charger(); }).catch(function (e) { toast(e.message, 6000); });
    }
    if ($("#deOk")) {
      var ok = function () {
        var m = COMPTA.modifier && donnees.depenses.liste.filter(function (x) { return x.id === COMPTA.modifier; })[0], debut = $("#deDebut").value, fixe = m ? !!m.fixe : COMPTA.fixe;
        var p = donnees.depenses, dehors = fixe ? debut + "-01" > p.au : debut < p.du || debut > p.au;
        envoyer("/api/compta/depense", { id: m ? m.id : 0, fixe: fixe, categorie: $("#deCategorie").value, nom: $("#deNom").value, montant: $("#deMontant").value, debut: debut },
          dehors ? L("Enregistré ✔ Cette dépense n'est pas dans la période affichée.", "Saved ✔ This expense isn't in the period shown.") : L("Enregistré ✔", "Saved ✔"));
      };
      $("#deOk").onclick = ok;
      ["#deNom", "#deMontant"].forEach(function (i) { $(i).onkeydown = function (e) { if (e.key === "Enter") ok(); }; });
      if ($("#deAnnuler")) $("#deAnnuler").onclick = function () { COMPTA.modifier = null; rendre(); };
    }
    $$("[data-de]").forEach(function (a) { a.onclick = function (e) {
      e.preventDefault();
      var id = +a.dataset.id, quoi = a.dataset.de, x = donnees.depenses.liste.filter(function (y) { return y.id === id; })[0];
      if (quoi === "modifier") { COMPTA.modifier = id; rendre(); $("#coForme").scrollIntoView({ block: "center" }); $("#deMontant").focus(); return; }
      if (quoi === "supprimer" && !confirm(L("Supprimer « ", "Delete “") + nomDepense(x) + L(" » ? ", "”? ") + (x.fixe ? L("Elle disparaît aussi des mois passés. Si tu as juste résilié l'abonnement, choisis plutôt « Arrêter ».", "It also disappears from past months. If you only cancelled the subscription, choose “Stop” instead.") : ""))) return;
      envoyer("/api/compta/depense/action", { id: id, quoi: quoi, mois: comptaDate(new Date()).slice(0, 7) },
        quoi === "supprimer" ? L("Supprimée", "Deleted") : quoi === "arreter" ? L("Arrêté : ce mois-ci est le dernier compté.", "Stopped: this month is the last one counted.") : L("Repris ✔", "Resumed ✔"));
    }; });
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
      v.achat && v.achat.retour ? L("retour en cours", "being returned") : "", v.groupe === "a_acheter" ? L("colis pas encore envoyé", "parcel not shipped yet") : ""];
    var achat = manque || tape ? '<input data-prix="' + esc(v.id) + '" inputmode="decimal" placeholder="' + L("à remplir", "fill in") + '" aria-label="' + L("Prix d'achat", "Purchase price") + '" value="' + (tape ? euros(v.cout).replace(/[^0-9.,]/g, "") : "") + '">' +
      (manque ? '<div class="co-manque">' + L("pas trouvé dans tes achats", "not found in your orders") + "</div>" : "") : euros(v.cout);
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
    return "<tr>" + article(a.photo, a.titre, [L("acheté le ", "bought ") + jour(a.date), esc(a.variante), etat, a.boutique === "temu" ? "Temu" : "", a.suivi === "retour" ? L("retour en cours", "being returned") : ""], "") + sku(a.sku) +
      prix(L("Prix d'achat", "Purchase price"), euros(a.cout)) + "</tr>";
  }
  function detail(v, colonnes) {
    if (!v || COMPTA.ouvert !== v.id) return "";
    return '<tr class="co-ligne-detail"><td colspan="' + colonnes + '"><div class="co-detail">' +
        '<label>' + L("L'achat qui correspond", "The matching purchase") + '</label><div class="ligne"><select id="coAchat" class="etire"><option value="">' + L("Choisir dans tes achats sans vente…", "Pick from your purchases without a sale…") + "</option>" +
        donnees.libres.map(function (a) { return '<option value="' + esc(a.id) + '">' + esc(new Date(a.date * 1000).toLocaleDateString(loc()) + " · " + euros(a.cout) + " · " + a.titre.slice(0, 70) + (a.variante ? " · " + a.variante : "")) + "</option>"; }).join("") + '</select><button id="coLier">' + L("Relier", "Link") + "</button></div>" +
        (v.prix_scalency ? '<p class="aide">' + L("Scalency indique un prix d'achat de ", "Scalency says the purchase price is ") + euros(v.prix_scalency) + "</p>" : "") +
        '<label style="margin-top:10px">' + L("Ou le prix payé (€)", "Or the price paid (€)") + '</label><div class="ligne"><input id="coPrix" inputmode="decimal" style="width:120px" placeholder="7,50"><button id="coSaisir">' + L("Enregistrer", "Save") + "</button></div>" +
        '<div class="ligne" style="margin-top:12px">' + (v.source === "saisi" || v.source === "choisi" || v.ecartee ? '<button id="coAuto">' + L("Revenir au calcul automatique", "Back to automatic") + "</button>" : "") +
        (v.ecartee ? "" : '<button id="coEcarter">' + L("Ne pas compter cette vente", "Don't count this sale") + "</button>") + "</div></div></td></tr>";
  }
  function brancher() {
    brancherErreur(); brancherDepenses();
    $$("[data-onglet]").forEach(function (b) { b.onclick = function () { COMPTA.onglet = b.dataset.onglet; COMPTA.ouvert = ""; COMPTA.modifier = null; rendre(); }; });
    $$("[data-ouvrir]").forEach(function (b) { b.onclick = function (e) { e.preventDefault(); COMPTA.ouvert = COMPTA.ouvert === b.dataset.ouvrir ? "" : b.dataset.ouvrir; rendre(); }; });
    $$("[data-replie]").forEach(function (d) { d.ontoggle = function () { COMPTA.deplies[d.dataset.replie] = d.open; }; });
    if ($("#coMaj")) $("#coMaj").onclick = function (e) { e.preventDefault(); api("POST", "/api/compta/actualiser").then(function () { toast(L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…")); attendre(2000); }).catch(function (er) { toast(er.message, 6000); }); };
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
  ETAT.minuteur = setInterval(function () { if (!COMPTA.ouvert && !COMPTA.modifier && !($("#deMontant") && ($("#deMontant").value || $("#deNom").value))) charger(); }, 300000);      // page laissée ouverte (pas pendant une correction)
  charger();
}
