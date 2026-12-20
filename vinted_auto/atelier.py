"""Le circuit complet : lien Shein ou Temu -> fiche -> annonce + prompts -> photos -> publication Scalency."""
import json
import random
import re
import threading
import time
import traceback
import urllib.parse

from . import db, ia, photos, scalency
from .config import IMAGES
from .vinted import (choisir_taille, couleurs_ids, lire_prix, matieres_ids, prix_vente, taille_lettre, taille_par_defaut)

# Étapes d'une annonce (affichées dans le site)
ETAPES = {
    "lecture": "Lecture de la fiche…",
    "variante": "Variante à choisir",
    "generation": "Rédaction…",
    "a_photographier": "À photographier",
    "prete": "Prête à publier",
    "envoi": "Envoi…",
    "en_file": "En file Scalency",
    "publiee": "Publiée",
    "echec": "Échec",
    "annulee": "Annulée",
    "bloquee": "Compte indisponible",
}

# Les 3 types d'annonce (choisis tout seuls d'après le produit, modifiables à la main)
TYPES = {"vetement": "Vêtement", "objet": "Objet", "bijou": "Bijou"}


def type_auto(famille: str) -> str:
    if famille == "bijou_accessoire":
        return "bijou"
    if famille in ("vetement", "chaussures", "sac", None, ""):
        return "vetement"
    return "objet"


def type_du_produit(p: dict) -> str:
    if p.get("type_produit") in TYPES:
        return p["type_produit"]
    return type_auto(json.loads(p.get("analyse") or "{}").get("famille"))

_verrou_gen = threading.Semaphore(3)
_verrou_pub = threading.Lock()


def log_erreur(contexte, e):
    try:
        with open(IMAGES.parent / "erreurs.log", "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {contexte}\n{traceback.format_exc()}\n")
    except OSError:
        pass


# ---------------------------------------------------------------- 1. Import des liens

RE_LIEN = re.compile(r"https?://[^\s<>\"']+", re.I)


def analyser_lignes(texte: str):
    """« lien [taille] » par ligne -> [(lien, taille)]."""
    res = []
    for ligne in (texte or "").splitlines():
        m = RE_LIEN.search(ligne)
        if not m:
            continue
        lien = m.group(0).rstrip(").,;")
        reste = (ligne[:m.start()] + " " + ligne[m.end():]).strip(" \t|;,-")
        res.append((lien, reste[:20]))
    return res


def boutique(lien: str) -> str:
    """'shein', 'temu' ou '' d'après l'adresse du lien."""
    hote = (re.match(r"(?i)https?://([^/?#:]+)", lien or "") or [None, ""])[1].lower()
    if re.search(r"(^|\.)shein\.[a-z.]+$", hote):
        return "shein"
    if hote in ("temu.com", "temu.to") or hote.endswith(".temu.com"):   # temu.to = lien court partagé depuis l'appli
        return "temu"
    return ""


def goods_id_de(lien: str) -> str:
    if boutique(lien) == "temu":
        m = re.search(r"-g-(\d{6,})\.html", lien) or re.search(r"goods_id=(\d{6,})", lien)
    else:
        m = re.search(r"-p-(\d{4,})", lien) or re.search(r"goods_id=(\d{4,})", lien)
    return m.group(1) if m else ""


def lien_shein_reel(lien: str) -> str:
    """Remet un lien Shein sous sa forme lisible :
    - page « vérification » (…/risk/challenge?…&redirection=<vrai lien>) -> le vrai lien de la fiche ;
    - site mobile (m.shein.com/fr/…) -> site ordinateur (fr.shein.com/…), le seul où la fiche se lit."""
    m = re.search(r"[?&]redirection=([^&#]+)", lien or "")
    if m and "/risk/" in lien:
        lien = urllib.parse.unquote(m.group(1))
    m = re.match(r"(?i)https?://m\.shein\.com/([a-z]{2,4})(/.*)$", lien or "")
    if m and re.search(r"-p-\d{4,}", m.group(2)):
        lien = "https://" + m.group(1).lower() + ".shein.com" + m.group(2)
    return lien


def lien_propre(lien: str) -> str:
    if boutique(lien) == "shein":
        lien = lien_shein_reel(lien)
    if boutique(lien) == "temu":
        # Les liens Temu partagés traînent des dizaines de paramètres de suivi : seul le chemin compte,
        # sauf pour les liens courts sans « -g-…html » où l'identifiant est dans goods_id=…
        gid = goods_id_de(lien)
        propre = lien.split("#")[0].split("?")[0]
        params = []
        if gid and gid not in propre:
            params.append("goods_id=" + gid)
        sku = re.search(r"[?&]sku_id=(\d+)", lien)     # la déclinaison choisie (taille / couleur) : on la garde
        if sku:
            params.append("sku_id=" + sku.group(1))
        return propre + ("?" + "&".join(params) if params else "")
    return lien.split("#")[0].split("?")[0] if "shein." in lien else lien


def charge_comptes() -> dict:
    """Nombre d'annonces faites ces 7 derniers jours (ou encore en cours) par compte : pour répartir sur les moins chargés."""
    depuis = time.time() - 7 * 86400
    return {r["compte_id"]: r["n"] for r in db.q(
        "SELECT compte_id, COUNT(*) AS n FROM annonces WHERE cree >= ? OR statut NOT IN ('publiee', 'annulee') "
        "GROUP BY compte_id", (depuis,))}


def comptes_deja_pris(lien: str) -> set:
    """Comptes qui ont déjà ce produit (même article Shein ou Temu) : on ne le remet pas dessus."""
    gid = goods_id_de(lien)
    if gid:
        lignes = db.q("SELECT DISTINCT a.compte_id FROM annonces a JOIN produits p ON p.id = a.produit_id "
                      "WHERE p.goods_id = ? AND p.brouillon = 0", (gid,))
    else:
        lignes = db.q("SELECT DISTINCT a.compte_id FROM annonces a JOIN produits p ON p.id = a.produit_id WHERE p.lien = ?",
                      (lien,))
    return {r["compte_id"] for r in lignes}


def choisir_comptes(nb: int, lien: str, charge: dict) -> list:
    """Les nb comptes les moins chargés qui peuvent publier et n'ont pas encore ce produit. charge est mis à jour,
    pour que les liens suivants du même ajout aillent sur d'autres comptes (répartition équilibrée)."""
    pris = comptes_deja_pris(lien)
    libres = [c for c in db.q("SELECT * FROM comptes ORDER BY login") if compte_publiable(c) and c["id"] not in pris]
    libres.sort(key=lambda c: (charge.get(c["id"], 0), random.random()))
    choisis = [c["id"] for c in libres[:nb]]
    for c in choisis:
        charge[c] = charge.get(c, 0) + 1
    return choisis


def importer(texte, comptes: list, tailles=None, type_produit: str = "", nb_comptes: int = 0, variante_auto: bool = False,
             ignores: list = None):
    """texte = « lien [taille] » par ligne ; tailles = liste optionnelle (une par lien, choisie dans le site).
    nb_comptes > 0 : le logiciel choisit lui-même nb comptes par lien, les moins chargés (au lieu de comptes cochés).
    variante_auto : produit à plusieurs variantes sans variante précisée -> choisie toute seule (ajout en masse).
    ignores : liste remplie avec les liens sautés car déjà sur tous les comptes qui peuvent publier."""
    lignes = analyser_lignes(texte)
    if not lignes:
        raise ValueError("Aucun lien trouvé. Colle un lien Shein ou Temu par ligne.")
    nb_comptes = max(0, int(nb_comptes or 0))
    if nb_comptes:
        disponibles = [c for c in db.q("SELECT * FROM comptes") if compte_publiable(c)]
        if not disponibles:
            raise ValueError("Aucun compte ne peut publier en ce moment (tous bloqués, en pause ou éteints dans Scalency).")
    else:
        if not comptes:
            raise ValueError("Coche au moins un compte Vinted.")
        comptes = comptes_publiables(comptes)
    if not all(boutique(l) for l, _ in lignes):
        raise ValueError("Seuls les liens Shein et Temu sont acceptés (un par ligne).")
    for l, _ in lignes:
        if re.search(r"/risk/|bgn_verification", lien_propre(l)):
            raise ValueError("Ce lien est celui de la page « vérification » de Shein, pas celui d'un article : "
                             "ouvre l'article sur Shein et copie son lien (il contient « -p- » suivi de chiffres).")
    tailles = list(tailles or [])
    ids = []
    sautes = []
    now = time.time()
    charge = charge_comptes() if nb_comptes else {}
    for i, (lien, taille) in enumerate(lignes):
        if i < len(tailles) and str(tailles[i] or "").strip():
            taille = str(tailles[i]).strip()[:20]
        ses_comptes = choisir_comptes(nb_comptes, lien_propre(lien), charge) if nb_comptes else comptes
        if not ses_comptes:
            sautes.append(lien)       # déjà sur tous les comptes qui peuvent publier
            continue
        manuel = type_produit in TYPES
        pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, type_produit, type_manuel, ajoute_par, "
                    "variante_auto, cree, maj) VALUES (?, ?, ?, 'lecture', ?, ?, ?, ?, ?, ?)",
                    (lien_propre(lien), goods_id_de(lien_propre(lien)), taille, type_produit if manuel else "", 1 if manuel else 0,
                     db.qui_actuel()[0], 1 if variante_auto else 0, now, now))
        for n, c in enumerate(ses_comptes):
            db.ex("INSERT INTO annonces(produit_id, compte_id, statut, variation, cree, maj) VALUES (?, ?, 'lecture', ?, ?, ?)",
                  (pid, c, n, now, now))
        ids.append({"id": pid, "lien": lien, "comptes": len(ses_comptes)})
    if not ids:
        raise ValueError("Ces produits sont déjà sur tous les comptes qui peuvent publier : rien de nouveau à créer.")
    if ignores is not None:
        ignores.extend(sautes)
    return ids


# Comptes bannis (bloqués dans Scalency) ou plus reliés : Ethan ne veut plus les voir nulle part (sauf leurs ventes
# passées dans Best-sellers). Leurs annonces restent dans la base mais sont cachées partout.
MORTS = ("bloque", "non_relie")
SQL_COMPTES_MORTS = "SELECT id FROM comptes WHERE relie = 0 OR COALESCE(statut, '') IN ('bloque', 'non_relie')"
SQL_ANNONCE_VISIBLE = f"compte_id NOT IN ({SQL_COMPTES_MORTS})"


def compte_mort(c: dict) -> bool:
    return not c or not c.get("relie") or (c.get("statut") or "") in MORTS


def compte_publiable(c: dict) -> bool:
    """Un compte sur lequel on peut vraiment publier : relié, utilisé, et pas bloqué / en pause / éteint dans Scalency."""
    return bool(c) and bool(c.get("relie")) and bool(c.get("actif")) and (c.get("statut") or "ok") == "ok"


def comptes_publiables(ids: list) -> list:
    res, refus = [], []
    for i in ids:
        c = db.q1("SELECT * FROM comptes WHERE id = ?", (i,))
        (res if compte_publiable(c) else refus).append(c["login"] if c else str(i))
    if refus and not res:
        raise ValueError("Ces comptes ne peuvent pas publier en ce moment (bloqués, en pause ou éteints dans Scalency) : "
                         + ", ".join(refus) + ".")
    return [i for i in ids if compte_publiable(db.q1("SELECT * FROM comptes WHERE id = ?", (i,)))]


_DISTRIBUES = {}   # produit -> heure où une extension l'a pris (2 PC peuvent avoir l'extension ouverte)
_verrou_distrib = threading.Lock()


LECTEUR = {"vu": 0.0}     # dernier passage d'une extension Chrome (lecteur Shein / Temu) sur le site


def produits_a_lire():
    """Fiches à lire par l'extension. Chaque fiche n'est donnée qu'à une extension à la fois (3 minutes pour la lire)."""
    maintenant = time.time()
    LECTEUR["vu"] = maintenant
    res = []
    with _verrou_distrib:
        for p in db.q("SELECT id, lien FROM produits WHERE statut = 'lecture' ORDER BY id"):
            # 5 fiches à la fois par extension : avec 100 liens collés d'un coup, chaque fiche est lue dans ses
            # 3 minutes, et un 2e Chrome allumé (autre PC) ne relit pas les mêmes en double
            if len(res) >= 5:
                break
            if maintenant - _DISTRIBUES.get(p["id"], 0) > 180:
                _DISTRIBUES[p["id"]] = maintenant
                res.append(p)
    return res


SQL_BLOQUE_VERIF = "statut = 'erreur' AND (erreur LIKE '%vérification%' OR erreur LIKE '%connecte%')"


def etat_preparation() -> dict:
    """Où en est le travail fait en arrière-plan, du lien collé jusqu'à la vérification (voyant « Lecteur Shein »)."""
    vu = LECTEUR["vu"]
    age = int(time.time() - vu) if vu else None
    a_lire = db.q1("SELECT COUNT(*) AS n FROM produits WHERE statut = 'lecture' AND brouillon = 0")["n"]
    bloques = db.q1(f"SELECT COUNT(*) AS n FROM produits WHERE {SQL_BLOQUE_VERIF}")["n"]
    erreurs_lecture = db.q1(f"SELECT COUNT(*) AS n FROM produits WHERE statut = 'erreur' AND NOT ({SQL_BLOQUE_VERIF})")["n"]
    visibles = f"AND {SQL_ANNONCE_VISIBLE}"
    compte = lambda where: db.q1(f"SELECT COUNT(*) AS n FROM annonces WHERE {where} {visibles}")["n"]
    return {
        # Une extension passe toutes les 30 s environ : au-delà de 2 minutes sans nouvelles, aucun Chrome ne lit
        "lecteur_actif": age is not None and age < 120, "lecteur_vu_il_y_a": age,
        "a_lire": a_lire, "bloques_shein": bloques, "erreurs_lecture": erreurs_lecture,
        "redaction": compte("statut = 'generation'"),
        "variante": compte("statut = 'variante'"),
        "photos": compte("statut = 'a_photographier' AND photos_attente = 1"),
        "photos_a_faire": compte("statut = 'a_photographier' AND photos_attente = 0"),
        "photos_auto": photos_auto_actives(),
    }


# ---------------------------------------------------------------- 2. Fiche reçue de l'extension

def nettoyer_fiche(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("Fiche illisible.")
    s = lambda v, n=500: str(v or "")[:n]
    images = [s(u, 400) for u in (d.get("images") or []) if str(u).startswith("https://")][:12]
    tailles = []
    for t in (d.get("tailles") or [])[:30]:
        if isinstance(t, dict):
            tailles.append({"taille": s(t.get("taille"), 30),
                            "mesures": {s(k, 40): s(v, 40) for k, v in (t.get("mesures") or {}).items()}})
    fiche = {
        "lien": s(d.get("lien"), 600), "goods_id": s(d.get("goods_id"), 30), "sku": s(d.get("sku"), 60),
        "titre": s(d.get("titre"), 300), "couleur": s(d.get("couleur"), 80), "categorie": s(d.get("categorie"), 200),
        "prix": lire_prix(d.get("prix")), "prix_texte": s(d.get("prix"), 40),
        "images": images, "attributs": [s(a, 200) for a in (d.get("attributs") or [])][:60],
        "tailles": tailles, "taille_choisie": s(d.get("taille_choisie"), 30),
        "nb_photos_couleur": d.get("nb_photos_couleur") if isinstance(d.get("nb_photos_couleur"), int) else None,
        "description": s(d.get("description"), 3000),
    }
    variantes, vus = [], set()
    for v in (d.get("variantes") or [])[:60]:
        if isinstance(v, dict) and str(v.get("nom") or "").strip() and str(v.get("nom")).strip() not in vus:
            nom = s(v.get("nom"), 60).strip()
            vus.add(nom)
            stock = str(v.get("stock") if v.get("stock") is not None else "").strip()
            image = s(v.get("image"), 400)
            variantes.append({"nom": nom, "prix": lire_prix(v.get("prix")),
                              "stock": int(stock) if stock.isdigit() else None, "id": s(v.get("id"), 40),
                              "image": image if image.startswith("https://") else "",
                              "mesures": s(v.get("mesures"), 300).strip()})
    fiche["variantes"] = variantes
    choisie = s(d.get("variante_choisie"), 60).strip()
    fiche["variante_choisie"] = choisie if choisie in vus else ""
    # Autres couleurs (Shein : une page par couleur) : choisir une autre couleur relit sa page et ses photos
    couleurs = []
    for c in (d.get("couleurs_dispo") or [])[:30]:
        if isinstance(c, dict) and str(c.get("lien") or "").startswith("https://") and c.get("nom"):
            couleurs.append({"nom": s(c.get("nom"), 60), "lien": s(c.get("lien"), 600), "goods_id": s(c.get("goods_id"), 30),
                             "image": s(c.get("image"), 400) if str(c.get("image") or "").startswith("https://") else ""})
    fiche["couleurs_dispo"] = couleurs if len(couleurs) > 1 else []
    if not fiche["titre"] or not fiche["images"]:
        raise ValueError("La fiche produit est incomplète (pas de nom ou pas de photo). Ouvre bien une page produit Shein ou Temu.")
    return fiche


# ---------------------------------------------------------------- Variantes (taille / couleur / modèle et leur prix)

def _norm(t) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip().casefold()


def variante_de(fiche: dict, demande: str = ""):
    """La variante achetée : celle choisie (lien, site ou extension), sinon celle qui correspond à la taille demandée."""
    vs = fiche.get("variantes") or []
    if not vs:
        return None
    for nom in (fiche.get("variante_choisie"), demande, fiche.get("taille_choisie")):
        n = _norm(nom)
        if not n:
            continue
        exact = [v for v in vs if _norm(v["nom"]) == n]
        if exact:
            return exact[0]
        # « L » demandé et variantes « Argent L », « Or L » : on ne choisit que si elles ont toutes le même prix
        mots = [v for v in vs if n in _norm(v["nom"]).replace("/", " ").split()]
        if mots and len({v["prix"] for v in mots}) == 1:
            return mots[0]
    return vs[0] if len(vs) == 1 else None


def variante_vendue(fiche: dict, demande: str = ""):
    """La variante achetée, seulement quand le produit en a plusieurs (sinon rien à distinguer)."""
    if len(fiche.get("variantes") or []) < 2:
        return None
    return variante_de(fiche, demande)


def mesures_variante(fiche: dict, v: dict) -> str:
    """Dimensions de la variante : celles lues sur la boutique, sinon celles du guide des tailles du même nom."""
    if v.get("mesures"):
        return v["mesures"]
    for t in fiche.get("tailles") or []:
        if _norm(t.get("taille")) == _norm(v["nom"]) and t.get("mesures"):
            return ", ".join(f"{k} : {x}" for k, x in t["mesures"].items())
    return ""


def texte_variante(fiche: dict, v: dict) -> str:
    """« B (Longueur : 40 cm, …) à 14,82 € » : de quoi distinguer la variante vendue des autres."""
    t = f"« {v['nom']} »"
    m = mesures_variante(fiche, v)
    if m:
        t += f" ({m})"
    if v.get("prix"):
        t += f" à {v['prix']:.2f} €".replace(".", ",")
    return t


def version_vendue(fiche: dict, demande: str = ""):
    """Ce qui distingue l'article vendu des autres versions du même produit : la variante achetée (taille, modèle…)
    et/ou la couleur / le modèle de la page (Shein : une page par couleur, ex. cadre soleil OU cadre lune).
    -> {nom, image, texte, autres} ou None si le produit n'existe qu'en une version."""
    v = variante_vendue(fiche, demande)
    couleurs = [c["nom"] for c in fiche.get("couleurs_dispo") or []]
    coul = fiche.get("couleur") if len(couleurs) > 1 and fiche.get("couleur") else ""
    if not v and not coul:
        return None
    textes, autres = [], []
    if v:
        textes.append(texte_variante(fiche, v))
        autres += [texte_variante(fiche, x) for x in fiche["variantes"] if x is not v][:15]
    if coul:
        textes.append(f"couleur / modèle « {coul} »")
        autres += [f"couleur / modèle « {c} »" for c in couleurs if _norm(c) != _norm(coul)][:15]
    return {"nom": ((v or {}).get("nom") or "") + "|" + coul, "image": (v or {}).get("image") or "",
            "texte": ", ".join(textes), "autres": autres}


def taille_de_variante(fiche: dict, demande: str) -> str:
    """Chez Shein la variante est souvent la taille elle-même (« Argent L ») : on la met comme taille."""
    v = variante_de(fiche, demande)
    if v:
        tailles = {_norm(t.get("taille")): t.get("taille") for t in fiche.get("tailles") or []}
        if _norm(v["nom"]) in tailles:
            return tailles[_norm(v["nom"])]
    return demande


def prix_achat(fiche: dict, demande: str = "") -> float:
    v = variante_de(fiche, demande)
    return v["prix"] if v and v.get("prix") else float(fiche.get("prix") or 0)


def prix_achat_produit(p: dict) -> float:
    """Prix d'achat retenu : celui corrigé à la main, sinon celui de la variante choisie."""
    if (p.get("prix_achat_manuel") or 0) > 0:
        return float(p["prix_achat_manuel"])
    return prix_achat(json.loads(p.get("donnees") or "{}"), demande_du_produit(p))


def besoin_variante(fiche: dict, demande: str = "") -> bool:
    """Plusieurs variantes et aucune choisie : on attend ton choix avant de rédiger (photos, prix et texte en dépendent)."""
    return len(fiche.get("variantes") or []) > 1 and not variante_de(fiche, demande)


def variante_a_choisir(fiche: dict, demande: str = "") -> str:
    """Message si le produit a plusieurs variantes et qu'on ne sait pas laquelle tu as prise."""
    if not besoin_variante(fiche, demande):
        return ""
    vs = fiche.get("variantes") or []
    prix = sorted({v["prix"] for v in vs if v.get("prix")})
    f = lambda x: f"{x:.2f}".replace(".", ",")
    texte = f"Choisis la variante achetée parmi les {len(vs)} proposées"
    if len(prix) >= 2:
        texte += f" (de {f(prix[0])} à {f(prix[-1])} €)"
    return texte + " : les photos, le prix et le texte se font sur cette variante."


# Tailles « du milieu » préférées quand le logiciel choisit la variante tout seul (la plus vendue sur Vinted)
TAILLES_PREFEREES = ("m", "38", "s", "l", "36", "40", "taille unique", "one size", "onesize")


def choix_variante_auto(fiche: dict) -> str:
    """Variante choisie toute seule (ajout en masse) : une taille du milieu (M) si les variantes sont des tailles,
    sinon la première en stock (celle que Shein ou Temu propose d'abord)."""
    vs = fiche.get("variantes") or []
    en_stock = [v for v in vs if v.get("stock") != 0] or vs
    if not en_stock:
        return ""
    for t in TAILLES_PREFEREES:
        exact = [v for v in en_stock if _norm(v["nom"]) == t]
        if exact:
            return exact[0]["nom"]
        # « Noir M », « Argent / M » : seulement si ces variantes ont toutes le même prix (sinon ce n'est pas qu'une taille)
        mots = [v for v in en_stock if t in _norm(v["nom"]).replace("/", " ").replace("-", " ").split()]
        if mots and len({v.get("prix") for v in mots}) == 1:
            return mots[0]["nom"]
    return en_stock[0]["nom"]


def demande_du_produit(p: dict) -> str:
    fiche = json.loads(p.get("donnees") or "{}")
    return p.get("taille_demandee") or fiche.get("taille_choisie") or ""


def recevoir_fiche(produit_id: int, donnees: dict):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if not p:
        raise ValueError("Article introuvable.")
    if p["statut"] not in ("lecture", "erreur"):
        # Déjà lue (2 Chrome avec l'extension ont lu la même fiche) : on ne refait pas le travail en double
        return
    if donnees.get("erreur"):
        db.maj("produits", produit_id, statut="erreur", erreur=str(donnees["erreur"])[:300])
        db.ex("UPDATE annonces SET statut = 'echec', erreur = ?, maj = ? WHERE produit_id = ? AND statut = 'lecture'",
              ("Lecture de la fiche : " + str(donnees["erreur"])[:250], time.time(), produit_id))
        return
    fiche = nettoyer_fiche(donnees)
    ancienne = json.loads(p["donnees"] or "{}")
    if ancienne.get("variante_choisie") and not fiche["variante_choisie"] and \
            ancienne["variante_choisie"] in {v["nom"] for v in fiche["variantes"]}:
        fiche["variante_choisie"] = ancienne["variante_choisie"]     # relecture : on garde ton choix
    db.maj("produits", produit_id, statut="lu", erreur="", donnees=fiche,
           goods_id=fiche["goods_id"] or p["goods_id"], sku=fiche["sku"])
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if besoin_variante(fiche, demande_du_produit(p)) and p.get("variante_auto"):
        nom = choix_variante_auto(fiche)
        if nom:
            fiche["variante_choisie"] = nom
            db.maj("produits", produit_id, donnees=fiche, variante_auto_faite=nom)
            p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if besoin_variante(fiche, demande_du_produit(p)):
        db.ex("UPDATE annonces SET statut = 'variante', erreur = '', maj = ? WHERE produit_id = ? "
              "AND statut IN ('lecture', 'echec', 'variante')", (time.time(), produit_id))
        return
    db.ex("UPDATE annonces SET statut = 'generation', erreur = '', maj = ? WHERE produit_id = ? "
          "AND statut IN ('lecture', 'echec', 'variante')", (time.time(), produit_id))
    lancer(generer, produit_id)


def creer_brouillon(donnees: dict) -> int:
    """Fiche envoyée par le bouton de l'extension : on choisira les comptes (et la variante) ensuite."""
    fiche = nettoyer_fiche(donnees)
    now = time.time()
    return db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, brouillon, taille_demandee, cree, maj) "
                 "VALUES (?, ?, ?, 'lu', ?, 1, ?, ?, ?)",
                 (fiche["lien"], fiche["goods_id"], fiche["sku"], json.dumps(fiche, ensure_ascii=False),
                  fiche.get("taille_choisie", ""), now, now))


def valider_brouillon(produit_id: int, comptes: list, taille: str = "", variante: str = "", type_produit: str = ""):
    if not comptes:
        raise ValueError("Coche au moins un compte Vinted.")
    comptes = comptes_publiables(comptes)
    now = time.time()
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if variante and variante in {v["nom"] for v in fiche.get("variantes") or []}:
        fiche["variante_choisie"] = variante
    champs = {"brouillon": 0, "taille_demandee": (variante or taille or "")[:60], "donnees": fiche,
              "ajoute_par": db.qui_actuel()[0], "cree": now}
    if type_produit in TYPES:
        champs.update(type_produit=type_produit, type_manuel=1)
    db.maj("produits", produit_id, **champs)
    attente = besoin_variante(fiche, champs["taille_demandee"])
    for n, c in enumerate(comptes):
        db.ex("INSERT INTO annonces(produit_id, compte_id, statut, variation, cree, maj) VALUES (?, ?, ?, ?, ?, ?)",
              (produit_id, c, "variante" if attente else "generation", n, now, now))
    if not attente:
        lancer(generer, produit_id)


# ---------------------------------------------------------------- 3. Rédaction par Claude

def lancer(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception as e:  # noqa
            log_erreur(f"{fn.__name__}{args}", e)
    threading.Thread(target=run, daemon=True).start()


def generer(produit_id: int, annonce_ids=None):
    with _verrou_gen:
        p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
        fiche = json.loads(p["donnees"] or "{}")
        if annonce_ids:
            annonces = [db.q1("SELECT * FROM annonces WHERE id = ?", (i,)) for i in annonce_ids]
        else:
            annonces = db.q("SELECT * FROM annonces WHERE produit_id = ? AND statut = 'generation'", (produit_id,))
        annonces = [a for a in annonces if a]
        if not annonces:
            return
        try:
            try:
                famille, univers = ia.detecter(fiche)
            except ia.ErreurIA:
                famille, univers = "vetement", 1904     # par défaut : le circuit d'origine
            type_p = p["type_produit"] if p.get("type_manuel") and p.get("type_produit") in TYPES else type_auto(famille)
            if p.get("type_manuel") and type_auto(famille) != type_p:
                # Type corrigé à la main : la famille suit (ex : « objet » détecté mais c'est un bijou)
                famille = {"bijou": "bijou_accessoire", "vetement": "vetement"}.get(type_p, famille if type_auto(famille) == "objet" else "autre")
            try:
                cats = scalency.chemins_categories(univers)
                if type_p == "bijou" and univers != 1904:
                    cats = cats + scalency.chemins_categories(1904)
            except scalency.ErreurScalency:
                cats = []
            vendue = variante_de(fiche, demande_du_produit(p))
            fiche_ia = fiche
            version = version_vendue(fiche, demande_du_produit(p))
            if version:
                # Le nom et le texte de la boutique décrivent souvent la plus grande version (« 3 niveaux ») ou plusieurs
                # modèles : l'IA doit décrire LA version achetée, d'après sa photo et ses dimensions.
                fiche_ia = dict(fiche, variante_vendue=version["texte"], autres_variantes=version["autres"],
                                photo_variante=bool(version["image"]))
            photos_ia = photos_pour_ia(fiche, demande=demande_du_produit(p))
            res, usd = ia.analyser(fiche_ia, len(annonces), cats, famille, photos_ia)
            # 2e passage, rien que pour la catégorie Vinted (c'est là que l'IA se trompait le plus)
            if cats:
                try:
                    cid = ia.choisir_categorie({"nom": fiche.get("titre"), "ce_que_c_est": res.get("type_article"),
                                                "description": res.get("description_visuelle"),
                                                "categorie_boutique": fiche.get("categorie"), "type": TYPES[type_p],
                                                "variante": vendue["nom"] if vendue else ""}, cats, photos_ia)
                    if cid:
                        res["categorie_id"] = cid
                except ia.ErreurIA:
                    pass
        except (ia.ErreurIA, Exception) as e:
            if not isinstance(e, ia.ErreurIA):
                log_erreur("analyse", e)
            for a in annonces:
                db.maj("annonces", a["id"], statut="echec", erreur=f"Rédaction : {e}")
            return
        try:
            trier_photos(produit_id)
        except Exception as e:  # noqa : le tri est un plus, jamais bloquant
            if not isinstance(e, ia.ErreurIA):
                log_erreur("tri des photos", e)
        try:
            trier_photos_variante(produit_id)
        except Exception as e:  # noqa : sans ce tri, on n'envoie que la photo propre à la variante
            if not isinstance(e, ia.ErreurIA):
                log_erreur("tri des photos de la variante", e)
        p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
        fiche = json.loads(p["donnees"] or "{}")
        analyse = {k: res.get(k) for k in ("description_visuelle", "type_article", "couleurs", "matieres", "categorie_id",
                                            "mise_en_situation", "second_angle", "presentation", "porteur")}
        analyse["famille"] = famille
        analyse["type"] = type_p
        ancienne = json.loads(p["analyse"] or "{}")
        if ancienne.get("fond_compte_manuel"):      # choix fait à la main : on le garde si l'article est refait
            analyse["fond_compte"], analyse["fond_compte_manuel"] = bool(ancienne.get("fond_compte")), True
        elif type_p == "objet":
            analyse["fond_compte"] = True           # objet : dans le décor « objet » du compte (identité homogène)
        else:
            analyse["fond_compte"] = bool(res.get("fond_compte")) if isinstance(res.get("fond_compte"), bool) \
                else style_de(analyse) not in ("objet", "autre")
        if not p.get("type_manuel"):
            db.maj("produits", produit_id, type_produit=type_p)
        cat_ok = {i: c for i, c in cats}
        cat_id = res.get("categorie_id") if res.get("categorie_id") in cat_ok else None
        analyse["catalogue"] = cat_ok.get(cat_id, "")
        db.maj("produits", produit_id, analyse=analyse)
        details = {}
        if cat_id:
            try:
                details = scalency.categorie(cat_id)
            except scalency.ErreurScalency:
                details = {}
        regl = db.reglages()
        textes = res.get("annonces") or []
        demande = p["taille_demandee"] or fiche.get("taille_choisie") or ""
        taille = taille_de_variante(fiche, demande)
        if not taille and len(fiche.get("tailles", [])) == 1:
            taille = fiche["tailles"][0]["taille"]
        a_choisir = variante_a_choisir(fiche, demande)
        p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
        deja_titres = set()
        for n, a in enumerate(annonces):
            t = textes[n % len(textes)] if textes else {"titre": res.get("type_article", "Article"), "description": ""}
            titre_b = t["titre"].strip()[:90]
            if titre_b.casefold() in deja_titres:      # jamais 2 fois le même titre pour le même produit
                mots = titre_b.split()
                titre_b = " ".join(mots[1:] + mots[:1]) if len(mots) > 2 else titre_b + " neuf"
            deja_titres.add(titre_b.casefold())
            champs = dict(
                titre_base=titre_b, corps=t["description"].strip(),
                prix=prix_vente(prix_achat_produit(p), regl),
                catalog_id=cat_id, catalogue=analyse["catalogue"],
                color_ids=couleurs_ids(res.get("couleurs")),
                material_ids=matieres_ids(res.get("matieres"), details),
                status_id=int(regl.get("etat_id") or 2), package_size_id=int(regl.get("colis_id") or 1),
                cout=round(usd / len(annonces), 6), erreur=a_choisir,
            )
            db.maj("annonces", a["id"], **champs)
            appliquer_taille(a["id"], taille, details)
            remplir_attributs(a["id"], details)
            refaire_prompts(a["id"])
            statut = "prete" if (a.get("photo_face") and a.get("photo_dos")) else "a_photographier"
            db.maj("annonces", a["id"], statut=statut)
            # Variante inconnue : pas de photos auto (elles pourraient montrer la mauvaise couleur / le mauvais modèle)
            if statut == "a_photographier" and photos_auto_actives() and not a_choisir:
                programmer_photos(a["id"])


def autres_attributs(details: dict) -> list:
    return [x for x in (details or {}).get("attributes") or [] if x.get("code") != "material" and x.get("options")]


def remplir_attributs(annonce_id: int, details=None):
    """Champs Vinted propres à la catégorie (longueur de jupe…) choisis par l'IA d'après la fiche et les mesures."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if details is None:
        try:
            details = scalency.categorie(a["catalog_id"]) if a["catalog_id"] else {}
        except scalency.ErreurScalency:
            details = {}
    attrs = autres_attributs(details)
    if not attrs:
        db.maj("annonces", annonce_id, attributs={})
        return
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    fiche = json.loads(p["donnees"] or "{}")
    analyse = json.loads(p["analyse"] or "{}")
    article = {"titre": fiche.get("titre"), "description_visuelle": analyse.get("description_visuelle"),
               "categorie": a["catalogue"], "taille": a["taille"], "mesures": mesures_texte(fiche, a["taille"]),
               "attributs_shein": (fiche.get("attributs") or [])[:25]}
    try:
        choix = ia.choisir_attributs(article, attrs)
    except ia.ErreurIA as e:
        db.maj("annonces", annonce_id, attributs={}, erreur=f"Champs Vinted à remplir : {e}")
        return
    db.maj("annonces", annonce_id, attributs=choix)


# Noms des mesures Shein (fiche en anglais) -> français
MESURES_FR = {
    "length": "Longueur", "bust": "Tour de poitrine", "waist": "Tour de taille", "hip": "Tour de hanches",
    "hips": "Tour de hanches", "shoulder": "Carrure", "shoulders": "Carrure", "sleeve length": "Longueur des manches",
    "sleeve": "Longueur des manches", "cuff": "Poignet", "bicep length": "Tour de bras", "bicep": "Tour de bras",
    "thigh": "Tour de cuisse", "inseam": "Entrejambe", "rise": "Hauteur de taille", "hem width": "Largeur du bas",
    "hem": "Largeur du bas", "leg opening": "Bas de jambe", "under bust": "Sous-poitrine", "top length": "Longueur du haut",
    "bottoms length": "Longueur du bas", "skirt length": "Longueur de jupe", "dress length": "Longueur de robe",
    "neckline": "Encolure", "back length": "Longueur dos", "cup": "Bonnet", "band": "Tour de dessous de poitrine",
    "waist size": "Tour de taille", "hip size": "Tour de hanches", "front length": "Longueur devant",
}


def _mesure_cm(v: str) -> str:
    """« 34 cm » -> « 34 cm » ; « 13.4 inch » -> « 34 cm »."""
    v = str(v).strip()
    m = re.search(r"(\d+(?:[.,]\d+)?)(?:\s*-\s*(\d+(?:[.,]\d+)?))?\s*(cm|inch|in|\")", v, re.I)
    if not m:
        return v
    nombres = [float(x.replace(",", ".")) for x in m.groups()[:2] if x]
    if m.group(3).lower() != "cm":
        nombres = [round(n * 2.54) for n in nombres]
    texte = " - ".join(f"{n:.1f}".rstrip("0").rstrip(".").replace(".", ",") for n in nombres)
    return f"{texte} cm"


def mesures_texte(fiche: dict, taille: str) -> str:
    """Mesures de la taille choisie, en français, une par ligne."""
    if not taille:
        return ""
    lettre = taille_lettre(taille)
    for t in fiche.get("tailles", []):
        if taille_lettre(t.get("taille", "")) == lettre and t.get("mesures"):
            lignes = []
            for k, v in t["mesures"].items():
                if not str(v).strip():
                    continue
                nom = k.strip().rstrip(":").strip()
                nom = MESURES_FR.get(nom.lower(), nom[:1].upper() + nom[1:])
                lignes.append(f"- {nom} : {_mesure_cm(v)}")
            return "\n".join(lignes[:8])
    return ""


def appliquer_taille(annonce_id: int, taille: str, details=None):
    """Met la taille dans le titre, la description et le size_id."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    fiche = json.loads(p["donnees"] or "{}")
    if details is None and a["catalog_id"]:
        try:
            details = scalency.categorie(a["catalog_id"])
        except scalency.ErreurScalency:
            details = {}
    famille = json.loads(p["analyse"] or "{}").get("famille") or "vetement"
    v_mes = variante_de(fiche, demande_du_produit(p))
    mesures = (mesures_variante(fiche, v_mes) if v_mes else "")
    size_id, libelle = choisir_taille(taille, details or {}, mesures) if taille else (None, "")
    lettre = taille_lettre(taille) if taille else ""
    if details:
        requise = bool(details.get("size_groups"))
    else:
        requise = famille in ("vetement", "chaussures")
    defaut = False
    sans_vraie_taille = famille not in ("vetement", "chaussures") or len(fiche.get("tailles") or []) <= 1
    if requise and details and not size_id and sans_vraie_taille:
        # La « taille » Shein n'existe pas dans le formulaire Vinted (« Noir », « 1pc »…) : on met une taille qui y est
        size_id, libelle = taille_par_defaut(details, famille, mesures)
        defaut = bool(size_id)
        if defaut:
            lettre = "Taille unique" if "UNIQUE" in libelle.upper() else libelle.split("/")[0].strip()
    titre = a["titre_base"]
    if famille == "vetement":
        if lettre:
            titre = f"{titre} taille {lettre}" if lettre != "Taille unique" else f"{titre} taille unique"
        nom_taille, nom_mesures = "Taille", f"Mesures de la taille {lettre}"
    elif famille == "chaussures":
        if size_id and libelle and not defaut:
            lettre = libelle.split("/")[0].strip()     # « EUR36-37 » -> « 36 » (la pointure du formulaire Vinted)
        if lettre and lettre != "Taille unique":
            titre = f"{titre} pointure {lettre}"
        nom_taille, nom_mesures = "Pointure", "Mesures"
    else:   # objet, sac, bijou : la taille Shein est souvent un modèle ou des dimensions, pas une taille de vêtement
        nom_taille, nom_mesures = "Taille / modèle", "Dimensions"
        if defaut:
            nom_taille = "Taille"
        elif lettre and size_id:
            lettre = taille.strip()
        elif lettre and not size_id:
            lettre = taille.strip()
            if re.fullmatch(r"(?i)\d+\s*(pc|pcs|pi[eè]ces?|set|lot)", lettre):
                nom_taille = ""    # « 1pc » n'apprend rien à l'acheteur : seules les dimensions sont ajoutées
    # Les hashtags restent tout à la fin, après la taille et les mesures
    texte, tags = [], []
    for ligne in (a["corps"] or "").splitlines():
        mots = ligne.split()
        if mots and all(m.startswith("#") for m in mots):
            tags.append(ligne.strip())
        else:
            texte.append(ligne)
    lignes = ["\n".join(texte).strip()]
    # Dimensions : TOUJOURS celles de la variante vendue (celle du prix et des photos), et seulement si la boutique les donne.
    # Plusieurs variantes sans choix connu : aucune dimension (elles seraient peut-être celles d'une autre version).
    plusieurs = len(fiche.get("variantes") or []) > 1
    v = variante_de(fiche, demande_du_produit(p))
    m = ""
    if v and v.get("mesures"):
        m = "\n".join("- " + x.strip() for x in re.split(r"\s*[;,]\s*(?=[^;,]+:)", v["mesures"]) if x.strip())
    elif lettre and (not plusieurs or (v and _norm(taille_lettre(v["nom"])) == _norm(lettre))):
        m = mesures_texte(fiche, taille)
    info = f"{nom_taille} : {lettre}" if (lettre and nom_taille) else ""
    if m:
        info += f"\n\n{nom_mesures if lettre else 'Dimensions'} :\n{m}"
    if info.strip():
        lignes.append(info.strip())
    if tags:
        lignes.append(" ".join(tags))
    corps = "\n\n".join(x for x in lignes if x)
    db.maj("annonces", annonce_id, taille=lettre, size_id=size_id, titre=titre[:100], description=corps[:2000],
           taille_requise=1 if requise else 0)
    return size_id, libelle


def refaire_prompts(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],)) or {}
    analyse = json.loads(p["analyse"] or "{}")
    fiche = json.loads(p["donnees"] or "{}")
    face, dos = construire_prompts(analyse, fiche, c, (a.get("variation") or 0) * 7 + annonce_id)
    v = version_vendue(fiche, demande_du_produit(p))
    if v:
        ligne = (f"\n\nVARIANTE VENDUE : {v['texte']}. Montre EXACTEMENT cette variante-là (sa forme, sa taille, "
                 "son nombre de niveaux / de pièces, sa couleur, son motif), aucune autre version du produit, jamais plusieurs "
                 "modèles côte à côte.")
        if v.get("image"):
            ligne += (" La photo de l'article jointe est celle de CETTE variante : reproduis-la fidèlement ; ignore les flèches, "
                      "cotes, chiffres et textes éventuellement dessinés dessus (ils ne font pas partie de l'objet).")
        face, dos = face + ligne, dos + ligne
    db.maj("annonces", annonce_id, prompt_face=face, prompt_dos=dos)


NB_IMAGES_ARTICLE = 4   # photos produit Shein jointes dans Gemini (après la scène)

CADRAGE = ("CADRAGE SERRÉ, pour que l'article saute aux yeux : photo verticale 3:4 prise au smartphone à hauteur de poitrine, "
           "à environ un mètre. Le visage est coupé juste sous le menton (on ne voit ni les yeux ni le nez). L'article remplit "
           "presque toute l'image, en hauteur comme en largeur : pour un haut, cadre du menton jusqu'aux hanches ; pour une robe, "
           "une jupe ou un ensemble, du menton jusqu'un peu sous l'ourlet ; pour un pantalon ou une robe longue, du menton jusqu'aux "
           "chevilles. Le décor n'apparaît qu'autour de la silhouette, légèrement flou.")


def images_candidates(fiche: dict, demande: str = "") -> list:
    imgs = fiche.get("images") or []
    nb = fiche.get("nb_photos_couleur")
    if isinstance(nb, int) and nb >= 2:
        imgs = imgs[:nb]          # seulement les photos de la couleur (le tableau des tailles est souvent après)
    v = variante_vendue(fiche, demande)
    if v and v.get("image"):
        imgs = [v["image"]] + [u for u in imgs if u != v["image"]]   # la photo de LA variante choisie en premier
    return [u for u in imgs if not re.search(r"size|chart|taille|guide", u, re.I)]


def images_article(fiche: dict, demande: str = "") -> list:
    """Photos de l'article à joindre pour les photos auto : sans le tableau des tailles (tri par l'IA) ni celles retirées à la main.
    Produit à plusieurs variantes : UNIQUEMENT la photo de la variante achetée, car les photos générales de la fiche
    montrent souvent une autre version (ex. étagère 3 niveaux alors qu'on vend celle à 1 niveau)."""
    v = version_vendue(fiche, demande)
    exclues = set(fiche.get("images_exclues") or [])
    verifiees = fiche.get("photos_variante") or {}
    if v and verifiees.get("nom") == v["nom"]:
        # Photos vérifiées par l'IA : elles montrent cette version seule (pas l'autre taille, pas 2 modèles côte à côte)
        sures = [u for u in verifiees.get("urls") or [] if u not in exclues]
        imgs = ([v["image"]] if v.get("image") and v["image"] not in exclues else []) + sures
        # Aucune photo sûre : on n'envoie rien plutôt qu'une photo d'une autre version (photos auto bloquées)
        return imgs[:NB_IMAGES_ARTICLE]
    if v and v.get("image") and v["image"] not in exclues:
        return [v["image"]]
    return [u for u in images_candidates(fiche, demande) if u not in exclues][:NB_IMAGES_ARTICLE]


def image_principale(fiche: dict, demande: str = "") -> str:
    v = variante_vendue(fiche, demande)
    return (v or {}).get("image") or (fiche.get("images") or [""])[0]


def photos_pour_ia(fiche: dict, n: int = 3, demande: str = "") -> list:
    """Les premières photos du produit [(octets, type)] pour que Claude décrive ce qu'il voit. Jamais bloquant.
    Si la variante achetée a sa photo, c'est la 1re (les suivantes peuvent montrer une autre version)."""
    from . import paquet
    res = []
    for u in images_candidates(fiche, demande)[:n]:
        try:
            octets = paquet._image_shein(u)
        except RuntimeError:
            continue
        typ = "image/png" if octets[:4] == b"\x89PNG" else "image/webp" if octets[8:12] == b"WEBP" else \
            "image/gif" if octets[:3] == b"GIF" else "image/jpeg"
        if len(octets) < 4 * 1024 * 1024:
            res.append((octets, typ))
    return res


def trier_photos(produit_id: int):
    """L'IA regarde les photos Shein et écarte tableaux des tailles et images de texte (une seule fois par article)."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if fiche.get("photos_triees"):
        return
    from . import paquet
    urls = images_candidates(fiche)[:8]
    images = []
    for u in urls:
        try:
            octets = paquet._image_shein(u)
        except RuntimeError:
            return          # pas d'accès aux photos : on garde tout (la croix permet de retirer à la main)
        typ = "image/png" if octets[:4] == b"\x89PNG" else "image/webp" if octets[8:12] == b"WEBP" else "image/jpeg"
        images.append((octets, typ))
    if not images:
        return
    gardees = ia.trier_photos(images)
    if not gardees:           # réponse vide : on ne retire rien plutôt que tout
        return
    fiche["images_exclues"] = sorted(set(fiche.get("images_exclues") or []) | {u for i, u in enumerate(urls) if i not in gardees})
    fiche["photos_triees"] = True
    db.maj("produits", produit_id, donnees=fiche)


def trier_photos_variante(produit_id: int):
    """Produit à plusieurs variantes : l'IA compare chaque photo de la fiche à la variante achetée (sa photo à elle,
    ses dimensions) et ne garde que celles qui montrent CETTE version seule. Le résultat est gardé par variante."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    v = version_vendue(fiche, demande_du_produit(p))
    if not v:
        return
    deja = fiche.get("photos_variante") or {}
    if deja.get("nom") == v["nom"]:
        return
    from . import paquet
    charger = lambda u: (lambda o: (o, "image/png" if o[:4] == b"\x89PNG" else "image/webp" if o[8:12] == b"WEBP" else "image/jpeg"))(
        paquet._image_shein(u))
    reference = None
    if v.get("image"):
        try:
            reference = charger(v["image"])
        except RuntimeError:
            reference = None
    urls, images = [], []
    for u in [x for x in images_candidates(fiche) if x != v.get("image")][:10]:
        try:
            images.append(charger(u))
            urls.append(u)
        except RuntimeError:
            continue
    gardees = ia.photos_de_la_variante(reference, images, v["texte"], v["autres"]) if images else []
    fiche["photos_variante"] = {"nom": v["nom"], "urls": [urls[i] for i in gardees]}
    db.maj("produits", produit_id, donnees=fiche)


def retirer_image(produit_id: int, url: str, remettre=False):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if not p:
        raise ValueError("Article introuvable.")
    fiche = json.loads(p["donnees"] or "{}")
    exclues = set(fiche.get("images_exclues") or [])
    if remettre:
        exclues.discard(url)
    else:
        if url not in (fiche.get("images") or []) + [v.get("image") for v in fiche.get("variantes") or []]:
            raise ValueError("Image inconnue.")
        exclues.add(url)
    fiche["images_exclues"] = sorted(exclues)
    db.maj("produits", produit_id, donnees=fiche)
    for a in db.q("SELECT id FROM annonces WHERE produit_id = ? AND titre_base != ''", (produit_id,)):
        refaire_prompts(a["id"])


SCENE_DEFAUT = "une femme dans un décor"


# Les 2 photos demandées, selon le type de produit (les cases « face » et « dos » de la base servent aux deux)
VUES = {
    "porte": {"face": "Photo de FACE", "dos": "Photo de DOS"},
    "accessoire": {"face": "Photo portée", "dos": "Photo en gros plan"},
    "objet": {"face": "Photo en situation", "dos": "2e photo (détail)"},
    "autre": {"face": "Photo portée", "dos": "2e photo (détail)"},
    "bijou": {"face": "Photo portée", "dos": "Photo en gros plan"},
}

# Mise en situation par défaut, si l'IA n'en a pas proposé
SITUATIONS_DEFAUT = {
    "maison_deco": "posé dans un salon cosy et lumineux, sur un meuble en bois clair, avec une plante et un livre à côté",
    "cuisine": "sur un plan de travail en bois clair dans une cuisine lumineuse, avec quelques ingrédients frais autour",
    "electronique": "sur un bureau clair et rangé, à côté d'un ordinateur portable et d'un téléphone, lumière du jour",
    "jouet_enfant": "dans une chambre d'enfant claire et colorée, posé sur un tapis doux, avec quelques jouets en bois flous derrière",
    "beaute": "sur une coiffeuse ou une étagère de salle de bain claire, avec une serviette blanche et une petite plante",
    "sport": "dans une salle de sport lumineuse ou sur un tapis de yoga, avec une bouteille d'eau à côté",
    "loisirs": "sur une table en bois clair, dans une pièce lumineuse, avec quelques objets du même univers autour",
    "animaux": "dans un salon lumineux, au sol près d'un canapé, avec un chat ou un chien qui l'utilise naturellement",
}


def style_de(analyse: dict) -> str:
    """Comment l'article est photographié, d'après ce que l'IA a compris du produit (générateur universel) :
    « porte » (vêtement porté par la femme du compte), « accessoire » (chaussures, sac, bijou… portés par elle),
    « autre » (porté par quelqu'un d'autre : homme, enfant, bébé, animal) ou « objet » (mis en valeur seul).
    Les anciennes analyses (sans « presentation ») gardent le choix d'après la famille."""
    analyse = analyse or {}
    t = analyse.get("type")
    if t == "bijou":
        return "bijou"
    if t == "objet":
        return "autre" if analyse.get("presentation") == "autre_personne" else "objet"
    if t == "vetement":
        if analyse.get("presentation") == "autre_personne":
            return "autre"
        return "accessoire" if analyse.get("famille") in ("chaussures", "sac") else "porte"
    base = ia.style_photo(analyse.get("famille"))
    pres = analyse.get("presentation")
    if pres == "autre_personne":
        return "autre"
    if pres == "objet_seul":
        return "objet"
    if pres == "femme_du_compte":
        return base if base in ("porte", "accessoire") else "accessoire"
    return base


def utilise_fond_compte(analyse: dict) -> bool:
    """Vrai si les photos de l'article se font dans le décor signature du compte.
    Porté par la femme du compte : toujours (c'est la femme de la scène qui le porte).
    Objet ou autre porteur : décidé par l'IA (champ large où le décor compte -> oui ; cadrage serré -> non),
    modifiable à la main dans la fiche de l'article."""
    if style_de(analyse) in ("porte", "accessoire", "bijou"):
        return True
    return bool(analyse.get("fond_compte"))


def compte_photos(analyse: dict, compte: dict) -> dict:
    """Le fond de référence du compte à utiliser pour CET article, selon son type :
    vêtement -> la scène (mannequin dans son décor) ; bijou -> la mannequin « bijoux » ; objet -> le décor « objets ».
    Sans fond pour ce type, on retombe sur la scène du compte (ou un décor par défaut)."""
    c = compte or {}
    style = style_de(analyse)
    base = {"id": c.get("id"), "login": c.get("login")}
    if style in ("objet", "autre"):
        if not utilise_fond_compte(analyse):
            return {}
        if c.get("objet_fichier"):
            return dict(base, fond_fichier=c["objet_fichier"], fond_description=c.get("objet_description") or "")
        return dict(base, **{k: c.get(k) for k in ("scene_fichier", "scene_description", "fond_fichier", "fond_description")})
    if style == "bijou" and c.get("bijou_fichier"):
        return dict(base, scene_fichier=c["bijou_fichier"],
                    scene_description=c.get("bijou_description") or "une femme en gros plan, sans bijou")
    return c


# Angles de vue des objets : un par compte, pour que 2 comptes n'aient jamais la même photo du même produit
ANGLES_OBJET = [
    "vu de trois quarts, légèrement en plongée",
    "vu de face, à hauteur du produit",
    "vu de trois quarts depuis l'autre côté, un peu plus près",
    "vu légèrement de haut, avec un peu plus de décor autour",
]


def construire_prompts(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Deux prompts Gemini. Vêtement : face / dos portés par la femme de la scène (comme avant).
    Chaussures, sac, bijou : portés par la même femme + gros plan. Autre porteur (homme, enfant, bébé, animal) :
    porté par lui. Objet : mise en situation + détail. Décor du compte si utilise_fond_compte().
    « graine » fait varier la pose d'une annonce à l'autre."""
    style = style_de(analyse)
    c = compte_photos(analyse, compte)
    if style == "autre":
        return _prompts_autre(analyse, fiche, c, graine)
    if style == "objet":
        return _prompts_objet(analyse, fiche, c, graine)
    if style in ("accessoire", "bijou"):
        return _prompts_accessoire(analyse, fiche, c, graine)
    return _prompts_vetement(analyse, fiche, c, graine)


# Poses naturelles (une par annonce, tirée d'après son numéro) : la femme a l'air photographiée par une amie,
# pas figée comme un mannequin ou une image d'IA. Le visage reste hors champ et l'article toujours entièrement visible.
POSES_FACE = [
    "le poids du corps sur une jambe, la hanche légèrement déportée, l'autre genou un peu fléchi ; une main posée sur "
    "la hanche (ou glissée dans une poche), l'autre bras relâché",
    "saisie en plein pas, comme si elle avançait tranquillement vers l'objectif : un pied devant l'autre, les bras qui "
    "accompagnent le mouvement, le tissu qui bouge un peu",
    "les épaules légèrement tournées de trois quarts, une main qui effleure le bas de l'article ou ajuste une manche, "
    "l'autre bras détendu",
    "un bras levé qui remet une mèche de cheveux derrière l'épaule (sans cacher l'article), l'autre main détendue le "
    "long de la cuisse, une jambe légèrement croisée devant l'autre",
    "appuyée nonchalamment d'une épaule contre un élément du décor (mur, meuble, rambarde…), une jambe pliée, les mains relâchées devant "
    "elle, à hauteur des hanches, sans cacher l'article",
    "les mains glissées dans les poches si l'article en a (sinon qui tiennent légèrement son bas), les épaules basses et "
    "relâchées, le poids sur une jambe",
]
POSES_DOS = [
    "de trois quarts dos, le poids sur une jambe, une main posée sur la nuque ou dans les cheveux, coude écarté pour ne "
    "rien cacher",
    "de dos en train de marcher, comme si elle s'éloignait tranquillement, un pied décollé du sol, les bras naturels",
    "de dos, légèrement tournée, une main sur la hanche et l'autre bras relâché, la tête un peu inclinée sur le côté "
    "(visage hors champ)",
    "de dos, les épaules détendues, une main qui ramène les cheveux sur le devant de l'épaule pour dégager le dos de "
    "l'article",
]
NATUREL = ("POSE NATURELLE ET VENDEUSE : posture détendue et spontanée, légèrement asymétrique, comme une vraie fille "
           "photographiée par une amie pour vendre ses vêtements. Interdit : pose de mannequin figée, symétrie parfaite, "
           "bras raides collés au corps, épaules crispées, mains de face « en éventail », rendu lisse de photo générée par "
           "IA. Mains et doigts anatomiquement corrects (cinq doigts, posés de façon naturelle). Les plis et le tombé du "
           "tissu suivent la pose de façon réaliste. La pose ne doit jamais déformer l'article ni en cacher une partie.")


def _pose(liste: list, graine: int) -> str:
    return liste[(graine or 0) % len(liste)]


# Style « Pinterest / aesthetic » qui donne envie, mais qui reste une photo de particulière crédible sur Vinted
# (pas une pub de catalogue : sinon l'acheteur se méfie).
AESTHETIC = ("STYLE : esthétique « Pinterest / aesthetic » qui donne envie de cliquer : lumière naturelle douce et dorée "
             "(lumière de fenêtre, fin d'après-midi), tons chauds et doux (beige, crème, bois clair, blanc cassé, touches de "
             "vert), ambiance cosy, calme et soignée, composition épurée avec de l'espace autour, quelques détails de vie "
             "choisis (plante, livre, linge froissé, tasse) qui restent discrets. MAIS on est sur Vinted : ça reste une vraie "
             "photo de particulière qui a du goût, prise chez elle au smartphone, pas une publicité ni un shooting de "
             "catalogue : pas de décor trop parfait ou trop luxueux, pas de filtre exagéré, pas de flou artificiel excessif. "
             "Les couleurs de l'article ne sont JAMAIS modifiées par la lumière ou l'ambiance : elles restent fidèles au site. "
             "Si un décor du compte est fourni, garde ce décor tel quel : le style joue seulement sur la lumière, le cadrage "
             "et la composition.")

RENDU = ("Rendu : vraie photo prise à l'iPhone, lumière naturelle douce, légère imperfection naturelle, pas de rendu studio ni "
         "retouché, pas d'image de synthèse, sans texte, logo ni filigrane ajoutés.\n" + AESTHETIC)

RENDU_OBJET = ("Rendu : vraie photo prise à l'iPhone, lumière réaliste et cohérente avec la scène (jour doux, ou ambiance chaude "
               "du soir si la mise en situation le demande), légère imperfection naturelle, pas de rendu studio ni retouché, pas "
               "d'image de synthèse, sans texte, logo ni filigrane ajoutés.\n" + AESTHETIC)

FIDELITE = ("PRODUIT ABSOLUMENT IDENTIQUE AU SITE (règle n°1, plus importante que tout le reste) : l'acheteur doit recevoir "
            "exactement l'objet de la photo. Avant de créer l'image, observe attentivement TOUTES les photos produit jointes, puis "
            "reproduis le produit comme une copie conforme : même forme et même design, mêmes proportions (rapport largeur / "
            "hauteur / profondeur), même couleur exacte (même nuance), mêmes matières et finitions, mêmes motifs et inscriptions. "
            "Compte les éléments sur les photos et garde exactement le même nombre : niveaux, étagères, tiroirs, compartiments, "
            "pieds, montants, boutons, anses, ampoules… Ne réinterprète pas, ne simplifie pas, n'« améliore » pas, ne change pas "
            "le style, n'invente aucun élément et n'en retire aucun. Si la description écrite ci-dessus ne correspond pas aux "
            "photos, ce sont TOUJOURS les photos qui ont raison. Seuls le décor, la lumière et l'angle de vue changent ; les "
            "objets du décor ne sont jamais posés dans ou sur le produit au point de cacher sa structure. Le produit est "
            "entièrement visible, jamais coupé ni caché.")

# Rien d'inventé sur l'article ni sur son emballage : l'acheteur doit recevoir exactement ce qu'il voit.
RIEN_INVENTE = ("RIEN D'INVENTÉ (aussi important que la règle n°1) : n'ajoute sur l'article AUCUN détail absent des photos "
                "du site : pas de logo, de marque, d'étiquette, d'inscription, de texte, de motif, de broderie, d'imprimé, de "
                "bouton, de poche, de fermeture, de bijou, de chaîne, de nœud, de lanière ou d'accessoire en plus ; pas d'autre "
                "couleur ou variante. Les logos et inscriptions qui existent vraiment sur l'article restent identiques. "
                "PACKAGING : ne montre AUCUNE boîte, aucun emballage, sachet, carton, étiquette de prix, notice ou étui, sauf "
                "s'il apparaît sur les photos du site, et alors exactement tel quel. Les autres objets ou vêtements visibles "
                "(décor, tenue de la personne) restent simples, neutres et clairement à part : on ne doit jamais croire qu'ils "
                "sont vendus avec l'article. Si une partie de l'article n'est pas visible sur les photos, garde-la simple et "
                "logique, sans y ajouter de détail.")
FIDELITE = FIDELITE + "\n" + RIEN_INVENTE


def _nom_produit(analyse, fiche):
    # Pas la couleur du site : pour les objets elle est souvent fausse (« Multicolore » pour une étagère blanche)
    return f"{analyse.get('type_article') or 'produit'}"


def _prompts_objet(analyse: dict, fiche: dict, compte: dict = None, graine: int = 0):
    """compte rempli = l'objet est photographié dans le décor signature du compte (champ large) ;
    compte vide = mise en situation propre à l'objet (cadrage serré, le fond se voit peu)."""
    compte = compte or {}
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    situation = (analyse.get("mise_en_situation") or "").strip() or \
        "Décor : " + SITUATIONS_DEFAUT.get(analyse.get("famille"), "dans une pièce lumineuse et soignée, posé sur un meuble en bois clair, avec un ou deux objets discrets autour") + "."
    angle = (analyse.get("second_angle") or "").strip() or \
        "un gros plan sur la matière et les finitions, ou le produit vu sous un autre angle"
    decor_compte = ""
    if compte.get("scene_fichier"):
        vu = compte.get("scene_description") or SCENE_DEFAUT
        decor_compte = f"la SCÈNE du compte (on y voit {vu})"
    elif compte.get("fond_fichier"):
        decor_compte = "la photo d'un DÉCOR sans personne (le décor du compte)"
    if decor_compte:
        entete = [
            "Les images jointes peuvent être dans n'importe quel ordre :",
            f"- UNE photo est {decor_compte}. Elle donne UNIQUEMENT le DÉCOR et la LUMIÈRE : c'est le fond signature du "
            "compte, on doit le reconnaître au premier coup d'œil (mêmes murs, mêmes meubles, mêmes couleurs, même lumière).",
            f"- TOUTES LES AUTRES photos montrent le PRODUIT à mettre en valeur ({nom}).",
            "- S'il y a un tableau des tailles, un schéma de dimensions ou une image avec du texte, ignore-la.",
            f"Le produit : {produit}",
        ]
        place = ("DÉCOR : reprends exactement le décor de la scène du compte, SANS la femme (personne sur la photo). Place le "
                 "produit à l'endroit le plus logique de ce décor, à sa taille réelle (au sol, sur un meuble, contre le mur…). "
                 "Idée de mise en situation, à adapter à ce décor sans le changer : " + situation)
        cadrage_face = ("Cadrage : photo verticale 3:4 prise au smartphone, en CHAMP LARGE : le produit occupe environ la "
                        "moitié de l'image et le décor du compte se voit bien autour de lui, net ou à peine flou. Produit "
                        + _pose(ANGLES_OBJET, graine) + ".")
    else:
        entete = [
            f"Les images jointes sont les photos produit de l'article à mettre en valeur ({nom}). Elles peuvent être dans "
            "n'importe quel ordre. S'il y a un tableau des tailles, un schéma de dimensions ou une image avec du texte, ignore-la.",
            f"Le produit : {produit}",
        ]
        place = "MISE EN SITUATION : " + situation
        cadrage_face = ("Cadrage : photo verticale 3:4 prise au smartphone, à environ 50 cm à 1 m, produit "
                        + _pose(ANGLES_OBJET, graine) + ".")
    face = "\n".join([
        "Crée UNE photo réaliste pour une annonce Vinted : le produit MIS EN VALEUR dans une mise en situation réaliste, "
        "comme photographié chez une particulière qui a du goût.",
        *entete,
        place,
        "Le produit est la star de la photo : net, bien éclairé, au centre ou au premier plan, il occupe environ la moitié de "
        "l'image. Le décor autour est cohérent avec son usage, harmonieux avec ses couleurs" +
        ("" if decor_compte else ", légèrement flou (faible profondeur de champ)") + ". Les accessoires restent discrets : "
        "ils donnent l'échelle et l'envie, sans cacher le produit ni lui voler la "
        "vedette. Le produit garde sa taille réelle par rapport aux meubles et aux objets autour. S'il éclaire ou affiche "
        "quelque chose (lampe, guirlande, veilleuse, écran), montre-le allumé.",
        cadrage_face,
        FIDELITE,
        RENDU_OBJET,
    ])
    dos = "\n".join([
        "Crée UNE 2e photo réaliste pour la même annonce Vinted, qui rassure l'acheteur sur la qualité du produit.",
        *entete,
        "Même décor, même lumière et même ambiance que la photo de mise en situation (si tu l'as déjà créée dans cette "
        "conversation, garde exactement le même décor). " + place,
        "CE QUE MONTRE CETTE PHOTO : " + angle + ".",
        "Cadrage : photo verticale 3:4 au smartphone, plus serrée que la première : le produit (ou son détail) remplit presque "
        "toute l'image, parfaitement net, le décor juste deviné en arrière-plan flou.",
        FIDELITE,
        RENDU_OBJET,
    ])
    return face, dos


ATTITUDES_AUTRE = [
    "saisi sur le vif en plein mouvement, comme sur une photo de famille réussie",
    "détendu, le poids sur une jambe, une main qui ajuste naturellement l'article",
    "de trois quarts, occupé à une activité normale pour lui, sans regarder l'objectif",
    "assis ou accroupi de façon naturelle, l'article bien visible",
]


def _prompts_autre(analyse: dict, fiche: dict, compte: dict = None, graine: int = 0):
    """Article porté par quelqu'un d'autre que la femme du compte (homme, enfant, bébé, animal).
    compte rempli = dans le décor signature du compte (sans la femme) ; vide = mise en situation propre."""
    compte = compte or {}
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    porteur = (analyse.get("porteur") or "").strip() or "la personne à qui l'article est destiné"
    situation = (analyse.get("mise_en_situation") or "").strip()
    angle = (analyse.get("second_angle") or "").strip() or "un gros plan sur la matière, les finitions et les détails"
    decor_compte = ""
    if compte.get("scene_fichier"):
        decor_compte = f"la SCÈNE du compte (on y voit {compte.get('scene_description') or SCENE_DEFAUT})"
    elif compte.get("fond_fichier"):
        decor_compte = "la photo d'un DÉCOR sans personne (le décor du compte)"
    if decor_compte:
        entete = [
            "Les images jointes peuvent être dans n'importe quel ordre :",
            f"- UNE photo est {decor_compte}. Elle donne UNIQUEMENT le DÉCOR et la LUMIÈRE : c'est le fond signature du "
            "compte, on doit le reconnaître au premier coup d'œil.",
            f"- TOUTES LES AUTRES photos montrent le PRODUIT ({nom}).",
            "- S'il y a un tableau des tailles, un schéma ou une image avec du texte, ignore-la.",
        ]
        decor = ("DÉCOR : reprends exactement le décor de la scène du compte, SANS la femme qui y figure (elle n'apparaît "
                 "pas). " + ("Idée de mise en situation, à adapter à ce décor sans le changer : " + situation if situation else ""))
    else:
        entete = [
            f"Les images jointes sont les photos produit de l'article ({nom}), dans n'importe quel ordre. S'il y a un "
            "tableau des tailles, un schéma ou une image avec du texte, ignore-la.",
        ]
        decor = "MISE EN SITUATION : " + (situation or "un décor simple, lumineux et cohérent avec l'article, légèrement flou.")
    attitude = _pose(ATTITUDES_AUTRE, graine)
    face = "\n".join([
        f"Crée UNE photo réaliste pour une annonce Vinted : {porteur} porte (ou utilise) le produit, qui est la star de la photo.",
        *entete,
        f"Le produit : {produit}",
        decor,
        f"QUI LE PORTE : {porteur}, {attitude}. Attitude naturelle et vivante, jamais figée ni raide, pas de pose de "
        "mannequin ; pour une personne, mains et doigts anatomiquement corrects ; pour un animal, posture réaliste et "
        "détendue. Le produit est porté à la bonne taille, il tombe de façon réaliste et n'est jamais caché.",
        "Le produit est net, bien éclairé et occupe une grande partie de l'image. Photo verticale 3:4 prise au smartphone.",
        FIDELITE,
        RENDU,
    ])
    dos = "\n".join([
        "Crée UNE 2e photo réaliste pour la même annonce Vinted, qui rassure l'acheteur sur la qualité du produit.",
        *entete,
        f"Le produit : {produit}",
        "Même décor et même lumière que la première photo (si tu l'as déjà créée dans cette conversation, garde exactement "
        f"le même décor et le même porteur : {porteur}). " + decor,
        "CE QUE MONTRE CETTE PHOTO : " + angle + ".",
        "Photo verticale 3:4 au smartphone, plus serrée : le produit remplit presque toute l'image, parfaitement net.",
        FIDELITE,
        RENDU,
    ])
    return face, dos


def _prompts_accessoire(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    famille = analyse.get("famille")
    porte = (analyse.get("mise_en_situation") or "").strip() or {
        "chaussures": "Elle porte les chaussures avec un jean clair ou une tenue sobre ; cadrage serré des genoux jusqu'au sol.",
        "sac": "Elle porte le sac à l'épaule ou à la main, avec une tenue sobre et neutre ; cadrage du menton jusqu'aux hanches.",
    }.get(famille, "Elle porte l'accessoire de façon naturelle, avec une tenue sobre et neutre ; cadrage serré sur l'accessoire.")
    angle = (analyse.get("second_angle") or "").strip() or "un gros plan sur les matières et les finitions"
    if compte.get("scene_fichier"):
        vu = compte.get("scene_description") or SCENE_DEFAUT
        pieces = (f"- UNE photo est la SCÈNE du compte : on y voit {vu}. C'est elle qui donne la femme, le décor et la lumière.\n"
                  f"- TOUTES LES AUTRES photos montrent le PRODUIT ({nom}).")
        femme = ("Garde exactement la scène : même décor, même lumière, même femme (même peau, même silhouette, mêmes cheveux). "
                 "Elle porte le produit ; sa tenue reste sobre et neutre pour que le produit ressorte.")
    else:
        pieces = f"- toutes les photos jointes montrent le PRODUIT ({nom})"
        femme = ("La femme : " + (compte.get("modele_description") or "une femme européenne d'une vingtaine d'années, naturelle, "
                 "cheveux châtains") + ". Décor : " + (compte.get("fond_description") or "une chambre simple et lumineuse") + ".")
    entete = ["Les images jointes peuvent être dans n'importe quel ordre :", pieces,
              "- S'il y a un tableau des tailles ou une image avec du texte, ignore-la."]
    face = "\n".join([
        "Crée UNE photo réaliste pour une annonce Vinted : une femme qui porte le produit, qui est la star de la photo.",
        *entete, femme,
        "COMMENT ELLE LE PORTE : " + porte,
        "Son attitude : geste naturel et vivant, comme saisi sur le vif (une main qui ajuste l'anse ou le bracelet, un pas "
        "en avant, le poids sur une jambe), jamais figée ni raide ; mains et doigts anatomiquement corrects ; pas de rendu "
        "lisse d'image générée par IA.",
        "Le visage est coupé ou hors champ ; le produit est net, au centre, bien éclairé, et occupe une grande partie de "
        "l'image. Photo verticale 3:4 prise au smartphone, décor légèrement flou.",
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
    ])
    dos = "\n".join([
        "Crée UNE 2e photo réaliste pour la même annonce Vinted : le produit en gros plan, posé ou tenu dans le même décor.",
        *entete,
        "Même décor et même lumière que la scène, juste deviné en arrière-plan flou.",
        "CE QUE MONTRE CETTE PHOTO : " + angle + ".",
        "Photo verticale 3:4 au smartphone ; le produit remplit presque toute l'image, parfaitement net.",
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
    ])
    return face, dos


def _prompts_vetement(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Deux prompts Gemini (face / dos). Gemini mélange l'ordre des images : on désigne chaque image
    par ce qu'on y voit, jamais par son numéro."""
    article = analyse.get("description_visuelle") or fiche.get("titre", "")
    couleur = fiche.get("couleur")
    nom_article = f"{analyse.get('type_article') or 'article'}" + (f" {couleur}" if couleur else "")
    consignes = []
    if compte.get("scene_fichier"):
        vu = compte.get("scene_description") or SCENE_DEFAUT
        pieces = (f"- UNE photo est la SCÈNE du compte : on y voit {vu}. C'est elle qui donne la femme, le décor et la lumière.\n"
                  f"- TOUTES LES AUTRES photos montrent l'ARTICLE à faire porter ({nom_article}).")
        consignes.append("Garde exactement la scène : même décor, même lumière, même femme (même peau, même silhouette, mêmes "
                         "cheveux, mêmes bijoux). Remplace sa tenue par l'article (la tenue qu'elle porte sur la photo de la "
                         "scène disparaît entièrement) et donne-lui la pose décrite plus bas, au lieu de celle de la scène.")
    else:
        morceaux = []
        if compte.get("fond_fichier"):
            morceaux.append("- la photo d'un DÉCOR sans personne = le décor à utiliser")
        if compte.get("modele_fichier"):
            morceaux.append(f"- la photo d'une femme seule ({compte.get('modele_description') or 'tenue neutre'}) = la FEMME à utiliser")
        morceaux.append(f"- toutes les autres photos = l'ARTICLE à faire porter ({nom_article})")
        pieces = "\n".join(morceaux)
        if not compte.get("fond_fichier"):
            consignes.append("Décor : " + (compte.get("fond_description") or "une chambre simple et lumineuse, murs blancs, parquet clair, une plante") + ".")
        if not compte.get("modele_fichier"):
            consignes.append("La femme : " + (compte.get("modele_description") or "une femme européenne d'une vingtaine d'années, naturelle, cheveux châtains") + ".")

    def prompt(vue):
        if vue == "face":
            pose = ("Vue de FACE, pose : " + _pose(POSES_FACE, graine) + ". Les mains restent visibles et ne cachent pas "
                    "l'article.\n" + NATUREL)
        else:
            pose = ("Vue de DOS : elle tourne le dos à l'objectif, même cadrage serré (de la nuque jusqu'en bas de l'article), "
                    "pose : " + _pose(POSES_DOS, graine) + ". Cheveux ramenés devant l'épaule s'ils cachent le dos de "
                    "l'article. Sers-toi de la photo de dos de l'article si elle est jointe ; sinon, déduis le dos logiquement "
                    "sans inventer de détail.\n" + NATUREL)
        return "\n".join([
            "Crée UNE photo réaliste pour une annonce Vinted : une femme qui porte l'article.",
            "Les images jointes peuvent être dans n'importe quel ordre :",
            pieces,
            "- S'il y a un tableau des tailles ou une image avec du texte, ignore-la.",
            *consignes,
            CADRAGE,
            pose,
            f"L'article : {article}" + (f" Couleur : {couleur}." if couleur else ""),
            "ARTICLE ABSOLUMENT IDENTIQUE AU SITE (règle n°1, plus importante que tout le reste) : observe attentivement TOUTES "
            "les photos produit jointes et reproduis l'article comme une copie conforme : même couleur exacte (même nuance), "
            "même coupe, même longueur, même motif (taille, couleurs et disposition des motifs), même matière et même "
            "transparence, mêmes détails en même nombre (boutons, coutures, volants, col, manches, poches, ceinture, "
            "lacets). Ne réinterprète pas, n'« améliore » pas, n'invente rien et ne retire rien. Si la description écrite ne "
            "correspond pas aux photos, ce sont TOUJOURS les photos qui ont raison. L'article doit être entièrement visible, "
            "ni caché par les cheveux, ni par un sac ou une veste.",
            RIEN_INVENTE,
            "Rendu : vraie photo prise à l'iPhone, lumière naturelle douce, légère imperfection naturelle, pas de rendu studio ni "
            "retouché, sans texte, sans logo, sans filigrane ajoutés.",
            AESTHETIC,
        ])

    return prompt("face"), prompt("dos")


# ---------------------------------------------------------------- 4. Photos de l'employée

def enregistrer_photo(annonce_id: int, vue: str, contenu: bytes, ext: str):
    if vue not in ("face", "dos"):
        raise ValueError("Vue inconnue.")
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not a:
        raise ValueError("Annonce introuvable.")
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà envoyée : impossible de changer ses photos.")
    nom = f"annonce{annonce_id}-{vue}-{int(time.time())}.{ext}"
    (IMAGES / nom).write_bytes(contenu)
    db.maj("annonces", annonce_id, **{f"photo_{vue}": nom, "photos_en_ligne": [], "verif": ""})   # nouvelle photo = à revérifier
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["photo_face"] and a["photo_dos"] and a["statut"] == "a_photographier":
        valider_photos(annonce_id)   # les 2 photos sont là : rien d'autre à faire pour l'employée


def valider_photos(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not (a["photo_face"] and a["photo_dos"]):
        raise ValueError("Il faut les 2 photos.")
    if a["statut"] in ("a_photographier", "echec", "prete"):
        db.maj("annonces", annonce_id, statut="prete", erreur="")
    # Vérification active : l'annonce attend le « C'est bon » de l'employée (qui la publie alors, si publication auto)
    if db.reglage("publier_auto") == "1" and not attend_verification(a):
        lancer(publier_plusieurs, [annonce_id], False)


def verification_active() -> bool:
    return db.reglage("verification") != "0"


def attend_verification(a: dict) -> bool:
    return verification_active() and (a.get("verif") or "") != "ok"


ATTENTE_VERIF = "En attente de vérification (onglet « Ma journée »)"


_verrou_photos = threading.Lock()   # une photo Gemini à la fois (évite les refus « trop de demandes »)
PHOTOS_EN_COURS = set()             # annonces dont les photos automatiques sont en train d'être créées

SUITE_DOS = ("\nLA DERNIÈRE IMAGE JOINTE est la 1re photo de cette annonce, déjà créée : garde exactement le même décor, la "
             "même lumière et la même personne (ou le même porteur), avec le même article identique. Ne la recopie pas telle "
             "quelle : crée la 2e photo demandée ci-dessus.")


def moteur_photos():
    """-> (module, modèle) du moteur choisi dans Réglages : Gemini (Google) ou ChatGPT (OpenAI)."""
    from . import chatgpt, gemini
    if db.reglage("photos_moteur") == "openai":
        return chatgpt, db.reglage("openai_modele") or chatgpt.MODELE_DEFAUT
    return gemini, db.reglage("gemini_modele") or gemini.MODELE_DEFAUT


def photos_auto_actives() -> bool:
    mod, _ = moteur_photos()
    return bool(mod.cle()) and db.reglage("photos_auto") == "1"


ESSAIS_PHOTOS = {}                  # annonce -> nombre d'échecs des photos API (on réessaie 3 fois en tout)
MAX_ESSAIS_PHOTOS = 3


def programmer_photos(annonce_id: int):
    """Met l'annonce dans la file des photos API. La demande est notée dans la base : si le serveur redémarre
    (mise à jour, Railway qui relance), les photos sont relancées toutes seules (relancer_photos_en_attente)."""
    if annonce_id in PHOTOS_EN_COURS:
        return
    PHOTOS_EN_COURS.add(annonce_id)      # affiché tout de suite « photos en cours » dans le site
    db.maj("annonces", annonce_id, photos_attente=1)
    lancer(creer_photos_auto, annonce_id)


def relancer_photos_en_attente() -> int:
    """Photos API demandées mais jamais finies (serveur redémarré, ou échec passager à réessayer) : on les relance."""
    if not photos_auto_actives():
        return 0
    n = 0
    for a in db.q("SELECT id FROM annonces WHERE photos_attente = 1 AND statut IN ('a_photographier', 'echec', 'prete') "
                  "ORDER BY id"):
        if a["id"] not in PHOTOS_EN_COURS:
            programmer_photos(a["id"])
            n += 1
    return n


def creer_photos_auto(annonce_id: int):
    """Crée les photos manquantes de l'annonce avec l'API Gemini (mêmes prompts et mêmes images qu'à la main).
    Les 2 photos là -> l'annonce passe « prête » (et part toute seule si « Publier automatiquement » est coché).
    En cas de souci, rien n'est perdu : les photos peuvent toujours être faites à la main dans Gemini."""
    from . import chatgpt, gemini, paquet
    PHOTOS_EN_COURS.add(annonce_id)
    garder = False                       # True = échec passager : on réessaiera au prochain tour
    moteur, modele = moteur_photos()
    nom_moteur = "ChatGPT" if moteur is chatgpt else "Gemini"
    try:
        with _verrou_photos:
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
            if not a or a["statut"] not in ("a_photographier", "echec", "prete") or not a["prompt_face"]:
                return
            if a["photo_face"] and a["photo_dos"]:
                return
            _, fichiers = paquet.contenu(annonce_id, "tout", strict=True)
            images = [(o, gemini.type_image(o)) for _, o in fichiers]
            consigne = ""
            if a.get("consigne_photos"):
                consigne = ("\nCORRECTION DEMANDÉE (une 1re version a été refusée à la vérification) : " + a["consigne_photos"] +
                            " Corrige ce point en priorité, tout en respectant toutes les autres consignes.")
            cout = 0.0
            if a["photo_face"] and (IMAGES / a["photo_face"]).is_file():
                face = (IMAGES / a["photo_face"]).read_bytes()
            else:
                face = moteur.generer_image(a["prompt_face"] + consigne, images, modele)
                cout += moteur.prix(modele)
                enregistrer_photo(annonce_id, "face", face, _ext(face))
            if not a["photo_dos"]:
                dos = moteur.generer_image(a["prompt_dos"] + consigne + SUITE_DOS, images + [(face, gemini.type_image(face))], modele)
                cout += moteur.prix(modele)
                enregistrer_photo(annonce_id, "dos", dos, _ext(dos))
            db.ajouter_cout(cout, f"photos {nom_moteur} annonce {annonce_id}")
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
            champs = {"cout": round((a["cout"] or 0) + cout, 6)}
            if (a["erreur"] or "").startswith("Photos auto"):
                champs["erreur"] = ""
            db.maj("annonces", annonce_id, **champs)
            ESSAIS_PHOTOS.pop(annonce_id, None)
    except Exception as e:  # noqa : jamais bloquant, on retombe sur les photos à la main
        if not isinstance(e, (gemini.ErreurGemini, chatgpt.ErreurChatGPT, RuntimeError, ValueError)):
            log_erreur(f"photos auto {annonce_id}", e)
        ESSAIS_PHOTOS[annonce_id] = ESSAIS_PHOTOS.get(annonce_id, 0) + 1
        garder = ESSAIS_PHOTOS[annonce_id] < MAX_ESSAIS_PHOTOS
        if garder:
            # Souvent passager (trop de demandes, serveur Google ou OpenAI occupé) : nouvel essai dans quelques minutes
            db.maj("annonces", annonce_id, erreur=f"Photos auto ({nom_moteur}) : {e} Nouvel essai tout seul dans quelques minutes."[:400])
        else:
            ESSAIS_PHOTOS.pop(annonce_id, None)
            db.maj("annonces", annonce_id, erreur=f"Photos auto ({nom_moteur}) : {e} Tu peux les faire à la main."[:400])
    finally:
        if not garder:
            db.maj("annonces", annonce_id, photos_attente=0)
        PHOTOS_EN_COURS.discard(annonce_id)


def _ext(octets: bytes) -> str:
    return "png" if octets[:4] == b"\x89PNG" else "webp" if octets[8:12] == b"WEBP" else "jpg"


def refaire_photos(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà envoyée.")
    db.maj("annonces", annonce_id, photo_face="", photo_dos="", photos_en_ligne=[], statut="a_photographier", verif="")


# ---------------------------------------------------------------- 5. Publication

def corps_scalency(a: dict, p: dict, urls: list) -> dict:
    fiche = json.loads(p["donnees"] or "{}")
    corps = {
        "account_id": a["compte_id"], "title": a["titre"], "description": a["description"],
        "price": a["prix"], "catalog_id": a["catalog_id"], "status_id": a["status_id"] or 2,
        "brand_id": 1, "package_size_id": a["package_size_id"] or 1, "photos": urls,
        "sku": sku_de(p), "supplier_link": (fiche.get("lien") or p["lien"])[:500],
    }
    if a["size_id"]:
        corps["size_id"] = a["size_id"]
    couleurs = json.loads(a["color_ids"] or "[]")
    if couleurs:
        corps["color_ids"] = couleurs
    attrs = []
    mat = json.loads(a["material_ids"] or "[]")
    if mat:
        attrs.append({"code": "material", "ids": mat})
    for code, ids in json.loads(a.get("attributs") or "{}").items():
        if ids:
            attrs.append({"code": code, "ids": ids})
    if attrs:
        corps["item_attributes"] = attrs
    return corps


def sku_de(p: dict) -> str:
    prefixe = "TEMU-" if boutique(p.get("lien") or "") == "temu" else "SHEIN-"
    return prefixe + (p.get("sku") or p.get("goods_id") or f"P{p['id']}")


def reparer_taille(a: dict) -> dict:
    """Annonce faite avant la correction (taille « Noir » refusée par Vinted) : on remet une taille du formulaire Vinted."""
    if a["size_id"] or not a.get("taille_requise", 1) or not a["catalog_id"] or not a["titre_base"] \
            or a["statut"] in ("envoi", "en_file", "publiee"):
        return a
    try:
        appliquer_taille(a["id"], a["taille"] or "")
    except Exception as e:  # noqa : jamais bloquant, la vérification dira « taille à choisir »
        log_erreur(f"taille {a['id']}", e)
    return db.q1("SELECT * FROM annonces WHERE id = ?", (a["id"],))


def verifier(a: dict) -> list:
    pb = []
    if not a["titre"] or len(a["titre"]) < 5:
        pb.append("titre manquant")
    if not a["description"] or len(a["description"]) < 5:
        pb.append("description manquante")
    if not a["catalog_id"]:
        pb.append("catégorie à choisir")
    if not a["size_id"] and a.get("taille_requise", 1):
        pb.append("taille à choisir")
    if not a["prix"] or a["prix"] <= 0:
        pb.append("prix manquant")
    if not (a["photo_face"] and a["photo_dos"]):
        pb.append("photos manquantes")
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],))
    if not compte_publiable(c):
        pb.append(f"le compte {c['login'] if c else a['compte_id']} ne peut pas publier ({ETATS_COMPTE.get((c or {}).get('statut') or '', 'indisponible').lower()})")
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    if p and variante_a_choisir(json.loads(p["donnees"] or "{}"), demande_du_produit(p)):
        pb.append("variante achetée à choisir (le prix dépend de la taille / couleur)")
    return pb


def choisir_variante(produit_id: int, nom: str) -> list:
    """Tu choisis la variante achetée : photos, prix, taille et texte se refont sur CETTE variante
    (pour toutes les annonces de ce produit pas encore envoyées)."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    noms = {v["nom"]: v for v in fiche.get("variantes") or []}
    if nom not in noms:
        raise ValueError("Variante inconnue : relis la fiche produit.")
    ancienne = fiche.get("variante_choisie")
    avant = (variante_de(fiche, demande_du_produit(p)) or {}).get("nom")    # celle sur laquelle les annonces ont été faites
    fiche["variante_choisie"] = nom
    fiche.pop("photos_triees", None) if noms[nom].get("image") else None
    db.maj("produits", produit_id, donnees=fiche, taille_demandee=nom[:60], prix_achat_manuel=0, variante_auto_faite="")
    if avant and avant != nom:
        # Autre variante = autre article (taille, nombre de niveaux, modèle) : texte, prix ET photos se refont entièrement
        db.ex("UPDATE annonces SET statut = 'variante', photo_face = '', photo_dos = '', photos_en_ligne = '[]', maj = ? "
              "WHERE produit_id = ? AND statut IN ('a_photographier', 'prete', 'echec')", (time.time(), produit_id))
    # Annonces qui attendaient ce choix : la rédaction démarre maintenant
    en_attente = db.q("SELECT id FROM annonces WHERE produit_id = ? AND statut = 'variante'", (produit_id,))
    if en_attente:
        db.ex("UPDATE annonces SET statut = 'generation', erreur = '', maj = ? WHERE produit_id = ? AND statut = 'variante'",
              (time.time(), produit_id))
        lancer(generer, produit_id)
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    regl = db.reglages()
    taille = taille_de_variante(fiche, nom)
    faites = [a["id"] for a in en_attente]
    for a in db.q("SELECT * FROM annonces WHERE produit_id = ? AND statut IN ('a_photographier', 'prete', 'echec', 'annulee')",
                  (produit_id,)):
        champs = {"erreur": "" if a["erreur"].startswith(("Choisis la variante", "Photos auto")) else a["erreur"],
                  "prix": prix_vente(prix_achat_produit(p), regl)}
        if ancienne != nom and noms[nom].get("image"):
            # Autre variante = autre aspect : les anciennes photos ne montrent plus le bon article
            champs.update(photo_face="", photo_dos="", photos_en_ligne=[], statut="a_photographier")
        db.maj("annonces", a["id"], **champs)
        if a["titre_base"]:
            appliquer_taille(a["id"], taille if any(_norm(t.get("taille")) == _norm(taille) for t in fiche.get("tailles") or [])
                             else a["taille"])
            refaire_prompts(a["id"])
        a = db.q1("SELECT * FROM annonces WHERE id = ?", (a["id"],))
        if a["statut"] == "echec" and not verifier(a):
            db.maj("annonces", a["id"], statut="prete", erreur="")
        if a["statut"] == "a_photographier" and not (a["photo_face"] or a["photo_dos"]) and photos_auto_actives() \
                and a["id"] not in PHOTOS_EN_COURS:
            programmer_photos(a["id"])
        faites.append(a["id"])
    return faites


def choisir_couleur(produit_id: int, lien: str):
    """Autre couleur (Shein : une page par couleur) : on relit la page de cette couleur pour avoir SES photos et SON prix."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if lien not in {c["lien"] for c in fiche.get("couleurs_dispo") or []}:
        raise ValueError("Couleur inconnue.")
    db.maj("produits", produit_id, lien=lien, goods_id=goods_id_de(lien), statut="lecture", erreur="", taille_demandee="",
           prix_achat_manuel=0)
    db.ex("UPDATE annonces SET statut = 'lecture', erreur = '', photo_face = '', photo_dos = '', photos_en_ligne = '[]', maj = ? "
          "WHERE produit_id = ? AND statut IN ('variante', 'a_photographier', 'prete', 'echec', 'annulee')", (time.time(), produit_id))


def changer_type(produit_id: int, type_produit: str):
    """Vêtement / objet / bijou choisi à la main : les consignes photo (et le fond du compte utilisé) suivent."""
    if type_produit not in TYPES:
        raise ValueError("Type inconnu.")
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    analyse = json.loads(p["analyse"] or "{}")
    analyse["type"] = type_produit
    if type_produit == "objet" and not analyse.get("fond_compte_manuel"):
        analyse["fond_compte"] = True
    if type_produit == "bijou":
        analyse["famille"] = "bijou_accessoire"
        if analyse.get("presentation") == "objet_seul":
            analyse["presentation"] = "femme_du_compte"
    elif type_produit == "vetement" and analyse.get("presentation") == "objet_seul":
        analyse["presentation"] = "femme_du_compte"
        if type_auto(analyse.get("famille")) != "vetement":
            analyse["famille"] = "vetement"
    elif type_produit == "objet" and analyse.get("presentation") == "femme_du_compte":
        analyse["presentation"] = "objet_seul"
    db.maj("produits", produit_id, type_produit=type_produit, type_manuel=1, analyse=analyse)
    for a in db.q("SELECT id, photo_face, photo_dos FROM annonces WHERE produit_id = ? AND titre_base != '' "
                  "AND statut IN ('a_photographier', 'prete', 'echec', 'annulee')", (produit_id,)):
        refaire_prompts(a["id"])


def changer_prix_achat(produit_id: int, prix: float):
    """Prix d'achat corrigé à la main (si la boutique n'a pas donné le prix de la variante) : le prix de vente suit."""
    if not 0 <= prix <= 2000:
        raise ValueError("Prix d'achat invalide.")
    db.maj("produits", produit_id, prix_achat_manuel=round(prix, 2))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    regl = db.reglages()
    for a in db.q("SELECT id FROM annonces WHERE produit_id = ? AND statut IN (%s)" % ", ".join("?" * len(STATUTS_PRIX_MODIFIABLE)),
                  (produit_id, *STATUTS_PRIX_MODIFIABLE)):
        db.maj("annonces", a["id"], prix=prix_vente(prix_achat_produit(p), regl), prix_manuel=0)


STATUTS_PRIX_MODIFIABLE = ('a_photographier', 'prete', 'echec', 'annulee', 'bloquee')


def recalculer_prix() -> int:
    """Applique la règle de prix actuelle aux annonces pas encore envoyées à Scalency.
    Les annonces déjà en ligne gardent leur prix (on ne touche pas à Vinted sans qu'Ethan le demande),
    et un prix tapé à la main n'est pas écrasé."""
    regl = db.reglages()
    n = 0
    for a in db.q("SELECT a.id, a.prix, a.produit_id FROM annonces a WHERE a.prix_manuel = 0 AND a.statut IN (%s)"
                  % ", ".join("?" * len(STATUTS_PRIX_MODIFIABLE)), STATUTS_PRIX_MODIFIABLE):
        p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
        if not p:
            continue
        nouveau = prix_vente(prix_achat_produit(p), regl)
        if abs((a["prix"] or 0) - nouveau) > 0.004:
            db.maj("annonces", a["id"], prix=nouveau)
            n += 1
    return n


def recalculer_prix_si_migration():
    """Une seule fois après la mise à jour « x3 après négociation »."""
    if db.reglage("migration_prix_x3") == "a_recalculer":
        try:
            recalculer_prix()
        finally:
            db.set_reglage("migration_prix_x3", "1")


def changer_compte(annonce_id: int, compte_id: str):
    """Déplace une annonce pas encore en ligne vers un autre compte (ex : son compte a été bloqué)."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not a or a["statut"] in ("envoi", "en_file", "publiee", "lecture", "generation"):
        raise ValueError("Cette annonce ne peut pas changer de compte maintenant.")
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (compte_id,))
    if not compte_publiable(c):
        raise ValueError("Ce compte ne peut pas publier en ce moment.")
    if db.q1("SELECT id FROM annonces WHERE produit_id = ? AND compte_id = ? AND id != ?", (a["produit_id"], compte_id, annonce_id)):
        raise ValueError("Ce produit a déjà une annonce sur ce compte.")
    statut = "variante" if a["statut"] == "variante" else ("a_photographier" if a["titre_base"] else "generation")
    db.maj("annonces", annonce_id, compte_id=compte_id, statut=statut, erreur="", photo_face="", photo_dos="",
           photos_en_ligne=[], job_id=None, job_statut="", job_info="", essai="")
    if a["titre_base"]:
        refaire_prompts(annonce_id)
        if photos_auto_actives() and annonce_id not in PHOTOS_EN_COURS:
            programmer_photos(annonce_id)
    elif statut == "generation":
        lancer(generer, a["produit_id"], [annonce_id])


def supprimer_produit(produit_id: int) -> dict:
    """Supprime un produit et toutes ses annonces de la liste (rien n'est supprimé sur Vinted).
    Les annonces en file Scalency sont d'abord retirées de la file."""
    gardes = 0
    for a in db.q("SELECT * FROM annonces WHERE produit_id = ?", (produit_id,)):
        if a["statut"] == "envoi":
            gardes += 1
            continue
        if a["statut"] == "en_file" and a["job_id"]:
            try:
                scalency.annuler(a["job_id"])
            except scalency.ErreurScalency:
                gardes += 1
                continue
        db.ex("DELETE FROM annonces WHERE id = ?", (a["id"],))
    if not db.q1("SELECT id FROM annonces WHERE produit_id = ?", (produit_id,)):
        db.ex("DELETE FROM produits WHERE id = ?", (produit_id,))
    return {"gardes": gardes}


# ---------------------------------------------------------------- État réel des comptes (Scalency)

ETATS_COMPTE = {
    "ok": "Actif",
    "pause": "En pause",
    "eteint": "Agent éteint",
    "bloque": "Bloqué",
    "non_relie": "Non relié",
}


def etat_compte(c: dict):
    """D'après GET /accounts de Scalency -> (statut, explication).
    Un compte banni par Vinted a TOUTES ses actions arrêtées dans Scalency (paused_actions contient tout)."""
    if not c.get("linked"):
        return "non_relie", "Pas relié à Scalency Plugin : il ne peut pas publier."
    ag = c.get("agent") or {}
    pa = set(ag.get("paused_actions") or [])
    if "publish_item" in pa and len(pa) >= 10:
        return "bloque", "Compte bloqué ou suspendu : Scalency a arrêté toutes ses actions (souvent un bannissement Vinted)."
    if not ag.get("active"):
        return "eteint", "L'agent Scalency est éteint pour ce compte : allume-le dans Scalency pour publier."
    if ag.get("paused") or ag.get("publication_pause") or "publish_item" in pa:
        jusqua = ag.get("paused_until") or ""
        return "pause", "Publication en pause dans Scalency" + (f" jusqu'au {jusqua[:16].replace('T', ' ')}" if jusqua else "") + "."
    profils = ag.get("profiles") or []
    if profils and not any(x.get("online") for x in profils):
        return "ok", "Actif, mais le navigateur Scalency est fermé : les annonces partiront quand il sera ouvert."
    return "ok", "Actif : on peut publier."


def synchroniser_comptes() -> int:
    """Relit les comptes dans Scalency, met à jour leur état réel et libère les annonces coincées sur un compte bloqué."""
    liste = scalency.comptes()
    now = time.time()
    for c in liste:
        statut, detail = etat_compte(c)
        db.ex("INSERT INTO comptes(id, login, relie, statut, statut_detail, statut_maj) VALUES (?, ?, ?, ?, ?, ?) "
              "ON CONFLICT(id) DO UPDATE SET login = excluded.login, relie = excluded.relie, statut = excluded.statut, "
              "statut_detail = excluded.statut_detail, statut_maj = excluded.statut_maj",
              (c["id"], c.get("login") or c["id"], 1 if c.get("linked") else 0, statut, detail, now))
    vus = {c["id"] for c in liste}
    for c in db.q("SELECT id FROM comptes"):
        if c["id"] not in vus:      # supprimé de Scalency
            db.ex("UPDATE comptes SET relie = 0, statut = 'non_relie', statut_detail = ?, statut_maj = ? WHERE id = ?",
                  ("N'existe plus dans Scalency.", now, c["id"]))
    liberer_comptes_bloques()
    return len(liste)


def liberer_comptes_bloques() -> int:
    """Annonces en file (ou pas encore envoyées) sur un compte bloqué : elles ne partiront jamais.
    On les retire de la file Scalency et on les marque « Compte indisponible » (à déplacer vers un autre compte ou supprimer)."""
    n = 0
    for a in db.q("SELECT a.*, c.login FROM annonces a JOIN comptes c ON c.id = a.compte_id "
                  "WHERE c.statut IN ('bloque', 'non_relie') "
                  "AND a.statut IN ('en_file', 'variante', 'a_photographier', 'prete', 'echec', 'annulee')"):
        if a["statut"] == "en_file" and a["job_id"]:
            try:
                scalency.annuler(a["job_id"])
            except scalency.ErreurScalency:
                pass       # la demande ne partira de toute façon jamais : on la sort quand même de la liste « en file »
        db.maj("annonces", a["id"], statut="bloquee", job_statut="cancelled" if a["statut"] == "en_file" else a["job_statut"],
               erreur=f"Le compte {a['login']} est bloqué : cette annonce ne sera jamais publiée dessus. "
                      "Déplace-la vers un autre compte ou supprime-la.")
        n += 1
    return n


# ---------------------------------------------------------------- Tableau de bord du jour

def _debut_jour(t: float) -> float:
    return time.mktime(time.localtime(t)[:3] + (0, 0, 0, 0, 0, -1))


def chiffres_jour(debut: float, fin: float) -> dict:
    n = lambda sql: db.q1(sql, (debut, fin))["n"]
    eur = float(db.reglage("eur_par_usd") or 0.92)
    jour_txt = time.strftime("%Y-%m-%d", time.localtime(debut))
    return {
        "ajoutes": n("SELECT COUNT(*) AS n FROM produits WHERE cree >= ? AND cree < ?"),
        "envoyees": n("SELECT COUNT(*) AS n FROM annonces WHERE envoyee_le >= ? AND envoyee_le < ?"),
        "publiees": n("SELECT COUNT(*) AS n FROM annonces WHERE publiee_le >= ? AND publiee_le < ?"),
        "photos": n("SELECT COUNT(*) AS n FROM journal WHERE quoi IN ('photo', 'photo_main') AND quand >= ? AND quand < ?"),
        "actions": n("SELECT COUNT(*) AS n FROM journal WHERE qui != 'auto' AND quand >= ? AND quand < ?"),
        "echecs": n("SELECT COUNT(*) AS n FROM journal WHERE quoi IN ('echec', 'bloquee') AND quand >= ? AND quand < ?"),
        "valeur": round(db.q1("SELECT COALESCE(SUM(prix), 0) AS v FROM annonces WHERE envoyee_le >= ? AND envoyee_le < ?",
                              (debut, fin))["v"], 2),
        "cout_ia": round(db.q1("SELECT COALESCE(SUM(usd), 0) AS s FROM couts WHERE jour = ?", (jour_txt,))["s"] * eur, 2),
    }


def tableau_de_bord(jour: str = "", nb_jours: int = 30) -> dict:
    """Tableau de bord : chiffres du jour choisi (aujourd'hui par défaut), comparaison avec la veille,
    courbe des derniers jours et journal détaillé de ce qui s'est passé ce jour-là (et qui l'a fait)."""
    aujourdhui = _debut_jour(time.time())
    try:
        debut = time.mktime(time.strptime(jour, "%Y-%m-%d")) if jour else aujourdhui
    except ValueError:
        debut = aujourdhui
    debut = min(debut, aujourdhui)
    fin = _debut_jour(debut + 36 * 3600)          # minuit suivant (36 h : sûr même au changement d'heure)
    veille = _debut_jour(debut - 12 * 3600)
    compte_st = lambda st: db.q1(f"SELECT COUNT(*) AS n FROM annonces WHERE statut = ? AND {SQL_ANNONCE_VISIBLE}", (st,))["n"]
    # Courbe : un point par jour, du plus ancien à aujourd'hui
    serie, d = [], aujourdhui
    for _ in range(max(7, min(int(nb_jours or 30), 90))):
        f = _debut_jour(d + 36 * 3600)
        c = chiffres_jour(d, f)
        serie.append({"jour": time.strftime("%Y-%m-%d", time.localtime(d)), "envoyees": c["envoyees"],
                      "publiees": c["publiees"], "ajoutes": c["ajoutes"], "photos": c["photos"]})
        d = _debut_jour(d - 12 * 3600)
    serie.reverse()
    # Journal du jour choisi
    journal = []
    for e in db.q("SELECT j.*, a.titre, a.prix, a.compte_id, c.login, p.donnees, p.lien, "
                  "COALESCE(j.produit_id, a.produit_id) AS pid FROM journal j "
                  "LEFT JOIN annonces a ON a.id = j.annonce_id LEFT JOIN comptes c ON c.id = a.compte_id "
                  "LEFT JOIN produits p ON p.id = COALESCE(j.produit_id, a.produit_id) "
                  "WHERE j.quand >= ? AND j.quand < ? ORDER BY j.quand DESC LIMIT 400", (debut, fin)):
        fiche = json.loads(e.pop("donnees") or "{}")
        e["titre"] = e["titre"] or fiche.get("titre") or ""
        e["image"] = image_principale(fiche) if fiche else ""
        journal.append(e)
    # Annonces du jour (avant le journal, l'historique ne contenait que ça)
    activite = []
    for a in db.q("SELECT a.id, a.statut, a.titre, a.prix, a.maj, a.erreur, a.compte_id, c.login, p.donnees FROM annonces a "
                  "LEFT JOIN comptes c ON c.id = a.compte_id LEFT JOIN produits p ON p.id = a.produit_id "
                  "WHERE a.maj >= ? AND a.maj < ? ORDER BY a.maj DESC LIMIT 60", (debut, fin)):
        fiche = json.loads(a.pop("donnees") or "{}")
        a["titre"] = a["titre"] or fiche.get("titre") or ""
        a["image"] = image_principale(fiche) if fiche else ""
        activite.append(a)
    # Qui a travaillé ce jour-là : première et dernière action sur le site
    equipe = db.q("SELECT qui, distance, COUNT(*) AS n, MIN(quand) AS debut, MAX(quand) AS fin FROM journal "
                  "WHERE qui != 'auto' AND quand >= ? AND quand < ? GROUP BY qui, distance", (debut, fin))
    par_compte = db.q("SELECT c.id, c.login, c.statut, "
                      "SUM(CASE WHEN a.statut = 'publiee' THEN 1 ELSE 0 END) AS publiees, "
                      "SUM(CASE WHEN a.statut = 'en_file' THEN 1 ELSE 0 END) AS en_file, "
                      "SUM(CASE WHEN a.statut IN ('a_photographier', 'prete', 'variante') THEN 1 ELSE 0 END) AS a_faire "
                      "FROM comptes c LEFT JOIN annonces a ON a.compte_id = c.id WHERE c.relie = 1 "
                      "AND COALESCE(c.statut, '') NOT IN ('bloque', 'non_relie') "
                      "GROUP BY c.id ORDER BY c.login")
    return {
        "date": time.strftime("%Y-%m-%d", time.localtime(debut)), "aujourdhui": debut == aujourdhui,
        "jour": chiffres_jour(debut, fin), "veille": chiffres_jour(veille, debut),
        "serie": serie, "journal": journal, "equipe": equipe,
        "a_faire": {"variante": compte_st("variante"), "a_photographier": compte_st("a_photographier"),
                    "prete": compte_st("prete"), "echec": compte_st("echec"), "bloquee": compte_st("bloquee"),
                    "en_file": compte_st("en_file")},
        "activite": activite, "comptes": par_compte,
    }


def doublon(a: dict, p: dict, cache: dict):
    """Vrai si cet article est déjà en ligne ou en file sur ce compte."""
    sku = sku_de(p)
    autres = db.q("SELECT a.id FROM annonces a JOIN produits p ON p.id = a.produit_id WHERE a.compte_id = ? AND a.id != ? "
                  "AND a.statut IN ('envoi', 'en_file', 'publiee') AND (p.sku = ? OR (p.goods_id != '' AND p.goods_id = ?))",
                  (a["compte_id"], a["id"], p["sku"] or "-", p["goods_id"] or "-"))
    if autres:
        return f"déjà envoyé sur ce compte (annonce n°{autres[0]['id']})"
    cle = a["compte_id"]
    if cle not in cache:
        skus = set()
        for it in scalency.annonces_du_compte(cle):
            if it.get("sku"):
                skus.add(it["sku"])
        for j in scalency.demandes_actives(cle):
            s = (j.get("refs") or {}).get("sku")
            if s:
                skus.add(s)
        cache[cle] = skus
    if sku in cache[cle]:
        return "déjà en ligne ou en file sur ce compte (vérifié dans Scalency)"
    return ""


def urls_photos(a: dict) -> list:
    deja = json.loads(a["photos_en_ligne"] or "[]")
    if len(deja) == 2:
        return deja
    urls = []
    for vue in ("face", "dos"):
        nom = a[f"photo_{vue}"]
        contenu = (IMAGES / nom).read_bytes()
        urls.append(photos.envoyer(contenu, nom.rsplit(".", 1)[-1], f"annonce{a['id']}-{vue}"))
    db.maj("annonces", a["id"], photos_en_ligne=urls)
    return urls


def essai(annonce_id: int) -> str:
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    a = reparer_taille(a)
    pb = verifier(a)
    if pb:
        raise ValueError("À compléter : " + ", ".join(pb))
    urls = urls_photos(a)
    r = scalency.publier(corps_scalency(a, p, urls), essai=True)
    if r.get("would_queue") is False:
        msg = "Essai : Scalency ne la mettrait pas en file. " + (r.get("reason") or "")
    else:
        msg = "Essai réussi : Scalency accepte l'annonce. " + (r.get("reason") or "")
    db.maj("annonces", annonce_id, essai=msg.strip())
    return msg.strip()


def publier_plusieurs(ids: list, ignorer_doublon=False):
    """Publie une liste d'annonces, étalées dans le temps par compte."""
    with _verrou_pub:
        cache = {}
        regl = db.reglages()
        try:
            espace = max(0, float(regl.get("espacement_min") or 0))
        except ValueError:
            espace = 20
        bilan = {"ok": 0, "refus": 0}
        for i in ids:
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (i,))
            if not a or a["statut"] not in ("prete", "echec", "a_photographier", "annulee", "bloquee"):
                continue
            p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
            a = reparer_taille(a)
            pb = verifier(a)
            if not pb and attend_verification(a):
                if a["erreur"] != ATTENTE_VERIF:
                    db.maj("annonces", i, erreur=ATTENTE_VERIF)
                bilan["refus"] += 1
                continue
            if pb:
                db.maj("annonces", i, statut="echec" if a["statut"] not in ("a_photographier", "bloquee") else a["statut"],
                       erreur="À compléter : " + ", ".join(pb))
                bilan["refus"] += 1
                continue
            db.maj("annonces", i, statut="envoi", erreur="")
            try:
                if not ignorer_doublon:
                    d = doublon(a, p, cache)
                    if d:
                        db.maj("annonces", i, statut="echec", erreur="Doublon bloqué : " + d)
                        bilan["refus"] += 1
                        continue
                urls = urls_photos(a)
                corps = corps_scalency(a, p, urls)
                compte = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],)) or {}
                now = time.time()
                depart = max(now, compte.get("prochain_creneau") or 0)
                delai = int(round((depart - now) / 60))
                if delai > 0:
                    corps["delay_minutes"] = delai
                r = scalency.publier(corps)
                job = r.get("job") or {}
                db.maj("annonces", i, statut="en_file", job_id=job.get("id"), job_statut=job.get("status", "queued"),
                       job_info=job.get("reason") or job.get("status_label") or "En file")
                if compte:
                    db.ex("UPDATE comptes SET prochain_creneau = ? WHERE id = ?", (depart + espace * 60, a["compte_id"]))
                cache.setdefault(a["compte_id"], set()).add(corps["sku"])
                bilan["ok"] += 1
            except (scalency.ErreurScalency, photos.ErreurPhotos) as e:
                db.maj("annonces", i, statut="echec", erreur=str(e))
                bilan["refus"] += 1
            except Exception as e:  # noqa
                log_erreur("publication", e)
                db.maj("annonces", i, statut="echec", erreur=f"Erreur inattendue : {e}")
                bilan["refus"] += 1
        return bilan


def annuler(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["job_id"] and a["statut"] == "en_file":
        scalency.annuler(a["job_id"])
    db.maj("annonces", annonce_id, statut="annulee", job_statut="cancelled", job_info="Annulée")


def retirer_de_vinted(annonce_id: int) -> str:
    """Supprime l'annonce publiée sur Vinted (demande mise en file chez Scalency)."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["statut"] != "publiee":
        raise ValueError("Cette annonce n'est pas en ligne sur Vinted.")
    if not a["vinted_id"]:
        raise ValueError("Numéro de l'annonce Vinted inconnu : supprime-la directement dans Scalency ou sur Vinted.")
    r = scalency.supprimer_item(a["vinted_id"])
    if r.get("status") == "already_deleted":
        info = "Annonce déjà supprimée sur Vinted."
    else:
        info = "Suppression sur Vinted demandée : Scalency la fait dans quelques minutes."
    db.maj("annonces", annonce_id, statut="annulee", job_statut="deleted", job_info=info, essai="")
    return info


def changer_prix_vinted(annonce_id: int, prix: float) -> str:
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["statut"] != "publiee" or not a["vinted_id"]:
        raise ValueError("Cette annonce n'est pas en ligne sur Vinted.")
    if not 1 <= prix <= 5000:
        raise ValueError("Le prix doit être entre 1 et 5000 €.")
    scalency.changer_prix(a["vinted_id"], prix, a["compte_id"])
    info = f"Nouveau prix {prix:.2f} € envoyé à Vinted (sans republier) : Scalency le change dans quelques minutes.".replace(".", ",", 1)
    db.maj("annonces", annonce_id, prix=round(prix, 2), job_info=info)
    return info


# ---------------------------------------------------------------- 6. Suivi des demandes Scalency

EN_COURS = {"queued", "waiting", "planned", "sent", "running", "retry", "maybe", "verify"}


def suivre_une_fois():
    en_file = db.q("SELECT id, job_id FROM annonces WHERE statut = 'en_file' AND job_id IS NOT NULL")
    if not en_file:
        return 0
    par_job = {a["job_id"]: a["id"] for a in en_file}
    ids = list(par_job)
    for k in range(0, len(ids), 100):
        for j in scalency.lire_demandes(ids[k:k + 100]):
            aid = par_job.get(j.get("id"))
            if not aid:
                continue
            st = j.get("status", "")
            info = j.get("reason") or j.get("status_label") or st
            if st == "done":
                db.maj("annonces", aid, statut="publiee", job_statut=st, job_info=j.get("status_label") or "Publiée",
                       vinted_id=str(j.get("new_item_id") or j.get("item_id") or ""))
            elif st == "failed":
                db.maj("annonces", aid, statut="echec", job_statut=st, job_info=info, erreur="Scalency : " + str(info))
            elif st in ("cancelled", "skipped", "draft_orphaned"):
                db.maj("annonces", aid, statut="annulee", job_statut=st, job_info=info)
            else:
                db.maj("annonces", aid, job_statut=st, job_info=info)
    return len(ids)


def boucle_suivi(stop: threading.Event, intervalle=90):
    tour = 0
    while not stop.wait(intervalle):
        tour += 1
        if tour % 3 == 0:          # toutes les ~4 minutes : photos API à reprendre (échec passager)
            try:
                relancer_photos_en_attente()
            except Exception as e:  # noqa
                log_erreur("reprise des photos", e)
        try:
            suivre_une_fois()
        except scalency.ErreurScalency:
            pass
        except Exception as e:  # noqa
            log_erreur("suivi", e)


def reparer_tailles_en_attente():
    """Au démarrage (donc juste après une mise à jour) : les annonces pas encore envoyées qui n'ont pas de taille
    Vinted valide la reçoivent tout de suite, et l'ancien message « taille à choisir » disparaît s'il n'a plus lieu d'être."""
    for a in db.q("SELECT * FROM annonces WHERE (size_id IS NULL OR size_id = 0) "
                  "AND statut IN ('a_photographier', 'prete', 'echec', 'annulee', 'bloquee')"):
        a = reparer_taille(a)
        if a["statut"] == "echec" and (a["erreur"] or "").startswith("À compléter") and not verifier(a):
            db.maj("annonces", a["id"], statut="prete", erreur="")
        elif a["statut"] == "echec" and (a["erreur"] or "").startswith("À compléter"):
            db.maj("annonces", a["id"], erreur="À compléter : " + ", ".join(verifier(a)))


def reprendre_au_demarrage():
    """Si le site a été fermé pendant une rédaction, on la relance."""
    lancer(reparer_tailles_en_attente)
    for p in db.q("SELECT DISTINCT produit_id FROM annonces WHERE statut = 'generation'"):
        lancer(generer, p["produit_id"])
    lancer(relancer_photos_en_attente)          # photos API coupées par le redémarrage : elles reprennent
    db.ex("UPDATE annonces SET statut = 'echec', erreur = 'Envoi interrompu (site fermé) : relance la publication.' WHERE statut = 'envoi'")
