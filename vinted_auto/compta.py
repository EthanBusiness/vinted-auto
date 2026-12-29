"""Onglet « Comptabilité » (Ethan seul) : ce qui a été vendu (Scalency) rapproché de ce qui a été payé (Shein).

- Ventes : GET /orders de Scalency, relues en arrière-plan.
- Achats : les commandes Shein d'Ethan, lues par l'extension Chrome dans SA session Shein (extension/achats.js).
  Aucun mot de passe Shein ne passe par ici. Prix retenu = ce qui a été payé après bons de réduction, livraison répartie.
- Rapprochement : un article acheté = une seule vente, par SKU (goods_sn) ou numéro de fiche (goods_id).

La page = la liste de tous les articles VENDUS (demande d'Ethan, 2026-12-22), chacun avec son prix de vente, puis son prix
d'achat retrouvé sur Shein. Pas retrouvé (Temu, autre SKU, pas encore acheté) : signalé dans la liste, et Ethan tape le prix.
Rien n'est estimé : sans prix d'achat, pas de bénéfice pour cette ligne, et la page dit combien de lignes attendent.
"""
import csv
import io
import json
import re
import threading
import time
from calendar import timegm
from collections import defaultdict

from . import atelier, config, db, delais, depenses, scalency, ventes

FRAICHEUR = 15 * 60
MARGE_AVANT = 62 * 86400     # on lit aussi ce qui précède la date de départ, pour ne pas attribuer un vieil achat à une vente récente
MAX_PAGES = 100
ETAT = {"en_cours": False, "erreur": ""}
_verrou = threading.Lock()

# État d'un article dans une commande Shein (relevé sur de vraies commandes le 2026-12-22)
REMBOURSE = 7                # « Remboursé » (ou commande annulée)
RETOUR = (126, 127, 172)     # « Retour en cours »
LIVRE = (18, 54)             # colis signé (18 dans le détail d'une commande, 54 dans la liste) ; 16 = expédié, 23 = en préparation


def _nombre(v):
    try:
        return round(float(str(v).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return None


def _ts(iso: str) -> float:
    try:
        return float(timegm(time.strptime((iso or "")[:19], "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return 0.0


def depuis() -> str:
    return db.reglage("compta_depuis")


def debut_lecture() -> float:
    """Jusqu'où lire ventes et achats : le départ des comptes, ou plus loin si Ethan a demandé une période plus ancienne."""
    return _ts(min(depuis(), db.reglage("compta_lire_depuis") or depuis()) + "T00:00:00") - MARGE_AVANT


# ---------------------------------------------------------------- ventes (Scalency)

def famille(o: dict) -> str:
    """encaissee / en_cours / annulee / a_verifier d'après l'état de la commande Scalency."""
    etat, statut = o.get("state") or "", o.get("normalized_status") or ""
    if "cancelled" in (etat, statut):
        return "annulee"
    if etat in ("suspended", "expired") or statut in ("suspended", "returning"):
        return "a_verifier"
    if statut == "completed":
        return "encaissee"
    if etat in ("to_order", "ready", "late", "active", "shipped", "handled") or \
            statut in ("payment_received", "label_sent", "label_ordering", "packed", "shipped", "ready_for_pickup", "delivered"):
        return "en_cours"
    return "a_verifier"      # état inconnu : montré à part, jamais compté en silence


def unites_vendues(o: dict, etapes: list | None = None) -> list:
    """Une ligne par article vendu. Un lot dont Scalency ne donne pas le prix par article est partagé à parts égales."""
    items = o.get("items") or [o]
    total = _nombre(o.get("payout"))
    if total is None:
        total = _nombre(o.get("subtotal"))
    prix = [_nombre(i.get("selling_price")) for i in items]
    if len(items) == 1:
        prix = [total if total is not None else prix[0]]
    elif total is not None and (None in prix or abs(sum(prix) - total) > 0.02):
        parts = [round(total / len(items), 2)] * len(items)
        parts[-1] = round(total - sum(parts[:-1]), 2)
        prix = parts
    res = []
    for n, (i, p) in enumerate(zip(items, prix)):
        res.append({
            "id": f"{o.get('id')}#{n}", "date": o.get("order_date") or "", "compte": o.get("account") or "",
            "titre": i.get("title") or o.get("title") or "", "photo": i.get("thumbnail") or "",
            "sku": i.get("sku") or "", "lien": i.get("supplier_link") or "", "vinted_id": str(i.get("vinted_id") or ""),
            "prix": p, "devise": o.get("currency") or "EUR", "famille": famille(o),
            "envoyee": o.get("state") == "shipped" or o.get("normalized_status") in ("shipped", "delivered", "ready_for_pickup", "completed"),
            # colis pas encore préparé : l'article est peut-être à acheter (onglet « À acheter »)
            "a_preparer": o.get("state") in ("to_order", "ready", "late", "active") and o.get("normalized_status") != "packed",
            "statut": o.get("status_fr") or o.get("status") or "", "transaction": str(o.get("vinted_transaction_id") or ""),
            # pour l'onglet « Envoi »
            "commande": str(o.get("id") or ""), "limite": o.get("deadline") or "", "bordereau": bool(o.get("has_label")),
            "transporteur": o.get("carrier") or "", "acheteur": o.get("buyer_login") or "",
            "etapes": etapes, "depot": delais.date_de_depot(o.get("extension"), o.get("deadline")),
            "prolongee": (o.get("extension") or {}).get("status") == "accepted",
            # l'état « expired » de Scalency ne veut pas dire annulée : il s'appuie sur la deadline, parfois pas à jour
            "a_envoyer": o.get("normalized_status") in delais.A_ENVOYER and o.get("state") not in ("cancelled", "suspended", "shipped"),
            "produit": str((i.get("product") or {}).get("id") or ""),
            "prix_scalency": _nombre(i.get("purchase_price") or (i.get("product") or {}).get("purchase_price")),
        })
    return res


def rafraichir():
    with _verrou:
        if ETAT["en_cours"]:
            return
        ETAT.update(en_cours=True, erreur="")
    try:
        if delais.relire(_lire_ventes()):      # dates pas à jour : relues par Scalency, donc on relit la liste
            _lire_ventes()
    except scalency.ErreurScalency as e:
        ETAT["erreur"] = str(e)
    except Exception as e:  # noqa
        ETAT["erreur"] = "Lecture des ventes impossible : " + str(e)
        atelier.log_erreur("lecture des ventes (comptabilité)", e)
    finally:
        ETAT["en_cours"] = False


def _lire_ventes() -> list:
    debut = debut_lecture()
    limite = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(debut))
    params, vues, complet = {"state": "all", "limit": 100}, {}, False
    for _ in range(MAX_PAGES):
        r = scalency.appel("GET", "/orders", params=params)
        page = r.get("data", [])
        for o in page:
            if (o.get("order_date") or "") >= limite:
                vues[str(o.get("id"))] = o
        if not r.get("has_more") or not r.get("next_cursor") or (page and (page[-1].get("order_date") or "") < limite):
            complet = True
            break
        params["cursor"] = r["next_cursor"]
    if not complet:
        raise RuntimeError("trop de ventes à lire, choisis une date de départ plus récente.")
    etapes = delais.lire_etapes()
    unites = [u for c, o in vues.items() for u in unites_vendues(o, etapes.get(c))]
    db.cache_set("compta_ventes", {"debut": debut, "unites": unites})
    return unites


def lancer_rafraichir():
    if not ETAT["en_cours"]:
        threading.Thread(target=rafraichir, daemon=True).start()


# ---------------------------------------------------------------- achats (Shein, envoyés par l'extension)

# Relecture automatique toutes les 2 heures en journée (Ethan veut savoir vite ce qui est livré). Pas plus : Shein affiche une
# vérification si on vient trop souvent.
HEURES_ACHATS = (9, 11, 13, 15, 17, 19, 21)
ACHATS_AUTO = {"prochain": 0.0}      # pas de nouvelle demande avant (une lecture vient d'être confiée à un Chrome)


def dernier_passage(t: float) -> float:
    """La dernière heure de relecture prévue avant t (celle de 21 h la veille si on est le matin)."""
    a, m, j = time.localtime(t)[:3]
    return max(x for x in (time.mktime((a, m, j - veille, h, 0, 0, 0, 0, -1)) for veille in (0, 1) for h in HEURES_ACHATS) if x <= t)


def achats_a_relire_auto() -> bool:
    """Vrai si l'extension doit relire les commandes Shein toute seule. PC éteint à l'heure prévue : ce sera dès que Chrome est ouvert.
    La toute première lecture reste un clic d'Ethan (elle est longue)."""
    now = time.time()
    lecture = json.loads(db.reglage("compta_lecture") or "{}")
    if not lecture.get("finie_le") or lecture["finie_le"] >= dernier_passage(now):
        return False
    if lecture.get("en_cours") and now - lecture.get("maj", 0) < 180:
        return False
    with _verrou:
        if now < ACHATS_AUTO["prochain"]:
            return False
        ACHATS_AUTO["prochain"] = now + 600
    return True


def _texte(v, n=200) -> str:
    return str(v if v is not None else "")[:n]


def enregistrer_commande(c: dict) -> str:
    """Une commande Shein lue par l'extension. Refusée si elle est incomplète : mieux vaut un achat manquant (montré) qu'un prix faux.
    Renvoie une remarque à montrer à Ethan, ou ''."""
    no = _texte(c.get("no"), 40)
    date, frais = _nombre(c.get("date")), _nombre(c.get("frais"))
    if not re.fullmatch(r"[A-Z0-9]{8,40}", no) or not date or frais is None or frais < 0:
        raise ValueError("Commande Shein illisible.")
    if (c.get("devise") or "EUR") != "EUR":
        raise ValueError(f"La commande Shein {no} n'est pas en euros.")
    articles = []
    for a in c.get("articles") or []:
        prix, etat = _nombre(a.get("prix")), _nombre(a.get("etat"))
        qte = int(_nombre(a.get("quantite")) or 0)
        if prix is None or prix < 0 or etat is None or not 1 <= qte <= 200:
            raise ValueError(f"Commande Shein {no} : article illisible.")
        articles += [{"goods_id": _texte(a.get("goods_id"), 30), "skus": [_texte(s, 60) for s in (a.get("skus") or [])[:4] if s],
                      "titre": _texte(a.get("titre")), "variante": _texte(a.get("variante"), 100), "photo": _texte(a.get("photo"), 400),
                      "prix": prix, "etat": int(etat)}] * qte
    db.ex("INSERT INTO achats(no, date, signature, frais, articles, lu) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(no) DO UPDATE SET "
          "date = excluded.date, signature = excluded.signature, frais = excluded.frais, articles = excluded.articles, lu = excluded.lu",
          (no, date, _texte(c.get("signature"), 2000), frais, json.dumps(articles, ensure_ascii=False), time.time()))
    return "" if articles else f"Commande Shein {no} sans article (abonnement ou carte Shein ?) : pas comptée."


def unites_achetees() -> list:
    """Une ligne par article acheté, livraison de la commande répartie entre les articles gardés."""
    res = []
    for c in db.q("SELECT * FROM achats WHERE date >= ? ORDER BY date, no", (debut_lecture(),)):
        articles = json.loads(c["articles"])
        gardes = [a for a in articles if a["etat"] != REMBOURSE]
        base = sum(a["prix"] for a in gardes)
        reste = round(c["frais"], 2)
        for n, a in enumerate(articles):
            part = 0.0
            if a["etat"] != REMBOURSE and gardes:
                dernier = a is gardes[-1] and n == max(i for i, x in enumerate(articles) if x["etat"] != REMBOURSE)
                part = round(reste, 2) if dernier else round(c["frais"] * (a["prix"] / base if base else 1 / len(gardes)), 2)
                reste -= part
            res.append(dict(a, id=f"{c['no']}#{n}", commande=c["no"], date=c["date"], cout=round(a["prix"] + part, 2),
                            suivi="rembourse" if a["etat"] == REMBOURSE else "retour" if a["etat"] in RETOUR else "garde"))
    return res


# ---------------------------------------------------------------- rapprochement

def _sn(sku: str) -> str:
    """« SHEIN-sz2607… » (Vinted Auto) et « sz2607… » (annonces d'avant) désignent le même article."""
    return re.sub(r"^SHEIN-", "", re.sub(r"\s+", "", sku or ""), flags=re.I).lower()


def rapprocher(vendus: list, achetes: list, manuels: dict) -> dict:
    """{id de vente: {"cout", "source", "achat"}}. Chaque article acheté ne sert qu'une fois."""
    connus = ventes.Cles()
    gid_de = {_sn(s): g for s, g in connus.sku_vers_gid.items() if s.upper().startswith("SHEIN-")}
    for a in achetes:
        for s in a["skus"]:
            if a["goods_id"]:
                gid_de[_sn(s)] = a["goods_id"]

    def cle_vente(v):
        if v["sku"].upper().startswith("TEMU-") or atelier.boutique(v["lien"]) == "temu":
            return ""
        gid = atelier.goods_id_de(v["lien"]) if atelier.boutique(v["lien"]) == "shein" else ""
        gid = gid or gid_de.get(_sn(v["sku"]), "")
        if not gid and v["vinted_id"] in connus.produit_par_vinted:
            pid = connus.produit_par_vinted[v["vinted_id"]]
            p = db.q1("SELECT lien FROM produits WHERE id = ?", (pid,))
            if p and atelier.boutique(p["lien"] or "") == "shein":
                gid = connus.gid_du_produit.get(pid, "")
        return gid or _sn(v["sku"])

    res, par_id, libres = {}, {a["id"]: a for a in achetes}, defaultdict(list)
    pris = set()
    for v in vendus:           # d'abord les choix d'Ethan : ils passent avant tout
        m = manuels.get(v["id"])
        if not m:
            continue
        a = par_id.get(m["achat"]) if m["achat"] else None
        if a and a["id"] not in pris and a["suivi"] != "rembourse":
            pris.add(a["id"])
            res[v["id"]] = {"cout": a["cout"], "source": "choisi", "achat": a}
        elif not m["achat"] and m["cout"] is not None:
            res[v["id"]] = {"cout": m["cout"], "source": "saisi", "achat": None}
    for a in achetes:
        if a["suivi"] == "garde" and a["id"] not in pris:
            libres[a["goods_id"] or (_sn(a["skus"][0]) if a["skus"] else "")].append(a)

    # Les ventes réelles d'abord ; les annulées prennent ensuite ce qui reste (article acheté puis vente annulée).
    # Ethan achète APRÈS la vente : on prend le premier achat qui suit, sinon un article déjà en stock.
    # Dates décroissantes pour le stock : l'achat le plus proche avant la vente.
    ordre = sorted((v for v in vendus if v["id"] not in res), key=lambda v: v["date"])
    for reelles in (True, False):
        if not reelles:      # un article en cours de retour chez Shein vient forcément d'une vente annulée
            for a in achetes:
                if a["suivi"] == "retour" and a["id"] not in pris:
                    libres[a["goods_id"] or (_sn(a["skus"][0]) if a["skus"] else "")].append(a)
            for pile in libres.values():
                pile.sort(key=lambda a: a["date"])
        for apres in (True, False):
            for v in ordre:
                if v["id"] in res or (v["famille"] != "annulee") != reelles:
                    continue
                pile = libres.get(cle_vente(v) or "-") or []
                t = _ts(v["date"]) - 86400
                bons = [a for a in pile if (a["date"] >= t) == apres]
                if bons:
                    a = bons[0] if apres else bons[-1]
                    pile.remove(a)
                    pris.add(a["id"])
                    res[v["id"]] = {"cout": a["cout"], "source": "sku", "achat": a}
    return res


def _somme(l) -> float:
    return round(sum(x or 0 for x in l), 2)


VENDU = ("encaissee", "en_cours", "sans_achat", "a_acheter")      # les ventes de la liste ; les autres (annulées…) sont à part


def recapitulatif(lignes: list) -> dict:
    """Les totaux du haut de la page : la somme des colonnes de la liste. Le bénéfice ne porte que sur les lignes complètes."""
    vendus = [l for l in lignes if l["groupe"] in VENDU]
    complets = [l for l in vendus if l["cout"] is not None]
    manquants = [l for l in vendus if l["cout"] is None]
    return {"recolte": _somme(l["prix"] for l in vendus), "vendus": len(vendus),
            "a_recevoir": _somme(l["prix"] for l in vendus if l["famille"] != "encaissee"),
            "depense": _somme(l["cout"] for l in complets), "complets": len(complets),
            "benefice": _somme(l["benefice"] for l in complets),
            "manquants": len(manquants), "ventes_manquants": _somme(l["prix"] for l in manquants)}


def bilan(de: float | None = None, a_: float | None = None) -> dict:
    """de / a_ : période regardée (secondes, fin non comprise), par défaut tout depuis le départ des comptes. Le rapprochement
    porte toujours sur tout ce qui a été lu : la période ne change pas quel achat va avec quelle vente."""
    c = db.q1("SELECT valeur, quand FROM cache WHERE cle = 'compta_ventes'")
    if not c:
        return {"pret": False}
    cache = json.loads(c["valeur"])
    perime = cache["debut"] > debut_lecture()          # date de départ reculée : il manque des ventes dans la dernière lecture
    vendus = cache["unites"]
    achetes = unites_achetees()
    manuels = {m["vente"]: m for m in db.q("SELECT * FROM compta_manuel")}
    liens = rapprocher(vendus, achetes, manuels)
    t0 = _ts(depuis() + "T00:00:00") if de is None else de
    t1 = float("inf") if a_ is None else a_

    lignes = []
    for v in vendus:
        if not t0 <= _ts(v["date"]) < t1:
            continue
        r = liens.get(v["id"])
        cout = r["cout"] if r else None
        calculable = v["prix"] is not None and v["devise"] == "EUR"
        compte = v["famille"] in ("encaissee", "en_cours") and calculable
        a = (r or {}).get("achat")
        l = dict(v, cout=cout, source=(r or {}).get("source", ""), ecartee=bool((manuels.get(v["id"]) or {}).get("ecartee")),
                 benefice=round(v["prix"] - cout, 2) if compte and cout is not None else None,
                 temu=v["sku"].upper().startswith("TEMU-") or atelier.boutique(v["lien"]) == "temu",
                 achat={"id": a["id"], "commande": a["commande"], "date": a["date"], "titre": a["titre"], "variante": a["variante"],
                        "sku": a["skus"][0] if a["skus"] else "", "retour": a["suivi"] == "retour"} if a else None)
        if not calculable and v["famille"] != "annulee":
            l["famille"] = "a_verifier"
        l["groupe"] = "ecartee" if l["ecartee"] else l["famille"] if l["famille"] in ("annulee", "a_verifier") else \
            l["famille"] if cout is not None else "sans_achat" if v["envoyee"] else "a_acheter"
        lignes.append(l)
    lignes.sort(key=lambda l: l["date"], reverse=True)

    # Achats de la période qui ne servent à aucune vente comptée (stock, vente annulée, suspendue ou écartée)
    ecartees = {m["vente"] for m in manuels.values() if m["ecartee"]}
    vente_de = {r["achat"]["id"]: v for v in vendus for r in [liens.get(v["id"])] if r and r["achat"]}
    libres = []
    for a in achetes:
        v = vente_de.get(a["id"])
        if a["suivi"] == "rembourse" or (v and v["famille"] in ("encaissee", "en_cours") and v["id"] not in ecartees):
            continue
        libres.append({k: a[k] for k in ("id", "commande", "date", "titre", "variante", "photo", "cout", "suivi")} |
                      {"sku": a["skus"][0] if a["skus"] else "", "vente": v["titre"] if v else "",
                       "vente_etat": "" if not v else "ecartee" if v["id"] in ecartees else v["famille"]})
    libres.sort(key=lambda a: a["date"], reverse=True)
    restants = [a for a in libres if t0 <= a["date"] < t1]

    def g(nom):
        return [l for l in lignes if l["groupe"] == nom]

    def total(nom):
        return {"n": len(g(nom)), "ventes": _somme(l["prix"] for l in g(nom)), "cout": _somme(l["cout"] for l in g(nom)),
                "benefice": _somme(l["benefice"] for l in g(nom))}

    periode = [a for a in achetes if t0 <= a["date"] < t1]
    etat_achats = json.loads(db.reglage("compta_lecture") or "{}")
    recap = recapitulatif(lignes)
    frais = depenses.total(t0, a_)
    lu_depuis = etat_achats.get("lu_depuis", _ts(depuis() + "T00:00:00") - MARGE_AVANT)
    return {
        "pret": True, "perime": perime, "age": int(time.time() - c["quand"]), "depuis": depuis(),
        "achats_a_relire": bool(etat_achats.get("finie_le")) and lu_depuis > max(debut_lecture(), t0 - MARGE_AVANT),
        "totaux": {n: total(n) for n in ("encaissee", "en_cours", "sans_achat", "a_acheter", "annulee", "a_verifier", "ecartee")},
        "recap": recap, "depenses": frais,
        "net": depenses.vrai_benefice(recap["recolte"] - recap["ventes_manquants"], recap["depense"], recap["recolte"] - recap["a_recevoir"], frais["total"]),
        "lignes": lignes, "restants": restants, "libres": libres,
        "achats": {"articles": len([a for a in periode if a["suivi"] != "rembourse"]),
                   "paye": _somme(a["cout"] for a in periode if a["suivi"] != "rembourse"),
                   "rembourses": _somme(a["cout"] for a in periode if a["suivi"] == "rembourse"),
                   "sans_vente": _somme(a["cout"] for a in restants if a["suivi"] == "garde"),
                   "retours": _somme(a["cout"] for a in restants if a["suivi"] == "retour"),
                   "lecture": etat_achats},
    }


# ---------------------------------------------------------------- routes du site

def _periode(h) -> tuple:
    """?de=…&a=… en secondes (minuit à l'heure d'Ethan, calculé par la page). Absents : tout."""
    try:
        de, a = (float(h.params[k]) if h.params.get(k) else None for k in ("de", "a"))
    except ValueError:
        raise ValueError("Période illisible.")
    if any(x is not None and not 0 < x < 1e11 for x in (de, a)):
        raise ValueError("Période illisible.")
    return de, a


def r_compta(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"pret": False, "sans_cle": True})
    res = bilan(*_periode(h))
    if not res["pret"] or res["age"] > FRAICHEUR or res["perime"]:
        if not ETAT["erreur"] or h.params.get("relire"):      # après une erreur, pas de relance en boucle
            lancer_rafraichir()
    h.json(dict(res, en_cours=ETAT["en_cours"], erreur=ETAT["erreur"]))


def r_actualiser(h):
    lancer_rafraichir()
    h.json({"ok": True})


def r_depuis(h):
    """Ethan regarde une période plus ancienne que ce qui a été lu : lire plus loin. Le départ des comptes (« Tout ») ne bouge pas."""
    d = str(h.corps_json().get("depuis") or "")
    try:
        t = time.mktime(time.strptime(d, "%Y-%m-%d"))
    except (ValueError, OverflowError):
        raise ValueError("Date illisible.")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) or t > time.time() or d < "2020-01-01":
        raise ValueError("Choisis une date passée.")
    if d < min(depuis(), db.reglage("compta_lire_depuis") or depuis()):
        db.set_reglage("compta_lire_depuis", d)
    ETAT["erreur"] = ""
    h.json({"ok": True})


def r_a_lire(h):
    """Pour l'extension : jusqu'où remonter, et les commandes déjà lues (relues seulement si leur état a changé)."""
    h.json({"depuis": debut_lecture(), "connues": {c["no"]: c["signature"] for c in db.q("SELECT no, signature FROM achats")}})


def _noter_lecture(**champs):
    etat = json.loads(db.reglage("compta_lecture") or "{}")
    etat.update(champs, maj=time.time())
    db.set_reglage("compta_lecture", json.dumps(etat, ensure_ascii=False))


def r_achats(h):
    """Reçoit les commandes Shein au fil de la lecture, puis fini = true (ou une erreur à montrer à Ethan)."""
    d = h.corps_json()
    refus, remarques = [], []
    for c in (d.get("commandes") or [])[:50]:
        try:
            remarque = enregistrer_commande(c)
            if remarque:
                remarques.append(remarque)
        except (ValueError, TypeError, AttributeError) as e:
            refus.append(str(e))
    if d.get("debut"):
        _noter_lecture(en_cours=True, visee=debut_lecture(), erreur="", faites=0, total=0, problemes=[])
    else:
        champs = {"en_cours": not (d.get("fini") or d.get("erreur"))}
        if d.get("erreur"):
            champs["erreur"] = _texte(d["erreur"], 300)
        if d.get("total") is not None:
            champs.update(total=int(_nombre(d["total"]) or 0), faites=int(_nombre(d.get("faites")) or 0))
        if refus or remarques:
            anciens = json.loads(db.reglage("compta_lecture") or "{}").get("problemes") or []
            champs["problemes"] = (anciens + refus + remarques)[:20]
        if d.get("fini"):
            champs["finie_le"] = time.time()
            ACHATS_AUTO["prochain"] = 0.0
            champs["lu_depuis"] = json.loads(db.reglage("compta_lecture") or "{}").get("visee", debut_lecture())
        _noter_lecture(**champs)
    h.json({"ok": True, "refus": refus})


def r_vente(h):
    """Choix d'Ethan pour une vente : l'achat qui lui correspond, le prix payé, à écarter, ou retour au calcul automatique."""
    d = h.corps_json()
    vente = str(d.get("vente") or "")
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'compta_ventes'")
    if not c or vente not in {u["id"] for u in json.loads(c["valeur"])["unites"]}:
        raise ValueError("Vente introuvable : actualise la page.")
    if d.get("auto"):
        db.ex("DELETE FROM compta_manuel WHERE vente = ?", (vente,))
        return h.json({"ok": True})
    achat, cout, ecartee = str(d.get("achat") or ""), None, 1 if d.get("ecartee") else 0
    if achat:
        a = next((x for x in unites_achetees() if x["id"] == achat), None)
        if not a or a["suivi"] == "rembourse":
            raise ValueError("Achat introuvable.")
        if db.q1("SELECT 1 FROM compta_manuel WHERE achat = ? AND vente != ?", (achat, vente)):
            raise ValueError("Cet achat est déjà attribué à une autre vente.")
    elif not ecartee:
        cout = _nombre(d.get("cout"))
        if cout is None or not 0 <= cout < 10000:
            raise ValueError("Tape le prix payé, par exemple 7,50.")
    db.ex("INSERT INTO compta_manuel(vente, achat, cout, ecartee, quand) VALUES (?, ?, ?, ?, ?) ON CONFLICT(vente) DO UPDATE SET "
          "achat = excluded.achat, cout = excluded.cout, ecartee = excluded.ecartee, quand = excluded.quand",
          (vente, achat, cout, ecartee, time.time()))
    h.json({"ok": True})


GROUPES = {"encaissee": "Encaissée", "en_cours": "En cours", "sans_achat": "Envoyée, achat non retrouvé", "a_acheter": "Achat pas encore trouvé",
           "annulee": "Annulée ou remboursée", "a_verifier": "À vérifier", "ecartee": "Écartée par toi"}


def tableur(b: dict) -> bytes:
    """CSV lisible par Excel en français (point-virgule, virgule décimale)."""
    def cel(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:.2f}".replace(".", ",")
        v = str(v)
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v      # un titre ne doit pas devenir une formule

    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\r\n")
    w.writerow(["Article", "SKU", "Prix de vente (€)", "Prix d'achat (€)", "Bénéfice (€)", "Situation", "Date de vente", "Compte Vinted",
                "N° transaction Vinted", "Date d'achat", "Commande Shein", "Origine du prix d'achat", "Montant non compté (€)"])
    origine = {"sku": "Shein (SKU)", "choisi": "Shein (choisi)", "saisi": "Prix tapé"}

    def date(ts):
        return time.strftime("%Y-%m-%d", time.gmtime(ts))

    # Dans l'ordre de la page. Ce qui ne compte pas vient ensuite, montant dans la dernière colonne pour ne pas fausser les sommes.
    for l in sorted(b["lignes"], key=lambda l: l["groupe"] not in VENDU):
        compte, a = l["groupe"] in VENDU, l["achat"] or {}
        w.writerow([cel(x) for x in (l["titre"], l["sku"] or a.get("sku"), l["prix"] if compte else None, l["cout"] if compte else None,
                                     l["benefice"] if compte else None, GROUPES[l["groupe"]], l["date"][:10], l["compte"], l["transaction"],
                                     date(a["date"]) if a else "", a.get("commande"), origine.get(l["source"], ""), None if compte else l["prix"])])
    # Dépenses, cotisations et impôt en négatif : la colonne Bénéfice additionnée donne le vrai bénéfice de la page
    for d in b["depenses"]["liste"]:
        if d["fois"]:
            w.writerow([cel(x) for x in ("Dépense : " + d["titre"], "", None, None, None if not d["compte"] else -d["compte"],
                                         "Dépense fixe" if d["fixe"] else "Dépense ponctuelle", d["debut"] if not d["fixe"] else "")])
    n = b["net"]
    if n["prelevements"]:
        w.writerow([cel(x) for x in ("Cotisations sociales, formation, chambre de commerce", "", None, None, -n["cotisations"], "Calcul")])
        w.writerow([cel(x) for x in ("Impôt sur le revenu (versement libératoire)", "", None, None, -n["impot"], "Calcul")])
    for a in b["restants"]:
        w.writerow([cel(x) for x in (a["titre"], a["sku"], None, None, None, "Achat sans vente" if a["suivi"] == "garde" else "Retour Shein en cours",
                                     "", "", "", date(a["date"]), a["commande"], "", a["cout"])])
    return ("\ufeff" + s.getvalue()).encode("utf-8")


def r_tableur(h):
    b = bilan(*_periode(h))
    if not b["pret"]:
        raise ValueError("Les ventes ne sont pas encore lues : réessaie dans un instant.")
    octets = tableur(b)
    nom = re.sub(r"[^0-9a-z-]", "", str(h.params.get("nom") or ""))[:40] or "depuis-" + b["depuis"]
    h.send_response(200)
    h.send_header("Content-Type", "text/csv; charset=utf-8")
    h.send_header("Content-Length", str(len(octets)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("Content-Disposition", f'attachment; filename="comptabilite-{nom}.csv"')
    h.end_headers()
    h.wfile.write(octets)


PATRON = ("admin",)          # jamais l'employée, même avec l'accès complet
ROUTES = [
    ("GET", r"/api/compta", r_compta, PATRON),
    ("GET", r"/api/compta/tableur.csv", r_tableur, PATRON),
    ("GET", r"/api/compta/a-lire", r_a_lire, PATRON),
    ("POST", r"/api/compta/actualiser", r_actualiser, PATRON),
    ("POST", r"/api/compta/depuis", r_depuis, PATRON),
    ("POST", r"/api/compta/achats", r_achats, PATRON),
    ("POST", r"/api/compta/vente", r_vente, PATRON),
    ("POST", r"/api/compta/depense", depenses.r_enregistrer, PATRON),
    ("POST", r"/api/compta/depense/action", depenses.r_action, PATRON),
]
