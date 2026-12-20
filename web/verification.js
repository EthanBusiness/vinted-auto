/* Vinted Auto : onglet « Vérification ». Une annonce à la fois : à gauche l'annonce Vinted telle qu'elle sera publiée,
   à droite la fiche Shein. En haut, l'avis de l'IA (contrôle fait une seule fois, avant). Gros boutons + clavier :
   Entrée = valider, R = refaire par l'IA, M = refaire moi-même, S = signaler à Ethan, → = passer. */
"use strict";

var VF = { ids: [], i: 0, passees: {}, carte: null, file: null, panneau: "" };

function pageVerification(h) {
  VF.i = 0; VF.panneau = ""; VF.carte = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>🔎 ' + L("Vérification", "Checking") + '</h1><p class="sous-titre" id="vfSous">…</p></div>' +
    '<button id="vfMaj">🔄 ' + L("Actualiser", "Refresh") + '</button></div><div id="vfHaut"></div><div id="vf"><p class="vide">…</p></div>';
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
    if (r.controle_en_cours) haut += '<div class="alerte jr-regles">🤖 ' + r.controle_en_cours + L(" annonce(s) en cours de contrôle par l'IA : elles arrivent ici dans un instant.", " listing(s) being reviewed by the AI: they will come here shortly.") + "</div>";
    if (r.a_la_main.length) {
      haut += '<div class="alerte orange">✋ ' + L("Photos à faire toi-même : ", "Photos to make yourself: ") + r.a_la_main.map(function (a) {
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
      $("#vf").innerHTML = '<p class="vide">🎉 ' + L("Tout est vérifié ! ", "All checked! ") +
        (r.photos_en_preparation ? r.photos_en_preparation + L(" annonce(s) attendent encore leurs photos : elles arriveront ici.", " listing(s) still waiting for photos: they will come here.") : "") + "</p>";
      setTimeout(function () { if (vfLibre() && !VF.panneau) chargerFile(); }, 20000);
      return;
    }
    afficher(VF.ids[0]);
  }).catch(function (e) { if (vfLibre()) $("#vf").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}

function afficher(id) {
  VF.panneau = "";
  api("GET", "/api/verification/" + id).then(function (a) {
    if (!vfLibre()) return;
    VF.carte = a;
    rendreCarte();
    window.scrollTo(0, 0);
  }).catch(function (e) { toast(e.message, 6000); });
}

function pastilleVariante(a) {
  if (!a.variante) return "";
  return '<div class="vf-variante">🎯 ' + L("Variante vendue : ", "Variant sold: ") + "<b>" + esc(a.variante) + "</b>" +
    (a.variante_auto ? '<span class="vf-auto"> ⚠️ ' + L("choisie toute seule : vérifie que c'est bien celle des photos", "chosen automatically: check it matches the photos") + "</span>" : "") + "</div>";
}

function avisIA(a) {
  var c = a.controle || {};
  if (!c.avis && c.ok == null) return '<div class="vf-avis gris">🤖 ' + L("Pas de contrôle IA pour cette annonce (clé Claude absente) : vérifie bien.", "No AI review for this listing (no Claude key): check carefully.") + "</div>";
  var bon = c.ok === true;
  var h = '<div class="vf-avis ' + (bon ? "vert" : "orange") + '"><b>🤖 ' + L("Avis de l'IA : ", "AI review: ") + "</b>" + esc(c.avis || "") ;
  if (c.photos) h += '<div>📸 <b>' + L("Photos : ", "Photos: ") + "</b>" + esc(c.photos) + "</div>";
  if (c.texte) h += '<div>✍️ <b>' + L("Texte : ", "Text: ") + "</b>" + esc(c.texte) + (c.texte_applique ? " <i>(" + L("correction appliquée", "fix applied") + ")</i>" : "") + "</div>";
  if (c.texte_propose || c.titre_propose) {
    h += '<details style="margin-top:6px"><summary>' + L("Voir le texte corrigé proposé", "See the proposed corrected text") + "</summary>" +
      (c.titre_propose ? "<p><b>" + esc(c.titre_propose) + "</b></p>" : "") + '<p style="white-space:pre-wrap">' + esc(c.texte_propose || "") + "</p></details>" +
      '<button class="petit" data-vf="texte">✍️ ' + L("Appliquer le texte corrigé", "Apply the corrected text") + "</button>";
  }
  return h + "</div>";
}

function rendreCarte() {
  var a = VF.carte, r = VF.file;
  var photos = (a.photos || []).map(function (n, i) { return '<img src="' + img(n) + '" data-zoom="' + img(n) + '"">'; }).join("");
  var shein = (a.images_article || []).slice(0, 6).map(function (u, i) { return '<img src="' + esc(u) + '" data-zoom="' + esc(u) + '" referrerpolicy="no-referrer">'; }).join("");
  var infosV = [];
  if (a.prix) infosV.push("💶 <b>" + euros(a.prix) + "</b>");
  if (a.taille) infosV.push("📏 " + L("Taille ", "Size ") + "<b>" + esc(a.taille) + "</b>");
  if (a.couleurs && a.couleurs.length) infosV.push("🎨 " + esc(a.couleurs.join(", ")));
  if (a.catalogue) infosV.push("🗂️ " + esc(a.catalogue));
  var s = a.shein || {};
  var infosS = [];
  if (a.prix_achat) infosS.push("💶 " + L("Prix d'achat ", "Purchase price ") + "<b>" + euros(a.prix_achat) + "</b>");
  if (s.couleur) infosS.push("🎨 " + esc(s.couleur));
  var pos = VF.ids.indexOf(a.id);
  var h = '<div class="vf-progres">' + L("Annonce ", "Listing ") + (pos + 1) + " / " + VF.ids.length + ' · <span class="aide">' + esc(a.compte) + "</span> " + badgeType(a.type) + "</div>" +
    avisIA(a) +
    '<div class="vf-cote-a-cote">' +
    '<div class="carte vf-col"><h2>📱 ' + L("Annonce Vinted", "Vinted listing") + ' <span class="aide">' + L("(ce qui sera publié)", "(what will be published)") + "</span></h2>" +
    '<div class="vf-photos">' + photos + "</div>" +
    '<h3 class="vf-titre">' + esc(a.titre) + "</h3>" + pastilleVariante(a) +
    '<p class="m">' + infosV.join(" · ") + "</p>" +
    (a.mesures ? '<p class="aide">📐 ' + esc(a.mesures) + "</p>" : "") +
    '<div class="vf-desc">' + esc(a.description || "") + "</div></div>" +
    '<div class="carte vf-col"><h2>🛍️ ' + L("Fiche Shein", "Shein page") + ' <a class="aide" href="' + esc(a.lien) + '" target="_blank" rel="noopener noreferrer">' + L("ouvrir ↗", "open ↗") + "</a></h2>" +
    '<div class="vf-photos">' + (shein || '<p class="aide">' + L("Pas de photo.", "No photo.") + "</p>") + "</div>" +
    '<h3 class="vf-titre">' + esc(s.titre || "") + "</h3>" + pastilleVariante(a) +
    '<p class="m">' + infosS.join(" · ") + "</p>" +
    (a.mesures ? '<p class="aide">📐 ' + L("Mesures de la variante : ", "Variant measurements: ") + esc(a.mesures) + "</p>" : "") +
    ((s.attributs || []).length ? '<ul class="vf-attr">' + s.attributs.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : "") +
    (s.description ? '<details><summary class="aide">' + L("Description Shein", "Shein description") + '</summary><div class="vf-desc">' + esc(s.description) + "</div></details>" : "") +
    "</div></div>" +
    '<div class="vf-actions">' +
    '<button class="principal gros" data-vf="ok">✅ ' + L("Valider", "Approve") + " <kbd>Entrée</kbd></button>" +
    '<button class="gros" data-vf="photos">🔁 ' + L("Refaire par l'IA", "Redo with AI") + " <kbd>R</kbd></button>" +
    '<button class="gros" data-vf="moi">✋ ' + L("Refaire moi-même", "Redo myself") + " <kbd>M</kbd></button>" +
    '<button class="fantome" data-vf="signaler">⚑ ' + L("Signaler à Ethan", "Flag to Ethan") + " <kbd>S</kbd></button>" +
    '<button class="fantome" data-vf="passer">⏭ ' + L("Passer", "Skip") + " <kbd>→</kbd></button>" +
    panneauRaisons(a, r) + "</div>";
  $("#vf").innerHTML = h;
  $$("[data-zoom]", $("#vf")).forEach(function (im) { im.onclick = function () { vfZoom(im.dataset.zoom); }; });
  $$("[data-vf]").forEach(function (b) { b.onclick = function () { action(b.dataset.vf); }; });
  $$("[data-raison]").forEach(function (b) { b.onclick = function () { envoyer(VF.panneau, b.dataset.raison); }; });
}

function panneauRaisons(a, r) {
  if (!VF.panneau) return "";
  var photos = VF.panneau === "photos";
  var raisons = photos ? r.raisons_photos : r.raisons_signal;
  var c = a.controle || {};
  var chips = (photos && c.photos ? ['<button class="principal" data-raison="ia"><kbd>0</kbd> ' + L("Le défaut trouvé par l'IA", "The defect found by the AI") + "</button>"] : [])
    .concat(raisons.map(function (x, i) { return '<button data-raison="' + esc(x[0]) + '"><kbd>' + (i + 1) + "</kbd> " + esc(L(x[1], x[2])) + "</button>"; }));
  return '<div class="jr-form vf-raisons" style="flex-basis:100%"><b>' + (photos ? L("Qu'est-ce qui ne va pas sur les photos ? (un clic)", "What's wrong with the photos? (one click)") : L("Qu'est-ce qui ne va pas ? (un clic)", "What's wrong? (one click)")) + "</b>" +
    '<div class="ligne" style="flex-wrap:wrap;margin:8px 0">' + chips.join("") + "</div>" +
    '<input id="vfNote" maxlength="300" placeholder="' + esc(L("Précision facultative, à écrire AVANT de cliquer (ex : le sac est 2 fois trop grand)", "Optional detail, type it BEFORE clicking (e.g. the bag is twice too big)")) + '">' +
    (photos ? '<p class="aide">' + L("Les nouvelles photos coûtent à nouveau (API). Si l'IA a déjà raté plusieurs fois, choisis plutôt « Refaire moi-même ».", "New photos cost again (API). If the AI already failed several times, choose “Redo myself” instead.") + "</p>" : "") + "</div>";
}

function suivante() {
  VF.panneau = "";
  var a = VF.carte;
  if (a) VF.ids = VF.ids.filter(function (i) { return i !== a.id; });
  chargerFile();
}

function action(quoi) {
  var a = VF.carte; if (!a) return;
  if (quoi === "ok") return decider({ decision: "ok" }, function (x) { toast(x.message, 3000); suivante(); });
  if (quoi === "texte") return decider({ decision: "texte" }, function (x) { toast(x.message, 5000); afficher(a.id); });
  if (quoi === "passer") { VF.passees[a.id] = 1; return suivante(); }
  if (quoi === "moi") {
    return decider({ decision: "moi", raison: (a.controle || {}).photos ? "ia" : "" }, function (x) { toast(x.message, 5000); ouvrirMoiMeme(a.id); });
  }
  VF.panneau = VF.panneau === quoi ? "" : quoi;
  rendreCarte();
}

function envoyer(type, raison) {
  var note = ($("#vfNote") || {}).value || "";
  decider({ decision: type, raison: raison, note: note }, function (x) { toast(x.message, 4000); suivante(); });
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
      $("#vf").innerHTML = '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">✋ ' + L("Refaire moi-même : ", "Redo myself: ") + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" +
        '<button class="fantome" id="vfRetour">⏭ ' + L("Annonce suivante", "Next listing") + "</button></div>" +
        '<p class="aide">' + L("① Télécharge les images, ② mets-les dans Gemini ou ChatGPT avec le 1er prompt, ③ vérifie la photo obtenue et dépose-la ; pareil pour la 2e. L'annonce repasse alors au contrôle de l'IA, puis revient ici pour être validée.", "① Download the images, ② put them in Gemini or ChatGPT with the 1st prompt, ③ check the photo you get and drop it here; same for the 2nd. The listing then goes back to the AI review, then comes back here to be approved.") + "</p>" +
        ((a.verif_note || "") ? '<div class="alerte orange">' + esc(a.verif_note) + "</div>" : "") +
        (fini ? '<div class="alerte jr-regles">✅ ' + L("Les 2 photos sont déposées : l'IA contrôle l'annonce, elle revient dans la liste dans un instant.", "Both photos are in: the AI is reviewing the listing, it will come back to the list shortly.") + "</div>" : "") +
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
  var tape = e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName);
  if (VF.panneau && (e.key === "Escape")) { VF.panneau = ""; rendreCarte(); return; }
  if (VF.panneau && !tape && /^[0-9]$/.test(e.key)) {
    var b = $$("[data-raison]")[VF.panneau === "photos" && (VF.carte.controle || {}).photos ? +e.key : +e.key - 1];
    if (b) { e.preventDefault(); b.click(); }
    return;
  }
  if (tape) return;
  var k = e.key.toLowerCase();
  if (e.key === "Enter" && !VF.panneau) { e.preventDefault(); action("ok"); }
  else if (k === "r") { e.preventDefault(); action("photos"); }
  else if (k === "m") { e.preventDefault(); action("moi"); }
  else if (k === "s") { e.preventDefault(); action("signaler"); }
  else if (e.key === "ArrowRight") { e.preventDefault(); action("passer"); }
});
