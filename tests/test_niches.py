"""Test du traqueur de niches avec un faux Vinted (aucune requête vers le vrai site).

Lancement : python tests/test_niches.py
"""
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
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-niches-"),
    "VINTED_BASE_URL": f"http://127.0.0.1:{PORT}/vinted",
    "VINTED_AUTO_NICHES_PAUSE": "0",
    "VINTED_AUTO_NICHES_CONTROLE": "0.3",
    "SCALENCY_API_KEY": "", "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import db, niches  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


db.init()
niches.init()
niches.ETAT["jour"] = niches.aujourdhui()

# 1) une première étape lit les catégories puis prend la photo d'une catégorie
niches.une_etape()
cats = db.q("SELECT id, chemin, famille FROM niche_cats WHERE actif = 1 ORDER BY id")
assert [c["id"] for c in cats] == [221, 1065, 1774, 3001], cats
assert any(c["chemin"] == "Femmes > Vêtements > Robes > Robes d'été" for c in cats)
assert {c["famille"] for c in cats} == {"Femmes", "Divertissement"}
ok("Catégories lues sans compte (toutes les familles, feuilles seulement)")
assert faux_services.VINTED_JOURNAL["accueil"] >= 1 and faux_services.VINTED_JOURNAL["sans_cookie"] == 0
ok("Cookie visiteur pris sur la page d'accueil avant la recherche")

# 2) on fait tourner 4 « journées » complètes (photo + contrôle pour chaque catégorie)
for tour in range(4):
    db.ex("UPDATE niche_cats SET visite_le = 0")
    for _ in range(200):
        attente = niches.une_etape()
        if niches.ETAT["statut"] == "fini":
            break
        time.sleep(min(attente, 0.35))
    assert niches.ETAT["statut"] == "fini", niches.ETAT
ok(f"4 tours de collecte terminés ({niches.ETAT['requetes']} requêtes)")

j = {r["cat"]: r for r in db.q("SELECT * FROM niche_jour")}
assert all(j[c]["suivis"] > 0 for c in (221, 1065, 1774, 3001)), j
assert j[1065]["disparus"] / j[1065]["suivis"] > j[221]["disparus"] / j[221]["suivis"]
ok("Les annonces disparues (vendues) sont comptées, plus dans les robes que dans les t-shirts")

# 3) classement
lignes = niches.classement()
par = {l["id"]: l for l in lignes}
assert all(par[c]["score"] is not None for c in (221, 1065, 1774, 3001)), lignes
assert par[1065]["score"] > par[221]["score"], (par[1065], par[221])
assert par[1065]["offre"] and par[1065]["prix_vendu"] and par[1065]["marge"] is not None
assert abs(par[1065]["marge"] - round(par[1065]["prix_vendu"] * 0.7, 2)) < 0.02
ok(f"Classement : Robes d'été score {par[1065]['score']} > T-shirts score {par[221]['score']}, marge estimée à 70 %")

# tendance : on invente une semaine précédente plus calme
for d in range(4, 8):
    jour = niches._jour(d)
    db.ex("INSERT OR REPLACE INTO niche_jour(jour, cat, offre, flux, suivis, disparus, heures, controles) VALUES (?, 1065, 1000, 100, 100, 5, 1.5, 1)", (jour,))
par = {l["id"]: l for l in niches.classement()}
assert par[1065]["tendance"] is not None and par[1065]["tendance"] > 0, par[1065]
ok(f"Tendance calculée : Robes d'été {par[1065]['tendance']:+d} %")

# 4) détails d'une catégorie et articles qui partent le plus
d = niches.detail(1065)
assert d["vite"] and d["vite"][0]["url"].startswith("http"), d["vite"][:1]
assert d["tailles"] and d["prix"] and d["couleurs"]
noms_mots = [m["nom"] for m in d["mots"]]
assert "noire" in noms_mots, noms_mots
ok("Détail : articles partis vite, tailles, prix, couleurs, mot « noire » qui fait vendre")
e = niches.expressions_qui_vendent()
assert any("robe" in x["expression"] for x in e["expressions"]), e["expressions"][:5]
ok("Articles qui partent le plus : " + ", ".join(x["expression"] for x in e["expressions"][:4]))

# 5) Vinted bloque : pause automatique
niches.ETAT["pause_jusqua"] = 0
ancien = niches.VINTED.annonces
niches.VINTED.annonces = lambda *a, **k: (_ for _ in ()).throw(niches.ErreurVinted("Vinted a répondu 429.", 429))
db.ex("UPDATE niche_cats SET visite_le = 0")
niches.une_etape()
assert niches.ETAT["statut"] == "pause" and niches.ETAT["pause_jusqua"] > time.time() + 600, niches.ETAT
niches.VINTED.annonces = ancien
ok("Si Vinted demande de ralentir : pause automatique (" + niches.ETAT["message"] + ")")

# 6) collecte éteinte
db.set_reglage("niches_actif", "0")
niches.ETAT["pause_jusqua"] = 0
avant = niches.ETAT["requetes"]
niches.une_etape()
assert niches.ETAT["statut"] == "arret" and niches.ETAT["requetes"] == avant
ok("Collecte en pause : aucune requête")
print("\nTout est bon.")
serveur.shutdown()
