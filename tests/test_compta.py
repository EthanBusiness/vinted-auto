"""Onglet « Comptabilité » : rapprochement ventes Scalency / achats Shein, corrections, accès réservé à Ethan.
Faux Scalency, commandes au format réel (relevé le 2026-12-22). Lancement : python tests/test_compta.py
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
DOSSIER = tempfile.mkdtemp(prefix="va-compta-")
os.environ.update({
    "VINTED_AUTO_DONNEES": DOSSIER,
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{serveur.server_address[1]}/api/pub/public_api/v1",
    "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from vinted_auto import compta, db, depenses  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def vente(n, jour, prix, sku="", lien="", etat="shipped", statut="completed", titre="Article", items=None):
    return {"id": f"ag-{n}", "order_date": f"{jour}T10:00:00Z", "title": titre, "account": "compte_un", "subtotal": f"{prix:.2f}",
            "currency": "EUR", "state": etat, "normalized_status": statut, "status_fr": statut, "payout": None,
            "items": items or [{"id": f"ag-{n}", "sku": sku or None, "title": titre, "selling_price": f"{prix:.2f}", "supplier_link": lien or None}]}


def jour(j):
    return timegm(time.strptime(j + " 15:00", "%Y-%m-%d %H:%M"))


def commande(no, j, articles, frais=0, **plus):
    return dict({"no": no, "date": jour(j), "signature": "s", "devise": "EUR", "frais": frais, "articles": [
        {"goods_id": g, "skus": [s], "titre": "Shein " + g, "variante": "", "photo": "", "quantite": 1, "prix": p, "etat": e} for g, s, p, e in articles]}, **plus)


ROBE, LAMPE, JUPE = ("1001", "sz26001"), ("1002", "sh26002"), ("1003", "sz26003")
faux_services.COMMANDES[:] = [
    vente(1, "2026-08-20", 30, "sz26001"),                                               # avant la date de départ
    vente(2, "2026-09-10", 30, "sz26001", titre="Robe"),                                 # SKU d'avant Vinted Auto
    vente(3, "2026-09-12", 20, "SHEIN-sh26002", titre="Lampe"),                          # SKU de Vinted Auto
    vente(4, "2026-09-14", 25, lien="https://fr.shein.com/Lampe-p-1002.html", etat="to_order", statut="label_sent"),   # lien seul
    vente(5, "2026-09-15", 40, "sz26003", etat="cancelled", statut="cancelled", titre="Jupe annulée"),
    vente(6, "2026-09-16", 12, "TEMU-601", titre="=Bague Temu"),
    vente(7, "2026-09-17", 18, "sz26999", etat="to_order", statut="payment_received"),    # pas encore achetée
    vente(8, "2026-09-18", 50, "sz26001", etat="suspended", statut="suspended"),
    vente(9, "2026-09-20", 31, etat="shipped", titre="Lot", items=[{"id": "a", "title": "Lot A", "selling_price": None}, {"id": "b", "title": "Lot B", "selling_price": None}]),
]
db.init()
compta.rafraichir()
assert not compta.ETAT["erreur"], compta.ETAT

compta.enregistrer_commande(commande("GSO0000001", "2026-08-21", [(*ROBE, 9, 54)]))
compta.enregistrer_commande(commande("GSO0000002", "2026-09-11", [(*ROBE, 10, 18), (*LAMPE, 6, 7)], frais=2.5))         # lampe remboursée
compta.enregistrer_commande(commande("GSO0000003", "2026-09-15", [(*LAMPE, 5, 18), (*LAMPE, 5, 18), (*JUPE, 10, 126)], frais=4))
b = compta.bilan()
par = {l["id"].split("#")[0]: l for l in b["lignes"]}
assert "ag-1" not in par
assert par["ag-2"]["cout"] == 12.5 and par["ag-2"]["benefice"] == 17.5, par["ag-2"]     # livraison payée = pour la robe gardée
ok("robe : l'achat d'avant septembre reste à la vente d'août, bénéfice 30 − 10 − 2,50 de livraison = 17,50 €")
assert par["ag-3"]["cout"] == 6 and par["ag-3"]["groupe"] == "encaissee"
assert par["ag-4"]["cout"] == 6 and par["ag-4"]["groupe"] == "en_cours", par["ag-4"]
assert par["ag-3"]["achat"]["id"] != par["ag-4"]["achat"]["id"]
ok("lampe : reconnue par le SKU puis par le lien ; un article acheté ne sert qu'à une vente, l'article remboursé à aucune")
assert {k: v["n"] for k, v in b["totaux"].items()} == {"encaissee": 2, "en_cours": 1, "sans_achat": 3, "a_acheter": 1, "annulee": 1, "a_verifier": 1, "ecartee": 0}, b["totaux"]
assert b["totaux"]["encaissee"]["benefice"] == 31.5 and b["totaux"]["en_cours"]["benefice"] == 19, b["totaux"]
assert [l["prix"] for l in b["lignes"] if l["titre"].startswith("Lot")] == [15.5, 15.5]
ok("annulée, suspendue, Temu, lot et article pas encore acheté : montrés à part, jamais dans le bénéfice")
assert [(a["suivi"], a["vente"], a["vente_etat"], a["cout"]) for a in b["restants"]] == [("retour", "Jupe annulée", "annulee", 12.0)], b["restants"]
assert b["achats"]["paye"] == 36.5 and b["achats"]["rembourses"] == 6, b["achats"]
ok("achats : livraison répartie au centime, remboursement déduit, jupe en retour rattachée à la vente annulée")

c = b["recap"]
liste = [l for l in b["lignes"] if l["groupe"] in compta.VENDU]
assert c["vendus"] == len(liste) == 7 and c["recolte"] == 136 and c["depense"] == 24.5 and c["benefice"] == 50.5, c
assert c["manquants"] == 4 and c["ventes_manquants"] == 61 and c["recolte"] - c["ventes_manquants"] - c["depense"] == c["benefice"], c
assert [l["date"] for l in liste] == sorted((l["date"] for l in liste), reverse=True)
ok("liste des articles vendus, dans l'ordre : les totaux du haut sont la somme des colonnes, 4 articles à remplir")

jour0 = lambda j: float(timegm(time.strptime(j, "%Y-%m-%d")))  # noqa: E731
p = compta.bilan(jour0("2026-09-10"), jour0("2026-09-13"))
assert [l["id"] for l in p["lignes"]] == ["ag-3#0", "ag-2#0"] and p["recap"]["recolte"] == 50 and p["recap"]["benefice"] == 31.5, p["recap"]
assert p["restants"] == [] and len(p["libres"]) == 1          # la jupe, achetée le 15, reste proposée dans « Corriger »
assert compta.bilan(jour0("2026-09-12") + 36000, jour0("2026-09-13"))["recap"]["vendus"] == 1 and compta.bilan(jour0("2026-09-12"), jour0("2026-09-12") + 36000)["recap"]["vendus"] == 0
assert compta.bilan(jour0("2026-12-01"), jour0("2026-12-02"))["recap"]["vendus"] == 0
ok("période choisie : liste et totaux suivent, mêmes achats en face des mêmes ventes, fin de période non comprise")

for mauvaise in (commande("GSO0000009", "2026-09-15", [(*ROBE, None, 18)]), commande("GSO0000009", "2026-09-15", [(*ROBE, 5, 18)], devise="USD"),
                 commande("../x", "2026-09-15", [])):
    try:
        compta.enregistrer_commande(mauvaise)
        raise SystemExit("commande illisible acceptée")
    except ValueError:
        pass
assert "pas comptée" in compta.enregistrer_commande(commande("GSO0000010", "2026-09-15", []))
ok("commande illisible, en dollars ou sans article : refusée ou signalée, jamais comptée en silence")

# ---- le site en ligne : l'employée n'y a pas accès, même avec l'accès complet
port = port_libre()
p = demarrer(DOSSIER, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "patron-123", "EMPLOYEE_PASSWORD": "employee-123",
                             "SCALENCY_API_KEY": "scal_live_test"})
try:
    base = f"http://127.0.0.1:{port}"
    ethan, emp, inconnu = Client(base), Client(base), Client(base)
    assert ethan.json("POST", "/api/connexion", {"mot_de_passe": "patron-123"})[0] == 200
    assert emp.json("POST", "/api/connexion", {"mot_de_passe": "employee-123"})[0] == 200
    for m, chemin, _, _ in compta.ROUTES:
        chemin = chemin.replace("\\", "")
        assert emp.json(m, chemin, {} if m == "POST" else None)[0] == 403, chemin
        assert inconnu.json(m, chemin, {} if m == "POST" else None)[0] == 401, chemin
    jeton = emp.json("GET", "/api/jeton-extension")[1]["jeton"]
    assert Client(base, {"X-Vinted-Session": jeton}).json("GET", "/api/compta/a-lire")[0] == 403
    ok("l'employée (et son extension) reçoit un refus sur chaque adresse de la comptabilité")

    ext = Client(base, {"X-Vinted-Session": ethan.json("GET", "/api/jeton-extension")[1]["jeton"], "Origin": "chrome-extension://abc"})
    a_lire = ext.json("GET", "/api/compta/a-lire")[1]
    assert a_lire["connues"]["GSO0000001"] == "s" and a_lire["depuis"] < jour("2026-08-01")
    ext.json("POST", "/api/compta/achats", {"debut": True})
    r = ext.json("POST", "/api/compta/achats", {"commandes": [commande("GSO0000011", "2026-09-19", [("1009", "sz9", 7, 18)]), {"no": "x"}], "total": 1, "faites": 1})
    assert r[0] == 200 and len(r[1]["refus"]) == 1, r
    ext.json("POST", "/api/compta/achats", {"fini": True})
    b = ethan.json("GET", "/api/compta")[1]
    assert b["achats"]["lecture"]["finie_le"] and len(b["achats"]["lecture"]["problemes"]) == 1 and len(b["restants"]) == 2
    ok("l'extension d'Ethan envoie ses commandes ; une commande illisible est signalée")

    temu = next(l["id"] for l in b["lignes"] if l["temu"])
    lots = [l["id"] for l in b["lignes"] if l["titre"].startswith("Lot")]
    libre = next(a["id"] for a in b["restants"] if a["commande"] == "GSO0000011")
    choix = lambda **c: ethan.json("POST", "/api/compta/vente", c)[0]  # noqa: E731
    assert choix(vente=temu, cout="3,20") == 200 and choix(vente=temu, cout="abc") == 400 and choix(vente="inconnue", cout="1") == 400
    assert choix(vente=lots[0], achat=libre) == 200 and choix(vente=lots[1], achat=libre) == 400
    assert choix(vente=lots[1], ecartee=True) == 200
    b = ethan.json("GET", "/api/compta")[1]
    assert b["totaux"]["encaissee"]["benefice"] == round(31.5 + 8.8 + 8.5, 2) and b["totaux"]["sans_achat"]["n"] == 0 and b["totaux"]["ecartee"]["n"] == 1, b["totaux"]
    assert b["recap"]["manquants"] == 1 and b["recap"]["benefice"] == round(50.5 + 8.8 + 8.5, 2), b["recap"]
    assert choix(vente=temu, auto=True) == 200 and ethan.json("GET", "/api/compta")[1]["totaux"]["sans_achat"]["n"] == 1
    ok("Corriger : prix tapé, achat choisi (une seule fois), vente écartée, retour au calcul automatique")

    dep = lambda **c: ethan.json("POST", "/api/compta/depense", c)[0]  # noqa: E731
    acte = lambda **c: ethan.json("POST", "/api/compta/depense/action", c)[0]  # noqa: E731
    assert dep(fixe=True, categorie="scalency", montant="49,90", debut="2026-10") == 200
    assert dep(fixe=True, categorie="claude", montant="20", debut="2026-09") == 200
    assert dep(fixe=False, categorie="emails", nom="10 boîtes", montant="12,50 €", debut="2026-10-31") == 200
    assert dep(fixe=False, categorie="autre", nom="=Imprimante", montant="80", debut="2026-11-01") == 200
    for faux in (dict(categorie="autre", montant="5", debut="2026-10-01"), dict(categorie="api", montant="-5", debut="2026-10-01"), dict(categorie="api", montant="nan", debut="2026-10-01"),
                 dict(categorie="api", montant="5", debut="2026-02-31"), dict(categorie="scalency", montant="5", debut="2026-10-01"), dict(fixe=True, categorie="claude", montant="5", debut="")):
        assert dep(**faux) == 400, faux
    paris = lambda j: jour0(j) - 3600  # noqa: E731  (minuit en France l'hiver)
    vue = lambda du, au: ethan.json("GET", f"/api/compta?de={paris(du)}&a={paris(au)}")[1]  # noqa: E731
    d = vue("2026-10-01", "2026-11-01")["depenses"]
    assert (d["du"], d["au"], d["fixes"], d["ponctuelles"]) == ("2026-10-01", "2026-10-31", 69.9, 12.5), d
    assert vue("2026-10-05", "2026-10-12")["depenses"]["total"] == 0 and vue("2026-09-01", "2026-10-01")["depenses"]["total"] == 20
    assert vue("2026-09-15", "2026-12-01")["depenses"]["total"] == round(49.9 * 2 + 20 * 2 + 12.5 + 80, 2)
    ident = {x["titre"]: x["id"] for x in d["liste"]}
    assert acte(id=ident["Abonnement Scalency"], quoi="arreter", mois="2026-10") == 200 and vue("2026-11-01", "2026-12-01")["depenses"]["fixes"] == 20
    assert acte(id=ident["Abonnement Scalency"], quoi="reprendre") == 200 and vue("2026-11-01", "2026-12-01")["depenses"]["fixes"] == 69.9
    assert dep(id=ident["Abonnement Claude"], fixe=True, categorie="claude", montant="22", debut="2026-09") == 200 and vue("2026-09-01", "2026-10-01")["depenses"]["fixes"] == 22
    assert acte(id=ident["10 boîtes"], quoi="supprimer") == 200 and acte(id=ident["10 boîtes"], quoi="supprimer") == 400
    ok("dépenses : abonnement compté le 1er de chaque mois, ponctuelle à sa date, arrêter, reprendre, modifier, supprimer")

    b = vue("2026-09-01", "2026-10-01")
    c, n = b["recap"], b["net"]
    assert n["ventes"] == round(c["recolte"] - c["ventes_manquants"], 2) and n["taux"] == 13.415
    assert n["cotisations"] == round(n["ventes"] * 0.12415, 2) and n["impot"] == round(n["ventes"] * 0.01, 2)
    assert n["net"] == round(c["benefice"] - n["cotisations"] - n["impot"] - 22, 2), n
    assert c["a_recevoir"] == 25 + 18 and n["encaisse"] == round(c["recolte"] - 43, 2)      # Temu sans prix d'achat : déjà versé quand même
    assert n["a_payer"] == round(n["encaisse"] * 0.13415, 2)
    lignes = [x.split(";") for x in ethan.req("GET", f"/api/compta/tableur.csv?de={paris('2026-09-01')}&a={paris('2026-10-01')}")[1].decode("utf-8-sig").splitlines()[1:]]
    assert round(sum(float(x[4].replace(",", ".")) for x in lignes if x[4]), 2) == n["net"]
    ok("vrai bénéfice = ventes − achats − cotisations − impôt − dépenses ; la colonne du fichier Excel donne le même total")

    code, csv, tetes = ethan.req("GET", "/api/compta/tableur.csv")
    texte = csv.decode("utf-8-sig")
    assert code == 200 and "attachment" in tetes["Content-Disposition"] and ";17,50;" in texte and "'=Bague Temu" in texte, texte
    ok("fichier Excel : virgules décimales, un titre ne devient jamais une formule")
    assert ethan.json("POST", "/api/compta/depuis", {"depuis": "2099-01-01"})[0] == 400
    assert ethan.json("POST", "/api/compta/depuis", {"depuis": "2026-08-01"})[0] == 200
    for _ in range(40):
        b = ethan.json("GET", "/api/compta")[1]
        if not b["perime"] and not b["en_cours"]:
            break
        time.sleep(0.25)
    assert not b["perime"] and b["depuis"] == "2026-09-01" and b["totaux"]["encaissee"]["n"] == 3, b["totaux"]
    aout = f"de={jour0('2026-08-01')}&a={jour0('2026-09-01')}"
    b = ethan.json("GET", "/api/compta?" + aout)[1]
    assert [l["id"] for l in b["lignes"]] == ["ag-1#0"] and b["recap"]["benefice"] == 21 and b["achats_a_relire"], b["recap"]
    ext.json("POST", "/api/compta/achats", {"debut": True})
    ext.json("POST", "/api/compta/achats", {"fini": True})
    assert not ethan.json("GET", "/api/compta?" + aout)[1]["achats_a_relire"]
    code, csv, tetes = ethan.req("GET", "/api/compta/tableur.csv?nom=2026-08-01-au-2026-08-31&" + aout)
    assert code == 200 and "2026-08-01-au-2026-08-31.csv" in tetes["Content-Disposition"] and ";21,00;" in csv.decode("utf-8-sig")
    assert ethan.json("GET", "/api/compta?de=abc")[0] == 400 and ethan.json("GET", "/api/compta?de=nan")[0] == 400
    ok("période d'avant septembre : ventes relues plus loin, achats à relire signalés, « Tout » part toujours du 1er septembre")
finally:
    p.terminate()
print("\nTout est bon.")
