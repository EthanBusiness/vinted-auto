// Onglet « Articles », vue « À vérifier » : les annonces du fichier Excel d'Ethan, à revoir une par une puis à valider.
// (serveur : vinted_auto/averifier.py) Valider ne change rien sur Vinted.
// Dans « Validées », un bouton remet d'un coup sur Vinted toutes les modifications préparées.
var FA = { voir: "reste", q: "", compte: "", categorie: "" };

function pageAVerifier() {
  var lignes = [], montrees = NB_VUES, enCours = false, envoi = false, signature = "";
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
      (l.depart ? '<div class="m"><span class="badge ' + (l.depart === "ouvrir" ? "b-modif" : "b-ok") + '">' + ({ prete: L("Prête à repartir", "Ready to go"), compte: L("Prête, compte bloqué pour l'instant", "Ready, account blocked for now"), partie: L("Déjà repartie ou en route", "Already sent or on its way") }[l.depart] || L("À ouvrir dans « Modifier »", "To open in “Edit”")) + "</span>" + (l.manque ? " " + esc(l.manque) : "") + "</div>" : "") +
      (l.info ? '<div class="m">' + esc(l.info) + "</div>" : "") + (l.note ? '<div class="m">' + esc(l.note) + "</div>" : "") + '<div class="zone"></div></div>' +
      '<div class="ligne">' + (a ? '<button class="petit" data-modifier>' + (enModif ? L("Reprendre", "Resume") : L("Modifier", "Edit")) + '</button>' + (a.etat === "supprimee" ? "" : '<button class="petit" data-prix>' + L("Prix", "Price") + "</button>") + '<button class="petit" data-ajouter>' + L("Ajouter sur d'autres comptes", "Add to other accounts") + "</button>" : "") +
      '<button class="petit' + (l.validee_le ? "" : " principal") + '" data-valider>' + (l.validee_le ? L("Remettre à vérifier", "Put back to check") : L("Valider", "Approve")) + '</button></div><div class="zone large"></div></div>';
  }
  function nb(etats) { return lignes.filter(function (l) { return l.validee_le && etats.indexOf(l.depart) >= 0; }).length; }
  function dessiner() {
    if (!$("#listeA")) return;
    var faites = lignes.filter(function (l) { return l.validee_le; }).length, res = choisies();
    $("#pucesA").innerHTML = [["reste", L("À vérifier", "To check"), lignes.length - faites], ["validees", L("Validées", "Approved"), faites], ["tout", L("Toutes", "All"), lignes.length]].map(function (x) {
      return '<button class="puce' + (FA.voir === x[0] ? " actif" : "") + '" data-voir="' + x[0] + '">' + x[1] + ' <span class="n">' + x[2] + "</span></button>";
    }).join("");
    $$("[data-voir]").forEach(function (b) { b.onclick = function () { FA.voir = b.dataset.voir; montrees = NB_VUES; dessiner(); }; });
    $("#toutA").innerHTML = FA.voir === "validees" && faites ? '<div class="ligne" style="margin:0 0 12px"><button class="principal" id="envoyerA"' + (envoi ? " disabled" : "") + ">" + (envoi ? L("Envoi en cours…", "Sending…") : L("Remettre les validées sur Vinted", "Put approved ones back on Vinted")) + '</button><span class="aide">' + nb(["prete", "compte"]) + L(" prêtes · ", " ready · ") + nb(["ouvrir"]) + L(" à ouvrir dans « Modifier » · ", " to open in “Edit” · ") + nb(["partie"]) + L(" déjà reparties", " already sent") + "</span></div>" : "";
    if ($("#envoyerA")) $("#envoyerA").onclick = toutEnvoyer;
    $("#listeA").innerHTML = res.length ? res.slice(0, montrees).map(ligne).join("") + (res.length > montrees ? '<p style="text-align:center"><button id="suiteA">' + L("Afficher la suite", "Show more") + " (" + (res.length - montrees) + ")</button></p>" : "") :
      '<p class="vide">' + (faites === lignes.length && FA.voir === "reste" ? L("Tout est vérifié ✔", "Everything is checked ✔") : L("Aucune annonce ne correspond.", "No listing matches.")) + "</p>";
    if ($("#suiteA")) $("#suiteA").onclick = function () { montrees += NB_VUES; dessiner(); };
    $$("#listeA .produit").forEach(function (el) {
      var l = lignes.filter(function (x) { return String(x.id) === el.dataset.a; })[0], a = l.annonce, zone = $(".zone", el);
      if (a) {
        var ouvrir = function () { ouvrirModification(a.id, $("[data-modifier]", el), zone); };
        $("[data-modifier]", el).onclick = ouvrir; $("img, .vignette", el).onclick = ouvrir; $(".t", el).onclick = ouvrir;
        if ($("[data-prix]", el)) $("[data-prix]", el).onclick = function () { formulairePrix(a, zone, dessiner); };
        $("[data-ajouter]", el).onclick = function () { panneauComptes($(".zone.large", el), "en-ligne", a.id); };
      }
      $("[data-valider]", el).onclick = function () {
        var b = this, validee = !l.validee_le; b.disabled = true;
        api("POST", "/api/a-verifier/" + l.id + "/valider", { validee: validee }).then(function () { l.validee_le = validee ? Date.now() / 1000 : 0; l.depart = ""; signature = ""; dessiner(); charger(); }).catch(function (e) { toast(e.message, 6000); b.disabled = false; });
      };
    });
  }
  function toutEnvoyer() {
    var b = this, texte = b.textContent; b.disabled = true; b.textContent = L("Vérification des comptes…", "Checking the accounts…");
    function fini() { b.disabled = false; b.textContent = texte; }
    api("GET", "/api/a-verifier/envoi").then(function (p) {
      var raisons = {}; p.bloquees.forEach(function (x) { var c = x.compte + " : " + x.raison; raisons[c] = (raisons[c] || 0) + 1; });
      var reste = Object.keys(raisons).map(function (c) { return "- " + raisons[c] + " × " + c; }).slice(0, 12).join("\n");
      var bilan = (p.bloquees.length ? "\n\n" + p.bloquees.length + L(" pas prête(s), elles restent ici :\n", " not ready, they stay here:\n") + reste : "") +
        (p.parties ? "\n\n" + p.parties + L(" déjà reparties ou en route : elles ne partent pas deux fois.", " already sent or on their way: they never go twice.") : "");
      fini();
      if (!p.remplacer.length) return alert(L("Rien à envoyer pour l'instant.", "Nothing to send for now.") + bilan);
      if (!confirm(L("Remettre les annonces validées sur Vinted ?", "Put the approved listings back on Vinted?") + "\n" +
        "\n" + p.remplacer.length + L(" nouvelle(s) annonce(s), modifiées ou non. L'ancienne est supprimée ensuite si elle est encore sur Vinted. Vues et favoris sont perdus.", " new listing(s), edited or not. The old one is then deleted if it is still on Vinted. Views and favourites are lost.") +
        (p.vacances.length ? "\n\n" + L("Vérifie que le mode vacances est bien coupé sur : ", "Check that holiday mode is off on: ") + p.vacances.join(", ") + L(". Scalency n'a pas encore relu ces comptes.", ". Scalency has not read these accounts again yet.") : "") + bilan)) return;
      b.disabled = true;
      return api("POST", "/api/a-verifier/envoi", { ids: p.remplacer.map(function (x) { return x.id; }) }).then(function () {
        toast(L("C'est parti. Les annonces partent peu à peu, compte par compte.", "On its way. Listings go out gradually, account by account."), 7000); enCours = true; charger();
      });
    }).catch(function (e) { toast(e.message, 9000); fini(); });
  }
  function cadre() {
    if (!lignes.length) {
      $("#corpsA").innerHTML = '<p class="vide">' + L("Importe ton fichier Excel d'annonces à garder (colonnes Compte et Article) : la liste s'affiche ici.", "Import your Excel file of listings to keep (Compte and Article columns): the list shows up here.") + "</p>";
      return;
    }
    if ($("#listeA")) return;
    $("#corpsA").innerHTML = '<div class="filtres"><span id="pucesA" class="filtres" style="margin:0"></span><input id="ra" type="search" placeholder="' + L("Chercher un SKU ou un titre", "Search a SKU or a title") + '" value="' + esc(FA.q) + '">' +
      liste("compteA", "compte", L("Tous les comptes", "All accounts")) + liste("categorieA", "categorie", L("Toutes les catégories", "All categories")) + '</div><p class="aide" id="infoA"></p><div id="toutA"></div><div class="liste" id="listeA"></div>';
    $("#ra").oninput = function () { FA.q = this.value; montrees = NB_VUES; dessiner(); };
    [["#compteA", "compte"], ["#categorieA", "categorie"]].forEach(function (x) { $(x[0]).onchange = function () { FA[x[1]] = this.value; montrees = NB_VUES; dessiner(); }; });
  }
  function charger() {
    return api("GET", "/api/a-verifier").then(function (r) {
      if (!$("#corpsA")) return;
      if (r.sans_cle) { $("#corpsA").innerHTML = '<p class="vide">' + L("Ajoute d'abord la clé Scalency dans Réglages.", "First add the Scalency key in Settings.") + "</p>"; return; }
      enCours = r.en_cours || r.envoi; envoi = r.envoi;
      var s = JSON.stringify([r.lignes, envoi]);
      if (s !== signature && !$("#listeA .zone input")) {
        signature = s; lignes = r.lignes;
        lignes.forEach(function (l) { l._t = sansAccent([l.titre, l.sku, l.compte, l.annonce ? [l.annonce.titre, l.annonce.sku, l.annonce.id].join(" ") : ""].join(" ")); });
        cadre(); dessiner();
      }
      if ($("#infoA")) $("#infoA").innerHTML = L("Valider coche l'annonce ici, rien ne part sur Vinted.", "Approving only ticks the listing here, nothing is sent to Vinted.") +
        " " + L("Copies gardées ici : ", "Copies kept here: ") + L("photos de ", "photos of ") + r.copies.validees.photos + L(" validées sur ", " approved out of ") + r.copies.validees.total + ", " + r.copies.photos + L(" annonces sur ", " listings out of ") + r.copies.total + L(" en tout.", " in all.") +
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
