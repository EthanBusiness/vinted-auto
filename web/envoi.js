/* Vinted Auto : onglet « Envoi » (Ethan seul) : les colis qui peuvent partir, leurs bordereaux dans l'ordre, et la session d'envoi. */
"use strict";

var ENVOI = { sans: {}, deplies: {}, enSession: false, position: 0 };

function pageEnvoi() {
  var minuteur = null, donnees = null, occupe = false, ecritures = 0, affiche = "";
  document.removeEventListener("keydown", ENVOI.touches);
  ENVOI.touches = touches;
  document.addEventListener("keydown", touches);
  $("#page").innerHTML = '<div id="en"><p class="vide">…</p></div>';

  function attendre(ms) { clearTimeout(minuteur); minuteur = setTimeout(function () { if ($("#en")) charger(); }, ms || 3000); }
  function charger(relire) {
    var avant = ecritures;
    return api("GET", "/api/envoi" + (relire ? "?relire=1" : "")).then(function (r) {
      if (!$("#en")) return;
      if (avant !== ecritures) { attendre(500); return; }      // demandé avant un « colis fait » : déjà périmé
      if (ENVOI.enSession && donnees && donnees.session && (!r.session || r.session.id !== donnees.session.id)) {
        ENVOI.enSession = false;
        toast(L("De nouveaux bordereaux ont été préparés : la session a changé.", "New labels were prepared: the session has changed."), 7000);
      }
      donnees = r;
      if (r.pret && ETAT.etat && ETAT.etat.envoi && ETAT.etat.envoi.prets !== r.prets.length) rafraichirEtat().then(function () { if (lireHash().page === "envoi") rendreMenu("envoi"); }).catch(function () { /* au prochain passage */ });
      if (r.lot.en_cours) attendre(1200);
      else if (r.en_cours || r.achats.en_cours) attendre(4000);
      if (occupe) return;
      if (ENVOI.enSession && r.session) { if (JSON.stringify(r.session) !== affiche) rendreSession(); } else { ENVOI.enSession = false; rendre(); }
    }).catch(function (e) { if ($("#en") && !donnees) $("#en").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }
  function envoyer(chemin, corps, dit) {
    return api("POST", chemin, corps).then(function (r) { if (dit) toast(dit === true ? r.message : dit, 5000); return charger(); }).catch(function (e) { toast(e.message, 7000); });
  }

  // ---------------------------------------------------------- la liste
  function choisis() { return donnees.prets.filter(function (c) { return c.bordereau && !ENVOI.sans[c.commande]; }); }
  function limite(c) {
    var h = '<span class="' + (c.urgent ? "en-tard" : "") + '">';
    if (c.cas === 3) h += L("Date inconnue", "Unknown date");
    else h += paris(c.limite_vraie) + ' <small style="white-space:nowrap">(' + restant(c.limite_vraie) + ")</small>";
    h += '</span><div class="en-badges">' +
      (c.cas === 3 ? badge("rouge", L("À vérifier dans Vinted", "Check in Vinted"), L("La date de Scalency est passée et rien ne dit si « J'ai expédié » a été cliqué : ouvre la vente dans Vinted.", "Scalency's date has passed and nothing says whether “Shipped” was clicked: open the sale in Vinted.")) :
        c.cas === 1 ? badge("orange", L("Dernière étape", "Last step"), L("« J'ai expédié » est déjà cliqué : il reste ce délai pour déposer le colis.", "“Shipped” is already clicked: this is the time left to drop the parcel.")) :
          badge("gris", L("Estimée", "Estimated"), L("Scalency cliquera « J'ai expédié » 12 h avant sa date, puis Vinted laisse 4 jours de semaine.", "Scalency will click “Shipped” 12 h before its date, then Vinted gives 4 weekdays."))) +
      (c.prolongee ? badge("bleu", L("Prolongée", "Extended"), L("L'acheteur a accepté la prolongation.", "The buyer accepted the extension.")) : "") + "</div>";
    if (c.annulation) h += '<div class="m">' + L("Annulée par Scalency : ", "Cancelled by Scalency: ") + paris(c.annulation) + "</div>";
    else if (c.probable) h += '<div class="m">' + L("Si « J'ai expédié » est cliqué : ", "If “Shipped” was clicked: ") + paris(c.probable) + "</div>";
    return h + '<div class="m">' + L("Date Scalency : ", "Scalency date: ") + (c.limite ? paris(c.limite) : "–") + "</div>";
  }
  function paris(d) { return new Date(d).toLocaleString(loc(), { timeZone: "Europe/Paris", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); }
  function restant(d) {
    var h = Math.floor((new Date(d) - Date.now()) / 3600000), j = Math.floor(h / 24);
    if (h < 0) return L("dépassée", "passed");
    return L("dans ", "in ") + (j ? j + L(" j ", " d ") : "") + (h % 24) + " h";
  }
  function badge(couleur, nom, aide) { return '<span class="en-badge ' + couleur + '" title="' + esc(aide) + '">' + nom + "</span>"; }
  function image(u) { return /^https:\/\//.test(u || "") ? '<img src="' + esc(u) + '" loading="lazy" referrerpolicy="no-referrer" alt="">' : '<div class="vignette"></div>'; }
  function article(c) {
    return "<td>" + c.articles.map(function (a) {
      return '<div class="co-article">' + image(a.photo_vinted) + image(a.photo_shein) + '<div><div class="t">' + esc(a.titre) + '</div><div class="m">' +
        [a.variante, a.sku, c.compte].filter(Boolean).map(esc).join(" · ") + "</div>" + (a.confirmer ? '<div class="en-badges">' + badge("orange", L("À confirmer", "To confirm"), L("Vente sans SKU : article retrouvé par le produit ou le titre.", "Sale without SKU: item matched by product or title.")) + "</div>" : "") + "</div></div>";
    }).join("") + "</td>";
  }
  function bouton(c, etat, nom) { return '<button class="petit" data-choix="' + etat + '" data-c="' + esc(c.commande) + '">' + nom + "</button>"; }
  function emballe(c) { return '<button class="petit" data-emballe="' + esc(c.commande) + '" title="' + L("Colis fait sans passer par la session : il quitte la liste", "Parcel packed outside the session: it leaves the list") + '">' + L("Déjà emballé", "Already packed") + "</button> "; }
  function transaction(c) { return '<td data-l="' + L("Transaction", "Transaction") + '" class="en-no">' + esc(c.transaction || "–") + "</td>"; }
  function tdLimite(c) { return '<td data-l="' + L("À déposer avant", "Drop off before") + '">' + limite(c) + "</td>"; }
  function table(tetes, lignes) {
    return '<div class="tableau co-table ac-table en-table"><table><thead><tr>' + tetes.map(function (t) { return "<th>" + t + "</th>"; }).join("") + "</tr></thead><tbody>" + lignes.join("") + "</tbody></table></div>";
  }
  function replie(nom, liste, titre, aide, action) {
    if (!liste.length) return "";
    return '<details class="carte" data-replie="' + nom + '"' + (ENVOI.deplies[nom] ? " open" : "") + "><summary>" + titre + " (" + liste.length + ')</summary><p class="aide">' + aide + "</p>" +
      table([L("Article", "Item"), L("Transaction", "Transaction"), L("À déposer avant", "Drop off before"), ""], liste.map(function (c) { return "<tr>" + article(c) + transaction(c) + tdLimite(c) + '<td class="n">' + action(c) + "</td></tr>"; })) + "</details>";
  }

  function rendre() {
    var r = donnees, h = '<div class="entete"><div class="etire"><h1>' + L("Envoi", "Shipping") + '</h1><p class="sous-titre">' +
      L("Les articles vendus que Shein ou Temu t'a livrés et que tu n'as pas encore envoyés, le plus urgent d'abord.", "Sold items Shein or Temu has delivered to you and you haven't shipped yet, most urgent first.") + "</p></div></div>";
    if (r.sans_cle) { $("#en").innerHTML = h + '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>"; return; }
    if (r.erreur) h += '<div class="alerte rouge">' + esc(r.erreur) + ' <a href="#" data-relire>' + L("Réessayer", "Try again") + "</a></div>";
    if (!r.pret) {
      $("#en").innerHTML = h + (r.erreur ? "" : '<div class="carte"><p>' + L("Lecture de tes ventes dans Scalency…", "Reading your sales from Scalency…") + "</p></div>");
      if (!r.erreur) attendre();
      brancher(); return;
    }
    if (r.achats.en_cours) h += '<div class="alerte bleu">' + L("Lecture de tes commandes " + r.achats.boutique + "… ", "Reading your " + r.achats.boutique + " orders… ") + (r.achats.total ? r.achats.faites + " / " + r.achats.total : "") + "</div>";
    else if (r.achats.erreur) h += '<div class="alerte rouge">' + esc(r.achats.erreur) + (pcAutre() ? " " + L("À faire sur le PC des tâches automatiques.", "Do this on the PC for automatic tasks.") : "") + "</div>";
    if (r.achats.jamais.length) h += '<div class="alerte orange">' + L("Tes commandes " + r.achats.jamais.join(" et ") + " n'ont pas encore été lues : on ne sait pas ce qui est arrivé. Lance la lecture avec le lien en bas de page.", "Your " + r.achats.jamais.join(" and ") + " orders haven't been read yet, so we don't know what has arrived. Start reading with the link at the bottom.") + "</div>";
    if (!r.etapes.a_jour || r.etapes.erreur) {
      var vx = versionExtension(), vieille = !vx[0] || vx[0] < 3 || (vx[0] === 3 && (vx[1] || 0) < 12);
      h += '<div class="alerte orange">' + (r.etapes.a_jour ? "" : L("« J'ai expédié » n'est pas lu dans Scalency : les dates limites sont moins sûres. ", "“Shipped” isn't being read from Scalency: deadlines are less reliable. ")) +
        (r.etapes.erreur ? esc(r.etapes.erreur) + " " : "") + (pcAutre() ? L("À faire sur le PC des tâches automatiques. ", "Do this on the PC for automatic tasks. ") : "") +
        (vieille ? '<a href="#extension">' + L("Mets l'extension à jour (3.12)", "Update the extension (3.12)") + "</a>" : '<a href="https://app.scalencyai.com/" target="_blank" rel="noopener">' + L("Ouvrir Scalency", "Open Scalency") + '</a> · <a href="#" id="enEtapes">' + L("Lire maintenant", "Read now") + "</a>") + "</div>";
    }
    if (r.lot.erreur) h += '<div class="alerte rouge">' + esc(r.lot.erreur) + "</div>";

    var s = r.session;
    if (r.lot.en_cours) h += '<div class="alerte bleu">' + L("Préparation des bordereaux… ", "Preparing the labels… ") + r.lot.faits + " / " + r.lot.total + "</div>";
    else if (s) h += carteLot(s);

    var n = choisis().length, sansB = r.prets.filter(function (c) { return !c.bordereau; }).length;
    h += '<div class="carte"><div class="en-lot"><div><h2>' + r.prets.length + L(" colis à envoyer", " parcel(s) to ship") + '</h2><p class="aide" style="margin:0">' +
      (sansB ? sansB + L(" sans bordereau pour l'instant. ", " without a label yet. ") : "") + L("Les bordereaux sortiront dans l'ordre de cette liste.", "Labels will come out in the order of this list.") + '</p></div><div class="ligne">' +
      '<button id="enPreparer" class="' + (s && !termine(s) ? "" : "principal") + '"' + (n && !r.lot.en_cours ? "" : " disabled") + ">" + L("Préparer ", "Prepare ") + n + L(" bordereau(x)", " label(s)") + "</button></div></div>";
    h += r.prets.length ? table(["", L("Article (Vinted, achat)", "Item (Vinted, purchase)"), L("Transaction", "Transaction"), L("À déposer avant", "Drop off before"), L("Transporteur", "Carrier"), ""], r.prets.map(function (c) {
      return "<tr><td>" + (c.bordereau ? '<input type="checkbox" data-coche="' + esc(c.commande) + '" aria-label="' + L("Imprimer ce bordereau", "Print this label") + '"' + (ENVOI.sans[c.commande] ? "" : " checked") + ">" : "") + "</td>" + article(c) + transaction(c) + tdLimite(c) +
        '<td data-l="' + L("Transporteur", "Carrier") + '">' + esc(c.transporteur || "–") + "</td>" +
        '<td class="n">' + (c.bordereau ? "" : '<button class="petit" data-demander="' + esc(c.commande) + '">' + L("Obtenir le bordereau", "Get the label") + "</button> ") + emballe(c) + bouton(c, "pas", L("Je ne l'ai pas", "I don't have it")) + "</td></tr>";
    })) : '<p class="vide">' + L("Aucun colis à envoyer : rien de livré n'attend.", "Nothing to ship: no delivered item is waiting.") + "</p>";
    h += "</div>";

    if (r.manquants.length) h += '<div class="carte"><h2>' + L("Ventes qui restent sans article", "Sales left without an item") + " (" + r.manquants.length + ')</h2><p class="aide">' +
      L("Il n'est pas arrivé assez d'exemplaires pour ces ventes, ou leur annulation approche. Les articles reçus sont allés aux ventes plus urgentes.", "Not enough units have arrived for these sales, or their cancellation is near. Received items went to more urgent sales.") + "</p>" +
      table([L("Article", "Item"), L("Transaction", "Transaction"), L("À déposer avant", "Drop off before"), L("Reçus", "Received")], r.manquants.map(function (c) {
        return "<tr>" + article(c) + transaction(c) + tdLimite(c) + '<td data-l="' + L("Reçus pour d'autres ventes", "Received for other sales") + '">' + c.articles.map(function (a) { return a.recus; }).join(" / ") + "</td></tr>";
      })) + "</div>";

    var jai = function (c) { return emballe(c) + bouton(c, "ai", L("Je l'ai", "I have it")); };
    h += replie("douteux", r.douteux, L("À vérifier dans ton stock", "Check your stock"), L("Un achat livré correspond, mais il date d'avant la vente (peut-être déjà parti chez un autre acheteur), ou la vente n'a pas de SKU et l'article est « à confirmer ».", "A delivered purchase matches, but it's older than the sale (it may already have gone to another buyer), or the sale has no SKU and the item is “to confirm”."), jai);
    h += replie("en_route", r.en_route, L("En route : acheté, pas encore livré", "On the way: bought, not delivered yet"), L("Ils passeront tout seuls dans la liste du haut quand ils seront livrés.", "They'll move to the list above by themselves once they are delivered."), jai);
    h += replie("inconnus", r.inconnus, L("Aucun achat trouvé", "No purchase found"), L("Pas encore achetés, ou achetés ailleurs. Tu as l'article chez toi : clique sur « Je l'ai ». Tu peux aussi choisir son achat dans Comptabilité, il passera en haut une fois livré.", "Not bought yet, or bought elsewhere. You have the item at home: click “I have it”. You can also pick its Shein purchase in Accounting, it will move up once delivered."),
      function (c) { return c.articles.some(function (a) { return a.choix === "pas"; }) ? emballe(c) + bouton(c, "", L("Annuler « je ne l'ai pas »", "Undo “I don't have it”")) : jai(c); });
    h += replie("bannis", r.bannis, L("Comptes bloqués : écartées", "Blocked accounts: left out"), L("Ces ventes sont sur un compte que Scalency dit bloqué : elles ne prennent pas d'article.", "These sales are on an account Scalency reports as blocked: they don't take any item."), function () { return ""; });
    h += replie("faits", r.faits, L("Colis faits, pas encore partis", "Parcels packed, not gone yet"), L("Ils disparaissent quand Scalency voit le colis chez le transporteur.", "They disappear once Scalency sees the parcel with the carrier."), function (c) { return '<button class="petit" data-refaire="' + esc(c.commande) + '">' + L("Remettre à envoyer", "Put back") + "</button>"; });
    h += '<p class="aide">' + L("Ventes lues ", "Sales read ") + ilYa(r.age) + (r.achats.finie_le ? L(", commandes lues ", ", orders read ") + ilYa(Date.now() / 1000 - r.achats.finie_le) : "") +
      '. <a href="#" id="enShein">' + L("Relire mes commandes maintenant", "Read my orders now") + "</a></p>";
    $("#en").innerHTML = h;
    brancher();
  }
  function termine(s) { return s.colis.every(function (c) { return s.etats[c.commande]; }); }
  function carteLot(s) {
    var traites = s.colis.filter(function (c) { return s.etats[c.commande]; }).length, quand = new Date(s.id).toLocaleString(loc(), { weekday: "long", hour: "2-digit", minute: "2-digit" });
    return '<div class="carte"><div class="en-lot"><div><h2>' + s.colis.length + L(" bordereaux prêts", " labels ready") + '</h2><p class="aide" style="margin:0">' + L("Préparés ", "Prepared ") + quand + ". " + traites + " / " + s.colis.length + L(" colis traités.", " parcels handled.") + '</p></div><div class="ligne">' +
      (s.pdf ? '<a class="bouton" href="/api/envoi/bordereaux.pdf" target="_blank" rel="noopener">' + L("1. Ouvrir et imprimer", "1. Open and print") + "</a>" : "") +
      (termine(s) ? "" : '<button id="enSession" class="principal">' + (traites ? L("2. Reprendre la session", "2. Resume the session") : L("2. Commencer la session d'envoi", "2. Start the shipping session")) + "</button>") + "</div></div>" +
      (s.rates.length ? '<div class="alerte orange" style="margin:14px 0 0">' + L("Pas dans ce lot, le bordereau n'a pas pu être récupéré :", "Not in this batch, the label couldn't be fetched:") + "<br>" + s.rates.map(function (x) { return esc(x.titre + " (" + x.transaction + ") : " + x.raison); }).join("<br>") + "</div>" : "") + "</div>";
  }

  function lireShein(e) { demander(e, "achats", L("Lecture de tes commandes…", "Reading your orders…")); }
  function demander(e, type, dit) {
    e.preventDefault();
    if (!extensionPresente()) { toast(L("Ouvre cette page dans le Chrome qui a l'extension et où tu es connecté à Shein et à Scalency.", "Open this page in the Chrome that has the extension and is signed in to Shein and Scalency."), 6000); return; }
    var partir = function () { window.postMessage({ source: "vinted-auto-site", type: type }, location.origin); toast(dit); attendre(type === "scalency" ? 6000 : 3000); };
    if (ETAT.etat && ETAT.etat.local) return partir();
    api("GET", "/api/jeton-extension").then(function (r) {
      window.postMessage({ source: "vinted-auto-site", type: "jeton", jeton: r.jeton }, location.origin);
      setTimeout(partir, 500);
    }).catch(function (er) { toast(er.message, 6000); });
  }
  function brancher() {
    $$("[data-relire]").forEach(function (a) { a.onclick = function (e) { e.preventDefault(); charger(true); attendre(); }; });
    if ($("#enShein")) $("#enShein").onclick = lireShein;
    if ($("#enEtapes")) $("#enEtapes").onclick = function (e) { demander(e, "scalency", L("Lecture de tes ventes dans Scalency…", "Reading your sales in Scalency…")); };
    if ($("#enPreparer")) {
      $("#enPreparer").onclick = function () {
        var s = donnees.session;
        if (s && !termine(s) && !window.confirm(L("Le lot précédent n'est pas terminé. Le remplacer par de nouveaux bordereaux ?", "The previous batch isn't finished. Replace it with new labels?"))) return;
        this.disabled = true;
        envoyer("/api/envoi/bordereaux", { commandes: choisis().map(function (c) { return c.commande; }) });
      };
    }
    if ($("#enSession")) $("#enSession").onclick = commencer;
    $$("#en [data-replie]").forEach(function (d) { d.ontoggle = function () { ENVOI.deplies[d.dataset.replie] = d.open; }; });
    $$("#en [data-coche]").forEach(function (c) { c.onchange = function () { if (c.checked) delete ENVOI.sans[c.dataset.coche]; else ENVOI.sans[c.dataset.coche] = 1; rendre(); }; });
    $$("#en [data-choix]").forEach(function (b) { b.onclick = function () { b.disabled = true; envoyer("/api/envoi/choix", { commande: b.dataset.c, etat: b.dataset.choix }); }; });
    $$("#en [data-demander]").forEach(function (b) { b.onclick = function () { b.disabled = true; envoyer("/api/envoi/demander", { commande: b.dataset.demander }, true); }; });
    $$("#en [data-emballe]").forEach(function (b) { b.onclick = function () { b.disabled = true; envoyer("/api/envoi/fait", { commande: b.dataset.emballe, etat: "fait" }); }; });
    $$("#en [data-refaire]").forEach(function (b) { b.onclick = function () { b.disabled = true; envoyer("/api/envoi/fait", { commande: b.dataset.refaire, etat: "" }); }; });
  }

  // ---------------------------------------------------------- la session : un colis à l'écran
  function commencer() {
    var s = donnees.session;
    ENVOI.position = 0;
    while (ENVOI.position < s.colis.length && s.etats[s.colis[ENVOI.position].commande]) ENVOI.position++;
    ENVOI.enSession = true;
    api("POST", "/api/compta/actualiser", {}).then(function () { attendre(5000); }).catch(function () { /* la session marche quand même */ });      // une vente annulée depuis l'impression sera signalée
    rendreSession();
    window.scrollTo(0, 0);
  }
  function quitter() { ENVOI.enSession = false; charger(); window.scrollTo(0, 0); }
  function rendreSession() {
    var s = donnees.session, n = s.colis.length, i = ENVOI.position, c = s.colis[i], h = '<div class="en-session">';
    affiche = JSON.stringify(s);
    if (!c) {
      var cote = s.colis.filter(function (x) { return s.etats[x.commande] === "cote"; }), faits = s.colis.filter(function (x) { return s.etats[x.commande] === "fait"; }).length;
      h += '<div class="carte"><h1>' + L("Session terminée", "Session finished") + "</h1><p>" + faits + " / " + n + L(" colis faits. Il ne reste qu'à les déposer.", " parcels packed. Now drop them off.") + "</p>" +
        (cote.length ? '<div class="alerte orange">' + L("Bordereaux mis de côté :", "Labels set aside:") + "<br>" + cote.map(function (x) { return esc(x.transaction) + " · " + esc(x.articles[0].titre); }).join("<br>") + "</div>" : "") +
        '<div class="en-actions"><button data-s="retour">' + L("← Colis précédent", "← Previous parcel") + '</button><button class="principal" data-s="quitter">' + L("Revenir à la liste", "Back to the list") + "</button></div></div></div>";
      $("#en").innerHTML = h; brancherSession(); return;
    }
    var t = c.transaction || "?", etat = s.etats[c.commande];
    h += '<div class="ligne"><b class="etire">' + L("Colis ", "Parcel ") + (i + 1) + L(" sur ", " of ") + n + '</b><button class="petit" data-s="quitter">' + L("Quitter la session", "Leave the session") + '</button></div><div class="en-barre"><i style="width:' + (100 * i / n) + '%"></i></div><div class="carte">';
    if (c.alerte === "annulee") h += '<div class="alerte rouge"><b>' + L("Vente annulée : n'envoie pas ce colis.", "Sale cancelled: don't ship this parcel.") + "</b> " + L("Mets son bordereau de côté.", "Set its label aside.") + "</div>";
    else if (c.alerte === "a_verifier") h += '<div class="alerte orange">' + L("Cette vente a un souci sur Vinted (suspendue ou en litige). Vérifie-la avant d'envoyer.", "This sale has an issue on Vinted (suspended or disputed). Check it before shipping.") + "</div>";
    else if (c.alerte === "envoyee") h += '<div class="alerte orange">' + L("Scalency voit déjà ce colis comme envoyé.", "Scalency already sees this parcel as shipped.") + "</div>";
    if (etat) h += '<div class="alerte bleu">' + (etat === "fait" ? L("Tu as déjà marqué ce colis comme fait.", "You already marked this parcel as packed.") : L("Tu as mis ce colis de côté.", "You set this parcel aside.")) + "</div>";
    h += '<div class="en-tete"><div class="en-ref en-grand etire"><div class="l">' + L("Numéro de transaction, écrit en bas du bordereau", "Transaction number, printed at the bottom of the label") + '</div><div class="v"><small>' + esc(t.slice(0, -4)) + "</small>" + esc(t.slice(-4)) + "</div></div>" +
      '<div class="en-ref"><div class="l">' + L("Transporteur", "Carrier") + '</div><div class="v">' + esc(c.transporteur || "–") + "</div></div></div>";
    if (c.articles.length > 1) h += '<div class="alerte orange" style="margin:16px 0 0"><b>' + c.articles.length + L(" articles dans ce colis.", " items in this parcel.") + "</b></div>";
    h += c.articles.map(function (a) {
      return '<div class="en-article"><figure>' + grande(a.photo_vinted) + "<figcaption>Vinted</figcaption></figure><figure>" + grande(a.photo_shein) + '<figcaption>' + esc(a.boutique || "Shein") + '</figcaption></figure><div><h2>' + esc(a.titre) + "</h2><dl>" +
        (a.sku ? "<dt>SKU</dt><dd>" + esc(a.sku) + "</dd>" : "") + (a.variante ? "<dt>" + L("Variante", "Variant") + "</dt><dd>" + esc(a.variante) + "</dd>" : "") +
        "<dt>" + L("Vendu par", "Sold by") + "</dt><dd>" + esc(c.compte) + (c.acheteur ? L(" à ", " to ") + esc(c.acheteur) : "") + "</dd>" +
        (a.commande_achat || a.commande_shein ? "<dt>" + L("Commande ", "Order ") + esc(a.boutique || "Shein") + "</dt><dd>" + esc(a.commande_achat || a.commande_shein) + "</dd>" : "") + "</dl></div></div>";
    }).join("");
    h += '<div class="en-actions"><button data-s="retour"' + (i ? "" : " disabled") + ">" + L("← Précédent", "← Previous") + '</button><button data-s="cote">' + L("Mettre de côté", "Set aside") + '</button><button class="principal gros" data-s="fait">' + L("Colis fait, suivant (Entrée)", "Packed, next (Enter)") + "</button></div></div></div>";
    $("#en").innerHTML = h;
    brancherSession();
    (s.colis[i + 1] ? s.colis[i + 1].articles : []).forEach(function (a) { if (a.photo_vinted) new Image().src = a.photo_vinted; });      // la photo suivante est déjà là
  }
  // Photo Shein en pleine taille ; si elle n'existe pas à cette adresse, la vignette de la commande
  function grande(u) {
    if (!/^https:\/\//.test(u || "")) return '<div class="vignette"></div>';
    return '<img src="' + esc(u.replace(/_thumbnail_\d+x\d*/, "").replace(/_square(?=\.\w+$)/, "").replace(/(ltwebstatic\.com\/.*)\.(webp|png|jpeg)$/i, "$1.jpg")) + '" data-mini="' + esc(u) + '" referrerpolicy="no-referrer" alt="">';
  }
  function brancherSession() {
    $$("#en [data-s]").forEach(function (b) { b.onclick = function () { agir(b.dataset.s); }; });
    $$("#en img[data-mini]").forEach(function (m) { m.onerror = function () { m.onerror = null; m.src = m.dataset.mini; }; });
  }
  function agir(quoi) {
    if (occupe) return;
    if (quoi === "quitter") return quitter();
    if (quoi === "retour") { if (ENVOI.position) { ENVOI.position--; rendreSession(); window.scrollTo(0, 0); } return; }
    var s = donnees.session, c = s.colis[ENVOI.position];
    if (!c) return;
    if (quoi === "fait" && c.alerte === "annulee") { toast(L("Vente annulée : mets ce bordereau de côté.", "Sale cancelled: set this label aside."), 5000); return; }
    occupe = true; ecritures++;      // le colis suivant ne s'affiche qu'une fois celui-ci bien enregistré
    api("POST", "/api/envoi/fait", { session: s.id, commande: c.commande, etat: quoi }).then(function (r) {
      occupe = false;
      s.etats = r.etats; donnees.session = s; ENVOI.position++;
      if (!$("#en") || !ENVOI.enSession) return;
      rendreSession(); window.scrollTo(0, 0);
    }).catch(function (e) { occupe = false; toast(e.message, 7000); });
  }
  function touches(e) {
    if (!$("#en")) { document.removeEventListener("keydown", touches); return; }
    if (!ENVOI.enSession || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return;      // e.repeat : touche restée enfoncée
    if (e.key === "Enter") { e.preventDefault(); if (donnees.session.colis[ENVOI.position]) agir("fait"); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); agir("retour"); }
  }
  ETAT.minuteur = setInterval(function () { charger(); }, 60000);
  charger();
}
