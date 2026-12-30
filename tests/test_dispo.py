"""Onglet « Stock » : ce qui est signalé, ce qui ne l'est jamais à tort, rythme de lecture, accès réservé à Ethan.
Lancement : python tests/test_dispo.py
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
from test_en_ligne import Client, demarrer, port_libre  # noqa: E402

faux = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=faux.serve_forever, daemon=True).start()
DOSSIER = tempfile.mkdtemp(prefix="va-dispo-")
os.environ.update({
    "VINTED_AUTO_DONNEES": DOSSIER,
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{faux.server_address[1]}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from vinted_auto import atelier, db, dispo  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def produit(gid, variantes, choisie="", lien="", titre="", vinted="", compte="c1"):
    fiche = {"lien": lien, "variantes": [{"nom": n, "id": "I" + n, "prix": p} for n, p in variantes], "variante_choisie": choisie}
    pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees) VALUES (?, ?, ?, 'lu', ?)",
                (lien or f"https://fr.shein.com/a-p-{gid}.html", gid, "sn" + gid, json.dumps(fiche)))
    return db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, vinted_id) VALUES (?, ?, 'publiee', ?, ?)", (pid, compte, titre, vinted))


def ligne(vinted, titre="", sku="", lien="", compte="c1", prix=30):
    return {"compte": compte, "sku": sku, "lien": lien, "titre": titre, "prix": prix, "vinted_id": vinted, "photo": ""}


def lu(gid, variantes, **x):
    dispo.recevoir(gid, dict({"pret": True, "goods_id": gid, "variantes": [{"nom": n, "id": "I" + n, "prix": f"{p},00€", "stock": s} for n, p, s in variantes]}, **x))


def etats():
    dispo._memo["lignes"] = None
    return {g["cle"]: g["etat"] for g in dispo._a_signaler()}


db.init()
for c, login, statut in (("c1", "compte_un", "ok"), ("c2", "compte_deux", "ok"), ("mort", "compte_banni", "bloque")):
    db.ex("INSERT INTO comptes(id, login, relie, statut) VALUES (?, ?, 1, ?)", (c, login, statut))
robe_m = produit("1001", [("S", 10), ("M", 10)], "M", vinted="501", titre="Robe noire")
produit("1001", [("S", 10), ("M", 10)], "S", vinted="502", compte="c2", titre="Robe noire en S")
produit("1002", [("Taille Unique", 5)], titre="Châle gris")
produit("1003", [("A", 8), ("B", 12)], "B", lien="https://us.shein.com/x-p-1003.html", vinted="503", titre="Lampe")
db.cache_set("ventes_en_ligne", [
    ligne("501", "Robe noire", "SHEIN-sn1001"), ligne("502", "Robe noire en S", "SHEIN-sn1001", compte="c2"),
    ligne("999", "Châle gris"),                                                   # remise en ligne : ni SKU ni lien, nouveau numéro
    ligne("503", "Lampe", "SHEIN-sn1003"),
    ligne("504", "Vieille jupe", "sz1", "https://fr.shein.com/j-p-1004.html"),    # jamais passée par Vinted Auto
    ligne("505", "Inconnu"), ligne("506", "Tapis", "TEMU-601"), ligne("507", "Banni", "", "https://fr.shein.com/j-p-1005.html", compte="mort"),
])
b = dispo.bilan()
assert set(b["groupes"]) == {"1001|m", "1001|s", "1002|taille unique", "1003|b", "1004|"}, b
assert b["sans_lien"] == 2                        # « Inconnu », et un SKU Temu dont on n'a pas le lien
ok("Annonces regroupées par article et variante ; remise en ligne reconnue au titre ; sans lien et compte banni à part")

assert not etats()
lu("1001", [("S", 10, "0"), ("M", 10, "20")])
assert etats() == {"1001|s": "variante"}
lu("1001", [("S", 10, "3"), ("M", 10, "0")])
assert etats() == {"1001|m": "variante"}
ok("Seule l'annonce qui vend la variante épuisée est signalée")
lu("1004", [("S", 10, "0"), ("M", 10, "4")])
assert "1004|" not in etats()
lu("1004", [("S", 10, "0"), ("M", 10, "0")])
assert etats()["1004|"] == "epuise"
ok("Variante inconnue : signalé seulement si tout l'article est épuisé")
lu("1002", [("Taille Unique", 5, "20")], en_vente="0")
assert etats()["1002|taille unique"] == "epuise"
lu("1002", [("Taille Unique", 5, "")])
assert "1002|taille unique" not in etats()
ok("Article retiré de la vente signalé ; stock illisible : rien n'est affirmé")

lu("1001", [("S", 10, "3"), ("M", 10.4, "9")])
dispo.recevoir("1001", {"pret": True, "goods_id": "1001", "variantes": [{"nom": "S", "id": "IS", "prix": "10,40€", "stock": "3"}, {"nom": "M", "id": "IM", "prix": "14,00€", "stock": "9"}]})
assert etats() == {"1004|": "epuise", "1001|m": "hausse"}
g = dispo.bilan()["groupes"]["1001|m"]
assert (g["avant"], g["apres"]) == (10, 14) and g["conseille"] >= 42 / 0.8, g
ok("Prix de la variante vendue en hausse : avant, après et prix conseillé ; un petit écart ne dit rien")
lu("1003", [("A", 8, "5"), ("B", 20, "5")])
assert "1003|b" not in etats()
lu("1003", [("A", 8, "5"), ("B", 15, "5")])
assert etats()["1003|b"] == "baisse"
avant = dispo.nb_alertes()
assert avant == 2
ok("Ajouté depuis le Shein américain (dollars) : le prix de départ est celui de la 1re lecture ; une baisse ne compte pas dans la pastille")

dispo.recevoir("1003", {"erreur": "Failed to fetch"})
assert db.q1("SELECT ratees FROM dispo WHERE goods_id = '1003'")["ratees"] == 0
for _ in range(2):
    dispo.recevoir("1003", {"erreur": dispo.PAS_UNE_FICHE + " ou ce n'est pas une fiche produit."})
assert etats().get("1003|b") is None
time.sleep(0.01)
lu("1002", [("Taille Unique", 5, "20")])
assert etats()["1003|b"] == "introuvable"
lu("1003", [("A", 8, "5"), ("B", 20, "5")])
dispo.recevoir("1003", {"pret": True, "goods_id": "777", "variantes": [{"nom": "B", "id": "IB", "prix": "1", "stock": "0"}]})
assert "1003|b" not in etats()
lu("1003", [("A", 8, "5"), ("B", 20, "5")])
ok("Fiche introuvable : 2 ratés, et seulement si d'autres fiches s'ouvrent ; un autre article affiché à la place n'est jamais pris pour le bon")

db.ex("UPDATE dispo SET demande = ?", (time.time(),))
db.ex("DELETE FROM dispo WHERE goods_id = '1002'")
dispo.LECTURE.update(prochaine=0, bloque={"shein": 0, "temu": 0})
assert dispo.a_lire() == [{"id": "cat-1002", "lien": "https://fr.shein.com/x-p-1002.html"}]
dispo.LECTURE["prochaine"] = 0
assert dispo.a_lire() == [] and dispo.LECTURE["prochaine"] > time.time() + 200
db.ex("UPDATE dispo SET demande = ?, lu = ? WHERE goods_id = '1004'", (time.time() - 7 * 3600, time.time() - 7 * 3600))
db.ex("UPDATE dispo SET demande = ?, lu = ? WHERE goods_id = '1003'", (time.time() - 8 * 3600, time.time() - 8 * 3600))
dispo.LECTURE["prochaine"] = 0
assert dispo.a_lire()[0]["id"] == "cat-1004"
ok("Une fiche à la fois, jamais lues d'abord ; un article signalé est relu au bout de 6 h, les autres au bout de 20 h")
dispo.recevoir("1004", {"bloque": True})
dispo.LECTURE["prochaine"] = 0
db.ex("DELETE FROM dispo WHERE goods_id = '1003'")
assert dispo.a_lire() == [] and dispo.LECTURE["bloque"]["shein"] > time.time() + 3 * 3600 and etats()["1004|"] == "epuise"
ok("Vérification Shein : pause de 4 h, ce qu'on savait reste affiché")
dispo.LECTURE.update(prochaine=0, bloque={"shein": 0, "temu": 0})
vrai, dispo.bilan = dispo.bilan, lambda: 1 / 0
assert dispo.a_lire() == [] and dispo.nb_alertes() == 0
dispo.bilan = vrai
ok("Une erreur ici ne bloque ni le menu, ni la lecture des liens collés")

# ---- Temu : mêmes règles, pause à part
T1, T2 = "601099512345678", "606702766230522"
FR = "https://www.temu.com/fr/x-g-{}.html"
avant_temu = json.loads(db.q1("SELECT valeur FROM cache WHERE cle = 'ventes_en_ligne'")["valeur"])
produit(T1, [("Kaki / M", 8), ("Noir / M", 8)], "Kaki / M", lien=FR.format(T1), vinted="701", titre="Veste")
db.cache_set("ventes_en_ligne", avant_temu + [ligne("701", "Veste", "TEMU-sn" + T1), ligne("702", "Tapis", "", FR.format(T2)), ligne("703", "Veste", "", "", compte="c1")])
dispo._memo["lignes"] = None
g = dispo.bilan()["groupes"]
assert set(g) >= {T1 + "|kaki / m", T2 + "|"} and len(g[T1 + "|kaki / m"]["annonces"]) == 2 and g[T1 + "|kaki / m"]["boutique"] == "temu", g
ok("Articles Temu suivis par SKU, par lien ou après une remise en ligne, sous la bonne variante")
db.ex("UPDATE dispo SET demande = ?", (time.time(),))
db.ex("INSERT INTO dispo(goods_id, demande) VALUES ('1003', ?) ON CONFLICT(goods_id) DO UPDATE SET demande = excluded.demande", (time.time(),))
dispo.LECTURE.update(prochaine=0, bloque={"shein": 0, "temu": 0})
assert dispo.a_lire("3.13.0") == [] and dispo.LECTURE["prochaine"] > time.time()
dispo.LECTURE["prochaine"] = 0
dispo.LECTURE["bloque"]["shein"] = time.time() + 999
r = dispo.a_lire("3.14.0")[0]
assert r["id"] in ("cat-" + T1, "cat-" + T2) and "temu.com/fr/goods.html?goods_id=" in r["lien"], r
dispo.recevoir(r["id"][4:], {"bloque": True})
assert dispo.LECTURE["bloque"]["temu"] > time.time() + 3 * 3600 and dispo.boutique_de("1004") == "shein"
dispo.LECTURE.update(prochaine=0, bloque={"shein": 0, "temu": time.time() + 999})
assert dispo.a_lire("3.14.0") == []
dispo.LECTURE.update(prochaine=0, bloque={"shein": 0, "temu": 0})
dispo.a_lire("3.14.0")
assert {x["goods_id"] for x in db.q("SELECT goods_id FROM dispo WHERE boutique = 'temu'")} == {T1, T2}
ok("Seule l'extension 3.14 lit Temu ; un puzzle Temu n'arrête pas Shein, ni l'inverse")
lu(T1, [("Kaki / M", 8, 0), ("Noir / M", 8, 9)])
assert etats()[T1 + "|kaki / m"] == "variante"
lu(T1, [("Kaki / M", 12, 5), ("Noir / M", 8, 9)])
assert etats()[T1 + "|kaki / m"] == "hausse" and dispo.bilan()["groupes"][T1 + "|kaki / m"]["avant"] == 8
for _ in range(2):
    dispo.recevoir(T2, {"erreur": "Cet article n'est plus vendu sur Temu."})
lu("1002", [("Taille Unique", 5, "20")])
assert T2 + "|" not in etats()                 # une fiche Shein qui s'ouvre ne prouve rien pour Temu
lu(T1, [("Kaki / M", 12, 5), ("Noir / M", 8, 9)])
assert etats()[T2 + "|"] == "introuvable"
ok("Temu : variante épuisée, prix en hausse et article retiré signalés")
dispo._accepter(dispo.bilan()["groupes"][T1 + "|kaki / m"])
p = db.q1("SELECT * FROM produits WHERE goods_id = ?", (T1,))
assert atelier.prix_achat_produit(p) == 12 and T1 + "|kaki / m" not in etats()
ok("Nouveau prix Temu accepté : il devient le prix d'achat des prochaines annonces")
db.cache_set("ventes_en_ligne", avant_temu)
db.ex("DELETE FROM dispo WHERE boutique = 'temu'")

# ---- changer le prix : demandes notées, envoyées, suivies
def rangee():
    dispo._memo["lignes"] = None
    return dispo.bilan()["groupes"]["1001|m"]


faux_prix = faux_services.JOURNAL.setdefault("prix", [])
c = rangee()["conseille"]
for prix, mot in ((14, "perte"), (29, "déjà"), (6000, "5000")):
    try:
        dispo.demander_prix("1001|m", prix)
        raise SystemExit("accepté : " + str(prix))
    except ValueError as e:
        assert mot in str(e), e
en_ligne = json.loads(db.q1("SELECT valeur FROM cache WHERE cle = 'ventes_en_ligne'")["valeur"])
db.cache_set("ventes_en_ligne", en_ligne + [ligne("409", "Robe noire", "", "https://fr.shein.com/a-p-1001.html"), ligne("508", "Robe noire", "", "https://fr.shein.com/a-p-1001.html", prix=99)])
assert rangee()["a_changer"] == 2 and dispo.demander_prix("1001|m", c) == 2 and rangee()["en_cours"] and dispo.nb_alertes() == 1
dispo.envoyer_prix()
assert sorted((x["id"], x["price"], x["account_id"]) for x in faux_prix) == [("409", c, "c1"), ("501", c, "c1")], faux_prix
ch = {a["vinted_id"]: (a.get("changement") or {}) for a in rangee()["annonces"]}
assert ch["501"]["etat"] == "en_file" and ch["409"] == {"etat": "echec", "prix": c, "info": "Compte en pause."} and not ch["508"]
assert db.q1("SELECT prix FROM annonces WHERE id = ?", (robe_m,))["prix"] == c
ok("Prix conseillé envoyé aux annonces trop basses, jamais à celle déjà plus chère ; refus de Scalency expliqué ; vente à perte refusée")
job = db.q1("SELECT job_id FROM dispo_prix WHERE vinted_id = '501'")["job_id"]
faux_services.JOBS[job].update(status="done", reason="Prix changé.")
dispo.suivre_prix()
assert rangee()["etat"] == "hausse" and rangee()["a_changer"] == 1, "l'annonce refusée reste à faire"
db.cache_set("ventes_en_ligne", en_ligne)
dispo._noter_prix(db.q1("SELECT * FROM dispo_prix WHERE vinted_id = '501'"), "fait", "")
assert rangee()["etat"] == "ok" and len(faux_prix) == 2
assert atelier.prix_achat_produit(db.q1("SELECT * FROM produits WHERE id = 1")) == 14 and atelier.prix_achat_produit(db.q1("SELECT * FROM produits WHERE id = 2")) == 10
lu("1001", [("S", 10, "3"), ("M", 18, "9")])
assert rangee()["etat"] == "hausse" and rangee()["avant"] == 14 and not rangee()["annonces"][0].get("changement")
ok("Tout est changé : l'alerte s'en va et le prix Shein devient la référence ; une nouvelle hausse est signalée")

# ---- le prix changé reste celui des republications
def liste(*l):
    """La liste des annonces en ligne vient d'être relue."""
    time.sleep(0.01)
    db.cache_set("ventes_en_ligne", en_ligne[1:] + [ligne(v, "Robe noire", "", "https://fr.shein.com/a-p-1001.html", prix=px) for v, px in l])
    dispo.suivre_prix()


def suivi():
    return {x["vinted_id"]: (x["etat"], x["prix"]) for x in db.q("SELECT * FROM dispo_prix WHERE vinted_id != '409'")}


items = faux_services.ITEMS_LUS
liste(("501", c))
liste()
assert suivi() == {"501": ("fait", c)}
items.update({"501": {"price": 30, "replaced_by": "601"}, "601": {"price": c, "replaced_by": None}})
liste(("601", c))
assert suivi() == {"601": ("fait", c)} and len(faux_prix) == 2
ok("Vendue puis republiée au nouveau prix : rien à faire, le suivi passe à la nouvelle annonce")
items.update({"601": {"price": 30, "replaced_by": "409602"}, "409602": {"price": 30, "replaced_by": None}})
liste(("409602", 30))
assert suivi() == {"409602": ("echec", c)} and faux_prix[-1]["price"] == c and len(faux_prix) == 3
dispo.suivre_prix()
assert len(faux_prix) == 3
liste(("409602", 30))
assert len(faux_prix) == 4
db.ex("UPDATE dispo_prix SET etat = 'fait' WHERE vinted_id = '409602'")
liste(("409602", c))
items.update({"409602": {"price": c, "replaced_by": "602"}, "602": {"price": c, "replaced_by": "603"}, "603": {"price": 55, "replaced_by": None}})
liste(("603", 55))
assert suivi() == {"603": ("fait", c)} and len(faux_prix) == 4
ok("Republiée à l'ancien prix : le nouveau est remis (redemandé chaque heure si refusé) ; un autre prix choisi depuis n'est pas touché")
db.ex("DELETE FROM dispo_prix")
db.cache_set("ventes_en_ligne", en_ligne)

port = port_libre()
p = demarrer(DOSSIER, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "patron-123", "EMPLOYEE_PASSWORD": "employee-123", "SCALENCY_API_KEY": "scal_live_test"})
try:
    base = f"http://127.0.0.1:{port}"
    ethan, elle = Client(base), Client(base)
    assert ethan.json("POST", "/api/connexion", {"mot_de_passe": "patron-123"})[0] == 200
    assert elle.json("POST", "/api/connexion", {"mot_de_passe": "employee-123"})[0] == 200
    for m, chemin, _, _ in dispo.ROUTES:
        assert elle.json(m, chemin, {} if m == "POST" else None)[0] == 403, chemin
    assert "dispo" not in elle.json("GET", "/api/etat")[1]["compteurs"]
    ok("L'employée n'a accès ni à l'onglet ni au compteur")
    r = ethan.json("GET", "/api/dispo")[1]
    l = {x["cle"]: x for x in r["lignes"]}
    assert set(l) == {"1004|", "1001|m"} and l["1001|m"]["annonces"][0]["annonce_id"] == robe_m, r
    assert ethan.json("GET", "/api/etat")[1]["compteurs"]["dispo"] == 2
    assert ethan.json("POST", "/api/dispo/prix", {"cle": "1001|m", "prix": "abc"})[0] == 400 and ethan.json("POST", "/api/dispo/prix", {"cles": ["1004|"]})[0] == 400
    assert ethan.json("POST", "/api/dispo/prix", {"cles": ["1001|m", "1004|"]})[1]["nombre"] == 1
    for _ in range(40):
        a = {x["cle"]: x for x in ethan.json("GET", "/api/dispo")[1]["lignes"]}["1001|m"]["annonces"][0]
        if a["changement"]["etat"] == "en_file":
            break
        time.sleep(0.1)
    assert a["changement"]["etat"] == "en_file" and len(faux_prix) == 5 and faux_prix[-1]["price"] == l["1001|m"]["conseille"]
    ok("Tous les prix conseillés d'un coup : seulement les hausses")
    assert ethan.json("POST", "/api/dispo/vu", {"cle": "1001|m"})[0] == 200 and ethan.json("POST", "/api/dispo/vu", {"cle": "1004|"})[0] == 200
    assert ethan.json("POST", "/api/dispo/vu", {"cle": "1001|m"})[0] == 400
    r = ethan.json("GET", "/api/dispo")[1]
    assert not r["lignes"] and r["masques"] == 1, r
    ok("« Vu » : le nouveau prix devient la référence, l'épuisé n'est plus montré")
    ext = Client(base, {"X-Vinted-Session": ethan.json("GET", "/api/jeton-extension")[1]["jeton"], "Origin": "chrome-extension://abc", "X-Vinted-Extension": "3.9.0"})

    def lire(stock):
        assert ext.json("POST", "/api/shein/cat-1004", {"pret": True, "goods_id": "1004", "variantes": [{"nom": "S", "id": "IS", "prix": "10", "stock": stock}]})[0] == 200
        return len(ethan.json("GET", "/api/dispo")[1]["lignes"])

    assert lire("0") == 0 and lire("5") == 0 and lire("0") == 1
    ok("Revenu en stock puis de nouveau épuisé : signalé à nouveau")
finally:
    p.terminate()
print("\nTout est bon.")
