"""Onglet « Envoi » : quels colis peuvent partir, bordereaux dans l'ordre de la session, accès réservé à Ethan.
Lancement : python tests/test_envoi.py
"""
import io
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
DOSSIER = tempfile.mkdtemp(prefix="va-envoi-")
SCALENCY = f"http://127.0.0.1:{serveur.server_address[1]}/api/pub/public_api/v1"
os.environ.update({
    "VINTED_AUTO_DONNEES": DOSSIER, "SCALENCY_BASE_URL": SCALENCY, "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from PIL import Image  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from vinted_auto import compta, db, envoi, panier  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def iso(j):
    return time.strftime("%Y-%m-%dT10:00:00Z", time.gmtime(time.time() - j * 86400))


def vente(n, j, sku="", limite=5, etat="to_order", statut="label_sent", bordereau=True, articles=None, lien="", vinted=""):
    """limite = dans combien de jours il faut envoyer"""
    articles = articles or [(sku, f"Vente {n}")]
    return {"id": f"ag-{n}", "order_date": iso(j), "title": f"Vente {n}", "account": "compte_un", "subtotal": f"{20 * len(articles):.2f}", "currency": "EUR",
            "state": etat, "normalized_status": statut, "status_fr": statut, "payout": None, "deadline": iso(-limite), "has_label": bordereau,
            "carrier": "Mondial Relay", "buyer_login": f"acheteur{n}", "vinted_transaction_id": f"2550000{n:04d}",
            "items": [{"id": f"ag-{n}-{k}", "sku": s or None, "title": t, "selling_price": "20.00", "thumbnail": f"https://images1.vinted.net/petite/{n}.jpeg",
                       "supplier_link": lien or None, "vinted_id": vinted or None} for k, (s, t) in enumerate(articles)]}


def commande(no, j, etat, articles):
    return {"no": no, "date": timegm(time.strptime(iso(j)[:19], "%Y-%m-%dT%H:%M:%S")), "signature": "s", "devise": "EUR", "frais": 0, "articles": [
        {"goods_id": g, "skus": [s], "titre": "Shein " + g, "variante": v, "photo": f"https://img.ltwebstatic.com/{g}_thumbnail_220x293.jpg", "quantite": q, "prix": 5, "etat": etat}
        for g, s, v, q in articles]}


def pdf(l, h):
    b = io.BytesIO()
    Image.new("RGB", (l, h), "white").save(b, "PDF", resolution=72)
    return b.getvalue()


faux_services.COMMANDES[:] = [
    vente(1, 5, "SHEIN-sh1", limite=2, vinted="501"), vente(2, 9, "SHEIN-sh1", limite=8),        # même statue, une seule livrée : la 1 est plus urgente, pas la plus ancienne
    vente(3, 6, "SHEIN-sh3", limite=4), vente(4, 6, "SHEIN-sh4", limite=3),                      # deux articles livrés
    vente(5, 4, "SHEIN-sh3", limite=9),                                                          # même article que la 3, livré aussi
    vente(6, 6, limite=1, articles=[("SHEIN-sh5", "Haut"), ("SHEIN-sh6", "Bas")]),               # lot : un livré, un en route
    vente(7, 2, "SHEIN-sh7", limite=6),                                                          # achat bien plus vieux que la vente
    vente(8, 3, "", limite=6), vente(9, 3, "TEMU-601", limite=6),                                # sans SKU ; Temu
    vente(10, 7, "SHEIN-sh3", etat="shipped", statut="shipped"), vente(11, 7, "SHEIN-sh4", etat="cancelled", statut="cancelled"),
    vente(12, 6, "SHEIN-sh12", limite=7, bordereau=False),
    vente(13, 6, "SHEIN-sh13", limite=7),                                                        # bordereau annoncé mais introuvable
]
for n, (l, h) in {1: (283, 425), 2: (283, 425), 3: (595, 842), 4: (842, 595), 5: (283, 425), 7: (283, 425), 8: (283, 425)}.items():
    faux_services.BORDEREAUX[f"ag-{n}"] = pdf(l, h)
db.init()
compta.rafraichir()
assert not compta.ETAT["erreur"], compta.ETAT
r = envoi.colis()
assert not r["prets"] and len(r["inconnus"]) == 11
ok("rien de commandé sur Shein : aucun colis à envoyer")

for c in (commande("GSO0000001", 8, 18, [("1001", "sh1", "Gros or", 1)]), commande("GSO0000002", 4, 16, [("1001", "sh1", "Gros or", 1)]),
          commande("GSO0000003", 5, 18, [("3003", "sh3", "Noir", 1), ("4004", "sh4", "", 1), ("5005", "sh5", "S", 1), ("1212", "sh12", "", 1), ("1313", "sh13", "", 1)]),
          commande("GSO0000004", 6, 18, [("3003", "sh3", "Noir", 1)]), commande("GSO0000005", 5, 23, [("6006", "sh6", "M", 1)]),
          commande("GSO0000006", 30, 18, [("7007", "sh7", "", 1)]), commande("GSO0000007", 3, 18, [("3003", "sh3", "Noir", 1)])):
    compta.enregistrer_commande(c)


def noms(liste):
    return [c["commande"][3:] for c in liste]


# un article acheté une seule fois mais vendu deux fois : la 4.51.0 plantait ici, et tout le site avec
faux_services.COMMANDES.append(vente(20, 1, "SHEIN-sh4", limite=9))
compta.rafraichir()
r = envoi.colis()
assert "4" in noms(r["prets"]) and "20" in noms(r["inconnus"]), r
faux_services.COMMANDES.pop()
compta.rafraichir()
ok("vendu deux fois, acheté une fois : la plus urgente est prête, l'autre attend")

r = envoi.colis()
assert noms(r["prets"]) == ["1", "4", "3", "12", "13", "5"], noms(r["prets"])
ok("livré et pas envoyé = à envoyer ; le plus urgent d'abord ; envoyé et annulé absents")
assert "2" in noms(r["en_route"]) and "6" in noms(r["en_route"])
assert "2" in noms(r["manquants"])
ok("une statue livrée pour deux ventes : elle va à la vente la plus urgente, l'autre est signalée sans article ; un lot attend que tout soit arrivé")
assert noms(r["douteux"]) == ["7"] and sorted(noms(r["inconnus"])) == ["8", "9"]
ok("achat plus vieux que la vente, sans SKU, Temu : à part, jamais supposés chez toi")
assert {l["id"] for l in panier.besoins()["acheter"]} >= {"ag-8#0"} and not any(l["id"] == "ag-1#0" for l in panier.besoins()["acheter"])
ok("« À acheter » inchangé")

port = port_libre()
p = demarrer(DOSSIER, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "patron-123", "EMPLOYEE_PASSWORD": "employee-123", "SCALENCY_API_KEY": "scal_live_test"})
try:
    base = f"http://127.0.0.1:{port}"
    ethan, emp = Client(base), Client(base)
    assert ethan.json("POST", "/api/connexion", {"mot_de_passe": "patron-123"})[0] == 200
    assert emp.json("POST", "/api/connexion", {"mot_de_passe": "employee-123"})[0] == 200
    for m, chemin, _, _ in envoi.ROUTES:
        assert emp.json(m, chemin, {} if m == "POST" else None)[0] == 403, chemin
    ok("l'employée n'a accès à aucune adresse de l'onglet (adresses des acheteurs)")

    etat = lambda c: c.json("GET", "/api/etat")[1]  # noqa: E731
    e = etat(ethan)
    assert e["envoi"]["prets"] == 6 and e["compteurs"]["envoi"] == 6 and e["envoi"]["urgents"] == 0, e["envoi"]
    e = etat(emp)
    assert e["envoi"] is None and "envoi" not in e["compteurs"]
    ok("alerte « colis arrivés » pour Ethan seulement")
    poster = lambda chemin, **c: ethan.json("POST", "/api/envoi/" + chemin, c)  # noqa: E731
    lire = lambda: ethan.json("GET", "/api/envoi")[1]  # noqa: E731
    assert poster("choix", commande="ag-8", etat="ai")[0] == 200 and poster("choix", commande="ag-5", etat="pas")[0] == 200
    assert poster("choix", commande="inconnue", etat="ai")[0] == 400
    r = lire()
    assert etat(ethan)["envoi"]["prets"] == len(r["prets"])
    assert "8" in noms(r["prets"]) and "5" not in noms(r["prets"]) and "5" in noms(r["inconnus"])
    assert poster("choix", commande="ag-5", etat="")[0] == 200 and "5" in noms(lire()["prets"])
    ok("« Je l'ai », « Je ne l'ai pas » et retour en arrière")

    # la statue livrée est partie dans le colis 2, fait sans le logiciel
    assert poster("choix", commande="ag-1", etat="pas")[0] == 200 and "1" in noms(lire()["inconnus"])
    assert poster("choix", commande="ag-2", etat="ai")[0] == 200
    r = lire()
    assert "2" in noms(r["prets"]) and "1" in noms(r["en_route"]), r
    assert poster("choix", commande="ag-2", etat="")[0] == 200
    r = lire()
    assert "1" in noms(r["prets"]) and "2" in noms(r["en_route"])
    ok("« Je l'ai » sur une vente : la statue livrée est pour elle ; « Je ne l'ai pas » s'efface quand l'article de la vente est en route")
    assert poster("fait", commande="ag-2", etat="fait")[0] == 200 and poster("fait", commande="inconnue", etat="fait")[0] == 400
    assert poster("fait", commande="ag-1", etat="cote")[0] == 400
    r = lire()
    assert noms(r["faits"]) == ["2"] and "1" in noms(r["en_route"]) and "2" not in noms(r["prets"] + r["en_route"])
    ok("« Déjà emballé » : le colis quitte la liste et sa statue n'est pas proposée pour l'autre vente")
    deux = next(x for x in faux_services.COMMANDES if x["id"] == "ag-2")

    def statut(**k):
        deux.update(k)
        ethan.json("POST", "/api/compta/actualiser", {})
        time.sleep(1.5)
        return lire()
    r = statut(state="shipped", normalized_status="shipped")
    assert not r["faits"] and "1" in noms(r["en_route"]) and "1" not in noms(r["prets"]), r
    assert poster("fait", commande="ag-2", etat="")[0] == 200 and "1" in noms(lire()["en_route"])
    ok("une fois ce colis parti, noté ou non, l'autre vente attend toujours sa statue")
    r = statut(state="to_order", normalized_status="label_sent")
    assert "1" in noms(r["prets"]) and "2" in noms(r["en_route"])

    achat = next(a["id"] for a in compta.unites_achetees() if a["goods_id"] == "7007")
    assert ethan.json("POST", "/api/compta/vente", {"vente": "ag-9#0", "achat": achat})[0] == 200
    r = lire()
    assert "9" in noms(r["prets"]) and "7" in noms(r["inconnus"])
    assert ethan.json("POST", "/api/compta/vente", {"vente": "ag-9#0", "auto": True})[0] == 200
    ok("achat choisi par Ethan dans Comptabilité : le colis passe à envoyer, sans SKU commun")

    assert ethan.req("GET", "/api/envoi/bordereaux.pdf")[0] == 400
    prets = lire()["prets"]

    def lot(commandes):
        code, r = poster("bordereaux", commandes=commandes)
        assert code == 200, r
        for _ in range(80):
            r = lire()
            if not r["lot"]["en_cours"]:
                break
            time.sleep(0.1)
        assert not r["lot"]["erreur"], r["lot"]
        return r["session"], PdfReader(io.BytesIO(ethan.req("GET", "/api/envoi/bordereaux.pdf")[1]))

    s, doc = lot([c["commande"] for c in reversed(prets)])
    ordre = [c["commande"] for c in s["colis"]]
    assert ordre == [c["commande"] for c in prets if c["commande"] not in ("ag-12", "ag-13")], ordre
    assert len(doc.pages) == len(ordre)
    for page, c in zip(doc.pages, s["colis"]):
        t = page.extract_text()
        assert t.strip() == c["transaction"], t
        assert abs(float(page.mediabox.width) - 283.5) < 1 and abs(float(page.mediabox.height) - 425.2) < 1
    ok("PDF et session dans le même ordre, avec le numéro de transaction et rien d'autre en bas")
    assert [x["commande"] for x in s["rates"]] == ["ag-13"] and "pas encore reçu" in s["rates"][0]["raison"]
    ok("bordereau introuvable : hors du PDF ET hors de la session, et signalé")
    assert not any("mark_printed" in q for _, q in faux_services.JOURNAL["bordereaux"]) and not faux_services.JOURNAL.get("bordereaux_demandes")
    ok("rien n'est noté imprimé ni demandé à Vinted sans un clic")
    s4, _ = lot(ordre)
    assert [c["commande"] for c in s4["colis"]] == ordre

    assert poster("fait", session=s["id"], commande=ordre[0], etat="fait")[0] == 400
    assert poster("fait", session=s4["id"], commande=ordre[0], etat="fait")[0] == 200
    assert poster("fait", session=s4["id"], commande=ordre[1], etat="cote")[0] == 200
    r = lire()
    assert r["session"]["etats"] == {ordre[0]: "fait", ordre[1]: "cote"}
    assert [c["commande"] for c in r["faits"]] == [ordre[0]] and ordre[1] in [c["commande"] for c in r["prets"]]
    ok("colis fait : quitte la liste ; mis de côté : y reste ; ancien lot refusé")
    assert poster("fait", commande=ordre[0], etat="")[0] == 200 and ordre[0] in [c["commande"] for c in lire()["prets"]]
    ok("un colis fait par erreur se remet dans la liste")

    c = next(x for x in faux_services.COMMANDES if x["id"] == ordre[2])
    c.update(state="cancelled", normalized_status="cancelled")
    ethan.json("POST", "/api/compta/actualiser", {})
    for _ in range(40):
        time.sleep(0.2)
        s = lire()["session"]
        if s["colis"][2]["alerte"]:
            break
    assert s["colis"][2]["alerte"] == "annulee"
    ok("vente annulée après l'impression : signalée pendant la session")
    assert poster("demander", commande="ag-12")[1]["message"] == "Demande envoyée." and faux_services.JOURNAL["bordereaux_demandes"] == ["ag-12"]
    ok("« Obtenir le bordereau » passe par Scalency")
finally:
    p.terminate()
print("\nTout est bon.")
