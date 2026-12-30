/* Vinted Auto : onglet « Vérification ». Une annonce à la fois : à gauche l'annonce Vinted telle qu'elle sera publiée,
   à droite la fiche Shein, avec sous l'annonce les fonds choisis pour le compte. Gros boutons + clavier :
   Entrée = valider, R = refaire par l'IA, M = refaire moi-même, S = signaler à Ethan, → = passer.
   Un clic sur le titre, le prix, la taille, les couleurs, la catégorie ou la description permet de les changer sur place. */
"use strict";

var VF = { ids: [], i: 0, passees: {}, carte: null, file: null, panneau: "", edit: null, envoi: null };

function pageVerification(h) {
  VF.i = 0; VF.panneau = ""; VF.carte = null; VF.edit = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Vérification", "Checking") + '</h1><p class="sous-titre" id="vfSous">…</p></div>' +
    '<button id="vfMaj">' + L("Actualiser", "Refresh") + '</button></div><div id="vfHaut"></div><div id="vf"><p class="vide">…</p></div>';
  $("#vfMaj").onclick = function () { VF.passees = {}; chargerFile(); };
  if (h && h.id) { ouvrirMoiMeme(+h.id); chargerFile(true); return; }
  chargerFile();
}

function vfLibre() { return !!$("#vf"); }

function chargerFile(sansCarte) {
  return api("GET", "/api/verification").then(function (r) {
    if (!vfLibre()) return;
    VF.file = r;
    VF.ids = r.ids.filter(function (i) { return !VF.passees[i]; });
    if (!VF.ids.length && r.ids.length) { VF.passees = {}; VF.ids = r.ids.slice(); }
    var f = r.fait || {};
    $("#vfSous").textContent = r.total + L(" annonce(s) à vérifier", " listing(s) to check") + " · " + (f.verifiees || 0) + L(" validée(s) par toi aujourd'hui", " approved by you today");
    var haut = "";
    if (r.a_la_main.length) {
      haut += '<div class="alerte orange">' + L("Photos à faire toi-même : ", "Photos to make yourself: ") + r.a_la_main.map(function (a) {
        return '<a href="#verification/' + a.id + '">' + esc(a.titre || ("#" + a.id)) + "</a>";
      }).join(" · ") + "</div>";
    }
    $("#vfHaut").innerHTML = haut;
    if (sansCarte) return;
    if (!r.verification_active) {
      $("#vf").innerHTML = '<p class="vide">' + L("La vérification est coupée dans Réglages : les annonces partent sans être vérifiées.", "Checking is turned off in Settings: listings go out without being checked.") + "</p>";
      return;
    }
    if (!VF.ids.length) {
      $("#vf").innerHTML = '<p class="vide">' + L("Tout est vérifié ! ", "All checked! ") +
        (r.photos_en_preparation ? r.photos_en_preparation + L(" annonce(s) attendent encore leurs photos : elles arriveront ici.", " listing(s) still waiting for photos: they will come here.") : "") + "</p>";
      setTimeout(function () { if (vfLibre() && !VF.panneau) chargerFile(); }, 20000);
      return;
    }
    afficher(VF.ids[0]);
  }).catch(function (e) { if (vfLibre()) $("#vf").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}

function afficher(id) {
  VF.panneau = ""; VF.edit = null;
  api("GET", "/api/verification/" + id).then(function (a) {
    if (!vfLibre()) return;
    VF.carte = a;
    rendreCarte();
    window.scrollTo(0, 0);
  }).catch(function (e) { toast(e.message, 6000); });
}

function pastilleVariante(a) {
  if (!a.variante) return "";
  return '<div class="vf-variante">' + L("Variante vendue : ", "Variant sold: ") + "<b>" + esc(a.variante) + "</b>" +
    (a.variante_auto ? '<span class="vf-auto">' + L("choisie toute seule : vérifie que c'est bien celle des photos", "chosen automatically: check it matches the photos") + "</span>" : "") + "</div>";
}

// Les fonds choisis pour le compte : pour voir si les photos ont bien été prises dedans
function fondsCompte(a) {
  var f = a.fonds || [];
  if (!f.length) return '<p class="aide vf-fonds-vide">' + L("Ce compte n'a pas de fond choisi.", "This account has no background chosen.") + "</p>";
  return '<div class="vf-fonds"><b>' + L("Fond du compte", "Account background") + '</b><div class="vf-fonds-liste">' + f.map(function (x) {
    return '<figure class="' + (x.utilise ? "utilise" : "") + '"><img src="' + img(x.fichier) + '" data-zoom="' + img(x.fichier) + '"><figcaption>' +
      esc(L(x.fr, x.en)) + (x.utilise ? " · <b>" + L("celui de cette annonce", "used for this listing") + "</b>" : "") + "</figcaption></figure>";
  }).join("") + "</div></div>";
}

// Ce qui se change d'un clic (l'accès limité voit la même chose, sans pouvoir cliquer)
function champ(nom, contenu, classe) {
  if (!pleinAcces()) return '<span class="' + (classe || "") + '">' + contenu + "</span>";
  return '<span class="vf-champ ' + (classe || "") + '" data-champ="' + nom + '" role="button" tabindex="0" title="' + esc(L("Cliquer pour modifier", "Click to edit")) + '">' + contenu + "</span>";
}

// Les photos qui partent, dans l'ordre (la 1re est la couverture) : ✕ retire, ‹ › ou glisser change l'ordre
function photosVinted(a) {
  var n = a.photos.length;
  function bouton(quoi, cle, signe, fr, en) {
    return '<button class="vf-ph-' + quoi + '" data-ph="' + quoi + '" data-cle="' + cle + '" title="' + esc(L(fr, en)) + '" aria-label="' + esc(L(fr, en)) + '">' + signe + "</button>";
  }
  return '<div class="vf-photos">' + a.photos.map(function (p, i) {
    return '<div class="vf-ph" draggable="' + (n > 1) + '" data-cle="' + p.cle + '"><img draggable="false" src="' + img(p.fichier) + '" data-zoom="' + img(p.fichier) + '"><span class="vf-ph-no">' + (i + 1) + "</span>" +
      (n > 1 ? bouton("retirer", p.cle, "✕", "Retirer cette photo", "Remove this photo") : "") +
      (i > 0 ? bouton("avant", p.cle, "‹", "Mettre avant", "Move earlier") : "") +
      (i < n - 1 ? bouton("apres", p.cle, "›", "Mettre après", "Move later") : "") + "</div>";
  }).join("") + "</div>" +
    (a.photos_retirees.length ? '<div class="vf-retirees"><span class="aide">' + L("Ne part pas :", "Not sent:") + "</span>" + a.photos_retirees.map(function (p) {
      return '<img src="' + img(p.fichier) + '" data-zoom="' + img(p.fichier) + '"><button class="petit" data-ph="remettre" data-cle="' + p.cle + '">' + L("Remettre", "Put back") + "</button>";
    }).join("") + "</div>" : "");
}

function brancherPhotosVinted(col) {
  function deplacer(cle, vers) { changerPhotos(function (o) { var i = o.indexOf(cle); if (i < 0) return null; o.splice(i, 1); o.splice(vers(i), 0, cle); return o; }); }
  $$("[data-ph]", col).forEach(function (b) {
    var cle = b.dataset.cle;
    b.onkeydown = function (e) { if (e.key === "Enter") e.stopPropagation(); };      // Entrée appuie sur ce bouton, ne valide pas l'annonce
    b.onclick = function () {
      if (b.dataset.ph === "retirer") changerPhotos(function (o) { return o.length > 1 ? o.filter(function (k) { return k !== cle; }) : null; });
      else if (b.dataset.ph === "remettre") changerPhotos(function (o) { return o.indexOf(cle) < 0 ? o.concat(cle) : null; });
      else deplacer(cle, function (i) { return Math.max(0, i + (b.dataset.ph === "avant" ? -1 : 1)); });
    };
  });
  var prise = "";
  $$(".vf-ph", col).forEach(function (t) {
    t.ondragstart = function (e) { prise = t.dataset.cle; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", prise); };
    t.ondragend = function () { prise = ""; VF_APPUI = false; };
    t.ondragover = function (e) { if (prise) { e.preventDefault(); t.classList.toggle("vise", prise !== t.dataset.cle); } };
    t.ondragleave = function () { t.classList.remove("vise"); };
    t.ondrop = function (e) {
      e.preventDefault(); t.classList.remove("vise");
      var cle = prise, place = $$(".vf-ph", col).indexOf(t);
      if (cle && cle !== t.dataset.cle) deplacer(cle, function () { return place; });
    };
  });
}

// « Valider » attend la fin de l'enregistrement (VF.envoi) : l'annonce ne part jamais avec les anciennes photos
function changerPhotos(calcul) {
  var id = VF.carte && VF.carte.id;
  enregistrerChamp().then(function (ok) {
    if (!ok || !vfLibre() || !VF.carte || VF.carte.id !== id) return;
    if (VF.envoi) return changerPhotos(calcul);
    var ordre = calcul(VF.carte.photos.map(function (p) { return p.cle; }));
    if (!ordre) return;
    VF.envoi = api("POST", "/api/verif/" + id + "/photos", { ordre: ordre }).then(function (n) {
      return apresClic().then(function () {
        VF.envoi = null;
        if (vfLibre() && VF.carte && VF.carte.id === id) { VF.carte = n; rendreColonne(); }
        return true;
      });
    }).catch(function (e) { VF.envoi = null; toast(L("Pas enregistré : ", "Not saved: ") + e.message, 7000); return false; });
  });
}

function colonneVinted(a) {
  var infosV = [];
  var manque = function (nom, fr, en) { if (pleinAcces()) infosV.push(champ(nom, "+ " + L(fr, en), "aide")); };
  if (a.prix) infosV.push(champ("prix", "<b>" + euros(a.prix) + "</b>")); else manque("prix", "prix", "price");
  var tailles = (a.tailles || []).length > 0, texteTaille = L("Taille ", "Size ") + "<b>" + esc(a.taille) + "</b>";
  if (a.taille) infosV.push(tailles ? champ("taille", texteTaille) : texteTaille); else if (tailles && a.taille_requise) manque("taille", "taille", "size");
  if (a.couleurs && a.couleurs.length) infosV.push(champ("couleurs", esc(a.couleurs.join(", ")))); else manque("couleurs", "couleurs", "colours");
  if (a.catalogue) infosV.push(champ("categorie", esc(a.catalogue))); else manque("categorie", "catégorie", "category");
  return "<h2>" + L("Annonce Vinted", "Vinted listing") + ' <span class="aide">' + L("(ce qui sera publié)", "(what will be published)") + "</span></h2>" +
    photosVinted(a) + fondsCompte(a) +
    '<h3 class="vf-titre">' + champ("titre", esc(a.titre), "vf-bloc") + "</h3>" + pastilleVariante(a) +
    '<p class="m">' + infosV.join(" · ") + '</p><div id="vfEditeur"></div>' +
    (a.mesures ? '<p class="aide">' + esc(a.mesures) + "</p>" : "") +
    champ("description", esc(a.description || ""), "vf-desc vf-bloc");
}

function rendreColonne() {
  var col = $("#vfVinted"); if (!col) return;
  col.innerHTML = colonneVinted(VF.carte);
  brancherZoom(col);
  brancherPhotosVinted(col);
  $$("[data-champ]", col).forEach(function (c) {
    c.onclick = function () { ouvrirChamp(c.dataset.champ); };
    c.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); if (!e.repeat) ouvrirChamp(c.dataset.champ); } };
  });
}

function brancherZoom(ou) { $$("[data-zoom]", ou).forEach(function (im) { im.onclick = function () { vfZoom(im.dataset.zoom); }; }); }

// Un seul champ ouvert à la fois : ouvrir le suivant enregistre d'abord celui d'avant
function ouvrirChamp(nom) {
  var id = VF.carte && VF.carte.id;
  enregistrerChamp().then(function (ok) {
    if (!ok || !vfLibre() || !VF.carte || VF.carte.id !== id) return;
    var zone = $('#vfVinted [data-champ="' + nom + '"]');
    if (zone) EDITEURS[nom](VF.carte, zone);
  });
}

function erreurChamp(fr, en) { return new Error(L(fr, en) + L(" (Échap pour annuler)", " (Esc to cancel)")); }

// Champ écrit à la place du texte : Entrée ou un clic ailleurs enregistre, Échap annule (dans la description, Entrée va à la ligne)
function editeurTexte(zone, el, lire) {
  var h = zone.offsetHeight;
  zone.replaceWith(el);
  if (el.tagName === "TEXTAREA") el.style.height = Math.max(h, 140) + "px";
  VF.edit = { el: el, lire: lire };
  el.onkeydown = function (e) {
    if (e.key === "Enter" && !e.isComposing && (el.tagName !== "TEXTAREA" || e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopPropagation(); if (!e.repeat) enregistrerChamp(); }
  };
  el.onblur = function () { if (VF.edit && VF.edit.el === el && document.hasFocus()) enregistrerChamp(); };
  el.focus({ preventScroll: true });
  el.scrollIntoView({ block: "nearest" });
}

function saisie(type, classe, valeur) {
  var el = document.createElement(type);
  el.className = classe; el.value = valeur;
  return el;
}

// Éditeur ouvert sous la ligne prix · taille · couleurs · catégorie
function editeurBloc(html, lire) {
  var el = $("#vfEditeur");
  el.className = "vf-editeur"; el.innerHTML = html + '<div class="ligne" style="margin-top:8px"><button class="principal petit" id="vfChampOk">' + L("Enregistrer", "Save") + '</button><button class="petit fantome" id="vfChampNon">' + L("Annuler", "Cancel") + "</button></div>";
  VF.edit = { el: el, lire: lire };
  $("#vfChampOk").onclick = enregistrerChamp;
  $("#vfChampNon").onclick = annulerChamp;
  el.scrollIntoView({ block: "nearest" });
  return el;
}

var EDITEURS = {
  titre: function (a, zone) {
    var el = saisie("input", "vf-saisie", a.titre); el.maxLength = 100;
    editeurTexte(zone, el, function () {
      var t = el.value.trim();
      if (t === a.titre) return null;
      if (t.length < 5) throw erreurChamp("Le titre est trop court.", "The title is too short.");
      return { titre: t };
    });
  },
  description: function (a, zone) {
    var el = saisie("textarea", "vf-desc vf-saisie", a.description || ""); el.maxLength = 2000;
    var avant = el.value;
    editeurTexte(zone, el, function () {
      if (el.value === avant) return null;
      if (el.value.trim().length < 5) throw erreurChamp("La description est trop courte.", "The description is too short.");
      return { description: el.value.trim() };
    });
  },
  prix: function (a, zone) {
    var el = saisie("input", "vf-saisie vf-prix", a.prix ? String(a.prix).replace(".", LANGUE === "fr" ? "," : ".") : ""); el.inputMode = "decimal";
    editeurTexte(zone, el, function () {
      var t = el.value.replace(/[\s€]/g, "").replace(",", "."), p = Math.round(Number(t) * 100) / 100;
      if (!/^\d+(\.\d*)?$/.test(t) || p < 1) throw erreurChamp("Indique un prix d'au moins 1 €.", "Enter a price of at least €1.");
      return p === a.prix ? null : { prix: p };
    });
    el.select();
  },
  taille: function (a) {
    var variantes = a.tailles_variantes || [];
    var bloc = editeurBloc("<b>" + L("Taille", "Size") + '</b><select id="vfTaille">' + (a.tailles.indexOf(a.taille) < 0 ? '<option value="">' + esc(a.taille || "—") + "</option>" : "") +
      a.tailles.map(function (t) { return '<option value="' + esc(t) + '"' + (t === a.taille ? " selected" : "") + ">" + esc(t) + "</option>"; }).join("") + "</select>" +
      '<p class="aide">' + L("Le titre et la description sont réécrits avec cette taille et ses mesures : change la taille avant de corriger le texte.", "The title and description are rewritten with this size and its measurements: change the size before correcting the text.") +
      (variantes.length ? " " + L("Ici la taille est aussi la variante achetée : le prix et les photos peuvent se refaire.", "Here the size is also the variant bought: the price and photos may be redone.") : "") + "</p>", function () {
      var t = $("#vfTaille", bloc).value;
      return !t || t === a.taille ? null : { taille: t };
    });
    $("#vfTaille", bloc).focus({ preventScroll: true });
  },
  couleurs: function (a) {
    var avant = (a.color_ids || []).map(Number), bloc = editeurBloc("<b>" + L("Couleurs (2 max)", "Colours (2 max)") + '</b><div class="cases">' + Object.keys(COULEURS).map(function (k) {
      var c = avant.indexOf(Number(k)) >= 0;
      return '<label class="' + (c ? "coche" : "") + '"><input type="checkbox" value="' + k + '"' + (c ? " checked" : "") + "> " + COULEURS[k] + "</label>";
    }).join("") + "</div>", function () {
      var ids = $$("input:checked", bloc).map(function (c) { return Number(c.value); });
      return ids.slice().sort().join() === avant.slice().sort().join() ? null : { color_ids: ids };
    });
    $$("input", bloc).forEach(function (c) {
      c.onchange = function () {
        if ($$("input:checked", bloc).length > 2) { c.checked = false; toast(L("2 couleurs maximum.", "2 colours maximum.")); }
        c.parentNode.classList.toggle("coche", c.checked);
      };
    });
  },
  categorie: function (a) {
    var bloc = editeurBloc("<b>" + L("Catégorie Vinted", "Vinted category") + '</b><input id="vfCatFiltre" placeholder="' + esc(L("Chercher une catégorie (ex : robe, porte-revues, collier)", "Search a category (e.g. robe, porte-revues, collier)")) + '"><select id="vfCat" size="7" style="margin-top:6px"><option disabled>…</option></select>', function () {
      var c = Number($("#vfCat", bloc).value);
      // Changer de catégorie recalcule la taille et réécrit le texte : on renvoie le texte affiché pour ne rien perdre
      return !c || c === a.catalog_id ? null : { catalog_id: c, titre: a.titre, description: a.description };
    });
    var filtre = $("#vfCatFiltre", bloc), sel = $("#vfCat", bloc);
    function remplir() {
      var mots = filtre.value.toLowerCase().split(/\s+/).filter(Boolean), choisie = Number(sel.value) || a.catalog_id;
      sel.innerHTML = (ETAT.toutesCats || []).filter(function (c) {
        var t = c.chemin.toLowerCase();
        return c.id === choisie || mots.every(function (m) { return t.indexOf(m) >= 0; });
      }).map(function (c) { return '<option value="' + c.id + '"' + (c.id === choisie ? " selected" : "") + ">" + esc(c.chemin.split(" > ").join(" › ")) + "</option>"; }).join("");
    }
    filtre.oninput = remplir;
    filtre.focus({ preventScroll: true });
    (ETAT.toutesCats ? Promise.resolve() : api("GET", "/api/categories?tout=1").then(function (r) { ETAT.toutesCats = r.categories; })).then(remplir)
      .catch(function (e) { toast(e.message, 6000); });
  }
};

function annulerChamp() { VF.edit = null; rendreColonne(); }

// Ne rien redessiner pendant un clic : le bouton visé changerait de place sous la souris et le clic serait perdu
var VF_APPUI = false;
document.addEventListener("pointerdown", function () { VF_APPUI = true; }, true);
["pointerup", "pointercancel"].forEach(function (n) { document.addEventListener(n, function () { VF_APPUI = false; }, true); });
function apresClic() {
  return new Promise(function (fini) {
    (function voir() { if (VF_APPUI) setTimeout(voir, 20); else setTimeout(fini, 0); })();
  });
}

// Enregistre le champ ouvert. Promesse : true = rien en attente, on peut continuer ; false = refusé, le champ reste ouvert
function enregistrerChamp() {
  if (VF.envoi) return VF.envoi;
  if (!VF.edit) return Promise.resolve(true);
  var edit = VF.edit, a = VF.carte, corps, change = false;
  function ici() { return vfLibre() && VF.carte && VF.carte.id === a.id; }
  try { corps = edit.lire(); } catch (e) { toast(e.message, 5000); return Promise.resolve(false); }
  edit.el.classList.add("vf-envoi");
  VF.envoi = (corps ? api("POST", "/api/annonces/" + a.id, corps).then(function () {
    change = true;
    return api("GET", "/api/verification/" + a.id);
  }) : Promise.resolve(a)).then(function (n) {
    return apresClic().then(function () {
      VF.envoi = null;
      if (VF.edit === edit) VF.edit = null;
      if (!ici()) return true;
      VF.carte = n;
      if (change && ["prete", "echec"].indexOf(n.statut) < 0) {
        toast(L("Taille changée : l'annonce se refait et reviendra ici ensuite.", "Size changed: the listing is being redone and will come back here."), 6000);
        suivante();
        return false;
      }
      rendreColonne();
      if (change) toast(L("Enregistré ✔", "Saved ✔"), 1500);
      return true;
    });
  }).catch(function (e) {
    VF.envoi = null;
    edit.el.classList.remove("vf-envoi");
    toast(L("Pas enregistré : ", "Not saved: ") + e.message, 7000);
    return false;
  });
  return VF.envoi;
}
window.addEventListener("hashchange", function () { if (VF.edit) enregistrerChamp(); }, true);
window.addEventListener("beforeunload", function (e) {
  var reste = !!VF.envoi;
  if (VF.edit && !reste) { try { reste = !!VF.edit.lire(); } catch (x) { reste = true; } }
  if (reste) { e.preventDefault(); e.returnValue = ""; }
});

function rendreCarte() {
  var a = VF.carte, r = VF.file;
  // Toutes les photos envoyées à l'IA, avec leur origine : c'est à elles que les photos créées doivent ressembler
  var shein = (a.references || []).map(function (p) {
    return '<figure class="vf-ref"><img src="' + esc(p.url) + '" data-zoom="' + esc(p.url) + '" referrerpolicy="no-referrer"><figcaption class="' + (p.avis ? "client" : "") + '">' + (p.avis ? L("Avis client", "Customer review") : L("Annonce", "Listing")) + "</figcaption></figure>";
  }).join("");
  var s = a.shein || {};
  var infosS = [];
  if (a.prix_achat) infosS.push("" + L("Prix d'achat ", "Purchase price ") + "<b>" + euros(a.prix_achat) + "</b>");
  if (s.couleur) infosS.push("" + esc(s.couleur));
  var pos = VF.ids.indexOf(a.id);
  var h = '<div class="vf-progres">' + L("Annonce ", "Listing ") + (pos + 1) + " / " + VF.ids.length + ' · <span class="aide">' + esc(a.compte) + "</span> " + badgeType(a.type) + "</div>" +
    '<div class="vf-cote-a-cote">' +
    '<div class="carte vf-col" id="vfVinted"></div>' +
    '<div class="carte vf-col"><h2>' + (/temu\./.test(a.lien || "") ? L("Fiche Temu", "Temu page") : L("Fiche Shein", "Shein page")) + ' <a class="aide" href="' + esc(a.lien) + '" target="_blank" rel="noopener noreferrer">' + L("ouvrir ↗", "open ↗") + "</a></h2>" +
    '<p class="vf-appui"><b>' + L("Photos sur lesquelles l'IA s'est appuyée", "Photos the AI relied on") + "</b></p>" + blocVerdict(a.verdict) +
    ((a.alertes || []).length ? '<p class="aide">' + L("À savoir : ", "Note: ") + esc(a.alertes.join(" · ")) + "</p>" : "") +
    '<div class="vf-photos">' + (shein || '<p class="aide">' + L("Pas de photo.", "No photo.") + "</p>") + "</div>" +
    '<h3 class="vf-titre">' + esc(s.titre || "") + "</h3>" + pastilleVariante(a) +
    '<p class="m">' + infosS.join(" · ") + "</p>" +
    (a.mesures ? '<p class="aide">' + L("Mesures de la variante : ", "Variant measurements: ") + esc(a.mesures) + "</p>" : "") +
    ((s.attributs || []).length ? '<ul class="vf-attr">' + s.attributs.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") +
    (s.description ? '<details><summary class="aide">' + L("Description Shein", "Shein description") + '</summary><div class="vf-desc">' + esc(s.description) + "</div></details>" : "") +
    "</div></div>" +
    '<div class="vf-actions">' +
    '<button class="principal gros" data-vf="ok">' + L("Valider", "Approve") + " <kbd>Entrée</kbd></button>" +
    '<button class="gros" data-vf="photos">' + L("Refaire par l'IA", "Redo with AI") + " <kbd>R</kbd></button>" +
    '<button class="gros" data-vf="moi">' + L("Refaire moi-même", "Redo myself") + " <kbd>M</kbd></button>" +
    '<button class="fantome" data-vf="signaler">' + L("Signaler à Ethan", "Flag to Ethan") + " <kbd>S</kbd></button>" +
    '<button class="fantome" data-vf="passer">⏭ ' + L("Passer", "Skip") + " <kbd>→</kbd></button>" +
    panneauRaisons(a, r) + "</div>";
  $("#vf").innerHTML = h;
  brancherZoom($("#vf"));
  rendreColonne();
  $$("[data-vf]").forEach(function (b) { b.onclick = function () { action(b.dataset.vf); }; });
  $$("[data-raison]").forEach(function (b) { b.onclick = function () { envoyer(VF.panneau, b.dataset.raison); }; });
}

function panneauRaisons(a, r) {
  if (!VF.panneau) return "";
  var photos = VF.panneau === "photos";
  var raisons = photos ? r.raisons_photos : r.raisons_signal;
  var chips = (raisons.map(function (x, i) { return '<button data-raison="' + esc(x[0]) + '"><kbd>' + (i + 1) + "</kbd> " + esc(L(x[1], x[2])) + "</button>"; }));
  return '<div class="jr-form vf-raisons" style="flex-basis:100%"><b>' + (photos ? L("Qu'est-ce qui ne va pas sur les photos ? (un clic)", "What's wrong with the photos? (one click)") : L("Qu'est-ce qui ne va pas ? (un clic)", "What's wrong? (one click)")) + "</b>" +
    '<div class="ligne" style="flex-wrap:wrap;margin:8px 0">' + chips.join("") + "</div>" +
    '<input id="vfNote" maxlength="300" placeholder="' + esc(L("Précision facultative, à écrire AVANT de cliquer (ex : le sac est 2 fois trop grand)", "Optional detail, type it BEFORE clicking (e.g. the bag is twice too big)")) + '">' +
    (photos ? '<p class="aide">' + L("Les nouvelles photos coûtent à nouveau (API). Si les photos ont déjà été refaites plusieurs fois, choisis plutôt « Refaire moi-même ».", "New photos cost again (API). If they were already redone several times, choose “Redo myself” instead.") + "</p>" : "") + "</div>";
}

function suivante() {
  VF.panneau = "";
  var a = VF.carte;
  if (a) VF.ids = VF.ids.filter(function (i) { return i !== a.id; });
  chargerFile();
}

// Un champ encore ouvert est d'abord enregistré : l'annonce ne part jamais avec l'ancien texte
function action(quoi) {
  var a = VF.carte; if (!a) return;
  if (!VF.edit && !VF.envoi) return agir(quoi);
  enregistrerChamp().then(function (ok) { if (ok && VF.carte && VF.carte.id === a.id) agir(quoi); });
}

function agir(quoi) {
  var a = VF.carte;
  if (quoi === "ok") return decider({ decision: "ok" }, function (x) { toast(x.message, 3000); suivante(); });
  if (quoi === "passer") { VF.passees[a.id] = 1; return suivante(); }
  if (quoi === "moi") {
    return decider({ decision: "moi", raison: "" }, function (x) { toast(x.message, 5000); ouvrirMoiMeme(a.id); });
  }
  VF.panneau = VF.panneau === quoi ? "" : quoi;
  rendreCarte();
}

function envoyer(type, raison) {
  var note = ($("#vfNote") || {}).value || "";
  enregistrerChamp().then(function (ok) { if (ok) decider({ decision: type, raison: raison, note: note }, function (x) { toast(x.message, 4000); suivante(); }); });
}

function decider(corps, ok) {
  var a = VF.carte;
  $$("[data-vf], [data-raison]").forEach(function (b) { b.disabled = true; });
  api("POST", "/api/verif/" + a.id, corps).then(function (x) { rafraichirEtat(); ok(x); })
    .catch(function (e) { toast(e.message, 7000); $$("[data-vf], [data-raison]").forEach(function (b) { b.disabled = false; }); });
}

// « Refaire moi-même » : les images et les prompts à mettre dans Gemini ou ChatGPT, puis les zones où déposer les photos
function ouvrirMoiMeme(id) {
  VF.panneau = "moi";
  function charger() {
    api("GET", "/api/annonces/" + id).then(function (a) {
      if (!vfLibre()) return;
      var fini = a.photo_face && a.photo_dos;
      $("#vf").innerHTML = '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Refaire moi-même : ", "Redo myself: ") + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" +
        '<button class="fantome" id="vfRetour">⏭ ' + L("Annonce suivante", "Next listing") + "</button></div>" +
        '<p class="aide">' + L("① Télécharge les images, ② mets-les dans Gemini ou ChatGPT avec le 1er prompt, ③ vérifie la photo obtenue et dépose-la ; pareil pour la 2e. L'annonce revient alors ici pour être validée.", "① Download the images, ② put them in Gemini or ChatGPT with the 1st prompt, ③ check the photo you get and drop it here; same for the 2nd. The listing then comes back here to be approved.") + "</p>" +
        ((a.verif_note || "") ? '<div class="alerte orange">' + esc(a.verif_note) + "</div>" : "") +
        (fini ? '<div class="alerte jr-regles">' + L("Les 2 photos sont déposées : l'annonce est revenue dans la liste à vérifier.", "Both photos are in: the listing is back in the list to check.") + "</div>" : "") +
        "</div>" + blocPhotos(a, { manuel: true });
      brancherPhotos(a, charger, $("#vf"));
      $("#vfRetour").onclick = function () { VF.panneau = ""; location.hash = "#verification"; chargerFile(); };
    }).catch(function (e) { toast(e.message, 6000); });
  }
  charger();
}

function vfZoom(src) {
  var fond = document.createElement("div");
  fond.className = "jr-zoom";
  fond.innerHTML = '<img src="' + esc(src) + '" referrerpolicy="no-referrer">';
  fond.onclick = function () { fond.remove(); };
  document.body.appendChild(fond);
}

document.addEventListener("keydown", function (e) {
  if (!vfLibre() || !VF.carte || VF.panneau === "moi" || e.ctrlKey || e.metaKey || e.altKey) return;
  if (document.querySelector(".jr-zoom")) { if (e.key === "Escape") document.querySelector(".jr-zoom").remove(); return; }
  if (VF.edit || VF.envoi) { if (e.key === "Escape" && VF.edit && !VF.envoi) annulerChamp(); return; }   // on écrit : aucun raccourci
  var tape = e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName);
  if (VF.panneau && (e.key === "Escape")) { VF.panneau = ""; rendreCarte(); return; }
  if (VF.panneau && !tape && /^[0-9]$/.test(e.key)) {
    var b = $$("[data-raison]")[+e.key - 1];
    if (b) { e.preventDefault(); b.click(); }
    return;
  }
  if (tape) return;
  var k = e.key.toLowerCase();
  if (e.key === "Enter" && !VF.panneau) { e.preventDefault(); if (!e.repeat) action("ok"); }
  else if (k === "r") { e.preventDefault(); action("photos"); }
  else if (k === "m") { e.preventDefault(); action("moi"); }
  else if (k === "s") { e.preventDefault(); action("signaler"); }
  else if (e.key === "ArrowRight") { e.preventDefault(); action("passer"); }
});
