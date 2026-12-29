"""Vraie date limite, ordre de priorité et attribution des articles reçus (demande d'Ethan, 2026-12-29).
Lancement : python tests/test_delais.py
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
os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-delais-"), "SCALENCY_API_KEY": "scal_live_test", "ANTHROPIC_API_KEY": "",
    "SCALENCY_BASE_URL": f"http://127.0.0.1:{serveur.server_address[1]}/api/pub/public_api/v1",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})
from vinted_auto import compta, db, delais, envoi  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


MAINTENANT = delais.ts("2026-12-29T18:00:00Z")
ETAPES = {}
ECHECS = "SHEIN-sr260309132953003275999"


def vente(no, date, deadline, sku=ECHECS, etapes=(), etat="to_order", statut="label_sent", titre="Jeu d'échecs", produit=None, compte="ineshabits"):
    faux_services.COMMANDES.append({
        "id": f"ag-{no}", "order_date": date, "title": titre, "account": compte, "subtotal": "25.00", "currency": "EUR", "state": etat,
        "normalized_status": statut, "status_fr": statut, "payout": None, "deadline": deadline, "has_label": True, "carrier": "Mondial Relay",
        "buyer_login": "a", "vinted_transaction_id": str(no), "extension": None,
        "items": [{"id": f"ag-{no}", "sku": sku, "title": titre, "selling_price": "25.00", "thumbnail": "", "supplier_link": None,
                   "vinted_id": None, "product": {"id": produit} if produit else None}]})
    ETAPES[f"ag-{no}"] = [{"key": k, "at": t} for k, t in etapes]


def achat(no, date, gid, sku, n=1, etat=18):
    compta.enregistrer_commande({"no": no, "date": delais.ts(date), "signature": "s", "devise": "EUR", "frais": 0, "articles": [
        {"goods_id": gid, "skus": [sku], "titre": "Shein", "variante": "", "photo": "", "quantite": n, "prix": 5, "etat": etat}]})


def lire(etapes=True):
    if etapes:
        delais.recevoir(ETAPES)
    compta.rafraichir()
    assert not compta.ETAT["erreur"], compta.ETAT
    return envoi.colis(MAINTENANT)


def noms(liste):
    return [c["commande"][3:] for c in liste]


def calcul(limite="", **etapes):
    return delais.delai({"limite": limite, "etapes": [{"key": k, "at": t} for k, t in etapes.items()]}, MAINTENANT)


# ---- G1, G2, G4 : la vraie date limite
d = calcul("2026-12-28T12:04:00Z", shipped="2026-12-28T00:05:58Z")
assert (d["cas"], d["limite_vraie"], d["annulation"]) == (1, "2027-01-01T00:05:58Z", "2026-12-31T23:05:58Z"), d
ok("25474352188 : « J'ai expédié » le 28/12, à déposer avant le 1er janvier 1h05 (Paris)")
d = calcul("2026-12-30T13:20:00Z", ext_accepted="2026-12-18T14:46:26Z")
assert (d["cas"], d["limite_vraie"], d["prolongee"]) == (2, "2027-01-05T01:20:00Z", True), d
ok("25343287231 : pas encore cliqué, limite estimée au 5 janvier, prolongée")
assert calcul("2026-12-29T11:36:00Z", shipped="2026-12-23T11:36:44Z")["limite_vraie"] == "2026-12-29T11:36:44Z"
ok("25337990077 : le 25 décembre compte comme un jour de semaine")
d = delais.delai({"limite": "", "etapes": [{"key": "shipped", "at": "2026-12-28T10:00:00Z"}, {"key": "shipped", "at": "2026-12-22T10:00:00Z"}]}, MAINTENANT)
assert d["limite_vraie"] == "2027-01-01T10:00:00Z"
ok("plusieurs « J'ai expédié » : le dernier compte")

# ---- G3 : un jeu d'échecs reçu
db.init()
vente(25343287231, "2026-12-16T13:20:08Z", "2026-12-30T13:20:00Z", etapes=[("ext_accepted", "2026-12-18T14:46:26Z")])
vente(25474352188, "2026-12-21T12:04:53Z", "2026-12-28T12:04:00Z", etapes=[("shipped", "2026-12-28T00:05:58Z")])
vente(25337990077, "2026-12-16T10:09:38Z", "2026-12-29T11:36:00Z", etat="cancelled", statut="cancelled")
achat("GSO0000001", "2026-12-18T10:00:00Z", "422804058", "sr260309132953003275999")
r = lire()
assert noms(r["prets"]) == ["25474352188"] and noms(r["manquants"]) == ["25343287231"], r
assert r["manquants"][0]["annulation"] == "2027-01-05T00:20:00Z" and r["manquants"][0]["articles"][0]["recus"] == 1
ok("un seul jeu d'échecs reçu : pour 25474352188 ; 25343287231 signalée sans article, avec sa date d'annulation")

# ---- « expired » dans Scalency n'est pas « annulée »
faux_services.COMMANDES[1]["state"] = "expired"
assert noms(lire()["prets"]) == ["25474352188"]
ok("vente que Scalency dit expirée mais encore à déposer : toujours là, avec ses étapes")

# ---- G6 : stabilité
db.ex("INSERT INTO envoi_faits(commande, quand) VALUES ('ag-25343287231', 1)")
r = lire()
assert noms(r["faits"]) == ["25343287231"] and not r["prets"] and noms(r["manquants"]) == ["25474352188"]
db.ex("DELETE FROM envoi_faits")
ok("« Déjà emballé » garde son article, même si une vente plus urgente attend")
envoi._enregistrer({"id": 1, "colis": [{"commande": "ag-25343287231"}], "etats": {}})
assert noms(lire()["prets"]) == ["25474352188"]
envoi._enregistrer({"id": 1, "colis": [{"commande": "ag-25343287231"}], "etats": {}, "regle": envoi.REGLE})
assert noms(lire()["prets"]) == ["25343287231"]
envoi._enregistrer({"id": 1, "colis": [{"commande": "ag-25343287231"}], "etats": {"ag-25343287231": "cote"}, "regle": envoi.REGLE})
assert noms(lire()["prets"]) == ["25474352188"]
envoi._enregistrer({})
ok("bordereau préparé : l'article reste attribué, sauf mis de côté ; une session d'avant la correction ne fige rien")

# ---- G5 : date pas à jour
vente(3, "2026-12-22T09:00:00Z", "2026-12-29T09:00:00Z")
r = lire()
assert noms(r["prets"]) == ["3"] and r["prets"][0]["cas"] == 3 and r["prets"][0]["urgent"] and noms(r["manquants"]) == ["25474352188", "25343287231"]
ok("pas de « J'ai expédié » et date passée : à vérifier, en premier, jamais écartée")
vente(4, "2026-09-03T09:00:00Z", "2026-09-10T09:00:00Z", etat="expired")
r = lire()
assert noms(r["prets"]) == ["3"] and noms(r["manquants"])[0] == "4"
ok("vente morte depuis des mois : montrée en premier, mais elle ne prend pas l'article d'une vente encore vivante")

# ---- le colis urgent part, sans être noté emballé : son article n'est pas proposé une 2e fois
del faux_services.COMMANDES[3:]
faux_services.COMMANDES[1].update(state="shipped", normalized_status="shipped")
r = lire()
assert not r["prets"] and "25343287231" in noms(r["inconnus"] + r["en_route"]), r
faux_services.COMMANDES[1].update(state="to_order", normalized_status="label_sent")
ok("article parti avec la vente urgente : plus proposé pour l'autre")

# ---- N exemplaires pour N ventes, égalité, SKU écrit autrement, vente sans SKU
vente(5, "2026-12-20T09:00:00Z", "2026-12-31T09:00:00Z", sku="shein- SR260309132953003275999 ")
vente(6, "2026-12-19T09:00:00Z", "2026-12-31T09:00:00Z")
vente(7, "2026-12-19T08:00:00Z", "2026-12-28T09:00:00Z", sku=None, etapes=[("shipped", "2026-12-27T21:01:00Z")])
achat("GSO0000002", "2026-12-22T10:00:00Z", "422804058", "sr260309132953003275999", n=2)
r = lire()
assert noms(r["prets"]) == ["25474352188", "25343287231", "6"], noms(r["prets"])
assert noms(r["manquants"]) == ["7", "5"]
ok("3 exemplaires : les 3 ventes les plus urgentes ; à égalité la plus ancienne ; sans SKU, après les autres")
achat("GSO0000003", "2026-12-22T10:00:00Z", "422804058", "sr260309132953003275999", n=2)
r = lire()
assert noms(r["prets"]) == ["25474352188", "25343287231", "6", "5"] and noms(r["douteux"]) == ["7"] and r["douteux"][0]["articles"][0]["confirmer"]
toutes = [c for k in ("prets", "douteux", "en_route", "inconnus", "faits") for c in noms(r[k])]
assert len(toutes) == len(set(toutes))
ok("vente sans SKU, même titre : « à confirmer » ; aucune vente en double")

# ---- compte bloqué
db.ex("INSERT INTO comptes(id, login, relie, statut) VALUES ('vt-9', 'compte_banni', 1, 'bloque')")
vente(8, "2026-12-20T09:00:00Z", "2026-12-28T09:00:00Z", compte="compte_banni")
r = lire()
assert noms(r["bannis"]) == ["8"] and len(r["prets"]) == 4
ok("compte banni : à part, il ne prend pas d'article")

# ---- étapes pas lues : les dernières connues servent, et c'est dit
delais.noter_erreur("Connecte-toi à Scalency")
r = lire(etapes=False)
assert delais.etat_lecture()["erreur"] and next(c for c in r["prets"] if c["commande"] == "ag-25474352188")["cas"] == 1
db.ex("DELETE FROM cache WHERE cle = 'envoi_etapes'")
r = lire(etapes=False)
assert r["prets"][0]["commande"] == "ag-25474352188" and r["prets"][0]["cas"] == 3 and not delais.etat_lecture()["a_jour"]
ok("étapes pas lues : signalé, et la vente urgente passe quand même en premier")
db.set_reglage("envoi_etapes_etat", "{}")
assert not delais.a_lire_auto("3.11.0") and delais.a_lire_auto("3.12.0") and not delais.a_lire_auto("3.12.0")
for faux in (None, [], {"ag-1": "x"}, {"ag-1": ["x"]}):
    try:
        delais.recevoir(faux)
    except ValueError:
        continue
    raise AssertionError(faux)
ok("lecture demandée à l'extension 3.12 seulement, toutes les 30 minutes ; réponse illisible refusée")
echo = {"initial_deadline": "2026-12-23T10:09:00Z", "new_deadline": "2026-12-29T11:36:00Z"}
assert delais.date_de_depot(echo, "2026-12-29T11:36:00Z")
assert not delais.date_de_depot({"initial_deadline": "2026-12-23T13:20:00Z", "new_deadline": "2026-12-30T13:20:00Z"}, "2026-12-30T13:20:00Z")
d = delais.delai({"limite": "2026-12-31T11:36:00Z", "etapes": None, "depot": True}, MAINTENANT)
assert (d["cas"], d["limite_vraie"]) == (1, "2026-12-31T11:36:00Z")
a, b = (delais.delai({"limite": x, "etapes": None}, MAINTENANT) for x in ("2026-12-28T12:04:00Z", "2026-12-29T09:00:00Z"))
assert a["cas"] == b["cas"] == 3 and delais.priorite(a, "2026-12-21") < delais.priorite(b, "2026-12-16")
ok("sans les étapes : la limite de dépôt de Vinted est reconnue, et les ventes à vérifier sont classées par limite probable")

# ---- F : relectures limitées
faux_services.COMMANDES.clear()
hier = lambda h: delais.iso(time.time() - h * 3600)  # noqa: E731
for n in range(12):
    vente(100 + n, hier(200 - n), hier(3))
vente(200, hier(300), hier(-90))
lire()
relire = lambda: delais.a_relire(envoi._unites().values())  # noqa: E731
lues = relire()
assert len(lues) == 10
lues += relire()
assert relire() == []
assert len(lues) == len(set(lues)) == 12 and lues[0] == "ag-100" and "ag-200" not in lues
ok("relecture demandée à Scalency : cas 3 seulement, 10 par passage, une fois toutes les 2 heures")
print("\nTout est bon.")
