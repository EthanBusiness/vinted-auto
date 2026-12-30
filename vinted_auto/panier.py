"""Onglet « À acheter » (Ethan seul) : les articles vendus pas encore achetés, à mettre au panier Shein ou Temu en un clic.

Ethan achète après la vente. La liste = les ventes Scalency dont le colis n'est pas préparé et sans achat en face
(rapprochement de compta.py). L'extension (extension/panier.js) relit d'abord ses commandes, pour ne jamais racheter
un article déjà commandé, puis choisit la variante sur chaque fiche et clique « Ajouter au panier ». Elle ne va jamais plus
loin que le panier : c'est Ethan qui paie.

La variante n'est jamais devinée : celle de Vinted Auto si elle est sûre, sinon la seule qui existe, sinon Ethan la choisit.
"""
import json
import re
import threading
import time
from collections import defaultdict

from . import atelier, compta, config, db, ventes

_verrou = threading.Lock()
SILENCE = 180                # sans nouvelles de l'extension depuis 3 minutes, elle s'est arrêtée
ATTENTE_PUZZLE = 21 * 60     # elle laisse 20 minutes pour résoudre une vérification
EXTENSION_TEMU = [3, 15]     # la première extension qui remplit le panier Temu et lit ses commandes


# ---------------------------------------------------------------- ce qu'il faut acheter

def variante_sure(p: dict):
    """La variante exacte d'un produit Vinted Auto, ou None : ici on achète, un nom « qui ressemble » ne suffit pas."""
    fiche = json.loads(p["donnees"] or "{}")
    vs = fiche.get("variantes") or []
    if len(vs) == 1:
        return vs[0]
    for nom in (fiche.get("variante_choisie"), p["taille_demandee"], fiche.get("taille_choisie")):
        for v in vs:
            if nom and atelier._norm(v["nom"]) == atelier._norm(nom):
                return v
    return None


class Catalogue:
    """Retrouve la fiche Shein (ou Temu : boutique="temu") et la variante d'une vente."""

    def __init__(self, achetes: list, boutique: str = "shein"):
        self.boutique = boutique
        self.produits, self.par_sku, self.par_gid = {}, defaultdict(list), defaultdict(list)
        for p in db.q("SELECT id, lien, goods_id, sku, donnees, taille_demandee FROM produits WHERE brouillon = 0"):
            if atelier.boutique(p["lien"] or "") != boutique:
                continue
            p["goods_id"] = p["goods_id"] or atelier.goods_id_de(p["lien"])
            self.produits[p["id"]] = p
            self.par_sku[compta._sn(atelier.sku_de(p))].append(p)
            self.par_gid[p["goods_id"]].append(p)
        self.par_vinted, self.logins = {}, defaultdict(set)
        for a in db.q("SELECT a.produit_id, a.vinted_id, c.login FROM annonces a LEFT JOIN comptes c ON c.id = a.compte_id"):
            if a["vinted_id"]:
                self.par_vinted[str(a["vinted_id"])] = a["produit_id"]
            self.logins[a["produit_id"]].add((a["login"] or "").lower())
        self.gid_achete = {compta._sn(s): a["goods_id"] for a in achetes for s in a["skus"] if a["goods_id"]}
        self.fiches = {f["goods_id"]: json.loads(f["variantes"]) for f in db.q("SELECT * FROM panier_fiches")}

    def article(self, v: dict, choix: dict) -> dict:
        """{gid, variante, variante_id, variantes (à proposer)}"""
        lien = choix.get("lien") or v["lien"]
        gid = atelier.goods_id_de(lien) if atelier.boutique(lien) == self.boutique else ""
        sn = compta._sn(v["sku"])
        exact = None if choix.get("lien") else self.produits.get(self.par_vinted.get(v["vinted_id"] or "-"))
        candidats = [exact] if exact else [] if choix.get("lien") else (self.par_sku.get(sn) if sn else None) or self.par_gid.get(gid) or []
        if gid:
            candidats = [p for p in candidats if p["goods_id"] == gid]
        elif candidats:
            gid = candidats[0]["goods_id"]
        gid = gid or (self.gid_achete.get(sn, "") if sn else "")
        if not gid:
            return {"gid": ""}
        if choix.get("variante"):
            return {"gid": gid, "variante": choix["variante"], "variante_id": choix["variante_id"]}
        # Le même article ajouté plusieurs fois avec des variantes différentes : d'abord ceux du compte qui a vendu
        du_compte = [p for p in candidats if v["compte"].lower() in self.logins[p["id"]]]
        trouvees = [variante_sure(p) for p in du_compte or candidats]
        if self.boutique == "temu":          # fiche lue avant l'extension 3.14 : variantes incomplètes, on ne s'y fie pas
            trouvees = [v if v and v.get("id") else None for v in trouvees]
        if trouvees and all(trouvees) and len({atelier._norm(x["nom"]) for x in trouvees}) == 1:
            return {"gid": gid, "variante": trouvees[0]["nom"], "variante_id": trouvees[0].get("id") or ""}
        lues = self.fiches.get(gid) or []
        if len(lues) == 1:
            return {"gid": gid, "variante": lues[0]["nom"], "variante_id": lues[0]["id"]}
        return {"gid": gid, "variante": "", "variante_id": "", "variantes": lues}


def _meme_variante(achat: dict, l: dict) -> bool:
    """« Noir / S » (commande Shein : couleur / taille) désigne la variante « S »."""
    nom = l["variante"]
    if achat.get("variante_id") and l.get("variante_id"):          # Temu donne le numéro exact
        return achat["variante_id"] == l["variante_id"]
    return bool(nom) and atelier._norm(nom) in [atelier._norm(achat["variante"])] + [atelier._norm(x) for x in achat["variante"].split(" / ")]


def ventes_a_preparer(emballees: set | None = None) -> list | None:
    """Les ventes dont le colis n'est pas préparé, chacune avec sa boutique, sa fiche, sa variante et son achat (ou None). Sert aussi à
    l'onglet « Envoi ». None si les ventes ne sont pas encore lues.
    emballees (onglet « Envoi ») : commandes qu'Ethan a notées emballées. On ajoute alors, avec l["parti"], les ventes déjà parties
    qui ont pris un article livré à Ethan sans que le rapprochement le sache."""
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'compta_ventes'")
    if not c:
        return None
    vendus = json.loads(c["valeur"])["unites"]
    achetes = compta.unites_achetees()
    manuels = {m["vente"]: m for m in db.q("SELECT * FROM compta_manuel")}
    liens = compta.rapprocher(vendus, achetes, manuels)
    choix = {x["vente"]: x for x in db.q("SELECT * FROM panier_choix")}
    catalogues, annonces = {b: Catalogue(achetes, b) for b in compta.NOMS}, compta.boutiques_des_annonces()
    lignes = []
    for v in vendus:
        if (manuels.get(v["id"]) or {}).get("ecartee"):
            continue
        # Envoi : tout ce qui n'est ni annulé ni parti, même quand Scalency dit la date dépassée (delais.py)
        parti = not (v["a_envoyer"] if emballees is not None else v["famille"] == "en_cours" and v.get("a_preparer"))
        if parti:
            if emballees is None or v["famille"] not in ("en_cours", "encaissee"):
                continue
            a = (liens.get(v["id"]) or {}).get("achat")
            # partie alors qu'elle n'a pas d'achat, ou que « son » achat n'est pas livré : elle a pris l'article d'une autre vente
            if v["commande"] not in emballees and not (v["envoyee"] and (a["etat"] not in compta.LIVRE if a else v["id"] not in liens)):
                continue
        ch = choix.get(v["id"]) or {}
        lien = ch.get("lien") or v["lien"]
        b = atelier.boutique(ch.get("lien") or "") or compta.boutique_vente(v, annonces)
        l = {k: v[k] for k in ("id", "date", "compte", "titre", "photo", "prix")}
        l.update({"gid": "", "variante": "", "variante_id": "", "variantes": []}, lien=lien, boutique=b, choix=ch.get("etat") or "",
                 achat=(liens.get(v["id"]) or {}).get("achat"), regle=v["id"] in liens, parti=parti)
        l.update(catalogues[b].article(v, ch))
        lignes.append(l)

    # Le rapprochement se fait par article, pas par variante : si S et M sont vendus et que seul M est acheté, c'est S qui manque
    par_gid = defaultdict(list)
    for l in lignes:
        if l["gid"] and (l["id"] not in liens or liens[l["id"]]["source"] == "sku"):
            par_gid[l["gid"]].append(l)
    for groupe in par_gid.values():
        if len({atelier._norm(l["variante"]) for l in groupe}) < 2:
            continue
        for l in groupe:
            if l["achat"] and not _meme_variante(l["achat"], l):
                autre = next((x for x in groupe if x is not l and _meme_variante(l["achat"], x)
                              and not (x["achat"] and _meme_variante(x["achat"], x))), None)
                if autre:
                    l["achat"], autre["achat"] = autre["achat"], l["achat"]
                    l["regle"], autre["regle"] = bool(l["achat"]), True
    return lignes


def avant_vente(l: dict) -> bool:
    """Achat plus vieux que la vente : article en stock, ou déjà parti chez un autre acheteur."""
    return bool(l["achat"]) and l["achat"]["date"] < compta._ts(l["date"]) - 86400


def besoins() -> dict | None:
    """{"acheter", "stock", "retires"} : les ventes à préparer, classées. None si les ventes ne sont pas encore lues."""
    lignes = ventes_a_preparer()
    if lignes is None:
        return None
    res = {"acheter": [], "stock": [], "retires": []}
    for l in sorted(lignes, key=lambda l: l["date"]):
        avant = avant_vente(l)      # on ne tranche pas en silence
        achat, regle = l.pop("achat"), l.pop("regle")
        if l["choix"] == "deja":
            res["retires"].append(l)
        elif not regle or (avant and l["choix"] == "acheter"):
            res["acheter"].append(l)
        elif avant:
            res["stock"].append(dict(l, achete_le=achat["date"], achat_variante=achat["variante"]))
    return res


def _genre(l: dict) -> str:
    return "sans_lien" if not l["gid"] else "pret" if l["variante"] else "choisir" if l["variantes"] else "a_lire"


def lien_fiche(boutique: str, gid: str) -> str:
    return "" if not gid else atelier.lien_temu(gid) if boutique == "temu" else f"https://fr.shein.com/x-p-{gid}.html"


def groupes(lignes: list) -> list:
    """Une ligne par article et variante, avec la quantité. Tant que la variante n'est pas sûre : une ligne par vente."""
    res = {}
    for l in lignes:
        genre = _genre(l)
        cle = f"{l['gid']}|{atelier._norm(l['variante'])}" if genre == "pret" else "v" + l["id"]
        g = res.setdefault(cle, {"cle": cle, "genre": genre, "ventes": [], "comptes": [], "qte": 0, "prix_vente": None,
                                 "fiche": lien_fiche(l["boutique"], l["gid"])} |
                           {k: l[k] for k in ("gid", "boutique", "titre", "photo", "date", "lien", "variante", "variante_id", "variantes")})
        g["ventes"].append(l["id"])
        g["qte"] += 1
        if l["compte"] not in g["comptes"]:
            g["comptes"].append(l["compte"])
        if l["prix"] is not None:
            g["prix_vente"] = min(x for x in (g["prix_vente"], l["prix"]) if x is not None)
    return list(res.values())


# ---------------------------------------------------------------- où en est l'extension

def etat() -> dict:
    return json.loads(db.reglage("panier_etat") or "{}")


def _noter(**champs) -> dict:
    with _verrou:
        e = etat()
        e.update(champs, maj=time.time())
        db.set_reglage("panier_etat", json.dumps(e, ensure_ascii=False))
        return e


def actif(e: dict) -> bool:
    maj = e.get("maj", 0)
    if e.get("etape") == "achats":       # pendant la lecture des commandes, c'est elle qui donne signe de vie
        maj = max([maj] + [compta.lecture(b).get("maj", 0) for b in compta.NOMS])
    return bool(e.get("en_cours")) and time.time() - maj < (ATTENTE_PUZZLE if e.get("etape") == "verification" else SILENCE)


# ---------------------------------------------------------------- routes du site

def r_panier(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"pret": False, "sans_cle": True})
    c = db.q1("SELECT quand, valeur FROM cache WHERE cle = 'compta_ventes'")
    # une lecture faite par une version d'avant ne dit pas quels colis restent à préparer
    ancienne = bool(c) and any("a_preparer" not in u for u in json.loads(c["valeur"])["unites"])
    if not c or ancienne or time.time() - c["quand"] > compta.FRAICHEUR:
        if not compta.ETAT["erreur"] or h.params.get("relire"):
            compta.lancer_rafraichir()
    b = besoins() if c and not ancienne else None
    lecture = compta.lecture_commune()
    e = etat()
    base = {"en_cours": compta.ETAT["en_cours"], "erreur": compta.ETAT["erreur"], "etat": dict(e, actif=actif(e)),
            "achats": dict(lecture, en_cours=lecture["en_cours"] and time.time() - lecture["maj"] < SILENCE)}
    if b is None:
        return h.json(dict(base, pret=False))
    h.json(dict(base, pret=True, age=int(time.time() - c["quand"]), acheter=groupes(b["acheter"]), stock=b["stock"], retires=b["retires"]))


def r_lancer(h):
    """Ethan clique « Mettre au panier » : on relit les ventes (une vente annulée ne s'achète pas), l'extension fait le reste."""
    if actif(etat()):
        raise ValueError("Le panier est déjà en train de se remplir.")
    sans = [str(x)[:80] for x in (h.corps_json().get("sans") or [])[:2000]]
    voulues = {l["boutique"] for l in (besoins() or {"acheter": []})["acheter"] if l["id"] not in sans and _genre(l) in ("pret", "a_lire")}
    _noter(en_cours=True, etape="achats", depart=time.time(), erreur="", total=0, faites=0, resultats={}, sans=sans, finie_le=0,
           boutiques=[b for b in compta.NOMS if b in voulues] or ["shein"])
    compta.ETAT["erreur"] = ""
    compta.lancer_rafraichir()
    h.json({"ok": True})


def r_boutiques(h):
    """Pour l'extension (3.15) : les paniers à remplir, donc les commandes à relire d'abord."""
    h.json({"boutiques": etat().get("boutiques") or ["shein"]})


def r_a_mettre(h):
    """Pour l'extension : quoi mettre au panier. Rien tant que les ventes n'ont pas été relues depuis le clic, et rien pour une
    boutique dont les commandes n'ont pas pu être relues."""
    e = etat()
    depart = e.get("depart") or 0
    if not actif(e):
        raise ValueError("Demande expirée : reclique sur « Mettre au panier ».")
    # L'extension d'avant la 3.15 ne connaît que Shein
    recente = [int(x) for x in re.findall(r"\d+", h.headers.get("X-Vinted-Extension") or "")[:2]] >= EXTENSION_TEMU
    voulues = [b for b in e.get("boutiques") or ["shein"] if b == "shein" or recente]
    lues = [b for b in voulues if (compta.lecture(b).get("finie_le") or 0) >= depart]
    if not lues:
        raise ValueError(f"Tes commandes {' et '.join(compta.NOMS[b] for b in voulues) or 'Temu'} n'ont pas pu être relues : rien n'a été mis au panier, pour ne pas racheter en double.")
    c = db.q1("SELECT quand FROM cache WHERE cle = 'compta_ventes'")
    if not c or c["quand"] < depart:
        if compta.ETAT["erreur"]:
            raise ValueError(compta.ETAT["erreur"])
        compta.lancer_rafraichir()
        _noter(etape="ventes")
        return h.json({"attendre": True})
    sans = set(e.get("sans") or [])
    gs = [g for g in groupes([l for l in besoins()["acheter"] if l["id"] not in sans]) if g["genre"] in ("pret", "a_lire")]
    arts = [{k: g[k] for k in ("cle", "gid", "boutique", "qte", "variante", "variante_id")} | {"lien": g["fiche"]} for g in gs if g["boutique"] in lues]
    refus = {g["cle"]: {"etat": "erreur", "prix": None, "message": "Mets l'extension à jour (version 3.15) pour le panier Temu." if g["boutique"] == "temu" and not recente
                        else f"Pas mis au panier : tes commandes {compta.NOMS[g['boutique']]} n'ont pas pu être relues, il est peut-être déjà acheté."}
             for g in gs if g["boutique"] not in lues}
    _noter(etape="panier", total=len(arts) + len(refus), faites=len(refus), resultats=refus)
    h.json({"articles": arts})


def r_suivi(h):
    """L'extension raconte ce qu'elle fait : un résultat par article, une vérification à résoudre, la fin ou une erreur."""
    d = h.corps_json()
    champs = {}
    r = d.get("resultat")
    if isinstance(r, dict) and r.get("cle"):
        court, maxi = (atelier.MAX_VARIANTE, 200) if r.get("boutique") == "temu" else (60, 60)
        variantes = [{"nom": str(v.get("nom"))[:court].strip(), "id": str(v.get("id") or "")[:40], "prix": atelier.lire_prix(v.get("prix")),
                      "image": str(v.get("image") or "")[:400] if str(v.get("image") or "").startswith("https://") else ""}
                     for v in (r.get("variantes") or [])[:maxi] if isinstance(v, dict) and v.get("nom")]
        gid = re.sub(r"\D", "", str(r.get("gid") or ""))[:30]
        if gid and variantes:
            db.ex("INSERT INTO panier_fiches(goods_id, variantes, quand) VALUES (?, ?, ?) ON CONFLICT(goods_id) DO UPDATE SET "
                  "variantes = excluded.variantes, quand = excluded.quand", (gid, json.dumps(variantes, ensure_ascii=False), time.time()))
        resultats = etat().get("resultats") or {}
        resultats[str(r["cle"])[:200]] = {"etat": str(r.get("etat") or "")[:20], "message": str(r.get("message") or "")[:300],
                                          "prix": atelier.lire_prix(r.get("prix"))}
        champs.update(resultats=resultats, faites=len(resultats), etape="panier", erreur="")
    if d.get("verification"):
        champs.update(etape="verification", erreur=str(d["verification"])[:300])
    if d.get("erreur"):
        champs.update(en_cours=False, erreur=str(d["erreur"])[:300])
    if d.get("fini"):
        champs.update(en_cours=False, erreur="", finie_le=time.time())
    _noter(**champs)
    h.json({"ok": True})


def r_choix(h):
    """Choix d'Ethan sur une ou plusieurs ventes : variante, lien Shein ou Temu, « je l'ai déjà », « il faut l'acheter »."""
    d = h.corps_json()
    connues = {l["id"]: l for lignes in (besoins() or {}).values() for l in lignes}
    ids = [str(x) for x in (d.get("ventes") or [])]
    if not ids or any(i not in connues for i in ids):
        raise ValueError("Vente introuvable : actualise la page.")
    champs = {}
    if "etat" in d:
        if d["etat"] not in ("", "deja", "acheter"):
            raise ValueError("Choix inconnu.")
        champs["etat"] = d["etat"]
    if d.get("lien"):
        lien = atelier.lien_propre(str(d["lien"]).strip())[:600]
        if not atelier.boutique(lien) or not atelier.goods_id_de(lien):
            raise ValueError("Colle le lien d'une fiche produit Shein ou Temu (le lien complet, pas un lien court de partage).")
        champs.update(lien=lien, variante="", variante_id="")
    if d.get("variante"):
        for i in ids:
            v = next((x for x in connues[i]["variantes"] if x["nom"] == d["variante"]), None)
            if not v:
                raise ValueError("Variante introuvable : actualise la page.")
            champs.update(variante=v["nom"], variante_id=v["id"])
    if not champs:
        raise ValueError("Rien à enregistrer.")
    for i in ids:
        db.ex("INSERT OR IGNORE INTO panier_choix(vente) VALUES (?)", (i,))
        db.ex("UPDATE panier_choix SET " + ", ".join(k + " = ?" for k in champs) + ", quand = ? WHERE vente = ?", (*champs.values(), time.time(), i))
    h.json({"ok": True})


PATRON = ("admin",)          # jamais l'employée : ce sont les achats d'Ethan
ROUTES = [
    ("GET", r"/api/panier", r_panier, PATRON),
    ("GET", r"/api/panier/a-mettre", r_a_mettre, PATRON),
    ("GET", r"/api/panier/boutiques", r_boutiques, PATRON),
    ("POST", r"/api/panier/lancer", r_lancer, PATRON),
    ("POST", r"/api/panier/suivi", r_suivi, PATRON),
    ("POST", r"/api/panier/choix", r_choix, PATRON),
]
