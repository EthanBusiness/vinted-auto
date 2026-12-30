// Onglet « Recherche produits » : Ethan dit ce qu'il veut, le logiciel cherche sur Shein et Temu, il choisit dans la sélection.
var TICKETS = [["low", "Low ticket", 0, 6], ["mid", "Mid ticket", 6, 15], ["high", "High ticket", 15, 60], ["tous", "", 0, 0]];
var RE = { choisis: {}, ouverte: 0 };

function pageRecherche(h) {
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Recherche produits", "Find products") + '</h1><p class="sous-titre">' +
    L("Dis ce que tu cherches aujourd'hui : le logiciel fouille Shein et Temu et te propose une sélection. Tu choisis, il prépare les annonces.", "Say what you're after today: the software searches Shein and Temu and suggests a selection. You choose, it prepares the listings.") + "</p></div></div>" +
    '<div id="reForm"></div><div id="reSuivi"></div><div id="reArticles"></div><div id="reLancer"></div><div id="reAnciennes"></div>';
  RE.choisis = {}; RE.ouverte = +h.id || 0; RE.signature = ""; RE.type = "";
  api("GET", "/api/recherche").then(function (r) {
    if (!$("#reForm")) return;
    if (!RE.ouverte && r.recherches.length) RE.ouverte = r.recherches[0].id;
    formulaire(r);
    anciennes(r.recherches);
    suivre();
  }).catch(function (e) { $("#reForm").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  ETAT.minuteur = setInterval(suivre, 4000);

  function formulaire(r) {
    var c = r.criteres, active = (r.recherches[0] || {}).etat, enCours = ["preparation", "recherche", "tri", "lecture", "pause"].indexOf(active) >= 0;
    var ticket = (TICKETS.filter(function (t) { return t[2] === c.prix_min && t[3] === c.prix_max; })[0] || [""])[0];
    function champ(id, titre, val, pas) { return "<div><label>" + titre + '</label><input type="number" min="0" step="' + (pas || 1) + '" id="re_' + id + '" value="' + esc(val) + '"></div>'; }
    function revente(min, max) {
      if (!min && !max) return L("tous les prix", "any price");
      return L("achat ", "buy ") + (min ? min + " à " : L("jusqu'à ", "up to ")) + max + " €";
    }
    $("#reForm").innerHTML = '<div class="carte"><h2>' + L("Ce que tu veux aujourd'hui", "What you want today") + "</h2>" +
      '<textarea id="re_demande" rows="2" placeholder="' + L("Exemples : déco pour l'hiver, accessoires pour chat, sacs pour femme… Vide = un peu de tout", "Examples: winter decor, cat accessories, women's bags… Empty = a bit of everything") + '"></textarea>' +
      '<div class="types re-tickets">' + TICKETS.map(function (t) {
        return '<button type="button" data-ticket="' + t[0] + '" class="' + (t[0] === ticket ? "actif" : "") + '">' + (t[1] || L("Peu importe", "Any")) + "<small>" + revente(t[2], t[3]) + "</small></button>";
      }).join("") + "</div>" +
      '<div class="grille4 re-champs">' + champ("prix_min", L("Prix d'achat minimum (€)", "Min purchase price (€)"), c.prix_min, 0.5) + champ("prix_max", L("Prix d'achat maximum (€), 0 = sans limite", "Max purchase price (€), 0 = no limit"), c.prix_max, 0.5) +
      champ("nombre", L("Nombre d'articles proposés", "Number of items suggested"), c.nombre) +
      "<div><label>" + L("Où chercher", "Where to search") + '</label><div class="ligne re-boutiques">' + ["shein", "temu"].map(function (b) {
        return '<label><input type="checkbox" data-boutique="' + b + '"' + (c.boutiques.indexOf(b) >= 0 ? " checked" : "") + "> " + { shein: "Shein", temu: "Temu" }[b] + "</label>";
      }).join("") + "</div></div></div>" +
      '<p class="aide" id="re_vente"></p>' +
      "<details><summary>" + L("Mes critères", "My criteria") + ' <span class="aide">' + L("note, ventes, avis", "rating, sales, reviews") + '</span></summary><div class="grille4 re-champs">' +
      champ("note_min", L("Note au-dessus de (sur 5)", "Rating above (out of 5)"), c.note_min, 0.1) + champ("ventes_min", L("Ventes au moins (Temu)", "Sales at least (Temu)"), c.ventes_min) +
      champ("avis_temu", L("Avis au moins (Temu)", "Reviews at least (Temu)"), c.avis_temu) + champ("avis_shein", L("Avis au moins (Shein)", "Reviews at least (Shein)"), c.avis_shein) +
      champ("photos_min", L("Bonnes photos de clients au moins", "Good customer photos at least"), c.photos_min) + "</div>" +
      '<p class="aide">' + L("Shein n'affiche pas ses ventes : le nombre d'avis sert de preuve.", "Shein doesn't show its sales: the number of reviews is used as proof.") + "</p></details>" +
      (extensionPresente() && pcAutre() ? '<label class="ligne" style="margin-top:10px"><input type="checkbox" id="re_ici"> ' + L("Chercher sur ce PC plutôt que sur le mini PC", "Search on this PC instead of the mini PC") + "</label>" : "") +
      '<div class="ligne" style="margin-top:14px"><button class="principal gros" id="re_go"' + (enCours ? " disabled" : "") + ">" + L("Lancer la recherche", "Start the search") + "</button>" +
      '<span class="aide" id="re_etat">' + (enCours ? L("Une recherche est déjà en cours.", "A search is already running.") : L("Shein et Temu s'ouvrent page par page, lentement exprès. Compte environ une minute par article regardé.", "Shein and Temu open page by page, slowly on purpose. Allow about a minute per item checked.")) + '</span></div><p id="re_res"></p></div>';
    function prixVente() {
      var f = function (x) { return euros(x * r.coef); }, a = +$("#re_prix_min").value, b = +$("#re_prix_max").value;
      $("#re_vente").textContent = !a && !b ? "" : L("Ce que tu toucherais après négociation, avec ta règle x" + r.coef + " : ", "What you'd get after haggling, with your x" + r.coef + " rule: ") + (a ? f(a) : "") + (a && b ? L(" à ", " to ") : !b ? L(" et plus", " and up") : L("jusqu'à ", "up to ")) + (b ? f(b) : "") + ".";
      $$("[data-ticket]").forEach(function (x) { var t = TICKETS.filter(function (y) { return y[0] === x.dataset.ticket; })[0]; x.classList.toggle("actif", t[2] === a && t[3] === b); });
    }
    prixVente();
    $("#re_prix_min").oninput = $("#re_prix_max").oninput = prixVente;
    $$("[data-ticket]").forEach(function (b) { b.onclick = function () {
      var t = TICKETS.filter(function (x) { return x[0] === b.dataset.ticket; })[0];
      $("#re_prix_min").value = t[2]; $("#re_prix_max").value = t[3]; prixVente();
    }; });
    $("#re_go").onclick = function () {
      var b = this, crit = { boutiques: $$("[data-boutique]").filter(function (x) { return x.checked; }).map(function (x) { return x.dataset.boutique; }) };
      ["prix_min", "prix_max", "nombre", "note_min", "ventes_min", "avis_temu", "avis_shein", "photos_min"].forEach(function (k) { crit[k] = $("#re_" + k).value; });
      b.disabled = true;
      api("POST", "/api/recherche", { demande: $("#re_demande").value, criteres: crit, ici: !!($("#re_ici") && $("#re_ici").checked) }).then(function (x) {
        if (location.hash === "#recherche/" + x.id) naviguer(); else location.hash = "#recherche/" + x.id;
      }).catch(function (e) { $("#re_res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; b.disabled = false; });
    };
  }

  function anciennes(l) {
    if (l.length < 2) return;
    $("#reAnciennes").innerHTML = '<div class="carte"><h2>' + L("Recherches précédentes", "Previous searches") + "</h2>" + l.map(function (r) {
      var n = r.nombres;
      return '<p><a href="#recherche/' + r.id + '">' + esc(r.demande || L("Un peu de tout", "A bit of everything")) + '</a> <span class="aide">' + new Date(r.cree * 1000).toLocaleDateString(loc(), { day: "numeric", month: "long" }) + " · " +
        ((n.gardee || 0) + (n.choisie || 0) + (n.refusee || 0)) + L(" proposés, ", " suggested, ") + (n.choisie || 0) + L(" choisis", " chosen") + "</span></p>";
    }).join("") + "</div>";
  }

  function suivre() {
    if (!RE.ouverte || !$("#reSuivi")) return;
    api("GET", "/api/recherche/" + RE.ouverte).then(function (r) {
      if (!$("#reSuivi") || r.id !== RE.ouverte) return;
      var sig = JSON.stringify(r);
      if (sig === RE.signature) return;
      var avant = RE.r;
      RE.signature = sig; RE.r = r;
      suivi(r);
      if (avant && avant.id === r.id && avant.etat !== r.etat && ["finie", "arretee", "erreur"].indexOf(r.etat) >= 0 && $("#re_go")) { $("#re_go").disabled = false; $("#re_etat").textContent = ""; }
      articles(r);
    }).catch(function () { /* on réessaiera */ });
  }

  function suivi(r) {
    var n = r.nombres, lues = r.pages.filter(function (p) { return p.etat; }).length, ouvertes = (n.gardee || 0) + (n.choisie || 0) + (n.refusee || 0) + r.ecartes.filter(function (x) { return !/demande/.test(x.raison); }).length + (n.tri || 0);
    var actif = ["preparation", "recherche", "tri", "lecture"].indexOf(r.etat) >= 0, texte = {
      preparation: L("Je choisis les mots à chercher…", "Choosing the search words…"),
      recherche: L("Je lis les pages de résultats : ", "Reading the results pages: ") + lues + " / " + r.pages.length,
      tri: L("Je retire ce qui ne correspond pas à ta demande…", "Removing what doesn't match your request…"),
      lecture: L("J'ouvre chaque article et ses avis : ", "Opening each item and its reviews: ") + ouvertes + L(" regardés, ", " checked, ") + (n.a_lire || 0) + L(" au plus à ouvrir. La sélection se remplit au fur et à mesure, tu peux fermer cette page.", " at most to open. The selection fills up as it goes, you can close this page."),
      pause: L("Recherche en pause.", "Search paused."), finie: L("Recherche terminée.", "Search finished."), arretee: L("Recherche arrêtée.", "Search stopped."), erreur: L("La recherche n'a pas marché.", "The search didn't work.")
    }[r.etat];
    $("#reSuivi").innerHTML = '<div class="carte"><div class="ligne"><div class="etire"><h2 style="margin:0">' + esc(r.demande || L("Un peu de tout", "A bit of everything")) + '</h2><p class="aide" style="margin:4px 0 0">' + texte + "</p></div>" +
      (r.etat === "pause" ? '<button class="principal" data-re="reprendre">' + L("Reprendre", "Resume") + "</button>" : "") + (actif || r.etat === "pause" ? '<button data-re="arreter">' + L("Arrêter", "Stop") + "</button>" : "") + "</div>" +
      (r.message ? '<div class="alerte ' + (r.etat === "erreur" ? "rouge" : "orange") + '" style="margin:10px 0 0">' + esc(r.message) + "</div>" : "") +
      (r.pages.length ? '<details><summary class="aide">' + L("Mots cherchés", "Words searched") + '</summary><ul class="aide">' + r.pages.map(function (p) {
        return "<li>" + { shein: "Shein", temu: "Temu" }[p.boutique] + " : « " + esc(p.mots) + " »" + (p.etat === "lue" ? ", " + p.bons + L(" retenus sur ", " kept out of ") + p.vus : p.etat === "erreur" ? ", " + esc(p.erreur) : "") + "</li>";
      }).join("") + "</ul></details>" : "") + "</div>";
    $$("[data-re]").forEach(function (b) { b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/recherche/" + r.id + "/" + b.dataset.re).then(function () { suivre(); window.postMessage({ source: "vinted-auto-site", type: "avis" }, location.origin); }).catch(function (e) { toast(e.message); b.disabled = false; });
    }; });
  }

  function carte(t) {
    var pris = RE.choisis[t.id] !== undefined, faits = [], v = pris ? RE.choisis[t.id] : t.variante;
    // Shein s'arrête à « 1000+ » (1001 dans ses données)
    var plein = t.boutique === "shein" && t.nb_avis >= 1000;
    faits.push("★ " + String(t.note).replace(".", ","), (plein ? 1000 : t.nb_avis).toLocaleString(loc()) + (plein ? "+" : "") + L(" avis", " reviews"));
    if (t.ventes) faits.push(t.ventes.toLocaleString(loc()) + "+" + L(" ventes", " sales"));
    var dispo = t.variantes.filter(function (x) { return x.stock !== 0 || x.nom === t.variante; });
    return '<div class="re-article' + (pris ? " pris" : "") + (t.etat === "refusee" ? " refuse" : "") + '"><img class="re-image" src="' + esc(t.image) + '" data-zoom="' + esc(t.image) + '" loading="lazy" referrerpolicy="no-referrer">' +
      '<div class="re-corps"><a class="re-titre" href="' + esc(t.lien) + '" target="_blank" rel="noopener noreferrer" title="' + esc(t.titre) + '">' + esc(t.titre) + "</a>" +
      '<p class="aide"><span class="badge sans">' + { shein: "Shein", temu: "Temu" }[t.boutique] + "</span> <b>" + euros(t.prix) + "</b><br>" + faits.join(" · ") + "</p>" +
      '<p class="aide re-clients">' + L("Photos de clients :", "Customer photos:") + '</p><div class="re-avis">' + t.photos.map(function (u) { return '<img src="' + esc(u) + '" data-zoom="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">'; }).join("") + "</div>" +
      (dispo.length > 1 && t.etat === "gardee" ? '<select data-re-variante="' + t.id + '" title="' + L("Variante", "Variant") + '">' + dispo.map(function (x) {
        return '<option value="' + esc(x.nom) + '"' + (x.nom === v ? " selected" : "") + ">" + esc(x.nom) + (x.prix ? " · " + euros(x.prix) : "") + (x.nom === t.variante ? L(" (conseillée)", " (suggested)") : "") + "</option>";
      }).join("") + "</select>" : t.variante ? '<p class="aide">' + esc(t.variante) + "</p>" : "") +
      '<div class="ligne re-boutons">' + (t.etat === "choisie" ? '<a class="badge b-publiee" href="#articles?produit=' + t.produit_id + '">' + L("Lancé, voir l'article", "Started, see the item") + "</a>" :
        t.etat === "refusee" ? '<button class="petit" data-re-refus="' + t.id + '" data-oui="">' + L("Remettre", "Put back") + "</button>" :
        '<button class="' + (pris ? "principal " : "") + 'petit etire" data-re-choix="' + t.id + '">' + (pris ? L("✓ Choisi", "✓ Chosen") : L("Choisir", "Choose")) + '</button><button class="petit fantome" data-re-refus="' + t.id + '" data-oui="1">' + L("Pas intéressé", "Not interested") + "</button>") + "</div></div></div>";
  }

  function articles(r) {
    // Une liste déroulante de variante est ouverte : on ne la referme pas sous la souris
    if (document.activeElement && document.activeElement.dataset && document.activeElement.dataset.reVariante) { RE.signature = ""; return; }
    var l = r.articles.filter(function (t) { return t.etat === "gardee"; }), autres = r.articles.filter(function (t) { return t.etat !== "gardee"; });
    var ids = l.map(function (t) { return t.id; });
    Object.keys(RE.choisis).forEach(function (i) { if (ids.indexOf(+i) < 0) delete RE.choisis[i]; });
    var ouverts = $$("#reArticles details").map(function (d) { return d.open; });
    $("#reArticles").innerHTML = (l.length ? '<h2 class="re-tete">' + l.length + L(" article(s) à regarder", " item(s) to look at") + '</h2><div class="re-grille">' + l.map(carte).join("") + "</div>" : "") +
      (autres.length ? "<details><summary>" + L("Déjà choisis ou refusés", "Already chosen or dismissed") + " (" + autres.length + ')</summary><div class="re-grille">' + autres.map(carte).join("") + "</div></details>" : "") +
      (r.ecartes.length ? '<details><summary class="aide">' + L("Écartés par le logiciel", "Set aside by the software") + " (" + r.ecartes.length + ')</summary><ul class="aide">' + r.ecartes.map(function (t) {
        return '<li><a href="' + esc(t.lien) + '" target="_blank" rel="noopener noreferrer">' + esc(t.titre.slice(0, 90)) + "</a> : " + esc(t.raison) + "</li>";
      }).join("") + "</ul></details>" : "");
    $$("#reArticles details").forEach(function (d, i) { if (ouverts[i]) d.open = true; });
    brancherZoom($("#reArticles"));
    $$("[data-re-choix]").forEach(function (b) { b.onclick = function () {
      var id = +b.dataset.reChoix, t = r.articles.filter(function (x) { return x.id === id; })[0], s = $('[data-re-variante="' + id + '"]');
      if (RE.choisis[id] !== undefined) delete RE.choisis[id]; else RE.choisis[id] = s ? s.value : t.variante;
      articles(r);
    }; });
    $$("[data-re-variante]").forEach(function (s) { s.onchange = function () { RE.choisis[+s.dataset.reVariante] = s.value; s.blur(); articles(r); }; });
    $$("[data-re-refus]").forEach(function (b) { b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/recherche/article/" + b.dataset.reRefus + "/refuser", { oui: !!b.dataset.oui }).then(suivre).catch(function (e) { toast(e.message); b.disabled = false; });
    }; });
    barre();
  }

  // Ce qui est choisi, les comptes, et le bouton pour préparer
  function barre() {
    var n = Object.keys(RE.choisis).length, z = $("#reLancer");
    if (!n) { z.innerHTML = ""; return; }
    if (!$("#re_ok")) {
      z.innerHTML = '<div class="carte"><h2>' + L("Préparer les annonces", "Prepare the listings") + '</h2><div id="comptes">…</div>' + choixTypes(RE.type, true) +
        '<div class="ligne" style="margin-top:14px"><button class="principal gros" id="re_ok"></button></div><p class="aide">' + L("Le logiciel compare les photos des clients à celles de l'annonce, choisit les bonnes, puis fait le texte et les photos. Tout arrive dans Vérification. Environ 0,10 € par article pour ce choix.", "The software compares customer photos with the listing's, picks the right ones, then makes the text and photos. Everything lands in Checking. About €0.10 per item for this choice.") + '</p><p id="re_ok_res"></p></div>';
      var dessiner = function () { if ($("#re_ok")) dessinerComptes($("#comptes"), ETAT.comptes, RE.type); };
      chargerComptes().then(dessiner);
      $$("[data-type]", z).forEach(function (b) { b.onclick = function () { RE.type = b.dataset.type; $$("[data-type]", z).forEach(function (x) { x.classList.toggle("actif", x === b); }); dessiner(); }; });
      $("#re_ok").onclick = function () {
        var b = this, l = Object.keys(RE.choisis).map(function (i) { return { id: +i, variante: RE.choisis[i] }; });
        if (!comptesCoches().length) { $("#re_ok_res").innerHTML = '<span class="erreur">' + L("Choisis au moins un compte.", "Choose at least one account.") + "</span>"; return; }
        b.disabled = true;
        api("POST", "/api/recherche/choisir", { articles: l, comptes: comptesCoches(), type: RE.type }).then(function (r) {
          RE.choisis = {}; $("#reLancer").innerHTML = ""; suivre();
          toast(r.produits.length + L(" article(s) lancé(s), ", " item(s) started, ") + r.annonces + L(" annonce(s) à créer. Elles arriveront dans Vérification.", " listing(s) to create. They'll land in Checking."), 9000);
        }).catch(function (e) { $("#re_ok_res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; b.disabled = false; });
      };
    }
    $("#re_ok").textContent = L("Préparer ", "Prepare ") + n + L(n > 1 ? " articles" : " article", n > 1 ? " items" : " item");
  }
}
