"""Onglet « À acheter » : quoi acheter, dans quelle variante, jamais deux fois ; accès réservé à Ethan.
Lancement : python tests/test_panier.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from calendar import timegm
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402
from test_en_ligne import Client, demarrer, port_libre  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
DOSSIER = tempfile.mkdtemp(prefix="va-panier-")
os.environ.update({
    "VINTED_AUTO_DONNEES": DOSSIER,
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{serveur.server_address[1]}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from vinted_auto import compta, db, panier  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def iso(j):
    return time.strftime("%Y-%m-%dT10:00:00Z", time.gmtime(time.time() - j * 86400))


def vente(n, j, sku="", lien="", etat="to_order", statut="label_sent", compte="compte_un", prix=30, vinted="", titre=""):
    return {"id": f"ag-{n}", "order_date": iso(j), "title": titre or f"Vente {n}", "account": compte, "subtotal": f"{prix:.2f}", "currency": "EUR",
            "state": etat, "normalized_status": statut, "status_fr": statut, "payout": None,
            "items": [{"id": f"ag-{n}", "sku": sku or None, "title": titre or f"Vente {n}", "selling_price": f"{prix:.2f}", "supplier_link": lien or None, "vinted_id": vinted or None}]}


def commande(no, j, articles):
    return {"no": no, "date": timegm(time.strptime(iso(j)[:19], "%Y-%m-%dT%H:%M:%S")), "signature": "s", "devise": "EUR", "frais": 0, "articles": [
        {"goods_id": g, "skus": [s], "titre": "Shein " + g, "variante": v, "photo": "", "quantite": 1, "prix": 5, "etat": 18} for g, s, v in articles]}


def produit(gid, sn, variantes, choisie="", demandee="", login="compte_un", vinted=""):
    pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, taille_demandee) VALUES (?, ?, ?, 'lu', ?, ?)",
                (f"https://fr.shein.com/a-p-{gid}.html", gid, sn, json.dumps({"variantes": [{"nom": n, "id": "I" + gid + n, "prix": 5} for n in variantes], "variante_choisie": choisie}), demandee))
    db.ex("INSERT OR IGNORE INTO comptes(id, login) VALUES (?, ?)", ("id-" + login, login))
    db.ex("INSERT INTO annonces(produit_id, compte_id, statut, vinted_id) VALUES (?, ?, 'publiee', ?)", (pid, "id-" + login, vinted))


faux_services.COMMANDES[:] = [
    vente(1, 9, "SHEIN-sh1"), vente(2, 3, "SHEIN-sh1"),                                           # deux bougeoirs M+L
    vente(3, 3, "SHEIN-sh2", etat="shipped", statut="shipped"),                                   # déjà envoyé
    vente(4, 3, "SHEIN-sh2", statut="packed"), vente(5, 3, "SHEIN-sh2", etat="cancelled", statut="cancelled"),
    vente(6, 3, "SHEIN-sh2", etat="handled"),
    vente(7, 4, "SHEIN-sz3", vinted="700"), vente(8, 5, "SHEIN-sz3", vinted="800", compte="compte_deux"),     # même robe, S et M
    vente(9, 3, "TEMU-601", "https://www.temu.com/fr/a-g-601099512345678.html"),
    vente(10, 3), vente(11, 3, "", "https://us.shein.com/Tapis-p-5005.html"),                     # sans lien ; lien US, variante inconnue
    vente(12, 2, "SHEIN-sh6"),                                                                    # acheté bien avant la vente
    vente(13, 3, "SHEIN-sz7"),                                                                    # « L » demandé, « Noir L » et « Or L » existent
]
db.init()
produit("1001", "sh1", ["M", "L", "M+L"], "M+L")
produit("1002", "sh2", ["Taille Unique"])
produit("3003", "sz3", ["S", "M"], "S", vinted="700")
produit("3003", "sz3", ["S", "M"], "M", login="compte_deux", vinted="800")
produit("6006", "sh6", ["Taille Unique"])
produit("7007", "sz7", ["Noir L", "Or L"], demandee="L")
compta.rafraichir()
assert not compta.ETAT["erreur"], compta.ETAT


def liste():
    return {g["cle"]: g for g in panier.groupes(panier.besoins()["acheter"])}


g = liste()
assert g["1001|m+l"]["qte"] == 2 and g["1001|m+l"]["variante_id"] == "I1001M+L" and g["1001|m+l"]["genre"] == "pret", g
assert not any(x["gid"] == "1002" for x in g.values())
ok("deux ventes du même article : une ligne, quantité 2, bonne variante ; envoyé, emballé, annulé et traité ailleurs absents")
assert g["3003|s"]["qte"] == 1 and g["3003|m"]["qte"] == 1
ok("même fiche Shein vendue en S et en M : la variante suit l'annonce vendue")
assert g["vag-9#0"]["genre"] == "a_lire" and g["vag-9#0"]["boutique"] == "temu" and g["vag-9#0"]["fiche"].endswith("/fr/goods.html?goods_id=601099512345678") and g["vag-10#0"]["genre"] == "sans_lien" and g["vag-11#0"]["genre"] == "a_lire"
assert g["vag-11#0"]["fiche"] == "https://fr.shein.com/x-p-5005.html"
assert g["vag-13#0"]["genre"] == "a_lire", g["vag-13#0"]
ok("article Temu avec sa fiche ; article sans lien à part ; lien américain ouvert sur le Shein français ; variante ambiguë jamais devinée")

compta.enregistrer_commande(commande("GSO0000001", 8, [("1001", "sh1", "A / M+L")]))
compta.enregistrer_commande(commande("GSO0000002", 2, [("3003", "sz3", "Noir / S")]))
compta.enregistrer_commande(commande("GSO0000003", 20, [("6006", "sh6", "Taille Unique")]))
g = liste()
assert g["1001|m+l"]["qte"] == 1 and g["1001|m+l"]["ventes"] == ["ag-2#0"], g
ok("un bougeoir déjà commandé : il n'en reste qu'un à acheter")
assert "3003|s" not in g and g["3003|m"]["qte"] == 1, g
ok("S commandée : c'est bien M qui reste à acheter, même si M a été vendue avant")
b = panier.besoins()
assert not any(x["gid"] == "6006" for x in g.values()) and [l["id"] for l in b["stock"]] == ["ag-12#0"]
ok("achat plus vieux que la vente : montré à part, ni racheté ni oublié en silence")

# ---- Temu : même fiche vendue en S et en M, une seule commandée
T = "606702766230522"
avant = list(faux_services.COMMANDES)
for n, taille in ((21, "S"), (22, "M")):
    pid = db.ex("INSERT INTO produits(lien, goods_id, statut, donnees) VALUES (?, ?, 'lu', ?)", (f"https://www.temu.com/fr/x-g-{T}.html", T, json.dumps(
        {"variantes": [{"nom": "Kaki / " + x, "id": "9" + x, "prix": 8} for x in "SM"], "variante_choisie": "Kaki / " + taille})))
    db.ex("INSERT INTO annonces(produit_id, compte_id, statut, vinted_id) VALUES (?, 'id-compte_un', 'publiee', ?)", (pid, str(n)))
faux_services.COMMANDES += [vente(21, 4, "TEMU-" + T, vinted="21"), vente(22, 3, "", vinted="22")]
compta.rafraichir()
g = liste()
assert g[T + "|kaki / s"]["qte"] == 1 and g[T + "|kaki / m"]["variante_id"] == "9M", g
temu = {"no": "PO-069-15744683602552571", "date": time.time() - 86400, "signature": "3", "devise": "EUR", "frais": 2.52, "nb": 1, "articles": [
    {"goods_id": T, "skus": [], "titre": "Veste", "variante": "Kaki/M", "variante_id": "9M", "photo": "", "quantite": 1, "prix": 8, "etat": 16}]}
try:
    compta.enregistrer_commande(dict(temu, nb=2), "temu")
    raise SystemExit("commande incomplète acceptée")
except ValueError as e:
    assert "Temu" in str(e)
compta.enregistrer_commande(temu, "temu")
g = liste()
assert T + "|kaki / m" not in g and T + "|kaki / s" in g, g
assert [a["cout"] for a in compta.unites_achetees() if a["boutique"] == "temu"] == [10.52]
assert compta.boutiques_utiles() == ["shein", "temu"] and compta.lecture_commune()["jamais"] == ["Shein", "Temu"]
db.ex("DELETE FROM achats WHERE boutique = 'temu'")
db.ex("DELETE FROM annonces WHERE vinted_id IN ('21', '22')")
db.ex("DELETE FROM produits WHERE goods_id = ?", (T,))
faux_services.COMMANDES[:] = avant
compta.rafraichir()
ok("Temu : reconnu par SKU ou par l'annonce, la bonne taille reste à acheter, frais d'importation comptés, commande incomplète refusée")

port = port_libre()
p = demarrer(DOSSIER, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "patron-123", "EMPLOYEE_PASSWORD": "employee-123", "SCALENCY_API_KEY": "scal_live_test"})
try:
    base = f"http://127.0.0.1:{port}"
    ethan, emp = Client(base), Client(base)
    assert ethan.json("POST", "/api/connexion", {"mot_de_passe": "patron-123"})[0] == 200
    assert emp.json("POST", "/api/connexion", {"mot_de_passe": "employee-123"})[0] == 200
    for m, chemin, _, _ in panier.ROUTES:
        assert emp.json(m, chemin, {} if m == "POST" else None)[0] == 403, chemin
    ok("l'employée n'a accès à aucune adresse de l'onglet")

    choix = lambda **c: ethan.json("POST", "/api/panier/choix", c)[0]  # noqa: E731
    assert choix(ventes=["ag-10#0"], lien="https://exemple.com/x") == 400 and choix(ventes=["inconnue"], etat="deja") == 400
    assert choix(ventes=["ag-10#0"], lien="https://fr.shein.com/Vase-p-8008.html") == 200
    assert choix(ventes=["ag-12#0"], etat="acheter") == 200 and choix(ventes=["ag-2#0"], etat="deja") == 200
    r = ethan.json("GET", "/api/panier")[1]
    c = {x["cle"]: x for x in r["acheter"]}
    assert c["vag-10#0"]["genre"] == "a_lire" and "6006|taille unique" in c and not any(x["gid"] == "1001" for x in r["acheter"])
    assert [l["id"] for l in r["retires"]] == ["ag-2#0"] and choix(ventes=["ag-2#0"], etat="") == 200
    ok("lien collé, « il faut l'acheter », « je l'ai déjà » et retour en arrière")

    ext = Client(base, {"X-Vinted-Session": ethan.json("GET", "/api/jeton-extension")[1]["jeton"], "Origin": "chrome-extension://abc"})
    assert ext.json("GET", "/api/panier/a-mettre")[0] == 400
    assert ethan.json("POST", "/api/panier/lancer", {"sans": ["ag-12#0"]})[0] == 200
    assert ethan.json("POST", "/api/panier/lancer", {})[0] == 400
    code, r = ext.json("GET", "/api/panier/a-mettre")
    assert code == 400 and "double" in r["erreur"], r
    ok("commandes Shein pas relues depuis le clic : refus, rien n'est mis au panier")
    ext.json("POST", "/api/compta/achats", {"debut": True})
    ext.json("POST", "/api/compta/achats", {"fini": True})
    for _ in range(40):
        r = ext.json("GET", "/api/panier/a-mettre")[1]
        if "articles" in r:
            break
        time.sleep(0.25)
    a = {x["cle"]: x for x in r["articles"]}
    assert set(a) == {"1001|m+l", "3003|m", "vag-10#0", "vag-11#0", "vag-13#0"}, a
    assert a["1001|m+l"]["lien"] == "https://fr.shein.com/x-p-1001.html" and a["1001|m+l"]["variante_id"] == "I1001M+L"
    ok("après relecture : la liste pour l'extension, sans l'article décoché ; Temu attend l'extension 3.15")
    assert "3.15" in ethan.json("GET", "/api/panier")[1]["etat"]["resultats"]["vag-9#0"]["message"]
    neuve = Client(base, dict(ext.entetes, **{"X-Vinted-Extension": "3.15.0"}))
    assert neuve.json("GET", "/api/panier/boutiques")[1]["boutiques"] == ["shein", "temu"]
    assert "vag-9#0" not in {x["cle"] for x in neuve.json("GET", "/api/panier/a-mettre")[1]["articles"]}
    assert "commandes Temu" in ethan.json("GET", "/api/panier")[1]["etat"]["resultats"]["vag-9#0"]["message"]
    ext.json("POST", "/api/compta/achats", {"boutique": "temu", "fini": True})
    x = {x["cle"]: x for x in neuve.json("GET", "/api/panier/a-mettre")[1]["articles"]}["vag-9#0"]
    assert x["boutique"] == "temu" and "temu.com/fr/" in x["lien"]
    ok("Temu : rien au panier tant que ses commandes ne sont pas relues, et Shein n'attend pas")
    ext.json("POST", "/api/panier/suivi", {"resultat": {"cle": "1001|m+l", "gid": "1001", "etat": "ok", "prix": "9,18€"}})
    ext.json("POST", "/api/panier/suivi", {"resultat": {"cle": "vag-11#0", "gid": "5005", "etat": "choisir", "variantes": [{"nom": "80x120", "id": "Ia", "prix": "12"}, {"nom": "140x200", "id": "Ib", "prix": "30"}]}})
    ext.json("POST", "/api/panier/suivi", {"fini": True})
    r = ethan.json("GET", "/api/panier")[1]
    c = {x["cle"]: x for x in r["acheter"]}
    assert r["etat"]["resultats"]["1001|m+l"]["prix"] == 9.18 and not r["etat"]["actif"] and c["vag-11#0"]["genre"] == "choisir"
    assert choix(ventes=["ag-11#0"], variante="60x60") == 400 and choix(ventes=["ag-11#0"], variante="140x200") == 200
    c = {x["cle"]: x for x in ethan.json("GET", "/api/panier")[1]["acheter"]}
    assert c["5005|140x200"]["variante_id"] == "Ib"
    ok("variantes lues par l'extension, choisies par Ethan, retenues pour la suite")
finally:
    p.terminate()
print("\nTout est bon.")
