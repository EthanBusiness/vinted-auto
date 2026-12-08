/* Vinted Auto : interface du site (aucune bibliothèque, juste du JavaScript). */
"use strict";

var ETAT = { role: null, comptes: [], minuteur: null };
var COULEURS = { 1: "Noir", 2: "Marron", 3: "Gris", 4: "Beige", 5: "Rose", 6: "Violet", 7: "Rouge", 8: "Jaune", 9: "Bleu", 10: "Vert", 11: "Orange", 12: "Blanc", 13: "Argenté", 14: "Doré", 15: "Multicolore", 16: "Kaki", 17: "Turquoise", 20: "Crème", 21: "Abricot", 22: "Corail", 23: "Bordeaux", 25: "Lila", 26: "Bleu clair", 27: "Marine", 28: "Vert foncé", 29: "Moutarde", 30: "Menthe" };
var ETATS = { 6: "Neuf avec étiquette", 1: "Neuf sans étiquette", 2: "Très bon état", 3: "Bon état", 4: "Satisfaisant" };
var COLIS = { 1: "Petit", 2: "Moyen", 3: "Grand" };
var ETAPES = { lecture: "Lecture de la fiche…", generation: "Rédaction…", a_photographier: "À photographier", prete: "Prête à publier", envoi: "Envoi…", en_file: "En file Scalency", publiee: "Publiée", echec: "Échec", annulee: "Annulée" };

// ------------------------------------------------------------ langue (français / anglais pour l'employée)
var LANGUE = (function () { try { return localStorage.getItem("va_langue") || "fr"; } catch (e) { return "fr"; } })();
var EN = {
  "📸 Photos": "📸 Photos", "Photos à faire": "Photos to do",
  "Connexion": "Sign in", "Entre ton mot de passe Vinted Auto.": "Enter your Vinted Auto password.", "Mot de passe": "Password", "Se connecter": "Sign in",
  "Photos Gemini": "Gemini photos", "Images à mettre dans Gemini": "Images to add in Gemini",
  "📂 Ouvrir les images": "📂 Open the images", "⬇️ Télécharger les images (ZIP)": "⬇️ Download the images (ZIP)",
  "Scène du compte seulement": "Account scene only", "ou en ZIP": "or as ZIP",
  "Les photos de cet article sont déjà téléchargées (pour un autre compte) : prends seulement la scène de ce compte.": "This item's photos are already downloaded (for another account): just get this account's scene.",
  "Dans Gemini : clique sur ＋, choisis les fichiers, sélectionne-les tous (Ctrl+A) puis Ouvrir. L'ordre n'a pas d'importance.": "In Gemini: click ＋, choose files, select them all (Ctrl+A) then Open. The order doesn't matter.",
  "Photo de FACE": "FRONT photo", "Photo de DOS": "BACK photo", "Photo portée": "Worn photo", "Photo en gros plan": "Close-up photo",
  "Photo en situation": "Lifestyle photo (in context)", "2e photo (détail)": "2nd photo (detail)", "Type de produit détecté": "Detected product type",
  "les photos le montrent en situation, sans la scène du compte.": "the photos show it in a real-life setting, without the account scene.",
  "photographié dans le décor du compte (champ large), sans la modèle.": "photographed in the account's background (wide shot), without the model.",
  "porté par": "worn by",
  "Mettre dans le décor du compte": "Use the account background", "Mise en situation sans le décor du compte": "Own setting, without the account background",
  "(choisi à la main)": "(chosen by hand)", "(détecté automatiquement)": "(detected automatically)", "Prompts mis à jour ✔": "Prompts updated ✔",
  "Vêtement": "Clothing", "Chaussures": "Shoes", "Sac": "Bag", "Bijou ou accessoire de mode": "Jewellery or fashion accessory",
  "Maison et déco": "Home and decor", "Cuisine et arts de la table": "Kitchen and tableware", "Électronique": "Electronics",
  "Jouet ou article enfant": "Toy or kids item", "Beauté et soin": "Beauty and care", "Sport": "Sport",
  "Loisirs, papeterie, collection": "Hobbies, stationery, collectibles", "Animaux": "Pets", "Autre objet": "Other item", "📋 Copier le prompt": "📋 Copy the prompt", "Voir le prompt": "Show the prompt",
  "Glisse la photo ici": "Drop the photo here", "ou clique, ou Ctrl+V": "or click, or Ctrl+V",
  "🔁 Refaire les photos": "🔁 Redo the photos", "Terminé. Merci !": "Done. Thank you!",
  "🎉 Aucune photo à faire pour le moment.": "🎉 No photos to do right now.",
  "Photo enregistrée ✔": "Photo saved ✔", "Envoi…": "Uploading…", "Format refusé : JPG, PNG ou WEBP.": "Wrong format: JPG, PNG or WEBP.",
  "copié ✔": "copied ✔", "Prompt face": "Front prompt", "Prompt dos": "Back prompt",
  "Photos effacées : tu peux les refaire.": "Photos cleared: you can redo them.", "Préparation des images…": "Preparing the images…",
  "Dossier ouvert : sélectionne toutes les images et glisse-les dans Gemini.": "Folder opened: select all the images and drag them into Gemini.",
  "Ce compte n'a pas encore de scène (fond + modèle). Le prompt décrit alors une scène par défaut.": "This account has no scene yet (background + model). The prompt then describes a default scene.",
  "Modèle Gemini : outil « Créer des images » 🍌 avec le modèle « Pro » (Nano Banana Pro).": "Gemini model: the “Create images” 🍌 tool with the “Pro” model (Nano Banana Pro).",
  "Pour chaque article : ① prends les images, ② copie le 1er prompt dans Gemini avec les images, ③ dépose la photo obtenue, ④ pareil pour la 2e photo. C'est tout : l'article passe tout seul en « Prête ».": "For each item: ① get the images, ② paste the 1st prompt in Gemini with the images, ③ drop the resulting photo, ④ same for the 2nd photo. That's all: the item becomes “Ready” by itself.",
  "Astuce : dans Gemini, clic droit sur la photo › Copier l'image, puis passe la souris sur la zone et fais Ctrl+V.": "Tip: in Gemini, right-click the photo › Copy image, then hover the drop zone and press Ctrl+V.",
  "… et": "… and", "autres après celles-ci.": "more after these.", "Afficher la suite": "Show more",
  "Le prompt est en français : Gemini le comprend très bien.": "The prompt is in French: Gemini understands it perfectly.",
  "Retirer cette image": "Remove this image", "Image retirée ✔": "Image removed ✔",
  "Image": "Image", "scène": "scene", "article": "item", "Mot de passe incorrect.": "Wrong password.",
};
function T(fr) { return LANGUE === "en" && EN[fr] ? EN[fr] : fr; }
function changerLangue() { LANGUE = LANGUE === "en" ? "fr" : "en"; try { localStorage.setItem("va_langue", LANGUE); } catch (e) { /* rien */ } majBoutonLangue(); naviguer(); }
function majBoutonLangue() { var b = $("#langue"); if (b) b.textContent = LANGUE === "en" ? "🇫🇷 Français" : "🇬🇧 English"; document.documentElement.lang = LANGUE; }

// ------------------------------------------------------------ outils
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function $(sel, el) { return (el || document).querySelector(sel); }
function $$(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }
function eurosPrecis(n) { return (n || 0).toLocaleString("fr-FR", { minimumFractionDigits: 4, maximumFractionDigits: 4 }) + " €"; }
function euros(n) { return (Math.round((n || 0) * 100) / 100).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €"; }
function img(nom) { return nom ? "/fichiers/" + encodeURIComponent(nom) : ""; }

function toast(msg, ms) {
  var t = $("#toast"); t.textContent = msg; t.classList.add("vu");
  clearTimeout(t._m); t._m = setTimeout(function () { t.classList.remove("vu"); }, ms || 3500);
}

function api(methode, chemin, corps, brut) {
  var opts = { method: methode, headers: { "X-Vinted-Auto": "1" }, credentials: "same-origin" };
  if (brut) { opts.body = brut; opts.headers["Content-Type"] = brut.type || "application/octet-stream"; }
  else if (corps !== undefined) { opts.body = JSON.stringify(corps); opts.headers["Content-Type"] = "application/json"; }
  return fetch(chemin, opts).then(function (r) {
    return r.text().then(function (t) {
      var j = {}; try { j = t ? JSON.parse(t) : {}; } catch (e) { j = { erreur: "Réponse illisible du site." }; }
      if (r.status === 401) { ETAT.role = null; afficherConnexion(); throw new Error(j.erreur || "Connecte-toi."); }
      if (!r.ok) throw new Error(j.erreur || ("Erreur " + r.status));
      return j;
    });
  });
}

function copier(texte, quoi) {
  function ok() { toast((quoi || "Texte") + " " + T("copié ✔")); }
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(texte).then(ok, function () { copierVieux(texte); ok(); });
  copierVieux(texte); ok();
}
function copierVieux(texte) {
  var t = document.createElement("textarea"); t.value = texte; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.appendChild(t); t.select(); try { document.execCommand("copy"); } catch (e) { /* rien */ } document.body.removeChild(t);
}

function extensionPresente() { return !!document.documentElement.getAttribute("data-extension-vinted"); }
// L'extension lit Temu depuis sa version 3.1 : une extension plus ancienne doit être rechargée dans Chrome
function extensionAncienne() {
  var v = (document.documentElement.getAttribute("data-extension-vinted") || "").split(".").map(Number);
  return !!v[0] && (v[0] < 3 || (v[0] === 3 && (v[1] || 0) < 1));
}
function envoyerAExtension(produits) {
  if (produits && produits.length) window.postMessage({ source: "vinted-auto-site", type: "lire", produits: produits }, location.origin);
}

function badge(statut) { return '<span class="badge b-' + esc(statut) + '">' + esc(ETAPES[statut] || statut) + "</span>"; }

function lireFichier(input, rappel) {
  input.addEventListener("change", function () { if (input.files && input.files[0]) rappel(input.files[0]); input.value = ""; });
}

// Zone « glisser-déposer » d'une photo (clic, glisser, ou Ctrl+V quand la souris est dessus)
function zoneDepot(el, rappel) {
  var input = document.createElement("input"); input.type = "file"; input.accept = "image/jpeg,image/png,image/webp"; input.style.display = "none";
  el.appendChild(input);
  el._rappel = rappel;
  el.addEventListener("click", function (e) { if (e.target.tagName !== "BUTTON") input.click(); });
  el.addEventListener("mouseenter", function () { ETAT.zoneSurvol = el; });
  lireFichier(input, rappel);
  el.addEventListener("dragover", function (e) { e.preventDefault(); el.classList.add("survol"); });
  el.addEventListener("dragleave", function () { el.classList.remove("survol"); });
  el.addEventListener("drop", function (e) {
    e.preventDefault(); el.classList.remove("survol");
    var f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) rappel(f); else toast("Dépose un fichier image (télécharge d'abord l'image de Gemini).");
  });
}
// Ctrl+V d'une image : va dans la zone sous la souris, sinon la première zone vide de la page
document.addEventListener("paste", function (e) {
  var cible = document.activeElement; if (cible && ["INPUT", "TEXTAREA"].indexOf(cible.tagName) >= 0) return;
  var items = (e.clipboardData && e.clipboardData.items) || []; var f = null;
  for (var i = 0; i < items.length; i++) if (items[i].kind === "file" && /^image\//.test(items[i].type)) { f = items[i].getAsFile(); break; }
  if (!f) return;
  var z = (ETAT.zoneSurvol && document.body.contains(ETAT.zoneSurvol) && ETAT.zoneSurvol.matches(":hover")) ? ETAT.zoneSurvol : $(".depot:not(.rempli)");
  if (!z || !z._rappel) return;
  e.preventDefault();
  z._rappel(new File([f], "collee." + (f.type.split("/")[1] || "png"), { type: f.type }));
});

// ------------------------------------------------------------ navigation
function routes() {
  if (ETAT.role === "employee") return [["photos", T("📸 Photos")]];
  return [["articles", "📋 Articles"], ["ajouter", "➕ Ajouter"], ["photos", "📸 Photos"], ["comptes", "👗 Comptes"], ["niches", "📈 Niches"], ["reglages", "⚙️ Réglages"]];
}

function lireHash() {
  var h = location.hash.replace(/^#/, "") || (ETAT.role === "employee" ? "photos" : "articles");
  var q = {}; var parts = h.split("?");
  (parts[1] || "").split("&").forEach(function (kv) { if (kv) { var p = kv.split("="); q[decodeURIComponent(p[0])] = decodeURIComponent(p[1] || ""); } });
  var segs = parts[0].split("/");
  return { page: segs[0], id: segs[1], q: q };
}

function rendreMenu(page) {
  $("#menu").innerHTML = routes().map(function (r) { return '<a href="#' + r[0] + '" class="' + (page === r[0] ? "actif" : "") + '">' + r[1] + "</a>"; }).join("");
}

function naviguer() {
  clearInterval(ETAT.minuteur);
  if (!ETAT.role) return;
  var h = lireHash();
  var pages = { articles: pageArticles, ajouter: pageAjouter, article: pageArticle, photos: pagePhotos, comptes: pageComptes, reglages: pageReglages, extension: pageExtension, niches: pageNiches, niche: pageNiche };
  if (ETAT.role === "employee" && h.page !== "photos") { location.hash = "#photos"; return; }
  rendreMenu(h.page === "article" ? "articles" : (h.page === "niche" ? "niches" : h.page));
  (pages[h.page] || pageArticles)(h);
  window.scrollTo(0, 0);
}

function rafraichirEtat() {
  return api("GET", "/api/etat").then(function (e) {
    ETAT.role = e.role; ETAT.etat = e;
    $("#cout").textContent = e.role === "admin" ? "Crédits IA : " + eurosPrecis(e.cout_jour_eur) + " aujourd'hui · " + eurosPrecis(e.cout_mois_eur) + " ce mois" : "";
    var b = "";
    if (e.role === "admin") {
      var manque = [];
      if (!e.cles.ANTHROPIC_API_KEY) manque.push("clé Claude");
      if (!e.cles.SCALENCY_API_KEY) manque.push("clé Scalency");
      if (!e.cles.SUPABASE_URL || !e.cles.SUPABASE_KEY) manque.push("Supabase (photos)");
      if (manque.length) b += '<div class="bandeau">À faire une seule fois : remplir ' + esc(manque.join(", ")) + ' dans <a href="#reglages">Réglages</a>.</div>';
      if (e.local && !extensionPresente()) b += '<div class="bandeau">L\'extension « lecteur Shein et Temu » n\'est pas installée dans ce navigateur : <a href="#extension">l\'installer (2 minutes)</a>.</div>';
    }
    $("#bandeau").innerHTML = b;
    return e;
  });
}

// Relance la lecture des fiches en attente (si le navigateur a été fermé entre-temps)
function relancerLectures() {
  if (ETAT.role !== "admin" || !extensionPresente()) return;
  api("GET", "/api/a-lire").then(function (r) { envoyerAExtension(r.produits); }).catch(function () { /* rien */ });
}

// ------------------------------------------------------------ connexion (accès à distance)
function afficherConnexion() {
  $("#menu").innerHTML = ""; $("#bandeau").innerHTML = ""; $("#cout").textContent = "";
  $("#page").innerHTML = '<div class="carte connexion"><h1>' + T("Connexion") + '</h1><p class="aide">' + T("Entre ton mot de passe Vinted Auto.") + '</p>' +
    '<form id="f"><label>' + T("Mot de passe") + '</label><input type="password" id="mdp" autofocus><p id="e" class="erreur"></p>' +
    '<button class="principal gros" type="submit">' + T("Se connecter") + '</button></form></div>';
  $("#f").addEventListener("submit", function (ev) {
    ev.preventDefault();
    api("POST", "/api/connexion", { mot_de_passe: $("#mdp").value }).then(function () { return demarrer(); })
      .catch(function (e) { $("#e").textContent = T(e.message); });
  });
}

// ------------------------------------------------------------ page : articles (tableau de bord)
var FILTRES = { statut: "", compte: "" };
function pageArticles() {
  var groupes = [["", "Tout"], ["lecture,generation", "En préparation"], ["a_photographier", "À photographier"], ["prete", "Prêtes"], ["en_file,envoi", "En file"], ["publiee", "Publiées"], ["echec", "Échecs"]];
  $("#page").innerHTML = '<div class="ligne"><h1 class="etire">Articles</h1><a class="bouton" href="#ajouter">➕ Ajouter des liens Shein ou Temu</a></div>' +
    '<div class="compteurs" id="compteurs"></div>' +
    '<div class="filtres">' + groupes.map(function (g) { return '<button class="puce ' + (FILTRES.statut === g[0] ? "actif" : "") + '" data-s="' + g[0] + '">' + g[1] + "</button>"; }).join("") +
    '<select id="fc" style="width:auto"><option value="">Tous les comptes</option></select></div>' +
    '<div class="ligne" style="margin-bottom:10px"><button id="toutCocher">Tout cocher</button><button id="toutes">Cocher les prêtes</button><button class="principal" id="pub">🚀 Publier la sélection</button>' +
    '<button class="danger" id="supprSel">🗑️ Supprimer la sélection</button><button class="danger" id="supprTout">🗑️ Tout supprimer</button><span class="aide" id="sel"></span></div>' +
    '<div class="liste" id="liste"><p class="vide">Chargement…</p></div>';
  $$(".puce").forEach(function (b) { b.onclick = function () { FILTRES.statut = b.dataset.s; pageArticles(); }; });
  chargerComptes().then(function () {
    $("#fc").innerHTML += ETAT.comptes.filter(function (c) { return c.relie; }).map(function (c) { return '<option value="' + esc(c.id) + '"' + (FILTRES.compte === c.id ? " selected" : "") + ">" + esc(c.login) + "</option>"; }).join("");
  });
  $("#fc").onchange = function () { FILTRES.compte = this.value; charger(); };
  var coches = {};
  function majSel() { var n = Object.keys(coches).length; $("#sel").textContent = n ? n + " sélectionnée(s)" : ""; }
  function charger() {
    var q = []; if (FILTRES.statut) q.push("statut=" + FILTRES.statut); if (FILTRES.compte) q.push("compte=" + encodeURIComponent(FILTRES.compte));
    api("GET", "/api/annonces?" + q.join("&")).then(function (r) {
      if (!$("#liste")) return;
      var cpt = (ETAT.etat && ETAT.etat.compteurs) || {};
      $("#compteurs").innerHTML = ["a_photographier", "prete", "en_file", "publiee", "echec"].map(function (s) { return "<div><b>" + (cpt[s] || 0) + "</b>" + ETAPES[s] + "</div>"; }).join("");
      if (!r.annonces.length) { $("#liste").innerHTML = '<p class="vide">Rien ici pour l\'instant. <a href="#ajouter">Ajoute des liens Shein ou Temu</a>.</p>'; return; }
      $("#liste").innerHTML = r.annonces.map(function (a) {
        var info = a.erreur ? '<div class="erreur">' + esc(a.erreur) + "</div>" : (a.job_info && a.statut === "en_file" ? '<div class="m">' + esc(a.job_info) + "</div>" : "");
        return '<div class="item" data-id="' + a.id + '"><input type="checkbox" class="coche" data-id="' + a.id + '"' + (coches[a.id] ? " checked" : "") + ">" +
          (a.image ? '<img src="' + esc(a.image) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
          '<div><div class="t">' + esc(a.titre) + '</div><div class="m">' + esc(a.compte) + (a.prix ? " · " + euros(a.prix) : "") + (a.taille ? " · taille " + esc(a.taille) : "") + "</div>" + info + "</div>" +
          "<div>" + badge(a.statut) + "</div></div>";
      }).join("");
      $$(".item").forEach(function (el) {
        el.onclick = function (e) { if (e.target.classList.contains("coche")) return; location.hash = "#article/" + el.dataset.id; };
      });
      $$(".coche").forEach(function (c) { c.onchange = function () { if (c.checked) coches[c.dataset.id] = 1; else delete coches[c.dataset.id]; majSel(); }; });
      ETAT.derniere = r.annonces;
    }).catch(function (e) { if ($("#liste")) $("#liste").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  $("#toutes").onclick = function () { (ETAT.derniere || []).forEach(function (a) { if (a.statut === "prete") coches[a.id] = 1; }); $$(".coche").forEach(function (c) { c.checked = !!coches[c.dataset.id]; }); majSel(); };
  $("#toutCocher").onclick = function () {
    var liste = ETAT.derniere || [];
    var tous = liste.length && liste.every(function (a) { return coches[a.id]; });
    liste.forEach(function (a) { if (tous) delete coches[a.id]; else coches[a.id] = 1; });
    $$(".coche").forEach(function (c) { c.checked = !!coches[c.dataset.id]; }); majSel();
    this.textContent = tous ? "Tout cocher" : "Tout décocher";
  };
  function supprimer(ids, quoi) {
    if (!ids.length) return toast("Coche d'abord les articles à supprimer.");
    if (!confirm("Supprimer " + quoi + " (" + ids.length + " article" + (ids.length > 1 ? "s" : "") + ") de la liste ?\n\n" +
      "Ça ne supprime rien sur Vinted. Les annonces en cours de publication sont gardées.\nOn ne peut pas annuler.")) return;
    api("POST", "/api/annonces/supprimer", { ids: ids }).then(function (r) { toast(r.message, 6000); coches = {}; majSel(); rafraichirEtat().then(charger); })
      .catch(function (e) { toast(e.message, 6000); });
  }
  $("#supprSel").onclick = function () { supprimer(Object.keys(coches).map(Number), "la sélection"); };
  $("#supprTout").onclick = function () {
    var ids = (ETAT.derniere || []).map(function (a) { return a.id; });
    supprimer(ids, FILTRES.statut || FILTRES.compte ? "tous les articles affichés avec ce filtre" : "TOUS les articles");
  };
  $("#pub").onclick = function () {
    var ids = Object.keys(coches).map(Number);
    if (!ids.length) return toast("Coche d'abord les annonces à publier.");
    if (!confirm("Publier " + ids.length + " annonce(s) sur Vinted via Scalency ?\nElles seront étalées dans le temps sur chaque compte.")) return;
    api("POST", "/api/publier", { ids: ids }).then(function (r) { toast(r.message, 6000); coches = {}; majSel(); setTimeout(charger, 1500); }).catch(function (e) { toast(e.message, 6000); });
  };
  charger();
  ETAT.minuteur = setInterval(function () { rafraichirEtat().then(charger); }, 8000);
}

// ------------------------------------------------------------ page : ajouter
function chargerComptes() {
  return api("GET", "/api/comptes").then(function (r) { ETAT.comptes = r.comptes; return r.comptes; });
}

function casesComptes(comptes) {
  var dispo = comptes.filter(function (c) { return c.relie && c.actif; });
  if (!dispo.length) return '<p class="erreur">Aucun compte Vinted relié trouvé. Remplis ta clé Scalency dans <a href="#reglages">Réglages</a>, puis clique sur « Mettre à jour la liste » dans <a href="#comptes">Comptes</a>.</p>';
  return '<div class="cases">' + dispo.map(function (c) {
    var avert = !c.scene_fichier ? ' <span title="Pas encore de scène (fond + modèle) pour ce compte">⚠️</span>' : "";
    return '<label><input type="checkbox" class="cc" value="' + esc(c.id) + '"> ' + esc(c.login) + avert + "</label>";
  }).join("") + '</div><p class="aide">⚠️ = ce compte n\'a pas encore de scène (fond + modèle) : <a href="#comptes">l\'ajouter</a>.</p>';
}
function brancherCases() {
  $$(".cc").forEach(function (c) { c.onchange = function () { c.parentNode.classList.toggle("coche", c.checked); }; });
}
function comptesCoches() { return $$(".cc").filter(function (c) { return c.checked; }).map(function (c) { return c.value; }); }

var TAILLES = ["XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "Taille unique"];
function optionsTailles(choisie) {
  return '<option value="">— plus tard —</option>' + TAILLES.map(function (t) { return "<option" + (t === choisie ? " selected" : "") + ">" + t + "</option>"; }).join("");
}
function pageAjouter(h) {
  if (h.q.brouillon) return pageBrouillon(h.q.brouillon);
  var ext = extensionPresente();
  $("#page").innerHTML = '<h1>Ajouter des articles Shein ou Temu</h1>' +
    (h.q.erreur ? '<div class="carte erreur">' + esc(h.q.erreur) + "</div>" : "") +
    '<div class="carte"><label>1. Colle tes liens Shein ou Temu (un par ligne)</label>' +
    '<textarea id="liens" rows="6" placeholder="https://fr.shein.com/....-p-12345678.html\nhttps://www.temu.com/fr/....-g-601099512345678.html"></textarea>' +
    '<label>2. La taille de chaque article</label><div id="tailles"><p class="aide">Colle d\'abord tes liens : une ligne par article apparaît ici.</p></div>' +
    '<p class="aide">Les mesures de cette taille (fiche Shein) sont ajoutées en français dans la description. Temu ne donne pas toujours les mesures : vérifie-les avant de publier.</p>' +
    '<label>3. Sur quel(s) compte(s) Vinted ?</label><div id="comptes">Chargement…</div>' +
    '<div class="ligne" style="margin-top:16px"><button class="principal gros" id="go">✨ Lancer</button>' +
    (ext && extensionAncienne() ? '<span class="erreur">Ton extension est l\'ancienne version (Shein seulement). Pour lire Temu : ouvre <code>chrome://extensions</code> et clique sur la flèche ↻ de « Vinted Auto ».</span>' :
     ext ? '<span class="aide ok">Extension « lecteur Shein et Temu » : OK ✔</span>' : '<span class="erreur">L\'extension n\'est pas installée : <a href="#extension">l\'installer</a> (sinon la lecture des fiches ne peut pas marcher).</span>') +
    '</div><p id="res"></p></div>' +
    '<div class="carte"><h2>Autre façon, depuis Shein ou Temu</h2><p class="aide">Quand tu es sur une fiche Shein ou Temu, clique sur l\'icône de l\'extension Vinted Auto (en haut à droite de Chrome) : la fiche arrive ici avec ton prix et la taille que tu as choisie.</p></div>';
  chargerComptes().then(function (cs) { $("#comptes").innerHTML = casesComptes(cs); brancherCases(); });
  var choix = {};   // lien -> taille choisie
  function liens() {
    return $("#liens").value.split("\n").map(function (l) {
      var m = /https?:\/\/\S+/.exec(l); if (!m) return null;
      var reste = l.replace(m[0], "").trim().toUpperCase(); return { lien: m[0], taille: reste };
    }).filter(Boolean);
  }
  function majTailles() {
    var ls = liens();
    if (!ls.length) { $("#tailles").innerHTML = '<p class="aide">Colle d\'abord tes liens : une ligne par article apparaît ici.</p>'; return; }
    $("#tailles").innerHTML = (ls.length > 1 ? '<div class="ligne" style="margin-bottom:6px"><span class="aide">La même taille pour tous :</span><select id="tous" style="width:auto">' + optionsTailles("") + "</select></div>" : "") +
      '<div class="liste">' + ls.map(function (l, i) {
        var id = (/-p-(\d+)/.exec(l.lien) || /-g-(\d+)\.html/.exec(l.lien) || [])[1] || l.lien.slice(-30);
        var t = choix[l.lien] != null ? choix[l.lien] : (TAILLES.indexOf(l.taille) >= 0 ? l.taille : "");
        return '<div class="ligne lt"><span class="badge">' + (i + 1) + '</span><span class="etire aide" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:60%">Article ' + esc(id) + '</span><select class="st" data-lien="' + esc(l.lien) + '" style="width:auto">' + optionsTailles(t) + "</select></div>";
      }).join("") + "</div>";
    $$(".st").forEach(function (sel) { sel.onchange = function () { choix[sel.dataset.lien] = sel.value; }; });
    if ($("#tous")) $("#tous").onchange = function () { var v = this.value; $$(".st").forEach(function (sel) { sel.value = v; choix[sel.dataset.lien] = v; }); };
  }
  $("#liens").addEventListener("input", majTailles);
  $("#go").onclick = function () {
    var b = this; b.disabled = true;
    var tailles = $$(".st").map(function (sel) { return sel.value; });
    api("POST", "/api/importer", { liens: $("#liens").value, comptes: comptesCoches(), tailles: tailles }).then(function (r) {
      envoyerAExtension(r.produits);
      toast(r.produits.length + " article(s) en préparation : Chrome ouvre les fiches en arrière-plan.", 6000);
      FILTRES.statut = ""; location.hash = "#articles";
    }).catch(function (e) { $("#res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; b.disabled = false; });
  };
}

function pageBrouillon(id) {
  $("#page").innerHTML = '<h1>Nouvel article</h1><div id="b" class="carte">Chargement…</div>';
  Promise.all([api("GET", "/api/brouillons/" + id), chargerComptes()]).then(function (res) {
    var d = res[0], f = d.fiche;
    var tailles = (f.tailles || []).map(function (t) { return t.taille; });
    $("#b").innerHTML = '<div class="ligne" style="align-items:flex-start">' + (f.images[0] ? '<img class="vignette" style="width:110px;height:146px" src="' + esc(f.images[0]) + '" referrerpolicy="no-referrer">' : "") +
      '<div class="etire"><h2>' + esc(f.titre) + '</h2><p class="aide">' + esc(f.couleur) + " · " + esc(f.prix_texte || euros(f.prix)) + "</p></div></div>" +
      "<label>Taille</label><select id=\"taille\"><option value=\"\">— à choisir plus tard —</option>" + tailles.map(function (t) { return "<option" + (t === d.taille || ("(" + t + ")") === d.taille ? " selected" : "") + ">" + esc(t) + "</option>"; }).join("") + "</select>" +
      "<label>Sur quel(s) compte(s) Vinted ?</label>" + casesComptes(res[1]) +
      '<div class="ligne" style="margin-top:16px"><button class="principal gros" id="go">✨ Créer les annonces</button></div><p id="res"></p>';
    if (d.taille && !$("#taille").value) {
      var m = /\(([^)]+)\)/.exec(d.taille); var v = m ? m[1] : d.taille;
      $$("#taille option").forEach(function (o) { if (o.value === v) o.selected = true; });
    }
    brancherCases();
    $("#go").onclick = function () {
      api("POST", "/api/brouillons/" + id + "/valider", { comptes: comptesCoches(), taille: $("#taille").value }).then(function () {
        toast("C'est parti : l'annonce est en cours de rédaction."); location.hash = "#articles";
      }).catch(function (e) { $("#res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; });
    };
  }).catch(function (e) { $("#b").innerHTML = '<p class="erreur">' + esc(e.message) + '</p><a href="#articles">Retour aux articles</a>'; });
}

// ------------------------------------------------------------ page : un article
function pageArticle(h) {
  $("#page").innerHTML = '<p><a href="#articles">← Articles</a></p><div id="a">Chargement…</div>';
  var id = h.id;
  function charger() { return api("GET", "/api/annonces/" + id).then(rendre).catch(function (e) { $("#a").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; }); }
  function rendre(a) {
    if (!$("#a") || lireHash().id !== String(id)) return;
    var f = a.fiche || {};
    var envoyee = ["envoi", "en_file", "publiee"].indexOf(a.statut) >= 0;
    var enCours = a.statut === "lecture" || a.statut === "generation";
    var tailles = (f.tailles || []).map(function (t) { return t.taille; });
    var liensPhotos = (f.images || []).join("\n");
    var html = '<div class="ligne"><h1 class="etire">' + esc(a.titre) + "</h1>" + badge(a.statut) + "</div>" +
      '<p class="aide">Compte : <b>' + esc(a.compte) + "</b>" + (a.lien ? ' · <a href="' + esc(a.lien) + '" target="_blank" rel="noopener">Fiche produit</a>' : "") + (a.variante && a.prix_achat ? " · prix d'achat : " + esc(euros(a.prix_achat)) + " (" + esc(a.variante) + ")" : (f.prix ? " · prix d'achat : " + esc(f.prix_texte || euros(f.prix)) : "")) + (a.cout_eur ? " · coût IA : " + eurosPrecis(a.cout_eur) : "") + "</p>" +
      (a.erreur ? '<div class="carte erreur">' + esc(a.erreur) + (a.statut === "echec" && a.lecture_erreur ? ' <button id="relire">🔄 Relire la fiche</button>' : "") + "</div>" : "") +
      (a.job_info && (a.statut === "en_file" || a.statut === "publiee" || a.statut === "annulee") ? '<div class="carte">Scalency : ' + esc(a.job_info) + (a.vinted_id ? " · annonce Vinted n°" + esc(a.vinted_id) : "") + "</div>" : "") +
      (enCours ? '<div class="carte">⏳ ' + esc(ETAPES[a.statut]) + ' Cette page se met à jour toute seule.' + (a.statut === "lecture" && !extensionPresente() ? ' <span class="erreur">L\'extension n\'est pas installée : <a href="#extension">l\'installer</a>.</span>' : "") + "</div>" : "");
    if (!enCours && f.titre) {
      html += '<div class="grille2"><div>' +
        '<div class="carte"><div class="ligne"><h2 class="etire">Description Vinted</h2><button id="copierTout">📋 Copier titre + description</button></div>' +
        '<label>Titre</label><input id="titre" maxlength="100" value="' + esc(a.titre) + '"' + (envoyee ? " disabled" : "") + ">" +
        '<label>Description</label><textarea id="description" rows="9"' + (envoyee ? " disabled" : "") + ">" + esc(a.description) + "</textarea>" +
        ((f.variantes || []).length > 1 ? '<label>Variante achetée (taille / couleur / modèle)</label><select id="variante"' + (envoyee ? " disabled" : "") + '><option value="">— à choisir —</option>' +
          f.variantes.map(function (v) { return '<option value="' + esc(v.nom) + '"' + (v.nom === a.variante ? " selected" : "") + ">" + esc(v.nom) + (v.prix ? " — " + esc(euros(v.prix)) : "") + (v.stock === 0 ? " (épuisé)" : "") + "</option>"; }).join("") + "</select>" +
          (a.variante_a_choisir && !envoyee ? '<p class="erreur">⚠️ ' + esc(a.variante_a_choisir) + "</p>" : '<p class="aide">Le prix de vente est calculé sur le prix de cette variante' + (a.prix_achat ? " (" + esc(euros(a.prix_achat)) + ")" : "") + ".</p>") : "") +
        '<div class="grille2"><div><label>Prix (€)</label><input id="prix" type="number" step="0.01" min="1" value="' + esc(a.prix) + '"' + (envoyee && a.statut !== "publiee" ? " disabled" : "") + ">" +
          (a.statut === "publiee" ? '<button class="principal" id="prixVinted" style="margin-top:6px">💶 Changer le prix sur Vinted</button>' : "") +
          (a.statut === "en_file" ? '<p class="aide">Pour changer le prix ou autre chose : « Retirer de la file d\'attente » (en bas à droite), modifie, puis republie.</p>' : "") + "</div>" +
        (!tailles.length && a.taille_requise === 0 ? '<div><input type="hidden" id="taille" value="' + esc(a.taille || "") + '"></div></div>' : "<div><label>Taille</label><select id=\"taille\"" + (envoyee ? " disabled" : "") + "><option value=\"\">— à choisir —</option>" + tailles.map(function (t) { return "<option" + (t === a.taille ? " selected" : "") + ">" + esc(t) + "</option>"; }).join("") + "</select>" + (a.taille && !a.size_id && a.taille_requise !== 0 ? '<p class="erreur">Taille non trouvée dans cette catégorie Vinted : change la catégorie.</p>' : "") + "</div></div>") +
        '<label>Catégorie Vinted</label><div class="carte" style="margin:4px 0;padding:8px 12px" id="catactuelle">' + (a.catalogue ? "✔️ " + esc(a.catalogue) : '<span class="erreur">Aucune catégorie : choisis-en une ci-dessous.</span>') + "</div>" +
        (envoyee ? "" : '<input id="catfiltre" placeholder="🔎 Filtrer les catégories (ex : robe, étagère, sac, bijou)">' +
          '<select id="catsel" size="8" style="width:100%;margin-top:6px"><option>Chargement de toutes les catégories…</option></select>' +
          '<p class="aide">Préremplie par l\'IA d\'après le produit. Tu peux choisir n\'importe quelle catégorie Vinted, puis « Enregistrer ».</p>') +
        ((a.attributs_libelles || []).length ? '<p class="aide">Autres champs Vinted (remplis par l\'IA) : <b>' + esc(a.attributs_libelles.join(" · ")) + "</b></p>" : "") +
        '<label>Couleurs (2 max)</label><div class="cases" id="couleurs">' + Object.keys(COULEURS).map(function (k) { var c = a.color_ids.indexOf(Number(k)) >= 0; return '<label class="' + (c ? "coche" : "") + '"><input type="checkbox" value="' + k + '"' + (c ? " checked" : "") + (envoyee ? " disabled" : "") + "> " + COULEURS[k] + "</label>"; }).join("") + "</div>" +
        '<div class="grille2"><div><label>État</label><select id="etat"' + (envoyee ? " disabled" : "") + ">" + Object.keys(ETATS).map(function (k) { return '<option value="' + k + '"' + (Number(k) === a.status_id ? " selected" : "") + ">" + ETATS[k] + "</option>"; }).join("") + "</select></div>" +
        '<div><label>Colis</label><select id="colis"' + (envoyee ? " disabled" : "") + ">" + Object.keys(COLIS).map(function (k) { return '<option value="' + k + '"' + (Number(k) === a.package_size_id ? " selected" : "") + ">" + COLIS[k] + "</option>"; }).join("") + "</select></div></div>" +
        (envoyee ? "" : '<div class="ligne" style="margin-top:14px"><button class="principal" id="enreg">💾 Enregistrer</button><button id="regen">✍️ Réécrire avec l\'IA</button></div>') + "</div>" +
        '<div class="carte"><div class="ligne"><h2 class="etire">Liens des photos de l\'article</h2><button id="copierLiens">📋 Copier les liens</button></div><div class="photos-shein">' +
        (f.images || []).map(function (u, i) { return '<a href="' + esc(u) + '" target="_blank" rel="noopener" title="Ouvrir en grand"><span class="num">' + (i + 1) + '</span><img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer"></a>'; }).join("") + "</div>" +
        '<p class="aide">Clique sur une photo pour l\'ouvrir en grand (clic droit › Enregistrer l\'image).</p></div>' +
        "</div><div>" + blocPhotos(a) +
        '<div class="carte"><h2>Publication</h2>' + actions(a) + '<p id="msg" class="aide">' + esc(a.essai || "") + "</p></div>" +
        "</div></div>";
    }
    $("#a").innerHTML = html;
    if ($("#relire")) $("#relire").onclick = function () { api("POST", "/api/produits/" + a.produit_id + "/relire").then(function () { relancerLectures(); toast("Relecture lancée."); charger(); }).catch(function (e) { toast(e.message); }); };
    if (enCours || !f.titre) return;
    $("#copierTout").onclick = function () { copier($("#titre").value + "\n\n" + $("#description").value, "Titre + description"); };
    $("#copierLiens").onclick = function () { copier(liensPhotos, "Liens des photos"); };
    brancherPhotos(a, charger);
    $$("#couleurs input").forEach(function (c) { c.onchange = function () { c.parentNode.classList.toggle("coche", c.checked); if ($$("#couleurs input:checked").length > 2) { c.checked = false; c.parentNode.classList.remove("coche"); toast("2 couleurs maximum."); } }; });
    brancherActions(a, charger);
    if ($("#prixVinted")) $("#prixVinted").onclick = function () {
      var p = parseFloat(String($("#prix").value).replace(",", "."));
      if (!(p >= 1)) { toast("Indique un prix d'au moins 1 €."); return; }
      if (!confirm("Changer le prix de cette annonce sur Vinted : " + euros(a.prix) + " → " + euros(p) + " ? (elle n'est pas republiée)")) return;
      api("POST", "/api/annonces/" + id, { prix: p }).then(function () { toast("Nouveau prix envoyé ✔ Scalency le change dans quelques minutes.", 6000); charger(); }).catch(function (e) { toast(e.message, 8000); });
    };
    if (envoyee) return;
    var catChoisie = null;
    function remplirCats(filtre) {
      var mots = (filtre || "").toLowerCase().split(/\s+/).filter(Boolean);
      var liste = (ETAT.toutesCats || []).filter(function (c) { var t = c.chemin.toLowerCase(); return mots.every(function (m) { return t.indexOf(m) >= 0; }) || c.id === (catChoisie || a.catalog_id); });
      var groupes = {}, ordre = [];
      liste.forEach(function (c) {
        var parts = c.chemin.split(" > "), g = parts.slice(0, 2).join(" › ");
        if (!groupes[g]) { groupes[g] = []; ordre.push(g); }
        groupes[g].push(c);
      });
      $("#catsel").innerHTML = ordre.map(function (g) {
        return '<optgroup label="' + esc(g) + '">' + groupes[g].map(function (c) {
          var parts = c.chemin.split(" > ");
          return '<option value="' + c.id + '"' + (c.id === (catChoisie || a.catalog_id) ? " selected" : "") + ">" + esc(parts.slice(2).join(" › ") || parts[parts.length - 1]) + "</option>";
        }).join("") + "</optgroup>";
      }).join("") || "<option disabled>Aucune catégorie ne correspond.</option>";
    }
    (ETAT.toutesCats ? Promise.resolve() : api("GET", "/api/categories?tout=1").then(function (r) { ETAT.toutesCats = r.categories; }))
      .then(function () { if ($("#catsel")) remplirCats(""); })
      .catch(function (e) { if ($("#catsel")) $("#catsel").innerHTML = "<option disabled>" + esc(e.message) + "</option>"; });
    $("#catfiltre").oninput = function () { remplirCats(this.value.trim()); };
    $("#catsel").onchange = function () {
      catChoisie = Number(this.value);
      var c = (ETAT.toutesCats || []).filter(function (x) { return x.id === catChoisie; })[0];
      $("#catactuelle").innerHTML = "➡️ " + esc(c ? c.chemin : "") + ' <span class="aide">(clique sur « Enregistrer » pour valider)</span>';
    };
    if ($("#variante")) $("#variante").onchange = function () {
      var nom = this.value; if (!nom) return;
      api("POST", "/api/annonces/" + id + "/variante", { nom: nom }).then(function () { toast("Variante enregistrée ✔ (prix et texte mis à jour)"); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
    var titre0 = a.titre, desc0 = a.description, taille0 = a.taille;
    $("#enreg").onclick = function () {
      var corps = { prix: $("#prix").value, status_id: $("#etat").value, package_size_id: $("#colis").value, color_ids: $$("#couleurs input:checked").map(function (c) { return Number(c.value); }) };
      if (catChoisie) corps.catalog_id = catChoisie;
      if ($("#taille").value !== taille0) corps.taille = $("#taille").value;
      else {
        if ($("#titre").value !== titre0) corps.titre = $("#titre").value;
        if ($("#description").value !== desc0) corps.description = $("#description").value;
      }
      api("POST", "/api/annonces/" + id, corps).then(function () { toast("Enregistré ✔"); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
    $("#regen").onclick = function () {
      if (!confirm("Réécrire le titre et la description avec l'IA ? (tes modifications seront remplacées)")) return;
      api("POST", "/api/annonces/" + id + "/regenerer").then(function () { toast("Réécriture en cours…"); charger(); }).catch(function (e) { toast(e.message); });
    };
  }
  charger();
  ETAT.minuteur = setInterval(function () {
    var actif = document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].indexOf(document.activeElement.tagName) >= 0;
    var badgeEl = $(".badge"); var st = badgeEl ? badgeEl.className : "";
    if (!actif && /b-(lecture|generation|envoi|en_file)/.test(st)) charger();
  }, 5000);
}

function actions(a) {
  var b = "";
  if (a.statut === "prete" || a.statut === "echec" || a.statut === "annulee") {
    b += '<button id="essai">🧪 Essai à blanc</button> <button class="principal" id="publier">🚀 Publier sur Vinted</button> ';
  }
  if (a.statut === "a_photographier") b += '<p class="aide">Il faut d\'abord les 2 photos.</p>';
  if (a.statut === "en_file") b += '<button class="danger" id="annuler">✋ Retirer de la file d\'attente</button> ';
  if (a.statut === "publiee") b += '<button class="danger" id="retirerVinted">❌ Supprimer l\'annonce de Vinted</button> ';
  if (["envoi", "en_file"].indexOf(a.statut) < 0) b += '<button class="danger" id="supprimer">🗑️ Supprimer de la liste</button>';
  if (a.statut === "echec" && /Doublon/.test(a.erreur)) b += '<div class="sep"></div><button id="forcer">Publier quand même (je suis sûr que ce n\'est pas un doublon)</button>';
  return '<div class="ligne">' + b + "</div>";
}

function brancherActions(a, recharger) {
  var id = a.id;
  if ($("#essai")) $("#essai").onclick = function () {
    $("#msg").textContent = "Essai en cours (envoi des photos puis vérification par Scalency)…";
    api("POST", "/api/annonces/" + id + "/essai").then(function (r) { $("#msg").textContent = r.message; }).catch(function (e) { $("#msg").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; });
  };
  if ($("#publier")) $("#publier").onclick = function () {
    if (!confirm("Publier cette annonce sur Vinted via Scalency ?")) return;
    api("POST", "/api/publier", { ids: [id] }).then(function (r) { toast(r.message, 5000); setTimeout(recharger, 1500); }).catch(function (e) { toast(e.message, 6000); });
  };
  if ($("#forcer")) $("#forcer").onclick = function () {
    if (!confirm("Vraiment publier ? Vinted sanctionne les doublons.")) return;
    api("POST", "/api/publier", { ids: [id], ignorer_doublon: true }).then(function (r) { toast(r.message); setTimeout(recharger, 1500); }).catch(function (e) { toast(e.message); });
  };
  if ($("#annuler")) $("#annuler").onclick = function () {
    if (!confirm("Retirer cette annonce de la file d'attente de Scalency ? Elle ne sera pas publiée (tu pourras la modifier et la republier).")) return;
    api("POST", "/api/annonces/" + id + "/annuler").then(function () { toast("Retirée de la file ✔ Tu peux la modifier puis la republier.", 6000); recharger(); }).catch(function (e) { toast(e.message, 8000); });
  };
  if ($("#retirerVinted")) $("#retirerVinted").onclick = function () {
    if (!confirm("Supprimer cette annonce de Vinted ? Elle disparaîtra de ton compte (cette action ne peut pas être annulée). Elle restera dans ta liste pour pouvoir la republier.")) return;
    api("POST", "/api/annonces/" + id + "/retirer-vinted").then(function (r) { toast(r.message || "Suppression demandée ✔", 7000); recharger(); }).catch(function (e) { toast(e.message, 8000); });
  };
  if ($("#supprimer")) $("#supprimer").onclick = function () {
    if (!confirm("Supprimer cet article de la liste ? (rien n'est supprimé sur Vinted)")) return;
    api("POST", "/api/annonces/" + id + "/supprimer").then(function () { location.hash = "#articles"; }).catch(function (e) { toast(e.message); });
  };
}

// Bloc « photos Gemini » : images + prompts + dépôt (utilisé par la page article et la page photos)
function dejaTelecharge(produitId) { try { return !!localStorage.getItem("va_tel_" + produitId); } catch (e) { return false; } }
function noterTelecharge(produitId) { try { localStorage.setItem("va_tel_" + produitId, "1"); } catch (e) { /* rien */ } }

function blocPhotos(a) {
  var envoyee = ["envoi", "en_file", "publiee"].indexOf(a.statut) >= 0;
  var local = ETAT.etat && ETAT.etat.local;
  var estObjet = a.style_photo === "objet" || a.style_photo === "autre";   // pas porté par la femme du compte
  var objet = estObjet && !a.fond_compte;   // objet en cadrage serré, mis en situation seul : pas de scène du compte
  var vues = a.vues || { face: "Photo de FACE", dos: "Photo de DOS" };
  if (objet) a = Object.assign({}, a, { scene: "", fond: "", modele: "" });
  else if (estObjet) a = Object.assign({}, a, { modele: "" });   // objet dans le décor du compte : jamais la photo de la modèle
  var choixFond = estObjet && !envoyee
    ? ' <button class="petit" data-fond-compte="' + (a.fond_compte ? "0" : "1") + '">' + T(a.fond_compte ? "Mise en situation sans le décor du compte" : "Mettre dans le décor du compte") + "</button>" +
      ' <span class="aide">' + T(a.fond_compte_manuel ? "(choisi à la main)" : "(détecté automatiquement)") + "</span>"
    : "";
  var n = 1, vignettes = "";
  if (a.scene) { vignettes += '<figure><img src="' + img(a.scene) + '">' + T("Image") + " " + n + " : " + T("scène") + "</figure>"; n++; }
  else {
    if (a.fond) { vignettes += '<figure><img src="' + img(a.fond) + '">' + T("Image") + " " + n + " : fond</figure>"; n++; }
    if (a.modele) { vignettes += '<figure><img src="' + img(a.modele) + '">' + T("Image") + " " + n + " : modèle</figure>"; n++; }
  }
  (a.images_article || []).forEach(function (u, i) { vignettes += '<figure class="retirable"><a href="' + esc(u) + '" target="_blank" rel="noopener"><img src="' + esc(u) + '" referrerpolicy="no-referrer"></a>' + (envoyee ? "" : '<button class="croix" data-retirer="' + esc(u) + '" title="' + T("Retirer cette image") + '">✕</button>') + T("Image") + " " + (n + i) + " : " + T("article") + "</figure>"; });
  var deja = dejaTelecharge(a.produit_id) && (a.scene || a.fond || a.modele);
  var zip = "/api/annonces/" + a.id + "/images.zip";
  var boutons = local
    ? '<button class="' + (deja ? "" : "principal ") + 'img-ouvrir" data-quoi="tout">' + T("📂 Ouvrir les images") + " (" + (n - 1 + (a.images_article || []).length) + ")</button>" +
      ((a.scene || a.fond || a.modele) ? '<button class="' + (deja ? "principal " : "") + 'img-ouvrir" data-quoi="scene">' + T("Scène du compte seulement") + "</button>" : "") +
      ' <a class="aide img-zip" href="' + zip + '?quoi=tout" download>' + T("ou en ZIP") + "</a>"
    : '<a class="bouton ' + (deja ? "" : "principal ") + 'img-zip" href="' + zip + '?quoi=tout" download>' + T("⬇️ Télécharger les images (ZIP)") + "</a>" +
      ((a.scene || a.fond || a.modele) ? '<a class="bouton ' + (deja ? "principal " : "") + 'img-zip" data-quoi="scene" href="' + zip + '?quoi=scene" download>' + T("Scène du compte seulement") + "</a>" : "");
  function depot(vue, titre) {
    var p = a["photo_" + vue];
    return '<div class="depot ' + (p ? "rempli" : "") + '" data-vue="' + vue + '">' + (p ? '<img src="' + img(p) + '">' : "<b>" + T(titre) + "</b><span>" + T("Glisse la photo ici") + "<br>" + T("ou clique, ou Ctrl+V") + "</span>") + "</div>";
  }
  function etape(num, vue, titre) {
    return '<div><div class="ligne"><h3 class="etire">' + num + " " + T(titre) + '</h3><button class="cp principal" data-v="' + vue + '">' + T("📋 Copier le prompt") + "</button></div>" +
      '<details><summary class="aide">' + T("Voir le prompt") + "</summary>" + (LANGUE === "en" ? '<p class="aide">' + T("Le prompt est en français : Gemini le comprend très bien.") + "</p>" : "") + '<div class="prompt">' + esc(a["prompt_" + vue]) + "</div></details>" +
      (envoyee ? (a["photo_" + vue] ? '<img style="width:100%;border-radius:8px" src="' + img(a["photo_" + vue]) + '">' : "") : depot(vue, titre)) + "</div>";
  }
  var cleGemini = ETAT.etat && ETAT.etat.cles && (ETAT.etat.cles.GEMINI_API_KEY || ETAT.etat.cles.OPENAI_API_KEY);
  var auto = a.photos_auto_en_cours
    ? '<p class="ok" id="auto-encours-' + a.id + '">' + T("🤖 Les photos se créent toutes seules (1 à 3 minutes)… La page se met à jour toute seule.") + "</p>"
    : (!envoyee && cleGemini && !(a.photo_face && a.photo_dos)
      ? '<div class="ligne"><button class="principal" data-auto="1">' + T("🤖 Créer les photos automatiquement") + '</button> <span class="aide">' + T("ou fais-les à la main ci-dessous") + "</span></div>"
      : "");
  if (!a.photos_auto_en_cours && (a.erreur || "").indexOf("Photos auto") === 0) auto += '<p class="erreur">' + esc(a.erreur) + "</p>";
  return '<div class="carte"><h2>' + T("Photos Gemini") + "</h2>" + auto +
    (a.famille_libelle ? '<p class="aide">' + T("Type de produit détecté") + " : <b>" + esc(T(a.famille_libelle)) + "</b>" +
      (a.style_photo === "autre" && a.porteur ? " · " + T("porté par") + " " + esc(a.porteur) : "") + (objet ? " · " + T("les photos le montrent en situation, sans la scène du compte.") : "") +
      (estObjet && !objet ? " · " + T("photographié dans le décor du compte (champ large), sans la modèle.") : "") + choixFond + "</p>" : "") +
    (!objet && !a.scene && !a.fond && !a.modele ? '<p class="erreur">' + T("Ce compte n'a pas encore de scène (fond + modèle). Le prompt décrit alors une scène par défaut.") + (ETAT.role === "admin" ? ' <a href="#comptes">→ Comptes</a>' : "") + "</p>" : "") +
    '<h3>① ' + T("Images à mettre dans Gemini") + '</h3><div class="images-compte">' + vignettes + "</div>" +
    (envoyee ? "" : '<div class="ligne" style="margin-top:8px">' + boutons + "</div>" +
      (deja ? '<p class="aide ok">' + T("Les photos de cet article sont déjà téléchargées (pour un autre compte) : prends seulement la scène de ce compte.") + "</p>" : "") +
      '<p class="aide">' + T("Dans Gemini : clique sur ＋, choisis les fichiers, sélectionne-les tous (Ctrl+A) puis Ouvrir. L'ordre n'a pas d'importance.") + " " + T("Modèle Gemini : outil « Créer des images » 🍌 avec le modèle « Pro » (Nano Banana Pro).") + "</p>") +
    '<div class="grille2" style="margin-top:6px">' + etape("②", "face", vues.face) + etape("③", "dos", vues.dos) + "</div>" +
    (envoyee ? "" : '<p class="aide">' + T("Astuce : dans Gemini, clic droit sur la photo › Copier l'image, puis passe la souris sur la zone et fais Ctrl+V.") + "</p>" +
      ((a.photo_face || a.photo_dos) ? '<div class="ligne"><button data-act="refaire">' + T("🔁 Refaire les photos") + "</button></div>" : "")) +
    "</div>";
}

function brancherPhotos(a, recharger, racine) {
  var r = racine || document;
  $$(".cp", r).forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); copier(b.dataset.v === "face" ? a.prompt_face : a.prompt_dos, T(b.dataset.v === "face" ? "Prompt face" : "Prompt dos")); }; });
  $$(".img-ouvrir", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true; toast(T("Préparation des images…"));
      api("POST", "/api/annonces/" + a.id + "/images/ouvrir", { quoi: b.dataset.quoi }).then(function () {
        if (b.dataset.quoi === "tout") noterTelecharge(a.produit_id);
        toast(T("Dossier ouvert : sélectionne toutes les images et glisse-les dans Gemini."), 6000); b.disabled = false;
      }).catch(function (e) { toast(e.message, 8000); b.disabled = false; });
    };
  });
  $$("[data-retirer]", r).forEach(function (b) {
    b.onclick = function (e) {
      e.preventDefault(); e.stopPropagation(); b.disabled = true;
      api("POST", "/api/produits/" + a.produit_id + "/retirer-image", { url: b.dataset.retirer }).then(function () { toast(T("Image retirée ✔")); recharger(); }).catch(function (er) { toast(er.message, 6000); b.disabled = false; });
    };
  });
  $$("[data-fond-compte]", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/produits/" + a.produit_id + "/fond-compte", { actif: b.dataset.fondCompte === "1" }).then(function () { toast(T("Prompts mis à jour ✔")); recharger(); }).catch(function (er) { toast(er.message, 6000); b.disabled = false; });
    };
  });
  $$(".img-zip", r).forEach(function (l) { l.addEventListener("click", function () { if (l.dataset.quoi !== "scene") noterTelecharge(a.produit_id); }); });
  $$(".depot", r).forEach(function (z) {
    zoneDepot(z, function (fichier) {
      if (!/^image\/(jpeg|png|webp)$/.test(fichier.type)) return toast(T("Format refusé : JPG, PNG ou WEBP."));
      z.innerHTML = T("Envoi…");
      api("POST", "/api/annonces/" + a.id + "/photo/" + z.dataset.vue, undefined, fichier).then(function () { toast(T("Photo enregistrée ✔")); recharger(); }).catch(function (e) { toast(e.message, 6000); recharger(); });
    });
  });
  $$("[data-auto]", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/annonces/" + a.id + "/photos-auto").then(function () { toast(T("C'est parti : les photos sont en cours de création.")); recharger(); })
        .catch(function (e) { toast(e.message, 8000); b.disabled = false; });
    };
  });
  var enCours = document.getElementById("auto-encours-" + a.id);
  if (enCours) setTimeout(function () { if (document.body.contains(enCours)) recharger(); }, 15000);
  $$("[data-act]", r).forEach(function (b) {
    b.onclick = function () {
      api("POST", "/api/annonces/" + a.id + "/refaire").then(function () { toast(T("Photos effacées : tu peux les refaire.")); recharger(); }).catch(function (e) { toast(e.message, 6000); });
    };
  });
}

// ------------------------------------------------------------ page : photos (employée)
function pagePhotos() {
  $("#page").innerHTML = '<h1>' + T("Photos à faire") + '</h1><p class="aide">' + T("Pour chaque article : ① prends les images, ② copie le 1er prompt dans Gemini avec les images, ③ dépose la photo obtenue, ④ pareil pour la 2e photo. C'est tout : l'article passe tout seul en « Prête ».") + '</p><div id="pl"><p class="vide">…</p></div>';
  function bloc(a) {
    var fini = a.statut !== "a_photographier";
    return '<div class="bloc" id="b' + a.id + '"><h2>' + (fini ? "✅ " : "") + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" +
      (fini ? '<p class="aide ok">' + T("Terminé. Merci !") + "</p>" : blocPhotos(a)) + "</div>";
  }
  function brancher(a) {
    var el = $("#b" + a.id); if (!el) return;
    brancherPhotos(a, function () {
      api("GET", "/api/annonces/" + a.id).then(function (n) {
        var vieux = $("#b" + a.id); if (!vieux) return;
        var tmp = document.createElement("div"); tmp.innerHTML = bloc(n); vieux.replaceWith(tmp.firstChild); brancher(n);
      });
    }, el);
  }
  function charger() {
    api("GET", "/api/annonces?statut=a_photographier").then(function (r) {
      var pl = $("#pl"); if (!pl) return;
      if (!r.annonces.length) { pl.innerHTML = '<p class="vide">' + T("🎉 Aucune photo à faire pour le moment.") + "</p>"; return; }
      var ids = r.annonces.slice(0, 15).map(function (a) { return a.id; });
      Promise.all(ids.map(function (i) { return api("GET", "/api/annonces/" + i); })).then(function (liste) {
        var pl2 = $("#pl"); if (!pl2) return;
        pl2.innerHTML = liste.map(bloc).join("") +
          (r.annonces.length > 15 ? '<p class="aide">' + T("… et") + " " + (r.annonces.length - 15) + " " + T("autres après celles-ci.") + ' <button id="suite">' + T("Afficher la suite") + "</button></p>" : "");
        liste.forEach(brancher);
        if ($("#suite")) $("#suite").onclick = charger;
      });
    }).catch(function (e) { var pl = $("#pl"); if (pl) pl.innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  charger();
}

// ------------------------------------------------------------ page : comptes (fond + modèle)
function pageComptes() {
  $("#page").innerHTML = '<div class="ligne"><h1 class="etire">Comptes Vinted</h1><button id="sync">🔄 Mettre à jour la liste depuis Scalency</button></div>' +
    '<p class="aide">Chaque compte a <b>une seule scène</b> : la même femme dans le même décor, en <b>une seule image</b> (fond + modèle ensemble). Toutes les photos du compte partent de cette scène : Gemini remplace seulement la tenue par l\'article.</p><div id="lc"><p class="vide">Chargement…</p></div>';
  $("#sync").onclick = function () {
    this.disabled = true;
    api("POST", "/api/comptes/synchroniser").then(function (r) { toast(r.nombre + " comptes lus dans Scalency."); pageComptes(); }).catch(function (e) { toast(e.message, 6000); $("#sync").disabled = false; });
  };
  chargerComptes().then(function (cs) {
    if (!cs.length) { $("#lc").innerHTML = '<p class="vide">Aucun compte. Remplis ta clé Scalency dans <a href="#reglages">Réglages</a>, puis clique sur « Mettre à jour la liste ».</p>'; return; }
    var relies = cs.filter(function (c) { return c.relie; }), autres = cs.filter(function (c) { return !c.relie; });
    $("#lc").innerHTML = relies.map(carteCompte).join("") +
      (autres.length ? '<details class="carte"><summary>' + autres.length + " compte(s) non reliés à Scalency Plugin (ils ne peuvent pas publier)</summary><p class=\"aide\">" + autres.map(function (c) { return esc(c.login); }).join(", ") + "</p></details>" : "");
    relies.forEach(brancherCompte);
  });
}

function carteCompte(c) {
  var f = c.scene_fichier;
  var ancien = !f && (c.fond_fichier || c.modele_fichier);
  return '<div class="carte" id="c-' + esc(c.id) + '"><div class="ligne"><h2 class="etire">' + esc(c.login) + "</h2>" +
    '<label style="margin:0;font-weight:500"><input type="checkbox" data-actif ' + (c.actif ? "checked" : "") + ' style="width:auto"> utiliser ce compte</label></div>' +
    '<div class="grille2"><div><h3>🖼️👩 Scène du compte (fond + modèle)</h3>' +
    '<div class="depot ' + (f ? "rempli" : "") + '" data-quoi="scene">' + (f ? '<img src="' + img(f) + '">' : "<b>Glisse ici l'image de la scène</b><span>(la femme dans son décor) ou clique pour la choisir</span>") + "</div>" +
    (f ? '<button class="danger petit" data-suppr="scene">Retirer l\'image</button>' : "") +
    (ancien ? '<p class="aide">Ce compte utilise encore l\'ancien fond / modèle séparés, en attendant une scène.</p>' : "") +
    "</div><div><h3>✨ Pas encore d'image ? Génère-la dans Gemini</h3>" +
    '<label>Ton idée (décor + femme, en quelques mots)</label><input data-idee="scene" placeholder="ex : jardin avec terrasse en bois, femme mince, cheveux châtains, bracelets">' +
    '<button data-gen="scene" style="margin-top:6px">Générer le prompt</button>' +
    (c.prompt_scene ? '<div class="prompt" style="margin-top:6px">' + esc(c.prompt_scene) + '</div><button data-cpp="scene" class="principal">📋 Copier ce prompt</button>' : "") +
    "<p class=\"aide\">Colle ce prompt dans Gemini (outil « Créer des images », modèle « Pro »), télécharge l'image, puis glisse-la dans la zone à gauche.</p>" +
    "<label>Ce qu'on voit sur la scène (rempli par l'IA quand tu déposes l'image, modifiable)</label>" +
    '<textarea rows="2" data-desc="scene_description" placeholder="ex : terrasse en bois, haie verte ; femme fine, peau claire, cheveux châtains, bracelets fins">' + esc(c.scene_description) + "</textarea>" +
    '<button data-save>💾 Enregistrer la description</button></div></div>' +
    '<div class="sep"></div><div class="grille2"><div><h3>🙂 Photo de profil du compte</h3>' +
    '<div class="depot profil ' + (c.profil_fichier ? "rempli" : "") + '" data-quoi="profil">' + (c.profil_fichier ? '<img src="' + img(c.profil_fichier) + '">' : "<b>Glisse ici la photo de profil</b><span>ou clique pour la choisir</span>") + "</div>" +
    (c.profil_fichier ? '<div class="ligne"><a class="bouton petit" href="' + img(c.profil_fichier) + '" download>⬇️ Télécharger</a><button class="danger petit" data-suppr="profil">Retirer l\'image</button></div>' : "") +
    "</div><div>" + (c.profil_fichier ? '<p class="aide">Mets cette photo sur le profil Vinted du compte (Profil › Modifier le profil › Photo).</p>' :
      "<h3>✨ Pas encore de photo de profil ? Génère-la dans Gemini</h3>" +
      (f ? '<p class="aide">1. <a href="' + img(f) + '" download>Télécharge la scène du compte</a> et joins-la dans Gemini. 2. Colle ce prompt (outil « Créer des images », modèle « Pro »). 3. Glisse la photo obtenue dans la zone à gauche.</p>'
         : '<p class="aide">Ajoute d\'abord la scène du compte (au-dessus) : la photo de profil reprend la même femme et le même décor.</p>') +
      '<div class="prompt">' + esc(c.prompt_profil) + '</div><button data-cpp="profil" class="principal" style="margin-top:6px">📋 Copier ce prompt</button>') +
    "</div></div></div>";
}

function brancherCompte(c) {
  var el = document.getElementById("c-" + c.id);
  var url = "/api/comptes/" + encodeURIComponent(c.id);
  function maj() { chargerComptes().then(function (cs) { var n = cs.filter(function (x) { return x.id === c.id; })[0]; var actuel = document.getElementById("c-" + c.id); if (!n || !actuel) return; var tmp = document.createElement("div"); tmp.innerHTML = carteCompte(n); actuel.replaceWith(tmp.firstChild); brancherCompte(n); }); }
  $$(".depot", el).forEach(function (z) {
    zoneDepot(z, function (f) {
      if (!/^image\/(jpeg|png|webp)$/.test(f.type)) return toast("Format refusé : JPG, PNG ou WEBP.");
      z.innerHTML = "Envoi…";
      api("POST", url + "/image/" + z.dataset.quoi, undefined, f).then(function () { toast("Image enregistrée ✔"); maj(); }).catch(function (e) { toast(e.message, 6000); maj(); });
    });
  });
  $$("[data-suppr]", el).forEach(function (b) { b.onclick = function () { api("POST", url + "/image/" + b.dataset.suppr + "?supprimer=1").then(maj).catch(function (e) { toast(e.message); }); }; });
  $$("[data-gen]", el).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true; b.textContent = "Génération…";
      api("POST", url + "/prompt/" + b.dataset.gen, { idee: $('[data-idee="' + b.dataset.gen + '"]', el).value }).then(maj)
        .catch(function (e) { toast(e.message, 6000); b.disabled = false; b.textContent = "Générer le prompt"; });
    };
  });
  $$("[data-cpp]", el).forEach(function (b) { b.onclick = function () { copier(c["prompt_" + b.dataset.cpp], "Prompt"); }; });
  $("[data-actif]", el).onchange = function () { api("POST", url, { actif: this.checked }).then(function () { toast("Enregistré ✔"); }); };
  $("[data-save]", el).onclick = function () {
    var d = {}; $$("[data-desc]", el).forEach(function (t) { d[t.dataset.desc] = t.value; });
    api("POST", url, d).then(function () { toast("Enregistré ✔ (prompts mis à jour)"); }).catch(function (e) { toast(e.message); });
  };
}

// ------------------------------------------------------------ page : réglages
function pageReglages() {
  $("#page").innerHTML = '<h1>Réglages</h1><div id="r">Chargement…</div>';
  api("GET", "/api/reglages").then(function (d) {
    var c = d.cles, g = d.reglages;
    function cle(k, aide, test) {
      return "<label>" + esc(c[k].libelle) + (c[k].rempli ? ' <span class="ok">✔ remplie</span>' : ' <span class="erreur">à remplir</span>') + "</label>" +
        '<div class="ligne"><input class="etire" data-cle="' + k + '" type="' + (k === "SUPABASE_URL" ? "text" : "password") + '" placeholder="' + esc(c[k].rempli ? "Actuelle : " + c[k].apercu + " (laisse vide pour la garder)" : "Colle-la ici") + '">' +
        (test ? '<button data-test="' + test + '">Tester</button>' : "") + "</div><p class=\"aide\">" + aide + "</p>";
    }
    $("#r").innerHTML =
      '<div class="carte"><h2>🔑 Tes clés</h2><p class="aide">Elles restent uniquement sur ce PC (fichier .env dans <code>' + esc(ETAT.etat.donnees) + "</code>), jamais sur GitHub.</p>" +
      cle("ANTHROPIC_API_KEY", 'Sur <a href="https://console.anthropic.com/settings/keys" target="_blank">console.anthropic.com</a> › API Keys › Create Key. Commence par <code>sk-ant-</code>.', "anthropic") +
      cle("GEMINI_API_KEY", 'Pour que les photos se fassent toutes seules. Sur <a href="https://aistudio.google.com/apikey" target="_blank">aistudio.google.com/apikey</a> › Create API key, puis active la facturation (les photos sont payantes, environ 0,13 $ chacune en Pro). Commence en général par <code>AIza</code>.', "gemini") +
      cle("OPENAI_API_KEY", 'Si tu préfères que ce soit ChatGPT qui fasse les photos. Sur <a href="https://platform.openai.com/api-keys" target="_blank">platform.openai.com/api-keys</a> › Create new secret key, puis ajoute du crédit dans Billing (de 0,01 à 0,17 $ la photo selon la qualité choisie plus bas). Commence par <code>sk-</code>. Ce n\'est pas ton abonnement ChatGPT : c\'est un compte API séparé.', "openai") +
      cle("SCALENCY_API_KEY", "Dans Scalency › Paramètres › Clé API. Commence par <code>scal_live_</code>.", "scalency") +
      cle("SUPABASE_URL", 'Sur <a href="https://supabase.com/dashboard" target="_blank">supabase.com</a> : ouvre ton projet › Project Settings › Data API › « Project URL » (ex : https://abcd.supabase.co).', "") +
      cle("SUPABASE_KEY", "Même endroit : Project Settings › API Keys › la clé <b>secret</b> (ou « service_role »). Elle sert à héberger les photos.", "supabase") +
      '<button class="principal" id="sauver">💾 Enregistrer les clés</button> <span id="rt" class="aide"></span></div>' +
      '<div class="carte"><h2>💶 Prix et annonces</h2><div class="grille3">' +
      '<div><label>Prix Vinted = prix d\'achat (Shein, Temu) ×</label><input data-r="prix_coef" value="' + esc(g.prix_coef) + '"></div>' +
      '<div><label>+ (en €)</label><input data-r="prix_ajout" value="' + esc(g.prix_ajout) + '"></div>' +
      '<div><label>Prix minimum (€)</label><input data-r="prix_min" value="' + esc(g.prix_min) + '"></div></div>' +
      '<p class="aide">Le prix est ensuite arrondi en ,90 « psychologique » à 2 € près : 39,90 plutôt que 40,90. Tu peux toujours changer le prix d\'une annonce.</p>' +
      '<div class="grille3"><div><label>État par défaut</label><select data-r="etat_id">' + Object.keys(ETATS).map(function (k) { return '<option value="' + k + '"' + (k === String(g.etat_id) ? " selected" : "") + ">" + ETATS[k] + "</option>"; }).join("") + "</select></div>" +
      '<div><label>Taille de colis par défaut</label><select data-r="colis_id">' + Object.keys(COLIS).map(function (k) { return '<option value="' + k + '"' + (k === String(g.colis_id) ? " selected" : "") + ">" + COLIS[k] + "</option>"; }).join("") + "</select></div>" +
      '<div><label>Minutes entre 2 publications d\'un même compte</label><input data-r="espacement_min" value="' + esc(g.espacement_min) + '"></div></div>' +
      '<label><input type="checkbox" data-r="publier_auto" style="width:auto"' + (g.publier_auto === "1" ? " checked" : "") + "> Publier automatiquement dès que les photos sont validées</label>" +
      '<label><input type="checkbox" data-r="photos_auto" style="width:auto"' + (g.photos_auto !== "0" ? " checked" : "") + "> 🤖 Créer les photos automatiquement (il faut la clé du moteur choisi)</label>" +
      '<div><label>Qui fait les photos ?</label><select data-r="photos_moteur">' +
      [["gemini", "Gemini (Google)"], ["openai", "ChatGPT (OpenAI)"]]
        .map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === (g.photos_moteur || "gemini") ? " selected" : "") + ">" + m[1] + "</option>"; }).join("") + "</select></div>" +
      '<div><label>Modèle ChatGPT pour les photos</label><select data-r="openai_modele">' +
      [["gpt-image-2.6-sunburst", "GPT Image 2.6 Sunburst : le plus récent, conseillé par OpenAI (recommandé)"], ["gpt-image-2.6-flare", "GPT Image 2.6 Flare : le plus récent, plus rapide"], ["gpt-image-2.5-sunburst", "GPT Image 2.5 Sunburst : version précédente"]]
        .map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === (g.openai_modele || "gpt-image-2.6-sunburst") ? " selected" : "") + ">" + m[1] + "</option>"; }).join("") + "</select></div>" +
      '<div><label>Qualité des photos ChatGPT</label><select data-r="openai_qualite">' +
      (function () {
        var mesures = {}; try { mesures = JSON.parse(g.openai_couts || "{}"); } catch (e) { /* rien */ }
        var mod = g.openai_modele || "gpt-image-2.6-sunburst";
        function prixDe(q, estim) {
          var v = mesures[mod + "|" + q];
          return v != null ? "prix réel mesuré : " + v.toFixed(3).replace(".", ",") + " $ la photo" : "≈ " + estim + " $ la photo (estimation)";
        }
        return [["low", "Basse", "0,01", "brouillon, détails moins nets"], ["medium", "Moyenne", "0,05", "bon compromis"], ["high", "Haute", "0,17", "la plus fidèle et la plus nette"]]
          .map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === (g.openai_qualite || "medium") ? " selected" : "") + ">" + m[1] + " : " + prixDe(m[0], m[2]) + " (" + m[3] + ")</option>"; }).join("");
      })() + "</select>" +
      '<p class="aide">OpenAI ne donne pas de prix fixe par photo pour ces modèles : le logiciel calcule le vrai prix de chaque photo (photos du produit envoyées comprises) et l\'affiche ici après la 1re photo. Une annonce = 2 photos.</p></div>' +
      '<div><label>Modèle Gemini pour les photos</label><select data-r="gemini_modele">' +
      [["gemini-3-pro-image", "Nano Banana Pro : meilleure fidélité au produit (≈ 0,13 $ la photo)"], ["gemini-nano-banana-2.1", "Nano Banana 2.1 : bonne qualité, moins cher (≈ 0,05 $ la photo)"]]
        .map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === (g.gemini_modele || "gemini-3-pro-image") ? " selected" : "") + ">" + m[1] + "</option>"; }).join("") + "</select></div>" +
      '<button class="principal" id="sauverR">💾 Enregistrer</button></div>' +
      '<div class="carte" id="carteAcces"><h2>👩‍💻 Accès de ton employée</h2><p class="aide">Elle ouvre le site depuis son ordinateur, avec un mot de passe, et ne voit que la page <b>Photos</b>. Ce PC doit rester allumé avec Vinted Auto lancé.</p>' +
      "<h3>1. Choisis son mot de passe</h3>" +
      cle("EMPLOYEE_PASSWORD", "La première fois, le site redémarre tout seul (quelques secondes). Si Windows demande d'autoriser Python sur le réseau, clique sur <b>Autoriser</b>.", "") +
      '<details><summary class="aide">Un mot de passe pour toi aussi (si tu ouvres le site depuis ton téléphone ou un autre PC)</summary>' + cle("ADMIN_PASSWORD", "Toi, tu verras tout le site.", "") + "</details>" +
      '<button class="principal" id="sauverM">💾 Enregistrer</button><div id="acces"></div></div>' +
      '<div class="carte"><h2>🖥️ Ouvrir Vinted Auto facilement</h2>' +
      '<p>Tu as 3 façons de l\'ouvrir, sans chercher le dossier :</p><ol class="etapes">' +
      "<li>Double-clique sur l'icône <b>Vinted Auto</b> (le cintre bleu) sur ton <b>Bureau</b>.</li>" +
      "<li>Appuie sur la touche <b>Windows</b> du clavier, tape <b>vinted</b> puis <b>Entrée</b>.</li>" +
      "<li>Le plus pratique : fais un <b>clic droit</b> sur l'icône du Bureau › <b>Épingler à la barre des tâches</b> (sous Windows 11, clique d'abord sur « Afficher plus d'options »). L'icône reste alors en bas de l'écran, à côté de Chrome.</li></ol>" +
      '<p class="aide">Si le site est déjà ouvert, l\'icône rouvre simplement la page dans le navigateur. Tu peux aussi ajouter la page aux favoris de Chrome (étoile ☆ dans la barre d\'adresse) : <code>http://localhost:8000</code>.</p>' +
      (d.profils_chrome && d.profils_chrome.length ? '<label>Ouvrir le site dans ce profil Chrome</label><select id="profilChrome"><option value="">Navigateur par défaut de Windows</option>' +
        d.profils_chrome.map(function (p) { return '<option value="' + esc(p.dossier) + '"' + (p.dossier === g.chrome_profil ? " selected" : "") + ">" + esc(p.nom + (p.email ? " (" + p.email + ")" : "")) + "</option>"; }).join("") +
        '</select><p class="aide">Choisis ton profil : le site s\'y ouvrira à chaque fois (icône, démarrage). Pense à installer l\'extension « lecteur Shein et Temu » dans ce profil.</p>' : "") +
      '<div id="demarrage"></div></div>' +
      '<div class="carte"><h2>🧩 Extension Chrome</h2><p><a href="#extension">Installer ou vérifier l\'extension « lecteur Shein et Temu »</a></p></div>' +
      '<div class="carte"><h2>⬆️ Mise à jour</h2><p id="mv" class="aide">Version installée : ' + esc(ETAT.etat.version) + "</p><button id=\"maj\">⬆️ Mettre à jour maintenant</button></div>";
    function enregistrerCles(btn) {
      var cles = {}; $$("[data-cle]").forEach(function (i) { if (i.value.trim()) cles[i.dataset.cle] = i.value.trim(); });
      if (!Object.keys(cles).length) return toast("Rien à enregistrer : colle d'abord une clé.");
      api("POST", "/api/reglages", { cles: cles }).then(function (r) {
        if (r && r.redemarre) { toast("Enregistré ✔ Le site redémarre pour s'ouvrir à ton employée…", 9000); attendreRedemarrage(); return; }
        toast("Enregistré ✔"); rafraichirEtat().then(pageReglages);
      }).catch(function (e) { toast(e.message); });
    }
    $("#sauver").onclick = enregistrerCles; $("#sauverM").onclick = enregistrerCles;
    $("#sauverR").onclick = function () {
      var r = {}; $$("[data-r]").forEach(function (i) { r[i.dataset.r] = i.type === "checkbox" ? (i.checked ? "1" : "0") : i.value; });
      api("POST", "/api/reglages", { reglages: r }).then(function () { toast("Enregistré ✔"); pageReglages(); }).catch(function (e) { toast(e.message); });
    };
    $$("[data-test]").forEach(function (b) {
      b.onclick = function () {
        var champ = $("[data-cle]", b.parentNode);
        var avant = champ && champ.value.trim() ? api("POST", "/api/reglages", { cles: (function () { var o = {}; o[champ.dataset.cle] = champ.value.trim(); var u = $('[data-cle="SUPABASE_URL"]'); if (u && u.value.trim()) o.SUPABASE_URL = u.value.trim(); return o; })() }) : Promise.resolve();
        b.disabled = true; b.textContent = "Test…";
        avant.then(function () { return api("POST", "/api/tester", { quoi: b.dataset.test }); })
          .then(function (r) { toast("✔ " + r.message, 7000); rafraichirEtat().then(pageReglages); })
          .catch(function (e) { toast("✖ " + e.message, 9000); b.disabled = false; b.textContent = "Tester"; });
      };
    });
    if ($("#profilChrome")) $("#profilChrome").onchange = function () {
      var sel = this;
      api("POST", "/api/chrome-profil", { profil: sel.value }).then(function (r) {
        toast(sel.value ? (r.chrome ? "✔ Enregistré : le site s'ouvre maintenant dans ce profil Chrome (tu peux fermer cet onglet)." : "Enregistré, mais Chrome est introuvable : le navigateur par défaut sera utilisé.") : "✔ Le site s'ouvrira dans le navigateur par défaut.", 9000);
      }).catch(function (e) { toast(e.message, 7000); });
    };
    api("GET", "/api/acces").then(blocAcces).catch(function () { /* rien */ });
    api("GET", "/api/demarrage-auto").then(function (s) {
      if (!s.disponible) return;
      $("#demarrage").innerHTML = '<label><input type="checkbox" id="demAuto" style="width:auto"' + (s.actif ? " checked" : "") + "> Lancer Vinted Auto tout seul quand j'allume le PC</label>" +
        '<p class="aide">La fenêtre noire démarre réduite en bas de l\'écran (ne la ferme pas : c\'est elle qui fait tourner le site). Ensuite, l\'icône ouvre la page tout de suite.</p>';
      $("#demAuto").onchange = function () {
        var c = this; c.disabled = true;
        api("POST", "/api/demarrage-auto", { actif: c.checked }).then(function (r) { c.checked = r.actif; toast(r.actif ? "✔ Vinted Auto se lancera tout seul à l'allumage du PC." : "✔ Démarrage automatique retiré."); })
          .catch(function (e) { c.checked = !c.checked; toast(e.message, 7000); }).then(function () { c.disabled = false; });
      };
    }).catch(function () { /* rien */ });
    api("GET", "/api/maj").then(function (m) { if (m.disponible) $("#mv").innerHTML = "Version installée : " + esc(m.version) + " · dernière version : <b>" + esc(m.disponible) + "</b>" + (m.disponible !== m.version ? ' <span class="ok">(nouvelle version disponible)</span>' : " (à jour)"); }).catch(function () { /* rien */ });
    $("#maj").onclick = function () {
      var b = this; b.disabled = true; b.textContent = "Téléchargement…";
      api("POST", "/api/maj").then(function (r) {
        toast(r.message, 8000);
        var essais = 0; var t = setInterval(function () { essais++; fetch("/api/ping").then(function (x) { if (x.ok && essais > 2) { clearInterval(t); location.reload(); } }).catch(function () { /* redémarre */ }); if (essais > 60) clearInterval(t); }, 1500);
      }).catch(function (e) { toast(e.message, 8000); b.disabled = false; b.textContent = "⬆️ Mettre à jour maintenant"; });
    };
  }).catch(function (e) { $("#r").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}

function attendreRedemarrage() {
  var essais = 0; var t = setInterval(function () { essais++; fetch("/api/ping").then(function (x) { if (x.ok && essais > 2) { clearInterval(t); location.reload(); } }).catch(function () { /* redémarre */ }); if (essais > 60) clearInterval(t); }, 1500);
}

function blocAcces(a) {
  var el = $("#acces"); if (!el) return;
  if (!a.mdp_employee) { el.innerHTML = '<p class="aide">Une fois son mot de passe enregistré, tu verras ici le lien à lui envoyer.</p>'; return; }
  if (!a.ouvert) { el.innerHTML = '<p class="erreur">Le site doit redémarrer pour s\'ouvrir à elle : ferme la fenêtre noire puis relance Vinted Auto.</p>'; return; }
  var lien = function (ip) { return "http://" + ip + ":" + a.port; };
  var ts = a.tailscale[0], loc = a.local[0];
  var html = "<h3>2. Où travaille-t-elle ?</h3>" +
    '<div class="grille2"><div><h3>🏠 Ici, sur le même wifi</h3>' +
    (loc ? '<p>Elle ouvre ce lien dans Chrome :</p><p><code>' + esc(lien(loc)) + '</code> <button class="petit" data-copier-lien="' + esc(lien(loc)) + '">📋 Copier</button></p>'
         : '<p class="aide">Ce PC n\'est pas connecté à un wifi ou un réseau local.</p>') +
    '</div><div><h3>🌍 De chez elle (recommandé : Tailscale)</h3>' +
    (ts ? '<p class="ok">✔ Tailscale marche sur ce PC.</p><p>Son lien :</p><p><code>' + esc(lien(ts)) + '</code> <button class="petit" data-copier-lien="' + esc(lien(ts)) + '">📋 Copier</button></p>' +
          '<p class="aide">Pour qu\'elle y ait droit : sur <a href="https://login.tailscale.com/admin/machines" target="_blank" rel="noopener">login.tailscale.com › Machines</a>, clique sur « ⋯ » à côté de ce PC' + (a.tailscale_nom ? " (<b>" + esc(a.tailscale_nom) + "</b>)" : "") + " › <b>Share</b> et envoie-lui le lien d'invitation. Elle installe Tailscale, se connecte et accepte l'invitation.</p>"
        : '<ol class="etapes"><li>Installe <b>Tailscale</b> sur ce PC : <a href="https://tailscale.com/download/windows" target="_blank" rel="noopener">tailscale.com/download</a>, puis connecte-toi (avec ton compte Google par exemple).</li>' +
          "<li>Reviens ici et appuie sur <b>F5</b> : son lien s'affichera.</li></ol>" +
          '<p class="aide">Tailscale est gratuit. Il relie vos deux ordinateurs de façon privée : le site n\'est jamais visible sur Internet.</p>') +
    "</div></div>";
  var l = ts || loc;
  if (l) {
    var msg = "Bonjour ! Voici le site Vinted Auto pour faire les photos / Here is the Vinted Auto site for the photos:\n" + lien(l) + "\n" +
      (ts ? "1. Installe Tailscale / Install Tailscale: https://tailscale.com/download\n2. Accepte mon invitation Tailscale (lien envoyé à part) / Accept my Tailscale invite (sent separately)\n3. " : "") +
      "Ouvre le lien dans Chrome, entre le mot de passe que je t'envoie à part. Tu peux passer le site en anglais avec le bouton de langue en haut. / Open the link in Chrome, enter the password I send you separately. Switch to English with the language button at the top.";
    html += '<h3>3. Envoie-lui le message</h3><button class="principal" id="copierMsg">📋 Copier le message pour ton employée</button>' +
      '<p class="aide">Le message est en français et en anglais. Envoie-lui le mot de passe à part.</p>';
    el.innerHTML = html;
    $("#copierMsg").onclick = function () { copier(msg, "Message"); };
  } else el.innerHTML = html;
  $$("[data-copier-lien]", el).forEach(function (b) { b.onclick = function () { copier(b.dataset.copierLien, "Lien"); }; });
}

// ------------------------------------------------------------ page : installer l'extension
function pageExtension() {
  var ok = extensionPresente();
  var dossier = (ETAT.etat && ETAT.etat.extension_dossier) || "";
  $("#page").innerHTML = '<h1>Extension « lecteur Shein et Temu »</h1>' +
    (ok ? '<div class="carte ok">✔ L\'extension est installée dans ce navigateur. Tu n\'as plus rien à faire.</div>' : "") +
    '<div class="carte"><p>Shein et Temu bloquent les robots. Cette petite extension lit les fiches <b>dans ton propre Chrome</b>, connecté à <b>tes comptes Shein et Temu</b> (donc avec tes prix). Pour Temu, reste connecté à ton compte Temu dans Chrome. Elle ne lit jamais ton mot de passe. À installer <b>une seule fois</b> (2 minutes) :</p>' +
    '<ol class="etapes">' +
    '<li>Clique ici : <button id="ouvrir">📂 Ouvrir le dossier de l\'extension</button> <span class="aide">(il s\'ouvre dans l\'Explorateur Windows)</span><br><span class="aide">Son emplacement : <code>' + esc(dossier) + '</code> <button id="cpd">📋 Copier</button></span></li>' +
    '<li>Dans Chrome, ouvre un nouvel onglet, tape <code>chrome://extensions</code> dans la barre d\'adresse puis Entrée. <button id="cpu">📋 Copier l\'adresse</button></li>' +
    "<li>En haut à droite de cette page, active <b>Mode développeur</b>.</li>" +
    "<li>Clique sur <b>Charger l'extension non empaquetée</b> (en haut à gauche).</li>" +
    "<li>Dans la fenêtre qui s'ouvre, colle l'emplacement du dossier dans la barre du haut (Ctrl+V), Entrée, puis clique sur <b>Sélectionner un dossier</b>.</li>" +
    "<li>Reviens sur cet onglet et appuie sur <b>F5</b> : le message vert « installée » doit apparaître.</li></ol>" +
    '<p class="aide">Astuce : clique sur la pièce de puzzle 🧩 en haut à droite de Chrome, puis sur l\'épingle 📌 à côté de « Vinted Auto » pour garder son icône visible.</p></div>';
  $("#ouvrir").onclick = function () { api("POST", "/api/extension/ouvrir").then(function () { toast("Dossier ouvert."); }).catch(function (e) { toast(e.message); }); };
  $("#cpd").onclick = function () { copier(dossier, "Emplacement"); };
  $("#cpu").onclick = function () { copier("chrome://extensions", "Adresse"); };
}

// ------------------------------------------------------------ démarrage
function demarrer() {
  return rafraichirEtat().then(function () {
    window.postMessage({ source: "vinted-auto-site", type: "bonjour" }, location.origin);
    naviguer(); relancerLectures();
  }).catch(function (e) { if (ETAT.role === null && /Connecte/.test(e.message)) return; $("#page").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}
window.addEventListener("hashchange", naviguer);
(function () { var b = document.createElement("button"); b.id = "langue"; b.className = "langue"; b.onclick = changerLangue; $(".barre").appendChild(b); majBoutonLangue(); })();
// l'extension s'annonce juste après le chargement : on attend un instant
setTimeout(demarrer, 150);
setInterval(relancerLectures, 30000);
