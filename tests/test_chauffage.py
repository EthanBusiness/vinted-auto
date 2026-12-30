"""Mode chauffage : limite par jour, départs des jours suivants, redémarrage, pannes, jamais deux envois.
Faux Scalency (aucune requête vers le vrai site) ; l'heure est avancée par le test.

Lancement : python tests/test_chauffage.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402


class Faux(faux_services.H):
    """Comme le vrai Scalency : liste les demandes actives ; « avancer » = le navigateur du compte les publie."""
    def do_GET(self):
        if "/jobs" in self.path and "scope=active" in self.path:
            actives = [j for j in faux_services.JOBS.values() if j["status"] == "queued"]
            return self.rep(200, {"data": actives, "has_more": False, "next_cursor": None})
        if "/jobs?" in self.path and "ids=" not in self.path:              # suppressions faites : aucune ici
            return self.rep(200, {"data": [], "has_more": False, "next_cursor": None})
        if "/jobs?" in self.path:
            ids = self.path.split("ids=")[1].split("&")[0].replace("%2C", ",").split(",")
            return self.rep(200, {"data": [faux_services.JOBS[int(i)] for i in ids if int(i) in faux_services.JOBS],
                                  "has_more": False, "next_cursor": None})
        return super().do_GET()


serveur = ThreadingHTTPServer(("127.0.0.1", 0), Faux)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-chauffe-"),
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{serveur.server_address[1]}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, chauffage, db, scalency  # noqa: E402

etape = 0
VRAI_TEMPS, DECALAGE = time.time, [0.0]
time.time = lambda: VRAI_TEMPS() + DECALAGE[0]
_vrai_localtime = time.localtime
time.localtime = lambda t=None: _vrai_localtime(time.time() if t is None else t)
scalency._attendre_ecriture = lambda: None                          # pas d'attente « 9 écritures par minute »
atelier.lancer = lambda fn, *a: fn(*a)                              # tout de suite, pas en arrière-plan
JOBS, POSTS = faux_services.JOBS, faux_services.JOURNAL["scalency_post"]


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def aller_a(jours, heure):
    """Avance l'horloge : `heure` h, `jours` jours après aujourd'hui."""
    DECALAGE[0] += chauffage.jour_plus(time.time(), jours) + heure * 3600 - time.time()


def annonces(compte, n):
    ids = []
    for _ in range(n):
        k = db.q1("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM produits")["n"]
        pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, cree, maj) VALUES (?, ?, ?, 'lu', ?, 0, 0)",
                    (f"https://fr.shein.com/x-p-{k}.html", str(k), f"sku{k}", json.dumps({"titre": f"Objet {k}"})))
        ids.append(db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, description, prix, catalog_id, taille_requise, "
                         "photo_face, photo_dos, photos_en_ligne, verif, cree, maj) VALUES (?, ?, 'prete', ?, 'Joli objet', 15, 1, 0, "
                         "'f.png', 'd.png', '[\"https://x/1\", \"https://x/2\"]', 'ok', 0, 0)", (pid, compte, f"Objet {k}")))
    return ids


def statuts(ids):
    r = {}
    for i in ids:
        st = db.q1("SELECT statut FROM annonces WHERE id = ?", (i,))["statut"]
        r[st] = r.get(st, 0) + 1
    return r


def vinted_publie(compte, n=99):
    """Le navigateur du compte publie n demandes, puis Vinted Auto relit leur état."""
    for j in [j for j in JOBS.values() if j["status"] == "queued" and j["account_id"] == compte][:n]:
        j.update(status="done", status_label="Terminée", new_item_id=9000 + j["id"])
    atelier.suivre_une_fois()


def passage():
    """Un tour de la boucle de suivi (toutes les 90 s en vrai)."""
    atelier.suivre_une_fois()
    with atelier._verrou_pub:
        return chauffage.vider()


def main():
    atelier.noms_photos = lambda a: ["1", "2"]                      # photos déjà en ligne
    db.init()
    for c in ("neuf", "ancien", "trop", "libre"):
        db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, 'ok')", (c, c))
    aller_a(1, 10)

    ids = annonces("ancien", 8)
    atelier.publier_plusieurs(ids)
    assert statuts(ids) == {"en_file": 8}, statuts(ids)
    ok("Compte hors chauffage : les 8 annonces partent comme avant")

    chauffage.regler(["neuf"], True, 5, 7)
    ids = annonces("neuf", 12)
    atelier.publier_plusieurs(ids)
    assert statuts(ids) == {"en_file": 5, "programmee": 7}, statuts(ids)
    assert statuts(ids[:5]) == {"en_file": 5}
    passage()
    vinted_publie("neuf")
    passage()
    assert statuts(ids) == {"publiee": 5, "programmee": 7}, statuts(ids)
    p = chauffage.depart_prevu(db.q1("SELECT * FROM annonces WHERE id = ?", (ids[11],)))
    assert p["rang"] == 7 and p["jour"] == chauffage.jour_plus(time.time(), 2), p
    ok("Compte en chauffage : 12 validées, 5 partent, 7 attendent même une fois les 5 en ligne")

    aller_a(1, 3)
    passage()
    assert statuts(ids)["programmee"] == 7
    aller_a(0, 9)
    passage()
    assert statuts(ids) == {"publiee": 5, "en_file": 5, "programmee": 2}, statuts(ids)
    ok("Le lendemain : rien à 3 h du matin, 5 autres dès 8 h, dans l'ordre")

    aller_a(1, 9)                                                   # navigateur resté fermé : 5 encore en file
    passage()
    assert statuts(ids)["programmee"] == 2
    vinted_publie("neuf")
    passage()
    assert statuts(ids)["programmee"] == 2, "5 en ligne aujourd'hui : pas une de plus"
    aller_a(1, 9)
    passage()
    assert statuts(ids) == {"publiee": 10, "en_file": 2}, statuts(ids)
    ok("Navigateur fermé un jour : jamais plus de 5 mises en ligne le même jour")

    # Redémarrage en plein envoi : Scalency a reçu la demande, mais le site s'est arrêté avant de le noter
    vinted_publie("neuf")
    aller_a(1, 9)
    ids = annonces("neuf", 2)
    vrai = scalency.publier

    def coupure(corps, **k):
        vrai(corps, **k)
        raise KeyboardInterrupt
    scalency.publier = coupure
    n = len(POSTS)
    try:
        atelier.publier_plusieurs(ids)
        raise AssertionError("la coupure n'a pas eu lieu")
    except KeyboardInterrupt:
        pass
    scalency.publier = vrai
    assert statuts(ids) == {"envoi": 1, "programmee": 1}, statuts(ids)
    db.init()
    atelier.reprendre_au_demarrage()
    passage()
    assert statuts(ids) == {"en_file": 2} and len(POSTS) == n + 2, (statuts(ids), len(POSTS) - n)
    assert chauffage.utilises(chauffage._compte("neuf")) == 2
    ok("Redémarrage en plein envoi : rien de perdu, rien d'envoyé deux fois")

    # Scalency ne répond pas, mais avait quand même reçu la 1re demande
    ids = annonces("neuf", 2)

    def sans_reponse(corps, **k):
        vrai(corps, **k)
        raise scalency.ErreurScalency("délai dépassé", "reseau")
    scalency.publier = sans_reponse
    n = len(POSTS)
    atelier.publier_plusieurs(ids)
    scalency.publier = vrai
    assert statuts(ids) == {"programmee": 2}, statuts(ids)
    passage()
    assert statuts(ids) == {"en_file": 2} and len(POSTS) == n + 2
    ok("Réponse de Scalency perdue : elle repart toute seule, sans doublon")

    # Retrait de l'attente, compte en pause, place rendue
    ids = annonces("neuf", 3)
    atelier.publier_plusieurs(ids)
    assert statuts(ids) == {"en_file": 1, "programmee": 2}
    atelier.annuler(ids[2])
    assert statuts([ids[2]]) == {"prete": 1}
    db.ex("UPDATE comptes SET statut = 'pause' WHERE id = 'neuf'")
    atelier.annuler(ids[0])
    passage()
    assert statuts([ids[1]]) == {"programmee": 1}
    db.ex("UPDATE comptes SET statut = 'ok' WHERE id = 'neuf'")
    passage()
    assert statuts([ids[1]]) == {"en_file": 1}
    ok("Compte en pause : l'attente est gardée ; une annonce annulée rend sa place")

    ids = annonces("trop", 9)
    atelier.publier_plusieurs(ids)
    vinted_publie("trop", 2)
    chauffage.regler(["trop"], True, 5, 7)
    assert statuts(ids) == {"publiee": 2, "en_file": 3, "programmee": 4}, statuts(ids)
    assert statuts(ids[5:]) == {"programmee": 4}
    ok("Activé avec trop d'annonces déjà chez Scalency : les dernières reviennent en attente")

    # Durée écoulée : nouvelles annonces libres, l'attente continue au même rythme, puis le mode s'éteint
    ids += annonces("trop", 4)
    atelier.publier_plusieurs(ids[9:])
    vinted_publie("trop")
    aller_a(8, 9)
    assert not chauffage.actif(chauffage._compte("trop"))
    neuves = annonces("trop", 6)
    atelier.publier_plusieurs(neuves)
    assert statuts(neuves) == {"en_file": 6}
    passage()
    assert statuts(ids) == {"publiee": 5, "en_file": 5, "programmee": 3}, statuts(ids)
    vinted_publie("trop")
    aller_a(1, 9)
    passage()
    assert "programmee" not in statuts(ids) and not chauffage._compte("trop")["chauffage"]
    ok("Après la durée : pas de départ en masse, le reste de l'attente finit à 5 par jour")

    chauffage.regler(["libre"], True, 3, 0)
    ids = annonces("libre", 10)
    atelier.publier_plusieurs(ids)
    aller_a(40, 9)
    assert chauffage.actif(chauffage._compte("libre")) and statuts(ids) == {"en_file": 3, "programmee": 7}
    chauffage.regler(["libre"], False)
    assert statuts(ids) == {"en_file": 10}, statuts(ids)
    ok("Sans durée : actif jusqu'à l'arrêt à la main, puis tout part")

    # Annonce dont les photos sont refaites ou signalée pendant l'attente : elle ne part pas
    chauffage.regler(["libre"], True, 1, 7)
    ids = annonces("libre", 2)
    db.ex("DELETE FROM envois")
    db.ex("UPDATE annonces SET statut = 'publiee' WHERE statut = 'en_file'")
    atelier.publier_plusieurs(ids)
    from vinted_auto import equipe
    equipe.decider(ids[1], "signaler", note="taille fausse")
    aller_a(1, 9)
    vinted_publie("libre")
    aller_a(1, 9)
    passage()
    assert statuts([ids[1]]) == {"prete": 1}, statuts(ids)
    ok("Signalée pendant l'attente : elle ne part pas")

    # Chauffage automatique des nouveaux comptes
    def scalency_a(*comptes):
        scalency.comptes = lambda: [{"id": i, "login": i, "linked": relie, "agent": {"active": True, "paused_actions": []}}
                                    for i, relie in comptes]
        atelier.synchroniser_comptes()
    chauffe = lambda i: chauffage.actif(chauffage._compte(i))
    with db._verrou_ecriture:                                       # base d'avant la 4.20.1 : la colonne n'existe pas
        db.cx().execute("ALTER TABLE comptes DROP COLUMN chauffage_vu")
        db.cx().execute("UPDATE comptes SET chauffage = 0")
        db.cx().commit()
    db.init()
    anciens = [("neuf", True), ("ancien", True), ("trop", True), ("libre", True)]
    scalency_a(*anciens)
    assert not any(chauffe(i) for i, _ in anciens)
    ok("Mise à jour : les comptes déjà là ne passent pas en chauffage")

    scalency_a(*anciens, ("frais", True), ("pas_relie", False))
    c = chauffage._compte("frais")
    assert chauffe("frais") and c["chauffage_par_jour"] == 5 and c["chauffage_jours"] == 7 and not chauffe("pas_relie")
    assert not any(chauffe(i) for i, _ in anciens)
    ids = annonces("frais", 8)
    atelier.publier_plusieurs(ids)
    assert statuts(ids) == {"en_file": 5, "programmee": 3}, statuts(ids)
    aller_a(3, 9)
    scalency_a(*anciens, ("frais", True), ("pas_relie", True))
    assert chauffe("pas_relie") and chauffage._compte("frais")["chauffage_debut"] == c["chauffage_debut"]
    ok("Nouveau compte : 5 par jour tout seul, dès qu'il est relié")

    chauffage.regler(["pas_relie"], False)
    scalency_a(*anciens, ("frais", True), ("pas_relie", True))
    assert not chauffe("pas_relie")
    vinted_publie("frais")
    aller_a(1, 9)
    passage()
    aller_a(4, 9)
    vinted_publie("frais")
    passage()
    ids = annonces("frais", 8)
    atelier.publier_plusieurs(ids)
    assert statuts(ids) == {"en_file": 8} and not chauffe("frais"), statuts(ids)
    scalency_a(*anciens, ("frais", True), ("pas_relie", True))
    assert not chauffe("frais")
    ok("Après 7 jours il publie normalement ; arrêté à la main, il ne se rallume pas")

    db.ex("DELETE FROM comptes")
    scalency_a(*anciens)
    assert not any(chauffe(i) for i, _ in anciens)
    ok("Logiciel neuf : la première lecture des comptes ne met personne en chauffage")

    envoyes = [(p["account_id"], p["sku"]) for p in POSTS if not p.get("dry_run")]
    actifs = [j for j in JOBS.values() if j["status"] != "cancelled"]
    cles = [(j["account_id"], j["refs"]["sku"]) for j in actifs]
    assert len(cles) == len(set(cles)), "un article est parti deux fois sur le même compte"
    ok(f"{len(envoyes)} envois au total, aucun article en double")
    print("\n  Tout est bon.")


if __name__ == "__main__":
    main()
