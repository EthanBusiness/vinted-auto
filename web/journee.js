/* Vinted Auto : onglet « Ma journée » (objectifs du jour de l'employée) et « Équipe » (Ethan fixe les objectifs et suit).
   Ses missions, dans l'ordre : trouver de nouveaux articles, puis des articles de la catégorie des best-sellers
   (deux objectifs par compte), vérifier les annonces. Copier le même best-seller sur un autre compte reste possible, en option, dans Best-sellers. */
"use strict";

// Mots de fin de journée de l'employée, montrés à Ethan (tableau de bord et Équipe) jusqu'à ce qu'il clique « Vu »
function afficherMots(el, mots) {
  el.innerHTML = mots.map(function (m, i) {
    return '<div class="carte jr-mot"><div class="etire"><h2>' + L("Mot de ton employée", "Note from your employee") + ' <span class="aide">· ' +
      new Date(m.quand * 1000).toLocaleDateString(loc(), { weekday: "long", day: "numeric", month: "long" }) + ", " + heure(m.quand) + '</span></h2><p class="jr-note">' + esc(m.texte) + '</p></div><button class="petit" data-vu="' + i + '">' + L("Vu", "Seen") + "</button></div>";
  }).join("");
  $$("[data-vu]", el).forEach(function (b) {
    b.onclick = function () {
      var m = mots[+b.dataset.vu];
      api("POST", "/api/journee/mot-vu", { jour: m.jour, quand: m.quand }).then(function () { return api("GET", "/api/journee/mots"); })
        .then(function (r) { afficherMots(el, r.mots); }).catch(function (e) { toast(e.message, 6000); });
    };
  });
}

function pageJournee() {
  var admin = ETAT.role === "admin";
  var ouvert = {};      // formulaire ouvert par annonce signalée : "photos" ou "signaler"
  var minuteur = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + (admin ? L("Équipe", "Team") : L("Ma journée", "My day")) +
    '</h1><p class="sous-titre">' + (admin
      ? L("Fixe les objectifs de ton employée et suis sa journée.", "Set your employee's goals and follow her day.")
      : L("Remplis tes objectifs : quand tout est vert, ta journée est terminée.", "Fill in your goals: when everything is green, your day is done.")) +
    '</p></div><button id="jrMaj">' + L("Actualiser", "Refresh") + '</button></div>' +
    // Les formulaires sont à part : ils ne sont pas redessinés (donc pas effacés) quand la suite de la page se met à jour
    (admin ? '<div id="jrMots"></div><div id="jrObjectifs"></div>' : "") + '<div id="jr"><p class="vide">…</p></div>' + (admin ? "" : '<div id="jrMot"></div>');
  $("#jrMaj").onclick = charger;

  function charger() {
    clearTimeout(minuteur);
    api("GET", "/api/journee").then(function (r) {
      if (!$("#jr")) return;
      if (admin && !$("#jrObjectifs").innerHTML) formulaireObjectifs(r);
      if (!admin && !$("#jrMot").innerHTML) formulaireMot(r);
      if (admin) afficherMots($("#jrMots"), r.mots);
      rendre(r);
    }).catch(function (e) { if ($("#jr")) $("#jr").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }

  // Les missions du jour, avec ce qui est fait : [clé, titre, fait, objectif]
  function missions(r) {
    var o = r.objectifs, f = r.fait;
    return [
      ["nouveaux", L("Trouver de nouveaux articles", "Find new items"), f.nouveaux, o.nouveaux],
      ["proches", L("Trouver des articles proches des best-sellers", "Find items similar to the best-sellers"), f.proches, o.proches],
      ["verif", L("Vérifier les annonces", "Check the listings"), f.controles, r.verification_active ? o.verif : 0]
    ].filter(function (m) { return m[3] > 0; });
  }
  function avancement(n, m) {
    var fini = m[2] >= m[3];
    return '<div class="jr-tete' + (fini ? " fini" : "") + '"><span class="jr-num">' + (fini ? "✓" : n) + '</span><div class="etire"><b>' + m[1] + '</b><div class="jr-barre"><span style="width:' +
      Math.min(100, Math.round(100 * m[2] / m[3])) + '%"></span></div></div><span class="jr-compte"><b>' + m[2] + "</b> / " + m[3] + "</span></div>";
  }

  function rendre(r) {
    $("#jr").innerHTML = admin ? vueEthan(r) : vueEmployee(r);
    brancher(r);
  }

  // ------------------------------------------------ ce que voit l'employée
  function vueEmployee(r) {
    var o = r.objectifs, h = "", liste = missions(r);
    if (r.terminee) h += '<div class="alerte vert jr-finie"><b>' + L("Journée terminée, bravo !", "Day done, well done!") + "</b> " + L("Tous tes objectifs sont remplis.", "All your goals are filled.") + "</div>";
    if (o.note) h += '<div class="carte"><h2>' + L("Note d'Ethan", "Note from Ethan") + '</h2><p class="jr-note">' + esc(o.note) + "</p></div>";
    if (o.tache) h += '<label class="carte jr-tache' + (o.tache_faite_le ? " fini" : "") + '"><input type="checkbox" id="jrTache"' + (o.tache_faite_le ? " checked" : "") + '><span><b>' +
      L("Tâche spéciale", "Special task") + '</b><span class="jr-note">' + esc(o.tache) + "</span></span></label>";
    var p = r.preparation;
    if (p && ((!p.lecteur_actif && p.a_lire) || p.bloques_shein || p.variante)) h += voyantPreparation(p);
    liste.forEach(function (m, i) {
      h += '<div class="carte">' + avancement(i + 1, m) + '<div class="jr-corps">' + { nouveaux: corpsNouveaux, proches: corpsNiche, verif: corpsVerif }[m[0]](r) + "</div></div>";
    });
    if (!liste.length && !o.tache) h += '<p class="vide">' + L("Pas d'objectif fixé pour aujourd'hui.", "No goal set for today.") + "</p>";
    if (r.nb_signalees) h += '<p class="aide">' + r.nb_signalees + L(" annonce(s) signalée(s) attendent Ethan.", " flagged listing(s) waiting for Ethan.") + "</p>";
    return h;
  }
  function formulaireMot(r) {
    $("#jrMot").innerHTML = '<div class="carte"><h2>' + L("Un mot pour Ethan", "A note for Ethan") + '</h2><textarea id="mot" maxlength="2000" style="min-height:64px" placeholder="' +
      esc(L("Facultatif : une question, un souci, une idée…", "Optional: a question, a problem, an idea…")) + '">' + esc(r.mot) + '</textarea><div class="ligne" style="margin-top:10px"><button id="motOk">' + L("Envoyer", "Send") + "</button></div></div>";
    $("#motOk").onclick = function () {
      api("POST", "/api/journee/mot", { texte: $("#mot").value }).then(function () {
        toast($("#mot").value.trim() ? L("Envoyé : Ethan le verra sur son tableau de bord.", "Sent: Ethan will see it on his dashboard.") : L("Mot effacé.", "Note cleared."));
      }).catch(function (e) { toast(e.message, 6000); });
    };
  }
  // Avancement compte par compte : « compte 2/3 »
  function parCompte(o, genre) {
    return '<div class="jr-comptes">' + o.comptes.filter(function (c) { return c[genre]; }).map(function (c) {
      var fait = c["fait_" + genre];
      return '<span class="badge sans' + (fait >= c[genre] ? " b-ok" : "") + '">' + esc(c.login) + " " + fait + "/" + c[genre] + "</span>";
    }).join("") + "</div>";
  }
  function corpsNouveaux(r) {
    return parCompte(r.objectifs, "nouveaux") + '<a class="bouton principal" href="#ajouter" data-niche="">' + L("Ajouter des articles", "Add items") + "</a>";
  }
  function corpsVerif(r) {
    if (r.nb_a_verifier) return '<a class="bouton principal" href="#verification">' + L("Commencer la vérification", "Start checking") + '</a> <span class="aide">' + r.nb_a_verifier + L(" annonce(s) en attente", " listing(s) waiting") + "</span>";
    return '<p class="aide">' + L("Rien à vérifier pour le moment.", "Nothing to check right now.") + (r.photos_en_preparation ? " " + r.photos_en_preparation + L(" annonce(s) attendent leurs photos.", " listing(s) waiting for photos.") : "") + "</p>";
  }
  function corpsNiche(r) { return parCompte(r.objectifs, "proches") + idees(r); }
  function idees(r) {
    var n = r.niches;
    if (n.sans_cle) return '<p class="aide">' + L("La clé Scalency n'est pas encore remplie.", "The Scalency key isn't filled in yet.") + "</p>";
    if (!n.pret) {
      minuteur = setTimeout(function () { if ($("#jr")) charger(); }, 6000);
      return n.erreur ? '<p class="erreur">' + esc(n.erreur) + "</p>" : '<p class="aide">' + L("Lecture des ventes dans Scalency…", "Reading sales from Scalency…") + "</p>";
    }
    if (!n.lignes.length) return '<p class="aide">' + L("Aucune vente ces 30 derniers jours.", "No sales in the last 30 days.") + "</p>";
    return '<p class="aide">' + L("Ouvre la catégorie de l'article vendu, choisis un autre article, puis ajoute-le.", "Open the sold item's category, pick another item, then add it.") + '</p><div class="jr-idees">' + n.lignes.map(function (l) {
      return '<div class="jr-idee">' + (l.photo ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
        '<div class="etire"><b>' + esc(l.titre) + '</b><div class="aide">' + l.ventes + L(" vente(s)", " sale(s)") + (l.categorie ? " · " + esc(l.categorie) : "") +
        (l.comptes.length ? " · " + L("pour ", "for ") + l.comptes.map(function (c) { return esc(c.login); }).join(", ") : "") +
        (l.trouves ? ' · <span class="ok">' + l.trouves + L(" trouvé(s) aujourd'hui", " found today") + "</span>" : "") + "</div></div>" +
        boutonCategorie(l, "bouton petit") + '<a class="bouton petit" href="#ajouter" data-niche="' + esc(l.cle) + '">' + L("Ajouter", "Add") + "</a></div>";
    }).join("") + "</div>";
  }

  // ------------------------------------------------ ce que voit Ethan
  function formulaireObjectifs(r) {
    var o = r.objectifs;
    function nombre(genre, c) {
      return '<td><input type="number" min="0" max="500" data-ob="' + genre + '" value="' + c["voulu_" + genre] + '" aria-label="' + esc(c.login) + '"></td>';
    }
    $("#jrObjectifs").innerHTML = '<div class="carte"><h2>' + L("Objectifs par jour", "Daily goals") + '</h2><div class="tableau ob-comptes"><table><thead><tr><th>' + L("Compte", "Account") + "</th><th>" +
      L("Nouveaux articles", "New items") + "</th><th>" + L("Proches des best-sellers", "Similar to best-sellers") + "</th><th>" + L("Total", "Total") + "</th></tr></thead><tbody>" +
      o.comptes.map(function (c) {
        return '<tr data-compte="' + esc(c.id) + '"><td><b>' + esc(c.login) + "</b>" + (c.max == null ? "" : ' <span class="badge sans b-chauffe">' + L("chauffage, max ", "warming up, max ") + c.max + "</span>") + "</td>" +
          nombre("nouveaux", c) + nombre("proches", c) + "<td></td></tr>";
      }).join("") + '</tbody><tfoot><tr><td><b>' + L("Total par jour", "Total per day") + "</b></td><td></td><td></td><td></td></tr></tfoot></table></div>" +
      '<label for="obVerif">' + L("Annonces à vérifier", "Listings to check") + '</label><input id="obVerif" class="ob-verif" type="number" min="0" max="500" value="' + (o.verif_auto ? "" : o.verif) + '"> <span class="aide">' +
      L("Vide = le total ci-dessus.", "Empty = the total above.") + "</span>" +
      '<label for="obNote">' + L("Note pour elle", "Note for her") + '</label><textarea id="obNote" maxlength="2000" style="min-height:64px" placeholder="' + esc(L("Reste affichée jusqu'à ce que tu l'effaces", "Stays until you clear it")) + '">' + esc(o.note) + "</textarea>" +
      '<label for="obTache">' + L("Tâche spéciale", "Special task") + '</label><input id="obTache" maxlength="500" value="' + esc(o.tache) + '" placeholder="' + esc(L("Elle la coche quand c'est fait", "She ticks it when done")) + '">' +
      '<div class="ligne" style="margin-top:14px"><button class="principal" id="obOk">' + L("Enregistrer", "Save") + '</button></div></div>';
    function valeur(tr, genre) { return Math.max(0, +$('[data-ob="' + genre + '"]', tr).value || 0); }
    // Même règle que vinted_auto/equipe.py (objectifs_comptes) : un compte en chauffage garde d'abord les articles proches
    function somme() {
      var t = [0, 0];
      $$("#jrObjectifs tbody tr").forEach(function (tr, i) {
        var max = o.comptes[i].max, n = valeur(tr, "nouveaux"), p = valeur(tr, "proches"), trop = max != null && n + p > max;
        if (trop) { p = Math.min(p, max); n = max - p; }
        t[0] += n; t[1] += p;
        tr.lastElementChild.innerHTML = "<b>" + (n + p) + "</b>" + (trop ? ' <span class="aide">' + L("limité par le chauffage", "limited by warm-up") + "</span>" : "");
      });
      var pied = $("#jrObjectifs tfoot tr").children;
      [t[0], t[1], t[0] + t[1]].forEach(function (v, i) { pied[i + 1].innerHTML = "<b>" + v + "</b>"; });
      $("#obVerif").placeholder = t[0] + t[1];
    }
    $$("#jrObjectifs [data-ob]").forEach(function (i) { i.oninput = somme; }); somme();
    $("#obOk").onclick = function () {
      var comptes = $$("#jrObjectifs tbody tr").map(function (tr) { return { id: tr.dataset.compte, nouveaux: valeur(tr, "nouveaux"), proches: valeur(tr, "proches") }; });
      api("POST", "/api/journee/objectifs", { comptes: comptes, verif: $("#obVerif").value, note: $("#obNote").value, tache: $("#obTache").value })
        .then(function () { toast(L("Objectifs enregistrés ✔", "Goals saved ✔")); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
  }
  function vueEthan(r) {
    var o = r.objectifs, liste = missions(r);
    var h = '<div class="carte"><h2>' + L("Sa journée", "Her day") + (r.terminee ? ' <span class="badge b-ok">' + L("Terminée", "Done") + "</span>" : "") + "</h2>" +
      liste.map(function (m, i) { return avancement(i + 1, m) + (m[0] !== "verif" ? '<div class="jr-corps">' + parCompte(o, m[0]) + "</div>" : ""); }).join("") +
      (o.tache ? '<p class="aide">' + L("Tâche spéciale : ", "Special task: ") + (o.tache_faite_le ? '<span class="ok">' + L("faite à ", "done at ") + heure(o.tache_faite_le) + "</span>" : L("pas encore faite", "not done yet")) + "</p>" : "") +
      (r.journal.length ? '<details style="margin-top:12px"><summary>' + L("Voir le détail", "See the details") + '</summary><div class="journal">' + r.journal.map(function (j) {
        var ev = EVENEMENTS[j.quoi] || ["•", j.quoi, j.quoi];
        var lien = j.annonce_id ? '<a href="#article/' + j.annonce_id + '">' + esc(j.titre || ("#" + j.annonce_id)) + "</a>" + (j.compte ? ' <span class="aide">· ' + esc(j.compte) + "</span>" : "") : "";
        return '<div class="jr-j"><span class="aide">' + heure(j.quand) + "</span> " + ev[0] + " <b>" + esc(L(ev[1], ev[2])) + "</b> " + lien + (j.detail ? ' <span class="aide">— ' + esc(j.detail) + "</span>" : "") + "</div>";
      }).join("") + "</div></details>" : '<p class="aide">' + L("Rien pour l'instant aujourd'hui.", "Nothing yet today.") + "</p>") + "</div>";
    if (r.signalees.length) h += '<div class="carte"><h2>' + L("Ce qu'elle t'a signalé", "What she flagged") + " (" + r.signalees.length + ')</h2><p class="aide">' +
      L("Corrige l'annonce (« Ouvrir »), puis « C'est bon » pour la laisser partir.", "Fix the listing (“Open”), then “Looks good” to let it go.") + "</p>" + r.signalees.map(function (a) { return carteVerif(a, r, true); }).join("") + "</div>";
    return h;
  }

  function photoGrande(src, legende) {
    return '<figure class="jr-photo"><img src="' + esc(src) + '" data-zoom="' + esc(src) + '" loading="lazy" referrerpolicy="no-referrer"><figcaption>' + esc(legende) + "</figcaption></figure>";
  }

  function carteVerif(a, r, signalee) {
    var shein = (a.images_article || []).slice(0, 4);
    var infos = [];
    if (a.prix) infos.push("<b>" + euros(a.prix) + "</b>" + (a.prix_achat ? ' <span class="aide">(' + L("achat ", "bought ") + euros(a.prix_achat) + ")</span>" : ""));
    if (a.taille) infos.push("" + L("Taille : ", "Size: ") + "<b>" + esc(a.taille) + "</b>");
    if (a.variante) infos.push("" + esc(a.variante) + (a.variante_auto ? ' <span class="aide" style="color:var(--orange)">' + L("(choisie toute seule : vérifie que c'est bien celle des photos)", "(chosen automatically: check it matches the photos)") + "</span>" : ""));
    if (a.catalogue) infos.push("" + esc(a.catalogue));
    var h = '<div class="bloc jr-verif" id="v' + a.id + '">' +
      '<div class="ligne" style="margin-bottom:8px"><h2 class="etire" style="margin:0">' + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" + badgeType(a.type) + "</div>" +
      (signalee && a.verif_note ? '<div class="alerte rouge">' + esc(a.verif_note) + "</div>" : "") +
      (a.photos_auto_en_cours ? '<p class="aide">' + L("Nouvelles photos en cours…", "New photos in progress…") + "</p>" : "") +
      '<div class="jr-compare"><div><h3>' + L("Sur le site", "On the site") + ' <a class="aide" href="' + esc(a.lien) + '" target="_blank" rel="noopener noreferrer">' + L("ouvrir ↗", "open ↗") + '</a></h3><div class="jr-shein">' +
      (shein.length ? shein.map(function (u) { return '<img src="' + esc(u) + '" data-zoom="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">'; }).join("") : '<p class="aide">' + L("Pas de photo du site.", "No site photo.") + "</p>") +
      '</div></div><div><h3>' + L("Photos créées", "Created photos") + '</h3><div class="jr-crees">' +
      (a.photo_face ? photoGrande(img(a.photo_face), L("1re photo", "1st photo")) : "") + (a.photo_zoom ? photoGrande(img(a.photo_zoom), L("2e photo (zoom)", "2nd photo (zoom)")) : "") + (a.photo_dos ? photoGrande(img(a.photo_dos), L("3e photo", "3rd photo")) : "") +
      "</div></div></div>" +
      '<p class="m">' + infos.join(" · ") + "</p>" +
      (a.mesures ? '<p class="aide">' + L("Mesures du site : ", "Site measurements: ") + esc(a.mesures) + "</p>" : "") +
      '<details><summary class="aide">' + L("Voir la description ", "See the description ") + tagVinted() + '</summary><p style="white-space:pre-wrap">' + esc(a.description || "") + "</p></details>" +
      '<div class="ligne" style="margin-top:10px">' +
      '<button class="principal" data-ok="' + a.id + '">' + L("C'est bon", "Looks good") + "</button>" +
      '<button data-form="' + a.id + '" data-type="photos">' + L("Refaire les photos", "Redo the photos") + "</button>" +
      (signalee ? "" : '<button class="fantome" data-form="' + a.id + '" data-type="signaler">' + L("Signaler à Ethan", "Flag to Ethan") + "</button>") +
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
      '<div class="ligne" style="margin-top:8px"><button class="principal" data-envoyer="' + a.id + '" data-type="' + t + '">' + (t === "photos" ? "" + L("Refaire avec cette correction", "Redo with this correction") : "" + L("Envoyer à Ethan", "Send to Ethan")) + '</button><button class="fantome" data-fermer="' + a.id + '">' + L("Annuler", "Cancel") + "</button></div></div>";
  }

  function brancher(r) {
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
    $$("[data-niche]").forEach(function (a) { a.addEventListener("click", function () { retenirNiche(a.dataset.niche); }); });
    if ($("#jrTache")) $("#jrTache").onchange = function () {
      api("POST", "/api/journee/tache", { faite: this.checked, texte: r.objectifs.tache }).then(charger).catch(function (e) { toast(e.message, 6000); charger(); });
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
