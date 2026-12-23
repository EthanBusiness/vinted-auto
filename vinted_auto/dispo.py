"""Onglet « Stock Shein » (Ethan seul) : les annonces en ligne sont-elles encore achetables sur Shein, et au même prix ?

Ethan achète après la vente : un article épuisé entre-temps l'oblige à annuler. L'extension ouvre une fiche Shein à la fois,
à petit rythme (Shein affiche une vérification anti-robot après quelques pages rapprochées), et on compare à la variante
vendue. Le logiciel signale, il ne retire et ne change jamais rien sur Vinted : c'est Ethan qui décide.

La variante n'est jamais devinée (règles de panier.py) : si elle n'est pas connue, seul un article entièrement épuisé est signalé.
"""
import json
import threading
import time
from collections import defaultdict

from . import atelier, compta, config, db, panier, ventes, vinted

PAS = 300                    # une fiche toutes les 5 minutes au plus : près de 290 par jour si Chrome reste ouvert
RELIRE = 20 * 3600           # chaque article est relu environ une fois par jour
RELIRE_VITE = 6 * 3600       # article signalé, ou lecture ratée : relu plus tôt, pour confirmer
PAUSE_BLOCAGE = 4 * 3600     # Shein demande une vérification : on n'insiste pas
LECTURE = {"prochaine": 0.0, "bloque": 0.0, "vu": 0.0}
_verrou = threading.Lock()
_memo = {"quand": 0.0, "lignes": None}
PAS_UNE_FICHE = "Page pas encore chargée"      # début du message de l'extension quand la page n'est pas une fiche produit


# ---------------------------------------------------------------- les annonces en ligne, regroupées par article et variante

def _cle(gid: str, nom: str) -> str:
    return f"{gid}|{atelier._norm(nom)}"


def _suivis() -> dict:
    """{"groupes": {clé: groupe}, "sans_lien", "temu"} d'après la dernière lecture des annonces en ligne dans Scalency."""
    c = db.q1("SELECT valeur FROM cache WHERE cle = 'ventes_en_ligne'")
    comptes = {x["id"]: x for x in db.q("SELECT * FROM comptes")}
    catalogue = panier.Catalogue(compta.unites_achetees())
    par_vinted, par_titre = {}, defaultdict(set)
    for a in db.q("SELECT id, produit_id, compte_id, titre, vinted_id FROM annonces WHERE titre != ''"):
        if a["vinted_id"]:
            par_vinted[str(a["vinted_id"])] = a["id"]
        par_titre[(a["compte_id"], atelier._norm(a["titre"]))].add(a["produit_id"])
    groupes, sans_lien, temu = {}, 0, 0
    for a in json.loads(c["valeur"]) if c else []:
        compte = comptes.get(a["compte"])
        if not compte or atelier.compte_mort(compte):
            continue
        if a["sku"].upper().startswith("TEMU-") or atelier.boutique(a["lien"]) == "temu":
            temu += 1
            continue
        v = {"lien": a["lien"], "sku": a["sku"], "vinted_id": a["vinted_id"], "compte": compte.get("login") or ""}
        if not a["sku"] and not a["lien"] and a["vinted_id"] not in catalogue.par_vinted:
            # Remise en ligne par Scalency : nouveau numéro, plus de SKU. Même titre exact sur le même compte = la même annonce
            memes = par_titre.get((a["compte"], atelier._norm(a["titre"])), set())
            if len(memes) == 1:
                catalogue.par_vinted[a["vinted_id"]] = next(iter(memes))
        art = catalogue.article(v, {})
        if not art["gid"]:
            sans_lien += 1
            continue
        g = groupes.setdefault(_cle(art["gid"], art["variante"]), {
            "cle": _cle(art["gid"], art["variante"]), "gid": art["gid"], "variante": art["variante"], "variante_id": art["variante_id"],
            "titre": a["titre"], "photo": a.get("photo") or "", "shein": f"https://fr.shein.com/x-p-{art['gid']}.html", "annonces": []})
        g["annonces"].append({"compte": compte.get("login") or a["compte"], "prix": a["prix"], "vinted_id": a["vinted_id"],
                              "annonce_id": par_vinted.get(a["vinted_id"])})
    for g in groupes.values():
        g["prix_ajout"] = _prix_ajout(catalogue.par_gid.get(g["gid"]) or [], g["variante"])
    return {"groupes": groupes, "sans_lien": sans_lien, "temu": temu}


def _prix_ajout(produits: list, variante: str) -> float:
    """Prix Shein de la variante quand l'article a été ajouté (la dernière fois). 0 si inconnu, ou lu sur un Shein d'un autre pays."""
    for p in sorted(produits, key=lambda p: -p["id"]):
        fiche = json.loads(p["donnees"] or "{}")
        if not (fiche.get("lien") or p["lien"] or "").lower().startswith("https://fr.shein.com/"):
            continue
        if not variante and not fiche.get("variantes"):
            return float(fiche.get("prix") or 0)
        v = panier.variante_sure(p)
        if v and variante and atelier._norm(v["nom"]) == atelier._norm(variante):
            return float(v.get("prix") or 0)
    return 0.0


# ---------------------------------------------------------------- comparaison avec la dernière lecture de la fiche

def _variante(d: dict, nom: str, vid: str):
    vs = json.loads(d["variantes"])
    if len(vs) == 1 and not nom:
        return vs[0]
    return next((x for x in vs if vid and x["id"] == vid), None) or \
        next((x for x in vs if nom and atelier._norm(x["nom"]) == atelier._norm(nom)), None)


def _absence(d: dict, nom: str, vid: str) -> str:
    """'epuise' (tout l'article), 'variante' (seulement celle vendue), ou '' : achetable, ou pas assez sûr pour le dire."""
    vs = json.loads(d["variantes"])
    if d["en_vente"] == "0" or (vs and all(x["stock"] == 0 for x in vs)) or (not vs and d["stock"] == 0):
        return "epuise"
    v = _variante(d, nom, vid)
    if v:
        return "variante" if v["stock"] == 0 else ""
    return "variante" if vs and nom and vid else ""        # sans numéro de variante, un nom qui a changé ne prouve rien


def _comparer(g: dict, d: dict, derniere_reussie: float) -> dict:
    """{"etat": ok / epuise / variante / introuvable / hausse / baisse, "avant", "apres"}"""
    if d["ratees"] >= 2:
        # Une autre fiche a été lue depuis : c'est bien celle-ci qui ne s'ouvre plus, pas Shein ou l'extension en panne
        return {"etat": "introuvable" if derniere_reussie > d["ratee_le"] else "ok"}
    if not d["lu"]:
        return {"etat": "ok"}
    absence = _absence(d, g["variante"], g["variante_id"])
    if absence:
        return {"etat": absence}
    v = _variante(d, g["variante"], g["variante_id"])
    if not v or not v["prix"]:
        return {"etat": "ok"}
    avant = json.loads(d["acceptes"]).get(g["cle"]) or g["prix_ajout"] or json.loads(d["premiers"]).get(v["id"] or v["nom"]) or 0
    ecart = v["prix"] - avant
    if not avant or abs(ecart) < 0.5 or abs(ecart) < avant * 0.1:       # les petits écarts vont et viennent tous les jours
        return {"etat": "ok"}
    return {"etat": "hausse" if ecart > 0 else "baisse", "avant": avant, "apres": v["prix"]}


def bilan() -> dict:
    """Tous les articles suivis avec leur état. Gardé une minute : le menu le demande souvent."""
    if _memo["lignes"] is None or time.time() - _memo["quand"] > 60:
        s = _suivis()
        lus = {d["goods_id"]: d for d in db.q("SELECT * FROM dispo")}
        derniere = max([d["lu"] for d in lus.values()] or [0])
        for g in s["groupes"].values():
            d = lus.get(g["gid"])
            g.update(_comparer(g, d, derniere) if d else {"etat": "ok"}, lu=d["lu"] if d else 0, demande=d["demande"] if d else 0,
                     ratees=d["ratees"] if d else 0)
            g["masque"] = bool(d) and json.loads(d["masques"]).get(g["cle"]) == g["etat"]
            if g["etat"] == "hausse":
                g["conseille"] = vinted.prix_vente(g["apres"], db.reglages())
        _memo.update(lignes=s, quand=time.time())
    return _memo["lignes"]


def _a_signaler() -> list:
    return [g for g in bilan()["groupes"].values() if g["etat"] != "ok" and not g["masque"]]


def nb_alertes() -> int:
    """Pastille du menu. Jamais bloquant : tout le site la demande."""
    try:
        return sum(1 for g in _a_signaler() if g["etat"] != "baisse")
    except Exception as e:  # noqa
        atelier.log_erreur("stock Shein (menu)", e)
        return 0


# ---------------------------------------------------------------- lecture par l'extension

def a_lire() -> list:
    """Jamais bloquant : la lecture des liens collés passe par la même demande."""
    try:
        return _prochaine()
    except Exception as e:  # noqa
        atelier.log_erreur("stock Shein (lecture)", e)
        return []


def _prochaine() -> list:
    """La prochaine fiche à vérifier, ou rien. Le numéro « cat-… » est celui des lectures discrètes de l'extension (3.5 et plus) :
    en cas de vérification anti-robot, elle referme l'onglet sans déranger personne."""
    now = time.time()
    with _verrou:
        LECTURE["vu"] = now
        if now < max(LECTURE["prochaine"], LECTURE["bloque"]) or not config.get("SCALENCY_API_KEY"):
            return []
        if (ventes.LECTURE_CAT["bloque"] and now < ventes.LECTURE_CAT["prochaine"]) or panier.actif(panier.etat()):
            return []
        LECTURE["prochaine"] = now + PAS
        _memo["lignes"] = None
        articles = {}
        for g in bilan()["groupes"].values():
            vite = g["etat"] != "ok" or g["ratees"] or g["lu"] < g["demande"]
            if now - g["demande"] > (RELIRE_VITE if vite else RELIRE):
                articles[g["gid"]] = g
        if not articles:
            return []
        g = min(articles.values(), key=lambda g: g["demande"])          # jamais lus d'abord, puis les plus anciens
        db.ex("INSERT INTO dispo(goods_id, demande) VALUES (?, ?) ON CONFLICT(goods_id) DO UPDATE SET demande = excluded.demande", (g["gid"], now))
        return [{"id": "cat-" + g["gid"], "lien": g["shein"]}]


def recevoir(gid: str, d: dict):
    """Ce que l'extension a trouvé sur la fiche. Une lecture ratée n'est jamais prise pour un article épuisé."""
    now = time.time()
    if d.get("bloque"):
        LECTURE["bloque"] = now + PAUSE_BLOCAGE
        return
    autre = d.get("pret") and str(d.get("goods_id") or "") != gid       # Shein a renvoyé vers un autre article
    if autre or str(d.get("erreur") or "").startswith(PAS_UNE_FICHE):
        db.ex("UPDATE dispo SET ratees = ratees + 1, ratee_le = ? WHERE goods_id = ?", (now, gid))
    elif d.get("pret"):
        LECTURE["bloque"] = 0.0
        entier = lambda x: int(x) if str(x if x is not None else "").strip().isdigit() else None
        vs = [{"nom": str(v.get("nom") or "")[:60].strip(), "id": str(v.get("id") or "")[:40], "prix": atelier.lire_prix(v.get("prix")),
               "stock": entier(v.get("stock"))} for v in (d.get("variantes") or [])[:60] if isinstance(v, dict)]
        db.ex("INSERT OR IGNORE INTO dispo(goods_id, demande) VALUES (?, ?)", (gid, now))
        avant = db.q1("SELECT * FROM dispo WHERE goods_id = ?", (gid,))
        premiers = json.loads(avant["premiers"])
        for v in vs:
            if v["prix"]:
                premiers.setdefault(v["id"] or v["nom"], v["prix"])
        db.ex("UPDATE dispo SET lu = ?, ratees = 0, en_vente = ?, stock = ?, variantes = ?, premiers = ? WHERE goods_id = ?",
              (now, str(d.get("en_vente") or "")[:5], entier(d.get("stock_total")), json.dumps(vs, ensure_ascii=False),
               json.dumps(premiers, ensure_ascii=False), gid))
        # De nouveau achetable : « Vu » ne vaut plus, un prochain épuisement sera signalé
        masques = json.loads(avant["masques"])
        if masques:
            _memo["lignes"] = None
            etats = {k: g["etat"] for k, g in bilan()["groupes"].items()}
            db.ex("UPDATE dispo SET masques = ? WHERE goods_id = ?",
                  (json.dumps({k: e for k, e in masques.items() if etats.get(k) == e}, ensure_ascii=False), gid))
    _memo["lignes"] = None


# ---------------------------------------------------------------- routes du site

ORDRE = ("epuise", "variante", "introuvable", "hausse", "baisse")


def r_dispo(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"pret": False, "sans_cle": True})
    pret = bool(db.q1("SELECT 1 FROM cache WHERE cle = 'ventes_en_ligne'"))
    if not pret:
        ventes.lancer_rafraichir()
    b, now = bilan(), time.time()
    articles = {g["gid"]: g["lu"] for g in b["groupes"].values()}
    champs = ("cle", "etat", "titre", "photo", "variante", "shein", "annonces", "lu", "avant", "apres", "conseille")
    lignes = sorted(_a_signaler(), key=lambda g: (ORDRE.index(g["etat"]), g["titre"]))
    h.json({
        "pret": pret, "erreur": "" if pret else ventes.ETAT["erreur"],
        "lignes": [{k: g.get(k) for k in champs} for g in lignes],
        "suivis": len(articles), "lus": sum(1 for lu in articles.values() if lu > now - 2 * 86400),
        "masques": sum(1 for g in b["groupes"].values() if g["masque"]),
        "par_boutique": {"sans_lien": b["sans_lien"], "temu": b["temu"]},
        "extension": now - LECTURE["vu"] < 180, "bloque": LECTURE["bloque"] if LECTURE["bloque"] > now else 0,
    })


def r_vu(h):
    """Ethan a vu l'alerte : épuisé = ne plus la montrer tant que rien ne change ; prix = le nouveau prix devient la référence."""
    g = bilan()["groupes"].get(str(h.corps_json().get("cle") or ""))
    if not g or g["etat"] == "ok":
        raise ValueError("Cette alerte n'existe plus : actualise la page.")
    colonne, valeur = ("acceptes", g["apres"]) if g["etat"] in ("hausse", "baisse") else ("masques", g["etat"])
    d = json.loads(db.q1(f"SELECT {colonne} AS x FROM dispo WHERE goods_id = ?", (g["gid"],))["x"])
    d[g["cle"]] = valeur
    db.ex(f"UPDATE dispo SET {colonne} = ? WHERE goods_id = ?", (json.dumps(d, ensure_ascii=False), g["gid"]))
    _memo["lignes"] = None
    h.json({"ok": True})


def r_reprendre(h):
    """Ethan a résolu la vérification Shein : on n'attend pas la fin de la pause."""
    LECTURE.update(bloque=0.0, prochaine=0.0)
    h.json({"ok": True})


PATRON = ("admin",)
ROUTES = [
    ("GET", r"/api/dispo", r_dispo, PATRON),
    ("POST", r"/api/dispo/vu", r_vu, PATRON),
    ("POST", r"/api/dispo/reprendre", r_reprendre, PATRON),
]
