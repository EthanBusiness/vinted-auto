"""Onglet « Stock Shein » (Ethan seul) : les annonces en ligne sont-elles encore achetables sur Shein, et au même prix ?

Ethan achète après la vente : un article épuisé entre-temps l'oblige à annuler. L'extension ouvre une fiche Shein à la fois,
à petit rythme (Shein affiche une vérification anti-robot après quelques pages rapprochées), et on compare à la variante
vendue. Le logiciel signale, il ne retire et ne change rien sur Vinted tout seul : c'est Ethan qui décide. Quand un prix a
changé, il peut appliquer le prix conseillé à ses annonces d'un clic (file de Scalency, sans republier).

La variante n'est jamais devinée (règles de panier.py) : si elle n'est pas connue, seul un article entièrement épuisé est signalé.
"""
import json
import threading
import time
from collections import defaultdict

from . import atelier, compta, config, db, panier, scalency, ventes, vinted

PAS = 300                    # une fiche toutes les 5 minutes au plus : près de 290 par jour si Chrome reste ouvert
RELIRE = 20 * 3600           # chaque article est relu environ une fois par jour
RELIRE_VITE = 6 * 3600       # article signalé, ou lecture ratée : relu plus tôt, pour confirmer
PAUSE_BLOCAGE = 4 * 3600     # Shein demande une vérification : on n'insiste pas
LECTURE = {"prochaine": 0.0, "bloque": 0.0, "vu": 0.0}
EN_COURS = ("attente", "en_file")
_verrou = threading.Lock()
_verrou_prix = threading.Lock()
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
        g["annonces"].append({"compte": compte.get("login") or a["compte"], "prix": a["prix"], "vinted_id": a["vinted_id"], "compte_id": a["compte"],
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
        changements = {x["vinted_id"]: x for x in db.q("SELECT * FROM dispo_prix")}
        for g in s["groupes"].values():
            d = lus.get(g["gid"])
            g.update(_comparer(g, d, derniere) if d else {"etat": "ok"}, lu=d["lu"] if d else 0, demande=d["demande"] if d else 0,
                     ratees=d["ratees"] if d else 0)
            g["masque"] = bool(d) and json.loads(d["masques"]).get(g["cle"]) == g["etat"]
            if g["etat"] in ("hausse", "baisse"):
                g["conseille"] = vinted.prix_vente(g["apres"], db.reglages())
                for a in g["annonces"]:
                    x = changements.get(a["vinted_id"])
                    if x and x["cle"] == g["cle"] and (x["etat"] in EN_COURS or x["shein"] == g["apres"]):
                        a["changement"] = {k: x[k] for k in ("etat", "prix", "info")}
                g["en_cours"] = any((a.get("changement") or {}).get("etat") in EN_COURS for a in g["annonces"])
                g["a_changer"] = len(_a_changer(g, g["conseille"]))
        _memo.update(lignes=s, quand=time.time())
    return _memo["lignes"]


def _a_signaler() -> list:
    return [g for g in bilan()["groupes"].values() if g["etat"] != "ok" and not g["masque"]]


def _a_changer(g: dict, prix: float) -> list:
    """Annonces du groupe à passer à ce prix. Shein plus cher : on monte seulement ; moins cher : on baisse seulement."""
    sens = 1 if g["etat"] == "hausse" else -1
    return [a for a in g["annonces"] if (prix - a["prix"]) * sens > 0.004 and (a.get("changement") or {}).get("etat") not in EN_COURS + ("fait",)]


def nb_alertes() -> int:
    """Pastille du menu. Jamais bloquant : tout le site la demande."""
    try:
        return sum(1 for g in _a_signaler() if g["etat"] != "baisse" and not g.get("en_cours"))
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


# ---------------------------------------------------------------- changer le prix des annonces (clic d'Ethan)

def demander_prix(cle: str, prix: float) -> int:
    """Note les annonces à passer à ce prix ; envoyer_prix les donne ensuite à Scalency. -> nombre d'annonces"""
    g = bilan()["groupes"].get(cle)
    if not g or g["etat"] not in ("hausse", "baisse"):
        raise ValueError("Cette alerte n'existe plus : actualise la page.")
    prix = round(prix, 2)
    if not 1 <= prix <= 5000:
        raise ValueError("Le prix doit être entre 1 et 5000 €.")
    if prix <= g["apres"]:
        raise ValueError(f"À ce prix tu vendrais à perte : l'article coûte {g['apres']:.2f} € sur Shein.".replace(".", ",", 1))
    annonces = _a_changer(g, prix)
    if not annonces:
        raise ValueError("Tes annonces sont déjà à ce prix ou " + ("plus." if g["etat"] == "hausse" else "moins."))
    for a in annonces:
        db.ex("INSERT OR REPLACE INTO dispo_prix(vinted_id, cle, compte_id, prix, shein, quand, avant) VALUES (?, ?, ?, ?, ?, ?, ?)",
              (a["vinted_id"], cle, a["compte_id"], prix, g["apres"], time.time(), a["prix"]))
    _memo["lignes"] = None
    return len(annonces)


def envoyer_prix():
    """Donne à Scalency les changements notés, un par un (il limite le nombre d'écritures par minute)."""
    with _verrou_prix:
        for x in db.q("SELECT * FROM dispo_prix WHERE etat = 'attente' ORDER BY quand"):
            try:
                job = (scalency.changer_prix(x["vinted_id"], x["prix"], x["compte_id"]) or {}).get("job") or {}
            except scalency.ErreurScalency as e:
                if e.code == "reseau" or e.http == 429 or (e.http or 0) >= 500:
                    break                  # Scalency injoignable ou débordé : la demande reste notée, on réessaie dans 90 s
                _noter_prix(x, "echec", str(e))
                continue
            db.ex("UPDATE dispo_prix SET job_id = ? WHERE vinted_id = ?", (job.get("id"), x["vinted_id"]))
            # Annonce faite par Vinted Auto : sa page montre aussi le nouveau prix
            db.ex("UPDATE annonces SET prix = ? WHERE vinted_id = ? AND statut = 'publiee'", (x["prix"], x["vinted_id"]))
            _noter_prix(x, "en_file" if job.get("id") else "fait", job.get("reason") or "")


def suivre_prix():
    """Toutes les 90 secondes : reprend les demandes pas encore envoyées, puis regarde où en sont les autres."""
    garder_prix()
    envoyer_prix()
    attendus = {x["job_id"]: x for x in db.q("SELECT * FROM dispo_prix WHERE etat = 'en_file'")}
    ids = list(attendus)
    for k in range(0, len(ids), 100):
        for j in scalency.lire_demandes(ids[k:k + 100]):
            x, st = attendus.get(j.get("id")), j.get("status")
            if not x:
                continue
            info = str(j.get("reason") or j.get("status_label") or "")
            if st == "done":
                _noter_prix(x, "fait", info)
            elif st in ("failed", "cancelled", "skipped"):
                _noter_prix(x, "echec", info or "Scalency n'a pas fait le changement.")
            elif info != x["info"]:
                _noter_prix(x, "en_file", info)


ABANDON = 30 * 86400         # annonce plus en ligne et jamais republiée depuis 30 jours
_suivi = {"liste": 0.0}      # dernière liste des annonces en ligne déjà comparée


def garder_prix():
    """Demande d'Ethan (2026-12-26) : un prix changé l'est pour toujours, republications comprises. Scalency republie au prix de
    sa fiche ; si elle date d'avant le changement, la nouvelle annonce revient à l'ancien prix : on remet le bon.
    Seulement l'ancien prix exact : tout autre prix a été choisi après, on n'y touche pas. Une fois par liste relue (une heure)."""
    c = db.q1("SELECT valeur, quand FROM cache WHERE cle = 'ventes_en_ligne'")
    if not c or c["quand"] == _suivi["liste"]:
        return
    prix_en_ligne = {a["vinted_id"]: a["prix"] for a in json.loads(c["valeur"])}
    pareil = lambda a, b: abs((a or 0) - (b or 0)) < 0.005  # noqa: E731
    now = time.time()
    refuses = {x["vinted_id"] for x in db.q("SELECT vinted_id FROM dispo_prix WHERE auto = 1 AND etat = 'echec'")}      # compte en pause…
    db.ex("UPDATE dispo_prix SET etat = 'fait' WHERE auto = 1 AND etat = 'echec'")
    for x in db.q("SELECT * FROM dispo_prix WHERE etat = 'fait'"):
        vid = x["vinted_id"]
        if vid in prix_en_ligne:
            if pareil(prix_en_ligne[vid], x["prix"]):
                db.ex("UPDATE dispo_prix SET vu = 1, absente_le = 0 WHERE vinted_id = ?", (vid,))
            elif x["vu"]:
                db.ex("DELETE FROM dispo_prix WHERE vinted_id = ?", (vid,))        # Ethan a changé le prix lui-même depuis
            elif vid in refuses and pareil(prix_en_ligne[vid], x["avant"]):
                db.ex("UPDATE dispo_prix SET etat = 'attente' WHERE vinted_id = ?", (vid,))
            continue
        try:
            nouveau, item = str(scalency.annonce(vid).get("replaced_by") or ""), {}
            for _ in range(10):                                  # republiée plusieurs fois depuis : la dernière compte
                if not nouveau:
                    break
                item = scalency.annonce(nouveau)
                if not item.get("replaced_by"):
                    break
                nouveau = str(item["replaced_by"])
        except scalency.ErreurScalency as e:
            if e.http == 404:
                item = {}
            else:
                raise
        if not item.get("price"):
            if x["absente_le"] and now - x["absente_le"] > ABANDON:
                db.ex("DELETE FROM dispo_prix WHERE vinted_id = ?", (vid,))
            elif not x["absente_le"]:
                db.ex("UPDATE dispo_prix SET absente_le = ? WHERE vinted_id = ?", (now, vid))
            continue
        perdu = pareil(item["price"], x["avant"]) and not pareil(x["avant"], x["prix"])
        db.ex("DELETE FROM dispo_prix WHERE vinted_id = ?", (nouveau,))
        db.ex("UPDATE dispo_prix SET vinted_id = ?, etat = ?, vu = 0, absente_le = 0, auto = 1, job_id = NULL, info = '' WHERE vinted_id = ?",
              (nouveau, "attente" if perdu else "fait", vid))
    _suivi["liste"] = c["quand"]
    _memo["lignes"] = None


def _noter_prix(x: dict, etat: str, info: str):
    db.ex("UPDATE dispo_prix SET etat = ?, info = ? WHERE vinted_id = ?", (etat, info[:300], x["vinted_id"]))
    _memo["lignes"] = None
    if etat != "fait":
        return
    # Le prix Shein devient la référence, donc l'alerte s'en va, quand plus aucune annonce du groupe n'est en route ou refusée
    g = bilan()["groupes"].get(x["cle"])
    if g and g["etat"] in ("hausse", "baisse") and g["apres"] == x["shein"] and \
            all((a.get("changement") or {}).get("etat", "fait") == "fait" for a in g["annonces"]):
        _accepter(g)


def _accepter(g: dict):
    d = json.loads(db.q1("SELECT acceptes FROM dispo WHERE goods_id = ?", (g["gid"],))["acceptes"])
    d[g["cle"]] = g["apres"]
    db.ex("UPDATE dispo SET acceptes = ? WHERE goods_id = ?", (json.dumps(d, ensure_ascii=False), g["gid"]))
    # Prix d'achat de l'article dans Vinted Auto : ses prochaines annonces partent du nouveau prix Shein
    for p in db.q("SELECT * FROM produits WHERE goods_id = ? AND brouillon = 0", (g["gid"],)):
        v, fiche = panier.variante_sure(p), json.loads(p["donnees"] or "{}")
        if atelier.boutique(p["lien"]) != "shein" or not v or not g["variante"] or atelier._norm(v["nom"]) != atelier._norm(g["variante"]):
            continue
        for x in fiche["variantes"]:
            if x["nom"] == v["nom"]:
                x["prix"] = g["apres"]
        db.maj("produits", p["id"], donnees=fiche)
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
    champs = ("cle", "etat", "titre", "photo", "variante", "shein", "annonces", "lu", "avant", "apres", "conseille", "en_cours", "a_changer")
    lignes = sorted(_a_signaler(), key=lambda g: (ORDRE.index(g["etat"]), g["titre"]))
    h.json({
        "pret": pret, "erreur": "" if pret else ventes.ETAT["erreur"],
        "lignes": [{k: g.get(k) for k in champs} for g in lignes],
        "suivis": len(articles), "lus": sum(1 for lu in articles.values() if lu > now - 2 * 86400),
        "masques": sum(1 for g in b["groupes"].values() if g["masque"]),
        "par_boutique": {"sans_lien": b["sans_lien"], "temu": b["temu"]},
        # Republiées à l'ancien prix : le bon est redemandé tout seul
        "a_remettre": db.q("SELECT prix, etat, info FROM dispo_prix WHERE auto = 1 AND etat != 'fait'"),
        "extension": now - LECTURE["vu"] < 180, "bloque": LECTURE["bloque"] if LECTURE["bloque"] > now else 0,
    })


def r_vu(h):
    """Ethan a vu l'alerte : épuisé = ne plus la montrer tant que rien ne change ; prix = le nouveau prix devient la référence."""
    g = bilan()["groupes"].get(str(h.corps_json().get("cle") or ""))
    if not g or g["etat"] == "ok":
        raise ValueError("Cette alerte n'existe plus : actualise la page.")
    if g["etat"] in ("hausse", "baisse"):
        _accepter(g)
    else:
        d = json.loads(db.q1("SELECT masques FROM dispo WHERE goods_id = ?", (g["gid"],))["masques"])
        d[g["cle"]] = g["etat"]
        db.ex("UPDATE dispo SET masques = ? WHERE goods_id = ?", (json.dumps(d, ensure_ascii=False), g["gid"]))
        _memo["lignes"] = None
    h.json({"ok": True})


def r_prix(h):
    """{"cle", "prix"} : une alerte, au prix choisi par Ethan. {"cles": […]} : plusieurs hausses, chacune à son prix conseillé."""
    d = h.corps_json()
    if d.get("cles"):
        groupes = [bilan()["groupes"].get(str(c)) for c in d["cles"][:500]]
        n = sum(demander_prix(g["cle"], g["conseille"]) for g in groupes if g and g["etat"] == "hausse" and g["a_changer"])
        if not n:
            raise ValueError("Aucun prix à changer : actualise la page.")
    else:
        n = demander_prix(str(d.get("cle") or ""), atelier.lire_prix(d.get("prix")))
    atelier.lancer(envoyer_prix)
    h.json({"ok": True, "nombre": n})


def r_reprendre(h):
    """Ethan a résolu la vérification Shein : on n'attend pas la fin de la pause."""
    LECTURE.update(bloque=0.0, prochaine=0.0)
    h.json({"ok": True})


PATRON = ("admin",)
ROUTES = [
    ("GET", r"/api/dispo", r_dispo, PATRON),
    ("POST", r"/api/dispo/vu", r_vu, PATRON),
    ("POST", r"/api/dispo/prix", r_prix, PATRON),
    ("POST", r"/api/dispo/reprendre", r_reprendre, PATRON),
]
