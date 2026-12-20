/* Vinted Auto : onglet « Ma journée » (liste de tâches de l'employée) et « Équipe » (ce qu'elle a fait, vu par Ethan).
   Ses 3 missions, dans l'ordre : ① vérifier les annonces, ② remettre les best-sellers sur d'autres comptes, ③ sourcing. */
"use strict";

function pageJournee() {
  var admin = ETAT.role === "admin";
  var ouvert = {};      // formulaire ouvert par annonce : "photos" ou "signaler"
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + (admin ? "👥 " + L("Équipe", "Team") : "☀️ " + L("Ma journée", "My day")) +
    '</h1><p class="sous-titre">' + (admin
      ? L("La liste de tâches de ton employée, et ce qu'elle a fait aujourd'hui.", "Your employee's task list, and what she did today.")
      : L("Tes 3 missions du jour, dans l'ordre. Commence par la 1re, puis passe à la suivante.", "Your 3 missions for today, in order. Start with the 1st, then move on.")) +
    '</p></div><button id="jrMaj">🔄 ' + L("Actualiser", "Refresh") + '</button></div><div id="jr"><p class="vide">…</p></div>';
  $("#jrMaj").onclick = charger;
  var minuteur = null;

  function charger() {
    clearTimeout(minuteur);
    api("GET", "/api/journee").then(function (r) { if ($("#jr")) rendre(r); })
      .catch(function (e) { if ($("#jr")) $("#jr").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }

  function kpi(ic, v, l, coul) { return '<div class="kpi" style="--k:' + coul + '"><div class="ic">' + ic + '</div><div class="v">' + v + '</div><div class="l">' + l + "</div></div>"; }

  function rendre(r) {
    var f = r.fait, rem = r.remises;
    var h = "";
    // Les 3 missions en un coup d'œil
    var fini1 = !r.verification_active || r.nb_a_verifier === 0;
    var fini2 = rem.pret && rem.total === 0;
    var fini3 = r.objectif_sourcing > 0 && f.ajoutes >= r.objectif_sourcing;
    function etapeJr(n, fini, titre, detail, ancre) {
      return '<a class="jr-etape' + (fini ? " fini" : "") + '" href="#" data-ancre="' + ancre + '"><span class="jr-num">' + (fini ? "✓" : n) + '</span><span><b>' + titre + "</b><br><span class=\"aide\">" + detail + "</span></span></a>";
    }
    h += '<div class="jr-etapes">' +
      etapeJr(1, fini1, L("Vérifier les annonces", "Check the listings"),
        r.verification_active ? (r.nb_a_verifier ? r.nb_a_verifier + L(" à vérifier", " to check") : L("tout est vérifié", "all checked")) + " · " + f.verifiees + L(" validée(s) aujourd'hui", " approved today") : L("vérification coupée", "checking turned off"), "jrVerif") +
      etapeJr(2, fini2, L("Remettre les best-sellers", "Re-post the best-sellers"),
        rem.sans_cle ? L("clé Scalency manquante", "Scalency key missing") : rem.pret ? (rem.total ? rem.total + L(" article(s) à remettre", " item(s) to re-post") : L("tout est partout", "everything is everywhere")) + " · " + f.remises + L(" remis aujourd'hui", " re-posted today") : L("lecture des ventes…", "reading sales…"), "jrRemises") +
      etapeJr(3, fini3, L("Trouver des articles", "Find items"),
        f.ajoutes + " / " + r.objectif_sourcing + L(" ajoutés aujourd'hui", " added today"), "jrSourcing") +
      "</div>";

    if (r.preparation) h += voyantPreparation(r.preparation);
    if (admin) h += blocAdmin(r);

    // ① Vérification
    h += '<div class="carte" id="jrVerif"><h2>① ' + L("Vérifier les annonces", "Check the listings") + "</h2>";
    if (!r.verification_active) {
      h += '<p class="aide">' + L("La vérification est coupée : les annonces partent sans être vérifiées. ", "Checking is off: listings go out without being checked. ") +
        (admin ? L("Tu peux la remettre dans ", "You can turn it back on in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>." : "") + "</p>";
    } else {
      h += '<div class="alerte jr-regles"><b>' + L("Pour chaque annonce, compare les photos du site et les photos créées :", "For each listing, compare the site's photos with the created photos:") + "</b><ul>" +
        "<li>" + L("<b>Même article</b> : même forme, mêmes détails, même couleur et même motif.", "<b>Same item</b>: same shape, same details, same colour and pattern.") + "</li>" +
        "<li>" + L("<b>Bonne taille</b> : l'article a une taille réaliste (regarde les mesures), ni trop grand ni trop petit.", "<b>Right size</b>: the item has a realistic size (check the measurements), not too big or too small.") + "</li>" +
        "<li>" + L("<b>Rien de trompeur</b> : le titre, la description, la taille et la matière disent vrai.", "<b>Nothing misleading</b>: the title, description, size and material are true.") + "</li>" +
        "<li>" + L("<b>Photo réussie</b> : nette, naturelle, sans main ou visage bizarre, sans texte ajouté.", "<b>Good photo</b>: sharp, natural, no odd hands or face, no added text.") + "</li></ul>" +
        L("Tout est bon → ✅. Photo à corriger → 🔁 (elle est refaite avec ta correction). Texte faux → ⚑ (Ethan corrige).", "All good → ✅. Photo to fix → 🔁 (it is remade with your correction). Wrong text → ⚑ (Ethan fixes it).") + "</div>";
      if (!r.a_verifier.length) {
        h += '<p class="vide">🎉 ' + L("Rien à vérifier pour le moment.", "Nothing to check right now.") +
          (r.photos_en_preparation ? " " + r.photos_en_preparation + L(" annonce(s) attendent encore leurs photos : elles arriveront ici.", " listing(s) still waiting for photos: they will come here.") : "") + "</p>";
      } else {
        h += r.a_verifier.map(function (a) { return carteVerif(a, r, false); }).join("");
        if (r.nb_a_verifier > r.a_verifier.length) h += '<p class="aide">' + L("… et ", "… and ") + (r.nb_a_verifier - r.a_verifier.length) + L(" autres après celles-ci.", " more after these.") + "</p>";
      }
    }
    h += "</div>";

    // Signalées (Ethan les traite ; l'employée voit juste qu'elles attendent)
    if (r.signalees.length) {
      h += '<div class="carte" id="jrSignal"><h2>⚑ ' + (admin ? L("Ce que ton employée t'a signalé", "What your employee flagged") : L("Signalées à Ethan", "Flagged to Ethan")) + " (" + r.signalees.length + ")</h2>" +
        (admin ? '<p class="aide">' + L("Corrige l'annonce (bouton « Ouvrir »), puis clique ✅ pour la laisser partir. Ou refais les photos.", "Fix the listing (“Open” button), then click ✅ to let it go. Or redo the photos.") + "</p>" +
          r.signalees.map(function (a) { return carteVerif(a, r, true); }).join("")
          : '<div class="liste">' + r.signalees.map(function (a) {
            return '<div class="aide">⚑ <b>' + esc(a.titre) + "</b> · " + esc(a.compte) + " — " + esc(a.verif_note) + "</div>";
          }).join("") + "</div>") + "</div>";
    }

    // ② Best-sellers à remettre
    h += '<div class="carte" id="jrRemises"><h2>② ' + L("Remettre les best-sellers sur d'autres comptes", "Re-post best-sellers on other accounts") + '</h2><p class="aide">' +
      L("Ces articles se sont vendus ces 30 derniers jours et ne sont pas encore sur tous les comptes. Les comptes libres sont cochés : décoche ceux que tu ne veux pas, puis clique. Les nouvelles annonces arriveront dans ① pour être vérifiées.", "These items sold in the last 30 days and aren't on every account yet. Free accounts are ticked: untick the ones you don't want, then click. The new listings will come to ① to be checked.") + "</p>";
    if (rem.sans_cle) h += '<p class="aide">' + L("La clé Scalency n'est pas encore remplie.", "The Scalency key isn't filled in yet.") + "</p>";
    else if (!rem.pret) { h += rem.erreur ? '<p class="erreur">' + esc(rem.erreur) + "</p>" : '<p class="aide">⏳ ' + L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…") + "</p>"; minuteur = setTimeout(function () { if ($("#jr")) charger(); }, 6000); }
    else if (!rem.lignes.length) h += '<p class="vide">🎉 ' + L("Tous les best-sellers sont déjà sur tous les comptes.", "All best-sellers are already on every account.") + "</p>";
    else {
      h += '<div class="liste">' + rem.lignes.map(ligneRemise).join("") + "</div>";
      if (rem.total > rem.lignes.length) h += '<p class="aide">' + L("… et ", "… and ") + (rem.total - rem.lignes.length) + L(" autres dans ", " more in ") + '<a href="#bestsellers">' + L("Best-sellers", "Best-sellers") + "</a>.</p>";
    }
    h += "</div>";

    // ③ Sourcing
    var pc = r.objectif_sourcing ? Math.min(100, Math.round(100 * f.ajoutes / r.objectif_sourcing)) : 100;
    h += '<div class="carte" id="jrSourcing"><h2>③ ' + L("Trouver des articles", "Find items") + '</h2>' +
      '<div class="jr-barre"><span style="width:' + pc + '%"></span></div>' +
      '<p><b>' + f.ajoutes + " / " + r.objectif_sourcing + "</b> " + L("articles ajoutés aujourd'hui", "items added today") + (fini3 ? " 🎉" : "") + "</p>" +
      '<p class="aide">' + L("Cherche sur Shein des articles qui ont l'air de bien se vendre (toutes catégories), puis ajoute-les avec le bouton de l'extension ou dans « Nouvelle annonce ». Idées : regarde ce qui marche dans ", "Look on Shein for items that seem to sell well (any category), then add them with the extension button or in “New listing”. Ideas: see what works in ") +
      '<a href="#bestsellers">' + L("Best-sellers", "Best-sellers") + "</a>.</p>" +
      '<div class="ligne"><a class="bouton principal" href="#ajouter">➕ ' + L("Ajouter des articles", "Add items") + "</a>" +
      (admin ? '<span class="aide" style="margin-left:auto">' + L("Objectif par jour :", "Daily goal:") + '</span><input id="jrObj" type="number" min="0" max="500" value="' + r.objectif_sourcing + '" style="width:90px"><button id="jrObjOk">💾</button>' : "") +
      "</div></div>";

    $("#jr").innerHTML = h;
    brancher(r);
  }

  function blocAdmin(r) {
    var f = r.fait;
    var h = '<div class="carte"><h2>📋 ' + L("Ce que ton employée a fait aujourd'hui", "What your employee did today") + '</h2><div class="grille4" style="margin-bottom:14px">' +
      kpi("✅", f.verifiees, L("annonces validées", "listings approved"), "var(--vert)") +
      kpi("🔁", f.refaites, L("photos à refaire", "photos to redo"), "var(--orange)") +
      kpi("⚑", f.signalees, L("signalées", "flagged"), "var(--rouge)") +
      kpi("➕", f.ajoutes + (f.remises ? " · " + f.remises : ""), L("articles ajoutés", "items added") + (f.remises ? L(" · best-sellers remis", " · best-sellers re-posted") : ""), "var(--accent)") + "</div>";
    if (!r.journal.length) h += '<p class="vide">' + L("Rien pour l'instant aujourd'hui.", "Nothing yet today.") + "</p>";
    else h += '<div class="journal">' + r.journal.map(function (j) {
      var ev = EVENEMENTS[j.quoi] || ["•", j.quoi, j.quoi, "var(--doux)"];
      var lien = j.annonce_id ? '<a href="#article/' + j.annonce_id + '">' + esc(j.titre || ("#" + j.annonce_id)) + "</a>" + (j.compte ? ' <span class="aide">· ' + esc(j.compte) + "</span>" : "") : "";
      return '<div class="jr-j"><span class="aide">' + heure(j.quand) + "</span> " + ev[0] + " <b>" + esc(L(ev[1], ev[2])) + "</b> " + lien + (j.detail ? ' <span class="aide">— ' + esc(j.detail) + "</span>" : "") + "</div>";
    }).join("") + "</div>";
    return h + "</div>";
  }

  function photoGrande(src, legende) {
    return '<figure class="jr-photo"><img src="' + esc(src) + '" data-zoom="' + esc(src) + '" loading="lazy" referrerpolicy="no-referrer"><figcaption>' + esc(legende) + "</figcaption></figure>";
  }

  function carteVerif(a, r, signalee) {
    var shein = (a.images_article || []).slice(0, 4);
    var infos = [];
    if (a.prix) infos.push("💶 <b>" + euros(a.prix) + "</b>" + (a.prix_achat ? ' <span class="aide">(' + L("achat ", "bought ") + euros(a.prix_achat) + ")</span>" : ""));
    if (a.taille) infos.push("📏 " + L("Taille : ", "Size: ") + "<b>" + esc(a.taille) + "</b>");
    if (a.variante) infos.push("🎯 " + esc(a.variante) + (a.variante_auto ? ' <span class="aide" style="color:var(--orange)">' + L("(choisie toute seule : vérifie que c'est bien celle des photos)", "(chosen automatically: check it matches the photos)") + "</span>" : ""));
    if (a.catalogue) infos.push("🗂️ " + esc(a.catalogue));
    var h = '<div class="bloc jr-verif" id="v' + a.id + '">' +
      '<div class="ligne" style="margin-bottom:8px"><h2 class="etire" style="margin:0">' + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" + badgeType(a.type) + "</div>" +
      (signalee && a.verif_note ? '<div class="alerte rouge">⚑ ' + esc(a.verif_note) + "</div>" : "") +
      (a.photos_auto_en_cours ? '<p class="aide">⏳ ' + L("Nouvelles photos en cours…", "New photos in progress…") + "</p>" : "") +
      '<div class="jr-compare"><div><h3>🛍️ ' + L("Sur le site", "On the site") + ' <a class="aide" href="' + esc(a.lien) + '" target="_blank" rel="noopener noreferrer">' + L("ouvrir ↗", "open ↗") + '</a></h3><div class="jr-shein">' +
      (shein.length ? shein.map(function (u) { return '<img src="' + esc(u) + '" data-zoom="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">'; }).join("") : '<p class="aide">' + L("Pas de photo du site.", "No site photo.") + "</p>") +
      '</div></div><div><h3>📸 ' + L("Photos créées", "Created photos") + '</h3><div class="jr-crees">' +
      (a.photo_face ? photoGrande(img(a.photo_face), L("1re photo", "1st photo")) : "") + (a.photo_zoom ? photoGrande(img(a.photo_zoom), L("2e photo (zoom)", "2nd photo (zoom)")) : "") + (a.photo_dos ? photoGrande(img(a.photo_dos), L("3e photo", "3rd photo")) : "") +
      "</div></div></div>" +
      '<p class="m">' + infos.join(" · ") + "</p>" +
      (a.mesures ? '<p class="aide">📐 ' + L("Mesures du site : ", "Site measurements: ") + esc(a.mesures) + "</p>" : "") +
      '<details><summary class="aide">' + L("Voir la description ", "See the description ") + tagVinted() + '</summary><p style="white-space:pre-wrap">' + esc(a.description || "") + "</p></details>" +
      '<div class="ligne" style="margin-top:10px">' +
      '<button class="principal" data-ok="' + a.id + '">✅ ' + L("C'est bon", "Looks good") + "</button>" +
      '<button data-form="' + a.id + '" data-type="photos">🔁 ' + L("Refaire les photos", "Redo the photos") + "</button>" +
      (signalee ? "" : '<button class="fantome" data-form="' + a.id + '" data-type="signaler">⚑ ' + L("Signaler à Ethan", "Flag to Ethan") + "</button>") +
      (admin || signalee ? '<a class="aide" href="#article/' + a.id + '" style="margin-left:auto">' + L("Ouvrir l'annonce ↗", "Open the listing ↗") + "</a>" : "") +
      "</div>" + formulaire(a, r) + "</div>";
    return h;
  }

  function formulaire(a, r) {
    var t = ouvert[a.id];
    if (!t) return "";
    var raisons = t === "photos" ? r.raisons_photos : r.raisons_signal;
    return '<div class="jr-form"><label>' + (t === "photos" ? L("Qu'est-ce qui ne va pas sur la photo ?", "What's wrong with the photo?") : L("Qu'est-ce qui ne va pas ?", "What's wrong?")) + "</label>" +
      '<select id="raison' + a.id + '">' + raisons.map(function (x) { return '<option value="' + esc(x[0]) + '">' + esc(L(x[1], x[2])) + "</option>"; }).join("") + "</select>" +
      "<label>" + L("Précision (facultatif)", "Details (optional)") + '</label><input id="note' + a.id + '" maxlength="300" placeholder="' + esc(L("ex : le sac est 2 fois trop grand", "e.g. the bag is twice too big")) + '">' +
      '<div class="ligne" style="margin-top:8px"><button class="principal" data-envoyer="' + a.id + '" data-type="' + t + '">' + (t === "photos" ? "🔁 " + L("Refaire avec cette correction", "Redo with this correction") : "⚑ " + L("Envoyer à Ethan", "Send to Ethan")) + '</button><button class="fantome" data-fermer="' + a.id + '">' + L("Annuler", "Cancel") + "</button></div></div>";
  }

  function ligneRemise(l) {
    return '<div class="produit" style="grid-template-columns:60px 1fr">' +
      (l.photo ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div style="min-width:0"><div class="t">' + esc(l.titre) + '</div><div class="m">' + l.ventes + " " + L("vente(s)", "sale(s)") + " · " + euros(l.ca) +
      (l.marge != null ? ' · <span class="ok">' + L("marge ≈ ", "margin ≈ ") + euros(l.marge) + "</span>" : "") + "</div>" +
      '<div class="m">' + L("Vendu sur : ", "Sold on: ") + l.vendu_sur.map(function (c) { return '<span class="badge sans">' + esc(c.login) + "</span>"; }).join(" ") +
      (l.en_cours_sur.length ? " · ⏳ " + L("en préparation sur ", "being prepared on ") + l.en_cours_sur.map(esc).join(", ") : "") + "</div>" +
      '<div class="comptes-choix" style="margin-top:8px">' + l.libres.map(function (c) {
        return '<label class="compte-case coche"><input type="checkbox" class="jr-cc" checked value="' + esc(c.id) + '"><span>' + esc(c.login) + "</span></label>";
      }).join("") + '</div><div class="ligne" style="margin-top:8px"><button class="principal" data-remettre="' + esc(l.cle) + '">🚀 ' + L("Mettre sur ces comptes", "Post on these accounts") + "</button></div></div></div>";
  }

  function brancher(r) {
    $$("[data-ancre]").forEach(function (a) { a.onclick = function (e) { e.preventDefault(); var el = $("#" + a.dataset.ancre); if (el) el.scrollIntoView({ behavior: "smooth" }); }; });
    $$("[data-zoom]").forEach(function (im) { im.onclick = function () { zoom(im.dataset.zoom); }; });
    $$("[data-ok]").forEach(function (b) {
      b.onclick = function () { decider(b, b.dataset.ok, { decision: "ok" }); };
    });
    $$("[data-form]").forEach(function (b) {
      b.onclick = function () { ouvert[b.dataset.form] = ouvert[b.dataset.form] === b.dataset.type ? "" : b.dataset.type; rendre(r); var n = $("#note" + b.dataset.form); if (n) n.focus(); };
    });
    $$("[data-fermer]").forEach(function (b) { b.onclick = function () { ouvert[b.dataset.fermer] = ""; rendre(r); }; });
    $$("[data-envoyer]").forEach(function (b) {
      b.onclick = function () {
        var id = b.dataset.envoyer;
        decider(b, id, { decision: b.dataset.type, raison: $("#raison" + id).value, note: $("#note" + id).value });
      };
    });
    $$(".jr-cc").forEach(function (c) { c.onchange = function () { c.closest(".compte-case").classList.toggle("coche", c.checked); }; });
    $$("[data-remettre]").forEach(function (b) {
      b.onclick = function () {
        var boite = b.closest(".produit");
        var comptes = $$(".jr-cc", boite).filter(function (c) { return c.checked; }).map(function (c) { return c.value; });
        if (!comptes.length) return toast(L("Coche au moins un compte.", "Tick at least one account."));
        b.disabled = true;
        api("POST", "/api/bestsellers/remettre", { cle: b.dataset.remettre, comptes: comptes }).then(function (x) {
          if (x.produits && x.produits.length) envoyerAExtension(x.produits);
          toast("✔ " + x.message, 6000);
          charger();
        }).catch(function (er) { toast(er.message, 7000); b.disabled = false; });
      };
    });
    if ($("#jrObjOk")) $("#jrObjOk").onclick = function () {
      api("POST", "/api/journee/objectif", { objectif: $("#jrObj").value }).then(function () { toast(L("Objectif enregistré ✔", "Goal saved ✔")); charger(); }).catch(function (e) { toast(e.message); });
    };
  }

  function decider(bouton, id, corps) {
    bouton.disabled = true;
    api("POST", "/api/verif/" + id, corps).then(function (x) {
      delete ouvert[id];
      toast(x.message, 5000);
      rafraichirEtat();
      charger();
    }).catch(function (e) { toast(e.message, 7000); bouton.disabled = false; });
  }

  function zoom(src) {
    var fond = document.createElement("div");
    fond.className = "jr-zoom";
    fond.innerHTML = '<img src="' + esc(src) + '" referrerpolicy="no-referrer">';
    fond.onclick = function () { fond.remove(); };
    document.body.appendChild(fond);
  }

  charger();
}
