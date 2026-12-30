/* Vinted Auto v4 : interface du site (aucune bibliothèque, juste du JavaScript).
   Langue : chaque texte de l'interface est écrit en français ET en anglais avec L("français", "english").
   Ce qui part sur Vinted (titre, description, catégorie, couleurs, état…) et les prompts ne sont JAMAIS traduits :
   ils s'affichent tels qu'ils seront publiés, avec l'étiquette « tel que sur Vinted ». */
"use strict";

var ETAT = { role: null, comptes: [], minuteur: null, etat: null };
// Valeurs du formulaire Vinted : elles restent en français (c'est ce qui apparaît sur Vinted)
var COULEURS = { 1: "Noir", 2: "Marron", 3: "Gris", 4: "Beige", 5: "Rose", 6: "Violet", 7: "Rouge", 8: "Jaune", 9: "Bleu", 10: "Vert", 11: "Orange", 12: "Blanc", 13: "Argenté", 14: "Doré", 15: "Multicolore", 16: "Kaki", 17: "Turquoise", 20: "Crème", 21: "Abricot", 22: "Corail", 23: "Bordeaux", 25: "Lila", 26: "Bleu clair", 27: "Marine", 28: "Vert foncé", 29: "Moutarde", 30: "Menthe" };
var ETATS = { 6: "Neuf avec étiquette", 1: "Neuf sans étiquette", 2: "Très bon état", 3: "Bon état", 4: "Satisfaisant" };
var COLIS = { 1: "Petit", 2: "Moyen", 3: "Grand" };

// ------------------------------------------------------------ langue
var LANGUE = (function () { try { return localStorage.getItem("va_langue") || "fr"; } catch (e) { return "fr"; } })();
function L(fr, en) { return LANGUE === "en" && en != null ? en : fr; }
function etape(st) {
  var e = {
    lecture: ["Lecture de la fiche…", "Reading the product page…"], variante: ["Variante à choisir", "Choose the variant"],
    generation: ["Rédaction…", "Writing…"], a_photographier: ["Photos à faire", "Photos to do"], prete: ["Prête à publier", "Ready to publish"],
    programmee: ["En attente (chauffage)", "Waiting (warm-up)"], envoi: ["Envoi…", "Sending…"], en_file: ["En file Scalency", "In Scalency queue"], publiee: ["En ligne", "Live"],
    echec: ["Échec", "Failed"], annulee: ["Annulée", "Cancelled"], bloquee: ["Compte indisponible", "Account unavailable"]
  }[st];
  return e ? L(e[0], e[1]) : st;
}
function etatCompte(st) {
  var e = { ok: ["Actif", "Active"], pause: ["En pause", "Paused"], eteint: ["Agent éteint", "Agent off"], bloque: ["Bloqué", "Banned / blocked"], non_relie: ["Non relié", "Not linked"] }[st];
  return e ? L(e[0], e[1]) : st;
}
var TYPES = {
  vetement: { e: "👗", fr: "Vêtement", en: "Clothing", aideFr: "porté par la mannequin du compte", aideEn: "worn by the account's model" },
  objet: { e: "🏠", fr: "Objet", en: "Item", aideFr: "posé dans le décor du compte", aideEn: "placed in the account's setting" },
  bijou: { e: "💍", fr: "Bijou", en: "Jewellery", aideFr: "porté au poignet, au cou ou à l'oreille", aideEn: "worn on the wrist, neck or ear" }
};
// Icônes au trait (style « Lucide »), dessinées en SVG : plus sobres et plus pros que des émojis
var ICONES = {
  accueil: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  ajouter: '<path d="M12 5v14M5 12h14"/>',
  recherche: '<circle cx="11" cy="11" r="6.5"/><path d="M20.5 20.5L15.8 15.8"/>',
  verification: '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
  articles: '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/>',
  photos: '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/>',
  bestsellers: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  comptes: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.8c1.9.7 3.1 2.5 3.5 5.2"/>',
  acheter: '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.7 12.5h11L21 7H6"/>',
  envoi: '<path d="M2 6h12v11H2z"/><path d="M14 10h4l4 4v3h-8z"/><circle cx="6.5" cy="18.5" r="1.8"/><circle cx="17.5" cy="18.5" r="1.8"/>',
  dispo: '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M12 8v5M12 16v.5"/>',
  compta: '<path d="M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
  journee: '<rect x="3" y="4.5" width="18" height="16" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/><path d="M9 15l2 2 4-4"/>',
  reglages: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  soleil: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  lune: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  langue: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
  vetement: '<path d="M8 3l-5 3 2 5 3-1v11h8V10l3 1 2-5-5-3c-.5 1.5-2 2.5-4 2.5S8.5 4.5 8 3z"/>',
  objet: '<path d="M3 11l9-7 9 7"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/>',
  bijou: '<path d="M6 3h12l3 6-9 12L3 9z"/><path d="M3 9h18M9 3l3 6 3-6M12 9v12"/>',
  auto: '<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>'
};
function ico(nom, cls) { return '<svg class="ico' + (cls ? " " + cls : "") + '" viewBox="0 0 24 24" aria-hidden="true">' + (ICONES[nom] || "") + "</svg>"; }
function nomType(t) { var x = TYPES[t] || TYPES.objet; return L(x.fr, x.en); }
function badgeType(t) { return '<span class="badge sans t-' + esc(t) + '">' + esc(nomType(t)) + "</span>"; }
function tagVinted() { return '<span class="vinted-tag" title="' + esc(L("Ce texte est publié tel quel sur Vinted (en français)", "This text is published as-is on Vinted (in French)")) + '">' + L("tel que sur Vinted", "as on Vinted") + "</span>"; }
function changerLangue() { LANGUE = LANGUE === "en" ? "fr" : "en"; try { localStorage.setItem("va_langue", LANGUE); } catch (e) { /* rien */ } majBoutons(); rafraichirEtat().then(naviguer); }
function changerTheme() {
  var t = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", t);
  try { localStorage.setItem("va_theme", t); } catch (e) { /* rien */ }
  majBoutons();
}
function majBoutons() {
  document.documentElement.lang = LANGUE;
  var sombre = document.documentElement.getAttribute("data-theme") === "dark";
  $("#langue").innerHTML = ico("langue") + "<span>" + (LANGUE === "en" ? "Français" : "English") + "</span>";
  $("#langue").title = LANGUE === "en" ? "Passer le site en français" : "Switch the site to English";
  $("#theme").innerHTML = ico(sombre ? "soleil" : "lune") + "<span>" + (sombre ? L("Clair", "Light") : L("Sombre", "Dark")) + "</span>";
  $("#theme").title = sombre ? L("Mode clair", "Light mode") : L("Mode sombre", "Dark mode");
}

// ------------------------------------------------------------ outils
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function $(sel, el) { return (el || document).querySelector(sel); }
function $$(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }
function loc() { return LANGUE === "en" ? "en-GB" : "fr-FR"; }
function eurosPrecis(n) { return (n || 0).toLocaleString(loc(), { minimumFractionDigits: 4, maximumFractionDigits: 4 }) + " €"; }
function euros(n) { return (Math.round((n || 0) * 100) / 100).toLocaleString(loc(), { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €"; }
function img(nom) { return nom ? "/fichiers/" + encodeURIComponent(nom) : ""; }
function heure(ts) { return ts ? new Date(ts * 1000).toLocaleTimeString(loc(), { hour: "2-digit", minute: "2-digit" }) : ""; }
function initiale(s) { return esc(String(s || "?").charAt(0).toUpperCase()); }

function toast(msg, ms) {
  var t = $("#toast"); t.textContent = msg; t.classList.add("vu");
  clearTimeout(t._m); t._m = setTimeout(function () { t.classList.remove("vu"); }, ms || 3500);
}

// Numéro de ce Chrome, donné aussi à l'extension (3.13) : une fiche lancée ici s'ouvre ici, pas sur l'autre PC.
// Gardé par la page : il survit quand on réinstalle l'extension.
function numeroPc() {
  var v = versionExtension();
  if (!(v[0] > 3 || (v[0] === 3 && v[1] >= 13))) return "";
  try {
    var n = localStorage.getItem("pc");
    if (!n) { n = Array.from(crypto.getRandomValues(new Uint8Array(12)), function (x) { return ("0" + x.toString(16)).slice(-2); }).join(""); localStorage.setItem("pc", n); }
    return n;
  } catch (e) { return ""; }
}

function api(methode, chemin, corps, brut) {
  var opts = { method: methode, headers: { "X-Vinted-Auto": "1" }, credentials: "same-origin" };
  var pc = numeroPc(); if (pc) opts.headers["X-Vinted-Pc"] = pc;
  if (brut) { opts.body = brut; opts.headers["Content-Type"] = brut.type || "application/octet-stream"; }
  else if (corps !== undefined) { opts.body = JSON.stringify(corps); opts.headers["Content-Type"] = "application/json"; }
  return fetch(chemin, opts).then(function (r) {
    return r.text().then(function (t) {
      var j = {}; try { j = t ? JSON.parse(t) : {}; } catch (e) { j = { erreur: L("Réponse illisible du site", "Unreadable answer from the site") + " (" + r.status + ")." }; }
      if (r.status === 401) { ETAT.role = null; afficherConnexion(); throw new Error(j.erreur || L("Connecte-toi.", "Please sign in.")); }
      if (!r.ok) throw new Error(j.erreur || ("Erreur " + r.status));
      return j;
    });
  });
}

function copier(texte, quoi) {
  function ok() { toast((quoi || L("Texte", "Text")) + " " + L("copié ✔", "copied ✔")); }
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(texte).then(ok, function () { copierVieux(texte); ok(); });
  copierVieux(texte); ok();
}
function copierVieux(texte) {
  var t = document.createElement("textarea"); t.value = texte; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.appendChild(t); t.select(); try { document.execCommand("copy"); } catch (e) { /* rien */ } document.body.removeChild(t);
}

// admin = Ethan ; equipe = employée avec tout le site sauf Réglages ; employee = page Photos seulement
function pleinAcces() { return ETAT.role === "admin" || ETAT.role === "equipe"; }
function enLigne() { return !!(ETAT.etat && ETAT.etat.en_ligne); }
function extensionPresente() { return !!document.documentElement.getAttribute("data-extension-vinted"); }
function versionExtension() { return (document.documentElement.getAttribute("data-extension-vinted") || "").split(".").map(Number); }
function extensionAncienne() { var v = versionExtension(); return !!v[0] && (v[0] < 3 || (v[0] === 3 && (v[1] || 0) < (ETAT.role === "admin" ? 9 : 5))); }      // 3.8 : achats Shein relus tout seuls ; 3.9 : articles retirés de la vente (Ethan)
function envoyerAExtension(produits) {
  if (produits && produits.length) window.postMessage({ source: "vinted-auto-site", type: "lire", produits: produits }, location.origin);
}

function badge(statut) { return '<span class="badge b-' + esc(statut) + '">' + esc(etape(statut)) + "</span>"; }
function badgeCompte(st) { return '<span class="badge b-' + esc(st) + '">' + esc(etatCompte(st)) + "</span>"; }

function lireFichier(input, rappel) {
  input.addEventListener("change", function () { if (input.files && input.files[0]) rappel(input.files[0]); input.value = ""; });
}
// Zone « glisser-déposer » d'une photo (clic, glisser, ou Ctrl+V quand la souris est dessus)
function zoneDepot(el, rappel) {
  var input = document.createElement("input"); input.type = "file"; input.accept = "image/jpeg,image/png,image/webp"; input.style.display = "none";
  el.appendChild(input);
  el._rappel = rappel;
  el.addEventListener("click", function (e) { if (e.target.tagName !== "BUTTON" && e.target.tagName !== "A") input.click(); });
  el.addEventListener("mouseenter", function () { ETAT.zoneSurvol = el; });
  lireFichier(input, rappel);
  el.addEventListener("dragover", function (e) { e.preventDefault(); el.classList.add("survol"); });
  el.addEventListener("dragleave", function () { el.classList.remove("survol"); });
  el.addEventListener("drop", function (e) {
    e.preventDefault(); el.classList.remove("survol");
    var f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) rappel(f); else toast(L("Dépose un fichier image (télécharge d'abord l'image).", "Drop an image file (download the image first)."));
  });
}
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
function formatOk(f) {
  if (/^image\/(jpeg|png|webp)$/.test(f.type)) return true;
  toast(L("Format refusé : JPG, PNG ou WEBP.", "Wrong format: JPG, PNG or WEBP.")); return false;
}

// ------------------------------------------------------------ navigation
// [page, icône, libellé, compteur, groupe]
function routes() {
  var c = (ETAT.etat && ETAT.etat.compteurs) || {};
  if (ETAT.role === "employee") return [["photos", "photos", L("Photos à faire", "Photos to do"), c.a_photographier || 0, ""]];
  var admin = ETAT.role === "admin";
  var r = [];
  if (!admin) r.push(["journee", "journee", L("Ma journée", "My day"), 0, ""]);
  r.push(["accueil", "accueil", L("Tableau de bord", "Dashboard"), 0, ""]);
  r.push(["bestsellers", "bestsellers", L("Best-sellers", "Best-sellers"), 0, ""]);
  if (admin) r.push(["acheter", "acheter", L("À acheter", "To buy"), 0, ""]);
  if (admin) r.push(["envoi", "envoi", L("Envoi", "Shipping"), c.envoi || 0, ""]);
  if (admin) r.push(["dispo", "dispo", L("Stock", "Stock"), c.dispo || 0, ""]);
  if (admin) r.push(["compta", "compta", L("Comptabilité", "Accounting"), 0, ""]);
  var g = L("Annonces", "Listings");
  r.push(["recherche", "recherche", L("Recherche produits", "Find products"), 0, g]);
  r.push(["ajouter", "ajouter", L("Nouvelle annonce", "New listing"), 0, g]);
  r.push(["verification", "verification", L("Vérification", "Checking"), c.a_verifier || 0, g]);
  r.push(["articles", "articles", L("Articles", "Items"), (c.variante || 0) + (c.prete || 0), g]);
  // « Photos » ne sert plus qu'en secours (les photos passent par l'API) : l'onglet n'apparaît que s'il y en a à faire
  if (c.a_photographier) r.push(["photos", "photos", L("Photos à faire", "Photos to do"), c.a_photographier, g]);
  var g2 = L("Configuration", "Setup");
  r.push(["comptes", "comptes", L("Comptes Vinted", "Vinted accounts"), 0, g2]);
  if (admin) { r.push(["journee", "journee", L("Équipe", "Team"), 0, g2]); r.push(["reglages", "reglages", L("Réglages", "Settings"), 0, g2]); }
  return r;
}
function lireHash() {
  var h = location.hash.replace(/^#/, "") || ({ employee: "photos", equipe: "journee" }[ETAT.role] || "accueil");
  var q = {}; var parts = h.split("?");
  (parts[1] || "").split("&").forEach(function (kv) { if (kv) { var p = kv.split("="); q[decodeURIComponent(p[0])] = decodeURIComponent(p[1] || ""); } });
  var segs = parts[0].split("/");
  return { page: segs[0], id: segs[1], q: q };
}
function rendreMenu(page) {
  var groupe = null;
  $("#menu").innerHTML = routes().map(function (r) {
    var titre = r[4] !== groupe ? (groupe = r[4], r[4] ? '<div class="menu-groupe">' + esc(r[4]) + "</div>" : "") : "";
    var signal = r[0] === "envoi" && r[3];      // des colis attendent : l'onglet passe en rouge
    return titre + '<a href="#' + r[0] + '" class="' + (page === r[0] ? "actif" : "") + (signal ? " signal" : "") + '"' + (signal ? ' title="' + L("Des colis arrivés attendent d'être envoyés", "Parcels have arrived and need shipping") + '"' : "") + '>' + ico(r[1]) + "<span>" + esc(r[2]) + "</span>" + (r[3] ? '<span class="nb">' + r[3] + "</span>" : "") + "</a>";
  }).join("");
  $("#role").textContent = { admin: L("Administrateur", "Admin"), equipe: L("Équipe", "Team"), employee: L("Équipe", "Team") }[ETAT.role] || "";
  var r = routes().filter(function (x) { return x[0] === page; })[0];
  $("#titrePage").textContent = r ? r[2] : "";
}
function naviguer() {
  clearInterval(ETAT.minuteur);
  ETAT.texteModifie = ETAT.choixEnCours = false;
  if (!ETAT.role) return;
  var h = lireHash();
  var pages = { accueil: pageAccueil, articles: pageArticles, ajouter: pageAjouter, article: pageArticle, photos: pagePhotos, comptes: pageComptes, reglages: pageReglages, extension: pageExtension, bestsellers: pageBestsellers, recherche: pageRecherche, journee: pageJournee, compta: pageCompta, acheter: pageAcheter, envoi: pageEnvoi, dispo: pageDispo, verification: pageVerification };
  if (ETAT.role === "employee" && h.page !== "photos") { location.hash = "#photos"; return; }
  if (ETAT.role === "equipe" && (h.page === "reglages" || h.page === "compta" || h.page === "acheter" || h.page === "envoi" || h.page === "dispo")) { location.hash = "#accueil"; return; }
  rendreMenu({ article: "articles", extension: "reglages" }[h.page] || h.page);
  rendreModes();
  rendreAlerteEnvoi();
  (pages[h.page] || pageAccueil)(h);
  window.scrollTo(0, 0);
}

// Haut de page : le titre et le raccourci « Nouvelle annonce ». Plus d'interrupteurs : les photos passent toujours
// par l'API, et la publication automatique se règle dans Réglages.
function rendreModes() {
  var h = lireHash().page;
  $("#modes").innerHTML = pleinAcces() && h !== "ajouter" ? '<a class="bouton principal petit" href="#ajouter">' + ico("ajouter") + L("Nouvelle annonce", "New listing") + "</a>" : "";
}

// Colis arrivés pas encore envoyés (Ethan) : bandeau sur le tableau de bord seulement, et nombre dans l'onglet du navigateur
function rendreAlerteEnvoi() {
  var a = (ETAT.role === "admin" && ETAT.etat && ETAT.etat.envoi) || { prets: 0 }, h = "", age = Date.now() / 1000 - a.livraisons_lues;
  if (lireHash().page === "accueil") {
    if (a.prets) h += '<div class="alerte ' + (a.urgents ? "rouge" : "orange") + '"><b>' + (a.prets > 1 ? a.prets + L(" colis sont arrivés et pas encore envoyés", " parcels have arrived and aren't shipped yet") : L("1 colis est arrivé et pas encore envoyé", "1 parcel has arrived and isn't shipped yet")) + "</b>" +
      (a.urgents ? L(", dont ", ", including ") + a.urgents + L(" que Scalency annule dans moins de 48 heures ou à vérifier", " that Scalency cancels within 48 hours or to check") : "") + '. <a href="#envoi">' + L("Préparer l'envoi", "Prepare shipping") + "</a></div>";
    if (a.livraisons_lues && age > 86400) h += '<div class="alerte orange">' + L("Tes livraisons Shein ont été lues ", "Your Shein deliveries were read ") + ilYa(age) + L(" : ouvre le Chrome connecté à Shein pour voir ce qui est arrivé.", ": open the Chrome signed in to Shein to see what has arrived.") + "</div>";
  }
  $("#alerteEnvoi").innerHTML = h;
  document.title = (a.prets ? "(" + a.prets + ") " : "") + "Vinted Auto";
}
function rafraichirEtat() {
  return api("GET", "/api/etat").then(function (e) {
    ETAT.role = e.role; ETAT.etat = e;
    $("#cout").textContent = e.role === "admin" ? L("IA : ", "AI: ") + eurosPrecis(e.cout_jour_eur) + L(" aujourd'hui", " today") : "";
    $("#version").textContent = "v" + e.version;
    var b = "";
    if (pleinAcces()) {
      var manque = [];
      if (!e.cles.ANTHROPIC_API_KEY) manque.push(L("clé Claude", "Claude key"));
      if (!e.cles.SCALENCY_API_KEY) manque.push(L("clé Scalency", "Scalency key"));
      if (!e.cles.SUPABASE_URL || !e.cles.SUPABASE_KEY) manque.push(L("Supabase (photos)", "Supabase (photos)"));
      if (e.volume_manquant && e.role === "admin") b += '<div class="alerte rouge">' + L("Pas de volume chez Railway : tes données seront effacées à chaque mise à jour. Dans Railway : ton service › Settings › Volumes › ajoute un volume avec « Mount path » = <code>/data</code>.", "No volume on Railway: your data will be wiped at every update. In Railway: your service › Settings › Volumes › add a volume with “Mount path” = <code>/data</code>.") + "</div>";
      if (manque.length && e.role === "admin") b += '<div class="alerte orange">' + L("À faire une seule fois : remplir ", "One-time setup: fill in ") + esc(manque.join(", ")) + L(" dans ", " in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</div>";
      var surCePC = e.local || e.en_ligne;
      if (surCePC && !extensionPresente()) b += '<div class="alerte orange">' + L("L'extension « lecteur Shein et Temu » n'est pas installée dans ce navigateur : ", "The “Shein and Temu reader” extension is not installed in this browser: ") + '<a href="#extension">' + L("l'installer (2 minutes)", "install it (2 minutes)") + "</a>.</div>";
      else if (surCePC && extensionAncienne()) b += '<div class="alerte orange">' + L("Mets l'extension à jour (version 3.9) pour suivre tes achats et le stock Shein tout seul : ", "Update the extension (version 3.9) to follow your Shein orders and stock automatically: ") + '<a href="#extension">' + L("comment faire (2 minutes)", "how to (2 minutes)") + "</a>.</div>";
    }
    $("#bandeau").innerHTML = b;
    rendreAlerteEnvoi();
    return e;
  });
}
function relancerLectures() {
  if (!pleinAcces() || !extensionPresente()) return;
  api("GET", "/api/a-lire").then(function (r) { envoyerAExtension(r.produits); }).catch(function () { /* rien */ });
}

// ------------------------------------------------------------ connexion (accès à distance)
function afficherConnexion() {
  $("#menu").innerHTML = ""; $("#bandeau").innerHTML = ""; $("#alerteEnvoi").innerHTML = ""; document.title = "Vinted Auto"; $("#cout").textContent = ""; $("#modes").innerHTML = "";
  $("#page").innerHTML = '<div class="carte connexion"><h1>' + L("Connexion", "Sign in") + '</h1><p class="aide">' + L("Entre ton mot de passe Vinted Auto.", "Enter your Vinted Auto password.") + '</p>' +
    '<form id="f"><label>' + L("Mot de passe", "Password") + '</label><input type="password" id="mdp" autofocus><p id="e" class="erreur"></p>' +
    '<button class="principal gros" type="submit">' + L("Se connecter", "Sign in") + '</button></form></div>';
  $("#f").addEventListener("submit", function (ev) {
    ev.preventDefault();
    api("POST", "/api/connexion", { mot_de_passe: $("#mdp").value }).then(function () { return demarrer(); })
      .catch(function (e) { $("#e").textContent = /incorrect/i.test(e.message) ? L("Mot de passe incorrect.", "Wrong password.") : e.message; });
  });
}

// ------------------------------------------------------------ comptes (chargement commun)
function chargerComptes() {
  return api("GET", "/api/comptes").then(function (r) { ETAT.comptes = r.comptes; return r.comptes; });
}
function avatar(c) { return '<span class="av">' + (c.profil_fichier ? '<img src="' + img(c.profil_fichier) + '">' : initiale(c.login)) + "</span>"; }
// Objectif du jour d'un compte : part déjà faite (0 à 1), ou null si Ethan n'a rien fixé dessus
function partFaite(j) {
  var but = j ? j.nouveaux + j.proches : 0;
  return but ? (Math.min(j.fait_nouveaux, j.nouveaux) + Math.min(j.fait_proches, j.proches)) / but : null;
}
function avancementJour(j) {
  var part = partFaite(j), txt = [];
  if (part === null) return L("pas d'objectif aujourd'hui", "no goal today");
  if (j.nouveaux) txt.push(L("Nouveaux ", "New ") + "<b>" + j.fait_nouveaux + "/" + j.nouveaux + "</b>");
  if (j.proches) txt.push(L("Best-sellers ", "Best-sellers ") + "<b>" + j.fait_proches + "/" + j.proches + "</b>");
  return '<span class="jr-barre' + (part >= 1 ? " pleine" : "") + '"><span style="width:' + Math.round(100 * part) + '%"></span></span>' + txt.join(" · ") + (part >= 1 ? " ✔" : "");
}
// Cases à cocher des comptes : seuls les comptes qui peuvent vraiment publier sont cochables
function casesComptes(comptes, type) {
  var relies = comptes.filter(function (c) { return c.relie && c.actif; });
  if (!relies.length) return '<p class="erreur">' + L("Aucun compte Vinted relié trouvé. Remplis ta clé Scalency dans ", "No linked Vinted account found. Fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p>";
  var champ = { vetement: "scene_fichier", objet: "objet_fichier", bijou: "bijou_fichier" }[type];
  return '<div class="comptes-choix">' + relies.map(function (c) {
    var off = !c.publiable;
    var manque = champ && !c[champ] ? ' · <span style="color:var(--orange)">' + L("pas de fond " + nomType(type).toLowerCase(), "no " + nomType(type).toLowerCase() + " background") + "</span>" : "";
    return '<label class="compte-case' + (off ? " off" : "") + '" title="' + esc(c.statut_detail || "") + '"><input type="checkbox" class="cc" value="' + esc(c.id) + '"' + (off ? " disabled" : "") + ">" + avatar(c) +
      '<span class="etire">' + esc(c.login) + "<small>" + (off ? badgeCompte(c.statut) : avancementJour(c.jour) + manque) + "</small></span></label>";
  }).join("") + "</div>";
}
function brancherCases(rappel) {
  $$(".cc").forEach(function (c) { c.onchange = function () { c.closest(".compte-case").classList.toggle("coche", c.checked); if (rappel) rappel(); }; });
}
// La personne choisit elle-même un ou plusieurs comptes (décision d'Ethan : jamais de compte choisi par le logiciel).
// Les moins avancés dans leur objectif du jour sont en premier. coches : comptes à garder cochés quand on redessine.
function dessinerComptes(el, comptes, type, coches) {
  coches = coches || comptesCoches();
  function rang(c) { var p = partFaite(c.jour); return p === null ? 2 : p; }
  el.innerHTML = casesComptes(comptes.slice().sort(function (a, b) { return !!b.publiable - !!a.publiable || rang(a) - rang(b) || (a.login || "").localeCompare(b.login || ""); }), type) +
    '<p class="aide" id="comptesAide"></p>';
  $$(".cc", el).forEach(function (c) { if (coches.indexOf(c.value) >= 0 && !c.disabled) { c.checked = true; c.closest(".compte-case").classList.add("coche"); } });
  function maj() {
    var n = comptesCoches().length;
    $("#comptesAide").innerHTML = !n ? L("Coche un ou plusieurs comptes. La barre montre l'objectif du jour de chaque compte.", "Tick one or more accounts. The bar shows each account's goal for the day.")
      : n === 1 ? L("Chaque article part sur le compte coché.", "Each item goes on the ticked account.")
      : L("Chaque article part sur les <b>" + n + " comptes</b> cochés, avec une annonce différente sur chacun.", "Each item goes on the <b>" + n + " ticked accounts</b>, with a different listing on each.");
  }
  brancherCases(maj); maj();
}
function comptesCoches() { return $$(".cc").filter(function (c) { return c.checked; }).map(function (c) { return c.value; }); }

// ------------------------------------------------------------ page : tableau de bord
// Libellés des événements du journal : [icône, français, anglais, couleur]
var EVENEMENTS = {
  liens_ajoutes: ["➕", "Liens ajoutés", "Links added", "var(--accent)"],
  publication_lancee: ["🚀", "Publication lancée", "Publishing started", "var(--violet)"],
  programmee: ["⏳", "Mise en attente (compte en chauffage)", "Put on hold (account warming up)", "var(--orange)"],
  chauffage: ["🔥", "Mode chauffage changé", "Warm-up mode changed", "var(--orange)"],
  envoyee: ["📤", "Envoyée à Scalency", "Sent to Scalency", "var(--bleu)"],
  publiee: ["✅", "En ligne sur Vinted", "Live on Vinted", "var(--vert)"],
  prete: ["🟣", "Prête à publier", "Ready to publish", "var(--violet)"],
  echec: ["⚠️", "Échec", "Failed", "var(--rouge)"],
  bloquee: ["⛔", "Compte indisponible", "Account unavailable", "var(--rouge)"],
  photo: ["🤖", "Photo créée par l'API", "Photo made by the API", "var(--accent2)"],
  photo_main: ["📸", "Photo ajoutée à la main", "Photo added by hand", "var(--orange)"],
  photos_auto: ["✨", "Photos auto lancées", "Auto photos started", "var(--accent2)"],
  photos_validees: ["👍", "Photos validées", "Photos approved", "var(--vert)"],
  photos_refaites: ["🔁", "Photos refaites", "Photos redone", "var(--orange)"],
  modif_lancee: ["✏️", "Modification envoyée sur Vinted", "Edit sent to Vinted", "var(--orange)"],
  modif_faite: ["♻️", "Ancienne annonce remplacée", "Old listing replaced", "var(--vert)"],
  variante_choisie: ["🎯", "Variante ou photos choisies", "Variant or photos chosen", "var(--orange)"],
  annonce_modifiee: ["✏️", "Annonce modifiée", "Listing edited", "var(--doux)"],
  texte_refait: ["📝", "Texte refait", "Text rewritten", "var(--doux)"],
  retiree_file: ["↩️", "Retirée de la file", "Removed from queue", "var(--doux)"],
  supprimee_vinted: ["🗑️", "Supprimée de Vinted", "Deleted from Vinted", "var(--rouge)"],
  supprimee: ["🗑️", "Annonce supprimée", "Listing deleted", "var(--rouge)"],
  supprimees: ["🗑️", "Annonces supprimées", "Listings deleted", "var(--rouge)"],
  produit_supprime: ["🗑️", "Produit supprimé", "Product deleted", "var(--rouge)"],
  compte_change: ["🔀", "Changée de compte", "Moved to another account", "var(--doux)"],
  relance: ["🔄", "Échec relancé", "Failure retried", "var(--doux)"],
  fiche_relue: ["🔄", "Fiche relue", "Page read again", "var(--doux)"],
  prix_achat: ["💶", "Prix d'achat corrigé", "Purchase price fixed", "var(--doux)"],
  type_change: ["🏷️", "Type changé", "Type changed", "var(--doux)"],
  couleur_changee: ["🎨", "Couleur changée", "Colour changed", "var(--doux)"],
  image_retiree: ["✂️", "Photo produit retirée", "Product photo removed", "var(--doux)"],
  reglages: ["⚙️", "Réglages modifiés", "Settings changed", "var(--doux)"],
  mode: ["🎚️", "Mode changé", "Mode changed", "var(--doux)"],
  verif_ok: ["✅", "Annonce vérifiée", "Listing checked", "var(--vert)"],
  verif_main: ["✋", "Photos refaites à la main", "Photos redone by hand", "var(--orange)"],
  texte_corrige: ["✍️", "Texte corrigé (proposition de l'IA)", "Text fixed (AI suggestion)", "var(--doux)"],
  controle_ok: ["🤖", "Contrôle IA : conforme", "AI review: OK", "var(--vert)"],
  controle_alerte: ["🤖", "Contrôle IA : défaut signalé", "AI review: defect flagged", "var(--orange)"],
  verif_photos: ["🔁", "Photos à refaire (vérification)", "Photos to redo (check)", "var(--orange)"],
  verif_signalee: ["⚑", "Signalée à Ethan", "Flagged to Ethan", "var(--rouge)"],
  tache_faite: ["☑️", "Tâche spéciale faite", "Special task done", "var(--vert)"],
  journee_finie: ["🏁", "Journée terminée", "Day done", "var(--vert)"],
  remise: ["🏆", "Best-seller remis", "Best-seller re-posted", "var(--violet)"],
  ajout_comptes: ["➕", "Article ajouté sur d'autres comptes", "Item added to other accounts", "var(--accent)"]
};
function quiLibelle(qui, distance) {
  if (qui === "auto") return L("Automatique", "Automatic");
  if (qui === "employee" || qui === "equipe") return L("Employée", "Employee") + (distance ? L(" (à distance)", " (remote)") : "");
  return distance ? L("Admin à distance", "Admin (remote)") : L("Sur le PC", "On the PC");
}
function dateIso(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
function dateDe(iso) { var p = iso.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }

// Courbe (barres) des annonces envoyées par jour : survol = détail du jour, clic = ouvrir ce jour
function grapheJours(serie, choisi) {
  var W = 720, H = 210, g = 34, b = 26, h = 10, max = 1;
  serie.forEach(function (s) { max = Math.max(max, s.envoyees); });
  var pas = max <= 5 ? 1 : Math.ceil(max / 4 / 5) * 5, haut = Math.ceil(max / pas) * pas;
  var lw = (W - g - 6) / serie.length, bw = Math.max(4, Math.min(26, lw - 2));
  var y = function (v) { return H - b - (v / haut) * (H - b - h); };
  var s = '<svg viewBox="0 0 ' + W + " " + H + '" class="graphe" role="img" aria-label="' + esc(L("Annonces envoyées par jour", "Listings sent per day")) + '">';
  for (var v = 0; v <= haut; v += pas) {
    s += '<line x1="' + g + '" x2="' + (W - 6) + '" y1="' + y(v) + '" y2="' + y(v) + '" class="grille"/>' +
      '<text x="' + (g - 8) + '" y="' + (y(v) + 4) + '" class="axe" text-anchor="end">' + v + "</text>";
  }
  serie.forEach(function (p, i) {
    var x = g + i * lw + (lw - bw) / 2, yy = y(p.envoyees), hh = Math.max(p.envoyees ? 3 : 0, H - b - yy);
    var d = dateDe(p.jour), lib = d.toLocaleDateString(loc(), { weekday: "short", day: "numeric", month: "short" });
    var actif = p.jour === choisi;
    s += '<g class="barre' + (actif ? " actif" : "") + '" data-jour="' + p.jour + '" data-info="' + esc(lib + "|" + p.envoyees + "|" + p.publiees + "|" + p.ajoutes + "|" + p.photos) + '">' +
      '<rect x="' + (g + i * lw) + '" y="' + h + '" width="' + lw + '" height="' + (H - b - h) + '" class="cible"/>' +
      (hh ? '<path d="M' + x + "," + (H - b) + "V" + (yy + Math.min(4, hh)) + "q0,-" + Math.min(4, hh) + " " + Math.min(4, bw / 2) + ",-" + Math.min(4, hh) +
        "H" + (x + bw - Math.min(4, bw / 2)) + "q" + Math.min(4, bw / 2) + ",0 " + Math.min(4, bw / 2) + "," + Math.min(4, hh) + "V" + (H - b) + 'Z" class="val"/>' : "") +
      "</g>";
    if (i % Math.ceil(serie.length / 10) === 0 || actif) s += '<text x="' + (x + bw / 2) + '" y="' + (H - 8) + '" class="axe' + (actif ? " fort" : "") + '" text-anchor="middle">' + d.getDate() + "/" + (d.getMonth() + 1) + "</text>";
  });
  return s + "</svg>";
}

function pageAccueil(h) {
  var jour = (h && h.q && h.q.jour) || dateIso(new Date());
  var nbJours = +(localStorage.getItem("va_tb_jours") || 14);
  var filtre = "tout";
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Bonjour", "Hello") + '</h1><p class="sous-titre" id="tbSous"></p></div>' +
    '<div class="ligne tb-jour"><button class="fantome" id="jPrec" title="' + esc(L("Jour d'avant", "Previous day")) + '">◀</button>' +
    '<input type="date" id="jChoix" value="' + jour + '" max="' + dateIso(new Date()) + '">' +
    '<button class="fantome" id="jSuiv" title="' + esc(L("Jour d'après", "Next day")) + '">▶</button>' +
    '<button id="jAuj">' + L("Aujourd'hui", "Today") + "</button></div>" +
    '</div><div id="tbMots"></div><div id="tb"><p class="vide">…</p></div>';
  if (ETAT.role === "admin") api("GET", "/api/journee/mots").then(function (r) { if ($("#tbMots")) afficherMots($("#tbMots"), r.mots); }).catch(function () { /* rien */ });
  function aller(j) { if (j > dateIso(new Date())) return; location.hash = "#accueil?jour=" + j; }
  $("#jChoix").onchange = function () { if (this.value) aller(this.value); };
  $("#jPrec").onclick = function () { var d = dateDe(jour); d.setDate(d.getDate() - 1); aller(dateIso(d)); };
  $("#jSuiv").onclick = function () { var d = dateDe(jour); d.setDate(d.getDate() + 1); aller(dateIso(d)); };
  $("#jAuj").onclick = function () { aller(dateIso(new Date())); };
  var dernier = null;
  function charger() {
    api("GET", "/api/tableau?jour=" + jour + "&jours=" + nbJours).then(function (t) { dernier = t; rendre(t); })
      .catch(function (e) { if ($("#tb")) $("#tb").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  function rendre(t) {
    if (!$("#tb")) return;
    var j = t.jour, v = t.veille, f = t.a_faire;
    var dChoisi = dateDe(t.date);
    $("#tbSous").textContent = dChoisi.toLocaleDateString(loc(), { weekday: "long", day: "numeric", month: "long", year: "numeric" }) + " · " +
      (t.aujourdhui ? L("ce qui s'est passé aujourd'hui", "what happened today") : L("ce qui s'est passé ce jour-là", "what happened that day"));
    $("#jSuiv").disabled = t.aujourdhui;
    function ecart(a, b) {
      if (a === b) return '<span class="ecart">= ' + L("veille", "day before") + "</span>";
      var plus = a > b;
      return '<span class="ecart ' + (plus ? "plus" : "moins") + '">' + (plus ? "▲ +" : "▼ ") + (Math.round((a - b) * 100) / 100) + " " + L("vs veille", "vs day before") + "</span>";
    }
    function kpi(ic, val, brut, avant, l, coul) {
      return '<div class="kpi" style="--k:' + coul + '"><div class="ic">' + ic + '</div><div class="v">' + val + '</div><div class="l">' + l + "</div>" + ecart(brut, avant) + "</div>";
    }
    function mini(ic, val, l) { return '<div class="mini"><span>' + ic + "</span><b>" + val + "</b><small>" + l + "</small></div>"; }
    function af(lien, ic, l, n, coul) { return n ? '<a href="' + lien + '"><span>' + ic + "</span>" + l + '<span class="n" style="color:' + coul + '">' + n + "</span></a>" : ""; }
    var afaire = af("#articles?statut=variante", "🎯", L("Variantes à choisir", "Variants to choose"), f.variante, "var(--orange)") +
      af("#photos", "📸", L("Photos à faire", "Photos to do"), f.a_photographier, "var(--orange)") +
      af("#articles?statut=prete", "🚀", L("Prêtes à publier", "Ready to publish"), f.prete, "var(--violet)") +
      af("#articles?statut=echec", "⚠️", L("Échecs à regarder", "Failures to check"), f.echec, "var(--rouge)") +
      af("#dispo", "📦", L("Stock : épuisés ou plus chers", "Stock: sold out or pricier"), ((ETAT.etat || {}).compteurs || {}).dispo, "var(--rouge)") +
      af("#articles?statut=programmee", "⏳", L("En attente (comptes en chauffage)", "Waiting (accounts warming up)"), f.programmee, "var(--orange)") +
      af("#articles?statut=en_file", "⏳", L("En file Scalency", "In Scalency queue"), f.en_file, "var(--bleu)");
    var total = 0, totalPub = 0; t.serie.forEach(function (s) { total += s.envoyees; totalPub += s.publiees; });
    // Journal : filtres « tout / sur le site / automatique »
    var evs = t.journal.filter(function (e) { return filtre === "tout" || (filtre === "site" ? e.qui !== "auto" : e.qui === "auto"); });
    var journal = evs.map(function (e) {
      var ev = EVENEMENTS[e.quoi] || ["•", e.quoi, e.quoi, "var(--doux)"];
      var lien = e.annonce_id ? "#article/" + e.annonce_id : "";
      var quoi = '<span class="pt" style="background:' + ev[3] + '"></span><b>' + esc(L(ev[1], ev[2])) + "</b>" + (e.detail && e.quoi !== "photo" ? ' <span class="m">· ' + esc(e.detail) + "</span>" : "");
      return "<" + (lien ? 'a href="' + lien + '"' : "div") + ' class="jl">' +
        '<span class="hr">' + heure(e.quand) + "</span>" +
        '<span class="ic">' + ev[0] + "</span>" +
        '<div style="min-width:0"><div class="q">' + quoi + "</div>" +
        (e.titre ? '<div class="m t1">' + esc(e.titre) + (e.login ? " · " + esc(e.login) : "") + (e.prix ? " · " + euros(e.prix) : "") + "</div>" : "") + "</div>" +
        '<span class="qui q-' + esc(e.qui) + '">' + esc(quiLibelle(e.qui, e.distance)) + "</span>" +
        (e.image ? '<img src="' + esc(e.image) + '" referrerpolicy="no-referrer" loading="lazy">' : '<span class="vignette"></span>') +
        "</" + (lien ? "a" : "div") + ">";
    }).join("");
    var ancien = !t.journal.length && t.activite.length;
    var blocJournal = journal ? '<div class="journal">' + journal + "</div>" :
      ancien ? '<p class="aide">' + L("Le journal détaillé existe depuis la version 4.2 : pour ce jour-là, voici les annonces touchées.", "The detailed log exists since version 4.2: for that day, here are the listings that changed.") + '</p><div class="activite">' + t.activite.map(function (a) {
        return '<a class="ev" href="#article/' + a.id + '">' + (a.image ? '<img src="' + esc(a.image) + '" referrerpolicy="no-referrer" loading="lazy">' : '<span class="vignette"></span>') +
          '<div style="min-width:0"><div class="t">' + esc(a.titre) + '</div><div class="m">' + heure(a.maj) + " · " + esc(a.login || a.compte_id) + (a.prix ? " · " + euros(a.prix) : "") + "</div></div>" + badge(a.statut) + "</a>";
      }).join("") + "</div>" :
      '<p class="vide">' + L("Rien ce jour-là.", "Nothing that day.") + "</p>";
    var equipe = (t.equipe || []).map(function (q) {
      return '<div class="ev" style="grid-template-columns:1fr auto"><div><div class="t">' + esc(quiLibelle(q.qui, q.distance)) + '</div><div class="m">' +
        L("de ", "from ") + heure(q.debut) + L(" à ", " to ") + heure(q.fin) + "</div></div><b>" + q.n + " " + L("actions", "actions") + "</b></div>";
    }).join("");
    $("#tb").innerHTML =
      '<div class="grille4" style="margin-bottom:14px">' +
      kpi("📤", j.envoyees, j.envoyees, v.envoyees, L("annonces envoyées", "listings sent"), "var(--accent)") +
      kpi("✅", j.publiees, j.publiees, v.publiees, L("passées en ligne", "went live"), "var(--vert)") +
      kpi("🆕", j.ajoutes, j.ajoutes, v.ajoutes, L("produits ajoutés", "products added"), "var(--bleu)") +
      kpi("📸", j.photos, j.photos, v.photos, L("photos faites", "photos made"), "var(--orange)") + "</div>" +
      '<div class="minis">' + mini("💶", euros(j.valeur), L("valeur des annonces envoyées", "value of listings sent")) +
      mini("🤖", euros(j.cout_ia), L("coût IA", "AI cost")) +
      mini("🖱️", j.actions, L("actions sur le site", "actions on the site")) +
      mini("⚠️", j.echecs, L("échecs", "failures")) + "</div>" +
      '<div class="carte"><div class="ligne" style="align-items:flex-start"><div class="etire"><h2 style="margin:0">' + L("Annonces envoyées par jour", "Listings sent per day") + '</h2><p class="aide" style="margin:2px 0 0">' +
      total + L(" envoyées et ", " sent and ") + totalPub + L(" en ligne sur les ", " live over the last ") + t.serie.length + L(" derniers jours · clique sur un jour pour voir son détail", " days · click a day to see its details") + "</p></div>" +
      '<div class="segment">' + [14, 30, 90].map(function (n) { return '<button data-nb="' + n + '" class="' + (n === nbJours ? "actif" : "") + '">' + n + L(" j", " d") + "</button>"; }).join("") + "</div></div>" +
      '<div class="graphe-boite">' + grapheJours(t.serie, t.date) + '<div class="bulle" id="bulle"></div></div></div>' +
      '<div class="grille2"><div>' +
      '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Journal de la journée", "Day log") + ' <span class="aide">(' + evs.length + ")</span></h2>" +
      '<div class="segment">' + [["tout", L("Tout", "All")], ["site", L("Actions sur le site", "Site actions")], ["auto", L("Automatique", "Automatic")]].map(function (x) {
        return '<button data-filtre="' + x[0] + '" class="' + (x[0] === filtre ? "actif" : "") + '">' + esc(x[1]) + "</button>";
      }).join("") + "</div></div>" + blocJournal + "</div>" +
      "</div><div>" +
      '<div class="carte"><h2>' + L("Qui a travaillé", "Who worked") + "</h2>" + (equipe ? '<div class="activite">' + equipe + "</div>" : '<p class="vide">' + L("Aucune action sur le site ce jour-là.", "No action on the site that day.") + "</p>") + "</div>" +
      '<div class="carte"><h2>' + L("À faire maintenant", "To do now") + "</h2>" + (afaire ? '<div class="afaire">' + afaire + "</div>" : '<p class="vide">' + L("Rien à faire : tout est à jour.", "Nothing to do: all caught up.") + "</p>") + "</div>" +
      '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Comptes", "Accounts") + '</h2><a class="bouton petit" href="#comptes">' + L("Gérer", "Manage") + "</a></div>" +
      '<div class="activite" style="margin-top:8px">' + (t.comptes || []).map(function (c) {
        return '<div class="ev" style="grid-template-columns:1fr auto auto"><div><div class="t">' + esc(c.login) + '</div><div class="m">' + (c.publiees || 0) + L(" en ligne · ", " live · ") + (c.en_file || 0) + L(" en file · ", " queued · ") + (c.attente ? c.attente + L(" en attente · ", " waiting · ") : "") + (c.a_faire || 0) + L(" à faire", " to do") + "</div></div><span></span>" + badgeCompte(c.statut || "ok") + "</div>";
      }).join("") + "</div></div>" +
      "</div></div>";
    $$("[data-nb]").forEach(function (b) { b.onclick = function () { nbJours = +b.dataset.nb; try { localStorage.setItem("va_tb_jours", nbJours); } catch (e) { /* rien */ } charger(); }; });
    $$("[data-filtre]").forEach(function (b) { b.onclick = function () { filtre = b.dataset.filtre; rendre(dernier); }; });
    var bulle = $("#bulle"), boite = $(".graphe-boite");
    $$(".graphe .barre").forEach(function (g) {
      g.onclick = function () { aller(g.dataset.jour); };
      g.onmousemove = function (ev) {
        var p = g.dataset.info.split("|"), r = boite.getBoundingClientRect();
        bulle.innerHTML = "<b>" + esc(p[0]) + "</b><br>" + p[1] + L(" envoyées", " sent") + "<br>" + p[2] + L(" en ligne", " live") + "<br>" + p[3] + L(" produits ajoutés", " products added") + "<br>" + p[4] + L(" photos", " photos");
        bulle.style.display = "block";
        var x = ev.clientX - r.left + 14; if (x + 190 > r.width) x = ev.clientX - r.left - 190;
        bulle.style.left = x + "px"; bulle.style.top = Math.max(0, ev.clientY - r.top - 40) + "px";
      };
      g.onmouseleave = function () { bulle.style.display = "none"; };
    });
  }
  charger();
  ETAT.minuteur = setInterval(function () { rafraichirEtat().then(function () { rendreMenu("accueil"); if (jour === dateIso(new Date())) charger(); }); }, 15000);
}

// ------------------------------------------------------------ page : nouvelle annonce
function choixTypes(actif, avecAuto) {
  var liste = (avecAuto ? [["", ico("auto"), L("Auto", "Auto"), L("je le détecte", "I detect it")]] : []).concat(Object.keys(TYPES).map(function (k) {
    return [k, ico(k), nomType(k), L(TYPES[k].aideFr, TYPES[k].aideEn)];
  }));
  return '<div class="types">' + liste.map(function (t) {
    return '<button type="button" data-type="' + t[0] + '" class="' + (t[0] === actif ? "actif" : "") + '"><span class="e">' + t[1] + "</span>" + esc(t[2]) + "<small>" + esc(t[3]) + "</small></button>";
  }).join("") + "</div>";
}
// Voyant « où en est le travail en arrière-plan » : lecteur Shein (extension Chrome), rédaction, photos
function voyantPreparation(p) {
  if (!p) return "";
  var lignes = [];
  var enAttente = p.a_lire > 0;
  if (p.lecteur_actif) lignes.push('<span class="ok">● ' + L("Lecteur Shein / Temu actif", "Shein / Temu reader active") + "</span>" + (enAttente ? " · " + p.a_lire + L(" lien(s) à lire", " link(s) to read") : ""));
  else lignes.push('<span class="erreur">● ' + L("Aucun Chrome ne lit les liens en ce moment", "No Chrome is reading links right now") + "</span>" + (enAttente ? " · " + p.a_lire + L(" lien(s) attendent", " link(s) waiting") : ""));
  if (p.redaction) lignes.push("" + p.redaction + L(" en rédaction", " being written"));
  if (p.photos) lignes.push("" + p.photos + L(" en photos API", " getting API photos"));
  if (p.variante) lignes.push('<a href="#articles?statut=variante">' + p.variante + L(" variante(s) à choisir", " variant(s) to choose") + "</a>");
  if (p.photos_a_faire && !p.photos_auto) lignes.push('<a href="#photos">' + p.photos_a_faire + L(" à photographier à la main", " to photograph by hand") + "</a>");
  var h = '<div class="alerte ' + (p.lecteur_actif || !enAttente ? "bleu" : "orange") + '">' + lignes.join(" &nbsp;·&nbsp; ");
  if (!p.lecteur_actif && enAttente) h += '<br><span class="aide">' + L("Shein bloque la lecture depuis le serveur : ce sont les Chrome avec l'extension Vinted Auto qui lisent les fiches. Laisse Chrome ouvert sur ton mini PC (ou sur un PC allumé) : la lecture reprend toute seule, même site fermé.", "Shein blocks reading from the server: Chrome browsers with the Vinted Auto extension read the pages. Keep Chrome open on your mini PC (or any PC that's on): reading resumes by itself, even with the site closed.") + "</span>";
  if (p.bloques_shein) h += '<br><span class="erreur">' + p.bloques_shein + L(" lien(s) bloqué(s) par la vérification Shein : résous le puzzle dans l'onglet Shein ouvert sur le PC qui lit, ou ", " link(s) blocked by Shein's check: solve the puzzle in the Shein tab open on the reading PC, or ") + '<a href="#articles?statut=echec">' + L("relis-les", "read them again") + "</a>.</span>";
  if (p.erreurs_lecture) h += '<br><span class="aide">' + p.erreurs_lecture + L(" lien(s) illisible(s) : ", " unreadable link(s): ") + '<a href="#articles?statut=echec">' + L("voir", "see") + "</a>.</span>";
  return h + "</div>";
}

function lireLiens(texte) {
  return String(texte || "").split(/[\s,;]+/).map(function (x) { return x.trim(); }).filter(function (x) { return /^https?:\/\//i.test(x); });
}

// « Nouvel article » ou « proche d'un best-seller » : compté dans le bon objectif de « Ma journée ».
// Le dernier choix est gardé 3 h dans ce navigateur : on part chercher en boutique et on revient (même par l'extension).
function retenirNiche(cle) { try { localStorage.setItem("va_niche", JSON.stringify({ cle: cle || "", quand: Date.now() })); } catch (e) { /* rien */ } }
function nicheRetenue() {
  try { var n = JSON.parse(localStorage.getItem("va_niche") || "{}"); return n.quand > Date.now() - 3 * 3600000 ? n.cle || "" : ""; } catch (e) { return ""; }
}
function choixNiche(el, rappel) {
  api("GET", "/api/niches").then(function (r) {
    if (!document.body.contains(el) || !r.lignes.length) return;
    var voulue = nicheRetenue();
    el.innerHTML = '<label for="niche">' + L("C'est un article…", "This item is…") + '</label><select id="niche"><option value="">' + L("nouveau", "new") + "</option>" + r.lignes.map(function (l) {
      return '<option value="' + esc(l.cle) + '">' + esc(L("proche du best-seller : ", "similar to the best-seller: ") + l.titre) + "</option>";
    }).join("") + '</select><p class="aide" id="nicheAide"></p>';
    var sel = $("#niche", el);
    if (r.lignes.some(function (l) { return l.cle === voulue; })) sel.value = voulue;
    function maj() {
      var l = r.lignes.filter(function (x) { return x.cle === sel.value; })[0];
      $("#nicheAide", el).textContent = l && l.comptes.length ? L("Comptes conseillés, qui ne vendent pas ce best-seller : ", "Suggested accounts, which don't sell this best-seller: ") + l.comptes.map(function (c) { return c.login; }).join(", ") : "";
      rappel(sel.value);
    }
    sel.onchange = function () { retenirNiche(sel.value); maj(); };
    maj();
  }).catch(function () { /* pas de ventes lues : l'article compte comme nouveau */ });
}

function pageAjouter(h) {
  if (h.q.brouillon) return pageBrouillon(h.q.brouillon);
  var ext = extensionPresente();
  var type = "";
  var liens = [], seul = true;
  try { seul = localStorage.getItem("va_choix_auto") !== "0"; } catch (e) { /* rien */ }
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Nouvelles annonces", "New listings") + '</h1><p class="sous-titre">' +
    L("Colle tes liens, choisis les comptes et clique sur Lancer. La variante et les photos se choisissent toutes seules, ou par toi si tu préfères. Tu peux ensuite fermer le site, tout continue sur le serveur.", "Paste your links, choose the accounts and click Start. The variant and photos are chosen for you, or by you if you prefer. You can then close the site, everything carries on on the server.") + "</p></div></div>" +
    (h.q.erreur ? '<div class="alerte rouge">' + esc(h.q.erreur) + "</div>" : "") +
    '<div id="voyant"></div>' +
    '<div class="carte"><h2><span class="etape-num">1</span>' + L("Liens Shein ou Temu", "Shein or Temu links") + ' <span class="badge sans" id="nbLiens">0</span></h2>' +
    '<div class="ligne"><input id="lien" autocomplete="off" style="flex:1;min-width:0;width:auto" placeholder="' + L("Colle un lien puis appuie sur Entrée", "Paste a link then press Enter") + '"><button id="ajLien">＋ ' + L("Ajouter", "Add") + "</button></div>" +
    '<p class="aide">' + L("Colle un lien et appuie sur Entrée. Clique sur la variante que tu veux vendre si tu en as une en tête. Pendant la lecture, tu peux déjà coller le lien suivant.", "Paste a link and press Enter. Click the variant you want to sell if you have one in mind. While it reads, you can already paste the next link.") + "</p>" +
    '<label class="ligne auto-choix"><input type="checkbox" id="toutSeul"' + (seul ? " checked" : "") + '><span class="etire"><b>' + L("Le logiciel choisit la variante et les photos", "The software chooses the variant and photos") + "</b><br>" +
    '<span class="aide">' + L("Il lit les photos d'avis, les compare à celles de l'annonce et garde celles qui montrent le vrai article. Ce que tu choisis toi-même reste tel quel. Environ 0,10 € par article.", "It reads the review photos, compares them with the listing's and keeps those showing the real item. Whatever you choose yourself stays as is. About €0.10 per item.") + "</span></span></label>" +
    '<div id="listeLiens" class="liste-liens"></div></div>' +
    '<div class="carte"><h2><span class="etape-num">2</span>' + L("Type d'annonce", "Listing type") + "</h2>" + choixTypes("", true) +
    '<p class="aide">' + L("« Auto » : le logiciel reconnaît chaque produit. Tu pourras toujours changer le type dans la fiche de l'article.", "“Auto”: the software recognises each product. You can always change the type on the item page.") + "</p>" + '<div id="choixNiche"></div></div>' +
    '<div class="carte"><h2><span class="etape-num">3</span>' + L("Sur quel compte ?", "On which account?") + '</h2><div id="comptes">…</div></div>' +
    '<div class="ligne"><button class="principal gros" id="go">' + L("Lancer", "Start") + ' <span id="goNb"></span></button>' +
    (ext && extensionAncienne() ? '<span class="erreur">' + L("Extension à mettre à jour : ", "Extension needs updating: ") + '<a href="#extension">' + L("comment faire", "how to") + "</a>" + "</span>" :
      ext ? '<span class="aide ok">✔ ' + L("Extension Shein / Temu prête dans ce Chrome", "Shein / Temu extension ready in this Chrome") + "</span>" : '<span class="aide">' + L("Pas d'extension dans ce navigateur : la lecture se fera sur un autre PC qui l'a (ton mini PC). ", "No extension in this browser: reading will happen on another PC that has it (your mini PC). ") + '<a href="#extension">' + L("L'installer ici", "Install it here") + "</a></span>") +
    '</div><p id="res"></p>' +
    '<p class="aide astuce">' + L("Astuce : ", "Tip: ") +
    L("Sur une fiche Shein ou Temu, choisis la taille / couleur puis clique sur l'icône de l'extension Vinted Auto (en haut à droite de Chrome) : la fiche arrive ici avec la variante déjà choisie.", "On a Shein or Temu page, choose the size / colour then click the Vinted Auto extension icon (top right of Chrome): the page arrives here with the variant already chosen.") + "</p>";

  // Liens préparés : [{id, lien, variante}] gardés dans ce navigateur (la liste revient si on ferme la page)
  try { liens = JSON.parse(localStorage.getItem("ajout_liens") || "[]").filter(function (l) { return l && l.id; }); } catch (e) { liens = []; }
  var etats = {}, signature = "";
  function garder() { localStorage.setItem("ajout_liens", JSON.stringify(liens.map(function (l) { return { id: l.id, lien: l.lien, variante: l.variante || "", photos: l.photos || [] }; }))); }
  function court(u) { u = String(u || "").replace(/^https?:\/\/(www\.|fr\.|m\.)?/i, ""); return u.length > 80 ? u.slice(0, 77) + "…" : u; }
  function manqueVariante(l) { var e = etats[l.id]; return e && e.statut === "lu" && (e.variantes || []).length > 1 && !l.variante && !(seul && !(l.photos || []).length); }
  function rendreListe() {
    $("#nbLiens").textContent = liens.length;
    $("#goNb").textContent = liens.length ? "(" + liens.length + ")" : "";
    $("#listeLiens").innerHTML = liens.map(function (l, i) {
      var e = etats[l.id] || { statut: "lecture" };
      var h = '<div class="lien-prep' + (manqueVariante(l) ? " a-choisir" : "") + '" id="lp' + l.id + '"><div class="ligne"><span class="n">' + (i + 1) + "</span>";
      if (e.statut === "lu") {
        h += (e.image ? '<img class="mini" src="' + esc(e.image) + '" referrerpolicy="no-referrer">' : "") +
          '<span class="etire"><b>' + esc(e.titre) + '</b><br><span class="aide">' + (e.couleur ? esc(e.couleur) + " · " : "") + euros(e.prix) +
          (e.deja_sur ? ' · <span style="color:var(--orange)">' + L("déjà sur ", "already on ") + e.deja_sur + L(" compte(s)", " account(s)") + "</span>" : "") + "</span></span>";
      } else if (e.statut === "erreur") {
        h += '<span class="etire"><span class="erreur">' + esc(e.erreur || L("Lecture impossible", "Could not read")) + '</span><br><span class="aide">' + esc(court(l.lien)) + '</span></span><button class="petit" data-relire="' + l.id + '">' + L("Relire", "Read again") + "</button>";
      } else {
        h += '<span class="etire">' + L("Lecture de la fiche…", "Reading the page…") + '<br><span class="aide">' + esc(court(l.lien)) + "</span></span>";
      }
      h += '<button class="petit" data-retirer="' + l.id + '" title="' + L("Retirer", "Remove") + '">✕</button></div>';
      if (e.statut === "lu") {
        if ((e.alertes || []).length) h += '<div class="alerte orange" style="margin:8px 0 0">' + L("À savoir : ", "Note: ") + esc(e.alertes.join(" · ")) + L(". Tu peux le lancer quand même.", ". You can start it anyway.") + "</div>";
        if ((e.couleurs_dispo || []).length > 1) {
          h += '<div class="couleurs">' + e.couleurs_dispo.map(function (c) {
            var actif = c.nom === e.couleur;
            return '<button type="button" class="petit' + (actif ? " actif" : "") + '" data-couleur="' + l.id + '" data-lien="' + esc(c.lien) + '"' + (actif ? " disabled" : "") + ">" +
              (c.image ? '<img src="' + esc(c.image) + '" referrerpolicy="no-referrer">' : "") + esc(c.nom) + "</button>";
          }).join("") + "</div>";
        }
        if ((e.variantes || []).length > 1) {
          h += '<p class="aide" style="margin:8px 0 4px">' + (l.variante ? "" + L("Variante choisie : ", "Chosen variant: ") + "<b>" + esc(l.variante) + "</b>" : (manqueVariante(l) ? '<b style="color:var(--orange)">' + L("Clique sur la variante que tu veux vendre :", "Click the variant you want to sell:") + "</b>" : L("Laisse vide pour que le logiciel choisisse, ou clique sur la variante que tu veux :", "Leave empty to let the software choose, or click the variant you want:"))) + "</p>" +
            grilleVariantes(e.variantes, l.variante).replace(/data-variante=/g, 'data-pid="' + l.id + '" data-variante=');
        }
        h += photosOuAuto(l.id, seul, (l.photos || []).length, l.variante, grillePhotos(e.photos, l.photos || [], l.variante) + blocAvis(l.id, e, e.variantes, l.photos || [], l.variante));
      }
      return h + "</div>";
    }).join("");
    $$("[data-retirer]").forEach(function (b) { b.onclick = function () {
      var id = +b.dataset.retirer;
      liens = liens.filter(function (x) { return x.id !== id; }); garder(); rendreListe();
      api("DELETE", "/api/preparer/" + id).catch(function () { /* rien */ });
    }; });
    $$("[data-relire]").forEach(function (b) { b.onclick = function () {
      api("POST", "/api/produits/" + b.dataset.relire + "/relire").then(function () { etats[b.dataset.relire].statut = "lecture"; rendreListe(); actualiser(); envoyerAExtension([{ id: +b.dataset.relire, lien: etats[b.dataset.relire].lien }]); }).catch(function (e) { toast(e.message); });
    }; });
    $$("[data-couleur]").forEach(function (b) { b.onclick = function () {
      var id = +b.dataset.couleur;
      api("POST", "/api/preparer/" + id + "/couleur", { lien: b.dataset.lien }).then(function () {
        liens.forEach(function (x) { if (x.id === id) { x.lien = b.dataset.lien; x.variante = ""; x.photos = []; } }); garder();
        etats[id] = { statut: "lecture" }; rendreListe(); envoyerAExtension([{ id: id, lien: b.dataset.lien }]);
      }).catch(function (e) { toast(e.message); });
    }; });
    liens.forEach(function (l) {
      var e = etats[l.id], z = $("#lp" + l.id);
      if (e && e.statut === "lu") brancherGrillePhotos(z, e.photos, l.photos || [], l.variante, function (choix) { l.photos = choix; garder(); rendreListe(); });
      if (e && e.statut === "lu") brancherAvis(z, l.id, e, l.variante, rendreListe);
    });
    $$("[data-pid]").forEach(function (b) { b.onclick = function () {
      var id = +b.dataset.pid;
      liens.forEach(function (x) { if (x.id === id) { x.variante = b.dataset.variante; x.photos = photosPour(etats[id].photos, x.photos || [], x.variante, etats[id].avis); } }); garder(); rendreListe();
      if (!liens.some(manqueVariante)) $("#res").innerHTML = "";
    }; });
  }
  function actualiser() {
    if (!liens.length) { rendreListe(); return Promise.resolve(); }
    return api("GET", "/api/preparer?ids=" + liens.map(function (l) { return l.id; }).join(",")).then(function (r) {
      var vus = {};
      (r.liens || []).forEach(function (e) {
        vus[e.id] = 1; etats[e.id] = e;
        liens.forEach(function (l) {
          // La variante sélectionnée sur la page Shein (bouton de l'extension) est proposée d'office
          if (l.id === e.id && !l.variante && e.variante_choisie && (e.variantes || []).length > 1) l.variante = e.variante_choisie;
        });
      });
      // Liens déjà lancés ou effacés : retirés de la liste
      liens = liens.filter(function (l) { return vus[l.id] && !etats[l.id].lance; }); garder();
      var sig = JSON.stringify([liens, etats]);
      if (sig !== signature && $("#listeLiens")) { signature = sig; rendreListe(); }
    }).catch(function () { /* on réessaiera */ });
  }
  function ajouterTexte(texte) {
    texte = String(texte || "").trim();
    if (!texte) return;
    // Lien déjà dans la liste : on ne le relit pas
    var nouveaux = texte.split(/\n+/).filter(function (ligne) {
      var u = lireLiens(ligne)[0];
      return u && !liens.some(function (l) { return l.lien.split("?")[0] === u.split("?")[0]; });
    });
    if (!nouveaux.length) { toast(lireLiens(texte).length ? L("Ce lien est déjà dans la liste.", "This link is already in the list.") : L("Ce n'est pas un lien.", "That's not a link.")); return; }
    api("POST", "/api/preparer", { liens: nouveaux.join("\n") }).then(function (r) {
      r.liens.forEach(function (l) { liens.push({ id: l.id, lien: l.lien, variante: "" }); etats[l.id] = { statut: "lecture" }; });
      garder(); rendreListe();
      envoyerAExtension(r.liens.slice(0, 5));      // ce Chrome a l'extension : lecture tout de suite
    }).catch(function (e) { toast(e.message, 6000); });
  }
  $("#lien").onkeydown = function (ev) {
    if (ev.key === "Enter") { ev.preventDefault(); ajouterTexte(this.value); this.value = ""; }
  };
  $("#lien").onpaste = function (ev) {
    // Liste de plusieurs lignes collée d'un coup : tout est ajouté directement
    var t = (ev.clipboardData || window.clipboardData).getData("text");
    if (/\n/.test(t.trim())) { ev.preventDefault(); ajouterTexte(t); this.value = ""; }
  };
  $("#toutSeul").onchange = function () {
    seul = this.checked;
    try { localStorage.setItem("va_choix_auto", seul ? "1" : "0"); } catch (e) { /* rien */ }
    rendreListe();
  };
  $("#ajLien").onclick = function () { ajouterTexte($("#lien").value); $("#lien").value = ""; $("#lien").focus(); };
  $("#lien").focus();
  var niche = "";
  choixNiche($("#choixNiche"), function (cle) { niche = cle; });
  rendreListe();
  actualiser();

  function majComptes() {
    dessinerComptes($("#comptes"), ETAT.comptes, type);
  }
  chargerComptes().then(majComptes);
  $$("[data-type]").forEach(function (b) { b.onclick = function () { type = b.dataset.type; $$("[data-type]").forEach(function (x) { x.classList.toggle("actif", x === b); }); majComptes(); }; });

  function voyant() {
    if (!$("#voyant")) return;
    api("GET", "/api/preparation").then(function (p) { if ($("#voyant")) $("#voyant").innerHTML = voyantPreparation(p); }).catch(function () { /* rien */ });
  }
  voyant();
  var tic = 0;
  ETAT.minuteur = setInterval(function () { tic++; actualiser(); if (tic % 5 === 0) voyant(); }, 3000);

  $("#go").onclick = function () {
    if (!liens.length) { $("#res").innerHTML = '<span class="erreur">' + L("Ajoute au moins un lien.", "Add at least one link.") + "</span>"; return; }
    var manque = liens.filter(manqueVariante);
    if (manque.length) {
      $("#res").innerHTML = '<span class="erreur">' + L("Choisis la variante de chaque article (encadrés en orange).", "Choose the variant of each item (framed in orange).") + "</span>";
      var el = $("#lp" + manque[0].id); if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    var corps = { liens: liens.map(function (l) { return { id: l.id, variante: l.variante || "", photos: l.photos || [] }; }), type: type, niche: niche, comptes: comptesCoches(), auto: seul };
    if (!corps.comptes.length) {
      $("#res").innerHTML = '<span class="erreur">' + L("Choisis au moins un compte.", "Choose at least one account.") + "</span>";
      return;
    }
    var b = this; b.disabled = true;
    api("POST", "/api/lancer", corps).then(function (r) {
      liens = []; garder();
      toast(r.produits.length + L(" produit(s) lancé(s), ", " product(s) started, ") + r.annonces + L(" annonce(s) à créer. Tu peux fermer le site : tout continue sur le serveur.", " listing(s) to create. You can close the site: everything carries on on the server.") +
        (r.en_lecture ? " " + r.en_lecture + (seul ? L(" pas encore lu(s).", " not read yet.") : L(" pas encore lu(s) : sa variante sera à choisir dans Articles.", " not read yet: its variant will have to be chosen in Items.")) : ""), 9000);
      location.hash = r.produits.length === 1 ? "#articles?produit=" + r.produits[0].id : "#articles?vue=ici";
    }).catch(function (e) { $("#res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; b.disabled = false; });
  };
}

// Fiche envoyée par le bouton de l'extension : choisir variante, type et comptes
function pageBrouillon(id) {
  $("#page").innerHTML = '<div class="entete"><h1 class="etire">' + L("Nouvel article", "New item") + '</h1></div><div id="b" class="carte">…</div>';
  Promise.all([api("GET", "/api/brouillons/" + id), chargerComptes()]).then(function (res) {
    var d = res[0], f = d.fiche, type = "", variante = f.variante_choisie || "", niche = "", photos = [], autoVoulu = true;
    try { autoVoulu = localStorage.getItem("va_choix_auto") !== "0"; } catch (e) { /* rien */ }
    $("#b").insertAdjacentHTML("beforebegin", '<div class="carte" id="choixNiche" style="padding-top:8px"></div>');
    choixNiche($("#choixNiche"), function (cle) { niche = cle; });
    function rendre() {
      var coches = comptesCoches();
      $("#b").innerHTML = '<div class="ligne" style="align-items:flex-start;gap:16px">' + (f.images[0] ? '<img class="vignette" style="width:110px;height:146px" src="' + esc(f.images[0]) + '" referrerpolicy="no-referrer">' : "") +
        '<div class="etire"><h2>' + esc(f.titre) + '</h2><p class="aide">' + esc(f.couleur) + " · " + esc(f.prix_texte || euros(f.prix)) + "</p></div></div>" +
        ((f.variantes || []).length > 1 ? "<h3>" + L("Variante achetée", "Variant bought") + "</h3>" + grilleVariantes(f.variantes, variante) : "") + '<div style="margin-top:14px">' + photosOuAuto(id, autoVoulu, photos.length, variante, grillePhotos(d.photos, photos, variante) + blocAvis(id, d, f.variantes, photos, variante)) + "</div>" +
        "<h3>" + L("Type d'annonce", "Listing type") + "</h3>" + choixTypes(type, true) +
        "<h3>" + L("Sur quel compte ?", "On which account?") + '</h3><div id="comptes"></div>' +
        '<div class="ligne" style="margin-top:16px"><button class="principal gros" id="go">' + L("Créer les annonces", "Create the listings") + '</button></div><p id="res"></p>';
      dessinerComptes($("#comptes"), res[1], type, coches);
      $$("[data-variante]").forEach(function (b) { b.onclick = function () { variante = b.dataset.variante; photos = photosPour(d.photos, photos, variante, d.avis); rendre(); }; });
      brancherGrillePhotos($("#b"), d.photos, photos, variante, function (choix) { photos = choix; rendre(); });
      brancherAvis($("#b"), id, d, variante, rendre);
      $$("[data-type]").forEach(function (b) { b.onclick = function () { type = b.dataset.type; rendre(); }; });
      $("#go").onclick = function () {
        var seul = autoVoulu && !photos.length;
        if ((f.variantes || []).length > 1 && !variante && !seul) return toast(L("Choisis d'abord la variante achetée.", "First choose the variant you bought."));
        if (!comptesCoches().length) return toast(L("Choisis au moins un compte.", "Choose at least one account."));
        api("POST", "/api/brouillons/" + id + "/valider", { comptes: comptesCoches(), variante: variante, type: type, niche: niche, photos: photos, auto: seul }).then(function () {
          toast(L("C'est parti : les annonces sont en cours de rédaction.", "Off we go: the listings are being written.")); location.hash = "#articles?vue=ici";
        }).catch(function (e) { $("#res").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; });
      };
    }
    rendre();
  }).catch(function (e) { $("#b").innerHTML = '<p class="erreur">' + esc(e.message) + '</p><a href="#articles">' + L("Retour aux articles", "Back to items") + "</a>"; });
}

// Photos du site sur lesquelles l'IA s'appuie : photos = [{url, variantes}], choisies = [url]. Rien de choisi = tri automatique.
var PHOTOS_MAX = 12;
function photosEnOrdre(photos, variante) {
  var a = function (p) { return (p.variantes || []).indexOf(variante) >= 0 ? 0 : 1; };
  return (photos || []).map(function (p, i) { return [a(p), i, p]; }).sort(function (x, y) { return x[0] - y[0] || x[1] - y[1]; }).map(function (x) { return x[2]; });
}
// Changer de variante retire du choix les photos propres à une autre variante
function photosPour(photos, choisies, variante, avis) {
  var lu = lectureAvis(avis, variante), deClients = lu ? lu.memes.concat(lu.autres).map(function (p) { return p.url; }) : [];
  return choisies.filter(function (u) {
    if (deClients.indexOf(u) >= 0) return true;
    var p = (photos || []).filter(function (x) { return x.url === u; })[0];
    return p && (!(p.variantes || []).length || p.variantes.indexOf(variante) >= 0);
  });
}
function grillePhotos(photos, choisies, variante) {
  var liste = photosEnOrdre(photos, variante);
  if (!liste.length) return "";
  // « Toutes » ne concerne que les photos du site : les photos d'avis déjà choisies restent
  return '<div class="choix-photos"><div class="ligne"><b class="etire">' + L("Photos sur lesquelles l'IA s'appuie", "Photos the AI relies on") + ' <span class="aide">' +
    (choisies.length ? choisies.length + L(" choisie(s)", " chosen") : L("aucune choisie", "none chosen")) + "</span></b>" +
    '<button type="button" class="petit" data-photos-toutes="1">' + (liste.length > PHOTOS_MAX ? L("Les 12 premières", "First 12") : L("Toutes", "All")) + '</button><button type="button" class="petit" data-photos-aucune="1"' + (choisies.length ? "" : " disabled") + ">" + L("Aucune", "None") + "</button></div>" +
    '<p class="aide">' + (choisies.length ? L("L'IA copiera l'article exactement comme sur ces photos, et n'en regardera aucune autre.", "The AI will copy the item exactly as on these photos, and won't look at any other.") :
      L("Clique sur celles qui montrent le vrai article. Si tu n'en choisis aucune, le logiciel trie tout seul.", "Click the ones that show the real item. If you choose none, the software sorts them itself.")) + " " +
      (choisies.length > 6 ? "<b>" + L("Au-delà de 6 photos, l'IA copie moins bien les détails : garde les meilleures.", "Beyond 6 photos the AI copies details less well: keep the best ones.") + "</b>" :
        L("L'idéal : 3 à 6 photos nettes, dont une du dos.", "Best: 3 to 6 sharp photos, including one of the back.")) + "</p>" +
    '<div class="photos-choix">' + liste.map(function (p) {
      var n = choisies.indexOf(p.url), noms = p.variantes || [];
      return '<div class="photo-choix' + (n >= 0 ? " actif" : "") + '"><button type="button" data-photo="' + esc(p.url) + '" aria-pressed="' + (n >= 0) + '"><img src="' + esc(p.url) + '" loading="lazy" referrerpolicy="no-referrer">' +
        (n >= 0 ? '<span class="coche-photo">✓</span>' : "") + "</button>" + '<a href="' + esc(p.url) + '" target="_blank" rel="noopener" title="' + L("Voir en grand", "View full size") + '">↗</a>' +
        (noms.length ? '<small title="' + esc(noms.join(", ")) + '">' + esc(noms.length > 2 ? noms.length + L(" variantes", " variants") : noms.join(", ")) + "</small>" : "") + "</div>";
    }).join("") + "</div></div>";
}
function brancherGrillePhotos(racine, photos, choisies, variante, change) {
  $$("[data-photo]", racine).forEach(function (b) { b.onclick = function () {
    var u = b.dataset.photo, reste = choisies.filter(function (x) { return x !== u; });
    if (reste.length === choisies.length) {
      if (choisies.length >= PHOTOS_MAX) return toast(L("12 photos au plus : l'IA n'en accepte pas davantage.", "12 photos at most: the AI doesn't accept more."));
      reste.push(u);
    }
    change(reste);
  }; });
  $$("[data-photos-toutes]", racine).forEach(function (b) { b.onclick = function () {
    var site = photosEnOrdre(photos, variante).map(function (p) { return p.url; });
    change(choisies.filter(function (u) { return site.indexOf(u) < 0; }).concat(site).slice(0, PHOTOS_MAX));
  }; });
  $$("[data-photos-aucune]", racine).forEach(function (b) { b.onclick = function () { change([]); }; });
}

// Choix automatique : on n'affiche pas une grille qui a l'air d'attendre Ethan. Elle reste rangée dessous, s'il veut choisir lui-même.
function photosOuAuto(pid, auto, nb, variante, choix) {
  if (!auto || !choix) return choix;
  return '<div class="photos-auto"><p>' + (nb ?
    "<b>" + L("Tes photos seront gardées : le logiciel n'en choisira pas d'autres.", "Your photos will be kept: the software won't choose others.") + "</b> " + L("Clique « Aucune » pour le laisser choisir.", "Click “None” to let it choose.") :
    "<b>✓ " + L("Photos : le logiciel s'en occupe, tu n'as rien à choisir.", "Photos: the software takes care of it, nothing for you to choose.") + "</b> " +
      (variante ? L("Au lancement, il lit les avis de cette variante, compare les photos des clients à celles de l'annonce et garde les bonnes.", "Once started, it reads this variant's reviews, compares customer photos with the listing's and keeps the right ones.")
        : L("Au lancement, il lit les avis, compare les photos des clients à celles de l'annonce et garde les bonnes.", "Once started, it reads the reviews, compares customer photos with the listing's and keeps the right ones.")) + " " +
      L("Tu les verras dans Vérification.", "You'll see them in Verification.")) + "</p>" +
    '<details data-avis-pli="' + pid + 'main"' + (nb || AVIS_OUVERTS[pid + "main"] ? " open" : "") + '><summary class="aide">' + L("Je préfère choisir les photos moi-même", "I'd rather choose the photos myself") + "</summary>" + choix + "</details></div>";
}

// Photos des avis Shein et Temu (ce que les clients ont reçu) : cherchées sur clic, pour la variante choisie. Référence pour l'IA, jamais publiées.
var AVIS_OUVERTS = {}, AVIS_SUIVIS = {}, AVIS_EN_COURS = ["attente", "lecture", "verification", "tri"];
function lectureAvis(avis, variante) { return avis && avis.lectures ? avis.lectures[(avis.cles || {})[variante] || ""] : null; }
function blocAvis(pid, cible, variantes, choisies, variante) {
  if (!cible.avis || !cible.avis.lectures || !pleinAcces()) return "";
  var lu = lectureAvis(cible.avis, variante), manque = (variantes || []).length > 1 && !variante, cle = (cible.avis.cles || {})[variante] || "";
  if (manque) lu = null;
  var actif = lu && AVIS_EN_COURS.indexOf(lu.etat) >= 0, v = versionExtension(), mini = cible.avis.extension || [3, 11], num = mini.join("."),
    vieille = !!v[0] && (v[0] < mini[0] || (v[0] === mini[0] && (v[1] || 0) < mini[1])), site = cible.avis.boutique || "Shein";
  function vue(p) {
    var n = choisies.indexOf(p.url) >= 0;
    var note = !p.meme ? p.achat || L("variante inconnue", "unknown variant") : p.bonne === false ? p.raison : p.bonne ? L("vérifiée", "checked") : L("pas vérifiée", "not checked");
    return '<div class="photo-choix' + (n ? " actif" : "") + '"><button type="button" data-photo="' + esc(p.url) + '" aria-pressed="' + n + '"><img src="' + esc(p.url) + '" loading="lazy" referrerpolicy="no-referrer">' +
      (n ? '<span class="coche-photo">✓</span>' : "") + '</button><a href="' + esc(p.url) + '" target="_blank" rel="noopener" title="' + L("Voir en grand", "View full size") + '">↗</a><small title="' + esc(note + (p.meme && p.achat ? " · " + p.achat : "")) + '">' + esc(note) + "</small></div>";
  }
  function pli(nom, titre, liste) {
    if (!liste.length) return "";
    return '<details data-avis-pli="' + pid + nom + '"' + (AVIS_OUVERTS[pid + nom] ? " open" : "") + '><summary class="aide">' + titre + " (" + liste.length + ')</summary><div class="photos-choix">' + liste.map(vue).join("") + "</div></details>";
  }
  var h = '<div class="choix-photos avis-shein"><div class="ligne"><b class="etire">' + L("Photos des avis clients", "Customer review photos") + "</b>" +
    '<button type="button" class="petit" data-avis="' + pid + '"' + (actif || manque || vieille ? " disabled" : "") + ">" + (actif ? L("Recherche en cours…", "Searching…") : lu ? L("Chercher à nouveau", "Search again") : L("Chercher les photos d'avis", "Find review photos")) + "</button></div>";
  if (vieille) h += '<p class="aide">' + L("Il faut l'extension " + num + " : ", "Extension " + num + " is needed: ") + '<a href="#extension">' + L("la mettre à jour", "update it") + "</a>.</p>";
  else if (manque) h += '<p class="aide">' + L("Choisis d'abord la variante.", "First choose the variant.") + "</p>";
  else if (!lu) h += '<p class="aide">' + (cle ? L("On prend les avis de ceux qui ont acheté la même variante.", "Uses reviews from people who bought the same variant.") : L("On prend tous les avis de cet article (de la même couleur s'il y en a plusieurs).", "Uses all reviews of this item (same colour if there are several).")) + " " +
    L(site + " s'ouvre un court moment dans un onglet. Ces photos guident l'IA et ne sont jamais publiées.", site + " opens briefly in a tab. These photos guide the AI and are never published.") + "</p>";
  if (lu) {
    var texte = lu.message || (lu.etat === "attente" ? L("En attente de l'extension…", "Waiting for the extension…") : lu.etat === "lecture" ? L("Lecture des avis sur " + site + "…", "Reading reviews on " + site + "…") : lu.etat === "tri" ? L("L'IA vérifie les photos…", "The AI is checking the photos…") : "");
    if (texte) h += lu.etat === "verification" ? '<div class="alerte orange">' + esc(texte) + "</div>" : '<p class="' + (lu.etat === "erreur" ? "erreur" : "aide") + '">' + esc(texte) + "</p>";
    if (lu.etat !== "tri") {
      var bonnes = lu.memes.filter(function (p) { return p.bonne !== false; });
      if (bonnes.length) h += '<div class="photos-choix">' + bonnes.map(vue).join("") + "</div>";
      h += pli("ecartees", L("Écartées par la vérification", "Set aside by the check"), lu.memes.filter(function (p) { return p.bonne === false; })) +
        pli("autres", L("Autres variantes, ou ancien nom de la même", "Other variants, or an old name for this one"), lu.autres);
    }
  }
  return h + "</div>";
}
// cible = objet de la page qui porte « avis » ; il est mis à jour, puis la page est redessinée
function brancherAvis(racine, pid, cible, variante, redessiner) {
  $$("[data-avis-pli]", racine).forEach(function (d) { d.ontoggle = function () { AVIS_OUVERTS[d.dataset.avisPli] = d.open; }; });
  function suivre() {
    var jeton = AVIS_SUIVIS[pid] = {};
    setTimeout(function () {
      if (AVIS_SUIVIS[pid] !== jeton || !racine.isConnected) return;
      api("GET", "/api/produits/" + pid + "/avis").then(function (r) {
        if (AVIS_SUIVIS[pid] !== jeton || !racine.isConnected) return;
        var change = JSON.stringify(r.avis) !== JSON.stringify(cible.avis);
        cible.avis = r.avis;
        if (change) redessiner(); else suivre();
      }).catch(suivre);
    }, 3000);
  }
  var lu = lectureAvis(cible.avis, variante);
  if (lu && AVIS_EN_COURS.indexOf(lu.etat) >= 0) suivre();
  $$("[data-avis]", racine).forEach(function (b) { b.onclick = function () {
    b.disabled = true;
    api("POST", "/api/produits/" + pid + "/avis", { variante: variante || "" }).then(function (r) {
      cible.avis = r.avis; window.postMessage({ source: "vinted-auto-site", type: "avis" }, location.origin); redessiner();
    }).catch(function (e) { toast(e.message, 6000); b.disabled = false; });
  }; });
}

// Ce que la comparaison entre les photos des clients et celles de l'annonce a donné (choix automatique)
function blocVerdict(v) {
  if (!v) return "";
  var t = v.fidele === true ? L("Les photos de l'annonce montrent bien le vrai article.", "The listing photos do show the real item.")
    : v.fidele === false ? L("Les photos de l'annonce ne montrent pas exactement le vrai article : je n'ai pris que celles des clients.", "The listing photos don't show the exact item: only customer photos were used.")
    : L("Photos de l'annonce pas vérifiées.", "Listing photos not checked.");
  return '<div class="alerte ' + (v.fidele === true ? "vert" : "orange") + ' verdict"><b>' + t + "</b>" + (v.raison ? "<br>" + esc(v.raison) : "") + "</div>";
}

function grilleVariantes(vs, choisie) {
  return '<div class="variantes">' + vs.map(function (v) {
    return '<button type="button" class="variante' + (v.nom === choisie ? " actif" : "") + (v.stock === 0 ? " epuise" : "") + '" data-variante="' + esc(v.nom) + '">' +
      (v.image ? '<img src="' + esc(v.image) + '" referrerpolicy="no-referrer" loading="lazy">' : "") +
      '<span class="n">' + esc(v.nom) + '</span>' + (v.mesures ? '<span class="p">' + esc(v.mesures) + '</span>' : "") + '<span class="p">' + (v.prix ? euros(v.prix) : L("prix inconnu", "price unknown")) + (v.stock === 0 ? " · " + L("épuisé", "sold out") : "") + "</span></button>";
  }).join("") + "</div>";
}

// ------------------------------------------------------------ page : articles (regroupés par produit)
var FILTRES = { statut: "", compte: "" };
function pageArticles(h) {
  if (h && h.q && h.q.statut != null) FILTRES.statut = h.q.statut;
  var seulProduit = h && h.q && h.q.produit;
  var groupes = [["", L("Tout", "All")], ["variante", etape("variante")], ["lecture,generation", L("En préparation", "In progress")], ["a_photographier", etape("a_photographier")], ["prete", etape("prete")], ["programmee", etape("programmee")], ["en_file,envoi", etape("en_file")], ["publiee", etape("publiee")], ["echec", etape("echec")]];
  if (h && h.q && (h.q.statut != null || h.q.produit)) retenirVueArticles("ici");
  else if (h && h.q && h.q.vue) retenirVueArticles(h.q.vue);
  if (pleinAcces() && vueArticles() === "vinted") return pageSurVinted(h);
  if (pleinAcces() && vueArticles() === "verifier") return pageAVerifier();
  var cpt = (ETAT.etat && ETAT.etat.compteurs) || {};
  function n(g) { return g ? g.split(",").reduce(function (s, k) { return s + (cpt[k] || 0); }, 0) : ""; }
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Articles", "Items") + '</h1><p class="sous-titre">' + L("Un produit = une annonce par compte.", "One product = one listing per account.") + "</p></div></div>" + (pleinAcces() ? basculeArticles("ici") : "") +
    '<div class="filtres">' + groupes.map(function (g) { var x = n(g[0]); return '<button class="puce ' + (FILTRES.statut === g[0] ? "actif" : "") + '" data-s="' + g[0] + '">' + esc(g[1]) + (x ? ' <span class="n">' + x + "</span>" : "") + "</button>"; }).join("") +
    '<select id="fc" style="width:auto"><option value="">' + L("Tous les comptes", "All accounts") + "</option></select></div>" +
    '<div class="barre-actions ligne"><button class="petit" id="toutCocher">' + L("Tout cocher", "Select all") + '</button><button class="petit" id="pub">' + L("Publier la sélection", "Publish selection") + "</button>" +
    '<button class="petit" id="relancer">' + L("Relancer les échecs", "Retry failures") + (cpt.echec ? " (" + cpt.echec + ")" : "") + "</button>" +
    '<button class="petit danger" id="supprSel">' + L("Supprimer la sélection", "Delete selection") + '</button><span class="aide etire" id="sel"></span></div>' +
    '<div class="liste" id="liste"><p class="vide">…</p></div>';
  $$("[data-s]").forEach(function (b) { b.onclick = function () { FILTRES.statut = b.dataset.s; location.hash = "#articles"; pageArticles({ q: {} }); }; });
  chargerComptes().then(function () {
    $("#fc").innerHTML += ETAT.comptes.filter(function (c) { return c.relie; }).map(function (c) { return '<option value="' + esc(c.id) + '"' + (FILTRES.compte === c.id ? " selected" : "") + ">" + esc(c.login) + "</option>"; }).join("");
  });
  $("#fc").onchange = function () { FILTRES.compte = this.value; charger(); };
  var coches = {}, produits = [];
  function majSel() { var k = Object.keys(coches).length; $("#sel").textContent = k ? k + L(" produit(s) sélectionné(s)", " product(s) selected") : ""; }
  function charger() {
    var q = []; if (FILTRES.statut) q.push("statut=" + FILTRES.statut); if (FILTRES.compte) q.push("compte=" + encodeURIComponent(FILTRES.compte));
    api("GET", "/api/annonces?" + q.join("&")).then(function (r) {
      if (!$("#liste")) return;
      var parP = {}, ordre = [];
      r.annonces.forEach(function (a) {
        if (seulProduit && String(a.produit_id) !== String(seulProduit)) return;
        if (!parP[a.produit_id]) { parP[a.produit_id] = { id: a.produit_id, annonces: [], a: a }; ordre.push(a.produit_id); }
        parP[a.produit_id].annonces.push(a);
      });
      produits = ordre.map(function (k) { return parP[k]; });
      if (!produits.length) { $("#liste").innerHTML = '<p class="vide">' + L("Rien ici pour l'instant.", "Nothing here yet.") + ' <a href="#ajouter">' + L("Ajoute un lien Shein ou Temu", "Add a Shein or Temu link") + "</a>.</p>"; return; }
      $("#liste").innerHTML = (seulProduit ? '<p class="aide"><a href="#articles">← ' + L("Voir tous les articles", "See all items") + "</a></p>" : "") + produits.map(function (p) {
        var a = p.a, err = p.annonces.filter(function (x) { return x.erreur; })[0];
        var attente = p.annonces.some(function (x) { return x.statut === "variante"; });
        return '<div class="produit"><input type="checkbox" class="coche" data-p="' + p.id + '"' + (coches[p.id] ? " checked" : "") + ">" +
          '<a href="#article/' + a.id + '">' + (a.image ? '<img src="' + esc(a.image) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') + "</a>" +
          '<div style="min-width:0"><a class="t" href="#article/' + a.id + '">' + esc(a.titre) + '</a><div class="m">' + badgeType(a.type) + (a.variante ? " · " + esc(a.variante) : "") + (a.prix ? " · " + euros(a.prix) : "") + "</div>" +
          (attente ? '<div class="alerte orange" style="margin:6px 0 0;padding:6px 10px">' + L("Choisis la variante achetée", "Choose the variant you bought") + ' <a href="#article/' + a.id + '">' + L("→ choisir", "→ choose") + "</a></div>" : "") +
          (err && !attente ? '<div class="' + (err.statut === "lecture" ? "aide" : "erreur") + '">' + esc(err.erreur) + "</div>" : "") +
          '<div class="annonces-mini">' + p.annonces.map(function (x) { return '<a href="#article/' + x.id + '" title="' + esc(x.compte) + '">' + esc(x.compte) + " " + badge(x.statut) + (x.modif ? ' <span class="badge b-modif">' + L("modification", "edit") + "</span>" : "") + "</a>"; }).join("") + "</div></div>" +
          '<div class="ligne"><a class="bouton petit" href="#article/' + a.id + '">' + L("Ouvrir", "Open") + '</a><button class="petit danger" data-suppr="' + p.id + '" title="' + esc(L("Supprimer ce produit", "Delete this product")) + '">🗑️</button></div></div>';
      }).join("");
      $$(".coche").forEach(function (c) { c.onchange = function () { if (c.checked) coches[c.dataset.p] = 1; else delete coches[c.dataset.p]; majSel(); }; });
      $$("[data-suppr]").forEach(function (b) {
        b.onclick = function () {
          if (!confirm(L("Supprimer ce produit et toutes ses annonces de la liste ?\n\nLes annonces en file Scalency sont retirées de la file. Rien n'est supprimé sur Vinted.", "Delete this product and all its listings from the list?\n\nListings in the Scalency queue are removed from the queue. Nothing is deleted on Vinted."))) return;
          api("POST", "/api/produits/" + b.dataset.suppr + "/supprimer").then(function (r) { toast(r.message); rafraichirEtat().then(charger); }).catch(function (e) { toast(e.message, 6000); });
        };
      });
    }).catch(function (e) { if ($("#liste")) $("#liste").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  $("#toutCocher").onclick = function () {
    var tous = produits.length && produits.every(function (p) { return coches[p.id]; });
    produits.forEach(function (p) { if (tous) delete coches[p.id]; else coches[p.id] = 1; });
    $$(".coche").forEach(function (c) { c.checked = !!coches[c.dataset.p]; }); majSel();
    this.textContent = tous ? L("Tout cocher", "Select all") : L("Tout décocher", "Unselect all");
  };
  $("#supprSel").onclick = function () {
    var ids = Object.keys(coches);
    if (!ids.length) return toast(L("Coche d'abord les produits à supprimer.", "First tick the products to delete."));
    if (!confirm(L("Supprimer ", "Delete ") + ids.length + L(" produit(s) et leurs annonces de la liste ? Rien n'est supprimé sur Vinted.", " product(s) and their listings from the list? Nothing is deleted on Vinted."))) return;
    Promise.all(ids.map(function (i) { return api("POST", "/api/produits/" + i + "/supprimer"); })).then(function () { toast(L("Supprimé ✔", "Deleted ✔")); coches = {}; majSel(); rafraichirEtat().then(charger); })
      .catch(function (e) { toast(e.message, 6000); charger(); });
  };
  $("#relancer").onclick = function () {
    var b = this, ids = Object.keys(coches);           // des produits cochés : seulement ceux-là ; sinon tous (ou ceux du compte choisi)
    b.disabled = true;
    api("GET", "/api/relancer?compte=" + encodeURIComponent(FILTRES.compte) + "&produits=" + ids.join(",")).then(function (r) {
      var e = r.etapes, n = function (k) { return e[k] || 0; }, l = [];
      var total = n("lecture") + n("redaction") + n("photos") + n("verification") + n("publication"), main = n("doublon") + n("completer");
      if (!total) { toast(main ? main + L(" annonce(s) à corriger à la main : ouvre-les pour voir pourquoi.", " listing(s) to fix by hand: open them to see why.") : L("Aucun échec à relancer.", "No failure to retry."), 6000); return; }
      if (n("lecture")) l.push(n("lecture") + L(" : fiche Shein / Temu à relire", ": Shein / Temu page to read again"));
      if (n("redaction")) l.push(n("redaction") + L(" : texte à rédiger, puis photos", ": text to write, then photos"));
      if (n("photos")) l.push(n("photos") + L(" : photos à faire", ": photos to make"));
      if (n("verification")) l.push(n("verification") + L(" : retour dans « Vérification »", ": back to “Check”"));
      if (n("publication")) l.push(n("publication") + L(" : nouvelle demande à Scalency (sauf si déjà en ligne)", ": new request to Scalency (unless already online)"));
      if (main) l.push(main + L(" : à corriger à la main, pas relancée(s)", ": to fix by hand, not retried"));
      if (!confirm(L("Relancer ", "Retry ") + total + L(" annonce(s) en échec ?", " failed listing(s)?") + "\n\n" + l.join("\n"))) return;
      return api("POST", "/api/relancer", { compte: FILTRES.compte, produits: ids.map(Number) }).then(function (rep) {
        toast(L(rep.message, "Retried ✔ Follow the status in the list."), 8000);
        if (rep.faits.lecture) relancerLectures();
        coches = {}; majSel(); return rafraichirEtat().then(charger);
      });
    }).catch(function (e) { toast(e.message, 9000); }).then(function () { b.disabled = false; });
  };
  $("#pub").onclick = function () {
    var ids = [];
    produits.forEach(function (p) { if (coches[p.id]) p.annonces.forEach(function (a) { if (["prete", "echec", "annulee"].indexOf(a.statut) >= 0) ids.push(a.id); }); });
    if (!ids.length) return toast(L("Aucune annonce prête dans la sélection.", "No ready listing in the selection."));
    if (!confirm(L("Publier ", "Publish ") + ids.length + L(" annonce(s) sur Vinted via Scalency ?\nElles sont étalées dans le temps sur chaque compte.", " listing(s) on Vinted via Scalency?\nThey are spread over time on each account."))) return;
    api("POST", "/api/publier", { ids: ids }).then(function (r) { toast(L(r.message, "Done ✔ Follow the status in the list."), 7000); coches = {}; majSel(); setTimeout(charger, 1500); }).catch(function (e) { toast(e.message, 6000); });
  };
  charger();
  ETAT.minuteur = setInterval(function () { rafraichirEtat().then(charger); }, 8000);
}

// ------------------------------------------------------------ page : un article (une annonce sur un compte)
function calculPrix(achat) {
  // Même règle que vinted_auto/vinted.py (detail_prix) : objectif x3 APRÈS la négociation de Scalency.
  var r = (ETAT.etat && ETAT.etat.prix_regle) || {};
  var n = function (k, d) { var v = parseFloat(String(r[k] == null ? d : r[k]).replace(",", ".")); return isNaN(v) ? d : v; };
  if (!achat) return "";
  var coef = n("prix_coef", 3), remise = Math.min(Math.max(n("prix_remise_max", 20), 0), 90), likes = Math.max(n("prix_offre_likes", 5), 0);
  var plancher = Math.max(n("prix_offre_likes_plancher", 10), 0);
  var obj = Math.round(achat * coef * 100) / 100;
  var parRemise = obj / (1 - remise / 100), parLikes = (likes && obj > plancher) ? obj + likes : 0;
  var besoin = Math.max(parRemise, parLikes, n("prix_min", 6));
  return L("Objectif après négociation : ", "Target after negotiation: ") + euros(achat) + " × " + String(coef).replace(".", ",") + " = " + euros(obj) +
    " · " + L("prix affiché au moins ", "listed price at least ") + euros(besoin) +
    (parLikes > parRemise ? " (" + L("objectif + ", "target + ") + euros(likes) + L(" de l'offre aux likes)", " likes offer)") : " (" + L("objectif ÷ ", "target ÷ ") + String(Math.round((1 - remise / 100) * 100) / 100).replace(".", ",") + L(", remise max ", ", max discount ") + remise + " %)") +
    " → " + L("arrondi au ,90 au-dessus", "rounded up to ,90");
}
function pageArticle(h) {
  ETAT.choixEnCours = false;
  $("#page").innerHTML = '<p><a href="#articles">← ' + L("Articles", "Items") + '</a></p><div id="a"><p class="vide">…</p></div>';
  var id = h.id;
  function charger() { return api("GET", "/api/annonces/" + id).then(rendre).catch(function (e) { if ($("#a")) $("#a").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; }); }
  function rendre(a) {
    if (!$("#a") || lireHash().id !== String(id)) return;
    ETAT.annonce = a;
    ETAT.choixEnCours = false;
    var f = a.fiche || {};
    var envoyee = ["envoi", "en_file", "publiee"].indexOf(a.statut) >= 0;
    var enCours = a.statut === "lecture" || a.statut === "generation";
    var tailles = (f.tailles || []).map(function (t) { return t.taille; });
    var autres = a.autres_annonces || [];
    var html = '<div class="entete"><div class="etire" style="min-width:0"><h1 style="font-size:22px">' + esc(a.titre) + "</h1>" +
      '<p class="sous-titre">' + badge(a.statut) + " " + badgeType(a.type) + " · " + L("Compte", "Account") + " <b>" + esc(a.compte) + "</b>" + (a.compte_statut && !a.compte_publiable ? " " + badgeCompte(a.compte_statut) : "") +
      (a.lien ? ' · <a href="' + esc(a.lien) + '" target="_blank" rel="noopener">' + L("Fiche produit ↗", "Product page ↗") + "</a>" : "") + (a.cout_eur ? " · " + L("coût IA ", "AI cost ") + eurosPrecis(a.cout_eur) : "") + "</p></div>" +
      (pleinAcces() ? '<button class="principal petit" id="ajouterComptes">' + L("Ajouter sur d'autres comptes", "Add to other accounts") + "</button> " : "") +
      '<button class="danger petit" id="supprProduit">' + L("Supprimer le produit", "Delete the product") + "</button></div>" +
      (autres.length ? '<div class="annonces-mini" style="margin:-6px 0 16px"><span class="aide">' + L("Même produit sur :", "Same product on:") + "</span>" + autres.map(function (x) { return '<a href="#article/' + x.id + '">' + esc(x.compte) + " " + badge(x.statut) + "</a>"; }).join("") + "</div>" : "") + '<div id="zoneComptes"></div>';
    if (a.modif) html += bandeauModif(a);
    if (a.statut === "bloquee") {
      var dispo = (ETAT.comptes || []).filter(function (c) { return c.publiable && c.id !== a.compte_id && !autres.some(function (x) { return x.compte === c.login; }); });
      html += '<div class="alerte rouge">' + esc(a.erreur) + (dispo.length ? '<div class="ligne" style="margin-top:8px"><select id="nvCompte" style="width:auto">' + dispo.map(function (c) { return '<option value="' + esc(c.id) + '">' + esc(c.login) + "</option>"; }).join("") + '</select><button class="principal petit" id="deplacer">' + L("Déplacer vers ce compte", "Move to this account") + "</button></div>" : "") + "</div>";
    } else if (a.statut === "variante") {
      html += '<div class="alerte orange">' + (a.erreur ? esc(a.erreur) : L("Variante et photos à choisir.", "Variant and photos to choose.")) +
        ' <button class="petit" id="toutSeul">' + L("Choisir tout seul d'après les avis", "Choose automatically from reviews") + "</button></div>";
    } else if (a.erreur && a.statut === "lecture") {
      html += '<div class="alerte bleu">' + esc(a.erreur) + "</div>";
    } else if (a.erreur) {
      html += '<div class="alerte rouge">' + esc(a.erreur) + (a.statut === "echec" ? ' <button class="petit" id="relancer">' + L("Relancer", "Retry") + "</button>" : "") + "</div>";
    }
    if (a.attente) html += '<div class="alerte orange">' + esc(texteAttente(a.attente)) + "</div>";
    if (a.job_info && ["en_file", "publiee", "annulee"].indexOf(a.statut) >= 0) html += '<div class="alerte bleu">Scalency : ' + esc(a.job_info) + (a.vinted_id ? " · Vinted n°" + esc(a.vinted_id) : "") + "</div>";
    if (enCours) html += '<div class="alerte bleu">' + esc(etape(a.statut)) + " " + L("Cette page se met à jour toute seule.", "This page updates by itself.") + (a.statut === "lecture" && !extensionPresente() ? ' <span class="erreur">' + L("L'extension n'est pas installée : ", "The extension is not installed: ") + '<a href="#extension">' + L("l'installer", "install it") + "</a>.</span>" : "") + "</div>";
    if (!f.titre) { $("#a").innerHTML = html; brancherHaut(a); return; }

    // --- colonne gauche : le produit (variante, type, prix d'achat) puis l'annonce Vinted
    var produit = '<div class="carte"><h2>' + L("Produit acheté", "Product bought") + "</h2>";
    if ((f.couleurs_dispo || []).length > 1 && !envoyee) {
      produit += "<h3>" + L("Couleur", "Colour") + '</h3><div class="cases">' + f.couleurs_dispo.map(function (c) {
        var actif = a.lien && a.lien.indexOf("-p-" + c.goods_id) >= 0;
        return '<label class="' + (actif ? "coche" : "") + '"><input type="radio" name="coul" data-couleur="' + esc(c.lien) + '"' + (actif ? " checked" : "") + "> " + esc(c.nom) + "</label>";
      }).join("") + '</div><p class="aide">' + L("Changer de couleur relit la page de cette couleur (ses photos et son prix).", "Changing colour reads that colour's page again (its photos and price).") + "</p>";
    }
    if ((f.variantes || []).length > 1) {
      produit += "<h3>" + L("Variante achetée", "Variant bought") + (a.statut === "variante" ? ' <span class="badge b-variante">' + L("à choisir", "to choose") + "</span>" : "") + "</h3>" +
        (a.statut === "variante" ? '<div class="alerte orange">' + L("Choisis la taille / le modèle que tu as acheté : les photos, le prix et le texte se feront sur cette variante.", "Choose the size / model you bought: photos, price and text will use this variant.") + "</div>" : "") +
        (envoyee || enCours ? "<p><b>" + esc(a.variante) + "</b></p>" : '<div id="varGrille"></div>');
    }
    if (!envoyee && !enCours) produit += '<div id="photosGrille"></div><div id="choixActions"></div>';
    produit += "<h3>" + L("Type d'annonce", "Listing type") + "</h3>" + (envoyee ? badgeType(a.type) : choixTypes(a.type, false)) +
      '<p class="aide">' + (a.type_manuel ? L("Choisi à la main.", "Chosen by hand.") : L("Détecté automatiquement (", "Detected automatically (") + esc(a.famille_libelle || "") + L(") : change-le si besoin.", "): change it if needed.")) + "</p>" +
      "<h3>" + L("Prix d'achat", "Purchase price") + '</h3><div class="ligne"><input id="achat" type="number" step="0.01" min="0" style="width:130px" value="' + esc(a.prix_achat || "") + '"' + (envoyee ? " disabled" : "") + ">" +
      (envoyee ? "" : '<button class="petit" id="achatOk">' + L("Recalculer le prix", "Recalculate the price") + "</button>") + "</div>" +
      '<p class="calc">' + esc(calculPrix(a.prix_achat)) + "</p>" + (a.prix_achat_manuel ? '<p class="aide">' + L("Prix d'achat corrigé à la main.", "Purchase price corrected by hand.") + "</p>" : "") + "</div>";

    var form = "";
    if (a.statut !== "variante") {
      form = '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Annonce Vinted", "Vinted listing") + tagVinted() + '</h2><button class="petit" id="copierTout">' + L("Copier titre + description", "Copy title + description") + "</button></div>" +
        "<label>" + L("Titre", "Title") + '</label><input id="titre" maxlength="100" value="' + esc(a.titre) + '"' + (envoyee ? " disabled" : "") + ">" +
        "<label>" + L("Description", "Description") + '</label><textarea id="description" rows="9"' + (envoyee ? " disabled" : "") + ">" + esc(a.description) + "</textarea>" +
        '<div class="grille2"><div><label>' + L("Prix de vente (€)", "Selling price (€)") + '</label><input id="prix" type="number" step="0.01" min="1" value="' + esc(a.prix) + '"' + (envoyee && a.statut !== "publiee" ? " disabled" : "") + ">" +
        (a.statut === "publiee" ? '<button class="principal petit" id="prixVinted" style="margin-top:6px">' + L("Changer le prix sur Vinted", "Change the price on Vinted") + "</button>" : "") + "</div>" +
        (!tailles.length && a.taille_requise === 0 ? '<div><input type="hidden" id="taille" value="' + esc(a.taille || "") + '"></div>' :
          "<div><label>" + L("Taille", "Size") + '</label><select id="taille"' + (envoyee ? " disabled" : "") + '><option value="">—</option>' + tailles.map(function (t) { return "<option" + (t === a.taille ? " selected" : "") + ">" + esc(t) + "</option>"; }).join("") + "</select>" +
          (a.taille && !a.size_id && a.taille_requise !== 0 ? '<p class="erreur">' + L("Taille introuvable dans cette catégorie Vinted : change la catégorie.", "Size not found in this Vinted category: change the category.") + "</p>" : "") + "</div>") + "</div>" +
        "<label>" + L("Catégorie Vinted", "Vinted category") + '</label><div class="alerte ' + (a.catalogue ? "vert" : "rouge") + '" style="margin:0 0 6px" id="catactuelle">' + (a.catalogue ? "✔ " + esc(a.catalogue) : L("Aucune catégorie : choisis-en une ci-dessous.", "No category: pick one below.")) + "</div>" +
        (envoyee ? "" : '<input id="catfiltre" placeholder="' + esc(L("Chercher une catégorie (ex : robe, porte-revues, collier)", "Search a category (e.g. robe, porte-revues, collier)")) + '"><select id="catsel" size="7" style="margin-top:6px"><option>…</option></select>') +
        ((a.attributs_libelles || []).length ? '<p class="aide">' + L("Autres champs Vinted : ", "Other Vinted fields: ") + "<b>" + esc(a.attributs_libelles.join(" · ")) + "</b></p>" : "") +
        "<label>" + L("Couleurs (2 max)", "Colours (2 max)") + '</label><div class="cases" id="couleurs">' + Object.keys(COULEURS).map(function (k) { var c = a.color_ids.indexOf(Number(k)) >= 0; return '<label class="' + (c ? "coche" : "") + '"><input type="checkbox" value="' + k + '"' + (c ? " checked" : "") + (envoyee ? " disabled" : "") + "> " + COULEURS[k] + "</label>"; }).join("") + "</div>" +
        '<div class="grille2"><div><label>' + L("État", "Condition") + '</label><select id="etat"' + (envoyee ? " disabled" : "") + ">" + Object.keys(ETATS).map(function (k) { return '<option value="' + k + '"' + (Number(k) === a.status_id ? " selected" : "") + ">" + ETATS[k] + "</option>"; }).join("") + "</select></div>" +
        "<div><label>" + L("Colis", "Parcel") + '</label><select id="colis"' + (envoyee ? " disabled" : "") + ">" + Object.keys(COLIS).map(function (k) { return '<option value="' + k + '"' + (Number(k) === a.package_size_id ? " selected" : "") + ">" + COLIS[k] + "</option>"; }).join("") + "</select></div></div>" +
        (envoyee ? "" : '<div class="ligne" style="margin-top:16px"><button class="principal" id="enreg">' + L("Enregistrer", "Save") + '</button><button id="regen">' + L("Réécrire avec l'IA", "Rewrite with AI") + "</button></div>") + "</div>";
    }
    var droite = "";
    if (a.statut !== "variante" && !enCours) {
      droite = blocPhotos(a) + '<div class="carte"><h2>' + L("Publication", "Publishing") + "</h2>" + actions(a) + '<p id="msg" class="aide">' + esc(a.essai || "") + "</p></div>";
    }
    html += '<div class="col-art"><div>' + produit + form + "</div><div>" + droite +
      (envoyee ? '<div class="carte"><h2>' + L("Photos du site", "Shop photos") + '</h2><div class="photos-shein" style="margin-top:10px">' +
      (a.photos_choisies.length ? a.photos_choisies : f.images || []).map(function (u) { return '<a href="' + esc(u) + '" target="_blank" rel="noopener"><img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer"></a>'; }).join("") + "</div></div>" : "") +
      "</div></div>";
    $("#a").innerHTML = html;
    brancherHaut(a);
    brancherChoix(a);
    $$("[data-couleur]").forEach(function (r) {
      r.onchange = function () {
        if (!confirm(L("Passer à cette couleur ? La page de cette couleur va être relue (photos et prix) et les annonces refaites.", "Switch to this colour? This colour's page will be read again (photos and price) and the listings redone."))) { charger(); return; }
        api("POST", "/api/produits/" + a.produit_id + "/couleur", { lien: r.dataset.couleur }).then(function (rep) { envoyerAExtension(rep.produits); toast(L("Lecture de la nouvelle couleur…", "Reading the new colour…")); charger(); }).catch(function (e) { toast(e.message, 6000); });
      };
    });
    $$("[data-type]").forEach(function (b) {
      b.onclick = function () {
        if (b.dataset.type === a.type) return;
        api("POST", "/api/produits/" + a.produit_id + "/type", { type: b.dataset.type }).then(function () { toast(L("Type changé ✔ Les consignes photo suivent.", "Type changed ✔ Photo instructions follow.")); charger(); }).catch(function (e) { toast(e.message, 6000); });
      };
    });
    if ($("#achatOk")) $("#achatOk").onclick = function () {
      api("POST", "/api/produits/" + a.produit_id + "/prix-achat", { prix: $("#achat").value }).then(function () { toast(L("Prix recalculé ✔", "Price recalculated ✔")); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
    if (a.statut === "variante") return;
    $("#copierTout").onclick = function () { copier($("#titre").value + "\n\n" + $("#description").value, L("Titre + description", "Title + description")); };
    if (!enCours) brancherPhotos(a, charger);
    $$("#couleurs input").forEach(function (c) { c.onchange = function () { c.parentNode.classList.toggle("coche", c.checked); if ($$("#couleurs input:checked").length > 2) { c.checked = false; c.parentNode.classList.remove("coche"); toast(L("2 couleurs maximum.", "2 colours maximum.")); } }; });
    if (!enCours) brancherActions(a, charger);
    if ($("#prixVinted")) $("#prixVinted").onclick = function () {
      var p = parseFloat(String($("#prix").value).replace(",", "."));
      if (!(p >= 1)) { toast(L("Indique un prix d'au moins 1 €.", "Enter a price of at least €1.")); return; }
      if (!confirm(L("Changer le prix sur Vinted : ", "Change the price on Vinted: ") + euros(a.prix) + " → " + euros(p) + " ?")) return;
      api("POST", "/api/annonces/" + id, { prix: p }).then(function () { toast(L("Nouveau prix envoyé ✔", "New price sent ✔"), 6000); charger(); }).catch(function (e) { toast(e.message, 8000); });
    };
    if (envoyee) return;
    var catChoisie = null;
    function remplirCats(filtre) {
      var mots = (filtre || "").toLowerCase().split(/\s+/).filter(Boolean);
      var liste = (ETAT.toutesCats || []).filter(function (c) { var t = c.chemin.toLowerCase(); return mots.every(function (m) { return t.indexOf(m) >= 0; }) || c.id === (catChoisie || a.catalog_id); });
      var groupes = {}, ordre = [];
      liste.forEach(function (c) { var parts = c.chemin.split(" > "), g = parts.slice(0, 2).join(" › "); if (!groupes[g]) { groupes[g] = []; ordre.push(g); } groupes[g].push(c); });
      $("#catsel").innerHTML = ordre.map(function (g) {
        return '<optgroup label="' + esc(g) + '">' + groupes[g].map(function (c) { var parts = c.chemin.split(" > "); return '<option value="' + c.id + '"' + (c.id === (catChoisie || a.catalog_id) ? " selected" : "") + ">" + esc(parts.slice(2).join(" › ") || parts[parts.length - 1]) + "</option>"; }).join("") + "</optgroup>";
      }).join("") || "<option disabled>" + L("Aucune catégorie ne correspond.", "No matching category.") + "</option>";
    }
    (ETAT.toutesCats ? Promise.resolve() : api("GET", "/api/categories?tout=1").then(function (r) { ETAT.toutesCats = r.categories; }))
      .then(function () { if ($("#catsel")) remplirCats(""); })
      .catch(function (e) { if ($("#catsel")) $("#catsel").innerHTML = "<option disabled>" + esc(e.message) + "</option>"; });
    $("#catfiltre").oninput = function () { remplirCats(this.value.trim()); };
    $("#catsel").onchange = function () {
      catChoisie = Number(this.value);
      var c = (ETAT.toutesCats || []).filter(function (x) { return x.id === catChoisie; })[0];
      $("#catactuelle").innerHTML = "" + esc(c ? c.chemin : "") + ' <span class="aide">(' + L("clique sur « Enregistrer »", "click “Save”") + ")</span>";
    };
    var titre0 = a.titre, desc0 = a.description, taille0 = a.taille;
    $("#enreg").onclick = function () {
      var corps = { prix: $("#prix").value, status_id: $("#etat").value, package_size_id: $("#colis").value, color_ids: $$("#couleurs input:checked").map(function (c) { return Number(c.value); }) };
      if (catChoisie) corps.catalog_id = catChoisie;
      if ($("#taille").value !== taille0) corps.taille = $("#taille").value;
      // Un texte tapé à la main est toujours gardé, même si la taille change en même temps
      if ($("#titre").value !== titre0) corps.titre = $("#titre").value;
      if ($("#description").value !== desc0) corps.description = $("#description").value;
      api("POST", "/api/annonces/" + id, corps).then(function () { toast(L("Enregistré ✔", "Saved ✔")); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
    $("#regen").onclick = function () {
      if (!confirm(L("Réécrire le titre et la description avec l'IA ? (tes modifications seront remplacées)", "Rewrite the title and description with AI? (your changes will be replaced)"))) return;
      api("POST", "/api/annonces/" + id + "/regenerer").then(function () { toast(L("Réécriture en cours…", "Rewriting…")); charger(); }).catch(function (e) { toast(e.message); });
    };
  }
  // Variante et photos du site : choisies ensemble, puis enregistrées d'un clic (rien ne se refait avant)
  function brancherChoix(a) {
    ETAT.texteModifie = false;
    if (!$("#photosGrille")) return;
    var vs = (a.fiche.variantes || []).length > 1 ? a.fiche.variantes : [], attend = a.statut === "variante";
    var variante = a.variante, photos = (a.photos_choisies || []).slice(), initial = JSON.stringify([variante, photos.slice().sort()]);
    ETAT.choixEnCours = false;
    function envoyer(refaire, bouton) {
      bouton.disabled = true;
      api("POST", "/api/annonces/" + id + "/choix", { variante: variante, photos: photos, refaire: refaire }).then(function () {
        toast(attend ? L("C'est parti : le texte puis les photos se font sur ce choix.", "Off we go: text then photos use this choice.") : L("Choix enregistré ✔", "Choice saved ✔")); charger();
      }).catch(function (e) { toast(e.message, 7000); bouton.disabled = false; });
    }
    function dessiner() {
      if ($("#varGrille")) $("#varGrille").innerHTML = grilleVariantes(vs, variante);
      $("#photosGrille").innerHTML = blocVerdict(a.verdict) + grillePhotos(a.photos_site, photos, variante) + blocAvis(a.produit_id, a, vs, photos, variante);
      var change = JSON.stringify([variante, photos.slice().sort()]) !== initial, autre = variante !== a.variante, b = "";
      ETAT.choixEnCours = change;
      if (attend) b = '<button class="principal" id="choixOk">' + L("Valider : rédiger l'annonce et créer les photos", "Confirm: write the listing and make the photos") + "</button>";
      else if (autre) b = '<div class="alerte orange">' + L("Autre variante : le texte, le prix et les photos de cet article vont se refaire.", "Different variant: this item's text, price and photos will be redone.") + '</div><button class="principal" id="choixOk">' + L("Passer à cette variante", "Switch to this variant") + "</button>";
      else if (change) b = '<button class="principal" id="choixRefaire">' + L("Refaire les photos avec ce choix", "Redo the photos with this choice") + '</button> <button id="choixOk">' + L("Enregistrer seulement", "Save only") + "</button>";
      $("#choixActions").innerHTML = b ? '<div class="ligne" style="margin:10px 0 4px">' + b + "</div>" : "";
      $$("#varGrille [data-variante]").forEach(function (x) { x.onclick = function () { variante = x.dataset.variante; photos = photosPour(a.photos_site, photos, variante, a.avis); dessiner(); }; });
      brancherGrillePhotos($("#photosGrille"), a.photos_site, photos, variante, function (choix) { photos = choix; dessiner(); });
      brancherAvis($("#photosGrille"), a.produit_id, a, variante, dessiner);
      if ($("#choixOk")) $("#choixOk").onclick = function () {
        if (vs.length && !variante) return toast(L("Choisis d'abord la variante.", "First choose the variant."));
        envoyer(false, this);
      };
      if ($("#choixRefaire")) $("#choixRefaire").onclick = function () { envoyer(true, this); };
    }
    dessiner();
  }
  function brancherHaut(a) {
    $("#supprProduit").onclick = function () {
      if (!confirm(L("Supprimer ce produit et ses annonces sur tous les comptes de la liste ?\nLes annonces en file Scalency en sont retirées. Rien n'est supprimé sur Vinted.", "Delete this product and its listings on every account from the list?\nListings in the Scalency queue are removed from it. Nothing is deleted on Vinted."))) return;
      api("POST", "/api/produits/" + a.produit_id + "/supprimer").then(function (r) { toast(r.message); location.hash = "#articles"; }).catch(function (e) { toast(e.message, 6000); });
    };
    if ($("#ajouterComptes")) $("#ajouterComptes").onclick = function () {
      if (resteAEnregistrer()) return toast(L("Enregistre d'abord tes changements (texte ou photos choisies).", "Save your changes first (text or chosen photos)."), 6000);
      panneauComptes($("#zoneComptes"), "annonces", a.id);
    };
    if ($("#toutSeul")) $("#toutSeul").onclick = function () {
      var b = this; b.disabled = true;
      api("POST", "/api/produits/" + a.produit_id + "/choix-auto").then(function () {
        toast(L("C'est parti : je lis les avis, puis je choisis.", "Off we go: reading the reviews, then choosing."), 6000);
        window.postMessage({ source: "vinted-auto-site", type: "avis" }, location.origin); charger();
      }).catch(function (e) { toast(e.message, 7000); b.disabled = false; });
    };
    if ($("#relancer")) $("#relancer").onclick = function () {
      var b = this; b.disabled = true;
      api("POST", "/api/annonces/" + a.id + "/relancer").then(function (r) {
        toast(L(r.message, "Retried ✔ This page updates by itself."), 6000);
        if (r.faits.lecture) relancerLectures();
        setTimeout(charger, r.faits.publication ? 1500 : 0);
      }).catch(function (e) { toast(e.message, 9000); b.disabled = false; });
    };
    if ($("#deplacer")) $("#deplacer").onclick = function () {
      api("POST", "/api/annonces/" + a.id + "/compte", { compte: $("#nvCompte").value }).then(function () { toast(L("Annonce déplacée ✔ Ses photos sont à refaire pour ce compte.", "Listing moved ✔ Its photos must be redone for this account.")); charger(); }).catch(function (e) { toast(e.message, 6000); });
    };
  }
  (ETAT.comptes && ETAT.comptes.length ? Promise.resolve() : chargerComptes().catch(function () { /* rien */ })).then(charger);
  ETAT.minuteur = setInterval(function () {
    var actif = document.activeElement && ["INPUT", "TEXTAREA", "SELECT"].indexOf(document.activeElement.tagName) >= 0;
    var st = ETAT.annonce && ETAT.annonce.statut;
    if (!actif && !ETAT.choixEnCours && !$("#zoneComptes .ajout-comptes") && ["lecture", "generation", "programmee", "envoi", "en_file"].indexOf(st) >= 0) charger();
  }, 5000);
}

function jourDepart(ts) { return new Date(ts * 1000).toLocaleDateString(loc(), { weekday: "long", day: "numeric", month: "long" }); }
function texteAttente(x) {
  return L("Compte en chauffage : " + x.par_jour + " annonce(s) par jour. Celle-ci est n°" + x.rang + " dans l'attente", "Account warming up: " + x.par_jour + " listing(s) per day. This one is no. " + x.rang + " in line") +
    (x.jour ? L(", départ prévu ", ", expected to go ") + (x.jour * 1000 <= Date.now() ? L("aujourd'hui", "today") : L("le ", "on ") + jourDepart(x.jour)) : "") + ".";
}

function actions(a) {
  var b = "";
  if (a.modif && ["a_photographier", "prete", "echec", "annulee"].indexOf(a.statut) >= 0) {
    return '<div class="alerte orange">' + L("Vinted Auto met en ligne la nouvelle annonce, puis supprime l'ancienne une fois la nouvelle visible. Les vues et les favoris de l'ancienne sont perdus.", "Vinted Auto posts the new listing, then deletes the old one once the new one is visible. The old listing's views and favourites are lost.") + "</div>" +
      ((a.modif.ancienne || {}).etat === "masquee" ? '<div class="alerte orange">' + L("Cette annonce était masquée à l'ouverture de la modification. Si le compte est en mode vacances, enlève-le avant de remplacer : sinon Vinted peut refuser la nouvelle annonce ou la masquer. Ton travail est gardé ici, tu peux revenir plus tard.", "This listing was hidden when you opened the edit. If the account is in holiday mode, turn it off before replacing: otherwise Vinted may refuse or hide the new listing. Your work is kept here, you can come back later.") + "</div>" : "") +
      '<div class="ligne">' + (a.statut === "a_photographier" ? '<p class="aide">' + L("Il faut d'abord les photos.", "The photos are needed first.") + "</p>" : '<button class="principal gros" id="remplacer">' + L("Remplacer sur Vinted", "Replace on Vinted") + '</button> <button id="essai">' + L("Essai à blanc", "Dry run") + "</button> ") +
      (a.statut === "echec" && /Doublon/.test(a.erreur) ? '<button id="forcer">' + L("Publier quand même (ce n'est pas un doublon)", "Publish anyway (it's not a duplicate)") + "</button> " : "") +
      (a.statut === "echec" && /^À vérifier sur Vinted/.test(a.erreur) ? '<button id="forcer">' + L("La nouvelle n'est pas sur Vinted : la renvoyer", "The new one is not on Vinted: send it again") + "</button> " : "") +
      '<button class="danger fantome" id="supprimer">' + L("Abandonner la modification", "Drop this change") + "</button></div>";
  }
  if (a.attend_verif || a.verif === "signalee") {
    b += '<div class="alerte orange" style="flex-basis:100%">' + (a.verif === "signalee" ? "" + L("Signalée par ton employée : ", "Flagged by your employee: ") + esc(a.verif_note) : "" + L("Pas encore vérifiée : elle ne partira pas sur Vinted avant le « C'est bon ».", "Not checked yet: it won't go to Vinted before “Looks good”.")) +
      ' <button class="petit" id="verifOk">' + L("C'est bon", "Looks good") + "</button></div>";
  }
  if (["prete", "echec", "annulee"].indexOf(a.statut) >= 0) {
    b += '<button class="principal gros" id="publier">' + L("Publier sur Vinted", "Publish on Vinted") + '</button> <button id="essai">' + L("Essai à blanc", "Dry run") + "</button> ";
  }
  if (a.statut === "a_photographier") b += '<p class="aide">' + L("Il faut d'abord les photos.", "The photos are needed first.") + (ETAT.etat && ETAT.etat.publier_auto ? " " + L("Publication automatique activée : l'annonce partira toute seule.", "Automatic publishing is on: the listing will go by itself.") : "") + "</p>";
  if (a.statut === "programmee") b += '<button class="danger" id="annuler" data-attente="1">' + L("Retirer de l'attente", "Take off hold") + "</button> ";
  if (a.statut === "en_file") b += '<button class="danger" id="annuler">' + L("Retirer de la file d'attente", "Remove from the queue") + "</button> ";
  if (a.statut === "publiee" && a.vinted_id) b += '<button class="principal" id="modifier">' + L("Modifier cette annonce", "Edit this listing") + "</button> ";
  if (a.statut === "publiee") b += '<button class="danger" id="retirerVinted">' + L("Supprimer l'annonce de Vinted", "Delete the listing from Vinted") + "</button> ";
  if (["envoi", "en_file"].indexOf(a.statut) < 0) b += '<button class="danger fantome" id="supprimer">' + L("Retirer ce compte", "Remove this account") + "</button>";
  if (a.statut === "echec" && /^À vérifier sur Vinted/.test(a.erreur)) b += '<div class="sep"></div><button id="forcer">' + L("Elle n'est pas sur Vinted : la renvoyer", "It's not on Vinted: send it again") + "</button>";
  if (a.statut === "echec" && /Doublon/.test(a.erreur)) b += '<div class="sep"></div><button id="forcer">' + L("Publier quand même (ce n'est pas un doublon)", "Publish anyway (it's not a duplicate)") + "</button>";
  return '<div class="ligne">' + b + "</div>";
}

function brancherActions(a, recharger) {
  var id = a.id;
  if ($("#verifOk")) $("#verifOk").onclick = function () {
    api("POST", "/api/verif/" + id, { decision: "ok" }).then(function (r) { toast(r.message, 5000); rafraichirEtat(); recharger(); }).catch(function (e) { toast(e.message, 6000); });
  };
  if ($("#remplacer")) $("#remplacer").onclick = function () {
    if (resteAEnregistrer()) return toast(L("Enregistre d'abord tes changements (texte ou photos choisies).", "Save your changes first (text or chosen photos)."), 6000);
    if (!confirm(L("Remplacer l'annonce sur Vinted ?\n\nLa nouvelle est publiée sur ", "Replace the listing on Vinted?\n\nThe new one is posted on ") + a.compte + L(", puis l'ancienne est supprimée. Ses vues et ses favoris sont perdus.", ", then the old one is deleted. Its views and favourites are lost."))) return;
    var b = this; b.disabled = true;
    api("POST", "/api/annonces/" + id + "/remplacer").then(function (r) { toast(L(r.message, "Done ✔ Follow its status here."), 7000); setTimeout(recharger, 1500); }).catch(function (e) { toast(e.message, 9000); b.disabled = false; });
  };
  if ($("#modifier")) $("#modifier").onclick = function () { ouvrirModification(a.vinted_id, this); };
  if ($("#essai")) $("#essai").onclick = function () {
    $("#msg").textContent = L("Essai en cours…", "Dry run in progress…");
    api("POST", "/api/annonces/" + id + "/essai").then(function (r) { $("#msg").textContent = r.message; }).catch(function (e) { $("#msg").innerHTML = '<span class="erreur">' + esc(e.message) + "</span>"; });
  };
  if ($("#publier")) $("#publier").onclick = function () {
    if (!confirm(L("Publier cette annonce sur Vinted via Scalency ?", "Publish this listing on Vinted via Scalency?"))) return;
    api("POST", "/api/publier", { ids: [id] }).then(function (r) { toast(L(r.message, "Done ✔ Follow its status here."), 6000); setTimeout(recharger, 1500); }).catch(function (e) { toast(e.message, 6000); });
  };
  if ($("#forcer")) $("#forcer").onclick = function () {
    if (!confirm(L("Vraiment publier ? Vinted sanctionne les doublons.", "Really publish? Vinted penalises duplicates."))) return;
    api("POST", "/api/publier", { ids: [id], ignorer_doublon: true }).then(function () { setTimeout(recharger, 1500); }).catch(function (e) { toast(e.message); });
  };
  if ($("#annuler")) $("#annuler").onclick = function () {
    if (!this.dataset.attente && !confirm(L("Retirer cette annonce de la file de Scalency ? Elle ne sera pas publiée.", "Remove this listing from the Scalency queue? It won't be published."))) return;
    api("POST", "/api/annonces/" + id + "/annuler").then(function () { toast(L("Retirée de la file ✔", "Removed from the queue ✔"), 6000); recharger(); }).catch(function (e) { toast(e.message, 8000); });
  };
  if ($("#retirerVinted")) $("#retirerVinted").onclick = function () {
    if (!confirm(L("Supprimer cette annonce de Vinted ? (définitif)", "Delete this listing from Vinted? (permanent)"))) return;
    api("POST", "/api/annonces/" + id + "/retirer-vinted").then(function (r) { toast(r.message || "✔", 7000); recharger(); }).catch(function (e) { toast(e.message, 8000); });
  };
  if ($("#supprimer")) $("#supprimer").onclick = function () {
    if (a.modif && a.modif.etat !== "faite" ? !confirm(L("Abandonner cette modification ? L'annonce sur Vinted ne change pas.", "Drop this change? The listing on Vinted stays as it is.")) : !confirm(L("Retirer l'annonce de ce compte de la liste ? (rien n'est supprimé sur Vinted)", "Remove this account's listing from the list? (nothing is deleted on Vinted)"))) return;
    api("POST", "/api/annonces/" + id + "/supprimer").then(function () { location.hash = "#articles"; }).catch(function (e) { toast(e.message); });
  };
}

// ------------------------------------------------------------ bloc photos (page article et page Photos)
function dejaTelecharge(produitId) { try { return !!localStorage.getItem("va_tel_" + produitId); } catch (e) { return false; } }
function noterTelecharge(produitId) { try { localStorage.setItem("va_tel_" + produitId, "1"); } catch (e) { /* rien */ } }
function nomVue(v) {
  var m = { "Photo de FACE": ["Photo de face", "Front photo"], "Photo de DOS": ["Photo de dos", "Back photo"], "Photo portée": ["Photo portée", "Worn photo"],
    "Photo en gros plan": ["Photo en gros plan", "Close-up photo"], "Photo en situation": ["Photo en situation", "Lifestyle photo"], "2e photo (détail)": ["2e photo (détail)", "2nd photo (detail)"],
    "Photo 1 : portée, de face": ["Photo 1 : portée, de face", "Photo 1: worn, from the front"], "Photo 3 : de dos": ["Photo 3 : de dos", "Photo 3: from the back"],
    "Photo 1 : porté, de face": ["Photo 1 : porté, de face", "Photo 1: worn, from the front"], "Photo 3 : autre angle": ["Photo 3 : autre angle", "Photo 3: another angle"],
    "Photo 1 : posé chez soi, de face": ["Photo 1 : posé chez soi, de face", "Photo 1: placed at home, from the front"] }[v];
  return m ? L(m[0], m[1]) : v;
}
function blocPhotos(a, opts) {
  opts = opts || {};
  var envoyee = ["envoi", "en_file", "publiee"].indexOf(a.statut) >= 0;
  var local = ETAT.etat && ETAT.etat.local;
  var vues = a.vues || { face: "Photo de FACE", dos: "Photo de DOS" };
  var modeApi = ETAT.etat && ETAT.etat.photos_mode_api;
  var cle = ETAT.etat && ETAT.etat.cles && (ETAT.etat.cles.GEMINI_API_KEY || ETAT.etat.cles.OPENAI_API_KEY);
  var fond = a.scene || a.fond;
  var estObjet = a.style_photo === "objet" || a.style_photo === "autre";
  var nomFond = { scene: L("mannequin du compte", "account model"), objet: L("fond (logement) du compte", "account's background (home)"), bijou: L("mannequin « bijoux » du compte", "account's “jewellery” model") };
  var vignettes = "", n = 1;
  if (fond) { vignettes += '<figure class="fond"><img src="' + img(fond) + '">' + n + " · " + L("fond du compte", "account background") + "</figure>"; n++; }
  if (a.modele && !a.scene) { vignettes += '<figure class="fond"><img src="' + img(a.modele) + '">' + n + " · " + L("modèle", "model") + "</figure>"; n++; }
  (a.images_article || []).forEach(function (u, i) {
    vignettes += '<figure class="retirable"><a href="' + esc(u) + '" target="_blank" rel="noopener"><img src="' + esc(u) + '" referrerpolicy="no-referrer"></a>' +
      (envoyee ? "" : '<button class="croix" data-retirer="' + esc(u) + '" title="' + esc(L("Retirer cette image", "Remove this image")) + '">✕</button>') + (n + i) + " · " + L("produit", "product") + (i === 0 && a.nb_variantes > 1 ? " (" + esc(a.variante) + ")" : "") + "</figure>";
  });
  var deja = dejaTelecharge(a.produit_id) && fond;
  var zip = "/api/annonces/" + a.id + "/images.zip";
  var total = n - 1 + (a.images_article || []).length;
  var boutons = local
    ? '<button class="' + (deja ? "" : "principal ") + 'img-ouvrir" data-quoi="tout">' + L("Ouvrir les images", "Open the images") + " (" + total + ")</button>" +
      (fond ? '<button class="' + (deja ? "principal " : "") + 'img-ouvrir" data-quoi="scene">' + L("Fond du compte seulement", "Account background only") + "</button>" : "") +
      ' <a class="aide img-zip" href="' + zip + '?quoi=tout" download>' + L("ou en ZIP", "or as ZIP") + "</a>"
    : '<a class="bouton ' + (deja ? "" : "principal ") + 'img-zip" href="' + zip + '?quoi=tout" download>' + L("Télécharger les images (ZIP)", "Download the images (ZIP)") + "</a>" +
      (fond ? '<a class="bouton ' + (deja ? "principal " : "") + 'img-zip" data-quoi="scene" href="' + zip + '?quoi=scene" download>' + L("Fond du compte seulement", "Account background only") + "</a>" : "");
  function depot(vue, titre) {
    var p = a["photo_" + vue];
    return '<div class="depot ' + (p ? "rempli" : "") + '" data-vue="' + vue + '">' + (p ? '<img src="' + img(p) + '">' : "<b>" + esc(nomVue(titre)) + "</b><span>" + L("Glisse la photo ici<br>ou clique, ou Ctrl+V", "Drop the photo here<br>or click, or Ctrl+V") + "</span>") + "</div>";
  }
  function etapeP(num, vue, titre) {
    return '<div><div class="ligne"><h3 class="etire" style="margin:8px 0">' + num + " " + esc(nomVue(titre)) + '</h3><button class="cp principal petit" data-v="' + vue + '">' + L("Copier le prompt", "Copy the prompt") + "</button></div>" +
      '<details><summary class="aide">' + L("Voir le prompt", "Show the prompt") + "</summary>" + (LANGUE === "en" ? '<p class="aide">' + L("", "The prompt is in French: Gemini understands it perfectly.") + "</p>" : "") + '<div class="prompt">' + esc(a["prompt_" + vue]) + "</div></details>" +
      (envoyee ? (a["photo_" + vue] ? '<img style="width:100%;border-radius:10px;margin-top:6px" src="' + img(a["photo_" + vue]) + '">' : "") : depot(vue, titre)) + "</div>";
  }
  var auto = "";
  if (a.photos_auto_en_cours) auto = '<div class="alerte bleu" id="auto-encours-' + a.id + '">' + L("Les photos se créent toutes seules (1 à 3 minutes)… La page se met à jour toute seule.", "The photos are being made (1 to 3 minutes)… The page updates by itself.") + "</div>";
  else if (!envoyee && !opts.manuel && !(a.photo_face && a.photo_dos) && (modeApi || cle)) {
    auto = '<div class="ligne" style="margin-bottom:10px"><button class="' + (modeApi ? "principal" : "") + '" data-auto="1">' + L("Créer les photos par l'API", "Make the photos with the API") + "</button>" +
      (modeApi ? "" : '<span class="aide">' + L("ou fais-les à la main ci-dessous (mode manuel)", "or make them by hand below (manual mode)") + "</span>") + "</div>";
  }
  if (!a.photos_auto_en_cours && (a.erreur || "").indexOf("Photos auto") === 0) auto += '<div class="alerte rouge">' + esc(a.erreur) + "</div>";
  var manque = a.fond_manquant ? '<div class="alerte orange">' + L("Ce compte n'a pas encore de ", "This account has no ") + esc(nomFond[a.fond_manquant] || "") + L(" : le prompt utilise un fond par défaut, et les annonces du compte seront moins homogènes.", " yet: the prompt uses a default background, and the account's listings will be less consistent.") +
    (pleinAcces() ? ' <a href="#comptes">' + L("→ l'ajouter ou le générer", "→ add or generate it") + "</a>" : "") + "</div>" : "";
  var info = estObjet ? '<p class="aide">' + (a.fond_compte ? L("Photographié dans le décor du compte.", "Photographed in the account's setting.") : L("Photographié dans sa propre mise en situation (sans le décor du compte).", "Photographed in its own setting (without the account's background).")) +
    (envoyee ? "" : ' <button class="petit" data-fond-compte="' + (a.fond_compte ? "0" : "1") + '">' + (a.fond_compte ? L("Mise en situation propre", "Own setting") : L("Mettre dans le décor du compte", "Use the account's setting")) + "</button>") + "</p>" : "";
  if (a.style_photo === "autre" && a.porteur) info += '<p class="aide">' + L("Porté par ", "Worn by ") + esc(a.porteur) + "</p>";
  if (estObjet && a.usage) info += '<p class="aide">' + L("Compris par l'IA : ", "Understood by the AI: ") + esc(a.usage) + (a.style_photo === "objet" && a.utilisateur ? " " + L("Montré avec ", "Shown with ") + esc(a.utilisateur) : "") + "</p>";
  var manuel = '<h3>① ' + L("Images à mettre dans Gemini", "Images to add in Gemini") + '</h3><div class="images-compte">' + vignettes + "</div>" +
    (envoyee ? "" : '<div class="ligne" style="margin-top:8px">' + boutons + "</div>" +
      (deja ? '<p class="aide ok">' + L("Photos du produit déjà téléchargées (pour un autre compte) : prends seulement le fond de ce compte.", "Product photos already downloaded (for another account): just get this account's background.") + "</p>" : "") +
      '<p class="aide">' + L("Dans Gemini : ＋ › choisis les fichiers (Ctrl+A) › Ouvrir. Outil « Créer des images », modèle « Pro ». L'ordre n'a pas d'importance.", "In Gemini: ＋ › choose the files (Ctrl+A) › Open. “Create images” tool, “Pro” model. The order doesn't matter.") + "</p>") +
    '<div class="grille2" style="margin-top:6px">' + etapeP("②", "face", vues.face) + etapeP("③", "dos", vues.dos) + "</div>" +
    (a.photo_zoom ? '<div style="margin-top:8px"><h3 style="margin:8px 0">' + L("Photo 2 : zoom de la photo 1 (fait tout seul, sans API)", "Photo 2: zoom of photo 1 (made automatically, no API)") + '</h3><img style="width:50%;border-radius:10px" src="' + img(a.photo_zoom) + '"></div>'
      : '<p class="aide">' + L("La photo 2 (zoom de la photo 1) se fait toute seule, sans API, dès que la photo 1 est là.", "Photo 2 (zoom of photo 1) is made automatically, no API, as soon as photo 1 is there.") + "</p>") +
    (a.photos_gardees ? '<p class="aide"><b>' + L("Ordre ou nombre de photos choisi dans « Vérification » : l'annonce part avec ", "Photo order or number chosen in “Checking”: the listing goes with ") + a.photos_gardees + L(" photo(s).", " photo(s).") + "</b></p>" : "") +
    (envoyee ? "" : '<p class="aide">' + L("Astuce : dans Gemini, clic droit sur la photo › Copier l'image, puis survole la zone et fais Ctrl+V.", "Tip: in Gemini, right-click the photo › Copy image, then hover the drop zone and press Ctrl+V.") + "</p>" +
      ((a.photo_face || a.photo_dos) ? '<div class="ligne"><button class="petit" data-act="refaire">' + L("Refaire les photos", "Redo the photos") + "</button></div>" : ""));
  return '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Photos", "Photos") + "</h2></div>" +
    '<div style="margin-top:10px">' + auto + manque + info + "</div>" +
    (modeApi && !opts.manuel && !(a.photo_face || a.photo_dos) && !envoyee ? "<details><summary class=\"aide\">" + L("Faire les photos à la main quand même", "Make the photos by hand anyway") + "</summary>" + manuel + "</details>" : manuel) + "</div>";
}

function brancherPhotos(a, recharger, racine) {
  var r = racine || document;
  $$(".cp", r).forEach(function (b) { b.onclick = function (e) { e.stopPropagation(); copier(b.dataset.v === "face" ? a.prompt_face : a.prompt_dos, L("Prompt", "Prompt")); }; });
  $$(".img-ouvrir", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true; toast(L("Préparation des images…", "Preparing the images…"));
      api("POST", "/api/annonces/" + a.id + "/images/ouvrir", { quoi: b.dataset.quoi }).then(function () {
        if (b.dataset.quoi === "tout") noterTelecharge(a.produit_id);
        toast(L("Dossier ouvert : sélectionne toutes les images et glisse-les dans Gemini.", "Folder opened: select all the images and drag them into Gemini."), 6000); b.disabled = false;
      }).catch(function (e) { toast(e.message, 8000); b.disabled = false; });
    };
  });
  $$("[data-retirer]", r).forEach(function (b) {
    b.onclick = function (e) {
      e.preventDefault(); e.stopPropagation(); b.disabled = true;
      api("POST", "/api/produits/" + a.produit_id + "/retirer-image", { url: b.dataset.retirer }).then(function () { toast(L("Image retirée ✔", "Image removed ✔")); recharger(); }).catch(function (er) { toast(er.message, 6000); b.disabled = false; });
    };
  });
  $$("[data-fond-compte]", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/produits/" + a.produit_id + "/fond-compte", { actif: b.dataset.fondCompte === "1" }).then(function () { toast(L("Prompts mis à jour ✔", "Prompts updated ✔")); recharger(); }).catch(function (er) { toast(er.message, 6000); b.disabled = false; });
    };
  });
  $$(".img-zip", r).forEach(function (l) { l.addEventListener("click", function () { if (l.dataset.quoi !== "scene") noterTelecharge(a.produit_id); }); });
  $$(".depot", r).forEach(function (z) {
    zoneDepot(z, function (fichier) {
      if (!formatOk(fichier)) return;
      z.innerHTML = L("Envoi…", "Uploading…");
      api("POST", "/api/annonces/" + a.id + "/photo/" + z.dataset.vue, undefined, fichier).then(function () { toast(L("Photo enregistrée ✔", "Photo saved ✔")); recharger(); }).catch(function (e) { toast(e.message, 6000); recharger(); });
    });
  });
  $$("[data-auto]", r).forEach(function (b) {
    b.onclick = function () {
      b.disabled = true;
      api("POST", "/api/annonces/" + a.id + "/photos-auto").then(function () { toast(L("C'est parti : les photos sont en cours de création.", "Off we go: the photos are being made.")); recharger(); })
        .catch(function (e) { toast(e.message, 8000); b.disabled = false; });
    };
  });
  var enCours = document.getElementById("auto-encours-" + a.id);
  if (enCours) setTimeout(function () { if (document.body.contains(enCours)) recharger(); }, 15000);
  $$("[data-act]", r).forEach(function (b) {
    b.onclick = function () {
      api("POST", "/api/annonces/" + a.id + "/refaire").then(function () { toast(L("Photos effacées : tu peux les refaire.", "Photos cleared: you can redo them.")); recharger(); }).catch(function (e) { toast(e.message, 6000); });
    };
  });
}

// ------------------------------------------------------------ page : photos à faire (aussi pour l'employée)
function pagePhotos() {
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Photos à faire", "Photos to do") + '</h1><p class="sous-titre">' +
    L("Pour chaque annonce : ① prends les images, ② copie le 1er prompt dans Gemini avec les images, ③ dépose la photo obtenue, puis pareil pour la 2e. L'annonce passe toute seule en « Prête ».", "For each listing: ① get the images, ② paste the 1st prompt in Gemini with the images, ③ drop the resulting photo, then the same for the 2nd. The listing becomes “Ready” by itself.") +
    '</p></div></div><div id="pl"><p class="vide">…</p></div>';
  function bloc(a) {
    var fini = a.statut !== "a_photographier";
    return '<div class="bloc" id="b' + a.id + '"><div class="ligne" style="margin-bottom:8px"><h2 class="etire" style="margin:0">' + (fini ? "" : "") + esc(a.titre) + ' <span class="aide">· ' + esc(a.compte) + "</span></h2>" + badgeType(a.type) + "</div>" +
      (fini ? '<p class="aide ok">' + L("Terminé. Merci !", "Done. Thank you!") + "</p>" : blocPhotos(a)) + "</div>";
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
      if (!r.annonces.length) { pl.innerHTML = '<p class="vide">' + L("Aucune photo à faire pour le moment.", "No photos to do right now.") + "</p>"; return; }
      var ids = r.annonces.slice(0, 15).map(function (a) { return a.id; });
      Promise.all(ids.map(function (i) { return api("GET", "/api/annonces/" + i); })).then(function (liste) {
        var pl2 = $("#pl"); if (!pl2) return;
        pl2.innerHTML = liste.map(bloc).join("") +
          (r.annonces.length > 15 ? '<p class="aide">' + L("… et ", "… and ") + (r.annonces.length - 15) + L(" autres après celles-ci.", " more after these.") + ' <button id="suite">' + L("Afficher la suite", "Show more") + "</button></p>" : "");
        liste.forEach(brancher);
        if ($("#suite")) $("#suite").onclick = charger;
      });
    }).catch(function (e) { var pl = $("#pl"); if (pl) pl.innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  charger();
}

// ------------------------------------------------------------ page : comptes (état réel + identité)
var FONDS = [
  { q: "objet", e: "🏠", fr: "① Fond : le logement, sans personne", en: "① Background: the home, nobody in it",
    aideFr: "À faire en premier. L'environnement du compte (salon, chambre…), un intérieur normal avec ses meubles. Les objets sont posés sur ses meubles.", aideEn: "Do this first. The account's environment (living room, bedroom…), a normal interior with its furniture. Items are placed on its furniture." },
  { q: "scene", e: "👗", fr: "② Mannequin dans le fond", en: "② Model in the background",
    aideFr: "La personne du compte, créée DANS le fond. Elle porte les vêtements, les sacs et les bijoux (bijoux : seulement son poignet, son cou ou son oreille).", aideEn: "The account's person, made INSIDE the background. She wears the clothes, bags and jewellery (jewellery: only her wrist, neck or ear)." }
];
function pageComptes() {
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Comptes Vinted", "Vinted accounts") + '</h1><p class="sous-titre">' +
    L("L'état réel de chaque compte (lu dans Scalency toutes les 10 minutes) et son identité : un fond par type d'annonce, pour que toutes ses photos se ressemblent.", "Each account's real status (read from Scalency every 10 minutes) and its identity: one background per listing type, so all its photos look alike.") +
    '</p></div><button id="sync">' + L("Mettre à jour depuis Scalency", "Refresh from Scalency") + '</button></div><div id="lc"><p class="vide">…</p></div>';
  $("#sync").onclick = function () {
    this.disabled = true;
    api("POST", "/api/comptes/synchroniser").then(function (r) { toast(r.nombre + L(" comptes lus dans Scalency ✔", " accounts read from Scalency ✔")); pageComptes(); }).catch(function (e) { toast(e.message, 6000); $("#sync").disabled = false; });
  };
  chargerComptes().then(function (cs) {
    if (!cs.length) { $("#lc").innerHTML = '<p class="vide">' + L("Aucun compte. Remplis ta clé Scalency dans ", "No account. Fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p>"; return; }
    // (les comptes bannis ne sont plus envoyés par le serveur : seuls ceux qui peuvent vendre s'affichent)
    $("#lc").innerHTML = '<div id="chauffage"></div>' + cs.map(carteCompte).join("");
    carteChauffage(cs);
    cs.forEach(brancherCompte);
  });
}

// Mode chauffage : comptes neufs limités à quelques annonces par jour (le reste attend et part les jours suivants)
function etatChauffe(c) {
  var x = c.chauffe || {}, att = x.attente ? " · " + x.attente + L(" en attente", " waiting") : "";
  if (x.actif) return '<span class="badge b-chauffe">' + (x.jours ? L("Jour ", "Day ") + x.jour + L(" sur ", " of ") + x.jours : L("Jour ", "Day ") + x.jour) + "</span> " +
    x.utilises + "/" + x.par_jour + L(" aujourd'hui", " today") + att;
  if (x.attente) return L("Chauffage terminé · les ", "Warm-up over · the ") + x.attente + L(" en attente partent encore ", " waiting still go ") + x.par_jour + L(" par jour", " per day");
  return L("Pas de limite", "No limit");
}
function carteChauffage(cs) {
  var z = $("#chauffage"); if (!z) return;
  var premier = cs.filter(function (c) { return c.chauffe && c.chauffe.actif; })[0];
  z.innerHTML = '<div class="carte"><h2>' + L("Mode chauffage (comptes neufs)", "Warm-up mode (new accounts)") + '</h2><p class="aide">' +
    L("Un compte en chauffage ne reçoit que quelques annonces par jour. Les autres annonces validées attendent ici et partent les jours suivants, dans l'ordre.", "An account in warm-up only gets a few listings per day. The other approved listings wait here and go on the following days, in order.") + " <b>" +
    L("Tout nouveau compte relié à Scalency y passe tout seul : 5 par jour pendant 7 jours, puis il publie normalement.", "Every new account linked to Scalency starts here by itself: 5 per day for 7 days, then it posts normally.") + "</b></p>" +
    '<div class="comptes-choix">' + cs.map(function (c) {
      return '<label class="compte-case"><input type="checkbox" class="ch" value="' + esc(c.id) + '">' + avatar(c) + "<span>" + esc(c.login) + "<small>" + etatChauffe(c) + "</small></span></label>";
    }).join("") + "</div>" +
    '<div class="ligne" style="margin-top:12px"><label class="ligne" style="margin:0"><input type="number" id="chNb" min="1" max="100" style="width:80px" value="' + (premier ? premier.chauffe.par_jour : 5) + '"> ' + L("annonces par jour", "listings per day") + "</label>" +
    '<label class="ligne" style="margin:0">' + L("pendant", "for") + ' <input type="number" id="chJours" min="0" max="365" style="width:80px" value="' + (premier ? premier.chauffe.jours : 7) + '"> ' + L("jours (0 = jusqu'à ce que tu l'arrêtes)", "days (0 = until you stop it)") + "</label></div>" +
    '<div class="ligne" style="margin-top:10px"><button class="principal" id="chOn">' + L("Mettre en chauffage", "Start warm-up") + '</button><button id="chOff">' + L("Arrêter le chauffage", "Stop warm-up") + "</button></div></div>";
  var cases = $$(".ch", z);
  cases.forEach(function (x) { x.onchange = function () { x.closest(".compte-case").classList.toggle("coche", x.checked); }; });
  function envoyer(actif) {
    var ids = cases.filter(function (x) { return x.checked; }).map(function (x) { return x.value; });
    if (!ids.length) return toast(L("Coche au moins un compte.", "Tick at least one account."));
    var attente = cs.reduce(function (n, c) { return n + (ids.indexOf(c.id) >= 0 && c.chauffe ? c.chauffe.attente : 0); }, 0);
    if (!actif && attente && !confirm(L("Arrêter le chauffage ? Les ", "Stop the warm-up? The ") + attente + L(" annonce(s) en attente partiront toutes, sans limite par jour.", " waiting listing(s) will all go, with no daily limit."))) return;
    $("#chOn").disabled = $("#chOff").disabled = true;
    api("POST", "/api/chauffage", { comptes: ids, actif: actif, par_jour: $("#chNb").value, jours: $("#chJours").value }).then(function () {
      toast(actif ? L("Mode chauffage activé ✔", "Warm-up started ✔") : L("Chauffage arrêté ✔", "Warm-up stopped ✔"), 5000);
      return chargerComptes().then(carteChauffage);
    }).catch(function (e) { toast(e.message, 6000); $("#chOn").disabled = $("#chOff").disabled = false; });
  }
  $("#chOn").onclick = function () { envoyer(true); };
  $("#chOff").onclick = function () { envoyer(false); };
}

function carteCompte(c) {
  var fonds = FONDS.concat(c.bijou_fichier && !c.scene_fichier ? [{ q: "bijou", e: "💍", fr: "Ancienne mannequin bijoux", en: "Old jewellery model", aideFr: "", aideEn: "" }] : []).map(function (F) {
    var fichier = c[F.q + "_fichier"], desc = c[F.q + "_description"] || "";
    return '<div class="fond-bloc"><h4>' + esc(L(F.fr, F.en)) + (fichier ? ' <span class="ok">✔</span>' : "") + "</h4>" +
      '<div class="depot ' + (fichier ? "rempli" : "") + '" data-quoi="' + F.q + '">' + (fichier ? '<img src="' + img(fichier) + '">' : "<b>" + L("Glisse l'image ici", "Drop the image here") + "</b><span>" + L("ou clique pour la choisir", "or click to choose it") + "</span>") + "</div>" +
      (fichier ? '<div class="ligne"><a class="bouton petit" href="' + img(fichier) + '" download>' + L("Télécharger", "Download") + '</a><button class="danger petit" data-suppr="' + F.q + '">' + L("Retirer", "Remove") + "</button></div>" +
        "<label>" + L("Ce qu'on y voit (rempli par l'IA)", "What it shows (filled by AI)") + '</label><textarea rows="2" data-desc="' + F.q + '_description">' + esc(desc) + '</textarea><button class="petit" data-save>' + L("Enregistrer", "Save") + "</button>"
        : '<p class="aide">' + esc(L(F.aideFr, F.aideEn)) + "</p>" +
          '<input data-idee="' + F.q + '" placeholder="' + esc(L("Ton idée en quelques mots (facultatif)", "Your idea in a few words (optional)")) + '">' +
          '<div class="ligne"><button class="petit principal" data-api="' + F.q + '">' + L("Créer par l'API", "Create with the API") + "</button></div>" +
          "") +
      "</div>";
  }).join("");
  return '<div class="carte" id="c-' + esc(c.id) + '"><div class="compte-tete">' + avatar(c) +
    '<div class="etire"><h2 style="margin:0">' + esc(c.login) + '</h2><div class="aide">' + badgeCompte(c.statut) + " " + esc(c.statut_detail || "") + "</div></div>" +
    '<label class="inter ' + (c.actif ? "on" : "") + '" data-actif style="margin:0"><span class="pastille"></span>' + L("Utiliser ce compte", "Use this account") + "</label></div>" +
    '<div class="fonds">' + fonds + "</div>" +
    '<details style="margin-top:14px"><summary class="aide">' + L("Photo de profil du compte", "Account profile picture") + "</summary>" +
    '<div class="grille2" style="margin-top:10px"><div><div class="depot profil ' + (c.profil_fichier ? "rempli" : "") + '" data-quoi="profil">' + (c.profil_fichier ? '<img src="' + img(c.profil_fichier) + '">' : "<b>" + L("Glisse la photo de profil ici", "Drop the profile picture here") + "</b>") + "</div>" +
    (c.profil_fichier ? '<div class="ligne"><a class="bouton petit" href="' + img(c.profil_fichier) + '" download>' + L("Télécharger", "Download") + '</a><button class="danger petit" data-suppr="profil">' + L("Retirer", "Remove") + "</button></div>" : "") + "</div>" +
    '<div><p class="aide">' + L("La photo de profil est créée à partir du mannequin (ou du fond) du compte.", "The profile picture is made from the account's model (or background).") + "</p>" +
    (c.scene_fichier || c.objet_fichier ? '<button class="petit principal" data-api="profil">' + L("Créer par l'API", "Create with the API") + "</button>" : '<p class="aide">' + L("Ajoute d'abord le fond du compte.", "First add the account's background.") + "</p>") + "</div></div></details>" +
    "</div>";
}

function brancherCompte(c) {
  var el = document.getElementById("c-" + c.id);
  var url = "/api/comptes/" + encodeURIComponent(c.id);
  function maj() { chargerComptes().then(function (cs) { var n = cs.filter(function (x) { return x.id === c.id; })[0]; var actuel = document.getElementById("c-" + c.id); if (!n || !actuel) return; var tmp = document.createElement("div"); tmp.innerHTML = carteCompte(n); actuel.replaceWith(tmp.firstChild); brancherCompte(n); }); }
  $$(".depot", el).forEach(function (z) {
    zoneDepot(z, function (f) {
      if (!formatOk(f)) return;
      z.innerHTML = L("Envoi…", "Uploading…");
      api("POST", url + "/image/" + z.dataset.quoi, undefined, f).then(function () { toast(L("Image enregistrée ✔", "Image saved ✔")); maj(); }).catch(function (e) { toast(e.message, 6000); maj(); });
    });
  });
  $$("[data-suppr]", el).forEach(function (b) { b.onclick = function () { if (!confirm(L("Retirer cette image du compte ?", "Remove this image from the account?"))) return; api("POST", url + "/image/" + b.dataset.suppr + "?supprimer=1").then(maj).catch(function (e) { toast(e.message); }); }; });
  $$("[data-api]", el).forEach(function (b) {
    b.onclick = function () {
      var e = ETAT.etat || {};
      if (!(e.cles.OPENAI_API_KEY || e.cles.GEMINI_API_KEY)) return toast(L("Ajoute d'abord une clé OpenAI ou Gemini dans Réglages.", "First add an OpenAI or Gemini key in Settings."), 6000);
      b.disabled = true; b.textContent = L("Création… (1 à 2 min)", "Creating… (1 to 2 min)");
      var champIdee = $('[data-idee="' + b.dataset.api + '"]', el);
      api("POST", url + "/generer/" + b.dataset.api, { idee: champIdee ? champIdee.value : "" }).then(function () { toast(L("Image créée et enregistrée ✔", "Image created and saved ✔")); maj(); })
        .catch(function (er) { toast(er.message, 9000); maj(); });
    };
  });
  $("[data-actif]", el).onclick = function () { var on = !c.actif; api("POST", url, { actif: on }).then(function () { toast(L("Enregistré ✔", "Saved ✔")); maj(); }); };
  $$("[data-save]", el).forEach(function (b) {
    b.onclick = function () {
      var d = {}; $$("[data-desc]", el).forEach(function (t) { d[t.dataset.desc] = t.value; });
      api("POST", url, d).then(function () { toast(L("Enregistré ✔ (prompts mis à jour)", "Saved ✔ (prompts updated)")); }).catch(function (e) { toast(e.message); });
    };
  });
}

// ------------------------------------------------------------ page : réglages
function pageReglages() {
  $("#page").innerHTML = '<div class="entete"><h1 class="etire">' + L("Réglages", "Settings") + '</h1></div><div id="r"><p class="vide">…</p></div>';
  api("GET", "/api/reglages").then(function (d) {
    var c = d.cles, g = d.reglages;
    var noms = { ANTHROPIC_API_KEY: ["Clé Claude (Anthropic)", "Claude key (Anthropic)"], GEMINI_API_KEY: ["Clé Gemini (photos par l'API)", "Gemini key (API photos)"], OPENAI_API_KEY: ["Clé OpenAI / ChatGPT (photos par l'API)", "OpenAI / ChatGPT key (API photos)"],
      SCALENCY_API_KEY: ["Clé API Scalency", "Scalency API key"], SUPABASE_URL: ["Adresse Supabase", "Supabase URL"], SUPABASE_KEY: ["Clé secrète Supabase", "Supabase secret key"],
      ADMIN_PASSWORD: ["Ton mot de passe (accès à distance)", "Your password (remote access)"], EMPLOYEE_PASSWORD: ["Mot de passe de ton employée", "Your employee's password"] };
    function cle(k, aide, test) {
      var n = noms[k] || [c[k].libelle, c[k].libelle];
      return "<label>" + esc(L(n[0], n[1])) + (c[k].rempli ? ' <span class="ok">✔ ' + L("remplie", "filled") + "</span>" : ' <span class="erreur">' + L("à remplir", "to fill") + "</span>") + "</label>" +
        '<div class="ligne"><input class="etire" data-cle="' + k + '" type="' + (k === "SUPABASE_URL" ? "text" : "password") + '" placeholder="' + esc(c[k].rempli ? L("Actuelle : ", "Current: ") + c[k].apercu + L(" (laisse vide pour la garder)", " (leave empty to keep it)") : L("Colle-la ici", "Paste it here")) + '">' +
        (test ? '<button data-test="' + test + '">' + L("Tester", "Test") + "</button>" : "") + '</div><p class="aide">' + aide + "</p>";
    }
    function sel(cleR, options, def) {
      return '<select data-r="' + cleR + '">' + options.map(function (m) { return '<option value="' + m[0] + '"' + (m[0] === String(g[cleR] || def) ? " selected" : "") + ">" + esc(m[1]) + "</option>"; }).join("") + "</select>";
    }
    var mesures = {}; try { mesures = JSON.parse(g.openai_couts || "{}"); } catch (e) { /* rien */ }
    var modOA = g.openai_modele || "gpt-image-2.6-sunburst";
    function prixOA(q, estim) { var v = mesures[modOA + "|" + q]; return v != null ? L("prix réel : ", "real price: ") + v.toFixed(3) + " $" : "≈ " + estim + " $"; }
    $("#r").innerHTML =
      '<div class="carte"><h2>' + L("Prix de vente", "Selling price") + "</h2>" +
      '<p class="aide">' + L("Tu touches au moins « prix d'achat × objectif » APRÈS la négociation de Scalency. Le prix affiché couvre le pire cas : une offre acceptée avec la remise max, ou l'offre envoyée à ceux qui likent. Puis il est arrondi au ,90 au-dessus. Si tu changes ces réglages dans Scalency, change-les ici aussi : les annonces pas encore envoyées sont recalculées (sauf un prix tapé à la main).", "You get at least “purchase price × target” AFTER Scalency's negotiation. The listed price covers the worst case: an offer accepted at the max discount, or the offer sent to people who like the item. Then it is rounded up to ,90. If you change these settings in Scalency, change them here too: listings not sent yet are recalculated (except a price typed by hand).") + "</p>" +
      '<div class="grille3"><div><label>' + L("Objectif après négo : prix d'achat ×", "Target after negotiation: purchase price ×") + '</label><input data-r="prix_coef" value="' + esc(g.prix_coef) + '"></div>' +
      "<div><label>" + L("Remise max acceptée par Scalency (%)", "Max discount accepted by Scalency (%)") + '</label><input data-r="prix_remise_max" value="' + esc(g.prix_remise_max) + '"></div>' +
      "<div><label>" + L("Prix minimum (€)", "Minimum price (€)") + '</label><input data-r="prix_min" value="' + esc(g.prix_min) + '"></div>' +
      "<div><label>" + L("Offre aux likes : € de moins", "Likes offer: € off") + '</label><input data-r="prix_offre_likes" value="' + esc(g.prix_offre_likes) + '"></div>' +
      "<div><label>" + L("… jamais sous (€)", "… never below (€)") + '</label><input data-r="prix_offre_likes_plancher" value="' + esc(g.prix_offre_likes_plancher) + '"></div></div>' +
      '<div class="grille3"><div><label>' + L("État par défaut", "Default condition") + "</label>" + sel("etat_id", Object.keys(ETATS).map(function (k) { return [k, ETATS[k]]; }), "2") + "</div>" +
      "<div><label>" + L("Taille de colis par défaut", "Default parcel size") + "</label>" + sel("colis_id", Object.keys(COLIS).map(function (k) { return [k, COLIS[k]]; }), "1") + "</div>" +
      "<div><label>" + L("Minutes entre 2 publications d'un même compte", "Minutes between 2 posts on the same account") + '</label><input data-r="espacement_min" value="' + esc(g.espacement_min) + '"></div></div>' +
      '<div class="ligne" style="margin-top:14px"><button class="principal" id="sauverR">' + L("Enregistrer", "Save") + "</button></div></div>" +
      '<div class="carte"><h2>' + L("Photos et publication", "Photos and publishing") + "</h2>" +
      '<label><input type="checkbox" data-r="publier_auto" style="width:auto"' + (g.publier_auto === "1" ? " checked" : "") + ">" + L("Publier automatiquement dès que les photos sont faites (sinon bouton « Publier »)", "Publish automatically as soon as the photos are done (otherwise “Publish” button)") + "</label>" +
      '<p class="aide">' + L("Les photos sont toujours créées par l'API (le moteur choisi ci-dessous). Sans clé, elles attendent dans « Photos à faire ».", "Photos are always made by the API (the engine chosen below). Without a key, they wait in “Photos to do”.") + "</p>" +
      '<label><input type="checkbox" data-r="verification" style="width:auto"' + (g.verification !== "0" ? " checked" : "") + ">" + L("Vérification avant publication : une annonce ne part sur Vinted qu'après la validation de ton employée (onglet « Vérification »)", "Check before publishing: a listing only goes to Vinted after your employee approves it (“Checking” tab)") + "</label>" +
      '<div class="grille2"><div><label>' + L("Qui fait les photos ?", "Who makes the photos?") + "</label>" + sel("photos_moteur", [["gemini", "Gemini (Google)"], ["openai", "ChatGPT (OpenAI)"]], "gemini") + "</div>" +
      "<div><label>" + L("Modèle Gemini", "Gemini model") + "</label>" + sel("gemini_modele", [["gemini-3-pro-image", "Nano Banana Pro (≈ 0,13 $)"], ["gemini-nano-banana-2.1", "Nano Banana 2.1 (≈ 0,05 $)"]], "gemini-3-pro-image") + "</div>" +
      "<div><label>" + L("Modèle ChatGPT", "ChatGPT model") + "</label>" + sel("openai_modele", [["gpt-image-2.6-sunburst", "GPT Image 2.6 Sunburst"], ["gpt-image-2.6-flare", "GPT Image 2.6 Flare"], ["gpt-image-2.5-sunburst", "GPT Image 2.5 Sunburst"]], "gpt-image-2.6-sunburst") + "</div>" +
      "<div><label>" + L("Qualité ChatGPT", "ChatGPT quality") + "</label>" + sel("openai_qualite", [["low", L("Basse", "Low") + " · " + prixOA("low", "0,01")], ["medium", L("Moyenne", "Medium") + " · " + prixOA("medium", "0,05")], ["high", L("Haute", "High") + " · " + prixOA("high", "0,17")]], "medium") + "</div>" +
      "<div><label>" + L("Photo 2 : zoom de la photo 1 (gratuit)", "Photo 2: zoom of photo 1 (free)") + "</label>" + sel("zoom_photo", [["1", L("Pas de zoom (2 photos)", "No zoom (2 photos)")], ["1.5", L("Zoom léger (x1,5)", "Light zoom (x1.5)")], ["2", L("Zoom x2 : ¼ de la photo (conseillé)", "Zoom x2: ¼ of the photo (recommended)")], ["3", L("Zoom x3 (plus flou)", "Zoom x3 (blurrier)")], ["4", L("Zoom x4 (flou)", "Zoom x4 (blurry)")]], "2") + "</div></div>" +
      '<div class="ligne" style="margin-top:14px"><button class="principal" id="sauverR2">' + L("Enregistrer", "Save") + "</button></div></div>" +
      '<div class="carte"><h2>' + L("Tes clés", "Your keys") + '</h2><p class="aide">' + (enLigne()
        ? L("Elles restent sur le site en ligne, jamais sur GitHub. Ton employée ne peut pas les voir.", "They stay on the online site, never on GitHub. Your employee can't see them.")
        : L("Elles restent uniquement sur ce PC (fichier .env dans ", "They stay only on this PC (.env file in ") + "<code>" + esc(ETAT.etat.donnees) + "</code>)" + L(", jamais sur GitHub.", ", never on GitHub.")) + "</p>" +
      cle("ANTHROPIC_API_KEY", L('Sur <a href="https://console.anthropic.com/settings/keys" target="_blank">console.anthropic.com</a> › API Keys. Commence par <code>sk-ant-</code>.', 'On <a href="https://console.anthropic.com/settings/keys" target="_blank">console.anthropic.com</a> › API Keys. Starts with <code>sk-ant-</code>.'), "anthropic") +
      cle("GEMINI_API_KEY", L('Sur <a href="https://aistudio.google.com/apikey" target="_blank">aistudio.google.com/apikey</a>, puis active la facturation. Commence par <code>AIza</code>.', 'On <a href="https://aistudio.google.com/apikey" target="_blank">aistudio.google.com/apikey</a>, then turn on billing. Starts with <code>AIza</code>.'), "gemini") +
      cle("OPENAI_API_KEY", L('Sur <a href="https://platform.openai.com/api-keys" target="_blank">platform.openai.com/api-keys</a>, avec du crédit dans Billing (ce n\'est pas l\'abonnement ChatGPT). Commence par <code>sk-</code>.', 'On <a href="https://platform.openai.com/api-keys" target="_blank">platform.openai.com/api-keys</a>, with credit in Billing (not the ChatGPT subscription). Starts with <code>sk-</code>.'), "openai") +
      cle("SCALENCY_API_KEY", L("Dans Scalency › Paramètres › Clé API. Commence par <code>scal_live_</code>.", "In Scalency › Settings › API key. Starts with <code>scal_live_</code>."), "scalency") +
      cle("SUPABASE_URL", L("Supabase › ton projet › Project Settings › Data API › « Project URL ».", "Supabase › your project › Project Settings › Data API › “Project URL”."), "") +
      cle("SUPABASE_KEY", L("Même endroit : API Keys › la clé <b>secret</b>. Elle sert à héberger les photos.", "Same place: API Keys › the <b>secret</b> key. It hosts the photos."), "supabase") +
      '<button class="principal" id="sauver">' + L("Enregistrer les clés", "Save the keys") + "</button></div>" +
      '<div class="carte" id="carteAcces"><h2>' + L("Accès de ton employée", "Your employee's access") + '</h2><p class="aide">' +
        (enLigne() ? L("Elle ouvre ", "She opens ") + "<code>" + esc(location.origin) + '</code> <button class="petit" data-copier-lien="' + esc(location.origin) + '">📋</button>' + L(" dans Chrome, avec son mot de passe. Elle peut passer le site en anglais.", " in Chrome, with her password. She can switch the site to English.")
          : L("Elle ouvre le site avec un mot de passe (elle peut passer le site en anglais).", "She opens the site with a password (she can switch the site to English).")) + "</p>" +
      cle("EMPLOYEE_PASSWORD", enLigne() ? L("Choisis un mot de passe long : le site est sur internet.", "Pick a long password: the site is on the internet.") : L("La première fois, le site redémarre tout seul.", "The first time, the site restarts by itself."), "") +
      (enLigne() ? "" : '<details><summary class="aide">' + L("Un mot de passe pour toi aussi", "A password for you too") + "</summary>" + cle("ADMIN_PASSWORD", L("Toi, tu verras tout le site.", "You will see the whole site."), "") + "</details>") +
      '<button class="principal" id="sauverM">' + L("Enregistrer", "Save") + "</button>" +
      "<label>" + L("Ce qu'elle peut faire", "What she can do") + "</label>" + sel("employe_acces", [["tout", L("Tout le site, sauf les Réglages (clés, mots de passe)", "The whole site, except Settings (keys, passwords)")], ["photos", L("Seulement la page Photos", "Only the Photos page")]], "tout") +
      ' <button id="sauverA">' + L("Enregistrer", "Save") + '</button><div id="acces"></div></div>' +
      (enLigne() ? "" : '<div class="carte"><h2>' + L("Ouvrir Vinted Auto", "Opening Vinted Auto") + "</h2>" +
      '<p class="aide">' + L("Icône « Vinted Auto » sur le Bureau, ou touche Windows › « vinted » › Entrée. Adresse : ", "“Vinted Auto” icon on the Desktop, or Windows key › “vinted” › Enter. Address: ") + "<code>http://localhost:8000</code></p>" +
      (d.profils_chrome && d.profils_chrome.length ? "<label>" + L("Ouvrir le site dans ce profil Chrome", "Open the site in this Chrome profile") + '</label><select id="profilChrome"><option value="">' + L("Navigateur par défaut de Windows", "Windows default browser") + "</option>" +
        d.profils_chrome.map(function (p) { return '<option value="' + esc(p.dossier) + '"' + (p.dossier === g.chrome_profil ? " selected" : "") + ">" + esc(p.nom + (p.email ? " (" + p.email + ")" : "")) + "</option>"; }).join("") + "</select>" : "") +
      '<div id="demarrage"></div></div>') +
      '<div class="carte"><h2>' + L("Extension Chrome", "Chrome extension") + '</h2><p><a href="#extension">' + L("Installer ou vérifier l'extension « lecteur Shein et Temu »", "Install or check the “Shein and Temu reader” extension") + "</a></p></div>" +
      (enLigne()
        ? '<div class="carte"><h2>' + L("Mise à jour", "Update") + '</h2><p class="aide">' + L("Version : ", "Version: ") + esc(ETAT.etat.version) + L(". Le site se met à jour tout seul, pour toi et ton employée, à chaque modification envoyée sur GitHub.", ". The site updates by itself, for you and your employee, every time a change is sent to GitHub.") + "</p></div>"
        : '<div class="carte"><h2>' + L("Mise à jour", "Update") + '</h2><p id="mv" class="aide">' + L("Version installée : ", "Installed version: ") + esc(ETAT.etat.version) + '</p><button id="maj">' + L("Mettre à jour maintenant", "Update now") + "</button></div>") +
      '<div class="carte" id="carteStockage"><h2>' + L("Photos en ligne (Supabase)", "Online photos (Supabase)") + '</h2><div id="stockage"><p class="aide">…</p></div></div>' +
      '<div class="carte"><h2>' + L("Tes données", "Your data") + '</h2><p class="aide">' + L("Comptes, articles, annonces, photos et clés, dans un seul fichier. Garde-le pour toi : il contient tes clés.", "Accounts, items, listings, photos and keys, in a single file. Keep it to yourself: it contains your keys.") + "</p>" +
        '<p><a class="bouton" href="/api/donnees.zip" download>' + (enLigne() ? L("Télécharger une sauvegarde", "Download a backup") : L("Exporter mes données (pour la mise en ligne)", "Export my data (to go online)")) + "</a></p>" +
        (enLigne() ? "<label>" + L("Importer les données d'un PC (fichier exporté depuis Vinted Auto sur ce PC)", "Import data from a PC (file exported from Vinted Auto on that PC)") + '</label><div class="ligne"><input type="file" id="fichierImport" accept=".zip" class="etire"><button id="importer">' + L("Importer", "Import") + '</button></div><p class="aide">' +
          L("Cela remplace les articles, annonces et comptes du site par ceux du fichier (une copie de l'ancienne base est gardée). Les clés déjà réglées ici sont gardées.", "This replaces the site's items, listings and accounts with those in the file (a copy of the old base is kept). Keys already set here are kept.") + "</p>" : "") + "</div>";
    if (c.SUPABASE_URL.rempli && c.SUPABASE_KEY.rempli) api("GET", "/api/stockage").then(blocStockage).catch(function (e) {
      if ($("#stockage")) $("#stockage").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>";
    });
    else $("#carteStockage").hidden = true;
    function enregistrerCles() {
      var cles = {}; $$("[data-cle]").forEach(function (i) { if (i.value.trim()) cles[i.dataset.cle] = i.value.trim(); });
      if (!Object.keys(cles).length) return toast(L("Rien à enregistrer : colle d'abord une clé.", "Nothing to save: paste a key first."));
      api("POST", "/api/reglages", { cles: cles }).then(function (r) {
        if (r && r.redemarre) { toast(L("Enregistré ✔ Le site redémarre…", "Saved ✔ The site is restarting…"), 9000); attendreRedemarrage(); return; }
        toast(L("Enregistré ✔", "Saved ✔")); rafraichirEtat().then(pageReglages);
      }).catch(function (e) { toast(e.message); });
    }
    $("#sauver").onclick = enregistrerCles; $("#sauverM").onclick = enregistrerCles;
    $$("[data-copier-lien]", $("#carteAcces")).forEach(function (b) { b.onclick = function () { copier(b.dataset.copierLien, L("Lien", "Link")); }; });
    if ($("#importer")) $("#importer").onclick = function () {
      var f = $("#fichierImport").files[0], b = this;
      if (!f) return toast(L("Choisis d'abord le fichier.", "Pick the file first."));
      if (!confirm(L("Remplacer les données du site par celles de ce fichier ?", "Replace the site's data with this file?"))) return;
      b.disabled = true;
      // Par morceaux de 32 Mo : l'hébergeur refuse les gros fichiers envoyés d'un coup
      var MORCEAU = 32 * 1024 * 1024;
      function envoyerDepuis(debut) {
        b.textContent = L("Envoi… ", "Uploading… ") + Math.floor(100 * debut / f.size) + " %";
        var bout = f.slice(debut, Math.min(debut + MORCEAU, f.size), "application/octet-stream");
        return api("POST", "/api/donnees?debut=" + debut + "&total=" + f.size, undefined, bout).then(function (r) {
          if (r.fini) return r;
          return envoyerDepuis(r.recu);
        });
      }
      envoyerDepuis(0).then(function (r) { b.textContent = "✔"; toast(r.message, 9000); attendreRedemarrage(); })
        .catch(function (e) { toast(e.message, 12000); b.disabled = false; b.textContent = "" + L("Importer", "Import"); });
    };
    $("#sauverR").onclick = $("#sauverR2").onclick = $("#sauverA").onclick = function () {
      var r = {}; $$("[data-r]").forEach(function (i) { r[i.dataset.r] = i.type === "checkbox" ? (i.checked ? "1" : "0") : i.value; });
      api("POST", "/api/reglages", { reglages: r }).then(function () { toast(L("Enregistré ✔", "Saved ✔")); rafraichirEtat().then(function () { rendreModes(); pageReglages(); }); }).catch(function (e) { toast(e.message); });
    };
    $$("[data-test]").forEach(function (b) {
      b.onclick = function () {
        var champ = $("[data-cle]", b.parentNode);
        var avant = champ && champ.value.trim() ? api("POST", "/api/reglages", { cles: (function () { var o = {}; o[champ.dataset.cle] = champ.value.trim(); var u = $('[data-cle="SUPABASE_URL"]'); if (u && u.value.trim()) o.SUPABASE_URL = u.value.trim(); return o; })() }) : Promise.resolve();
        b.disabled = true; b.textContent = "…";
        avant.then(function () { return api("POST", "/api/tester", { quoi: b.dataset.test }); })
          .then(function (r) { toast("✔ " + r.message, 7000); rafraichirEtat().then(function () { if (lireHash().page === "reglages") pageReglages(); }); })
          .catch(function (e) { toast("" + e.message, 9000); b.disabled = false; b.textContent = L("Tester", "Test"); });
      };
    });
    if ($("#profilChrome")) $("#profilChrome").onchange = function () {
      var s = this;
      api("POST", "/api/chrome-profil", { profil: s.value }).then(function (r) { toast(r.chrome || !s.value ? L("✔ Enregistré", "✔ Saved") : L("Enregistré, mais Chrome est introuvable.", "Saved, but Chrome can't be found."), 7000); }).catch(function (e) { toast(e.message, 7000); });
    };
    if (!enLigne()) api("GET", "/api/acces").then(blocAcces).catch(function () { /* rien */ });
    api("GET", "/api/demarrage-auto").then(function (s) {
      if (!s.disponible) return;
      $("#demarrage").innerHTML = '<label><input type="checkbox" id="demAuto" style="width:auto"' + (s.actif ? " checked" : "") + "> " + L("Lancer Vinted Auto tout seul quand j'allume le PC", "Start Vinted Auto by itself when the PC turns on") + "</label>";
      $("#demAuto").onchange = function () {
        var c2 = this; c2.disabled = true;
        api("POST", "/api/demarrage-auto", { actif: c2.checked }).then(function (r) { c2.checked = r.actif; toast(L("✔ Enregistré", "✔ Saved")); })
          .catch(function (e) { c2.checked = !c2.checked; toast(e.message, 7000); }).then(function () { c2.disabled = false; });
      };
    }).catch(function () { /* rien */ });
    api("GET", "/api/maj").then(function (m) { if (m.disponible) $("#mv").innerHTML = L("Version installée : ", "Installed version: ") + esc(m.version) + L(" · dernière : ", " · latest: ") + "<b>" + esc(m.disponible) + "</b>" + (m.disponible !== m.version ? ' <span class="ok">(' + L("nouvelle version disponible", "new version available") + ")</span>" : ""); }).catch(function () { /* rien */ });
    if ($("#maj")) $("#maj").onclick = function () {
      var b = this; b.disabled = true; b.textContent = L("Téléchargement…", "Downloading…");
      api("POST", "/api/maj").then(function (r) { toast(r.message, 8000); attendreRedemarrage(); })
        .catch(function (e) { toast(e.message, 8000); b.disabled = false; b.textContent = "" + L("Mettre à jour maintenant", "Update now"); });
    };
  }).catch(function (e) { if ($("#r")) $("#r").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}

function tailleFichiers(octets) {
  var mo = octets / 1e6;
  return mo >= 1000 ? (mo / 1000).toFixed(2).replace(".", L(",", ".")) + L(" Go", " GB") : Math.round(mo) + L(" Mo", " MB");
}

function blocStockage(s) {
  var el = $("#stockage"); if (!el) return;
  el.innerHTML = "<p>" + L("Place prise : ", "Space used: ") + "<b>" + tailleFichiers(s.octets) + "</b> (" + s.fichiers + L(" photos). Offre gratuite : 1 Go.", " photos). Free plan: 1 GB.") + "</p>" +
    '<p class="aide">' + L("Une photo en ligne sert seulement à créer l'annonce. 3 jours après la publication, Vinted a sa copie et l'original reste sur ce site : celle de Supabase peut partir. Les photos des annonces pas encore publiées ou en échec sont toujours gardées.",
      "An online photo is only used to create the listing. 3 days after publishing, Vinted has its copy and the original stays on this site: the Supabase one can go. Photos of listings not published yet or failed are always kept.") + "</p>" +
    '<div class="ligne"><button class="principal" id="liberer"' + (s.inutiles ? "" : " disabled") + ">" + (s.inutiles ? L("Libérer ", "Free up ") + tailleFichiers(s.octets_inutiles) + " (" + s.inutiles + " photos)" : L("Rien à libérer", "Nothing to free up")) + "</button></div>" +
    '<label><input type="checkbox" id="menageAuto" style="width:auto"' + (s.auto ? " checked" : "") + ">" + L("Faire ce ménage tout seul, une fois par jour", "Do this cleanup by itself, once a day") + "</label>";
  $("#liberer").onclick = function () {
    if (!confirm(L("Supprimer de Supabase ", "Delete from Supabase ") + s.inutiles + L(" photos qui ne servent plus ? Les annonces Vinted et les originaux ne bougent pas.", " photos no longer used? Vinted listings and originals are not touched."))) return;
    var b = this; b.disabled = true; b.textContent = "…";
    api("POST", "/api/stockage", { nettoyer: true }).then(function (r) { toast("✔ " + tailleFichiers(r.bilan.octets) + L(" libérés", " freed"), 7000); blocStockage(r); })
      .catch(function (e) { toast(e.message, 9000); blocStockage(s); });
  };
  $("#menageAuto").onchange = function () {
    var c = this; c.disabled = true;
    api("POST", "/api/stockage", { auto: c.checked }).then(function (r) { toast(L("✔ Enregistré", "✔ Saved")); blocStockage(r); })
      .catch(function (e) { toast(e.message, 9000); c.checked = !c.checked; c.disabled = false; });
  };
}

function attendreRedemarrage() {
  var essais = 0; var t = setInterval(function () { essais++; fetch("/api/ping").then(function (x) { if (x.ok && essais > 2) { clearInterval(t); location.reload(); } }).catch(function () { /* redémarre */ }); if (essais > 60) clearInterval(t); }, 1500);
}

function blocAcces(a) {
  var el = $("#acces"); if (!el) return;
  if (!a.mdp_employee) { el.innerHTML = '<p class="aide">' + L("Une fois son mot de passe enregistré, tu verras ici le lien à lui envoyer.", "Once her password is saved, you'll see the link to send her here.") + "</p>"; return; }
  if (!a.ouvert) { el.innerHTML = '<p class="erreur">' + L("Le site doit redémarrer : ferme la fenêtre noire puis relance Vinted Auto.", "The site must restart: close the black window then start Vinted Auto again.") + "</p>"; return; }
  var lien = function (ip) { return "http://" + ip + ":" + a.port; };
  var ts = a.tailscale[0], lo = a.local[0];
  var html = '<div class="grille2" style="margin-top:12px"><div><h3>' + L("Même wifi", "Same wifi") + "</h3>" +
    (lo ? '<p><code>' + esc(lien(lo)) + '</code> <button class="petit" data-copier-lien="' + esc(lien(lo)) + '">📋</button></p>' : '<p class="aide">' + L("Pas de réseau local.", "No local network.") + "</p>") +
    "</div><div><h3>Tailscale</h3>" +
    (ts ? '<p><code>' + esc(lien(ts)) + '</code> <button class="petit" data-copier-lien="' + esc(lien(ts)) + '">📋</button></p>' : '<p class="aide">' + L("Installe Tailscale sur ce PC pour un accès depuis chez elle.", "Install Tailscale on this PC for access from her home.") + "</p>") + "</div></div>";
  el.innerHTML = html;
  $$("[data-copier-lien]", el).forEach(function (b) { b.onclick = function () { copier(b.dataset.copierLien, L("Lien", "Link")); }; });
}

// ------------------------------------------------------------ page : installer l'extension
function pageExtension() {
  if (!(ETAT.etat && ETAT.etat.local)) return pageExtensionADistance();
  var ok = extensionPresente();
  var dossier = (ETAT.etat && ETAT.etat.extension_dossier) || "";
  $("#page").innerHTML = '<div class="entete"><h1 class="etire">' + L("Extension « lecteur Shein et Temu »", "“Shein and Temu reader” extension") + "</h1></div>" +
    (ok ? '<div class="alerte vert">✔ ' + L("L'extension est installée dans ce navigateur.", "The extension is installed in this browser.") + (extensionAncienne() ? " " + L("Mets-la à jour : chrome://extensions › ↻ sur « Vinted Auto ».", "Update it: chrome://extensions › ↻ on “Vinted Auto”.") : "") + "</div>" : "") +
    '<div class="carte"><p>' + L("Shein et Temu bloquent les robots. Cette extension lit les fiches <b>dans ton propre Chrome</b>, connecté à tes comptes (donc avec tes prix). Elle ne lit jamais ton mot de passe. À installer une seule fois :", "Shein and Temu block robots. This extension reads the pages <b>in your own Chrome</b>, signed in to your accounts (so with your prices). It never reads your password. Install it once:") + "</p>" +
    '<ol class="etapes">' +
    '<li><button id="ouvrir">' + L("Ouvrir le dossier de l'extension", "Open the extension folder") + '</button><br><span class="aide"><code>' + esc(dossier) + '</code> <button class="petit" id="cpd">📋</button></span></li>' +
    "<li>" + L("Dans Chrome, ouvre ", "In Chrome, open ") + '<code>chrome://extensions</code> <button class="petit" id="cpu">📋</button></li>' +
    "<li>" + L("Active <b>Mode développeur</b> (en haut à droite).", "Turn on <b>Developer mode</b> (top right).") + "</li>" +
    "<li>" + L("Clique sur <b>Charger l'extension non empaquetée</b>.", "Click <b>Load unpacked</b>.") + "</li>" +
    "<li>" + L("Colle l'emplacement du dossier (Ctrl+V), Entrée, puis <b>Sélectionner un dossier</b>.", "Paste the folder location (Ctrl+V), Enter, then <b>Select folder</b>.") + "</li>" +
    "<li>" + L("Reviens ici et appuie sur <b>F5</b>.", "Come back here and press <b>F5</b>.") + "</li></ol></div>";
  $("#ouvrir").onclick = function () { api("POST", "/api/extension/ouvrir").then(function () { toast(L("Dossier ouvert.", "Folder opened.")); }).catch(function (e) { toast(e.message); }); };
  $("#cpd").onclick = function () { copier(dossier, L("Emplacement", "Location")); };
  $("#cpu").onclick = function () { copier("chrome://extensions", L("Adresse", "Address")); };
}

// L'extension Chrome ne voit pas la connexion du site : on lui donne un jeton pour ses envois (site en ligne ou à distance).
function donnerJetonExtension() {
  if (!extensionPresente() || !pleinAcces() || (ETAT.etat && ETAT.etat.local)) return;
  api("GET", "/api/jeton-extension").then(function (r) {
    window.postMessage({ source: "vinted-auto-site", type: "jeton", jeton: r.jeton }, location.origin);
  }).catch(function () { /* rien */ });
}

// Site en ligne (ou ouvert depuis un autre PC) : l'extension se télécharge depuis le site, déjà réglée sur son adresse.
function pageExtensionADistance() {
  var ok = extensionPresente();
  $("#page").innerHTML = '<div class="entete"><h1 class="etire">' + L("Extension « lecteur Shein et Temu »", "“Shein and Temu reader” extension") + "</h1></div>" +
    (ok ? '<div class="alerte vert">✔ ' + L("L'extension est installée dans ce navigateur.", "The extension is installed in this browser.") + (extensionAncienne() ? " " + L("Elle est ancienne : refais les étapes ci-dessous.", "It is outdated: do the steps below again.") : "") + "</div>" : "") +
    '<div class="carte"><p>' + L("Shein et Temu bloquent les robots. Cette extension lit les fiches <b>dans ce Chrome</b>, puis les envoie au site. À installer une seule fois sur chaque PC :", "Shein and Temu block robots. This extension reads the pages <b>in this Chrome</b>, then sends them to the site. Install it once on each PC:") + "</p>" +
    '<ol class="etapes">' +
    '<li><a class="bouton principal" href="/extension.zip" download>' + L("Télécharger l'extension", "Download the extension") + "</a></li>" +
    "<li>" + L("Dans Téléchargements : clic droit sur <b>vinted-auto-extension.zip</b> › <b>Extraire tout…</b> › choisis par exemple <code>Documents</code> › <b>Extraire</b>.", "In Downloads: right-click <b>vinted-auto-extension.zip</b> › <b>Extract all…</b> › pick for example <code>Documents</code> › <b>Extract</b>.") + "</li>" +
    "<li>" + L("Dans Chrome, ouvre ", "In Chrome, open ") + '<code>chrome://extensions</code> <button class="petit" id="cpu">📋</button></li>' +
    "<li>" + L("Active <b>Mode développeur</b> (en haut à droite).", "Turn on <b>Developer mode</b> (top right).") + "</li>" +
    "<li>" + L("S'il y a déjà une extension « Vinted Auto », clique sur <b>Supprimer</b>. Puis clique sur <b>Charger l'extension non empaquetée</b> et choisis le dossier <b>vinted-auto-extension</b> que tu viens d'extraire.", "If there is already a “Vinted Auto” extension, click <b>Remove</b>. Then click <b>Load unpacked</b> and pick the <b>vinted-auto-extension</b> folder you just extracted.") + "</li>" +
    "<li>" + L("Reviens ici et appuie sur <b>F5</b>.", "Come back here and press <b>F5</b>.") + "</li></ol>" +
    '<p class="aide">' + L("Ne supprime pas ce dossier ensuite : Chrome s'en sert.", "Don't delete this folder afterwards: Chrome uses it.") + "</p></div>";
  $("#cpu").onclick = function () { copier("chrome://extensions", L("Adresse", "Address")); };
  if (ETAT.role === "admin") { $("#page").insertAdjacentHTML("beforeend", '<div class="carte" id="pcAuto"></div>'); cartePcAuto(); }
}

// Plusieurs PC avec l'extension : lequel fait les tâches automatiques (Ethan : son mini PC, toujours allumé)
function pcAutre() { var p = (ETAT.etat && ETAT.etat.pc_auto) || {}; return !!p.choisi && !p.ici; }
function cartePcAuto() {
  var p = (ETAT.etat && ETAT.etat.pc_auto) || {}, s = p.vu_il_y_a;
  var quand = s == null ? L("pas encore vu", "not seen yet") : s < 120 ? L("actif en ce moment", "active now") :
    L("vu pour la dernière fois il y a ", "last seen ") + (s < 7200 ? Math.round(s / 60) + " min" : Math.round(s / 3600) + " h") + L("", " ago");
  var h = "<h2>" + L("PC des tâches automatiques", "PC for automatic tasks") + "</h2>";
  if (p.ici) h += '<div class="alerte vert">✔ ' + L("C'est ce PC. Laisse-le allumé, avec Chrome ouvert et connecté à Shein et à Scalency.", "It's this PC. Keep it on, with Chrome open and signed in to Shein and Scalency.") + "</div>";
  else if (p.choisi) h += '<div class="alerte ' + (s != null && s < 600 ? "vert" : "orange") + '">' + L("C'est un autre PC : ", "It's another PC: ") + quand + ".</div>";
  else h += "<p>" + L("Aucun PC choisi : le premier Chrome ouvert avec l'extension fait le travail.", "No PC chosen: the first open Chrome with the extension does the work.") + "</p>";
  h += '<p class="aide">' + L("Le PC choisi lit tout seul tes commandes et le stock Shein et Temu, les catégories et les étapes des ventes. Ce que tu lances depuis un autre PC s'ouvre sur cet autre PC. S'il ne répond plus depuis 10 minutes, un autre Chrome ouvert prend le relais.", "The chosen PC reads your Shein and Temu orders and stock, categories and sale steps by itself. What you start from another PC opens on that other PC. If it hasn't answered for 10 minutes, another open Chrome takes over.") + "</p>";
  if (numeroPc()) h += '<button id="pcOui"' + (p.ici ? "" : ' class="principal"') + ">" + (p.ici ? L("Ne plus utiliser ce PC", "Stop using this PC") : L("Ce PC fait les tâches automatiques", "This PC does the automatic tasks")) + "</button>";
  else h += '<p class="aide">' + L("Pour choisir ce PC : installe l'extension 3.13 ci-dessus, puis recharge la page.", "To choose this PC: install extension 3.13 above, then reload the page.") + "</p>";
  $("#pcAuto").innerHTML = h;
  if ($("#pcOui")) $("#pcOui").onclick = function () {
    api("POST", "/api/pc-auto", { oui: !p.ici }).then(function (r) { ETAT.etat.pc_auto = r; cartePcAuto(); }).catch(function (e) { toast(e.message, 6000); });
  };
}

// ------------------------------------------------------------ démarrage
function demarrer() {
  return rafraichirEtat().then(function () {
    window.postMessage({ source: "vinted-auto-site", type: "bonjour", pc: numeroPc() }, location.origin);
    donnerJetonExtension();
    if (pleinAcces()) chargerComptes().catch(function () { /* rien */ });
    naviguer(); relancerLectures();
  }).catch(function (e) { if (ETAT.role === null && /Connecte|sign in/i.test(e.message)) return; $("#page").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
}
window.addEventListener("hashchange", naviguer);
// Fiche d'un article : prévenir avant de partir avec un texte ou un choix de photos pas encore enregistré
function resteAEnregistrer() { return lireHash().page === "article" && !!(ETAT.texteModifie || ETAT.choixEnCours); }
function texteChange(e) { if (e.target.closest && e.target.closest("#titre, #description, #prix, #taille, #etat, #colis, #couleurs, #catsel") && $("#enreg")) ETAT.texteModifie = true; }
document.addEventListener("input", texteChange);
document.addEventListener("change", texteChange);
document.addEventListener("click", function (e) {
  var lien = e.target.closest && e.target.closest('a[href^="#"]');
  if (lien && resteAEnregistrer() && !confirm(L("Tu as des changements pas encore enregistrés sur cette page. Quitter sans les garder ?", "You have unsaved changes on this page. Leave without keeping them?"))) { e.preventDefault(); e.stopPropagation(); }
}, true);
window.addEventListener("beforeunload", function (e) { if (resteAEnregistrer()) { e.preventDefault(); e.returnValue = ""; } });
$("#langue").onclick = changerLangue;
$("#theme").onclick = changerTheme;
majBoutons();
// l'extension s'annonce juste après le chargement : on attend un instant
setTimeout(demarrer, 150);
setInterval(relancerLectures, 30000);
// L'alerte et les compteurs du menu suivent, même sur une page laissée ouverte
setInterval(function () {
  if (!ETAT.role || document.hidden && ETAT.role !== "admin") return;
  rafraichirEtat().then(function () { var p = lireHash().page; rendreMenu({ article: "articles", extension: "reglages" }[p] || p); }).catch(function () { /* site qui redémarre */ });
}, 60000);
