// Onglet « Articles » : ajouter un article sur d'autres comptes (serveur : vinted_auto/multicompte.py).
// Rien n'est publié ici : chaque compte coché reçoit une nouvelle annonce à préparer, qui suit le circuit normal.

// quoi : « annonces » (n° dans Vinted Auto) ou « en-ligne » (n° Vinted). Un 2e clic referme le panneau.
function panneauComptes(zone, quoi, id) {
  if ($(".ajout-comptes", zone)) { zone.innerHTML = ""; return; }
  var chemin = "/api/" + quoi + "/" + id + "/comptes";
  zone.innerHTML = '<div class="ajout-comptes carte"><p class="aide">' + L("Lecture des comptes…", "Reading accounts…") + "</p></div>";
  Promise.all([api("GET", chemin), chargerComptes()]).then(function (r) {
    if ($(".ajout-comptes", zone)) dessiner(r[0], r[1].filter(function (c) { return c.relie && c.actif; }));
  }).catch(function (e) { zone.innerHTML = ""; toast(e.message, 8000); });

  function pris(etat) {
    return { en_ligne: L("Déjà dessus", "Already there"), masquee: L("Déjà dessus (masquée)", "Already there (hidden)"), en_cours: L("Déjà en préparation", "Already in progress"),
      echec: L("Annonce en échec à relancer", "Failed listing to retry") }[etat] || L("Déjà dessus", "Already there");
  }
  function caseCompte(c, deja) {
    var etat = deja[c.id], off = etat || !c.publiable;
    return '<label class="compte-case' + (off ? " off" : "") + '" title="' + esc(etat ? "" : c.statut_detail || "") + '"><input type="checkbox" value="' + esc(c.id) + '"' + (off ? " disabled" : "") + ">" + avatar(c) +
      '<span class="etire">' + esc(c.login) + "<small>" + (etat ? pris(etat) : !c.publiable ? badgeCompte(c.statut) : c.chauffe && c.chauffe.actif ? etatChauffe(c) : L("Libre", "Free")) + "</small></span></label>";
  }
  function dessiner(d, comptes) {
    function rang(c) { return d.deja[c.id] ? 1 : c.publiable ? 0 : 2; }
    comptes.sort(function (a, b) { return rang(a) - rang(b) || (a.login || "").localeCompare(b.login || ""); });
    var libres = comptes.filter(function (c) { return rang(c) === 0; }).length;
    var base = d.a_choisir ? L("Tu choisiras la variante et les photos juste après, une seule fois pour tous les comptes cochés.", "You'll choose the variant and photos right after, once for all ticked accounts.") :
      L("Même article", "Same item") + (d.variante ? " (" + esc(d.variante) + ")" : "") + L(", avec un texte et des photos propres à chaque compte.", ", with its own text and photos on each account.");
    zone.innerHTML = '<div class="ajout-comptes carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Ajouter sur d'autres comptes", "Add to other accounts") + '</h2><button class="petit" data-fermer>' + L("Fermer", "Close") + "</button></div>" +
      '<p class="aide">' + base + (d.prix ? " " + L("Prix : ", "Price: ") + "<b>" + euros(d.prix) + "</b>." : "") + "</p>" +
      (d.photos.length ? '<p class="aide">' + L("Photos de référence choisies :", "Chosen reference photos:") + '</p><div class="photos-shein">' + d.photos.map(function (u) { return '<img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer">'; }).join("") + "</div>" : "") +
      (d.besoin_lien ? "<label>" + L("Lien Shein de cet article (Scalency ne le connaît pas)", "This item's Shein link (Scalency doesn't know it)") + '</label><input data-lien placeholder="https://fr.shein.com/…">' : "") +
      '<div class="comptes-choix" style="margin-top:12px">' + comptes.map(function (c) { return caseCompte(c, d.deja); }).join("") + "</div>" +
      (libres ? '<div class="ligne" style="margin-top:12px"><button class="principal" data-ok disabled></button><span class="aide">' + L("Rien ne part sur Vinted tout de suite.", "Nothing goes to Vinted right away.") + "</span></div>" :
        '<p class="aide" style="margin-top:12px">' + L("Aucun compte libre : l'article est déjà partout, ou les autres comptes ne peuvent pas publier.", "No free account: the item is already everywhere, or the other accounts can't publish.") + "</p>") + "</div>";
    $("[data-fermer]", zone).onclick = function () { zone.innerHTML = ""; };
    var ok = $("[data-ok]", zone), champ = $("[data-lien]", zone);
    if (!ok) return;
    function coches() { return $$(".compte-case input:checked", zone).map(function (c) { return c.value; }); }
    function maj() {
      var n = coches().length;
      ok.disabled = !n;
      ok.textContent = !n ? L("Coche un ou plusieurs comptes", "Tick one or more accounts") : L("Ajouter sur ", "Add to ") + n + (n > 1 ? L(" comptes", " accounts") : L(" compte", " account"));
    }
    $$(".compte-case input", zone).forEach(function (c) { c.onchange = function () { c.closest(".compte-case").classList.toggle("coche", c.checked); maj(); }; });
    ok.onclick = function () {
      var lien = champ ? champ.value.trim() : "";
      if (champ && !lien) { champ.focus(); return toast(L("Colle d'abord le lien Shein de l'article.", "First paste the item's Shein link.")); }
      ok.disabled = true;
      api("POST", chemin, { comptes: coches(), lien: lien }).then(function (r) {
        envoyerAExtension(r.produits);
        toast("✔ " + L(r.message, r.nombre + " listing(s) in progress."), 8000);
        zone.innerHTML = "";
        location.hash = "#article/" + r.annonce_id;
      }).catch(function (e) { toast(e.message, 8000); maj(); });
    };
    maj();
  }
}
