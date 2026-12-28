/* Vinted Auto : onglet « Recherche produits » (Ethan seul) : l'agent lit Vinted, puis retrouve les produits sur Shein et Temu. */
"use strict";

function pageRecherche(h) {
  var minuteur = null, affiche = "", id = h.q.id || "";
  var ETATS = {
    attente: [L("Envoyée au PC", "Sent to the PC"), "en_file"], en_cours: [L("En cours", "Running"), "en_file"], fait: [L("Finie", "Done"), "publiee"],
    echec: [L("Arrêtée", "Stopped"), "echec"], bloque: [L("Bloquée", "Blocked"), "echec"], incertain: [L("Interrompue", "Interrupted"), "variante"], abandonne: [L("Arrêtée", "Stopped"), ""]
  };
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Recherche produits", "Product research") + '</h1><p class="sous-titre">' +
    L("L'agent regarde ce qui plaît sur Vinted, puis cherche les mêmes produits sur Shein et Temu.", "The agent looks at what people like on Vinted, then looks for the same products on Shein and Temu.") + "</p></div></div>" +
    '<div class="carte"><h2 style="margin-top:0">' + L("Nouvelle recherche", "New search") + '</h2><div id="rePc"></div>' +
    '<label for="reNiches">' + L("Niches à regarder, une par ligne (5 au plus)", "Niches to look at, one per line (5 max)") + '</label><textarea id="reNiches" rows="4" placeholder="' +
    L("rideau dentelle cuisine\nbroche dorée vintage", "lace kitchen curtain\nvintage gold brooch") + '"></textarea>' +
    '<div class="ligne" style="margin-top:10px"><button class="principal" id="reGo">' + L("Chercher ces niches", "Search these niches") + '</button><button id="reAuto">' +
    L("Laisser l'agent choisir", "Let the agent choose") + '</button></div><p class="aide" id="reAide"></p></div><div id="re"><p class="vide">…</p></div>';
  $("#reGo").onclick = function () {
    var niches = $("#reNiches").value.split("\n").map(function (x) { return x.trim(); }).filter(Boolean);
    if (!niches.length) return toast(L("Écris au moins une niche, ou laisse l'agent choisir.", "Write at least one niche, or let the agent choose."));
    lancer(niches);
  };
  $("#reAuto").onclick = function () { lancer([]); };
  $("#re").addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b || !b.dataset.faire) return;
    b.disabled = true;
    api("POST", "/api/recherche/" + b.dataset.id + "/" + b.dataset.faire, {}).catch(function (er) { toast(er.message, 7000); }).then(function () { b.disabled = false; charger(); });
  });
  $("#re").addEventListener("change", function (e) { if (e.target.id === "reListe") { id = e.target.value; affiche = ""; charger(); } });
  charger();

  function lancer(niches) {
    if (!confirm(L("L'agent va ouvrir jusqu'à 25 pages dans Brave, avec ton compte Vinted. Il ne fait que lire, mais Vinted interdit les robots et peut bloquer ce compte. Lancer ?",
      "The agent will open up to 25 pages in Brave, with your Vinted account. It only reads, but Vinted forbids bots and may block this account. Start?"))) return;
    $("#reGo").disabled = $("#reAuto").disabled = true;
    api("POST", "/api/recherche", { niches: niches }).then(function (r) { id = String(r.id); $("#reNiches").value = ""; })
      .catch(function (e) { toast(e.message, 8000); }).then(function () { affiche = ""; charger(); });
  }
  function charger() {
    clearTimeout(minuteur);
    api("GET", "/api/recherche" + (id ? "?id=" + encodeURIComponent(id) : "")).then(function (r) {
      if (!$("#re")) return;
      var vue = JSON.stringify(r);
      if (vue !== affiche) { affiche = vue; rendre(r); }
      minuteur = setTimeout(charger, 3000);
    }).catch(function (e) {
      if (!$("#re")) return;
      if (!affiche) $("#re").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>";
      if (ETAT.role) minuteur = setTimeout(charger, 6000);
    });
  }

  function rendre(r) {
    var raison = !r.cle ? L("Remplis d'abord ta clé Claude dans Réglages.", "First fill in your Claude key in Settings.") :
      !r.pc.lie ? L("Relie d'abord ton PC dans l'onglet Test agent.", "First link your PC in the Agent test tab.") :
      !r.pc.en_ligne ? L("Ouvre le logiciel Agent Vinted sur ton PC et laisse-le ouvert.", "Open the Agent Vinted app on your PC and keep it open.") :
      !r.pc.a_jour ? L("Installe la dernière version du logiciel Agent Vinted : celle de ton PC ne sait pas encore chercher.", "Install the latest Agent Vinted app: the one on your PC can't search yet.") :
      r.occupe ? L("Un ordre est en cours sur ton PC.", "An order is running on your PC.") : !r.pc.pret ? r.pc.raison : "";
    $("#rePc").innerHTML = raison ? '<div class="alerte ' + (r.occupe ? "bleu" : "orange") + '">' + esc(raison) + "</div>" : "<p>" + L("PC prêt, sur le compte ", "PC ready, on account ") + "<b>" + esc(r.pc.compte) + "</b>.</p>";
    $("#reGo").disabled = $("#reAuto").disabled = !!raison;
    $("#reAide").textContent = L("« Laisser l'agent choisir » part de tes ventes des 30 derniers jours. L'IA s'arrête à ", "“Let the agent choose” starts from your last 30 days of sales. The AI stops at ") +
      r.plafond.toLocaleString(loc(), { minimumFractionDigits: 2 }) + L(" $ par recherche.", " $ per search.");
    var v = r.vue;
    if (!v) { $("#re").innerHTML = '<p class="vide">' + L("Aucune recherche pour l'instant.", "No search yet.") + "</p>"; return; }
    $("#re").innerHTML = suivi(r, v) + niches(v) + produits(v);
  }

  function suivi(r, v) {
    var e = ETATS[v.etat] || [v.etat, ""], tourne = v.etat === "attente" || v.etat === "en_cours";
    return '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Résultats", "Results") + '</h2><span class="badge b-' + e[1] + '">' + esc(e[0]) + "</span>" +
      (r.liste.length > 1 ? '<select id="reListe" style="width:auto;max-width:260px" aria-label="' + L("Recherche affichée", "Search shown") + '">' + r.liste.map(function (x) {
        return '<option value="' + x.id + '"' + (x.id === v.id ? " selected" : "") + ">" + new Date(x.cree * 1000).toLocaleDateString(loc(), { day: "numeric", month: "short" }) + " " + heure(x.cree) + " · " + esc(x.niches.join(", ").slice(0, 60)) + "</option>";
      }).join("") + "</select>" : "") + "</div><p>" + esc(v.message) + '</p><p class="aide">' + v.pages + " / " + v.pages_total + L(" pages lues", " pages read") + " · " +
      L("coût de l'IA : ", "AI cost: ") + v.cout.toLocaleString(loc(), { minimumFractionDigits: 3, maximumFractionDigits: 3 }) + " $</p>" +
      Object.keys(v.fermees).map(function (b) { return '<div class="alerte orange">' + esc(v.fermees[b]) + "</div>"; }).join("") +
      (tourne ? '<button class="petit danger fantome" data-faire="arreter" data-id="' + v.id + '">' + L("Arrêter", "Stop") + "</button>" :
        v.reste ? '<button class="petit" data-faire="reprendre" data-id="' + v.id + '">' + L("Reprendre où elle en était", "Resume where it stopped") + "</button>" : "") + "</div>";
  }
  function niches(v) {
    var lues = v.niches.filter(function (n) { return n.lue; }).sort(function (a, b) { return (b.favoris || 0) - (a.favoris || 0); });
    if (!lues.length) return "";
    return '<div class="carte"><h2 style="margin-top:0">' + L("Niches", "Niches") + '</h2><p class="aide">' +
      L("Favoris : moyenne des 10 annonces les plus aimées de la page. C'est l'intérêt des acheteurs, pas un nombre de ventes.", "Favourites: average of the page's 10 most liked listings. It shows buyers' interest, not sales.") +
      '</p><div class="tableau"><table><thead><tr><th>' + L("Niche", "Niche") + "</th><th>" + L("Favoris", "Favourites") + "</th><th>" + L("Prix médian", "Median price") + "</th><th>" + L("Annonces lues", "Listings read") + "</th></tr></thead><tbody>" +
      lues.map(function (n) {
        return "<tr><td><b>" + esc(n.nom) + "</b>" + (n.erreur ? '<div class="erreur">' + esc(n.erreur) + "</div>" : n.produits === 0 ? '<div class="aide">' + L("Aucun produit retenu", "No product kept") + "</div>" : "") + "</td><td>" +
          (n.favoris == null ? "–" : n.favoris) + "</td><td>" + (n.prix ? euros(n.prix) : "–") + "</td><td>" + (n.vues || 0) + "</td></tr>";
      }).join("") + "</tbody></table></div></div>";
  }
  function vignette(a, titre) {
    return '<a href="' + esc(a.lien) + '" target="_blank" rel="noopener noreferrer" title="' + esc(a.titre) + '" class="re-article">' +
      (a.image ? '<img src="' + esc(a.image) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : '<span class="vignette"></span>') + "<span>" + titre + "</span></a>";
  }
  function boutique(p, b) {
    var c = p.choix[b];
    if (c) return vignette(c, "<b>" + euros(c.prix) + "</b><br>" + (c.ressemblance === "identique" ? '<span class="ok">' + L("Semble identique", "Looks identical") + "</span>" : '<span class="aide">' + L("Proche", "Similar") + "</span>") +
      (c.vendus ? '<br><span class="aide">' + esc(c.vendus) + L(" vendus", " sold") + "</span>" : "")) + '<a class="bouton petit" href="#ajouter?lien=' + encodeURIComponent(c.lien) + '">' + L("Préparer l'annonce", "Prepare the listing") + "</a>";
    if (p.erreurs[b]) return '<span class="aide">' + esc(p.erreurs[b]) + "</span>";
    return '<span class="aide">' + (b in p.choix ? L("Rien de proche", "Nothing similar") : "–") + "</span>";
  }
  function produits(v) {
    if (!v.produits.length) return "";
    return '<div class="carte"><h2 style="margin-top:0">' + L("Produits repérés", "Products found") + '</h2><p class="aide">' +
      L("Marge estimée : prix Vinted, moins les cotisations, moins le prix le plus bas trouvé. Livraison, douane et emballage ne sont pas comptés. Compare toujours les photos avant d'acheter.",
        "Estimated margin: Vinted price, minus social charges, minus the lowest price found. Shipping, customs and packaging are not included. Always compare the photos before buying.") +
      '</p><div class="tableau"><table class="re-produits"><thead><tr><th>' + L("Produit sur Vinted", "Product on Vinted") + "</th><th>Shein</th><th>Temu</th><th>" + L("Marge estimée", "Estimated margin") + "</th></tr></thead><tbody>" +
      v.produits.map(function (p) {
        var a = p.vinted;
        return "<tr><td>" + vignette(a, "<b>" + esc(p.nom || a.titre) + "</b><br>" + euros(a.prix) + (a.favoris == null ? "" : " · " + a.favoris + L(" favoris", " favourites")) + '<br><span class="aide">' + esc(p.niche) + "</span>") + '</td><td data-l="Shein">' +
          boutique(p, "shein") + '</td><td data-l="Temu">' + boutique(p, "temu") + '</td><td data-l="' + L("Marge estimée", "Estimated margin") + '">' + (p.marge == null ? "–" : '<b class="' + (p.marge > 0 ? "ok" : "erreur") + '">' + euros(p.marge) + "</b>") + "</td></tr>";
      }).join("") + "</tbody></table></div></div>";
  }
}
