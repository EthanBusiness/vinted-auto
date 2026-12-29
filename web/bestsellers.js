/* Vinted Auto : onglet « Best-sellers » (tes ventes Scalency regroupées par article). */
"use strict";

var BEST = { jours: 30, compte: "", ouvert: "" };
(function () { try { var j = localStorage.getItem("va_best_jours"); if (j !== null && [7, 30].indexOf(+j) >= 0) BEST.jours = +j; } catch (e) { /* rien */ } })();

function dateCourte(iso) {
  if (!iso) return "";
  var d = new Date(iso);
  return d.toLocaleDateString(loc(), { day: "numeric", month: "short" });
}
function ilYa(s) {
  if (s < 90) return L("à l'instant", "just now");
  if (s < 3600) return L("il y a ", "") + Math.round(s / 60) + " min" + L("", " ago");
  return L("il y a ", "") + Math.round(s / 3600) + " h" + L("", " ago");
}
function pastillesComptes(liste, coul) {
  return liste.map(function (x) { return '<span class="badge sans" style="' + (coul ? "background:" + coul : "") + '">' + esc(x) + "</span>"; }).join(" ");
}

// Ouvre la catégorie exacte de l'article vendu. Pas encore lue par l'extension : on ouvre sa fiche (la catégorie y est en haut)
function boutonCategorie(l, cls) {
  var lien = l.recherche || l.lien;
  if (!lien) return '<span class="aide">' + L("Lien Shein inconnu", "Shein link unknown") + "</span>";
  return '<a class="' + cls + '" target="_blank" rel="noopener noreferrer" href="' + esc(lien) + '" data-niche="' + esc(l.cle) + '"' +
    (l.recherche ? "" : ' title="' + esc(L("Catégorie pas encore lue : elle est écrite en haut de la fiche", "Category not read yet: it is shown at the top of the page")) + '"') + ">" +
    (l.recherche ? L("Voir la même catégorie", "See the same category") : L("Voir la fiche", "See the item page")) + " ↗</a>";
}

function pageBestsellers() {
  var minuteur = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Best-sellers", "Best-sellers") + '</h1><p class="sous-titre" id="bsSous">' +
    L("Ce qui se vend, et sur quel compte.", "What sells, and on which account.") + '</p></div>' +
    '<button id="bsMaj">' + L("Actualiser", "Refresh") + "</button></div>" +
    '<div class="filtres"><div class="segment">' + [[7, L("7 derniers jours", "Last 7 days")], [30, L("30 derniers jours", "Last 30 days")]].map(function (x) {
      return '<button data-j="' + x[0] + '" class="' + (x[0] === BEST.jours ? "actif" : "") + '">' + x[1] + "</button>";
    }).join("") + '</div><select id="bsCompte" style="width:auto"><option value="">' + L("Tous les comptes", "All accounts") + "</option></select></div>" +
    '<div id="bs"><p class="vide">…</p></div>';
  $$("[data-j]").forEach(function (b) {
    b.onclick = function () {
      BEST.jours = +b.dataset.j; try { localStorage.setItem("va_best_jours", BEST.jours); } catch (e) { /* rien */ }
      $$("[data-j]").forEach(function (x) { x.classList.toggle("actif", x === b); }); charger();
    };
  });
  $("#bsCompte").onchange = function () { BEST.compte = this.value; charger(); };
  $("#bsMaj").onclick = function () {
    api("POST", "/api/bestsellers/actualiser").then(function () { toast(L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…")); attendre(); })
      .catch(function (e) { toast(e.message, 6000); });
  };
  function attendre() { clearTimeout(minuteur); minuteur = setTimeout(function () { if ($("#bs")) charger(); }, 4000); }
  function charger() {
    api("GET", "/api/bestsellers?jours=" + BEST.jours + (BEST.compte ? "&compte=" + encodeURIComponent(BEST.compte) : "")).then(function (r) {
      if (!$("#bs")) return;
      if (r.en_cours) attendre();
      rendre(r);
    }).catch(function (e) {
      if (!$("#bs")) return;
      // 502 / 503 / 504 : le site en ligne redémarre (mise à jour Railway) : on réessaie tout seul
      if (/\b(502|503|504)\b/.test(e.message)) {
        $("#bs").innerHTML = '<div class="carte"><p>' + L("Le site redémarre (mise à jour en cours). Je réessaie tout seul dans quelques secondes…", "The site is restarting (update in progress). Retrying in a few seconds…") + "</p></div>";
        clearTimeout(minuteur); minuteur = setTimeout(function () { if ($("#bs")) charger(); }, 8000);
        return;
      }
      $("#bs").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>";
    });
  }

  function rendre(r) {
    if (r.sans_cle) {
      $("#bs").innerHTML = '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>";
      return;
    }
    if (!r.pret) {
      $("#bs").innerHTML = r.erreur ? '<p class="erreur">' + esc(r.erreur) + "</p>" :
        '<div class="carte"><p>' + L("Lecture de tes ventes des 30 derniers jours dans Scalency…", "Reading your last 30 days of sales from Scalency…") + (r.progression ? " " + esc(r.progression) : "") + "</p></div>";
      return;
    }
    var sel = $("#bsCompte");
    if (sel.options.length <= 1 && r.comptes.length) {
      sel.innerHTML += r.comptes.map(function (c) { return '<option value="' + esc(c.login) + '">' + esc(c.login) + "</option>"; }).join("");
      sel.value = BEST.compte;
    }
    $("#bsSous").textContent = L("Ventes lues dans Scalency ", "Sales read from Scalency ") + ilYa(r.age) + (r.en_cours ? L(" · mise à jour en cours…", " · updating…") : "") + ".";
    var t = r.total;
    function kpi(ic, v, l, coul) { return '<div class="kpi" style="--k:' + coul + '"><div class="ic">' + ic + '</div><div class="v">' + v + '</div><div class="l">' + l + "</div></div>"; }
    var h = (r.erreur ? '<div class="alerte rouge">' + esc(r.erreur) + "</div>" : "") +
      '<div class="grille4" style="margin-bottom:14px">' +
      kpi("🛍️", t.ventes, L("ventes", "sales"), "var(--vert)") +
      kpi("💶", euros(t.ca), L("chiffre d'affaires", "revenue"), "var(--accent)") +
      kpi("📦", t.articles, L("articles différents vendus", "different items sold"), "var(--violet)") +
      kpi("↩️", t.annulees, L("annulées", "cancelled") + (t.ventes + t.annulees ? " (" + Math.round(100 * t.annulees / (t.ventes + t.annulees)) + " %)" : ""), "var(--rouge)") + "</div>";

    if (!BEST.compte && r.comptes.length) {
      h += '<div class="carte"><h2>' + L("Ventes par compte", "Sales per account") + '</h2><div class="tableau"><table><thead><tr><th>' + L("Compte", "Account") + "</th><th>" + L("Ventes", "Sales") + "</th><th>" + L("Chiffre d'affaires", "Revenue") + "</th><th>" + L("Annulées", "Cancelled") + "</th><th>" + L("Annonces en ligne", "Live listings") + "</th></tr></thead><tbody>" +
        r.comptes.map(function (c) {
          return '<tr><td><a href="#" data-compte="' + esc(c.login) + '"><b>' + esc(c.login) + "</b></a> " + (c.statut && c.statut !== "ok" ? badgeCompte(c.statut) : "") + "</td><td>" + c.ventes + "</td><td>" + euros(c.ca) + "</td><td>" + (c.annulees || "–") + "</td><td>" + (r.lecture_en_ligne ? c.en_ligne : "–") + "</td></tr>";
        }).join("") + "</tbody></table></div></div>";
    }

    var k = r.categories || {};
    if (k.reste) h += '<div class="alerte ' + (k.extension && !k.bloque ? "bleu" : "orange") + '">' +
      L("Catégories Shein lues : ", "Shein categories read: ") + "<b>" + k.lues + " / " + (k.lues + k.reste) + "</b>. " +
      (!k.extension ? L("La lecture attend un Chrome ouvert avec l'extension à jour (ton mini PC) : ", "Reading is waiting for an open Chrome with the up-to-date extension (your mini PC): ") + '<a href="#extension">' + L("installer la dernière version", "install the latest version") + "</a>." :
        k.bloque ? L("Shein demande une vérification, la lecture reprendra toute seule dans 30 minutes au plus.", "Shein is asking for a verification, reading will resume by itself within 30 minutes.") :
        L("La lecture avance toute seule. En attendant, le bouton des autres articles ouvre leur fiche.", "Reading goes on by itself. Meanwhile, the other items' button opens their item page.")) + "</div>";

    h += '<div class="carte"><h2>' + L("Articles les plus vendus", "Best-selling items") + '</h2><p class="aide">' +
      L("Clique sur un article pour voir ses comptes et ouvrir sa catégorie Shein. La marge = prix moyen moins le prix Shein connu par Vinted Auto (vide si l'article n'est pas passé par Vinted Auto).", "Click an item to see its accounts and open its Shein category. Margin = average price minus the Shein price Vinted Auto knows (empty if the item didn't go through Vinted Auto).") + "</p>" +
      (r.lignes.length ? '<div class="liste">' + r.lignes.map(ligne).join("") + "</div>" : '<p class="vide">' + L("Aucune vente sur cette période.", "No sales in this period.") + "</p>") + "</div>";
    $("#bs").innerHTML = h;
    $$("[data-compte]").forEach(function (a) { a.onclick = function (e) { e.preventDefault(); BEST.compte = a.dataset.compte; $("#bsCompte").value = BEST.compte; charger(); }; });
    $$("[data-ouvrir]").forEach(function (el) { el.onclick = function (e) { if (e.target.closest(".bs-detail")) return; BEST.ouvert = BEST.ouvert === el.dataset.ouvrir ? "" : el.dataset.ouvrir; rendre(r); }; });
    $$("[data-niche]").forEach(function (a) { a.addEventListener("click", function () { retenirNiche(a.dataset.niche); }); });
    $$(".bs-cc").forEach(function (c) { c.onchange = function () { c.closest(".compte-case").classList.toggle("coche", c.checked); }; });
    $$("[data-remettre]").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        var boite = b.closest(".bs-detail");
        var comptes = $$(".bs-cc", boite).filter(function (c) { return c.checked; }).map(function (c) { return c.value; });
        if (!comptes.length) return toast(L("Coche au moins un compte.", "Tick at least one account."));
        b.disabled = true;
        api("POST", "/api/bestsellers/remettre", { cle: b.dataset.remettre, comptes: comptes }).then(function (x) {
          if (x.produits && x.produits.length) envoyerAExtension(x.produits);
          toast("✔ " + x.message, 6000);
          if (x.produit_id) location.hash = "#articles?produit=" + x.produit_id;
        }).catch(function (er) { toast(er.message, 7000); b.disabled = false; });
      };
    });
  }

  // Ce qui servira à générer les photos des copies : celles choisies pendant la modification, s'il y en a une
  function modele(l) {
    var prix = l.prix_copie ? '<p class="aide" style="margin-top:10px">' + L("Prix repris de ta modification : ", "Price taken from your edit: ") + "<b>" + euros(l.prix_copie) + "</b></p>" : "";
    if (!l.modif) return prix + '<p class="aide" style="margin-top:10px">' + L("Pas de modification avec photos choisies : les photos partiront de la fiche de l'article.", "No edit with chosen photos: the photos will be based on the item's page.") + "</p>";
    return prix + '<p class="aide" style="margin-top:10px">' + L("Les photos seront générées à partir de celles que tu as choisies dans ta modification", "Photos will be generated from the ones you chose in your edit") +
      (l.modif.variante ? " (" + esc(l.modif.variante) + ")" : "") + L(" :", ":") + '</p><div class="ligne bs-modele" style="gap:6px">' + l.modif.photos.map(function (u) {
        return '<img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer" style="width:56px;height:72px;object-fit:cover;border-radius:8px">';
      }).join("") + "</div>";
  }

  function ligne(l) {
    var ouvert = BEST.ouvert === l.cle;
    var info = [l.ventes + " " + L("vente(s)", "sale(s)"), euros(l.ca), L("moy. ", "avg ") + euros(l.prix_moyen)];
    if (l.marge != null) info.push('<span class="ok">' + L("marge ≈ ", "margin ≈ ") + euros(l.marge) + "</span>");
    if (l.annulees) info.push('<span class="erreur">' + l.annulees + " " + L("annulée(s)", "cancelled") + "</span>");
    info.push(L("dernière : ", "last: ") + dateCourte(l.derniere));
    var h = '<div class="produit bs-ligne" data-ouvrir="' + esc(l.cle) + '" style="grid-template-columns:60px 1fr auto;cursor:pointer">' +
      (l.photo ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div style="min-width:0"><div class="t">' + esc(l.titre) + '</div><div class="m">' + info.join(" · ") + "</div>" +
      '<div class="m" style="margin-top:4px">' + L("Vendu sur : ", "Sold on: ") + pastillesComptes(l.vendu_sur.map(function (c) { return c.login + (c.n > 1 ? " ×" + c.n : ""); })) + "</div></div>" +
      '<div style="text-align:right"><b style="font-size:22px">' + l.ventes + "</b><div class=\"aide\">" + (l.libres.length ? l.libres.length + L(" compte(s) libre(s)", " free account(s)") : L("partout", "everywhere")) + "</div></div>";
    if (ouvert) {
      h += '<div class="bs-detail" style="grid-column:1/-1;border-top:1px solid var(--bord);padding-top:12px;cursor:default">' +
        '<p class="aide">' + L("En ligne sur : ", "Live on: ") + (l.en_ligne_sur.length ? pastillesComptes(l.en_ligne_sur) : L("aucun compte en ce moment", "no account right now")) + "</p>" +
        (l.en_cours_sur.length ? '<p class="aide">' + L("En préparation dans Vinted Auto sur : ", "Being prepared in Vinted Auto on: ") + pastillesComptes(l.en_cours_sur) + "</p>" : "") +
        (l.prix_achat ? '<p class="aide">' + L("Prix d'achat : ", "Purchase price: ") + euros(l.prix_achat) + "</p>" : "") +
        '<p class="aide">' + (l.lien ? '<a href="' + esc(l.lien) + '" target="_blank" rel="noopener noreferrer">' + L("Fiche Shein / Temu", "Shein / Temu page") + "</a>" : L("Lien Shein inconnu", "Shein link unknown")) +
        (l.produit_id ? ' · <a href="#articles?produit=' + l.produit_id + '">' + L("Voir dans Articles", "See in Items") + "</a>" : "") + "</p>" +
        '<div class="ligne" style="margin:10px 0">' + boutonCategorie(l, "bouton principal") + (l.categorie ? '<span class="aide">' + esc(l.categorie) + "</span>" : "") +
        '<a class="bouton" href="#ajouter" data-niche="' + esc(l.cle) + '">' + L("Ajouter celui que j'ai trouvé", "Add the one I found") + "</a></div>" +
        // En option seulement : le même article sur plusieurs comptes se fait concurrence à lui-même
        (l.libres.length ? '<details><summary class="aide">' + L("Option : copier ce même article sur d'autres comptes", "Option: copy this same item to other accounts") + '</summary>' + modele(l) + '<div class="comptes-choix" style="margin-top:10px">' + l.libres.map(function (c) {
          return '<label class="compte-case"><input type="checkbox" class="bs-cc" value="' + esc(c.id) + '"><span>' + esc(c.login) + "</span></label>";
        }).join("") + '</div><div class="ligne" style="margin-top:10px"><button class="principal" data-remettre="' + esc(l.cle) + '">' + L("Mettre sur ces comptes", "Post on these accounts") + '</button><span class="aide">' +
          L("Une nouvelle annonce par compte (texte et photos propres au compte), comme une nouvelle annonce normale.", "One new listing per account (its own text and photos), like a normal new listing.") + "</span></div></details>" :
          '<p class="aide">' + L("Il est déjà sur tous tes comptes actifs.", "It's already on all your active accounts.") + "</p>") +
        "</div>";
    }
    return h + "</div>";
  }
  ETAT.minuteur = setInterval(function () { if (!BEST.ouvert) charger(); }, 300000);      // page laissée ouverte (pas pendant un choix de comptes)
  charger();
}
