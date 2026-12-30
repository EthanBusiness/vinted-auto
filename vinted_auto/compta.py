"""Onglet « Comptabilité » (Ethan seul) : ce qui a été vendu (Scalency) rapproché de ce qui a été payé (Shein, Temu).

- Ventes : GET /orders de Scalency, relues en arrière-plan.
- Achats : les commandes Shein et Temu d'Ethan, lues par l'extension Chrome dans SES sessions (extension/achats.js).
  Aucun mot de passe ne passe par ici. Prix retenu = ce qui a été payé après bons de réduction, livraison répartie.
- Rapprochement : un article acheté = une seule vente, par SKU (goods_sn) ou numéro de fiche (goods_id).

La page = la liste de tous les articles VENDUS (demande d'Ethan, 2026-12-22), chacun avec son prix de vente, puis son prix
d'achat retrouvé dans ses commandes. Pas retrouvé (autre SKU, pas encore acheté) : signalé dans la liste, et Ethan tape le prix.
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

NOMS = {"shein": "Shein", "temu": "Temu"}

# État d'un article dans une commande Shein (relevé sur de vraies commandes le 2026-12-22). Ceux de Temu y sont ramenés (achats.js)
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


def unites_vendues(o: dict) -> list:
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
            "depot": delais.date_de_depot(o.get("extension"), o.get("deadline")),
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
        _lire_ventes()
    except scalency.ErreurScalency as e:
        ETAT["erreur"] = str(e)
    except Exception as e:  # noqa
        ETAT["erreur"] = "Lecture des ventes impossible : " + str(e)
        atelier.log_erreur("lecture des ventes (comptabilité)", e)
    finally:
        ETAT["en_cours"] = False


def _lire_ventes():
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
    db.cache_set("compta_ventes", {"debut": debut, "unites": [u for o in vues.values() for u in unites_vendues(o)]})


def lancer_rafraichir():
    if not ETAT["en_cours"]:
        threading.Thread(target=rafraichir, daemon=True).start()


# ---------------------------------------------------------------- achats (Shein et Temu, envoyés par l'extension)

def boutiques_des_annonces() -> dict:
    """{numéro Vinted: boutique} d'après l'article de Vinted Auto qui a créé l'annonce."""
    return {str(a["vinted_id"]): atelier.boutique(a["lien"] or "") for a in
            db.q("SELECT a.vinted_id, p.lien FROM annonces a JOIN produits p ON p.id = a.produit_id WHERE a.vinted_id != ''")}


def boutique_vente(v: dict, annonces: dict) -> str:
    """'shein' ou 'temu' : le lien de la vente, sinon son SKU, sinon l'annonce ; Shein si rien ne le dit."""
    sku = v["sku"].upper()
    return atelier.boutique(v["lien"]) or ("temu" if sku.startswith("TEMU-") else "shein" if sku.startswith("SHEIN-") else "") \
        or annonces.get(v["vinted_id"] or "-") or "shein"


def _cle_lecture(boutique: str) -> str:
    return "compta_lecture_temu" if boutique == "temu" else "compta_lecture"


def lecture(boutique: str = "shein") -> dict:
    """Où en est la lecture des commandes de cette boutique."""
    return json.loads(db.reglage(_cle_lecture(boutique)) or "{}")


def boutiques_utiles() -> list:
    """Les boutiques dont il faut lire les commandes : Shein, et Temu dès qu'un article Temu a été acheté ou vendu."""
    if lecture("temu").get("finie_le") or db.q1("SELECT 1 FROM achats WHERE boutique = 'temu'"):
        return ["shein", "temu"]
    c, annonces = db.q1("SELECT valeur FROM cache WHERE cle = 'compta_ventes'"), boutiques_des_annonces()
    vendus = json.loads(c["valeur"])["unites"] if c else []
    return ["shein"] + (["temu"] if any(boutique_vente(v, annonces) == "temu" for v in vendus) else [])


def lecture_commune() -> dict:
    """Les lectures de toutes les boutiques utiles en une seule, pour l'affichage. finie_le = la plus ancienne ; jamais = pas encore lues."""
    ls = {b: lecture(b) for b in boutiques_utiles()}
    en_cours = {b: l for b, l in ls.items() if l.get("en_cours")}
    b = max(en_cours, key=lambda b: en_cours[b].get("maj", 0)) if en_cours else "shein"
    return {"boutique": NOMS[b], "en_cours": bool(en_cours), **{k: ls[b].get(k) or 0 for k in ("maj", "faites", "total")},
            "finie_le": min([l["finie_le"] for l in ls.values() if l.get("finie_le")] or [0]),
            "jamais": [NOMS[x] for x, l in ls.items() if not l.get("finie_le")],
            "erreur": " ".join(l["erreur"] for l in ls.values() if l.get("erreur")),
            "problemes": [p for l in ls.values() for p in l.get("problemes") or []]}


# Relecture automatique toutes les 2 heures en journée (Ethan veut savoir vite ce qui est livré). Pas plus : la boutique affiche une
# vérification si on vient trop souvent.
HEURES_ACHATS = (9, 11, 13, 15, 17, 19, 21)
ACHATS_AUTO = {"shein": 0.0, "temu": 0.0}      # pas de nouvelle demande avant (une lecture vient d'être confiée à un Chrome)


def dernier_passage(t: float) -> float:
    """La dernière heure de relecture prévue avant t (celle de 21 h la veille si on est le matin)."""
    a, m, j = time.localtime(t)[:3]
    return max(x for x in (time.mktime((a, m, j - veille, h, 0, 0, 0, 0, -1)) for veille in (0, 1) for h in HEURES_ACHATS) if x <= t)


def achats_a_relire_auto(boutique: str = "shein") -> bool:
    """Vrai si l'extension doit relire les commandes de cette boutique toute seule. PC éteint à l'heure prévue : ce sera dès que Chrome est ouvert.
    La toute première lecture reste un clic d'Ethan (elle est longue)."""
    now = time.time()
    l = lecture(boutique)
    if not l.get("finie_le") or l["finie_le"] >= dernier_passage(now):
        return False
    if any(x.get("en_cours") and now - x.get("maj", 0) < 180 for x in (lecture(b) for b in NOMS)):      # une boutique à la fois
        return False
    with _verrou:
        if now < ACHATS_AUTO[boutique]:
            return False
        ACHATS_AUTO[boutique] = now + 600
    return True


def _texte(v, n=200) -> str:
    return str(v if v is not None else "")[:n]


def enregistrer_commande(c: dict, boutique: str = "shein") -> str:
    """Une commande lue par l'extension. Refusée si elle est incomplète : mieux vaut un achat manquant (montré) qu'un prix faux.
    Renvoie une remarque à montrer à Ethan, ou ''."""
    nom, no = NOMS[boutique], _texte(c.get("no"), 40)
    date, frais = _nombre(c.get("date")), _nombre(c.get("frais"))
    if not re.fullmatch(r"[A-Z0-9-]{8,40}", no) or not date or frais is None or frais < 0:
        raise ValueError(f"Commande {nom} illisible.")
    if (c.get("devise") or "EUR") != "EUR":
        raise ValueError(f"La commande {nom} {no} n'est pas en euros.")
    articles = []
    for a in c.get("articles") or []:
        prix, etat = _nombre(a.get("prix")), _nombre(a.get("etat"))
        qte = int(_nombre(a.get("quantite")) or 0)
        if prix is None or prix < 0 or etat is None or not 1 <= qte <= 200:
            raise ValueError(f"Commande {nom} {no} : article illisible.")
        articles += [{"goods_id": _texte(a.get("goods_id"), 30), "skus": [_texte(s, 60) for s in (a.get("skus") or [])[:4] if s],
                      "titre": _texte(a.get("titre")), "variante": _texte(a.get("variante"), 100), "photo": _texte(a.get("photo"), 400),
                      "prix": prix, "etat": int(etat), "variante_id": _texte(a.get("variante_id"), 40)}] * qte
    if c.get("nb") is not None and _nombre(c["nb"]) != len(articles):      # la liste et le détail ne disent pas la même chose
        raise ValueError(f"Commande {nom} {no} : il manque des articles, elle n'est pas comptée.")
    db.ex("INSERT INTO achats(no, date, signature, frais, articles, lu, boutique) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(no) DO UPDATE SET "
          "date = excluded.date, signature = excluded.signature, frais = excluded.frais, articles = excluded.articles, lu = excluded.lu",
          (no, date, _texte(c.get("signature"), 2000), frais, json.dumps(articles, ensure_ascii=False), time.time(), boutique))
    if c.get("apres_vente"):
        return f"Commande {nom} {no} : un article a une demande de retour ou de remboursement. Il compte encore comme gardé, vérifie-le."
    return "" if articles else f"Commande {nom} {no} sans article (abonnement ou carte {nom} ?) : pas comptée."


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
            res.append(dict(a, boutique=c["boutique"], id=f"{c['no']}#{n}", commande=c["no"], date=c["date"], cout=round(a["prix"] + part, 2),
                            suivi="rembourse" if a["etat"] == REMBOURSE else "retour" if a["etat"] in RETOUR else "garde"))
    return res


# ---------------------------------------------------------------- rapprochement

def _sn(sku: str) -> str:
    """« SHEIN-sz2607… » (Vinted Auto) et « sz2607… » (annonces d'avant) désignent le même article."""
    return re.sub(r"^SHEIN-", "", re.sub(r"\s+", "", sku or ""), flags=re.I).lower()


def rapprocher(vendus: list, achetes: list, manuels: dict) -> dict:
    """{id de vente: {"cout", "source", "achat"}}. Chaque article acheté ne sert qu'une fois."""
    connus = ventes.Cles()
    gid_de = {_sn(s): g for s, g in connus.sku_vers_gid.items() if s.upper().startswith(("SHEIN-", "TEMU-"))}
    annonces = boutiques_des_annonces()
    for a in achetes:
        for s in a["skus"]:
            if a["goods_id"]:
                gid_de[_sn(s)] = a["goods_id"]

    def cle_vente(v):
        b = boutique_vente(v, annonces)
        gid = atelier.goods_id_de(v["lien"]) if atelier.boutique(v["lien"]) == b else ""
        gid = gid or gid_de.get(_sn(v["sku"]), "")
        if not gid and v["vinted_id"] in connus.produit_par_vinted:
            pid = connus.produit_par_vinted[v["vinted_id"]]
            p = db.q1("SELECT lien FROM produits WHERE id = ?", (pid,))
            if p and atelier.boutique(p["lien"] or "") == b:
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
        if not reelles:      # un article en cours de retour vient forcément d'une vente annulée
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

    lignes, annonces = [], boutiques_des_annonces()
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
                 temu=boutique_vente(v, annonces) == "temu",
                 achat={"id": a["id"], "boutique": a["boutique"], "commande": a["commande"], "date": a["date"], "titre": a["titre"], "variante": a["variante"],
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
        libres.append({k: a[k] for k in ("id", "boutique", "commande", "date", "titre", "variante", "photo", "cout", "suivi")} |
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
    lues = [l for l in map(lecture, boutiques_utiles()) if l.get("finie_le")]
    recap = recapitulatif(lignes)
    frais = depenses.total(t0, a_)
    lu_depuis = max([l.get("lu_depuis", _ts(depuis() + "T00:00:00") - MARGE_AVANT) for l in lues] or [0])
    return {
        "pret": True, "perime": perime, "age": int(time.time() - c["quand"]), "depuis": depuis(),
        "achats_a_relire": lu_depuis > max(debut_lecture(), t0 - MARGE_AVANT),
        "totaux": {n: total(n) for n in ("encaissee", "en_cours", "sans_achat", "a_acheter", "annulee", "a_verifier", "ecartee")},
        "recap": recap, "depenses": frais,
        "net": depenses.vrai_benefice(recap["recolte"] - recap["ventes_manquants"], recap["depense"], recap["recolte"] - recap["a_recevoir"], frais["total"]),
        "lignes": lignes, "restants": restants, "libres": libres,
        "achats": {"articles": len([a for a in periode if a["suivi"] != "rembourse"]),
                   "paye": _somme(a["cout"] for a in periode if a["suivi"] != "rembourse"),
                   "rembourses": _somme(a["cout"] for a in periode if a["suivi"] == "rembourse"),
                   "sans_vente": _somme(a["cout"] for a in restants if a["suivi"] == "garde"),
                   "retours": _somme(a["cout"] for a in restants if a["suivi"] == "retour"),
                   "lecture": lecture_commune()},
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
    b = _boutique_dite(h.params.get("boutique"))
    h.json({"depuis": debut_lecture(), "connues": {c["no"]: c["signature"] for c in db.q("SELECT no, signature FROM achats WHERE boutique = ?", (b,))}})


def r_boutiques(h):
    """Pour l'extension (3.15) : les boutiques à lire quand Ethan demande de lire ses achats."""
    h.json({"boutiques": boutiques_utiles()})


def _boutique_dite(b) -> str:
    return "temu" if b == "temu" else "shein"          # l'extension d'avant la 3.15 ne dit rien : elle ne lit que Shein


def _noter_lecture(boutique: str, **champs):
    etat = lecture(boutique)
    etat.update(champs, maj=time.time())
    db.set_reglage(_cle_lecture(boutique), json.dumps(etat, ensure_ascii=False))


def r_achats(h):
    """Reçoit les commandes Shein ou Temu au fil de la lecture, puis fini = true (ou une erreur à montrer à Ethan)."""
    d = h.corps_json()
    b, refus, remarques = _boutique_dite(d.get("boutique")), [], []
    for c in (d.get("commandes") or [])[:50]:
        try:
            remarque = enregistrer_commande(c, b)
            if remarque:
                remarques.append(remarque)
        except (ValueError, TypeError, AttributeError) as e:
            refus.append(str(e))
    if d.get("debut"):
        _noter_lecture(b, en_cours=True, visee=debut_lecture(), erreur="", faites=0, total=0, problemes=[])
    else:
        champs = {"en_cours": not (d.get("fini") or d.get("erreur"))}
        if d.get("erreur"):
            champs["erreur"] = _texte(d["erreur"], 300)
        if d.get("total") is not None:
            champs.update(total=int(_nombre(d["total"]) or 0), faites=int(_nombre(d.get("faites")) or 0))
        if refus or remarques:
            anciens = lecture(b).get("problemes") or []
            champs["problemes"] = (anciens + refus + remarques)[:20]
        if d.get("fini"):
            champs["finie_le"] = time.time()
            ACHATS_AUTO[b] = 0.0
            champs["lu_depuis"] = lecture(b).get("visee", debut_lecture())
        _noter_lecture(b, **champs)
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
                "N° transaction Vinted", "Date d'achat", "Commande", "Origine du prix d'achat", "Montant non compté (€)"])
    origine = {"sku": "SKU", "choisi": "choisi", "saisi": "Prix tapé"}

    def date(ts):
        return time.strftime("%Y-%m-%d", time.gmtime(ts))

    # Dans l'ordre de la page. Ce qui ne compte pas vient ensuite, montant dans la dernière colonne pour ne pas fausser les sommes.
    for l in sorted(b["lignes"], key=lambda l: l["groupe"] not in VENDU):
        compte, a = l["groupe"] in VENDU, l["achat"] or {}
        w.writerow([cel(x) for x in (l["titre"], l["sku"] or a.get("sku"), l["prix"] if compte else None, l["cout"] if compte else None,
                                     l["benefice"] if compte else None, GROUPES[l["groupe"]], l["date"][:10], l["compte"], l["transaction"],
                                     date(a["date"]) if a else "", a.get("commande"), f"{NOMS[a['boutique']]} ({origine[l['source']]})" if a else origine.get(l["source"], ""), None if compte else l["prix"])])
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
        w.writerow([cel(x) for x in (a["titre"], a["sku"], None, None, None, "Achat sans vente" if a["suivi"] == "garde" else f"Retour {NOMS[a['boutique']]} en cours",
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
    ("GET", r"/api/compta/boutiques", r_boutiques, PATRON),
    ("POST", r"/api/compta/actualiser", r_actualiser, PATRON),
    ("POST", r"/api/compta/depuis", r_depuis, PATRON),
    ("POST", r"/api/compta/achats", r_achats, PATRON),
    ("POST", r"/api/compta/vente", r_vente, PATRON),
    ("POST", r"/api/compta/depense", depenses.r_enregistrer, PATRON),
    ("POST", r"/api/compta/depense/action", depenses.r_action, PATRON),
]
