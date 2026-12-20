"""Traqueur de niches Vinted : quelles catégories se vendent le plus, avec peu d'offre et une bonne marge.

Comment ça marche (sans compte Vinted, sans connexion) :
- le site lit les résultats de recherche publics de Vinted, comme un visiteur qui n'est pas connecté ;
- pour chaque catégorie (toutes : femmes, hommes, enfants, maison, jeux, high-tech, animaux…) il prend
  une « photo » des 96 annonces les plus récentes, puis revient environ 1 h 30 plus tard (« contrôle ») ;
- les annonces de la photo qui ont disparu entre-temps ont presque toutes été vendues (quelques-unes ont
  simplement été supprimées) : c'est notre mesure de la vitesse de vente ;
- le nombre total d'annonces de la catégorie donne l'offre (la concurrence).

Une requête toutes les ~7 secondes au plus, un plafond par jour, et une pause automatique si Vinted
demande de ralentir. La collecte tourne toute seule tant que le site est ouvert, et reprend chaque jour.
"""
import bisect
import http.cookiejar
import json
import os
import random
import re
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

from . import config, db, scalency
from .vinted import sans_accents

BASE = os.environ.get("VINTED_BASE_URL", "https://www.vinted.fr").rstrip("/")
PAUSE_TEST = os.environ.get("VINTED_AUTO_NICHES_PAUSE")              # tests : pause forcée entre 2 requêtes
DELAI_CONTROLE = float(os.environ.get("VINTED_AUTO_NICHES_CONTROLE") or 5400)   # 1 h 30 entre photo et contrôle
DEMARRAGE = float(os.environ.get("VINTED_AUTO_NICHES_DEMARRAGE") or 60)         # attente après le lancement du site
PAR_PAGE = 96
PAGES_MAX = 4
MIN_SUIVIS = 15          # en dessous, pas assez d'annonces suivies pour juger une catégorie
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

REGLAGES = {
    "niches_actif": "1",          # collecte automatique allumée
    "niches_pause": "7",          # secondes entre 2 requêtes (en moyenne)
    "niches_max_jour": "3000",    # requêtes Vinted au plus par jour
    "niches_ratio_achat": "0.30", # prix d'achat Shein/Temu ≈ 30 % du prix de vente Vinted (si pas de vraie donnée)
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS niche_cats (
    id INTEGER PRIMARY KEY, titre TEXT, chemin TEXT, famille TEXT, actif INTEGER DEFAULT 1,
    visite_le REAL DEFAULT 0, photo_le REAL DEFAULT 0, photo_ids TEXT DEFAULT '[]',
    photo_min INTEGER DEFAULT 0, photo_max INTEGER DEFAULT 0, controle_du REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS niche_articles (
    id INTEGER PRIMARY KEY, cat INTEGER, titre TEXT, prix REAL, marque TEXT, taille TEXT, etat TEXT,
    favoris INTEGER DEFAULT 0, vues INTEGER DEFAULT 0, cree REAL, vu_le REAL, photo TEXT, url TEXT,
    vendeur INTEGER, suivi INTEGER DEFAULT 0, disparu INTEGER DEFAULT 0, disparu_le REAL
);
CREATE INDEX IF NOT EXISTS ix_na_cat ON niche_articles(cat, vu_le);
CREATE INDEX IF NOT EXISTS ix_na_disp ON niche_articles(disparu, disparu_le);
CREATE TABLE IF NOT EXISTS niche_jour (
    jour TEXT, cat INTEGER, offre INTEGER, flux REAL, prix_median REAL, vendeurs INTEGER,
    suivis INTEGER DEFAULT 0, disparus INTEGER DEFAULT 0, heures REAL DEFAULT 0, controles INTEGER DEFAULT 0,
    somme_prix_vendus REAL DEFAULT 0, PRIMARY KEY (jour, cat)
);
"""

ETAT = {"statut": "attente", "message": "La collecte démarre une minute après l'ouverture du site.",
        "pause_jusqua": 0, "blocages": 0, "requetes": 0, "jour": "", "derniere": "", "erreur": ""}
_verrou = threading.Lock()


class ErreurVinted(Exception):
    def __init__(self, message, http=0):
        super().__init__(message)
        self.http = http


def init():
    with db._verrou_ecriture:
        db.cx().executescript(SCHEMA)
        for k, v in REGLAGES.items():
            db.cx().execute("INSERT OR IGNORE INTO reglages(cle, valeur) VALUES (?, ?)", (k, v))
        db.cx().commit()


def reglage(cle) -> str:
    return db.reglage(cle) or REGLAGES.get(cle, "")


def nombre(cle, defaut):
    try:
        return float(str(reglage(cle)).replace(",", "."))
    except ValueError:
        return defaut


def aujourdhui():
    return time.strftime("%Y-%m-%d")


def debut_du_jour():
    t = time.localtime()
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


# ---------------------------------------------------------------- lecture de Vinted (sans compte)

class Vinted:
    """Visiteur anonyme : ouvre la page d'accueil (cookie de visiteur), puis lit la recherche publique."""

    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.pret = False

    def _lire(self, url, page_html=False):
        with _verrou:
            ETAT["requetes"] += 1
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml" if page_html else "application/json, text/plain, */*",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6",
        })
        with self.op.open(req, timeout=30) as r:
            return r.read()

    def ouvrir(self):
        try:
            self._lire(BASE + "/", page_html=True)
        except urllib.error.HTTPError as e:
            raise ErreurVinted(f"Vinted refuse la page d'accueil ({e.code}).", e.code)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErreurVinted(f"Impossible de joindre Vinted ({e}).")
        self.pret = True

    def get(self, chemin, params=None):
        if not self.pret:
            self.ouvrir()
        url = BASE + chemin + ("?" + urllib.parse.urlencode(params) if params else "")
        for essai in range(2):
            try:
                return json.loads(self._lire(url).decode("utf-8") or "{}")
            except urllib.error.HTTPError as e:
                if e.code == 401 and essai == 0:      # cookie de visiteur expiré : on en reprend un
                    self.jar.clear()
                    self.ouvrir()
                    continue
                raise ErreurVinted(f"Vinted a répondu {e.code}.", e.code)
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                raise ErreurVinted(f"Impossible de joindre Vinted ({e}).")
            except ValueError:
                raise ErreurVinted("Réponse de Vinted illisible (page anti-robot ?).", 403)
        raise ErreurVinted("Vinted refuse l'accès visiteur.", 401)

    def annonces(self, cat, page=1):
        return self.get("/api/v2/catalog/items", {"catalog_ids": cat, "order": "newest_first",
                                                   "per_page": PAR_PAGE, "page": page})


VINTED = Vinted()


def _prix(v):
    if isinstance(v, dict):
        v = v.get("amount")
    try:
        return round(float(str(v).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return 0.0


def lire_article(it: dict, cat: int, now: float) -> dict:
    photo = it.get("photo") or {}
    hr = photo.get("high_resolution") or {}
    cree = hr.get("timestamp") or it.get("created_at_ts")
    try:
        cree = float(cree) if cree else None
    except (TypeError, ValueError):
        cree = None
    vendeur = (it.get("user") or {}).get("id")
    url = it.get("url") or f"{BASE}/items/{it.get('id')}"
    if url.startswith("/"):
        url = BASE + url
    return {
        "id": int(it["id"]), "cat": cat, "titre": str(it.get("title") or "")[:200], "prix": _prix(it.get("price")),
        "marque": str(it.get("brand_title") or "")[:80], "taille": str(it.get("size_title") or "")[:40],
        "etat": str(it.get("status") or "")[:40], "favoris": int(it.get("favourite_count") or 0),
        "vues": int(it.get("view_count") or 0), "cree": cree, "vu_le": now,
        "photo": str(photo.get("url") or "")[:500], "url": url[:500], "vendeur": vendeur,
    }


def enregistrer_articles(arts):
    with db._verrou_ecriture:
        db.cx().executemany(
            "INSERT INTO niche_articles(id, cat, titre, prix, marque, taille, etat, favoris, vues, cree, vu_le, photo, url, vendeur) "
            "VALUES (:id, :cat, :titre, :prix, :marque, :taille, :etat, :favoris, :vues, :cree, :vu_le, :photo, :url, :vendeur) "
            "ON CONFLICT(id) DO UPDATE SET favoris = excluded.favoris, vues = excluded.vues, vu_le = excluded.vu_le, "
            "prix = excluded.prix, cat = excluded.cat", arts)
        db.cx().commit()


def maj_jour(cat, **champs):
    """Ajoute/écrase les chiffres du jour d'une catégorie. Les champs « +x » s'additionnent."""
    jour = aujourdhui()
    db.ex("INSERT OR IGNORE INTO niche_jour(jour, cat) VALUES (?, ?)", (jour, cat))
    sets, vals = [], []
    for k, v in champs.items():
        if k.startswith("plus_"):
            sets.append(f"{k[5:]} = COALESCE({k[5:]}, 0) + ?")
        else:
            sets.append(f"{k} = ?")
        vals.append(v)
    db.ex(f"UPDATE niche_jour SET {', '.join(sets)} WHERE jour = ? AND cat = ?", (*vals, jour, cat))


def flux_par_horodatage(arts):
    """Nouvelles annonces par jour, estimées avec la date de mise en ligne des annonces récentes."""
    ts = sorted(a["cree"] for a in arts if a.get("cree"))
    if len(ts) < 10 or ts[-1] - ts[0] <= 0:
        return None
    return round((len(ts) - 1) / (ts[-1] - ts[0]) * 86400, 1)


def seuil_robuste(ids):
    """Plus petit numéro d'annonce « normal » de la liste (ignore quelques vieilles annonces remontées)."""
    ids = sorted(ids, reverse=True)
    if not ids:
        return None
    return ids[min(len(ids) - 1, int(len(ids) * 0.95))]


def photo(cat):
    now = time.time()
    r = VINTED.annonces(cat)
    arts = [lire_article(it, cat, now) for it in (r.get("items") or []) if it.get("id")]
    offre = ((r.get("pagination") or {}).get("total_entries"))
    if arts:
        enregistrer_articles(arts)
    prix = [a["prix"] for a in arts if a["prix"]]
    champs = {"vendeurs": len({a["vendeur"] for a in arts if a["vendeur"]})}
    if offre is not None:
        champs["offre"] = int(offre)
    if prix:
        champs["prix_median"] = round(statistics.median(prix), 2)
    f = flux_par_horodatage(arts)
    if f is not None:
        champs["flux"] = f
    maj_jour(cat, **champs)
    ids = [a["id"] for a in arts]
    db.ex("UPDATE niche_cats SET visite_le = ?, photo_le = ?, photo_ids = ?, photo_min = ?, photo_max = ?, controle_du = ? WHERE id = ?",
          (now, now, json.dumps(ids), min(ids) if ids else 0, max(ids) if ids else 0,
           now + DELAI_CONTROLE if len(ids) >= 3 else 0, cat))


def controle(c: dict):
    cat = c["id"]
    now = time.time()
    snap = json.loads(c["photo_ids"] or "[]")
    presents, tous_ids, nouveaux, tout_vu = set(), [], 0, False
    for page in range(1, PAGES_MAX + 1):
        r = VINTED.annonces(cat, page)
        items = [it for it in (r.get("items") or []) if it.get("id")]
        arts = [lire_article(it, cat, now) for it in items]
        if arts:
            enregistrer_articles(arts)
        for a in arts:
            presents.add(a["id"])
            tous_ids.append(a["id"])
            if a["id"] > c["photo_max"]:
                nouveaux += 1
        seuil = seuil_robuste(tous_ids)
        if len(items) < PAR_PAGE:      # petite catégorie : on a vu toutes ses annonces
            tout_vu = True
            break
        if seuil is not None and seuil <= c["photo_min"]:
            break
        time.sleep(pause_entre_requetes() / 2)
    seuil = seuil_robuste(tous_ids)
    complet = tout_vu or (seuil is not None and seuil <= c["photo_min"])
    if seuil is None and not tout_vu:
        suivis = []
    else:
        suivis = [i for i in snap if complet or i >= seuil]
    disparus = [i for i in suivis if i not in presents]
    heures = max(0.05, (now - c["photo_le"]) / 3600)
    champs = {"plus_suivis": len(suivis), "plus_disparus": len(disparus), "plus_heures": heures, "plus_controles": 1}
    if disparus:
        q = ",".join("?" * len(disparus))
        s = db.q1(f"SELECT COALESCE(SUM(prix), 0) AS s FROM niche_articles WHERE id IN ({q})", disparus)
        champs["plus_somme_prix_vendus"] = s["s"]
        db.ex(f"UPDATE niche_articles SET disparu = 1, disparu_le = ? WHERE id IN ({q})", (now, *disparus))
    if suivis:
        q = ",".join("?" * len(suivis))
        db.ex(f"UPDATE niche_articles SET suivi = 1 WHERE id IN ({q})", suivis)
    if complet and nouveaux and heures >= 0.25:   # intervalle trop court = estimation trop instable
        champs["flux"] = round(nouveaux / heures * 24, 1)
    maj_jour(cat, **champs)
    db.ex("UPDATE niche_cats SET controle_du = 0, photo_ids = '[]' WHERE id = ?", (cat,))


# ---------------------------------------------------------------- catégories

def _feuilles(cats):
    par_id = {c["id"]: c for c in cats}
    enfants = defaultdict(list)
    for c in cats:
        enfants[c.get("parent_id")].append(c["id"])
    res = []
    for c in cats:
        if enfants.get(c["id"]):
            continue
        noms, vus, i = [], set(), c["id"]
        while i in par_id and i not in vus:
            vus.add(i)
            noms.append(par_id[i]["title"])
            i = par_id[i].get("parent_id")
        noms.reverse()
        res.append({"id": c["id"], "titre": c["title"], "chemin": " > ".join(noms), "famille": noms[0] if noms else ""})
    return res


def categories_vinted():
    """Arbre des catégories lu directement sur Vinted (si Scalency n'est pas branché)."""
    r = VINTED.get("/api/v2/catalogs")
    plat = []

    def parcourir(liste, parent):
        for c in liste or []:
            plat.append({"id": c["id"], "title": c.get("title") or c.get("code") or str(c["id"]), "parent_id": parent})
            parcourir(c.get("catalogs"), c["id"])
    parcourir(r.get("catalogs") or r.get("data"), None)
    return plat


def charger_categories(forcer=False):
    n = db.q1("SELECT COUNT(*) AS n FROM niche_cats WHERE actif = 1")["n"]
    if n and not forcer and db.cache_get("niches_categories_ok", 30 * 86400):
        return n
    cats = None
    if config.get("SCALENCY_API_KEY"):
        try:
            if forcer:
                db.ex("DELETE FROM cache WHERE cle = 'catalogues'")
            cats = scalency.categories()
        except scalency.ErreurScalency:
            cats = None
    if not cats:
        cats = categories_vinted()
    feuilles = _feuilles(cats)
    if not feuilles:
        raise ErreurVinted("Liste des catégories vide.")
    with db._verrou_ecriture:
        db.cx().execute("UPDATE niche_cats SET actif = 0")
        db.cx().executemany(
            "INSERT INTO niche_cats(id, titre, chemin, famille, actif) VALUES (:id, :titre, :chemin, :famille, 1) "
            "ON CONFLICT(id) DO UPDATE SET titre = excluded.titre, chemin = excluded.chemin, famille = excluded.famille, actif = 1",
            feuilles)
        db.cx().commit()
    db.cache_set("niches_categories_ok", True)
    return len(feuilles)


# ---------------------------------------------------------------- la boucle quotidienne

def pause_entre_requetes():
    if PAUSE_TEST:
        return float(PAUSE_TEST)
    return max(3.0, nombre("niches_pause", 7)) * random.uniform(0.7, 1.4)


def prochaine_tache():
    c = db.q1("SELECT * FROM niche_cats WHERE actif = 1 AND controle_du > 0 AND controle_du <= ? ORDER BY controle_du LIMIT 1",
              (time.time(),))
    if c:
        return "controle", c
    c = db.q1("SELECT * FROM niche_cats WHERE actif = 1 AND controle_du = 0 AND visite_le < ? "
              "ORDER BY visite_le, (id * 7919) % 1009 LIMIT 1", (debut_du_jour(),))
    if c:
        return "photo", c
    return None, None


def nettoyer():
    now = time.time()
    db.ex("DELETE FROM niche_articles WHERE disparu = 0 AND vu_le < ?", (now - 8 * 86400,))
    db.ex("DELETE FROM niche_articles WHERE disparu = 1 AND disparu_le < ?", (now - 45 * 86400,))
    db.ex("DELETE FROM niche_jour WHERE jour < date('now', '-120 days')")


def une_etape() -> float:
    """Fait une seule chose (une catégorie) et renvoie le temps d'attente avant la suivante."""
    now = time.time()
    jour = aujourdhui()
    if ETAT["jour"] != jour:
        ETAT["jour"], ETAT["requetes"] = jour, 0
        try:
            nettoyer()
        except Exception:  # noqa
            pass
    if reglage("niches_actif") != "1":
        ETAT.update(statut="arret", message="Collecte en pause (tu peux la relancer depuis la page Niches).")
        return 20
    if now < ETAT["pause_jusqua"]:
        return min(60, ETAT["pause_jusqua"] - now)
    if ETAT["requetes"] >= nombre("niches_max_jour", 3000):
        ETAT.update(statut="fini", message="Plafond de requêtes du jour atteint : la collecte reprend demain.")
        return 600
    c = None
    try:
        charger_categories()
        quoi, c = prochaine_tache()
        if not quoi:
            prochain = db.q1("SELECT MIN(controle_du) AS t FROM niche_cats WHERE controle_du > 0")["t"]
            if prochain:
                ETAT.update(statut="en_cours", message="En attente des derniers contrôles du jour.")
                return max(5, min(600, prochain - time.time()))
            ETAT.update(statut="fini", message="Toutes les catégories ont été vues aujourd'hui : reprise demain.")
            return 600
        ETAT.update(statut="en_cours", message="Collecte en cours.", derniere=c["chemin"])
        if quoi == "controle":
            controle(c)
        else:
            photo(c["id"])
        ETAT["blocages"], ETAT["erreur"] = 0, ""
        return pause_entre_requetes()
    except ErreurVinted as e:
        if e.http in (403, 429) or e.http >= 500:
            ETAT["blocages"] += 1
            minutes = min(360, 20 * 2 ** (ETAT["blocages"] - 1))
            ETAT["pause_jusqua"] = time.time() + minutes * 60
            VINTED.pret = False
            reprise = time.strftime("%H:%M", time.localtime(ETAT["pause_jusqua"]))
            ETAT.update(statut="pause", erreur=str(e),
                        message=f"Vinted demande de ralentir : pause automatique, reprise vers {reprise}.")
            return 60
        if e.http == 404 and c:
            db.ex("UPDATE niche_cats SET visite_le = ?, controle_du = 0 WHERE id = ?", (time.time(), c["id"]))
            return pause_entre_requetes()
        ETAT.update(statut="erreur", erreur=str(e), message="Vinted ne répond pas : nouvel essai dans 10 minutes.")
        return 600
    except scalency.ErreurScalency as e:
        ETAT.update(statut="erreur", erreur=str(e), message="Impossible de lire la liste des catégories : nouvel essai dans 30 minutes.")
        return 1800


def boucle(stop: threading.Event):
    from .atelier import log_erreur
    if stop.wait(DEMARRAGE):
        return
    while not stop.is_set():
        try:
            attente = une_etape()
        except Exception as e:  # noqa
            log_erreur("niches", e)
            ETAT.update(statut="erreur", erreur=str(e), message="Erreur inattendue : nouvel essai dans 5 minutes.")
            attente = 300
        stop.wait(attente)


# ---------------------------------------------------------------- calculs (classement, tendances, détails)

MOTS_VIDES = set("""
de du des la le les un une et en a au aux pour avec sans sur par neuf neuve neufs neuves taille tres tr bon etat porte
portee jamais tbe tb ok lot article articles femme femmes homme hommes fille filles garcon garcons enfant enfants bebe
mixte the and with for of size new taille unique tu xs s m l xl xxl ans mois cm comme vendu vend vends prix ete
""".split())
COULEURS_MOTS = {
    "noir": "Noir", "noire": "Noir", "noirs": "Noir", "noires": "Noir", "blanc": "Blanc", "blanche": "Blanc",
    "blancs": "Blanc", "blanches": "Blanc", "gris": "Gris", "grise": "Gris", "beige": "Beige", "creme": "Crème",
    "ecru": "Crème", "marron": "Marron", "camel": "Camel", "chocolat": "Marron", "rose": "Rose", "roses": "Rose",
    "rouge": "Rouge", "rouges": "Rouge", "bordeaux": "Bordeaux", "bleu": "Bleu", "bleue": "Bleu", "bleus": "Bleu",
    "marine": "Marine", "turquoise": "Turquoise", "vert": "Vert", "verte": "Vert", "verts": "Vert", "kaki": "Kaki",
    "jaune": "Jaune", "moutarde": "Moutarde", "orange": "Orange", "violet": "Violet", "violette": "Violet",
    "lila": "Lila", "lilas": "Lila", "dore": "Doré", "doree": "Doré", "argent": "Argenté", "argente": "Argenté",
    "multicolore": "Multicolore", "fleuri": "Fleuri", "fleurie": "Fleuri", "leopard": "Léopard", "carreaux": "Carreaux",
    "raye": "Rayé", "rayee": "Rayé",
}
TRANCHES = [(0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 50), (50, 100), (100, 1e9)]


def mots(titre):
    return [m for m in re.findall(r"[a-z0-9]+", sans_accents(titre)) if len(m) >= 3 and m not in MOTS_VIDES and not m.isdigit()]


def _rang(valeurs):
    """Rang en pourcentage (0 = le plus faible, 1 = le plus fort)."""
    tri = sorted(valeurs)
    n = len(tri)
    if n <= 1:
        return {v: 1.0 for v in valeurs}
    return {v: (bisect.bisect_left(tri, v) + 0.5 * (bisect.bisect_right(tri, v) - bisect.bisect_left(tri, v) - 1)) / (n - 1)
            for v in set(valeurs)}


def prix_achat_reels():
    """Prix Shein moyen par catégorie Vinted, d'après les articles déjà passés dans Vinted Auto."""
    res = defaultdict(list)
    for r in db.q("SELECT DISTINCT a.catalog_id AS cat, p.id AS pid, p.donnees FROM annonces a JOIN produits p ON p.id = a.produit_id "
                  "WHERE a.catalog_id IS NOT NULL"):
        try:
            prix = float(json.loads(r["donnees"] or "{}").get("prix") or 0)
        except (ValueError, TypeError):
            prix = 0
        if prix > 0:
            res[r["cat"]].append(prix)
    return {k: round(sum(v) / len(v), 2) for k, v in res.items()}


def tes_ventes():
    """Tes ventes Scalency des 60 derniers jours, rangées par catégorie Vinted (gardé 6 h)."""
    c = db.cache_get("niches_tes_ventes", 6 * 3600)
    if c is not None:
        return {int(k): v for k, v in c.items()}
    res = Counter()
    if not config.get("SCALENCY_API_KEY"):
        return {}
    try:
        commandes = scalency.tout_lire("/orders", {"state": "all"}, max_pages=10)
    except scalency.ErreurScalency:
        return {}
    limite = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 60 * 86400))
    par_vinted = {str(r["vinted_id"]): r["catalog_id"] for r in
                  db.q("SELECT vinted_id, catalog_id FROM annonces WHERE vinted_id != '' AND catalog_id IS NOT NULL")}
    par_sku = {}
    for r in db.q("SELECT p.sku, p.goods_id, a.catalog_id FROM annonces a JOIN produits p ON p.id = a.produit_id WHERE a.catalog_id IS NOT NULL"):
        for k in (r["sku"], r["goods_id"]):
            if k:
                par_sku["SHEIN-" + k] = r["catalog_id"]
                par_sku["TEMU-" + k] = r["catalog_id"]
    for o in commandes:
        if str(o.get("order_date") or "")[:10] < limite:
            continue
        for it in (o.get("items") or [o]):
            cat = par_vinted.get(str(it.get("vinted_id") or "")) or par_sku.get(str(it.get("sku") or ""))
            if cat:
                res[cat] += 1
    db.cache_set("niches_tes_ventes", dict(res))
    return dict(res)


def chiffres_par_cat(jour_min, jour_max=None):
    jour_max = jour_max or "9999"
    return {r["cat"]: r for r in db.q(
        "SELECT cat, SUM(suivis) AS suivis, SUM(disparus) AS disparus, SUM(heures) AS heures, SUM(controles) AS controles, "
        "AVG(flux) AS flux, SUM(somme_prix_vendus) AS somme_prix, AVG(prix_median) AS prix_median, AVG(vendeurs) AS vendeurs "
        "FROM niche_jour WHERE jour >= ? AND jour <= ? GROUP BY cat", (jour_min, jour_max))}


def _jour(decalage):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - decalage * 86400))


def ventes_jour(r):
    if not r or not r["suivis"] or not r["flux"]:
        return None
    return r["flux"] * r["disparus"] / r["suivis"]


def classement(jours=7):
    cats = {c["id"]: c for c in db.q("SELECT id, titre, chemin, famille FROM niche_cats")}
    fenetre = chiffres_par_cat(_jour(jours - 1))
    recent = chiffres_par_cat(_jour(2))
    avant = chiffres_par_cat(_jour(9), _jour(3))
    offres = {r["cat"]: r["offre"] for r in db.q(
        "SELECT n.cat, n.offre FROM niche_jour n JOIN (SELECT cat, MAX(jour) AS j FROM niche_jour WHERE offre IS NOT NULL GROUP BY cat) m "
        "ON m.cat = n.cat AND m.j = n.jour")}
    achats = prix_achat_reels()
    ventes = tes_ventes()
    ratio = min(0.9, max(0.05, nombre("niches_ratio_achat", 0.30)))
    lignes = []
    for cat, r in fenetre.items():
        c = cats.get(cat)
        if not c:
            continue
        v = ventes_jour(r)
        offre = offres.get(cat)
        prix_vendu = round(r["somme_prix"] / r["disparus"], 2) if r["disparus"] else None
        prix_ref = prix_vendu or r["prix_median"]
        achat_reel = achats.get(cat)
        achat = achat_reel if achat_reel else (round(prix_ref * ratio, 2) if prix_ref else None)
        marge = round(prix_ref - achat, 2) if prix_ref and achat is not None else None
        v_rec, v_av = ventes_jour(recent.get(cat)), ventes_jour(avant.get(cat))
        tendance = round((v_rec - v_av) / v_av * 100) if v_rec is not None and v_av and v_av > 0 else None
        lignes.append({
            "id": cat, "titre": c["titre"], "chemin": c["chemin"], "famille": c["famille"],
            "fiable": (r["suivis"] or 0) >= MIN_SUIVIS,
            "suivis": r["suivis"] or 0, "disparus": r["disparus"] or 0,
            "taux": round(r["disparus"] / r["suivis"] * 100, 1) if r["suivis"] else None,
            "delai_h": round(r["heures"] / r["controles"], 1) if r["controles"] else None,
            "flux": round(r["flux"]) if r["flux"] else None,
            "ventes_jour": round(v, 1) if v is not None else None,
            "offre": offre, "pour_1000": round(v / offre * 1000, 2) if v is not None and offre else None,
            "prix_vendu": prix_vendu, "prix_median": round(r["prix_median"], 2) if r["prix_median"] else None,
            "achat": achat, "achat_reel": bool(achat_reel), "marge": marge,
            "vendeurs": round(r["vendeurs"]) if r["vendeurs"] else None,
            "tendance": tendance, "tes_ventes": ventes.get(cat, 0),
        })
    fiables = [l for l in lignes if l["fiable"] and l["ventes_jour"] is not None]
    if fiables:
        rv = _rang([l["ventes_jour"] for l in fiables])
        rr = _rang([l["pour_1000"] or 0 for l in fiables])
        rm = _rang([l["marge"] or 0 for l in fiables])
        for l in fiables:
            s = 0.35 * rv[l["ventes_jour"]] + 0.35 * rr[l["pour_1000"] or 0] + 0.30 * rm[l["marge"] or 0]
            if l["tes_ventes"]:
                s += 0.05
            l["score"] = min(100, round(s * 100))
    lignes.sort(key=lambda l: (l.get("score") is None, -(l.get("score") or 0), -(l["ventes_jour"] or 0)))
    return lignes


def expressions_qui_vendent(jours=7, limite=30):
    """Mots et expressions qui reviennent le plus dans les annonces parties vite (toutes catégories)."""
    depuis = time.time() - jours * 86400
    cats = {c["id"]: c["titre"] for c in db.q("SELECT id, titre FROM niche_cats")}
    compte, prix, par_cat = Counter(), defaultdict(list), defaultdict(Counter)
    for a in db.q("SELECT titre, prix, cat FROM niche_articles WHERE disparu = 1 AND disparu_le >= ?", (depuis,)):
        m = mots(a["titre"])
        cles = set(" ".join(m[i:i + 2]) for i in range(len(m) - 1)) | set(m)
        for k in cles:
            compte[k] += 1
            if a["prix"]:
                prix[k].append(a["prix"])
            par_cat[k][a["cat"]] += 1
    res = []
    for k, n in compte.most_common(400):
        if n < 3:
            break
        # une expression de 2 mots est plus parlante qu'un mot seul déjà couvert par elle
        res.append({"expression": k, "ventes": n, "prix_moyen": round(sum(prix[k]) / len(prix[k]), 2) if prix[k] else None,
                    "categorie": cats.get(par_cat[k].most_common(1)[0][0], ""), "cat_id": par_cat[k].most_common(1)[0][0],
                    "deux_mots": " " in k})
    deux = [r for r in res if r["deux_mots"]][:limite]
    un = [r for r in res if not r["deux_mots"]][:limite]
    return {"expressions": deux, "mots": un}


def _repartition(arts, cle, mini=2, limite=12):
    tous, vendus = Counter(), Counter()
    for a in arts:
        k = cle(a)
        if not k:
            continue
        for x in (k if isinstance(k, (set, list)) else [k]):
            tous[x] += 1
            if a["disparu"]:
                vendus[x] += 1
    res = [{"nom": k, "vendus": vendus[k], "vus": n, "taux": round(vendus[k] / n * 100)} for k, n in tous.items() if vendus[k] >= mini]
    res.sort(key=lambda x: (-x["vendus"], -x["taux"]))
    return res[:limite]


def detail(cat, jours=14):
    c = db.q1("SELECT id, titre, chemin, famille FROM niche_cats WHERE id = ?", (cat,))
    if not c:
        raise ValueError("Catégorie inconnue.")
    ligne = next((l for l in classement() if l["id"] == cat), None)
    depuis = time.time() - jours * 86400
    arts = db.q("SELECT * FROM niche_articles WHERE cat = ? AND suivi = 1 AND vu_le >= ?", (cat, depuis))
    vite = db.q("SELECT id, titre, prix, marque, taille, etat, favoris, photo, url, cree, disparu_le FROM niche_articles "
                "WHERE cat = ? AND disparu = 1 AND disparu_le >= ? ORDER BY (CASE WHEN cree IS NULL THEN 1e12 ELSE disparu_le - cree END), favoris DESC LIMIT 24",
                (cat, depuis))
    for v in vite:
        v["en_ligne_h"] = round((v["disparu_le"] - v["cree"]) / 3600, 1) if v["cree"] else None
    # mots qui font vendre : fréquents chez les vendus ET plus vendus que la moyenne
    taux_moyen = (sum(a["disparu"] for a in arts) / len(arts)) if arts else 0
    mots_r = _repartition(arts, lambda a: set(mots(a["titre"])), mini=2, limite=60)
    for m in mots_r:
        m["effet"] = round(m["taux"] / (taux_moyen * 100), 2) if taux_moyen else None
    mots_r = [m for m in mots_r if m["effet"] is None or m["effet"] >= 1][:15]

    def tranche(a):
        for lo, hi in TRANCHES:
            if a["prix"] and lo <= a["prix"] < hi:
                return f"{lo}–{hi} €" if hi < 1e8 else f"{lo} € et +"
        return None
    prix_r = _repartition(arts, tranche, mini=1, limite=10)
    ordre = {(f"{lo}–{hi} €" if hi < 1e8 else f"{lo} € et +"): i for i, (lo, hi) in enumerate(TRANCHES)}
    prix_r.sort(key=lambda x: ordre.get(x["nom"], 99))
    histo = db.q("SELECT jour, offre, flux, suivis, disparus, prix_median FROM niche_jour WHERE cat = ? ORDER BY jour DESC LIMIT 30", (cat,))
    for h in histo:
        v = ventes_jour(h)
        h["ventes_jour"] = round(v, 1) if v is not None else None
    return {
        "categorie": c, "ligne": ligne, "suivis": len(arts), "taux_moyen": round(taux_moyen * 100, 1),
        "vite": vite, "mots": mots_r, "prix": prix_r,
        "tailles": _repartition(arts, lambda a: a["taille"]),
        "couleurs": _repartition(arts, lambda a: {COULEURS_MOTS[m] for m in re.findall(r"[a-z]+", sans_accents(a["titre"])) if m in COULEURS_MOTS}),
        "marques": _repartition(arts, lambda a: a["marque"] if a["marque"] and sans_accents(a["marque"]) not in ("sans marque", "autre") else None),
        "etats": _repartition(arts, lambda a: a["etat"]),
        "historique": list(reversed(histo)),
    }


def etat_collecte():
    total = db.q1("SELECT COUNT(*) AS n FROM niche_cats WHERE actif = 1")["n"]
    vues = db.q1("SELECT COUNT(*) AS n FROM niche_cats WHERE actif = 1 AND visite_le >= ?", (debut_du_jour(),))["n"]
    jours = db.q1("SELECT COUNT(DISTINCT jour) AS n FROM niche_jour")["n"]
    return {"statut": ETAT["statut"], "message": ETAT["message"], "erreur": ETAT["erreur"], "derniere": ETAT["derniere"],
            "requetes": ETAT["requetes"], "max_jour": int(nombre("niches_max_jour", 3000)),
            "categories": total, "vues_aujourdhui": vues, "jours_de_donnees": jours,
            "actif": reglage("niches_actif") == "1", "pause_s": nombre("niches_pause", 7),
            "ratio_achat": nombre("niches_ratio_achat", 0.30)}


# ---------------------------------------------------------------- routes du site

def r_niches(h):
    lignes = classement()
    fiables = [l for l in lignes if l.get("score") is not None]
    avec_tendance = [l for l in fiables if l["tendance"] is not None and (l["ventes_jour"] or 0) >= 1]
    h.json({
        "etat": etat_collecte(),
        "familles": sorted({l["famille"] for l in lignes if l["famille"]}),
        "lignes": lignes,
        "en_masse": sorted(fiables, key=lambda l: -(l["ventes_jour"] or 0))[:10],
        "pepites": sorted([l for l in fiables if (l["ventes_jour"] or 0) >= 2], key=lambda l: -(l["pour_1000"] or 0))[:10],
        "hausse": sorted([l for l in avec_tendance if l["tendance"] > 0], key=lambda l: -l["tendance"])[:8],
        "baisse": sorted([l for l in avec_tendance if l["tendance"] < 0], key=lambda l: l["tendance"])[:8],
        **expressions_qui_vendent(),
    })


def r_niche(h, id_):
    h.json(detail(int(id_)))


def r_collecte(h):
    d = h.corps_json()
    if "actif" in d:
        db.set_reglage("niches_actif", "1" if d["actif"] else "0")
        if d["actif"]:
            ETAT.update(pause_jusqua=0, blocages=0, statut="en_cours", message="Collecte relancée.")
        else:
            ETAT.update(statut="arret", message="Collecte en pause.")
    for cle, mini, maxi in (("niches_pause", 3, 120), ("niches_max_jour", 50, 20000), ("niches_ratio_achat", 0.05, 0.9)):
        if cle in d and str(d[cle]).strip():
            v = float(str(d[cle]).replace(",", "."))
            db.set_reglage(cle, str(min(maxi, max(mini, v))))
    h.json({"ok": True, "etat": etat_collecte()})


def r_categories(h):
    n = charger_categories(forcer=True)
    h.json({"ok": True, "categories": n})


ADMIN = ("admin", "equipe")   # equipe = employée avec accès complet
ROUTES = [
    ("GET", r"/api/niches", r_niches, ADMIN),
    ("GET", r"/api/niches/(\d+)", r_niche, ADMIN),
    ("POST", r"/api/niches/collecte", r_collecte, ADMIN),
    ("POST", r"/api/niches/categories", r_categories, ADMIN),
]
