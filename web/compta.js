/* Vinted Auto : onglet « Comptabilité » (Ethan seul) : ventes Scalency rapprochées des commandes Shein. */
"use strict";

var COMPTA = { groupe: "", ouvert: "", toutes: false };

function comptaExtensionOk() { var v = versionExtension(); return v[0] > 3 || (v[0] === 3 && (v[1] || 0) >= 6); }

function pageCompta() {
  var minuteur = null, donnees = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Comptabilité", "Accounting") + '</h1><p class="sous-titre">' +
    L("Tes ventes Vinted moins ce que tu as payé sur Shein. Toi seul vois cette page.", "Your Vinted sales minus what you paid on Shein. Only you can see this page.") + '</p></div>' +
    '<label class="ligne" style="margin:0">' + L("Depuis le", "Since") + ' <input type="date" id="coDepuis" style="width:auto"></label>' +
    '<button id="coAchats" class="principal">' + L("Lire mes achats Shein", "Read my Shein orders") + '</button></div>' +
    '<div id="co"><p class="vide">…</p></div>';
  $("#coDepuis").onchange = function () {
    if (!this.value) return;
    api("POST", "/api/compta/depuis", { depuis: this.value }).then(function () { charger(); }).catch(function (e) { toast(e.message, 6000); });
  };
  $("#coAchats").onclick = lireAchatsShein;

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
    api("GET", "/api/compta" + (relire ? "?relire=1" : "")).then(function (r) {
      if (!$("#co")) return;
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
    if (document.activeElement !== $("#coDepuis")) $("#coDepuis").value = r.depuis;
    var t = r.totaux, l = r.achats.lecture, h = alerteErreur(r);
    if (r.perime) h += '<div class="alerte bleu">' + L("Lecture des ventes plus anciennes en cours : les chiffres vont changer.", "Reading older sales: the figures will change.") + "</div>";
    if (lectureActive(r)) h += '<div class="alerte bleu">' + L("Lecture de tes commandes Shein… ", "Reading your Shein orders… ") + (l.total ? l.faites + " / " + l.total : "") + "</div>";
    else if (l.erreur) h += '<div class="alerte rouge">' + esc(l.erreur) + "</div>";
    else if (l.en_cours) h += '<div class="alerte orange">' + L("La lecture de Shein s'est arrêtée avant la fin : relance-la, elle reprendra où elle en était.", "Reading Shein stopped before the end: start it again, it will pick up where it left off.") + "</div>";
    else if (!l.finie_le) h += '<div class="alerte orange">' + L("Tes achats Shein n'ont pas encore été lus : clique sur « Lire mes achats Shein » dans le Chrome où tu es connecté à Shein.", "Your Shein orders haven't been read yet: click “Read my Shein orders” in the Chrome where you're signed in to Shein.") + "</div>";
    if (l.problemes && l.problemes.length) h += '<div class="alerte orange">' + l.problemes.map(esc).join("<br>") + "</div>";

    function kpi(v, nom, aide, coul) { return '<div class="kpi" style="--k:' + coul + '"><div class="v">' + v + '</div><div class="l">' + nom + '</div><div class="aide" style="order:3">' + aide + "</div></div>"; }
    var attente = t.sans_achat.n + t.a_acheter.n;
    h += '<div class="grille4" style="margin-bottom:14px">' +
      kpi(euros(t.encaissee.benefice), L("bénéfice encaissé", "profit received"), t.encaissee.n + L(" vente(s) finalisée(s)", " completed sale(s)"), "var(--vert)") +
      kpi(euros(t.en_cours.benefice), L("bénéfice en cours", "profit on the way"), t.en_cours.n + L(" vente(s), argent pas encore reçu", " sale(s), money not received yet"), "var(--accent)") +
      kpi(attente, L("ventes sans achat retrouvé", "sales with no purchase found"), euros(t.sans_achat.ventes + t.a_acheter.ventes) + L(" de ventes, hors bénéfice", " in sales, not in the profit"), "var(--orange)") +
      kpi(euros(r.achats.paye), L("payé à Shein", "paid to Shein"), r.achats.articles + L(" article(s), remboursés déduits", " item(s), refunds deducted"), "var(--violet)") + "</div>";

    if (r.mois.length) {
      h += '<div class="carte"><h2>' + L("Par mois de vente", "By month of sale") + '</h2><div class="tableau"><table><thead><tr><th>' + [L("Mois", "Month"), L("Ventes", "Sales"), L("Encaissé", "Received"), L("Achats", "Purchases"), L("Bénéfice encaissé", "Profit received"), L("Bénéfice en cours", "Profit on the way"), L("Sans achat", "No purchase")].join("</th><th>") + "</th></tr></thead><tbody>" +
        r.mois.map(function (m) {
          var nom = new Date(m.mois + "-15").toLocaleDateString(loc(), { month: "long", year: "numeric" });
          return "<tr><td><b>" + esc(nom) + "</b></td><td>" + m.ventes + "</td><td>" + euros(m.encaisse) + "</td><td>" + euros(m.cout) + "</td><td><b>" + euros(m.benefice) + "</b></td><td>" + euros(m.en_cours) + "</td><td>" + (m.sans_achat || "–") + "</td></tr>";
        }).join("") + "</tbody></table></div></div>";
    }

    var onglets = [
      ["sans_achat", L("À compléter", "To complete"), t.sans_achat.n, L("Articles envoyés dont l'achat n'a pas été retrouvé (Temu, ou vente sans SKU). Choisis l'achat ou tape le prix payé : la vente entre alors dans le bénéfice.", "Items shipped whose purchase wasn't found (Temu, or a sale without SKU). Pick the purchase or type the price paid: the sale then counts in the profit.")],
      ["encaissee", L("Encaissées", "Received"), t.encaissee.n, ""],
      ["en_cours", L("En cours", "On the way"), t.en_cours.n, L("Vendu et acheté, mais Vinted ne t'a pas encore versé l'argent.", "Sold and bought, but Vinted hasn't paid you yet.")],
      ["a_acheter", L("Pas encore d'achat", "No purchase yet"), t.a_acheter.n, L("Vendu, colis pas encore envoyé, et aucune commande Shein trouvée : en général l'article reste à acheter.", "Sold, parcel not shipped, and no Shein order found: usually the item still has to be bought.")],
      ["restants", L("Achats sans vente", "Purchases without a sale"), r.restants.length, L("Payé à Shein, mais aucune vente en face : stock, vente annulée après l'achat, ou achat personnel. Pas déduit du bénéfice. ", "Paid to Shein with no matching sale: stock, sale cancelled after buying, or personal purchase. Not deducted from the profit. ") + "<b>" + euros(r.achats.sans_vente) + "</b>" + (r.achats.retours ? L(", plus ", ", plus ") + "<b>" + euros(r.achats.retours) + "</b>" + L(" en cours de retour chez Shein.", " being returned to Shein.") : ".")],
      ["annulee", L("Annulées", "Cancelled"), t.annulee.n, L("Ventes annulées ou remboursées à l'acheteur : elles ne comptent pas.", "Sales cancelled or refunded to the buyer: they don't count.")],
      ["a_verifier", L("À vérifier", "To check"), t.a_verifier.n, L("Transaction suspendue, délai d'envoi dépassé ou retour : on ne sait pas encore si l'argent arrivera. Pas compté.", "Suspended transaction, missed shipping deadline or return: it's not known yet whether the money will arrive. Not counted.")],
      ["ecartee", L("Écartées", "Left out"), t.ecartee.n, L("Ventes que tu as sorties de la comptabilité.", "Sales you took out of the accounts.")]
    ].filter(function (o) { return o[2] || o[0] === "encaissee"; });
    if (!onglets.some(function (o) { return o[0] === COMPTA.groupe; })) COMPTA.groupe = onglets[0][0];
    var actif = onglets.filter(function (o) { return o[0] === COMPTA.groupe; })[0];
    h += '<div class="filtres"><div class="segment">' + onglets.map(function (o) { return '<button data-g="' + o[0] + '" class="' + (o === actif ? "actif" : "") + '">' + o[1] + " (" + o[2] + ")</button>"; }).join("") + '</div><span class="etire"></span><a class="bouton" href="/api/compta/tableur.csv" download>' + L("Télécharger pour Excel", "Download for Excel") + "</a></div>";
    var liste = COMPTA.groupe === "restants" ? r.restants : r.lignes.filter(function (x) { return x.groupe === COMPTA.groupe; });
    var visibles = COMPTA.toutes ? liste : liste.slice(0, 60);
    h += '<div class="carte">' + (actif[3] ? '<p class="aide">' + actif[3] + "</p>" : "") +
      (liste.length ? '<div class="liste">' + visibles.map(COMPTA.groupe === "restants" ? ligneAchat : ligneVente).join("") + "</div>" : '<p class="vide">' + L("Rien ici.", "Nothing here.") + "</p>") +
      (visibles.length < liste.length ? '<button id="coToutes" style="margin-top:10px">' + L("Tout afficher", "Show all") + " (" + liste.length + ")</button>" : "") + "</div>";
    h += '<p class="aide">' + L("Prix d'achat = ce que tu as payé à Shein après bons de réduction, livraison comprise (une carte cadeau compte comme de l'argent). Le bénéfice ne retire pas Scalency, l'IA, les emballages, la publicité ni tes cotisations.", "Purchase price = what you paid Shein after coupons, shipping included (a gift card counts as money). The profit doesn't deduct Scalency, AI, packaging, ads or your taxes.") +
      " " + L("Ventes lues ", "Sales read ") + ilYa(r.age) + (l.finie_le ? L(", achats lus ", ", purchases read ") + ilYa(Date.now() / 1000 - l.finie_le) : "") + '. <a href="#" id="coMaj">' + L("Relire les ventes", "Read sales again") + "</a></p>";
    $("#co").innerHTML = h;
    brancher();
  }
  function alerteErreur(r) { return r.erreur ? '<div class="alerte rouge">' + esc(r.erreur) + ' <a href="#" id="coRelire">' + L("Réessayer", "Try again") + "</a></div>" : ""; }
  function brancherErreur() { if ($("#coRelire")) $("#coRelire").onclick = function (e) { e.preventDefault(); charger(true); attendre(); }; }
  function vignette(u) { return /^https:\/\//.test(u || "") ? '<img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>'; }

  function ligneAchat(a) {
    var info = [new Date(a.date * 1000).toLocaleDateString(loc(), { day: "numeric", month: "short" }), esc(a.variante), L("commande ", "order ") + esc(a.commande)];
    if (a.suivi === "retour") info.push('<span class="erreur">' + L("retour en cours", "being returned") + "</span>");
    if (a.vente_annulee) info.push(L("vente annulée : ", "cancelled sale: ") + esc(a.vente_annulee));
    return '<div class="produit" style="grid-template-columns:60px 1fr auto">' + vignette(a.photo) + '<div style="min-width:0"><div class="t">' + esc(a.titre) + '</div><div class="m">' + info.filter(Boolean).join(" · ") + "</div></div><b>" + euros(a.cout) + "</b></div>";
  }
  function ligneVente(v) {
    var ouvert = COMPTA.ouvert === v.id;
    var info = [dateCourte(v.date), esc(v.compte), esc(v.statut)];
    if (v.temu) info.push("Temu");
    if (v.source === "saisi") info.push(L("prix tapé par toi", "price typed by you"));
    if (v.achat) info.push(L("acheté le ", "bought ") + new Date(v.achat.date * 1000).toLocaleDateString(loc(), { day: "numeric", month: "short" }) + " (" + esc(v.achat.commande) + ")" + (v.achat.retour ? L(", retour en cours", ", being returned") : ""));
    var droite = '<div style="text-align:right;white-space:nowrap"><b style="font-size:18px" class="' + (v.benefice == null ? "" : v.benefice >= 0 ? "ok" : "erreur") + '">' + (v.benefice == null ? (v.prix == null ? "?" : euros(v.prix)) : (v.benefice >= 0 ? "+" : "") + euros(v.benefice)) + '</b><div class="aide">' +
      (v.benefice == null ? L("prix de vente", "sale price") : euros(v.prix) + " − " + euros(v.cout)) + '</div><button class="petit" data-ouvrir="' + esc(v.id) + '">' + (ouvert ? L("Fermer", "Close") : L("Corriger", "Edit")) + "</button></div>";
    var h = '<div class="produit" style="grid-template-columns:60px 1fr auto">' + vignette(v.photo) + '<div style="min-width:0"><div class="t">' + esc(v.titre) + '</div><div class="m">' + info.filter(Boolean).join(" · ") + "</div></div>" + droite;
    if (ouvert) {
      h += '<div class="co-detail" style="grid-column:1/-1;border-top:1px solid var(--bord);padding-top:12px">' +
        '<label>' + L("L'achat Shein qui correspond", "The matching Shein purchase") + '</label><div class="ligne"><select id="coAchat" class="etire"><option value="">' + L("Choisir dans tes achats sans vente…", "Pick from your purchases without a sale…") + "</option>" +
        donnees.restants.map(function (a) { return '<option value="' + esc(a.id) + '">' + esc(new Date(a.date * 1000).toLocaleDateString(loc()) + " · " + euros(a.cout) + " · " + a.titre.slice(0, 70) + (a.variante ? " · " + a.variante : "")) + "</option>"; }).join("") + '</select><button id="coLier">' + L("Relier", "Link") + "</button></div>" +
        '<label style="margin-top:10px">' + L("Ou le prix payé (€)", "Or the price paid (€)") + '</label><div class="ligne"><input id="coPrix" inputmode="decimal" style="width:120px" placeholder="7,50" value="' + (v.source === "saisi" ? String(v.cout).replace(".", ",") : "") + '"><button id="coSaisir">' + L("Enregistrer", "Save") + "</button>" +
        (v.prix_scalency ? '<span class="aide">' + L("Scalency indique ", "Scalency says ") + euros(v.prix_scalency) + "</span>" : "") + "</div>" +
        '<div class="ligne" style="margin-top:12px">' + (v.source === "saisi" || v.source === "choisi" || v.ecartee ? '<button id="coAuto">' + L("Revenir au calcul automatique", "Back to automatic") + "</button>" : "") +
        (v.ecartee ? "" : '<button id="coEcarter">' + L("Ne pas compter cette vente", "Don't count this sale") + "</button>") + "</div></div>";
    }
    return h + "</div>";
  }
  function brancher() {
    brancherErreur();
    $$("[data-g]").forEach(function (b) { b.onclick = function () { COMPTA.groupe = b.dataset.g; COMPTA.ouvert = ""; COMPTA.toutes = false; rendre(); }; });
    $$("[data-ouvrir]").forEach(function (b) { b.onclick = function () { COMPTA.ouvert = COMPTA.ouvert === b.dataset.ouvrir ? "" : b.dataset.ouvrir; rendre(); }; });
    if ($("#coToutes")) $("#coToutes").onclick = function () { COMPTA.toutes = true; rendre(); };
    $("#coMaj").onclick = function (e) { e.preventDefault(); api("POST", "/api/compta/actualiser").then(function () { toast(L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…")); attendre(2000); }).catch(function (er) { toast(er.message, 6000); }); };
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
  charger();
}
