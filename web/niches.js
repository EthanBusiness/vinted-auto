/* Vinted Auto : onglet « Niches » (traqueur des catégories Vinted qui se vendent le mieux). */
"use strict";

var NICHES = { famille: "", recherche: "", tri: "score", tout: false };

function nb(n, dec) {
  if (n == null) return "–";
  return Number(n).toLocaleString("fr-FR", { maximumFractionDigits: dec == null ? 0 : dec });
}
function tendance(t) {
  if (t == null) return '<span class="aide">–</span>';
  var cls = t > 0 ? "ok" : (t < 0 ? "erreur" : "aide");
  return '<span class="' + cls + '">' + (t > 0 ? "▲ +" : (t < 0 ? "▼ " : "")) + t + " %</span>";
}
function scoreBadge(s) {
  if (s == null) return '<span class="badge" title="Pas encore assez de données">…</span>';
  var c = s >= 70 ? "b-publiee" : (s >= 40 ? "b-a_photographier" : "b-annulee");
  return '<span class="badge ' + c + '">' + s + "</span>";
}
function lienNiche(l) { return '<a href="#niche/' + l.id + '">' + esc(l.titre) + "</a>"; }
function cheminCourt(l) { var p = (l.chemin || "").split(" > "); p.pop(); return esc(p.join(" › ")); }

function petiteListe(titre, aide, lignes, valeur) {
  return '<div class="carte"><h2>' + titre + '</h2><p class="aide">' + aide + "</p>" +
    (lignes.length ? '<ol class="classement">' + lignes.map(function (l) {
      return "<li>" + lienNiche(l) + ' <span class="aide">' + cheminCourt(l) + '</span><span class="val">' + valeur(l) + "</span></li>";
    }).join("") + "</ol>" : '<p class="vide">' + L("Pas encore assez de données.", "Not enough data yet.") + '</p>') + "</div>";
}

function pageNiches() {
  $("#page").innerHTML = '<div class="entete"><h1 class="etire">📈 ' + L("Niches Vinted", "Vinted niches") + '</h1></div><div id="nz"><p class="vide">…</p></div>';
  function charger() {
    api("GET", "/api/niches").then(function (r) { if ($("#nz")) rendre(r); })
      .catch(function (e) { if ($("#nz")) $("#nz").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  function rendre(r) {
    var e = r.etat;
    var icone = { en_cours: "🟢", fini: "✅", pause: "🟠", arret: "⏸️", erreur: "🔴", attente: "⏳" }[e.statut] || "⏳";
    var fiables = r.lignes.filter(function (l) { return l.score != null; });
    var h = '<div class="carte"><div class="ligne"><div class="etire"><b>' + icone + " " + esc(e.message) + "</b>" +
      '<div class="aide">' + nb(e.vues_aujourdhui) + " / " + nb(e.categories) + L(" catégories vues aujourd'hui · ", " categories seen today · ") + nb(e.requetes) + " / " + nb(e.max_jour) +
      L(" requêtes · ", " requests · ") + nb(e.jours_de_donnees) + L(" jour(s) de données", " day(s) of data") + (e.derniere ? L(" · dernière : ", " · last: ") + esc(e.derniere) : "") + "</div>" +
      (e.erreur ? '<div class="erreur">' + esc(e.erreur) + "</div>" : "") + "</div>" +
      '<button id="bascule">' + (e.actif ? L("⏸️ Mettre en pause", "⏸️ Pause") : L("▶️ Relancer la collecte", "▶️ Restart collecting")) + "</button></div>" +
      '<details><summary>' + L("Comment ça marche ? / réglages", "How does it work? / settings") + '</summary><p class="aide">' +
      L("Chaque jour, tant que le site est ouvert, il regarde toutes les catégories Vinted <b>sans se connecter à ton compte</b> (comme un visiteur). Il note les annonces les plus récentes, puis revient environ 1 h 30 plus tard : celles qui ont disparu ont presque toujours été vendues. Il compte aussi le nombre d'annonces (la concurrence). Le classement devient fiable après 3 à 7 jours.",
        "Every day, while the site is open, it looks at every Vinted category <b>without signing in to your account</b> (like a visitor). It notes the newest listings, then comes back about 1 h 30 later: the ones that disappeared were almost always sold. It also counts listings (the competition). The ranking becomes reliable after 3 to 7 days.") + '</p><p class="aide">' +
      L("<b>Score</b> (sur 100) = ventes par jour + peu de concurrence + bonne marge. <b>Pour 1000</b> = ventes par jour pour 1000 annonces en ligne. <b>Marge</b> = prix de vente moyen moins le prix d'achat (le vrai prix Shein quand tu as déjà publié dans la catégorie, sinon une estimation).",
        "<b>Score</b> (out of 100) = sales per day + low competition + good margin. <b>Per 1000</b> = sales per day per 1000 listings online. <b>Margin</b> = average selling price minus purchase price (your real Shein price when you've already posted in the category, otherwise an estimate).") + "</p>" +
      '<div class="grille3"><div><label>' + L("Secondes entre 2 requêtes", "Seconds between 2 requests") + '</label><input id="rp" value="' + esc(e.pause_s) + '"></div>' +
      '<div><label>' + L("Requêtes max par jour", "Max requests per day") + '</label><input id="rm" value="' + esc(e.max_jour) + '"></div>' +
      "<div><label>" + L("Prix d'achat estimé (% du prix Vinted)", "Estimated purchase price (% of Vinted price)") + "</label><input id=\"rr\" value=\"" + esc(Math.round(e.ratio_achat * 100)) + '"></div></div>' +
      '<div class="ligne" style="margin-top:10px"><button id="renr">' + L("Enregistrer", "Save") + '</button><button id="rcat">' + L("🔄 Recharger la liste des catégories", "🔄 Reload the category list") + '</button></div></details></div>';

    if (!fiables.length) {
      h += '<div class="carte"><h2>⏳ ' + L("Premiers résultats bientôt", "First results soon") + '</h2><p>' + L("La collecte vient de commencer. Les premières catégories apparaissent environ 2 heures après le lancement, et le classement devient vraiment fiable après quelques jours. Laisse simplement le site ouvert.", "Collecting has just started. The first categories appear about 2 hours after launch, and the ranking becomes reliable after a few days. Just leave the site open.") + '</p></div>';
    }
    h += '<div class="grille2">' +
      petiteListe(L("🔥 Ce qui se vend en masse", "🔥 What sells in bulk"), L("Les catégories avec le plus de ventes par jour (estimation).", "Categories with the most sales per day (estimate)."), r.en_masse, function (l) { return nb(l.ventes_jour) + L(" / jour", " / day"); }) +
      petiteListe(L("💎 Pépites : demande forte, peu d'offre", "💎 Gems: high demand, low supply"), L("Beaucoup de ventes pour peu d'annonces en ligne.", "Many sales for few listings online."), r.pepites, function (l) { return nb(l.pour_1000, 1) + L(" pour 1000", " per 1000"); }) +
      petiteListe(L("📈 En hausse", "📈 Rising"), L("Ventes des 3 derniers jours comparées aux jours d'avant.", "Sales of the last 3 days compared with the days before."), r.hausse, function (l) { return tendance(l.tendance); }) +
      petiteListe(L("📉 En baisse", "📉 Falling"), L("À éviter pour le moment.", "Avoid for now."), r.baisse, function (l) { return tendance(l.tendance); }) + "</div>";

    h += '<div class="carte"><h2>🏷️ ' + L("Les articles qui partent le plus", "Items that sell the most") + '</h2><p class="aide">' + L("Expressions qui reviennent le plus dans les titres des annonces vendues vite (7 derniers jours, toutes catégories).", "Phrases that come up most in titles of listings sold fast (last 7 days, all categories).") + '</p>' +
      (r.expressions.length ? '<div class="tableau"><table><thead><tr><th>' + L("Article", "Item") + '</th><th>' + L("Vendus vite", "Sold fast") + '</th><th>' + L("Prix moyen", "Average price") + '</th><th>' + L("Catégorie principale", "Main category") + '</th></tr></thead><tbody>' +
        r.expressions.map(function (x) {
          return "<tr><td><b>" + esc(x.expression) + "</b></td><td>" + nb(x.ventes) + "</td><td>" + (x.prix_moyen ? euros(x.prix_moyen) : "–") +
            '</td><td><a href="#niche/' + x.cat_id + '">' + esc(x.categorie) + "</a></td></tr>";
        }).join("") + "</tbody></table></div>" : '<p class="vide">' + L("Pas encore assez de ventes repérées.", "Not enough sales spotted yet.") + '</p>') +
      (r.mots.length ? '<p class="aide" style="margin-top:10px">' + L("Mots seuls : ", "Single words: ") + r.mots.slice(0, 20).map(function (x) { return "<b>" + esc(x.expression) + "</b> (" + x.ventes + ")"; }).join(" · ") + "</p>" : "") + "</div>";

    h += '<div class="carte"><h2>📋 ' + L("Toutes les catégories", "All categories") + '</h2><div class="filtres">' +
      '<select id="nf" style="width:auto"><option value="">Toutes les familles</option>' + r.familles.map(function (f) { return '<option' + (NICHES.famille === f ? " selected" : "") + ">" + esc(f) + "</option>"; }).join("") + "</select>" +
      '<select id="nt" style="width:auto">' + [["score", L("Trier par score", "Sort by score")], ["ventes_jour", L("Plus de ventes", "Most sales")], ["pour_1000", L("Moins de concurrence", "Least competition")], ["marge", L("Meilleure marge", "Best margin")], ["tendance", L("Plus forte hausse", "Strongest rise")], ["taux", L("Partent le plus vite", "Sell fastest")]]
        .map(function (o) { return '<option value="' + o[0] + '"' + (NICHES.tri === o[0] ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select>" +
      '<input id="nr" class="etire" style="width:auto;min-width:160px" placeholder="Chercher (ex : robe, lego, poussette)" value="' + esc(NICHES.recherche) + '">' +
      '<label class="aide" style="margin:0;display:flex;gap:6px;align-items:center;font-weight:500"><input type="checkbox" id="nall" style="width:auto"' + (NICHES.tout ? " checked" : "") + "> " + L("aussi les catégories avec peu de données", "also categories with little data") + "</label></div>" +
      '<div id="ntab"></div></div>';
    $("#nz").innerHTML = h;

    function tableau() {
      var q = sans(NICHES.recherche);
      var l = r.lignes.filter(function (x) {
        return (NICHES.tout || x.score != null) && (!NICHES.famille || x.famille === NICHES.famille) && (!q || sans(x.chemin).indexOf(q) >= 0);
      });
      l.sort(function (a, b) { var va = a[NICHES.tri], vb = b[NICHES.tri]; return (vb == null ? -1e9 : vb) - (va == null ? -1e9 : va); });
      var plus = l.length > 300 ? '<p class="aide">… ' + (l.length - 300) + L(" autres (affine la recherche).", " more (refine the search).") + '</p>' : "";
      $("#ntab").innerHTML = l.length ? '<div class="tableau"><table><thead><tr><th>Score</th><th>' + L("Catégorie", "Category") + '</th><th>' + L("Ventes / jour", "Sales / day") + '</th><th>' + L("Partent vite", "Sell fast") + '</th>' +
        '<th>' + L("Annonces en ligne", "Listings online") + '</th><th>' + L("Pour 1000", "Per 1000") + '</th><th>' + L("Prix vendu", "Sold price") + '</th><th>' + L("Marge", "Margin") + '</th><th>' + L("Tendance", "Trend") + '</th><th>' + L("Tes ventes", "Your sales") + '</th></tr></thead><tbody>' +
        l.slice(0, 300).map(function (x) {
          return "<tr><td>" + scoreBadge(x.score) + "</td><td>" + lienNiche(x) + '<div class="aide">' + cheminCourt(x) + "</div></td><td>" + nb(x.ventes_jour, 1) + "</td><td>" + (x.taux == null ? "–" : nb(x.taux, 1) + " %") +
            "</td><td>" + nb(x.offre) + "</td><td>" + nb(x.pour_1000, 1) + "</td><td>" + (x.prix_vendu ? euros(x.prix_vendu) : (x.prix_median ? euros(x.prix_median) : "–")) +
            "</td><td>" + (x.marge == null ? "–" : euros(x.marge) + (x.achat_reel ? ' <span class="aide" title="Calculée avec tes vrais prix Shein">✔</span>' : "")) + "</td><td>" + tendance(x.tendance) +
            "</td><td>" + (x.tes_ventes ? "<b>" + x.tes_ventes + "</b>" : "–") + "</td></tr>";
        }).join("") + "</tbody></table></div>" + plus : '<p class="vide">' + L("Aucune catégorie pour ces filtres.", "No category for these filters.") + '</p>';
    }
    tableau();
    $("#nf").onchange = function () { NICHES.famille = this.value; tableau(); };
    $("#nt").onchange = function () { NICHES.tri = this.value; tableau(); };
    $("#nr").oninput = function () { NICHES.recherche = this.value; tableau(); };
    $("#nall").onchange = function () { NICHES.tout = this.checked; tableau(); };
    $("#bascule").onclick = function () {
      api("POST", "/api/niches/collecte", { actif: !e.actif }).then(function () { toast(e.actif ? L("Collecte en pause.", "Collecting paused.") : L("Collecte relancée.", "Collecting restarted.")); charger(); }).catch(function (x) { toast(x.message); });
    };
    $("#renr").onclick = function () {
      api("POST", "/api/niches/collecte", { niches_pause: $("#rp").value, niches_max_jour: $("#rm").value, niches_ratio_achat: (parseFloat(String($("#rr").value).replace(",", ".")) || 30) / 100 })
        .then(function () { toast(L("Réglages enregistrés ✔", "Settings saved ✔")); charger(); }).catch(function (x) { toast(x.message); });
    };
    $("#rcat").onclick = function () {
      toast(L("Lecture des catégories…", "Reading categories…"));
      api("POST", "/api/niches/categories").then(function (x) { toast(nb(x.categories) + L(" catégories suivies ✔", " categories tracked ✔")); charger(); }).catch(function (x) { toast(x.message, 6000); });
    };
  }
  charger();
}

function sans(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }

function barres(titre, aide, lignes) {
  var max = Math.max.apply(null, lignes.map(function (x) { return x.vendus; }).concat([1]));
  return '<div class="carte"><h3>' + titre + '</h3><p class="aide">' + aide + "</p>" + (lignes.length ? lignes.map(function (x) {
    return '<div class="barre-l"><span class="nom">' + esc(x.nom) + '</span><span class="piste"><span style="width:' + Math.round(x.vendus / max * 100) + '%"></span></span>' +
      '<span class="val">' + x.vendus + L(" vendus · ", " sold · ") + x.taux + " %" + (x.effet ? " · ×" + nb(x.effet, 1) : "") + "</span></div>";
  }).join("") : '<p class="vide">' + L("Pas encore assez de données.", "Not enough data yet.") + '</p>') + "</div>";
}

function pageNiche(h) {
  $("#page").innerHTML = '<p><a href="#niches">← ' + L("Toutes les niches", "All niches") + '</a></p><div id="nd"><p class="vide">…</p></div>';
  api("GET", "/api/niches/" + encodeURIComponent(h.id)).then(function (d) {
    var c = d.categorie, l = d.ligne || {};
    var x = '<h1>' + esc(c.titre) + ' <span class="aide" style="font-size:14px">' + esc(c.chemin) + "</span></h1>" +
      '<div class="compteurs">' +
      "<div><b>" + scoreBadge(l.score) + "</b>Score</div>" +
      "<div><b>" + nb(l.ventes_jour, 1) + "</b>Ventes / jour (estim.)</div>" +
      "<div><b>" + (l.taux == null ? "–" : nb(l.taux, 1) + " %") + "</b>" + L("Partent en ~", "Sell in ~") + nb(l.delai_h || 1.5, 1) + " h</div>" +
      "<div><b>" + nb(l.offre) + "</b>Annonces en ligne</div>" +
      "<div><b>" + nb(l.flux) + "</b>Nouvelles annonces / jour</div>" +
      "<div><b>" + (l.prix_vendu ? euros(l.prix_vendu) : "–") + "</b>Prix moyen vendu</div>" +
      "<div><b>" + (l.marge == null ? "–" : euros(l.marge)) + "</b>" + L("Marge ", "Margin ") + (l.achat_reel ? L("(tes prix Shein)", "(your Shein prices)") : L("estimée", "estimated")) + "</div>" +
      "<div><b>" + tendance(l.tendance) + "</b>Tendance</div>" +
      "<div><b>" + nb(l.tes_ventes) + "</b>Tes ventes (60 j)</div></div>" +
      '<p><a class="bouton" target="_blank" rel="noopener" href="https://www.vinted.fr/catalog?catalog[]=' + c.id + '">Voir cette catégorie sur Vinted ↗</a></p>';

    x += '<div class="carte"><h2>⚡ ' + L("Les articles partis le plus vite", "Items that sold fastest") + '</h2>' + (d.vite.length ? '<div class="vites">' + d.vite.map(function (a) {
      return '<a class="vite" target="_blank" rel="noopener" href="' + esc(a.url) + '">' + (a.photo ? '<img src="' + esc(a.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
        '<div class="t">' + esc(a.titre) + '</div><div class="m">' + euros(a.prix) + (a.taille ? " · " + esc(a.taille) : "") + (a.marque ? " · " + esc(a.marque) : "") + "</div>" +
        '<div class="m">' + (a.en_ligne_h != null ? L("vendu en ", "sold in ") + (a.en_ligne_h < 1 ? Math.max(1, Math.round(a.en_ligne_h * 60)) + " min" : nb(a.en_ligne_h, 1) + " h") : "") + (a.favoris ? " · ♥ " + a.favoris : "") + "</div></a>";
    }).join("") + "</div>" : '<p class="vide">' + L("Pas encore de vente repérée dans cette catégorie.", "No sale spotted in this category yet.") + '</p>') + "</div>";

    x += '<p class="aide">' + L("Pour chaque critère : nombre d'annonces vendues vite, et le % des annonces de ce critère qui sont parties (moyenne de la catégorie : ", "For each criterion: number of listings sold fast, and the % of this criterion's listings that sold (category average: ") + nb(d.taux_moyen, 1) + " %).</p>";
    x += '<div class="grille2">' +
      barres(L("💬 Mots qui font vendre", "💬 Words that sell"), L("Mots des titres plus souvent vendus que la moyenne (×2 = deux fois plus).", "Title words sold more often than average (×2 = twice as much)."), d.mots) +
      barres(L("💶 Prix qui partent le mieux", "💶 Prices that sell best"), L("Par tranche de prix.", "By price range."), d.prix) +
      barres(L("📏 Tailles demandées", "📏 Sizes in demand"), "", d.tailles) +
      barres(L("🎨 Couleurs et motifs", "🎨 Colours and patterns"), L("D'après les titres des annonces.", "From listing titles."), d.couleurs) +
      barres(L("🏷️ Marques", "🏷️ Brands"), L("Attention : ne vends jamais de contrefaçon.", "Careful: never sell counterfeits."), d.marques) +
      barres(L("✨ États", "✨ Conditions"), L("Neuf, très bon état…", "New, very good condition…"), d.etats) + "</div>";

    if (d.historique.length) {
      x += '<div class="carte"><h2>📅 ' + L("Jour par jour", "Day by day") + '</h2><div class="tableau"><table><thead><tr><th>' + L("Jour", "Day") + '</th><th>' + L("Ventes / jour (estim.)", "Sales / day (est.)") + '</th><th>' + L("Annonces suivies", "Tracked listings") + '</th><th>' + L("Vendues vite", "Sold fast") + '</th><th>' + L("Annonces en ligne", "Listings online") + '</th><th>' + L("Prix médian", "Median price") + '</th></tr></thead><tbody>' +
        d.historique.map(function (j) {
          return "<tr><td>" + esc(j.jour) + "</td><td>" + nb(j.ventes_jour, 1) + "</td><td>" + nb(j.suivis) + "</td><td>" + nb(j.disparus) + "</td><td>" + nb(j.offre) + "</td><td>" + (j.prix_median ? euros(j.prix_median) : "–") + "</td></tr>";
        }).join("") + "</tbody></table></div></div>";
    }
    $("#nd").innerHTML = x;
  }).catch(function (e) { $("#nd").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}
