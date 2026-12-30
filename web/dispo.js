/* Vinted Auto : onglet « Stock » (Ethan seul) : les articles en ligne sur Vinted épuisés ou plus chers sur Shein ou Temu. */
"use strict";

function pageDispo() {
  var minuteur = null, NOMS = { shein: "Shein", temu: "Temu" };
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Stock Shein et Temu", "Shein and Temu stock") + '</h1><p class="sous-titre">' +
    L("Tes articles en ligne sur Vinted que tu ne pourrais plus acheter au même prix. Rien n'est retiré tout seul, c'est toi qui décides.", "Your live Vinted items you could no longer buy at the same price. Nothing is removed automatically, you decide.") +
    '</p></div></div><div id="di"><p class="vide">…</p></div>';

  function charger() {
    clearTimeout(minuteur);
    api("GET", "/api/dispo").then(function (r) {
      if (!$("#di")) return;
      if (!r.pret && !r.sans_cle) minuteur = setTimeout(function () { if ($("#di")) charger(); }, 5000);
      else if ((r.lignes || []).some(function (l) { return l.en_cours; })) minuteur = setTimeout(function () { if ($("#di")) charger(); }, 15000);
      var saisie = document.activeElement && document.activeElement.closest && document.activeElement.closest("#di input");
      if (!saisie) rendre(r);        // pas pendant qu'un prix est tapé
    }).catch(function (e) { if ($("#di")) $("#di").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }

  function rendre(r) {
    if (r.sans_cle) { $("#di").innerHTML = '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>"; return; }
    if (!r.pret) { $("#di").innerHTML = r.erreur ? '<div class="alerte rouge">' + esc(r.erreur) + "</div>" : '<div class="carte"><p>' + L("Lecture de tes annonces en ligne dans Scalency…", "Reading your live listings from Scalency…") + "</p></div>"; return; }
    var h = "", baisses = r.lignes.filter(function (l) { return l.etat === "baisse"; }), alertes = r.lignes.filter(function (l) { return l.etat !== "baisse"; });
    ["shein", "temu"].forEach(function (b) {
      if (!r.bloque[b]) return;
      h += '<div class="alerte orange">' + NOMS[b] + L(" demande une vérification : sa lecture est en pause jusqu'à ", " is asking for a verification: its reading is paused until ") + heure(r.bloque[b]) +
        ". " + L("Pour reprendre plus tôt, ouvre ", "To resume earlier, open ") + '<a href="' + (b === "temu" ? "https://www.temu.com/fr" : "https://fr.shein.com") + '" target="_blank" rel="noopener">' + NOMS[b] + "</a>" +
        (b === "temu" ? L(" et un article, résous le puzzle ou connecte-toi, puis ", " and an item, solve the puzzle or sign in, then ") : L(", résous-la, puis ", ", solve it, then ")) + '<a href="#" data-reprendre="' + b + '">' + L("reprends la lecture", "resume reading") + "</a>.</div>";
    });
    if (r.extension && r.temu_sans_extension) h += '<div class="alerte orange">' + L("Tes articles Temu ne sont pas suivis : il faut l'extension 3.14 dans le Chrome qui fait les tâches automatiques. ", "Your Temu items are not followed: extension 3.14 is needed in the Chrome doing the automatic tasks. ") + '<a href="#extension">' + L("La mettre à jour", "Update it") + "</a></div>";
    if (!r.extension && r.suivis) h += '<div class="alerte orange">' + L("La lecture attend un Chrome ouvert avec l'extension Vinted Auto. ", "Reading is waiting for an open Chrome with the Vinted Auto extension. ") + '<a href="#extension">' + L("Installer ou vérifier l'extension", "Install or check the extension") + "</a></div>";
    var debut = r.lus < r.suivis;
    var hausses = alertes.filter(function (l) { return l.a_changer && !l.en_cours; }), nb = hausses.reduce(function (s, l) { return s + l.a_changer; }, 0);
    if (hausses.length > 1) h += '<p><button class="principal" id="diTout">' + L("Appliquer les prix conseillés (", "Apply the advised prices (") + nb + L(" annonces)", " listings)") + "</button></p>";
    h += '<div class="carte">' + (alertes.length ? table(alertes) : '<p class="vide">' + (!r.suivis ? L("Aucun article Shein ou Temu en ligne à suivre.", "No live Shein or Temu item to follow.") : debut ? L("Aucun problème trouvé pour l'instant, la lecture continue.", "No problem found so far, reading goes on.") : L("Tout est disponible au même prix.", "Everything is available at the same price.")) + "</p>") + "</div>";
    if (baisses.length) h += '<details class="carte"><summary>' + L("Moins chers qu'avant", "Cheaper than before") + " (" + baisses.length + ")</summary>" + table(baisses) + "</details>";
    var remise = r.a_remettre || [], refus = remise.filter(function (x) { return x.etat === "echec"; })[0];
    if (remise.length) h += '<p class="aide">' + L("Republiées à leur ancien prix, le nouveau est en train d'être remis : ", "Reposted at their old price, the new one is being put back: ") + remise.length + "." + (refus ? " " + L("Dernier refus de Scalency : ", "Last Scalency refusal: ") + esc(refus.info) : "") + "</p>";
    var non = [];
    if (r.sans_lien) non.push(r.sans_lien + L(" annonce(s) sans lien Shein ou Temu connu", " listing(s) without a known Shein or Temu link"));
    h += '<p class="aide">' + L("Articles vérifiés ces 2 derniers jours : ", "Items checked in the last 2 days: ") + r.lus + " / " + r.suivis + "." +
      (r.masques ? " " + L("Alertes déjà vues : ", "Alerts already seen: ") + r.masques + "." : "") + (non.length ? " " + L("Pas vérifiées : ", "Not checked: ") + non.join(", ") + "." : "") + "</p>";
    $("#di").innerHTML = h;
    $$("#di [data-vu]").forEach(function (b) {
      b.onclick = function () {
        b.disabled = true;
        api("POST", "/api/dispo/vu", { cle: b.dataset.vu }).then(function () { charger(); pastille(); })
          .catch(function (e) { toast(e.message, 6000); charger(); });
      };
    });
    $$("#di [data-changer]").forEach(function (b) {
      var champ = b.parentNode.querySelector("input");
      b.onclick = function () { changer({ cle: b.dataset.changer, prix: champ.value }, b); };
      champ.onkeydown = function (e) { if (e.key === "Enter") b.click(); };
    });
    if ($("#diTout")) $("#diTout").onclick = function () {
      if (confirm(L("Passer ", "Change ") + nb + L(" annonce(s) à leur prix conseillé sur Vinted ?\nElles ne sont pas republiées.", " listing(s) to their advised price on Vinted?\nThey are not reposted."))) changer({ cles: hausses.map(function (l) { return l.cle; }) }, this);
    };
    $$("#di [data-reprendre]").forEach(function (a) { a.onclick = function (e) {
      e.preventDefault();
      api("POST", "/api/dispo/reprendre", { boutique: a.dataset.reprendre }).then(function () { toast(L("La lecture reprend.", "Reading resumes.")); charger(); }).catch(function (er) { toast(er.message, 6000); });
    }; });
  }

  function changer(corps, bouton) {
    bouton.disabled = true;
    api("POST", "/api/dispo/prix", corps).then(function (r) {
      toast(r.nombre + L(" changement(s) de prix demandé(s) : Scalency les fait dans quelques minutes.", " price change(s) requested: Scalency makes them within a few minutes."), 6000);
      if (document.activeElement) document.activeElement.blur();
      charger(); pastille();
    }).catch(function (e) { toast(e.message, 7000); bouton.disabled = false; });
  }
  function pastille() { rafraichirEtat().then(function () { if (lireHash().page === "dispo") rendreMenu("dispo"); }); }

  function table(lignes) {
    return '<div class="tableau co-table"><table><thead><tr><th>' + L("Article", "Item") + "</th><th>" + L("Boutique", "Shop") + "</th><th>" + L("En ligne sur", "Live on") + "</th><th></th></tr></thead><tbody>" + lignes.map(ligne).join("") + "</tbody></table></div>";
  }
  function etat(l) {
    if (l.etat === "epuise") return '<b class="erreur">' + L("Épuisé", "Sold out") + "</b>";
    if (l.etat === "variante") return '<b class="erreur">' + L("Variante épuisée", "Variant sold out") + "</b>";
    if (l.etat === "introuvable") return '<b class="erreur">' + L("Fiche introuvable", "Page not found") + "</b><div>" + L("à vérifier", "to check") + "</div>";
    return "<b" + (l.etat === "hausse" ? ' class="erreur"' : "") + ">" + euros(l.avant) + " → " + euros(l.apres) + "</b>" +
      "<div>" + L("prix de vente conseillé : ", "advised selling price: ") + euros(l.conseille) + "</div>";
  }
  function suivi(c) {
    if (!c) return "";
    if (c.etat === "echec") return '<div class="erreur">' + L("prix pas changé : ", "price not changed: ") + esc(c.info) + "</div>";
    return '<div class="aide" title="' + esc(c.info) + '">' + (c.etat === "fait" ? L("changé : ", "changed: ") : L("en cours : ", "in progress: ")) + euros(c.prix) + "</div>";
  }
  function action(l) {
    if (l.etat !== "hausse" && l.etat !== "baisse") return "";
    if (l.en_cours) return "";
    if (!l.a_changer) return '<div class="aide">' + (l.etat === "hausse" ? L("ta marge tient déjà", "your margin still holds") : L("déjà à ce prix ou moins", "already at this price or less")) + "</div>";
    return '<div class="di-prix"><input data-prix inputmode="decimal" aria-label="' + L("Nouveau prix", "New price") + '" value="' + l.conseille.toFixed(2).replace(".", LANGUE === "en" ? "." : ",") + '"> € <button class="petit principal" data-changer="' + esc(l.cle) + '">' + L("Changer le prix", "Change the price") + "</button></div>";
  }
  function ligne(l) {
    var info = [l.variante ? L("variante ", "variant ") + esc(l.variante) : "", l.lu ? L("lu ", "read ") + ilYa(Date.now() / 1000 - l.lu) : "", '<a href="' + esc(l.fiche) + '" target="_blank" rel="noopener">' + NOMS[l.boutique] + "</a>"];
    return '<tr><td><div class="co-article">' + (/^https:\/\//.test(l.photo || "") ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div><div class="t">' + esc(l.titre) + '</div><div class="m">' + info.filter(Boolean).join(" · ") + "</div></div></div></td>" +
      '<td data-l="' + NOMS[l.boutique] + '">' + etat(l) + '</td><td data-l="' + L("En ligne sur", "Live on") + '">' + l.annonces.map(function (a) {
        // Annonce Vinted Auto : sa page permet de changer le prix ou de la supprimer. Sinon, l'annonce sur Vinted.
        var nom = esc(a.compte) + " · " + euros(a.prix).replace(/\s/g, "\u00a0");
        return "<div>" + (a.annonce_id ? '<a href="#article/' + a.annonce_id + '">' + nom + "</a>" : /^\d+$/.test(a.vinted_id) ? '<a href="https://www.vinted.fr/items/' + a.vinted_id + '" target="_blank" rel="noopener">' + nom + "</a>" : nom) + suivi(a.changement) + "</div>";
      }).join("") + '</td><td class="n">' + action(l) + '<button class="petit" data-vu="' + esc(l.cle) + '">' + L("Vu", "Seen") + "</button></td></tr>";
  }
  ETAT.minuteur = setInterval(charger, 120000);
  charger();
}
