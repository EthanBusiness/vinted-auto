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
    }).join("") + "</ol>" : '<p class="vide">Pas encore assez de données.</p>') + "</div>";
}

function pageNiches() {
  $("#page").innerHTML = '<h1>📈 Niches Vinted</h1><div id="nz"><p class="vide">Chargement…</p></div>';
  function charger() {
    api("GET", "/api/niches").then(function (r) { if ($("#nz")) rendre(r); })
      .catch(function (e) { if ($("#nz")) $("#nz").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  function rendre(r) {
    var e = r.etat;
    var icone = { en_cours: "🟢", fini: "✅", pause: "🟠", arret: "⏸️", erreur: "🔴", attente: "⏳" }[e.statut] || "⏳";
    var fiables = r.lignes.filter(function (l) { return l.score != null; });
    var h = '<div class="carte"><div class="ligne"><div class="etire"><b>' + icone + " " + esc(e.message) + "</b>" +
      '<div class="aide">' + nb(e.vues_aujourdhui) + " / " + nb(e.categories) + " catégories vues aujourd'hui · " + nb(e.requetes) + " / " + nb(e.max_jour) +
      " requêtes · " + nb(e.jours_de_donnees) + " jour(s) de données" + (e.derniere ? " · dernière : " + esc(e.derniere) : "") + "</div>" +
      (e.erreur ? '<div class="erreur">' + esc(e.erreur) + "</div>" : "") + "</div>" +
      '<button id="bascule">' + (e.actif ? "⏸️ Mettre en pause" : "▶️ Relancer la collecte") + "</button></div>" +
      '<details><summary>Comment ça marche ? / réglages</summary>' +
      '<p class="aide">Chaque jour, tant que le site est ouvert, il regarde toutes les catégories Vinted <b>sans se connecter à ton compte</b> (comme un visiteur). ' +
      "Pour chaque catégorie, il note les annonces les plus récentes, puis revient environ 1 h 30 plus tard : celles qui ont disparu ont presque toujours été vendues. " +
      "Il compte aussi le nombre total d'annonces (la concurrence). Le classement devient fiable après 3 à 7 jours de collecte.</p>" +
      '<p class="aide"><b>Score</b> (sur 100) = ventes par jour + peu de concurrence + bonne marge. <b>Pour 1000</b> = ventes par jour pour 1000 annonces en ligne : plus c\'est haut, moins il y a de concurrence pour la demande. ' +
      "<b>Marge</b> = prix de vente moyen moins le prix d'achat : le vrai prix Shein quand tu as déjà publié dans cette catégorie, sinon une estimation.</p>" +
      '<div class="grille3"><div><label>Secondes entre 2 requêtes</label><input id="rp" value="' + esc(e.pause_s) + '"></div>' +
      '<div><label>Requêtes max par jour</label><input id="rm" value="' + esc(e.max_jour) + '"></div>' +
      "<div><label>Prix d'achat estimé (% du prix Vinted)</label><input id=\"rr\" value=\"" + esc(Math.round(e.ratio_achat * 100)) + '"></div></div>' +
      '<div class="ligne" style="margin-top:10px"><button id="renr">Enregistrer</button><button id="rcat">🔄 Recharger la liste des catégories</button></div></details></div>';

    if (!fiables.length) {
      h += '<div class="carte"><h2>⏳ Premiers résultats bientôt</h2><p>La collecte vient de commencer. Les premières catégories apparaissent environ 2 heures après le lancement, ' +
        "et le classement devient vraiment fiable après quelques jours. Laisse simplement le site ouvert.</p></div>";
    }
    h += '<div class="grille2">' +
      petiteListe("🔥 Ce qui se vend en masse", "Les catégories avec le plus de ventes par jour (estimation).", r.en_masse, function (l) { return nb(l.ventes_jour) + " / jour"; }) +
      petiteListe("💎 Pépites : demande forte, peu d'offre", "Beaucoup de ventes pour peu d'annonces en ligne.", r.pepites, function (l) { return nb(l.pour_1000, 1) + " pour 1000"; }) +
      petiteListe("📈 En hausse", "Ventes des 3 derniers jours comparées aux jours d'avant.", r.hausse, function (l) { return tendance(l.tendance); }) +
      petiteListe("📉 En baisse", "À éviter pour le moment.", r.baisse, function (l) { return tendance(l.tendance); }) + "</div>";

    h += '<div class="carte"><h2>🏷️ Les articles qui partent le plus</h2><p class="aide">Expressions qui reviennent le plus dans les titres des annonces vendues vite (7 derniers jours, toutes catégories).</p>' +
      (r.expressions.length ? '<div class="tableau"><table><thead><tr><th>Article</th><th>Vendus vite</th><th>Prix moyen</th><th>Catégorie principale</th></tr></thead><tbody>' +
        r.expressions.map(function (x) {
          return "<tr><td><b>" + esc(x.expression) + "</b></td><td>" + nb(x.ventes) + "</td><td>" + (x.prix_moyen ? euros(x.prix_moyen) : "–") +
            '</td><td><a href="#niche/' + x.cat_id + '">' + esc(x.categorie) + "</a></td></tr>";
        }).join("") + "</tbody></table></div>" : '<p class="vide">Pas encore assez de ventes repérées.</p>') +
      (r.mots.length ? '<p class="aide" style="margin-top:10px">Mots seuls : ' + r.mots.slice(0, 20).map(function (x) { return "<b>" + esc(x.expression) + "</b> (" + x.ventes + ")"; }).join(" · ") + "</p>" : "") + "</div>";

    h += '<div class="carte"><h2>📋 Toutes les catégories</h2><div class="filtres">' +
      '<select id="nf" style="width:auto"><option value="">Toutes les familles</option>' + r.familles.map(function (f) { return '<option' + (NICHES.famille === f ? " selected" : "") + ">" + esc(f) + "</option>"; }).join("") + "</select>" +
      '<select id="nt" style="width:auto">' + [["score", "Trier par score"], ["ventes_jour", "Plus de ventes"], ["pour_1000", "Moins de concurrence"], ["marge", "Meilleure marge"], ["tendance", "Plus forte hausse"], ["taux", "Partent le plus vite"]]
        .map(function (o) { return '<option value="' + o[0] + '"' + (NICHES.tri === o[0] ? " selected" : "") + ">" + o[1] + "</option>"; }).join("") + "</select>" +
      '<input id="nr" class="etire" style="width:auto;min-width:160px" placeholder="Chercher (ex : robe, lego, poussette)" value="' + esc(NICHES.recherche) + '">' +
      '<label class="aide" style="margin:0;display:flex;gap:6px;align-items:center;font-weight:500"><input type="checkbox" id="nall" style="width:auto"' + (NICHES.tout ? " checked" : "") + "> aussi les catégories avec peu de données</label></div>" +
      '<div id="ntab"></div></div>';
    $("#nz").innerHTML = h;

    function tableau() {
      var q = sans(NICHES.recherche);
      var l = r.lignes.filter(function (x) {
        return (NICHES.tout || x.score != null) && (!NICHES.famille || x.famille === NICHES.famille) && (!q || sans(x.chemin).indexOf(q) >= 0);
      });
      l.sort(function (a, b) { var va = a[NICHES.tri], vb = b[NICHES.tri]; return (vb == null ? -1e9 : vb) - (va == null ? -1e9 : va); });
      var plus = l.length > 300 ? '<p class="aide">… et ' + (l.length - 300) + " autres (affine la recherche).</p>" : "";
      $("#ntab").innerHTML = l.length ? '<div class="tableau"><table><thead><tr><th>Score</th><th>Catégorie</th><th title="Estimation des ventes par jour">Ventes / jour</th><th title="Part des annonces récentes disparues en ~1 h 30">Partent vite</th>' +
        '<th>Annonces en ligne</th><th title="Ventes par jour pour 1000 annonces en ligne">Pour 1000</th><th>Prix vendu</th><th>Marge</th><th>Tendance</th><th>Tes ventes</th></tr></thead><tbody>' +
        l.slice(0, 300).map(function (x) {
          return "<tr><td>" + scoreBadge(x.score) + "</td><td>" + lienNiche(x) + '<div class="aide">' + cheminCourt(x) + "</div></td><td>" + nb(x.ventes_jour, 1) + "</td><td>" + (x.taux == null ? "–" : nb(x.taux, 1) + " %") +
            "</td><td>" + nb(x.offre) + "</td><td>" + nb(x.pour_1000, 1) + "</td><td>" + (x.prix_vendu ? euros(x.prix_vendu) : (x.prix_median ? euros(x.prix_median) : "–")) +
            "</td><td>" + (x.marge == null ? "–" : euros(x.marge) + (x.achat_reel ? ' <span class="aide" title="Calculée avec tes vrais prix Shein">✔</span>' : "")) + "</td><td>" + tendance(x.tendance) +
            "</td><td>" + (x.tes_ventes ? "<b>" + x.tes_ventes + "</b>" : "–") + "</td></tr>";
        }).join("") + "</tbody></table></div>" + plus : '<p class="vide">Aucune catégorie pour ces filtres.</p>';
    }
    tableau();
    $("#nf").onchange = function () { NICHES.famille = this.value; tableau(); };
    $("#nt").onchange = function () { NICHES.tri = this.value; tableau(); };
    $("#nr").oninput = function () { NICHES.recherche = this.value; tableau(); };
    $("#nall").onchange = function () { NICHES.tout = this.checked; tableau(); };
    $("#bascule").onclick = function () {
      api("POST", "/api/niches/collecte", { actif: !e.actif }).then(function () { toast(e.actif ? "Collecte en pause." : "Collecte relancée."); charger(); }).catch(function (x) { toast(x.message); });
    };
    $("#renr").onclick = function () {
      api("POST", "/api/niches/collecte", { niches_pause: $("#rp").value, niches_max_jour: $("#rm").value, niches_ratio_achat: (parseFloat(String($("#rr").value).replace(",", ".")) || 30) / 100 })
        .then(function () { toast("Réglages enregistrés ✔"); charger(); }).catch(function (x) { toast(x.message); });
    };
    $("#rcat").onclick = function () {
      toast("Lecture des catégories…");
      api("POST", "/api/niches/categories").then(function (x) { toast(nb(x.categories) + " catégories suivies ✔"); charger(); }).catch(function (x) { toast(x.message, 6000); });
    };
  }
  charger();
}

function sans(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }

function barres(titre, aide, lignes) {
  var max = Math.max.apply(null, lignes.map(function (x) { return x.vendus; }).concat([1]));
  return '<div class="carte"><h3>' + titre + '</h3><p class="aide">' + aide + "</p>" + (lignes.length ? lignes.map(function (x) {
    return '<div class="barre-l"><span class="nom">' + esc(x.nom) + '</span><span class="piste"><span style="width:' + Math.round(x.vendus / max * 100) + '%"></span></span>' +
      '<span class="val">' + x.vendus + " vendus · " + x.taux + " %" + (x.effet ? " · ×" + nb(x.effet, 1) : "") + "</span></div>";
  }).join("") : '<p class="vide">Pas encore assez de données.</p>') + "</div>";
}

function pageNiche(h) {
  $("#page").innerHTML = '<p><a href="#niches">← Toutes les niches</a></p><div id="nd"><p class="vide">Chargement…</p></div>';
  api("GET", "/api/niches/" + encodeURIComponent(h.id)).then(function (d) {
    var c = d.categorie, l = d.ligne || {};
    var x = '<h1>' + esc(c.titre) + ' <span class="aide" style="font-size:14px">' + esc(c.chemin) + "</span></h1>" +
      '<div class="compteurs">' +
      "<div><b>" + scoreBadge(l.score) + "</b>Score</div>" +
      "<div><b>" + nb(l.ventes_jour, 1) + "</b>Ventes / jour (estim.)</div>" +
      "<div><b>" + (l.taux == null ? "–" : nb(l.taux, 1) + " %") + "</b>Partent en ~" + nb(l.delai_h || 1.5, 1) + " h</div>" +
      "<div><b>" + nb(l.offre) + "</b>Annonces en ligne</div>" +
      "<div><b>" + nb(l.flux) + "</b>Nouvelles annonces / jour</div>" +
      "<div><b>" + (l.prix_vendu ? euros(l.prix_vendu) : "–") + "</b>Prix moyen vendu</div>" +
      "<div><b>" + (l.marge == null ? "–" : euros(l.marge)) + "</b>Marge " + (l.achat_reel ? "(tes prix Shein)" : "estimée") + "</div>" +
      "<div><b>" + tendance(l.tendance) + "</b>Tendance</div>" +
      "<div><b>" + nb(l.tes_ventes) + "</b>Tes ventes (60 j)</div></div>" +
      '<p><a class="bouton" target="_blank" rel="noopener" href="https://www.vinted.fr/catalog?catalog[]=' + c.id + '">Voir cette catégorie sur Vinted ↗</a></p>';

    x += '<div class="carte"><h2>⚡ Les articles partis le plus vite</h2>' + (d.vite.length ? '<div class="vites">' + d.vite.map(function (a) {
      return '<a class="vite" target="_blank" rel="noopener" href="' + esc(a.url) + '">' + (a.photo ? '<img src="' + esc(a.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
        '<div class="t">' + esc(a.titre) + '</div><div class="m">' + euros(a.prix) + (a.taille ? " · " + esc(a.taille) : "") + (a.marque ? " · " + esc(a.marque) : "") + "</div>" +
        '<div class="m">' + (a.en_ligne_h != null ? "vendu en " + (a.en_ligne_h < 1 ? Math.max(1, Math.round(a.en_ligne_h * 60)) + " min" : nb(a.en_ligne_h, 1) + " h") : "") + (a.favoris ? " · ♥ " + a.favoris : "") + "</div></a>";
    }).join("") + "</div>" : '<p class="vide">Pas encore de vente repérée dans cette catégorie.</p>') + "</div>";

    x += '<p class="aide">Pour chaque critère : nombre d\'annonces vendues vite, et le % des annonces de ce critère qui sont parties (moyenne de la catégorie : ' + nb(d.taux_moyen, 1) + " %).</p>";
    x += '<div class="grille2">' +
      barres("💬 Mots qui font vendre", "Mots des titres plus souvent vendus que la moyenne (×2 = deux fois plus).", d.mots) +
      barres("💶 Prix qui partent le mieux", "Par tranche de prix.", d.prix) +
      barres("📏 Tailles demandées", "", d.tailles) +
      barres("🎨 Couleurs et motifs", "D'après les titres des annonces.", d.couleurs) +
      barres("🏷️ Marques", "Attention : ne vends jamais de contrefaçon.", d.marques) +
      barres("✨ États", "Neuf, très bon état…", d.etats) + "</div>";

    if (d.historique.length) {
      x += '<div class="carte"><h2>📅 Jour par jour</h2><div class="tableau"><table><thead><tr><th>Jour</th><th>Ventes / jour (estim.)</th><th>Annonces suivies</th><th>Vendues vite</th><th>Annonces en ligne</th><th>Prix médian</th></tr></thead><tbody>' +
        d.historique.map(function (j) {
          return "<tr><td>" + esc(j.jour) + "</td><td>" + nb(j.ventes_jour, 1) + "</td><td>" + nb(j.suivis) + "</td><td>" + nb(j.disparus) + "</td><td>" + nb(j.offre) + "</td><td>" + (j.prix_median ? euros(j.prix_median) : "–") + "</td></tr>";
        }).join("") + "</tbody></table></div></div>";
    }
    $("#nd").innerHTML = x;
  }).catch(function (e) { $("#nd").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}
