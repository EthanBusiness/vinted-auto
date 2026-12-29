// Onglet « Articles », vue « À vérifier » : les annonces du fichier Excel d'Ethan, à revoir une par une puis à valider.
// (serveur : vinted_auto/averifier.py) Valider ne change rien sur Vinted.
var FA = { voir: "reste", q: "", compte: "", categorie: "" };

function pageAVerifier() {
  var lignes = [], montrees = NB_VUES, enCours = false, signature = "";
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Articles", "Items") + '</h1><p class="sous-titre">' + L("Les annonces que tu gardes. Clique sur une annonce pour la modifier, puis valide-la quand elle est bonne.", "The listings you keep. Click one to edit it, then approve it when it's good.") + '</p></div><label class="bouton" for="fichierA" tabindex="0">' + L("Importer un fichier Excel", "Import an Excel file") + '</label><input type="file" id="fichierA" accept=".xlsx" hidden></div>' +
    basculeArticles("verifier") + '<div id="corpsA"><p class="vide">…</p></div>';

  function etatDe(l) { return l.validee_le ? "validees" : "reste"; }
  function choisies() {
    var mots = sansAccent(FA.q).split(/\s+/).filter(Boolean);
    return lignes.filter(function (l) {
      return (FA.voir === "tout" || etatDe(l) === FA.voir) && (!FA.compte || l.compte === FA.compte) && (!FA.categorie || l.categorie === FA.categorie) &&
        mots.every(function (m) { return l._t.indexOf(m) >= 0; });
    });
  }
  function valeurs(champ) { return lignes.map(function (l) { return l[champ]; }).filter(function (v, i, t) { return v && t.indexOf(v) === i; }); }
  function liste(id, champ, tous) {
    return '<select id="' + id + '"><option value="">' + tous + "</option>" + valeurs(champ).map(function (v) { return '<option value="' + esc(v) + '"' + (v === FA[champ] ? " selected" : "") + ">" + esc(v) + "</option>"; }).join("") + "</select>";
  }
  function souci(l) {
    return { lecture: L("Lecture du compte dans Scalency…", "Reading the account in Scalency…"), partie: L("Plus sur Vinted (vendue ou supprimée)", "No longer on Vinted (sold or deleted)"),
      introuvable: L("Pas retrouvée sur ce compte", "Not found on this account"), compte_inactif: L("Compte banni, éteint ou plus relié", "Account banned, off or unlinked"), compte_inconnu: L("Compte inconnu", "Unknown account") }[l.souci] || "";
  }
  function ligne(l) {
    var a = l.annonce, v = a || l, enModif = a && a.modif && ["preparation", "validee"].indexOf(a.modif.etat) >= 0;
    return '<div class="produit sur-vinted' + (a ? "" : " sans-annonce") + '" data-a="' + l.id + '">' + (a && a.photo ? '<img src="' + esc(a.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div style="min-width:0"><div class="t">' + esc(v.titre) + '</div><div class="m"><b>' + euros(v.prix) + "</b> · " + esc(l.compte) + " · " + v.vues + L(" vues", " views") + " · " + v.favoris + L(" favoris", " favourites") + "</div>" +
      '<div class="m">' + (l.validee_le ? '<span class="badge b-ok">' + L("Validée", "Approved") + "</span> " : "") + (l.categorie ? '<span class="badge">' + esc(l.categorie) + "</span> " : "") + (v.sku ? '<span class="sku">' + esc(v.sku) + "</span>" : '<span class="aide">' + L("SKU inconnu", "SKU unknown") + "</span>") +
      (enModif ? ' · <span class="badge b-modif">' + L("modification en cours", "edit in progress") + "</span>" : "") + (l.souci ? ' · <span class="badge b-modif">' + souci(l) + "</span>" : "") + "</div>" +
      (l.note ? '<div class="m">' + esc(l.note) + "</div>" : "") + '<div class="zone"></div></div>' +
      '<div class="ligne">' + (a ? '<button class="petit" data-modifier>' + (enModif ? L("Reprendre", "Resume") : L("Modifier", "Edit")) + '</button><button class="petit" data-prix>' + L("Prix", "Price") + "</button>" : "") +
      '<button class="petit' + (l.validee_le ? "" : " principal") + '" data-valider>' + (l.validee_le ? L("Remettre à vérifier", "Put back to check") : L("Valider", "Approve")) + "</button></div></div>";
  }
  function dessiner() {
    if (!$("#listeA")) return;
    var faites = lignes.filter(function (l) { return l.validee_le; }).length, res = choisies();
    $("#pucesA").innerHTML = [["reste", L("À vérifier", "To check"), lignes.length - faites], ["validees", L("Validées", "Approved"), faites], ["tout", L("Toutes", "All"), lignes.length]].map(function (x) {
      return '<button class="puce' + (FA.voir === x[0] ? " actif" : "") + '" data-voir="' + x[0] + '">' + x[1] + ' <span class="n">' + x[2] + "</span></button>";
    }).join("");
    $$("[data-voir]").forEach(function (b) { b.onclick = function () { FA.voir = b.dataset.voir; montrees = NB_VUES; dessiner(); }; });
    $("#listeA").innerHTML = res.length ? res.slice(0, montrees).map(ligne).join("") + (res.length > montrees ? '<p style="text-align:center"><button id="suiteA">' + L("Afficher la suite", "Show more") + " (" + (res.length - montrees) + ")</button></p>" : "") :
      '<p class="vide">' + (faites === lignes.length && FA.voir === "reste" ? L("Tout est vérifié ✔", "Everything is checked ✔") : L("Aucune annonce ne correspond.", "No listing matches.")) + "</p>";
    if ($("#suiteA")) $("#suiteA").onclick = function () { montrees += NB_VUES; dessiner(); };
    $$("#listeA .produit").forEach(function (el) {
      var l = lignes.filter(function (x) { return String(x.id) === el.dataset.a; })[0], a = l.annonce, zone = $(".zone", el);
      if (a) {
        var ouvrir = function () { ouvrirModification(a.id, $("[data-modifier]", el), zone); };
        $("[data-modifier]", el).onclick = ouvrir; $("img, .vignette", el).onclick = ouvrir; $(".t", el).onclick = ouvrir;
        $("[data-prix]", el).onclick = function () { formulairePrix(a, zone, dessiner); };
      }
      $("[data-valider]", el).onclick = function () {
        var b = this, validee = !l.validee_le; b.disabled = true;
        api("POST", "/api/a-verifier/" + l.id + "/valider", { validee: validee }).then(function () { l.validee_le = validee ? Date.now() / 1000 : 0; signature = ""; dessiner(); }).catch(function (e) { toast(e.message, 6000); b.disabled = false; });
      };
    });
  }
  function cadre() {
    if (!lignes.length) {
      $("#corpsA").innerHTML = '<p class="vide">' + L("Importe ton fichier Excel d'annonces à garder (colonnes Compte et Article) : la liste s'affiche ici.", "Import your Excel file of listings to keep (Compte and Article columns): the list shows up here.") + "</p>";
      return;
    }
    if ($("#listeA")) return;
    $("#corpsA").innerHTML = '<div class="filtres"><span id="pucesA" class="filtres" style="margin:0"></span><input id="ra" type="search" placeholder="' + L("Chercher un SKU ou un titre", "Search a SKU or a title") + '" value="' + esc(FA.q) + '">' +
      liste("compteA", "compte", L("Tous les comptes", "All accounts")) + liste("categorieA", "categorie", L("Toutes les catégories", "All categories")) + '</div><p class="aide" id="infoA"></p><div class="liste" id="listeA"></div>';
    $("#ra").oninput = function () { FA.q = this.value; montrees = NB_VUES; dessiner(); };
    [["#compteA", "compte"], ["#categorieA", "categorie"]].forEach(function (x) { $(x[0]).onchange = function () { FA[x[1]] = this.value; montrees = NB_VUES; dessiner(); }; });
  }
  function charger() {
    return api("GET", "/api/a-verifier").then(function (r) {
      if (!$("#corpsA")) return;
      if (r.sans_cle) { $("#corpsA").innerHTML = '<p class="vide">' + L("Ajoute d'abord la clé Scalency dans Réglages.", "First add the Scalency key in Settings.") + "</p>"; return; }
      enCours = r.en_cours;
      var s = JSON.stringify(r.lignes);
      if (s !== signature && !$("#listeA .zone input")) {
        signature = s; lignes = r.lignes;
        lignes.forEach(function (l) { l._t = sansAccent([l.titre, l.sku, l.compte, l.annonce ? [l.annonce.titre, l.annonce.sku, l.annonce.id].join(" ") : ""].join(" ")); });
        cadre(); dessiner();
      }
      if ($("#infoA")) $("#infoA").innerHTML = L("Valider coche l'annonce ici, rien ne part sur Vinted.", "Approving only ticks the listing here, nothing is sent to Vinted.") +
        (r.en_cours ? " <b>" + L("Lecture en cours", "Reading") + (r.progression ? " : " + esc(r.progression) : "") + "…</b>" : "") + (r.erreur ? ' <span class="erreur">' + esc(r.erreur) + "</span>" : "");
    }).catch(function (e) { if ($("#corpsA") && !lignes.length) $("#corpsA").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  $("#fichierA").onchange = function () {
    var champ = this, f = champ.files[0]; if (!f) return;
    api("POST", "/api/a-verifier/importer", undefined, f).then(function (r) {
      toast(r.ajoutees + L(" annonces ajoutées", " listings added") + (r.deja ? ", " + r.deja + L(" déjà dans la liste", " already in the list") : "") + ".", 6000);
      if ($("#corpsA")) { $("#corpsA").innerHTML = ""; signature = ""; charger(); }
    }).catch(function (e) { toast(e.message, 8000); }).then(function () { champ.value = ""; });
  };
  charger();
  var tic = 0;
  ETAT.minuteur = setInterval(function () { tic++; if (enCours || tic % 6 === 0) charger(); }, 5000);
}
