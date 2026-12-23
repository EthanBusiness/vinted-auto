/* Vinted Auto : onglet « Stock Shein » (Ethan seul) : les articles en ligne sur Vinted épuisés ou plus chers sur Shein. */
"use strict";

function pageDispo() {
  var minuteur = null;
  $("#page").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Stock Shein", "Shein stock") + '</h1><p class="sous-titre">' +
    L("Tes articles en ligne sur Vinted que tu ne pourrais plus acheter au même prix. Rien n'est retiré tout seul, c'est toi qui décides.", "Your live Vinted items you could no longer buy at the same price. Nothing is removed automatically, you decide.") +
    '</p></div></div><div id="di"><p class="vide">…</p></div>';

  function charger() {
    clearTimeout(minuteur);
    api("GET", "/api/dispo").then(function (r) {
      if (!$("#di")) return;
      if (!r.pret && !r.sans_cle) minuteur = setTimeout(function () { if ($("#di")) charger(); }, 5000);
      rendre(r);
    }).catch(function (e) { if ($("#di")) $("#di").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>"; });
  }

  function rendre(r) {
    if (r.sans_cle) { $("#di").innerHTML = '<div class="carte"><p>' + L("Remplis d'abord ta clé Scalency dans ", "First fill in your Scalency key in ") + '<a href="#reglages">' + L("Réglages", "Settings") + "</a>.</p></div>"; return; }
    if (!r.pret) { $("#di").innerHTML = r.erreur ? '<div class="alerte rouge">' + esc(r.erreur) + "</div>" : '<div class="carte"><p>' + L("Lecture de tes annonces en ligne dans Scalency…", "Reading your live listings from Scalency…") + "</p></div>"; return; }
    var h = "", baisses = r.lignes.filter(function (l) { return l.etat === "baisse"; }), alertes = r.lignes.filter(function (l) { return l.etat !== "baisse"; });
    if (r.bloque) h += '<div class="alerte orange">' + L("Shein demande une vérification : la lecture est en pause jusqu'à ", "Shein is asking for a verification: reading is paused until ") + heure(r.bloque) +
      ". " + L("Pour reprendre plus tôt, ouvre ", "To resume earlier, open ") + '<a href="https://fr.shein.com" target="_blank" rel="noopener">Shein</a>' + L(", résous-la, puis ", ", solve it, then ") + '<a href="#" id="diReprendre">' + L("reprends la lecture", "resume reading") + "</a>.</div>";
    else if (!r.extension && r.suivis) h += '<div class="alerte orange">' + L("La lecture attend un Chrome ouvert avec l'extension Vinted Auto. ", "Reading is waiting for an open Chrome with the Vinted Auto extension. ") + '<a href="#extension">' + L("Installer ou vérifier l'extension", "Install or check the extension") + "</a></div>";
    var debut = r.lus < r.suivis;
    h += '<div class="carte">' + (alertes.length ? table(alertes) : '<p class="vide">' + (!r.suivis ? L("Aucun article Shein en ligne à suivre.", "No live Shein item to follow.") : debut ? L("Aucun problème trouvé pour l'instant, la lecture continue.", "No problem found so far, reading goes on.") : L("Tout est disponible au même prix.", "Everything is available at the same price.")) + "</p>") + "</div>";
    if (baisses.length) h += '<details class="carte"><summary>' + L("Moins chers qu'avant", "Cheaper than before") + " (" + baisses.length + ")</summary>" + table(baisses) + "</details>";
    var non = [];
    if (r.par_boutique.sans_lien) non.push(r.par_boutique.sans_lien + L(" annonce(s) sans lien Shein connu", " listing(s) without a known Shein link"));
    if (r.par_boutique.temu) non.push(r.par_boutique.temu + L(" annonce(s) Temu", " Temu listing(s)"));
    h += '<p class="aide">' + L("Articles vérifiés ces 2 derniers jours : ", "Items checked in the last 2 days: ") + r.lus + " / " + r.suivis + "." +
      (r.masques ? " " + L("Alertes déjà vues : ", "Alerts already seen: ") + r.masques + "." : "") + (non.length ? " " + L("Pas vérifiées : ", "Not checked: ") + non.join(", ") + "." : "") + "</p>";
    $("#di").innerHTML = h;
    $$("#di [data-vu]").forEach(function (b) {
      b.onclick = function () {
        b.disabled = true;
        api("POST", "/api/dispo/vu", { cle: b.dataset.vu }).then(function () { charger(); rafraichirEtat().then(function () { if (lireHash().page === "dispo") rendreMenu("dispo"); }); })
          .catch(function (e) { toast(e.message, 6000); charger(); });
      };
    });
    if ($("#diReprendre")) $("#diReprendre").onclick = function (e) {
      e.preventDefault();
      api("POST", "/api/dispo/reprendre").then(function () { toast(L("La lecture reprend.", "Reading resumes.")); charger(); }).catch(function (er) { toast(er.message, 6000); });
    };
  }

  function table(lignes) {
    return '<div class="tableau co-table"><table><thead><tr><th>' + L("Article", "Item") + "</th><th>" + L("Sur Shein", "On Shein") + "</th><th>" + L("En ligne sur", "Live on") + "</th><th></th></tr></thead><tbody>" + lignes.map(ligne).join("") + "</tbody></table></div>";
  }
  function etat(l) {
    if (l.etat === "epuise") return '<b class="erreur">' + L("Épuisé", "Sold out") + "</b>";
    if (l.etat === "variante") return '<b class="erreur">' + L("Variante épuisée", "Variant sold out") + "</b>";
    if (l.etat === "introuvable") return '<b class="erreur">' + L("Fiche introuvable", "Page not found") + "</b><div>" + L("à vérifier", "to check") + "</div>";
    return "<b" + (l.etat === "hausse" ? ' class="erreur"' : "") + ">" + euros(l.avant) + " → " + euros(l.apres) + "</b>" +
      (l.conseille ? "<div>" + L("prix de vente conseillé : ", "advised selling price: ") + euros(l.conseille) + "</div>" : "");
  }
  function ligne(l) {
    var info = [l.variante ? L("variante ", "variant ") + esc(l.variante) : "", l.lu ? L("lu ", "read ") + ilYa(Date.now() / 1000 - l.lu) : "", '<a href="' + esc(l.shein) + '" target="_blank" rel="noopener">Shein</a>'];
    return '<tr><td><div class="co-article">' + (/^https:\/\//.test(l.photo || "") ? '<img src="' + esc(l.photo) + '" loading="lazy" referrerpolicy="no-referrer">' : '<div class="vignette"></div>') +
      '<div><div class="t">' + esc(l.titre) + '</div><div class="m">' + info.filter(Boolean).join(" · ") + "</div></div></div></td>" +
      '<td data-l="' + L("Sur Shein", "On Shein") + '">' + etat(l) + '</td><td data-l="' + L("En ligne sur", "Live on") + '">' + l.annonces.map(function (a) {
        // Annonce Vinted Auto : sa page permet de changer le prix ou de la supprimer. Sinon, l'annonce sur Vinted.
        var nom = esc(a.compte) + " · " + euros(a.prix);
        return "<div>" + (a.annonce_id ? '<a href="#article/' + a.annonce_id + '">' + nom + "</a>" : /^\d+$/.test(a.vinted_id) ? '<a href="https://www.vinted.fr/items/' + a.vinted_id + '" target="_blank" rel="noopener">' + nom + "</a>" : nom) + "</div>";
      }).join("") + '</td><td class="n"><button class="petit" data-vu="' + esc(l.cle) + '">' + L("Vu", "Seen") + "</button></td></tr>";
  }
  ETAT.minuteur = setInterval(charger, 120000);
  charger();
}
