// Onglet « Articles », vue « Sur Vinted » : toutes les annonces des comptes actifs, à modifier ou à changer de prix.
// (serveur : vinted_auto/modifier.py)
var FV = { q: "", compte: "", etat: "", lien: "", tri: "recentes" }, NB_VUES = 60;

function vueArticles() { try { return localStorage.getItem("va_articles") || "ici"; } catch (e) { return "ici"; } }
function retenirVueArticles(v) { try { localStorage.setItem("va_articles", v === "vinted" || v === "verifier" ? v : "ici"); } catch (e) { /* rien */ } }
function basculeArticles(vue) {
  return '<div class="filtres bascule"><a class="bouton puce' + (vue === "ici" ? " actif" : "") + '" href="#articles?vue=ici">' + L("Créés dans Vinted Auto", "Made in Vinted Auto") + "</a>" +
    '<a class="bouton puce' + (vue === "vinted" ? " actif" : "") + '" href="#articles?vue=vinted">' + L("Sur Vinted", "On Vinted") + "</a>" +
    '<a class="bouton puce' + (vue === "verifier" ? " actif" : "") + '" href="#articles?vue=verifier">' + L("À vérifier", "To check") + "</a></div>";
}
function sansAccent(t) { return String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); }
function joursDepuis(ts) { return ts ? Math.max(0, Math.floor((Date.now() / 1000 - ts) / 86400)) : null; }
function texteEtatVinted(etat) { return etat === "en_ligne" ? L("En ligne", "Online") : etat === "supprimee" ? L("Plus sur Vinted", "No longer on Vinted") : L("Masquée", "Hidden"); }

function pageSurVinted(h) {
  if (h && h.q && h.q.q != null) FV.q = h.q.q;
  var lignes = [], comptes = [], montrees = NB_VUES;
  function option(v, t, choisi) { return '<option value="' + esc(v) + '"' + (v === choisi ? " selected" : "") + ">" + esc(t) + "</option>"; }
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Articles", "Items") + '</h1><p class="sous-titre">' + L("Toutes les annonces de tes comptes actifs. Clique sur une annonce pour la modifier, ou ajoute-la sur d'autres comptes.", "All the listings of your active accounts. Click a listing to edit it, or add it to other accounts.") + '</p></div><button id="relireV">' + L("Actualiser", "Refresh") + "</button></div>" +
    basculeArticles("vinted") +
    '<div class="filtres"><input id="rv" type="search" placeholder="' + L("Chercher un SKU, un titre ou un numéro", "Search a SKU, a title or a number") + '" value="' + esc(FV.q) + '">' +
    '<select id="cv"><option value="">' + L("Tous les comptes", "All accounts") + "</option></select>" +
    '<select id="ev">' + option("", L("En ligne et masquées", "Online and hidden"), FV.etat) + option("en_ligne", L("En ligne", "Online"), FV.etat) + option("masquee", L("Masquées", "Hidden"), FV.etat) + "</select>" +
    '<select id="lv">' + option("", L("Avec ou sans lien", "With or without link"), FV.lien) + option("avec", L("Lien Shein connu", "Shein link known"), FV.lien) + option("sans", L("Lien à coller", "Link to paste"), FV.lien) + "</select>" +
    '<select id="tv">' + option("recentes", L("Plus récentes", "Newest"), FV.tri) + option("anciennes", L("Plus anciennes", "Oldest"), FV.tri) + option("moins_vues", L("Moins de vues", "Fewest views"), FV.tri) + option("plus_vues", L("Plus de vues", "Most views"), FV.tri) + option("favoris", L("Plus de favoris", "Most favourites"), FV.tri) + option("prix_haut", L("Prix décroissant", "Highest price"), FV.tri) + option("prix_bas", L("Prix croissant", "Lowest price"), FV.tri) + "</select></div>" +
    '<p class="aide" id="infoV"></p><div class="liste" id="listeV"><p class="vide">…</p></div>';

  function choisies() {
    var mots = sansAccent(FV.q).split(/\s+/).filter(Boolean);
    var res = lignes.filter(function (l) {
      if (FV.compte && l.compte_id !== FV.compte) return false;
      if (FV.etat && l.etat !== FV.etat) return false;
      if (FV.lien && (FV.lien === "avec") !== !!l.lien) return false;
      return mots.every(function (m) { return l._t.indexOf(m) >= 0; });
    });
    var cle = { recentes: function (l) { return -l.publiee_le; }, anciennes: function (l) { return l.publiee_le; }, moins_vues: function (l) { return l.vues; }, plus_vues: function (l) { return -l.vues; },
      favoris: function (l) { return -l.favoris; }, prix_haut: function (l) { return -l.prix; }, prix_bas: function (l) { return l.prix; } }[FV.tri];
    return res.sort(function (a, b) { return cle(a) - cle(b); });
  }
  function ligne(l) {
    var j = joursDepuis(l.publiee_le);
    var enModif = l.modif && ["preparation", "validee"].indexOf(l.modif.etat) >= 0;
    return '<div class="produit sur-vinted" data-v="' + esc(l.id) + '">' + (l.photo ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div style="min-width:0"><div class="t">' + esc(l.titre) + '</div><div class="m"><b>' + euros(l.prix) + "</b> · " + esc(l.compte) + " · " + l.vues + L(" vues", " views") + " · " + l.favoris + L(" favoris", " favourites") + (j != null ? " · " + j + L(" j", " d") : "") + "</div>" +
      '<div class="m"><span class="badge ' + (l.etat === "en_ligne" ? "b-ok" : "") + '">' + texteEtatVinted(l.etat) + "</span> " + (l.sku ? '<span class="sku">' + esc(l.sku) + "</span>" : '<span class="aide">' + L("SKU inconnu", "SKU unknown") + "</span>") + (l.variante ? " · " + esc(l.variante) : "") +
      (enModif ? ' · <span class="badge b-modif">' + L("modification en cours", "edit in progress") + "</span>" : "") + '</div><div class="zone"></div></div>' +
      '<div class="ligne"><button class="petit principal" data-modifier="' + esc(l.id) + '">' + (enModif ? L("Reprendre", "Resume") : L("Modifier", "Edit")) + '</button><button class="petit" data-prix="' + esc(l.id) + '">' + L("Prix", "Price") + '</button><button class="petit" data-ajouter>' + L("Ajouter sur d'autres comptes", "Add to other accounts") + '</button></div><div class="zone large"></div></div>';
  }
  function dessiner() {
    if (!$("#listeV")) return;
    var res = choisies();
    $("#listeV").innerHTML = res.length ? res.slice(0, montrees).map(ligne).join("") + (res.length > montrees ? '<p style="text-align:center"><button id="suiteV">' + L("Afficher la suite", "Show more") + " (" + (res.length - montrees) + ")</button></p>" : "") :
      '<p class="vide">' + (lignes.length ? L("Aucune annonce ne correspond.", "No listing matches.") : L("Lecture de tes annonces dans Scalency…", "Reading your listings from Scalency…")) + "</p>";
    if ($("#suiteV")) $("#suiteV").onclick = function () { montrees += NB_VUES; dessiner(); };
    $$("#listeV .produit").forEach(function (el) {
      var vid = el.dataset.v, l = lignes.filter(function (x) { return x.id === vid; })[0], zone = $(".zone", el);
      var ouvrir = function () { ouvrirModification(vid, $("[data-modifier]", el), zone); };
      $("[data-modifier]", el).onclick = ouvrir;
      $("img, .vignette", el).onclick = ouvrir; $(".t", el).onclick = ouvrir;
      $("[data-prix]", el).onclick = function () { formulairePrix(l, zone, dessiner); };
      $("[data-ajouter]", el).onclick = function () { panneauComptes($(".zone.large", el), "en-ligne", vid); };
    });
  }
  var signature = "", enCours = false;
  function charger() {
    return api("GET", "/api/en-ligne").then(function (r) {
      if (!$("#listeV")) return;
      if (r.sans_cle) { $("#listeV").innerHTML = '<p class="vide">' + L("Ajoute d'abord la clé Scalency dans Réglages.", "First add the Scalency key in Settings.") + "</p>"; return; }
      enCours = r.en_cours;
      r.lignes.forEach(function (l) { l._t = sansAccent([l.sku, l.titre, l.id, l.anciens_numeros.join(" "), l.lien, l.compte].join(" ")); });
      comptes = r.comptes; lignes = r.lignes;
      var enLigneN = lignes.filter(function (l) { return l.etat === "en_ligne"; }).length;
      $("#infoV").innerHTML = lignes.length + L(" annonces sur ", " listings on ") + comptes.filter(function (c) { return c.lu; }).length + L(" comptes : ", " accounts: ") + enLigneN + L(" en ligne, ", " online, ") + (lignes.length - enLigneN) + L(" masquées (mode vacances, ou masquées par Vinted).", " hidden (holiday mode, or hidden by Vinted).") +
        (r.quand ? " " + L("Lu à ", "Read at ") + new Date(r.quand * 1000).toLocaleTimeString(loc(), { hour: "2-digit", minute: "2-digit" }) + "." : "") +
        (r.en_cours ? " <b>" + L("Lecture en cours", "Reading") + (r.progression ? " : " + esc(r.progression) : "") + "…</b>" : "") + (r.erreur ? ' <span class="erreur">' + esc(r.erreur) + "</span>" : "");
      $("#cv").innerHTML = '<option value="">' + L("Tous les comptes", "All accounts") + "</option>" + comptes.map(function (c) { return option(c.id, c.login + " (" + lignes.filter(function (l) { return l.compte_id === c.id; }).length + ")", FV.compte); }).join("");
      var s = JSON.stringify(lignes);
      if (s !== signature && !$("#listeV .zone input")) { signature = s; dessiner(); }
    }).catch(function (e) { if ($("#listeV")) $("#listeV").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  $("#rv").oninput = function () { FV.q = this.value; montrees = NB_VUES; dessiner(); };
  [["#cv", "compte"], ["#ev", "etat"], ["#lv", "lien"], ["#tv", "tri"]].forEach(function (x) { $(x[0]).onchange = function () { FV[x[1]] = this.value; montrees = NB_VUES; dessiner(); }; });
  $("#relireV").onclick = function () {
    api("POST", "/api/en-ligne/actualiser").then(function () { enCours = true; toast(L("Lecture de tes annonces en cours…", "Reading your listings…")); setTimeout(charger, 1500); }).catch(function (e) { toast(e.message, 6000); });
  };
  charger();
  var tic = 0;
  ETAT.minuteur = setInterval(function () { tic++; if (enCours || tic % 6 === 0) charger(); }, 5000);
}

// Change le prix de l'annonce en ligne `l`, dans `zone`.
function formulairePrix(l, zone, redessiner) {
  zone.innerHTML = '<div class="ligne" style="margin-top:8px"><input type="number" step="0.01" min="1" style="width:110px" value="' + l.prix + '"><button class="principal petit">' + L("Changer le prix sur Vinted", "Change the price on Vinted") + '</button><span class="aide">' + L("L'annonce garde ses vues et ses favoris.", "The listing keeps its views and favourites.") + "</span></div>";
  var champ = $("input", zone); champ.focus(); champ.select();
  $("button", zone).onclick = function () {
    var b = this, p = parseFloat(String(champ.value).replace(",", "."));
    if (!(p >= 1)) return toast(L("Indique un prix d'au moins 1 €.", "Enter a price of at least €1."));
    b.disabled = true;
    api("POST", "/api/en-ligne/" + l.id + "/prix", { prix: p }).then(function (r) { toast(L(r.message, "New price sent ✔"), 6000); l.prix = p; redessiner(); }).catch(function (e) { toast(e.message, 8000); b.disabled = false; });
  };
}

// Ouvre la modification d'une annonce. Lien Shein inconnu : on le demande dans `zone`.
function ouvrirModification(vid, bouton, zone, lien) {
  if (bouton) bouton.disabled = true;
  api("POST", "/api/en-ligne/" + vid + "/modifier", { lien: lien || "" }).then(function (r) {
    if (bouton) bouton.disabled = false;
    if (r.besoin_lien) {
      if (!zone) return toast(L("Le lien Shein de cette annonce est inconnu : ouvre-la depuis Articles › Sur Vinted.", "This listing's Shein link is unknown: open it from Items › On Vinted."), 7000);
      zone.innerHTML = '<p class="aide" style="margin-top:8px">' + L("Scalency ne connaît pas le lien Shein de cette annonce. Colle-le pour voir ses photos et ses variantes :", "Scalency doesn't know this listing's Shein link. Paste it to see its photos and variants:") + '</p><div class="ligne"><input class="etire" style="min-width:180px;width:auto" placeholder="https://fr.shein.com/…"><button class="principal petit">' + L("Continuer", "Continue") + "</button></div>";
      var champ = $("input", zone), ok = $("button", zone); champ.focus();
      ok.onclick = function () { if (champ.value.trim()) ouvrirModification(vid, ok, zone, champ.value.trim()); };
      champ.onkeydown = function (e) { if (e.key === "Enter") ok.click(); };
      return;
    }
    envoyerAExtension(r.produits);
    location.hash = "#article/" + r.annonce_id;
  }).catch(function (e) { toast(e.message, 8000); if (bouton) bouton.disabled = false; });
}

// En haut de la fiche : quelle annonce Vinted on est en train de modifier
function bandeauModif(a) {
  var m = a.modif, v = m.ancienne || {};
  var titre = { preparation: L("Modification de cette annonce", "Editing this listing"), validee: L("Remplacement en cours", "Replacement in progress"), suppression: L("Nouvelle annonce en ligne, suppression de l'ancienne", "New listing online, deleting the old one"),
    faite: L("Annonce remplacée ✔", "Listing replaced ✔"), gardee: L("Ancienne annonce gardée", "Old listing kept") }[m.etat] || "";
  return '<div class="carte modif"><div class="ligne" style="align-items:flex-start;gap:14px">' +
    '<div class="photos-shein">' + (v.photos || []).slice(0, 4).map(function (u) { return '<a href="' + esc(u) + '" target="_blank" rel="noopener"><img src="' + esc(u) + '" referrerpolicy="no-referrer"></a>'; }).join("") + "</div>" +
    '<div class="etire" style="min-width:220px;flex-basis:220px"><h2 style="margin:0 0 4px">' + titre + "</h2><p>" + esc(v.titre || "") + '</p><p class="aide">' + euros(v.prix) + " · " + (v.vues || 0) + L(" vues", " views") + " · " + (v.favoris || 0) + L(" favoris", " favourites") + " · " + texteEtatVinted(v.etat) + " · Vinted n°" + esc(m.vinted_id) + "</p>" +
    (m.info ? '<p class="aide"><b>' + esc(m.info) + "</b></p>" : m.etat === "preparation" ? '<p class="aide">' + L("Rien ne change sur Vinted tant que tu n'as pas cliqué sur « Remplacer sur Vinted ». Pour changer seulement le prix, utilise le bouton « Prix » de la liste : l'annonce garde ses vues.", "Nothing changes on Vinted until you click “Replace on Vinted”. To change only the price, use the “Price” button in the list: the listing keeps its views.") + "</p>" : "") +
    "</div></div></div>";
}
