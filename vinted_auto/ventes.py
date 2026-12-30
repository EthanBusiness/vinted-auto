"""Onglet « Best-sellers » : tes ventes lues dans Scalency, regroupées par article.

Pour chaque article : combien de ventes, ce que ça a rapporté, sur quels comptes il s'est vendu,
sur quels comptes il est en ligne en ce moment, et sur quels comptes on peut encore le mettre
(bouton « Mettre sur d'autres comptes » : l'article repart dans le circuit normal de Vinted Auto).

Les commandes (GET /orders) et les annonces en ligne (GET /items?status=active) sont relues en arrière-plan
et gardées en mémoire 15 minutes : la page s'affiche tout de suite avec la dernière lecture.
"""
import json
import re
import threading
import time
from collections import Counter, defaultdict
from urllib.parse import quote

from . import atelier, config, db, scalency

MORTES = ("echec", "annulee", "bloquee")   # annonces Vinted Auto qui ne sont pas (et ne seront pas) sur le compte
FRAICHEUR = 15 * 60          # au-delà, on relit Scalency en arrière-plan
JOURS_LUS = 30               # décision d'Ethan (2026-12-20) : les ventes plus anciennes datent d'un autre business
ETAT = {"en_cours": False, "erreur": "", "debut": 0.0, "progression": ""}
_verrou = threading.Lock()


def _prix(v) -> float:
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return 0.0


def _titre_norm(t: str) -> str:
    return re.sub(r"[^a-z0-9àâäçéèêëîïôöùûüÿœ]+", " ", (t or "").lower()).strip()


# ---------------------------------------------------------------- lecture Scalency

def commande_courte(o: dict) -> dict:
    """On ne garde que ce qui sert à l'onglet (une commande Scalency complète est très longue)."""
    items = o.get("items") or [o]
    total = _prix(o.get("subtotal"))
    annulee = o.get("state") == "cancelled" or o.get("normalized_status") == "cancelled"
    res = []
    for it in items:
        prix = _prix(it.get("selling_price"))
        if not prix and total:
            prix = round(total / len(items), 2)
        res.append({
            "sku": it.get("sku") or "", "titre": it.get("title") or o.get("title") or "",
            "photo": it.get("thumbnail") or (it.get("product") or {}).get("image") or "",
            "lien": it.get("supplier_link") or "", "vinted_id": str(it.get("vinted_id") or ""),
            "prix": prix, "achat": _prix(it.get("purchase_price") or (it.get("product") or {}).get("purchase_price")),
        })
    return {"id": o.get("id"), "date": o.get("order_date") or "", "compte": o.get("account") or "",
            "annulee": annulee, "items": res}


def annonce_courte(a: dict) -> dict:
    return {"compte": a.get("account_id") or "", "sku": a.get("sku") or "", "lien": a.get("supplier_link") or "",
            "titre": a.get("title") or "", "prix": _prix(a.get("price")), "vinted_id": str(a.get("id") or ""),
            "photo": a.get("photo_url") or ""}


def rafraichir():
    """Relit toutes les commandes et les annonces en ligne dans Scalency (quelques secondes à une minute)."""
    with _verrou:
        if ETAT["en_cours"]:
            return
        ETAT.update(en_cours=True, erreur="", debut=time.time())
    try:
        commandes = commandes_recentes(JOURS_LUS)
        db.cache_set("ventes_commandes", [commande_courte(o) for o in commandes])
        ETAT["progression"] = f"{len(commandes)} ventes lues, lecture des annonces en ligne…"
        try:
            annonces = scalency.tout_lire("/items", {"status": "active"}, max_pages=100)
            db.cache_set("ventes_en_ligne", [annonce_courte(a) for a in annonces])
        except scalency.ErreurScalency as e:
            atelier.log_erreur("lecture des annonces en ligne (best-sellers)", e)
    except scalency.ErreurScalency as e:
        ETAT["erreur"] = str(e)
    except Exception as e:  # noqa
        ETAT["erreur"] = "Lecture des ventes impossible : " + str(e)
        atelier.log_erreur("lecture des ventes (best-sellers)", e)
    finally:
        ETAT["en_cours"] = False
        ETAT["progression"] = ""


def commandes_recentes(jours: int) -> list:
    """Commandes des `jours` derniers jours : Scalency les donne de la plus récente à la plus ancienne,
    on s'arrête dès qu'une page dépasse la limite (au lieu de relire tout l'historique)."""
    limite = _iso_limite(jours)
    params, res = {"state": "all", "limit": 100}, []
    for _ in range(50):
        r = scalency.appel("GET", "/orders", params=params)
        page = r.get("data", [])
        res += [o for o in page if (o.get("order_date") or "") >= limite]
        ETAT["progression"] = f"{len(res)} ventes lues…"
        if not r.get("has_more") or not r.get("next_cursor") or (page and (page[-1].get("order_date") or "") < limite):
            break
        params["cursor"] = r["next_cursor"]
    return res


def lancer_rafraichir():
    if not ETAT["en_cours"]:
        threading.Thread(target=rafraichir, daemon=True).start()


def _donnees():
    """(commandes, annonces en ligne, âge de la lecture en secondes ou None)."""
    r = db.q1("SELECT valeur, quand FROM cache WHERE cle = 'ventes_commandes'")
    if not r:
        return None, [], None
    en_ligne = db.q1("SELECT valeur FROM cache WHERE cle = 'ventes_en_ligne'")
    return json.loads(r["valeur"]), json.loads(en_ligne["valeur"]) if en_ligne else [], time.time() - r["quand"]


# ---------------------------------------------------------------- regroupement par article

class Cles:
    """Donne la même clé à toutes les ventes / annonces d'un même article, même si l'une n'a que le SKU
    et l'autre que le lien Shein (on apprend les correspondances SKU <-> lien au passage)."""

    def __init__(self):
        self.sku_vers_gid = {}
        self.produit_par_gid = {}
        self.produit_par_sku = {}
        self.produit_par_vinted = {}
        self.gid_du_produit = {}
        self.sku_du_produit = {}
        for p in db.q("SELECT id, lien, goods_id, sku FROM produits WHERE brouillon = 0 ORDER BY id"):
            gid = p["goods_id"] or atelier.goods_id_de(p["lien"] or "")
            sku = atelier.sku_de(p)
            self.sku_du_produit[p["id"]] = sku
            if gid:
                self.gid_du_produit[p["id"]] = gid
                self.produit_par_gid.setdefault(gid, p["id"])
                self.sku_vers_gid.setdefault(sku, gid)
            self.produit_par_sku.setdefault(sku, p["id"])
        for a in db.q("SELECT produit_id, vinted_id FROM annonces WHERE vinted_id != ''"):
            self.produit_par_vinted[str(a["vinted_id"])] = a["produit_id"]

    def apprendre(self, sku, lien):
        gid = atelier.goods_id_de(lien or "") if lien else ""
        if sku and gid:
            self.sku_vers_gid.setdefault(sku, gid)

    def cle(self, sku, lien, titre, vinted_id=""):
        gid = (atelier.goods_id_de(lien or "") if lien else "") or self.sku_vers_gid.get(sku or "", "")
        if not gid and vinted_id in self.produit_par_vinted:
            pid = self.produit_par_vinted[vinted_id]
            gid = self.gid_du_produit.get(pid, "")
            if not gid:
                return "p" + str(pid)
        if gid:
            return "g" + gid
        if sku:
            return "s" + sku
        return "t" + _titre_norm(titre)[:80]

    def produit(self, cle, skus=(), vinted_ids=()):
        if cle.startswith("p"):
            return int(cle[1:])
        if cle.startswith("g") and cle[1:] in self.produit_par_gid:
            return self.produit_par_gid[cle[1:]]
        for s in skus:
            if s in self.produit_par_sku:
                return self.produit_par_sku[s]
        for v in vinted_ids:
            if v in self.produit_par_vinted:
                return self.produit_par_vinted[v]
        return None


    def fiches(self, cle, pid=None, skus=(), vinted_ids=()) -> set:
        """Toutes les fiches Vinted Auto de cet article : l'originale, ses modifications, ses copies."""
        res = {pid} if pid else set()
        res |= {self.produit_par_vinted[v] for v in vinted_ids if v in self.produit_par_vinted}
        for i, sku in self.sku_du_produit.items():
            if sku in skus or (cle.startswith("g") and self.gid_du_produit.get(i) == cle[1:]):
                res.add(i)
        return res


def modifications() -> list:
    """Modifications (« Articles › Sur Vinted »), la plus récente d'abord. Une copie reprend leur prix, et les photos qu'Ethan y a
    choisies : elles montrent le vrai article, celles prises toutes seules sur la fiche sont parfois trompeuses."""
    res = []
    for p in db.q("SELECT p.id, p.donnees, p.taille_demandee, a.remplace_vinted_id, a.prix FROM produits p JOIN annonces a ON a.produit_id = p.id "
                  "WHERE a.remplace_vinted_id != '' AND p.statut = 'lu' "
                  "ORDER BY a.modif_le DESC, a.id DESC"):
        photos = json.loads(p["donnees"] or "{}").get("photos_choisies") or []
        res.append({"produit_id": p["id"], "photos": photos, "variante": atelier.demande_du_produit(p), "prix": p["prix"] or 0,
                    "vinted_id": str(p["remplace_vinted_id"])})
    return res


def _iso_limite(jours: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - jours * 86400)) if jours else ""


def classement(jours: int = 30, compte: str = "") -> dict:
    commandes, en_ligne, age = _donnees()
    if commandes is None:
        return {"pret": False}
    comptes = {c["id"]: c for c in db.q("SELECT * FROM comptes")}
    login_vers_id = {(c.get("login") or "").lower(): i for i, c in comptes.items()}
    cles = Cles()
    for o in commandes:
        for it in o["items"]:
            cles.apprendre(it["sku"], it["lien"])
    for a in en_ligne:
        cles.apprendre(a["sku"], a["lien"])

    limite = _iso_limite(jours)
    groupes = {}
    par_compte = defaultdict(lambda: {"ventes": 0, "ca": 0.0, "annulees": 0})
    total = {"ventes": 0, "ca": 0.0, "annulees": 0}
    for o in commandes:
        if limite and o["date"] < limite:
            continue
        login = o["compte"] or "?"
        if compte and login.lower() != compte.lower():
            continue
        for it in o["items"]:
            k = cles.cle(it["sku"], it["lien"], it["titre"], it["vinted_id"])
            g = groupes.get(k)
            if not g:
                g = groupes[k] = {"cle": k, "titre": it["titre"], "photo": it["photo"], "lien": it["lien"], "ventes": 0,
                                  "annulees": 0, "ca": 0.0, "derniere": "", "comptes": Counter(), "skus": set(),
                                  "vinted_ids": set(), "achats": []}
            if o["date"] > g["derniere"]:
                g["derniere"], g["titre"] = o["date"], it["titre"] or g["titre"]
                g["photo"] = it["photo"] or g["photo"]
            g["lien"] = g["lien"] or it["lien"]
            if it["sku"]:
                g["skus"].add(it["sku"])
            if it["vinted_id"]:
                g["vinted_ids"].add(it["vinted_id"])
            if o["annulee"]:
                g["annulees"] += 1
                par_compte[login]["annulees"] += 1
                total["annulees"] += 1
                continue
            g["ventes"] += 1
            g["ca"] += it["prix"]
            g["comptes"][login] += 1
            if it["achat"]:
                g["achats"].append(it["achat"])
            par_compte[login]["ventes"] += 1
            par_compte[login]["ca"] += it["prix"]
            total["ventes"] += 1
            total["ca"] += it["prix"]

    # Où l'article est en ligne en ce moment (toutes annonces Scalency, pas seulement celles de Vinted Auto)
    en_ligne_par_cle = defaultdict(set)
    annonces_par_compte = Counter()
    for a in en_ligne:
        en_ligne_par_cle[cles.cle(a["sku"], a["lien"], a["titre"], a["vinted_id"])].add(a["compte"])
        annonces_par_compte[a["compte"]] += 1

    categories = {r["goods_id"]: r for r in db.q("SELECT goods_id, cat_id, nom FROM categories_shein WHERE cat_id != ''")}
    publiables = [c for c in comptes.values() if atelier.compte_publiable(c)]
    modifs = modifications()
    lignes = []
    for g in groupes.values():
        if not g["ventes"] and not g["annulees"]:
            continue
        pid = cles.produit(g["cle"], g["skus"], g["vinted_ids"])
        p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,)) if pid else None
        achat = atelier.prix_achat_produit(p) if p else 0.0
        if not achat and g["achats"]:
            achat = sum(g["achats"]) / len(g["achats"])
        prix_moyen = g["ca"] / g["ventes"] if g["ventes"] else 0.0
        lien = g["lien"] or (p["lien"] if p else "")
        cat = categories.get(atelier.goods_id_de(lien)) or {}
        fiches = cles.fiches(g["cle"], pid, g["skus"], g["vinted_ids"])
        siennes = [m for m in modifs if m["produit_id"] in fiches or m["vinted_id"] in g["vinted_ids"]]
        fiches |= {m["produit_id"] for m in siennes}
        modif = next((m for m in siennes if m["photos"]), None)
        # Sans photos choisies, la copie part de la fiche d'origine : le prix ne suit que si c'est la même variante
        prix_de = modif or next((m for m in siennes if p and m["variante"] == atelier.demande_du_produit(p)), None)
        dans_va = {}
        for i in sorted(fiches):
            for a in db.q("SELECT compte_id, statut FROM annonces WHERE produit_id = ?", (i,)):
                if a["statut"] not in MORTES or a["compte_id"] not in dans_va:
                    dans_va[a["compte_id"]] = a["statut"]
        ids_en_ligne = en_ligne_par_cle.get(g["cle"], set())
        en_cours = {i for i, st in dans_va.items() if st != "publiee" and st not in MORTES}
        # Un compte qui a déjà une annonce Vinted Auto de ce produit (même vendue) n'est pas proposé :
        # la remise en vente sur le même compte, c'est le Restocker de Scalency.
        deja = {i for i, st in dans_va.items() if st not in MORTES} | ids_en_ligne
        libres = [c for c in publiables if c["id"] not in deja]
        lignes.append({
            "cle": g["cle"], "titre": g["titre"], "photo": g["photo"], "lien": lien,
            "ventes": g["ventes"], "annulees": g["annulees"], "ca": round(g["ca"], 2), "prix_moyen": round(prix_moyen, 2),
            "cat_id": cat.get("cat_id", ""), "categorie": cat.get("nom", ""),
            "recherche": lien_categorie(lien, g["titre"], cat.get("cat_id", "")),
            "derniere": g["derniere"], "produit_id": p["id"] if p else None,
            "prix_achat": round(achat, 2) if achat else None,
            "marge": round(prix_moyen - achat, 2) if achat and g["ventes"] else None,
            "vendu_sur": [{"login": l, "id": login_vers_id.get(l.lower(), ""), "n": n} for l, n in g["comptes"].most_common()],
            "en_ligne_sur": sorted((comptes.get(i) or {}).get("login") or i for i in ids_en_ligne
                                   if not atelier.compte_mort(comptes.get(i))),
            "en_cours_sur": sorted((comptes.get(i) or {}).get("login") or i for i in en_cours),
            "deja": sorted(deja), "prix_copie": round(prix_de["prix"], 2) if prix_de and prix_de["prix"] else None,
            "modif": {k: modif[k] for k in ("produit_id", "photos", "variante")} if modif else None,
            "libres": [{"id": c["id"], "login": c["login"]} for c in sorted(libres, key=lambda c: c["login"] or "")],
        })
    lignes.sort(key=lambda l: (-l["ventes"], -l["ca"], l["annulees"]))

    stats_comptes = []
    for login, s in par_compte.items():
        cid = login_vers_id.get(login.lower(), "")
        c = comptes.get(cid) or {}
        stats_comptes.append({"login": login, "id": cid, "ventes": s["ventes"], "ca": round(s["ca"], 2),
                              "annulees": s["annulees"], "en_ligne": annonces_par_compte.get(cid, 0),
                              # un compte banni garde ses ventes, sans badge (il n'est plus proposé nulle part)
                              "statut": "" if atelier.compte_mort(c) else (c.get("statut") or "ok")})
    stats_comptes.sort(key=lambda s: (-s["ventes"], -s["ca"]))
    return {
        "pret": True, "age": int(age or 0), "jours": jours, "compte": compte,
        "total": {"ventes": total["ventes"], "ca": round(total["ca"], 2), "annulees": total["annulees"],
                  "articles": len([l for l in lignes if l["ventes"]])},
        "comptes": stats_comptes, "lignes": lignes[:300],
        "lecture_en_ligne": bool(en_ligne),
    }


# ---------------------------------------------------------------- articles du même genre qu'un best-seller
# Décision d'Ethan (2026-12-22) : copier un best-seller sur ses autres comptes, c'est se faire concurrence à soi-même.
# On cherche plutôt un AUTRE article du même genre, pour un compte qui ne vend pas ce best-seller.

MOTS_VIDES = set("""a à au aux avec avez d de des dans du en et état etat l la le les neuf ou par pour s sans sur taille tailles très tres
un une bon shein temu femme homme fille idéal idéale parfait parfaite style tendance xs m xl xxl xxxl unique cm mm pcs pièce pièces lot""".split())
COULEURS_TITRE = re.compile(
    r"^(noir|blanc|blanche|gris|beige|rose|violet|violette|rouge|jaune|bleu|vert|orange|marron|bordeaux|kaki|marine|crème|creme|"
    r"argent|argenté|argentée|doré|dorée|écru|ecru|multicolore|camel|turquoise|lilas|corail|menthe|moutarde|clair|claire|foncé|foncée)e?s?$")


def mots_recherche(titre: str) -> str:
    """Mots à chercher en boutique pour trouver des articles du même genre : le titre sans la taille ni la couleur."""
    mots = []
    for m in re.split(r"[^a-zàâäçéèêëîïôöùûüÿœ]+", re.sub(r"#\S+", " ", (titre or "").lower())):
        if len(m) > 1 and m not in MOTS_VIDES and not COULEURS_TITRE.match(m) and m not in mots:
            mots.append(m)
    return " ".join(mots[:4])


def lien_categorie(lien: str, titre: str, cat_id: str) -> str:
    """Page de la boutique où chercher un autre article de la même niche.
    Shein : la catégorie exacte de l'article vendu (demande d'Ethan : une recherche par titre donne de mauvais résultats) ;
    '' si elle n'est pas encore connue. L'adresse ne dépend que du numéro de catégorie (vérifié sur fr.shein.com).
    Temu : pas de numéro de catégorie sur les fiches, on garde une recherche par mots."""
    if atelier.boutique(lien or "") == "temu":
        return "https://www.temu.com/search_result.html?search_key=" + quote(mots_recherche(titre) or _titre_norm(titre))
    return f"https://fr.shein.com/categorie-c-{cat_id}.html" if cat_id else ""


# prochaine : pas de nouvelle lecture avant ; bloque : Shein a demandé une vérification ; vu : dernier passage de l'extension 3.5+
LECTURE_CAT = {"prochaine": 0.0, "bloque": False, "vu": 0.0}
_verrou_cat = threading.Lock()


def lien_shein_fr(lien: str) -> str:
    """La même fiche sur le Shein français : le numéro d'article et la catégorie sont les mêmes partout, mais les fiches
    d'un autre pays (us.shein.com…) affichent une vérification anti-robot depuis la France."""
    return re.sub(r"(?i)^(https?://)[a-z]{2,4}(\.shein\.com\b)", r"\1fr\2", atelier.lien_propre(lien))


def _sans_categorie(l: dict) -> bool:
    return bool(l["ventes"] and not l["cat_id"] and atelier.boutique(l["lien"] or "") == "shein" and atelier.goods_id_de(l["lien"]))


def etat_categories(lignes: list) -> dict:
    """Où en est la lecture des catégories, affiché dans Best-sellers pour savoir pourquoi un bouton ouvre encore la fiche."""
    now = time.time()
    return {"lues": sum(1 for l in lignes if l["ventes"] and l["cat_id"]), "reste": sum(1 for l in lignes if _sans_categorie(l)),
            "extension": now - LECTURE_CAT["vu"] < 180, "bloque": LECTURE_CAT["bloque"] and LECTURE_CAT["prochaine"] > now}


def categories_a_lire() -> list:
    """Best-sellers Shein dont on ne connaît pas encore la catégorie : l'extension ouvre leur fiche, 5 toutes les 2 minutes,
    et seulement quand aucun lien collé n'attend. 10 essais par article, espacés d'une heure."""
    now = time.time()
    with _verrou_cat:
        if now < LECTURE_CAT["prochaine"]:
            return []
        LECTURE_CAT.update(prochaine=now + 120, bloque=False)
        vus = {r["goods_id"]: r for r in db.q("SELECT * FROM categories_shein")}
        res = []
        for l in classement(JOURS_LUS).get("lignes") or []:
            gid = atelier.goods_id_de(l["lien"] or "")
            c = vus.get(gid) or {}
            if not _sans_categorie(l) or c.get("essais", 0) >= 10 or c.get("quand", 0) > now - 3600:
                continue
            db.ex("INSERT INTO categories_shein(goods_id, quand, essais) VALUES (?, ?, 1) ON CONFLICT(goods_id) DO UPDATE SET "
                  "quand = excluded.quand, essais = essais + 1", (gid, now))
            res.append({"id": "cat-" + gid, "lien": lien_shein_fr(l["lien"])})
            if len(res) >= 5:
                break
        return res


def recevoir_categorie(gid: str, d: dict):
    if d.get("bloque"):
        LECTURE_CAT.update(prochaine=time.time() + 1800, bloque=True)      # Shein demande une vérification : on laisse passer 30 min
        return
    if d.get("cat_id") and LECTURE_CAT["bloque"]:          # une autre fiche passe : Shein ne bloque pas tout, on continue
        LECTURE_CAT.update(prochaine=time.time() + 120, bloque=False)
    atelier.retenir_categorie(gid, re.sub(r"\D", "", str(d.get("cat_id") or ""))[:20], str(d.get("categorie") or "")[:200])


def _sans_ce_best_seller(ligne: dict) -> list:
    """Comptes où l'article n'est ni en ligne, ni en préparation, ni vendu ces 30 derniers jours."""
    vendeurs = {v["id"] for v in ligne["vendu_sur"]}
    return [c for c in ligne["libres"] if c["id"] not in vendeurs]


def idees_niche(debut_jour: float, limite: int = 6) -> dict:
    """Best-sellers des 30 derniers jours dont il faut trouver des articles proches, avec les comptes à servir en premier.
    Ceux pour lesquels rien n'a encore été trouvé aujourd'hui passent devant."""
    if not config.get("SCALENCY_API_KEY"):
        return {"pret": False, "sans_cle": True, "lignes": []}
    res = classement(JOURS_LUS)
    if not res.get("pret") or res["age"] > FRAICHEUR:
        lancer_rafraichir()
    if not res.get("pret"):
        return {"pret": False, "lignes": [], "en_cours": ETAT["en_cours"], "erreur": ETAT["erreur"]}
    trouves = {r["niche_de"]: r["n"] for r in db.q(
        "SELECT niche_de, COUNT(*) AS n FROM produits WHERE niche_de != '' AND brouillon = 0 AND cree >= ? GROUP BY niche_de",
        (debut_jour,))}
    from . import equipe
    charge, besoins = atelier.charge_comptes(), equipe.besoins(True)
    # Tri stable : d'abord ceux qu'on peut ouvrir (catégorie connue), puis ceux sans article trouvé aujourd'hui
    vendus = sorted((l for l in res["lignes"] if l["ventes"]), key=lambda l: (not l["recherche"], trouves.get(l["cle"], 0) > 0))
    return {"pret": True, "total": len(vendus), "lignes": [
        {"cle": l["cle"], "titre": l["titre"], "photo": l["photo"], "ventes": l["ventes"],
         "trouves": trouves.get(l["cle"], 0), "recherche": l["recherche"], "categorie": l["categorie"], "lien": l["lien"],
         "comptes": sorted(_sans_ce_best_seller(l), key=lambda c: (besoins.get(c["id"], 2), charge.get(c["id"], 0)))[:3]} for l in vendus[:limite]]}


# ---------------------------------------------------------------- option : remettre le même article sur d'autres comptes

def _copie_de_modification(pid: int) -> int:
    """Fiche à part pour les copies : même variante, mêmes photos choisies. Toucher ensuite à la modification ne change pas les copies."""
    now = time.time()
    return db.ex("INSERT INTO produits(lien, goods_id, sku, statut, taille_demandee, donnees, analyse, type_produit, type_manuel, "
                 "prix_achat_manuel, ajoute_par, cree, maj) SELECT lien, goods_id, sku, 'lu', taille_demandee, donnees, analyse, "
                 "type_produit, type_manuel, prix_achat_manuel, 'remise', ?, ? FROM produits WHERE id = ?", (now, now, pid))


def annonces_en_plus(pid: int, comptes: list, prix: float = 0, a_choisir: bool = False) -> dict:
    """Ajoute une annonce par compte à un produit : texte et photos propres à chacune. prix : gardé tel quel (0 = calculé depuis Shein).
    a_choisir : attend toujours le choix de la variante et des photos. -> {"ids", "statut", "produits" (fiches à lire)}"""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
    if p["statut"] != "lu":
        statut = "lecture"
    elif a_choisir or atelier.besoin_variante(json.loads(p["donnees"] or "{}"), atelier.demande_du_produit(p)):
        statut = "variante"
    else:
        statut = "generation"
    n0 = db.q1("SELECT COALESCE(MAX(variation), -1) + 1 AS n FROM annonces WHERE produit_id = ?", (pid,))["n"]
    now = time.time()
    ids = [db.ex("INSERT INTO annonces(produit_id, compte_id, statut, variation, prix, prix_manuel, cree, maj) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (pid, c, statut, n0 + i, prix or 0, 1 if prix else 0, now, now)) for i, c in enumerate(comptes)]
    if statut == "generation":
        atelier.lancer(atelier.generer, pid, ids)
    if statut == "lecture" and p["statut"] == "erreur":
        db.maj("produits", pid, statut="lecture", erreur="")
    return {"ids": ids, "statut": statut, "produits": [{"id": pid, "lien": p["lien"]}] if statut == "lecture" else []}


def remettre(cle: str, comptes: list) -> dict:
    """Met l'article sur d'autres comptes : nouvelles annonces du même produit (texte et photos propres à chaque compte)."""
    if not comptes:
        raise ValueError("Coche au moins un compte.")
    res = classement(JOURS_LUS)
    if not res.get("pret"):
        raise ValueError("Les ventes ne sont pas encore lues : réessaie dans un instant.")
    ligne = next((l for l in res["lignes"] if l["cle"] == cle), None)
    if not ligne:
        raise ValueError("Article introuvable dans tes ventes.")
    comptes = atelier.comptes_publiables(comptes)
    pid = ligne["produit_id"]
    nouveaux = [c for c in comptes if c not in ligne["deja"]]
    if not nouveaux:
        raise ValueError("Cet article a déjà une annonce sur ces comptes (regarde dans Articles).")
    if ligne["modif"]:
        pid = _copie_de_modification(ligne["modif"]["produit_id"])
    if pid and db.q1("SELECT id FROM produits WHERE id = ?", (pid,)):
        r = annonces_en_plus(pid, nouveaux, ligne["prix_copie"] or 0)
        return {"produit_id": pid, "nombre": len(r["ids"]), "produits": r["produits"],
                "message": f"{len(r['ids'])} annonce(s) en préparation" +
                           (f", avec les {len(ligne['modif']['photos'])} photo(s) choisies dans ta modification." if ligne["modif"] else ".") + (" Choisis la variante dans Articles." if r["statut"] == "variante" else "")}
    lien = ligne.get("lien") or ""
    if not atelier.boutique(lien):
        raise ValueError("Scalency ne connaît pas le lien Shein ou Temu de cet article : ajoute-le à la main dans « Nouvelle annonce ».")
    produits = atelier.importer(lien, nouveaux)
    for pr in produits:       # une remise n'est pas du sourcing (compté à part dans « Ma journée »)
        db.maj("produits", pr["id"], ajoute_par="remise")
    return {"produit_id": produits[0]["id"] if produits else None, "nombre": len(nouveaux), "produits": produits,
            "message": f"Fiche en lecture, puis {len(nouveaux)} annonce(s) seront préparées."}


# ---------------------------------------------------------------- routes du site

def r_bestsellers(h):
    jours = h.params.get("jours") or "30"
    jours = min(int(jours), JOURS_LUS) if jours.isdigit() and int(jours) > 0 else JOURS_LUS
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"pret": False, "sans_cle": True})
    res = classement(jours, h.params.get("compte") or "")
    if not res.get("pret") or res["age"] > FRAICHEUR:
        lancer_rafraichir()
    if res.get("pret"):
        res["categories"] = etat_categories(res["lignes"])
    res["en_cours"] = ETAT["en_cours"]
    res["progression"] = ETAT["progression"]
    res["erreur"] = ETAT["erreur"]
    h.json(res)


def r_actualiser(h):
    lancer_rafraichir()
    h.json({"ok": True, "en_cours": True})


def r_remettre(h):
    d = h.corps_json()
    r = remettre(str(d.get("cle") or ""), [str(c) for c in d.get("comptes") or []])   # ValueError -> message affiché
    db.noter("remise", f"{(r.get('nombre') or 0)} compte(s) : " + r["message"], produit_id=r.get("produit_id"))
    h.json(dict(r, ok=True))


ADMIN = ("admin", "equipe")
ROUTES = [
    ("GET", r"/api/bestsellers", r_bestsellers, ADMIN),
    ("POST", r"/api/bestsellers/actualiser", r_actualiser, ADMIN),
    ("POST", r"/api/bestsellers/remettre", r_remettre, ADMIN),
]
