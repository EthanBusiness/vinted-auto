"""Onglet « Best-sellers » : ventes Scalency regroupées par article, comptes, remise sur d'autres comptes.
Faux Scalency (aucune requête vers le vrai site), avec des commandes au format réel (relevé le 2026-12-20).

Lancement : python tests/test_bestsellers.py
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

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
PORT = serveur.server_address[1]

os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-best-"),
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{PORT}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, db, ventes  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def iso(jours):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - jours * 86400))


ROBE = "https://fr.shein.com/Robe-Midi-Noire-p-24616628.html"
LAMPE = "https://fr.shein.com/Lampe-Champignon-p-777777.html"


def commande(n, compte, titre, prix, jours, sku="", lien="", vinted_id="", annulee=False):
    return {"id": f"ag-{n}", "order_date": iso(jours), "title": titre, "account": compte, "subtotal": f"{prix:.2f}",
            "state": "cancelled" if annulee else "to_order", "normalized_status": "cancelled" if annulee else "label_sent",
            "items": [{"id": f"ag-{n}", "sku": sku or None, "title": titre, "thumbnail": f"https://images1.vinted.net/{n}.jpeg",
                       "selling_price": f"{prix:.2f}", "purchase_price": None, "supplier_link": lien or None,
                       "vinted_id": vinted_id or None, "product": {"purchase_price": None}}]}


faux_services.COMMANDES[:] = [
    commande(1, "compte_un", "Robe midi noire", 30, 1, sku="SHEIN-sz2310071691901000", lien=ROBE),
    commande(2, "compte_un", "Robe midi noire manches bouffantes", 28, 3, sku="SHEIN-sz2310071691901000"),   # SKU seul
    commande(3, "compte_deux", "Robe noire", 29.9, 5, vinted_id="111"),                                    # numéro Vinted seul
    commande(4, "compte_un", "Robe midi noire", 30, 2, sku="SHEIN-sz2310071691901000", annulee=True),
    commande(5, "compte_deux", "Lampe champignon", 15, 4, lien=LAMPE),
    commande(6, "compte_deux", "Pull ancien", 20, 200, lien="https://fr.shein.com/Pull-p-555555.html"),
]

db.init()
atelier.synchroniser_comptes()
now = time.time()
fiche = {"titre": "Robe midi", "prix": 8.0, "variantes": [], "goods_id": "24616628", "sku": "sz2310071691901000"}
pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, cree, maj) VALUES (?, ?, ?, 'lu', ?, ?, ?)",
            (ROBE, "24616628", "sz2310071691901000", json.dumps(fiche), now, now))
db.ex("INSERT INTO annonces(produit_id, compte_id, statut, vinted_id, titre_base, cree, maj) VALUES (?, 'vt-1', 'publiee', '111', 'Robe', ?, ?)",
      (pid, now, now))

# 1) lecture de Scalency : toutes les pages de commandes + les annonces en ligne
assert ventes.classement()["pret"] is False
ventes.rafraichir()
assert not ventes.ETAT["erreur"], ventes.ETAT
assert len(db.cache_get("ventes_commandes", 999)) == 5
assert faux_services.JOURNAL.get("orders_pages") == 3, faux_services.JOURNAL.get("orders_pages")
ok("seules les ventes des 30 derniers jours sont lues (5 commandes, arrêt à la page de la vente de 200 jours)")

# 2) 30 derniers jours : la robe regroupe lien, SKU seul et numéro Vinted seul
r = ventes.classement(30)
assert r["total"] == {"ventes": 4, "ca": 102.9, "annulees": 1, "articles": 2}, r["total"]
robe = r["lignes"][0]
assert robe["cle"] == "g24616628", robe["cle"]
assert (robe["ventes"], robe["annulees"], robe["ca"]) == (3, 1, 87.9), robe
assert robe["produit_id"] == pid and robe["prix_achat"] == 8.0 and robe["marge"] == 21.3, robe
assert robe["vendu_sur"] == [{"login": "compte_un", "id": "vt-1", "n": 2}, {"login": "compte_deux", "id": "vt-2", "n": 1}], robe["vendu_sur"]
ok("la robe : 3 ventes (lien, SKU seul, n° Vinted seul), 1 annulée, marge 29,30 − 8 = 21,30 €")

# 3) comptes : en ligne sur compte_deux (annonce Scalency), déjà dans Vinted Auto sur compte_un -> aucun compte libre
assert robe["en_ligne_sur"] == ["compte_deux"], robe["en_ligne_sur"]
assert robe["libres"] == [], robe["libres"]
lampe = r["lignes"][1]
assert lampe["produit_id"] is None and lampe["marge"] is None
assert [c["login"] for c in lampe["libres"]] == ["compte_deux", "compte_un"], lampe["libres"]
ok("comptes libres : jamais un compte bloqué, ni un compte où l'article est déjà")

# 4) période et filtre par compte
assert ventes.classement(7)["total"]["ventes"] == 4
assert ventes.classement(30, "compte_deux")["total"] == {"ventes": 2, "ca": 44.9, "annulees": 0, "articles": 2}
st = {c["login"]: c for c in r["comptes"]}
assert st["compte_un"]["ventes"] == 2 and st["compte_un"]["annulees"] == 1 and st["compte_deux"]["en_ligne"] == 1, st
ok("filtres 7 j / 30 j / par compte, et tableau des ventes par compte")

# 5) mettre la lampe (pas dans Vinted Auto) sur compte_un : la fiche part en lecture par l'extension
res = ventes.remettre("g777777", ["vt-1", "vt-9"])       # vt-9 est bloqué : ignoré
p2 = db.q1("SELECT * FROM produits WHERE id = ?", (res["produit_id"],))
assert p2["lien"] == LAMPE and p2["statut"] == "lecture" and res["produits"][0]["lien"] == LAMPE
assert [a["compte_id"] for a in db.q("SELECT compte_id FROM annonces WHERE produit_id = ?", (p2["id"],))] == ["vt-1"]
ok("article jamais passé par Vinted Auto : créé depuis le lien Shein, compte bloqué écarté")

# 6) la robe sur un compte où elle a déjà une annonce : refusé ; un nouveau compte : annonce créée
try:
    ventes.remettre("g24616628", ["vt-1"])
    raise AssertionError("aurait dû refuser")
except ValueError as e:
    assert "déjà une annonce" in str(e), e
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('vt-5', 'compte_cinq', 1, 1, 'ok')")
assert [c["id"] for c in ventes.classement(30)["lignes"][0]["libres"]] == ["vt-5"]
res = ventes.remettre("g24616628", ["vt-5"])
nouv = db.q1("SELECT * FROM annonces WHERE produit_id = ? AND compte_id = 'vt-5'", (pid,))
assert res["produit_id"] == pid and nouv and nouv["variation"] == 1, (res, nouv)
assert "vt-5" not in [c["id"] for c in ventes.classement(30)["lignes"][0]["libres"]]
ok("article déjà dans Vinted Auto : nouvelle annonce du même produit sur le compte choisi")

# 6 bis) article modifié avec des photos choisies : la copie part de CES photos et de cette variante, pas de la vieille fiche
assert ventes.classement(30)["lignes"][0]["modif"] is None
ANNONCE, AVIS = "https://img.ltwebstatic.com/annonce.jpg", "https://img.ltwebstatic.com/avis.jpg"
modifiee = dict(fiche, images=["https://img.ltwebstatic.com/trompeuse.jpg", ANNONCE], photos_choisies=[ANNONCE, AVIS],
                variantes=[{"nom": "Noir", "prix": "8.0", "image": ""}, {"nom": "Rouge", "prix": "9.0", "image": ""}])


def modification(vieille, donnees, quand, lien=ROBE, gid="24616628"):
    i = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, taille_demandee, donnees, ajoute_par, cree, maj) "
              "VALUES (?, ?, 'sz2310071691901000', 'lu', 'Rouge', ?, 'modification', ?, ?)", (lien, gid, json.dumps(donnees), now, now))
    a = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, 'vt-1', 'a_photographier', ?, ?)", (i, now, now))
    db.maj("annonces", a, remplace_vinted_id=vieille, modif_etat="preparation", modif_le=quand, prix=24.9, prix_manuel=1)
    return i


modification("113", dict(fiche), now - 5)
l = ventes.classement(30)["lignes"][0]
assert l["modif"] is None and l["prix_copie"] is None        # autre variante, sans photos choisies : ni photos, ni prix repris
mod = modification("111", modifiee, now)
modification("112", dict(fiche), now + 5)                 # plus récente mais sans photos choisies : ne sert pas de modèle
for c in ("vt-61", "vt-71"):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, 'ok')", (c, "compte_" + c))
l = ventes.classement(30)["lignes"][0]
assert l["modif"] == {"produit_id": mod, "photos": [ANNONCE, AVIS], "variante": "Rouge"} and l["prix_copie"] == 24.9, l
assert [c["id"] for c in l["libres"]] == ["vt-61", "vt-71"], l["libres"]
generes, vrai = [], atelier.lancer
atelier.lancer = lambda fn, *a: generes.append((fn.__name__, *a))
res = ventes.remettre("g24616628", ["vt-61"])
copie = db.q1("SELECT * FROM produits WHERE id = ?", (res["produit_id"],))
assert copie["id"] not in (pid, mod) and "2 photo(s) choisies" in res["message"], res
assert atelier.images_article(json.loads(copie["donnees"]), atelier.demande_du_produit(copie)) == [ANNONCE, AVIS]
a = db.q1("SELECT * FROM annonces WHERE produit_id = ?", (copie["id"],))
assert a["compte_id"] == "vt-61" and a["statut"] == "generation" and a["prix"] == 24.9 and a["prix_manuel"] == 1 and not a["remplace_vinted_id"] and generes == [("generer", copie["id"], [a["id"]])]
ok("article modifié : la copie génère ses photos à partir des photos choisies dans la modification, avec la même variante")
assert [c["id"] for c in ventes.classement(30)["lignes"][0]["libres"]] == ["vt-71"]
try:
    ventes.remettre("g24616628", ["vt-61"])
    raise AssertionError("aurait dû refuser")
except ValueError as e:
    assert "déjà une annonce" in str(e), e
ok("deuxième clic sur le même compte : refusé, pas de doublon")
atelier.lancer = vrai
db.ex("DELETE FROM annonces WHERE produit_id > ? AND produit_id IN (SELECT id FROM produits WHERE goods_id = '24616628')", (pid,))
db.ex("DELETE FROM produits WHERE id > ? AND goods_id = '24616628'", (pid,))
db.ex("DELETE FROM comptes WHERE id IN ('vt-61', 'vt-71')")        # la suite repart comme avant

# 7) comptes bannis : plus montrés nulle part (comptes, articles, compteurs), mais leurs ventes restent
from vinted_auto import serveur  # noqa: E402
assert "vt-9" not in [c["id"] for c in serveur.liste_comptes()] and "x-3" not in [c["id"] for c in serveur.liste_comptes()]
db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, 'vt-9', 'bloquee', ?, ?)", (pid, now, now))
visibles = db.q(f"SELECT compte_id FROM annonces WHERE {atelier.SQL_ANNONCE_VISIBLE}")
assert "vt-9" not in [a["compte_id"] for a in visibles] and len(visibles) >= 2
assert atelier.tableau_de_bord()["a_faire"]["bloquee"] == 0
assert "vt-9" not in [c["id"] for c in atelier.tableau_de_bord()["comptes"]]
faux_services.COMMANDES.append(commande(7, "compte_banni", "Robe midi noire", 31, 1, lien=ROBE))
ventes.rafraichir()
r = ventes.classement(30)
banni = [c for c in r["comptes"] if c["login"] == "compte_banni"][0]
assert banni["ventes"] == 1 and banni["statut"] == "", banni
assert "compte_banni" in [c["login"] for c in r["lignes"][0]["vendu_sur"]]
ok("comptes bannis cachés partout, leurs ventes gardées dans Best-sellers (sans badge)")

# 8) onglet Niches retiré : ses anciennes données sont effacées au démarrage
db.ex("CREATE TABLE IF NOT EXISTS niche_cats (id INTEGER)")
db.set_reglage("niches_actif", "1")
db.init()
assert not db.q1("SELECT name FROM sqlite_master WHERE name = 'niche_cats'") and not db.q1("SELECT 1 FROM reglages WHERE cle = 'niches_actif'")
ok("anciennes données de l'onglet Niches effacées")

# 9) articles proches d'un best-seller : bons mots de recherche, et comptes qui ne vendent pas ce best-seller d'abord
assert ventes.mots_recherche("Robe midi noire à manches bouffantes taille S") == "robe midi manches bouffantes"
assert ventes.lien_categorie("https://www.temu.com/x.html", "Lampe dorée", "").startswith("https://www.temu.com/search_result.html?search_key=lampe")
i = ventes.idees_niche(0)
assert i["pret"] and [l["recherche"] for l in i["lignes"]] == ["", ""], i
a_lire = ventes.categories_a_lire()
assert sorted(x["id"] for x in a_lire) == ["cat-24616628", "cat-777777"] and ventes.categories_a_lire() == [], a_lire
ventes.recevoir_categorie("777777", {"pret": True, "cat_id": "3218", "categorie": "Lampes de table"})
i = ventes.idees_niche(0)
assert i["lignes"][0]["recherche"] == "https://fr.shein.com/categorie-c-3218.html" and i["lignes"][0]["categorie"] == "Lampes de table", i
ventes.LECTURE_CAT["prochaine"] = 0
assert ventes.categories_a_lire() == [], "déjà essayé il y a moins d'une heure"
db.ex("UPDATE categories_shein SET quand = 0")
ventes.LECTURE_CAT["prochaine"] = 0
assert [x["id"] for x in ventes.categories_a_lire()] == ["cat-24616628"]
ventes.recevoir_categorie("24616628", {"bloque": True})
assert ventes.LECTURE_CAT["prochaine"] > time.time() + 1700 and ventes.categories_a_lire() == []
e = ventes.etat_categories(ventes.classement(30)["lignes"])
assert e["lues"] == 1 and e["reste"] == 1 and e["bloque"] and not e["extension"], e
ventes.recevoir_categorie("777777", {"pret": True, "cat_id": "3218", "categorie": "Lampes de table"})
assert not ventes.LECTURE_CAT["bloque"], "une fiche lue lève la pause"
# Fiche d'un autre pays : lue sur le Shein français (us.shein.com affiche une vérification depuis la France)
assert ventes.lien_shein_fr("https://us.shein.com/Leg-Warmers-p-565724518.html?x=1") == "https://fr.shein.com/Leg-Warmers-p-565724518.html"
assert ventes.lien_shein_fr("https://m.shein.com/fr/Robe-p-24616628.html") == "https://fr.shein.com/Robe-p-24616628.html"
f = {"titre": "Robe", "lien": ROBE, "goods_id": "24616628", "cat_id": "1727", "categorie": "Robes courtes", "images": ["https://x/y.jpg"], "prix": 8}
atelier.creer_brouillon(f)
assert ventes.classement(30)["lignes"][0]["recherche"].endswith("-c-1727.html")
ok("même catégorie Shein : lue par l'extension (sans insister si Shein bloque) ou sur la fiche d'un article ajouté")
i = ventes.idees_niche(0)
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('vt-6', 'compte_six', 1, 1, 'ok')")
conseilles = {l["cle"]: [c["id"] for c in l["comptes"]] for l in ventes.idees_niche(0)["lignes"]}
assert conseilles["g24616628"] == ["vt-6"], conseilles
assert "vt-2" in [c["id"] for c in ventes.classement(30)["lignes"][1]["libres"]] and "vt-2" not in conseilles["g777777"]
db.ex("INSERT INTO produits(lien, statut, niche_de, cree, maj) VALUES ('l', 'lu', ?, ?, ?)", (i["lignes"][0]["cle"], now, now))
i2 = ventes.idees_niche(0)
assert i2["lignes"][-1]["cle"] == i["lignes"][0]["cle"] and i2["lignes"][-1]["trouves"] == 1, i2
ok("articles du même genre : recherche sans taille ni couleur, compte conseillé servi d'abord, best-sellers en rotation")

print("\nTout est bon ✔")
