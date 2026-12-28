/* Vinted Auto : onglet « Test agent » (Ethan seul) : donner un ordre au logiciel Agent Vinted du PC, et suivre ce qu'il fait. */
"use strict";

function pageAgent() {
  var minuteur = null, cle = "", affiche = "";
  var ETATS = {
    attente: [L("Envoyé", "Sent"), "en_file"], en_cours: [L("En cours", "Running"), "en_file"], fait: [L("Fait", "Done"), "publiee"],
    deja: [L("Déjà fait", "Already done"), "publiee"], echec: [L("Pas fait", "Not done"), "echec"], bloque: [L("Bloqué", "Blocked"), "echec"],
    incertain: [L("À vérifier", "To check"), "variante"], abandonne: [L("Abandonné", "Dropped"), ""]
  };
  $("#page").innerHTML = '<div id="ag"><p class="vide">…</p></div>';
  $("#ag").addEventListener("click", clic);
  charger();

  function charger() {
    clearTimeout(minuteur);
    return api("GET", "/api/agent").then(function (r) {
      if (!$("#ag")) return;
      var vue = JSON.stringify([r.lie, r.en_ligne, r.pc.pret, r.pc.raison, r.compte, r.ventes, r.lecture, r.erreur, r.ordres, cle]);
      if (vue !== affiche) { affiche = vue; rendre(r); }
      minuteur = setTimeout(charger, 2000);
    }).catch(function (e) {
      if (!$("#ag")) return;
      if (!affiche) $("#ag").innerHTML = '<p class="erreur">' + esc(e.message) + "</p>";
      if (ETAT.role) minuteur = setTimeout(charger, 5000);
    });
  }
  function envoyer(chemin, corps) { return api("POST", chemin, corps || {}).catch(function (e) { toast(e.message, 7000); }).then(function (r) { charger(); return r; }); }

  function clic(e) {
    var b = e.target.closest("button"); if (!b) return;
    if (b.id === "agCle") {
      if (b.dataset.lie && !confirm(L("Relier un autre PC ? Celui d'aujourd'hui sera coupé.", "Link another PC? The current one will be disconnected."))) return;
      envoyer("/api/agent/cle").then(function (r) { if (r) { cle = r.cle; charger(); } });
    }
    if (b.id === "agCopier") copier(cle, L("Clé", "Key"));
    if (b.id === "agDelier" && confirm(L("Couper la liaison avec le PC ?", "Disconnect the PC?"))) { cle = ""; envoyer("/api/agent/delier"); }
    if (b.dataset.annuler) envoyer("/api/agent/ordre/" + b.dataset.annuler + "/annuler");
    if (b.dataset.type) {
      if (b.dataset.type === "bordereau" && !confirm(L("Demander le vrai bordereau sur Vinted pour « ", "Request the real label on Vinted for “") + b.dataset.titre + L(" » ?", "”?"))) return;
      b.disabled = true;
      envoyer("/api/agent/ordre", { type: b.dataset.type, commande: b.dataset.commande }).then(function () { b.disabled = false; });
    }
  }

  function liaison(r) {
    var h = '<div class="carte"><div class="ligne"><h2 class="etire" style="margin:0">' + L("Ton PC", "Your PC") + '</h2><span class="badge b-' + (r.en_ligne ? "publiee" : "") + '">' +
      (r.en_ligne ? L("Connecté", "Connected") : r.lie ? L("Logiciel fermé", "App closed") : L("Pas encore relié", "Not linked yet")) + "</span></div>";
    if (r.lie) h += "<p>" + (r.en_ligne ? (r.pc.pret ? L("Prêt, sur le compte ", "Ready, on account ") + "<b>" + esc(r.compte) + "</b>." : '<span class="erreur">' + esc(r.pc.raison) + "</span>")
      : L("Ouvre le logiciel Agent Vinted sur ton PC et laisse-le ouvert.", "Open the Agent Vinted app on your PC and keep it open.")) + "</p>";
    else h += "<p>" + L("Installe le logiciel Agent Vinted sur ton PC, puis crée une clé et colle-la dedans.", "Install the Agent Vinted app on your PC, then create a key and paste it there.") + "</p>";
    if (cle && !r.en_ligne) h += '<div class="ligne"><input class="etire" style="flex:1 1 260px" readonly value="' + esc(cle) + '" aria-label="' + L("Clé de liaison", "Link key") + '"><button class="principal" id="agCopier">' + L("Copier la clé", "Copy key") + '</button></div><p class="aide">' +
      L("Valable 10 minutes, une seule fois. Ne la donne à personne.", "Valid for 10 minutes, once. Don't share it.") + "</p>";
    else h += '<div class="ligne"><button class="' + (r.lie ? "petit fantome" : "principal") + '" id="agCle"' + (r.lie ? ' data-lie="1"' : "") + ">" + (r.lie ? L("Relier un autre PC", "Link another PC") : L("Créer une clé de liaison", "Create a link key")) + "</button>" +
      (r.lie ? '<button class="petit danger fantome" id="agDelier">' + L("Couper la liaison", "Disconnect") + "</button>" : "") + "</div>";
    return h + "</div>";
  }
  function ventes(r) {
    if (!r.compte) return "";
    var occupe = r.ordres.some(function (o) { return o.etat === "attente" || o.etat === "en_cours"; }), non = !r.en_ligne || !r.pc.pret || occupe ? " disabled" : "";
    var h = '<div class="carte"><h2 style="margin-top:0">' + L("Demander un bordereau d'envoi", "Request a shipping label") + "</h2><p>" +
      L("Ventes de ", "Sales of ") + "<b>" + esc(r.compte) + "</b>" + L(" sans bordereau. « Vérifier » ouvre seulement la conversation dans Brave et te dit ce que l'agent voit. « Demander » fait la vraie demande sur Vinted.",
        " without a label. “Check” only opens the conversation in Brave and tells you what the agent sees. “Request” makes the real request on Vinted.") + "</p>";
    if (r.erreur) h += '<p class="erreur">' + esc(r.erreur) + "</p>";
    if (!r.ventes) return h + '<p class="vide">' + (r.erreur ? "" : L("Lecture des ventes…", "Reading sales…")) + "</p></div>";
    if (!r.ventes.length) return h + '<p class="vide">' + L("Aucune vente sans bordereau.", "No sale without a label.") + "</p></div>";
    return h + '<div class="tableau"><table><thead><tr><th>' + L("Article", "Item") + "</th><th>" + L("Acheteur", "Buyer") + "</th><th>" + L("À envoyer avant", "Ship before") + "</th><th></th></tr></thead><tbody>" +
      r.ventes.map(function (v) {
        var b = ' data-commande="' + esc(v.commande) + '" data-titre="' + esc(v.titre) + '"' + non;
        return "<tr><td>" + esc(v.titre) + (v.articles > 1 ? " (" + v.articles + ")" : "") + '<div class="aide">' + esc(v.transporteur) + "</div></td><td>" + esc(v.acheteur) + "</td><td>" +
          (v.limite ? new Date(v.limite).toLocaleDateString(loc(), { weekday: "short", day: "numeric", month: "short" }) : "–") + '</td><td class="n"><button class="petit" data-type="verifier"' + b + ">" + L("Vérifier", "Check") +
          '</button> <button class="petit principal" data-type="bordereau"' + b + ">" + L("Demander", "Request") + "</button></td></tr>";
      }).join("") + "</tbody></table></div></div>";
  }
  function ordres(r) {
    if (!r.ordres.length) return "";
    return '<div class="carte"><h2 style="margin-top:0">' + L("Ordres envoyés", "Orders sent") + '</h2><div class="tableau"><table><tbody>' + r.ordres.map(function (o) {
      var e = ETATS[o.etat] || [o.etat, ""];
      return "<tr><td>" + heure(o.cree) + '</td><td><span class="badge b-' + e[1] + '">' + esc(e[0]) + "</span></td><td><b>" + (o.type === "recherche" ? L("Recherche", "Research") : o.type === "bordereau" ? L("Bordereau", "Label") : L("Vérification", "Check")) + "</b> · " + esc(o.titre) +
        '<div style="white-space:pre-wrap">' + esc(o.message) + '</div></td><td class="n">' + (o.etat === "attente" ? '<button class="petit" data-annuler="' + o.id + '">' + L("Annuler", "Cancel") + "</button>" : "") + "</td></tr>";
    }).join("") + "</tbody></table></div></div>";
  }
  function rendre(r) {
    $("#ag").innerHTML = '<div class="entete"><div class="etire"><h1>' + L("Test agent", "Agent test") + '</h1><p class="sous-titre">' +
      L("Tu donnes un ordre ici, l'agent l'exécute sur ton PC, dans Brave.", "You give an order here; the agent runs it on your PC, in Brave.") + "</p></div></div>" + liaison(r) + ordres(r) + ventes(r);
  }
}
