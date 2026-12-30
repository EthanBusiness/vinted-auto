"""Le circuit complet : lien Shein ou Temu -> fiche -> annonce + prompts -> photos -> publication Scalency."""
import json
import random
import re
import threading
import time
import traceback
import urllib.parse
from datetime import datetime

from . import chauffage, db, ia, photos, postes, scalency
from .config import IMAGES
from .vinted import (choisir_taille, couleurs_ids, lire_prix, matieres_ids, prix_vente, taille_lettre, taille_par_defaut)

# Étapes d'une annonce (affichées dans le site)
ETAPES = {
    "lecture": "Lecture de la fiche…",
    "variante": "Variante à choisir",
    "generation": "Rédaction…",
    "a_photographier": "À photographier",
    "prete": "Prête à publier",
    "programmee": "En attente (chauffage)",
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


def lien_temu(gid: str) -> str:
    """La fiche Temu d'un article dont on ne connaît que le numéro."""
    return f"https://www.temu.com/fr/goods.html?goods_id={gid}"


def lien_propre(lien: str) -> str:
    if boutique(lien) == "shein":
        lien = lien_shein_reel(lien)
    if boutique(lien) == "temu":
        # Les liens Temu partagés traînent des dizaines de paramètres de suivi : seul le chemin compte,
        # sauf pour les liens courts sans « -g-…html » où l'identifiant est dans goods_id=…
        gid = goods_id_de(lien)
        propre = lien.split("#")[0].split("?")[0]
        # Lien d'un Temu d'un autre pays (/us-fr/, /ch-fr/, ou sans pays) : la fiche française, en euros (vérifié le 2026-12-30)
        propre = re.sub(r"(?i)^https?://(?:www\.)?temu\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(?=[^/]*-g-\d{6,}\.html|goods\.html)", "https://www.temu.com/fr/", propre)
        params = []
        if gid and gid not in propre:
            params.append("goods_id=" + gid)
        sku = re.search(r"[?&]sku_id=(\d+)", lien)     # la déclinaison choisie (taille / couleur) : on la garde
        if sku:
            params.append("sku_id=" + sku.group(1))
        return propre + ("?" + "&".join(params) if params else "")
    return lien.split("#")[0].split("?")[0] if "shein." in lien else lien


def charge_comptes() -> dict:
    """Nombre d'annonces faites ces 7 derniers jours (ou encore en cours) par compte : les moins chargés sont proposés en premier."""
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


# Décision d'Ethan (2026-12-23) : le logiciel ne choisit jamais le compte à la place de la personne
AUCUN_COMPTE = "Choisis au moins un compte Vinted."


def importer(texte, comptes: list, tailles=None, type_produit: str = "", variante_auto: bool = False):
    """texte = « lien [taille] » par ligne ; tailles = liste optionnelle (une par lien, choisie dans le site).
    variante_auto : produit à plusieurs variantes sans variante précisée -> choisie toute seule (ajout en masse)."""
    lignes = analyser_lignes(texte)
    if not lignes:
        raise ValueError("Aucun lien trouvé. Colle un lien Shein ou Temu par ligne.")
    if not comptes:
        raise ValueError(AUCUN_COMPTE)
    comptes = comptes_publiables(comptes)
    if not all(boutique(l) for l, _ in lignes):
        raise ValueError("Seuls les liens Shein et Temu sont acceptés (un par ligne).")
    for l, _ in lignes:
        if re.search(r"/risk/|bgn_verification", lien_propre(l)):
            raise ValueError("Ce lien est celui de la page « vérification » de Shein, pas celui d'un article : "
                             "ouvre l'article sur Shein et copie son lien (il contient « -p- » suivi de chiffres).")
    tailles = list(tailles or [])
    ids = []
    now = time.time()
    for i, (lien, taille) in enumerate(lignes):
        if i < len(tailles) and str(tailles[i] or "").strip():
            taille = str(tailles[i]).strip()[:20]
        manuel = type_produit in TYPES
        pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, type_produit, type_manuel, ajoute_par, "
                    "variante_auto, pc, cree, maj) VALUES (?, ?, ?, 'lecture', ?, ?, ?, ?, ?, ?, ?)",
                    (lien_propre(lien), goods_id_de(lien_propre(lien)), taille, type_produit if manuel else "", 1 if manuel else 0,
                     db.qui_actuel()[0], 1 if variante_auto else 0, db.pc_actuel(), now, now))
        for n, c in enumerate(comptes):
            db.ex("INSERT INTO annonces(produit_id, compte_id, statut, variation, cree, maj) VALUES (?, ?, 'lecture', ?, ?, ?)",
                  (pid, c, n, now, now))
        ids.append({"id": pid, "lien": lien, "comptes": len(comptes)})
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


def produits_a_lire(pc=""):
    """Fiches à lire par l'extension de ce PC. Chaque fiche n'est donnée qu'à une extension à la fois (3 minutes pour la lire)."""
    maintenant = time.time()
    LECTEUR["vu"] = maintenant
    res = []
    with _verrou_distrib:
        for p in db.q("SELECT id, lien, pc FROM produits WHERE statut = 'lecture' ORDER BY id"):
            # 5 fiches à la fois par extension : avec 100 liens collés d'un coup, chaque fiche est lue dans ses
            # 3 minutes, et un 2e Chrome allumé (autre PC) ne relit pas les mêmes en double
            if len(res) >= 5:
                break
            if not postes.fiche_pour(p.pop("pc") or "", pc):
                continue
            if maintenant - _DISTRIBUES.get(p["id"], 0) > 180:
                _DISTRIBUES[p["id"]] = maintenant
                res.append(p)
    return res


def lecture_ailleurs(pc: str) -> bool:
    """Un autre PC lit en ce moment des fiches lancées par Ethan : les tâches automatiques attendent (Shein bloque quand on va trop vite)."""
    return any(r["pc"] != pc and postes.present(r["pc"]) for r in db.q("SELECT DISTINCT pc FROM produits WHERE statut = 'lecture' AND pc <> ''"))


SQL_BLOQUE_VERIF = "statut = 'erreur' AND (erreur LIKE '%vérification%' OR erreur LIKE '%connecte%')"


def etat_preparation() -> dict:
    """Où en est le travail fait en arrière-plan, du lien collé jusqu'à la vérification (voyant « Lecteur Shein »)."""
    vu = LECTEUR["vu"]
    age = int(time.time() - vu) if vu else None
    a_lire = db.q1("SELECT COUNT(*) AS n FROM produits WHERE statut = 'lecture'")["n"]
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

MAX_VARIANTE = 160          # Temu : « Multicolore, 8 modes d'éclairage / Lot de 3, 630 LED » ; coupé, deux variantes auraient le même nom
MAX_PHOTOS_FICHE = 30        # toutes les photos de la page Shein : Ethan choisit celles qui montrent le vrai article
MAX_PHOTOS_CHOISIES = 12     # Gemini accepte 14 images : le fond du compte et la photo 1 s'y ajoutent


def _entier(v):
    t = str(v if v is not None else "").strip()
    return int(t) if t.isdigit() and len(t) < 10 else None


def nettoyer_fiche(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("Fiche illisible.")
    s = lambda v, n=500: str(v or "")[:n]
    images = [s(u, 400) for u in (d.get("images") or []) if str(u).startswith("https://")][:MAX_PHOTOS_FICHE]
    tailles = []
    for t in (d.get("tailles") or [])[:30]:
        if isinstance(t, dict):
            tailles.append({"taille": s(t.get("taille"), 30),
                            "mesures": {s(k, 40): s(v, 40) for k, v in (t.get("mesures") or {}).items()}})
    fiche = {
        "lien": s(d.get("lien"), 600), "goods_id": s(d.get("goods_id"), 30), "sku": s(d.get("sku"), 60),
        "titre": s(d.get("titre"), 300), "couleur": s(d.get("couleur"), 80), "categorie": s(d.get("categorie"), 200),
        "cat_id": re.sub(r"\D", "", s(d.get("cat_id"), 20)),
        "prix": lire_prix(d.get("prix")), "prix_texte": s(d.get("prix"), 40),
        "images": images, "attributs": [s(a, 200) for a in (d.get("attributs") or [])][:60],
        "tailles": tailles, "taille_choisie": s(d.get("taille_choisie"), 30),
        "nb_photos_couleur": d.get("nb_photos_couleur") if isinstance(d.get("nb_photos_couleur"), int) else None,
        "description": s(d.get("description"), 3000),
        # Extension 3.16 : note sur 5, nombre d'avis et de ventes (None = la page ne le dit pas ; Shein ne donne jamais ses ventes)
        "note": lire_prix(d.get("note")), "nb_avis": _entier(d.get("nb_avis")), "ventes": _entier(d.get("ventes")),
    }
    variantes, vus = [], set()
    long_nom = MAX_VARIANTE if boutique(str(d.get("lien") or "")) == "temu" else 60
    for v in (d.get("variantes") or [])[:200]:           # Temu : couleurs × tailles
        if isinstance(v, dict) and str(v.get("nom") or "").strip() and str(v.get("nom")).strip() not in vus:
            nom = s(v.get("nom"), long_nom).strip()
            vus.add(nom)
            stock = str(v.get("stock") if v.get("stock") is not None else "").strip()
            image = s(v.get("image"), 400)
            variantes.append({"nom": nom, "prix": lire_prix(v.get("prix")),
                              "stock": int(stock) if stock.isdigit() else None, "id": s(v.get("id"), 40),
                              "image": image if image.startswith("https://") else "",
                              "images": [s(u, 400) for u in (v.get("images") or [])[:8] if str(u).startswith("https://")],
                              "mesures": s(v.get("mesures"), 300).strip()})
    fiche["variantes"] = variantes
    choisie = s(d.get("variante_choisie"), long_nom).strip()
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


# ---------------------------------------------------------------- Photos du site choisies à la main
# Les premières photos d'une fiche Shein sont parfois faites par IA et ne ressemblent pas à l'article reçu (litiges Vinted).
# Ethan choisit donc celles sur lesquelles l'IA s'appuie : fiche["photos_choisies"]. Rien de choisi = tri automatique.

def photos_du_site(fiche: dict) -> list:
    """Toutes les photos de la fiche, y compris celles propres à chaque variante : [{"url", "variantes": [noms]}]."""
    noms, urls = {}, []
    for v in fiche.get("variantes") or []:
        for u in [v.get("image")] + (v.get("images") or []):
            if u and v["nom"] not in noms.setdefault(u, []):
                noms[u].append(v["nom"])
    for u in (fiche.get("images") or []) + list(noms):
        if u and u not in urls:
            urls.append(u)
    return [{"url": u, "variantes": noms.get(u, [])} for u in urls]


def photos_valides(fiche: dict, photos_voulues) -> list:
    """Les photos demandées, seulement si elles sont bien sur la fiche, sans doublon."""
    from . import avis
    connues = {x["url"] for x in photos_du_site(fiche)} | avis.urls(fiche)
    choix = [u for u in dict.fromkeys(str(x) for x in photos_voulues or []) if u in connues]
    if len(choix) > MAX_PHOTOS_CHOISIES:
        raise ValueError(f"Choisis {MAX_PHOTOS_CHOISIES} photos au plus : l'IA n'en accepte pas davantage.")
    return choix


def poser_photos(fiche: dict, photos_voulues):
    choix = photos_valides(fiche, photos_voulues)
    if choix:
        fiche["photos_choisies"] = choix
    else:
        fiche.pop("photos_choisies", None)


def choisir_photos(produit_id: int, photos_voulues: list):
    """Photos du site sur lesquelles l'IA s'appuie pour cet article (liste vide = tri automatique)."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    avant = fiche.get("photos_choisies")
    poser_photos(fiche, photos_voulues)
    if fiche.get("photos_choisies") != avant:
        fiche.pop("verdict_avis", None)
    # Ethan choisit lui-même : un choix automatique encore en attente ne passera pas par-dessus
    db.maj("produits", produit_id, donnees=fiche, **({"choix_auto": ""} if p.get("choix_auto") in ("avis", "pret") else {}))
    for a in db.q("SELECT id FROM annonces WHERE produit_id = ? AND titre_base != '' "
                  "AND statut NOT IN ('envoi', 'en_file', 'publiee')", (produit_id,)):
        refaire_prompts(a["id"])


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
        for x in v["nom"].split(" / "):                       # Temu : « Kaki / M »
            if _norm(x) in tailles:
                return tailles[_norm(x)]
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


def retenir_categorie(goods_id: str, cat_id: str, nom: str):
    """Catégorie Shein lue sur une fiche : gardée par article, pour ouvrir la même catégorie depuis Best-sellers."""
    if goods_id and cat_id:
        db.ex("INSERT INTO categories_shein(goods_id, cat_id, nom, quand) VALUES (?, ?, ?, ?) ON CONFLICT(goods_id) DO UPDATE SET "
              "cat_id = excluded.cat_id, nom = excluded.nom, quand = excluded.quand", (goods_id, cat_id, nom, time.time()))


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
    retenir_categorie(fiche["goods_id"], fiche["cat_id"], fiche["categorie"])
    ancienne = json.loads(p["donnees"] or "{}")
    if ancienne.get("variante_choisie") and not fiche["variante_choisie"] and \
            ancienne["variante_choisie"] in {v["nom"] for v in fiche["variantes"]}:
        fiche["variante_choisie"] = ancienne["variante_choisie"]     # relecture : on garde ton choix
    from . import avis
    encore = {x["url"] for x in photos_du_site(fiche)} | avis.urls(fiche)
    gardees = [u for u in ancienne.get("photos_choisies") or [] if u in encore]
    if gardees and fiche["goods_id"] == ancienne.get("goods_id"):
        fiche["photos_choisies"] = gardees
        if ancienne.get("verdict_avis"):
            fiche["verdict_avis"] = ancienne["verdict_avis"]
    if boutique(p["lien"]) == "temu" and not goods_id_de(p["lien"]) and goods_id_de(fiche["lien"]):
        # Lien court partagé depuis l'appli : on garde l'adresse de la fiche, le numéro sert à repérer les doublons
        db.maj("produits", produit_id, lien=lien_propre(fiche["lien"]))
    db.maj("produits", produit_id, statut="lu", erreur="", donnees=fiche,
           goods_id=fiche["goods_id"] or p["goods_id"], sku=fiche["sku"])
    if p.get("brouillon"):
        return          # lien en préparation (Nouvelle annonce) : la variante et les comptes se choisissent sur la page
    if p.get("ajoute_par") == "ajout" or db.q1("SELECT 1 FROM annonces WHERE produit_id = ? AND remplace_vinted_id != ''", (produit_id,)):
        # Modification d'une annonce en ligne, ou son ajout sur d'autres comptes : Ethan choisit toujours la variante ET les photos avant la rédaction
        db.ex("UPDATE annonces SET statut = 'variante', erreur = '', maj = ? WHERE produit_id = ? "
              "AND statut IN ('lecture', 'echec', 'variante')", (time.time(), produit_id))
        return
    if p.get("choix_auto") in ("avis", "pret"):
        from . import choix
        return choix.demarrer(produit_id)       # variante et photos d'après les avis, puis la rédaction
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
    retenir_categorie(fiche["goods_id"], fiche["cat_id"], fiche["categorie"])
    now = time.time()
    return db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, brouillon, taille_demandee, cree, maj) "
                 "VALUES (?, ?, ?, 'lu', ?, 1, ?, ?, ?)",
                 (fiche["lien"], fiche["goods_id"], fiche["sku"], json.dumps(fiche, ensure_ascii=False),
                  fiche.get("taille_choisie", ""), now, now))


def valider_brouillon(produit_id: int, comptes: list, taille: str = "", variante: str = "", type_produit: str = "",
                      niche: str = "", photos_voulues=None, auto: bool = False):
    if not comptes:
        raise ValueError(AUCUN_COMPTE)
    activer_brouillon(produit_id, comptes_publiables(comptes), variante or taille, type_produit, niche, photos_voulues,
                      auto and not photos_voulues)


def activer_brouillon(produit_id: int, comptes: list, variante: str = "", type_produit: str = "", niche: str = "",
                      photos_voulues=None, auto: bool = False):
    """Le lien préparé devient un vrai produit, avec une annonce par compte. Fiche lue et variante connue : la rédaction
    démarre. Fiche pas encore lue : les annonces attendent la lecture (puis le choix de la variante s'il en manque une).
    auto : la variante (si elle n'est pas déjà choisie) et les photos sont choisies d'après les avis des clients."""
    now = time.time()
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if variante and variante in {v["nom"] for v in fiche.get("variantes") or []}:
        fiche["variante_choisie"] = variante
    if photos_voulues is not None and fiche:
        poser_photos(fiche, photos_voulues)
    champs = {"brouillon": 0, "taille_demandee": (variante or p.get("taille_demandee") or "")[:MAX_VARIANTE], "donnees": fiche,
              "ajoute_par": db.qui_actuel()[0], "niche_de": niche[:120], "cree": now, "choix_auto": "avis" if auto else ""}
    if type_produit in TYPES:
        champs.update(type_produit=type_produit, type_manuel=1)
    db.maj("produits", produit_id, **champs)
    lu = p["statut"] == "lu"
    attente = lu and not auto and besoin_variante(fiche, champs["taille_demandee"])
    statut = "lecture" if not lu or auto else "variante" if attente else "generation"
    for n, c in enumerate(comptes):
        db.ex("INSERT INTO annonces(produit_id, compte_id, statut, variation, cree, maj) VALUES (?, ?, ?, ?, ?, ?)",
              (produit_id, c, statut, n, now, now))
    if p["statut"] == "erreur":
        db.maj("produits", produit_id, statut="lecture", erreur="")      # nouvel essai de lecture
    if lu and auto:
        from . import choix
        choix.demarrer(produit_id)
    if statut == "generation":
        lancer(generer, produit_id)


# ---------------------------------------------------------------- Nouvelle annonce : liens préparés un par un
# Coller un lien + Entrée = un « brouillon » en lecture : l'extension lit la fiche (dans ce Chrome ou sur le mini PC),
# la page montre les variantes, on choisit la sienne, puis « Lancer » crée les annonces sur CETTE variante.

def preparer_liens(texte: str) -> list:
    lignes = analyser_lignes(texte)
    if not lignes:
        raise ValueError("Ce n'est pas un lien Shein ou Temu.")
    if not all(boutique(l) for l, _ in lignes):
        raise ValueError("Seuls les liens Shein et Temu sont acceptés.")
    for l, _ in lignes:
        if re.search(r"/risk/|bgn_verification", lien_propre(l)):
            raise ValueError("Ce lien est celui de la page « vérification » de Shein, pas celui d'un article : "
                             "ouvre l'article sur Shein et copie son lien (il contient « -p- » suivi de chiffres).")
    res, now = [], time.time()
    for lien, taille in lignes:
        propre = lien_propre(lien)
        pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, brouillon, ajoute_par, pc, cree, maj) "
                    "VALUES (?, ?, ?, 'lecture', 1, ?, ?, ?, ?)",
                    (propre, goods_id_de(propre), taille, db.qui_actuel()[0], db.pc_actuel(), now, now))
        res.append({"id": pid, "lien": propre})
    return res


def etat_lien(p: dict) -> dict:
    """Ce que la page Nouvelle annonce montre pour un lien préparé."""
    from . import avis
    fiche = json.loads(p.get("donnees") or "{}")
    r = {"id": p["id"], "lien": p["lien"], "statut": p["statut"], "erreur": p.get("erreur") or "",
         "lance": not p.get("brouillon"), "titre": fiche.get("titre", ""), "prix": fiche.get("prix") or 0,
         "couleur": fiche.get("couleur", ""), "image": (fiche.get("images") or [""])[0],
         "photos": photos_du_site(fiche), "avis": avis.pour_fiche(fiche), "variantes": fiche.get("variantes") or [], "couleurs_dispo": fiche.get("couleurs_dispo") or [],
         "variante_choisie": (variante_de(fiche, demande_du_produit(p)) or {}).get("nom", "") if fiche else ""}
    if p["statut"] == "lu":
        deja = comptes_deja_pris(p["lien"])
        r["deja_sur"] = len(deja)
        from . import choix
        r["alertes"] = choix.alertes(fiche)
    return r


def etat_liens(ids: list) -> list:
    res = []
    for i in ids[:300]:
        p = db.q1("SELECT * FROM produits WHERE id = ?", (i,))
        if p:
            res.append(etat_lien(p))
    return res


def _brouillon(pid: int) -> dict:
    p = db.q1("SELECT * FROM produits WHERE id = ? AND brouillon = 1", (pid,))
    if not p:
        raise ValueError("Ce lien a déjà été lancé ou supprimé.")
    return p


def changer_couleur_lien(pid: int, lien: str):
    """Autre couleur (Shein : une page par couleur) : on lit la page de cette couleur (ses photos, son prix, ses tailles)."""
    p = _brouillon(pid)
    fiche = json.loads(p["donnees"] or "{}")
    if lien not in {c["lien"] for c in fiche.get("couleurs_dispo") or []}:
        raise ValueError("Couleur inconnue.")
    db.maj("produits", pid, lien=lien_propre(lien), goods_id=goods_id_de(lien_propre(lien)), statut="lecture", erreur="",
           taille_demandee="", donnees={})


def supprimer_lien(pid: int):
    _brouillon(pid)
    db.ex("DELETE FROM produits WHERE id = ? AND brouillon = 1", (pid,))


def lancer_liens(items: list, comptes: list, type_produit: str = "", niche: str = "", auto: bool = False) -> dict:
    """« Lancer » : chaque lien préparé devient un produit avec ses annonces, sur la variante choisie.
    auto : variante et photos choisies d'après les avis (choix.py), sauf pour un lien dont Ethan a déjà choisi les photos.
    niche : clé du best-seller dont ces articles sont proches."""
    if not items:
        raise ValueError("Ajoute au moins un lien.")
    if not comptes:
        raise ValueError(AUCUN_COMPTE)
    comptes = comptes_publiables(comptes)
    a_faire, manque = [], []
    for it in items:
        p = _brouillon(int(it.get("id") or 0))
        variante = str(it.get("variante") or "").strip()
        fiche = json.loads(p["donnees"] or "{}")
        voulues = photos_valides(fiche, it.get("photos"))
        tout_seul = auto and not voulues
        if p["statut"] == "lu" and not tout_seul and besoin_variante(fiche, variante or demande_du_produit(p)):
            manque.append(fiche.get("titre") or p["lien"])
        a_faire.append((p, variante, voulues, tout_seul))
    if manque:
        raise ValueError("Choisis la variante de : " + " ; ".join(t[:60] for t in manque[:5]) +
                         (f" (et {len(manque) - 5} autre(s))" if len(manque) > 5 else "") + ".")
    lances, en_lecture = [], 0
    for p, variante, voulues, tout_seul in a_faire:
        en_lecture += p["statut"] != "lu"
        activer_brouillon(p["id"], comptes, variante, type_produit, niche, voulues, tout_seul)
        lances.append({"id": p["id"], "lien": p["lien"], "comptes": len(comptes)})
    return {"produits": lances, "en_lecture": en_lecture, "annonces": len(lances) * len(comptes)}


def nettoyer_brouillons():
    """Liens préparés puis oubliés (jamais lancés) depuis plus de 7 jours : effacés."""
    db.ex("DELETE FROM produits WHERE brouillon = 1 AND cree < ? AND id NOT IN (SELECT produit_id FROM annonces)",
          (time.time() - 7 * 86400,))


# ---------------------------------------------------------------- 3. Rédaction par Claude

def lancer(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception as e:  # noqa
            log_erreur(f"{fn.__name__}{args}", e)
    threading.Thread(target=run, daemon=True).start()


def generer(produit_id: int, annonce_ids=None):
    from . import choix
    if not annonce_ids and not choix.pret(produit_id):
        return                  # les avis des clients sont encore à lire, ou Ethan doit choisir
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
                                photo_variante=bool(version["image"]) and not fiche.get("photos_choisies"))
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
                                            "mise_en_situation", "second_angle", "presentation", "porteur", "usage", "utilisateur")}
        analyse["famille"] = famille
        analyse["type"] = type_p
        if (res.get("taille_lisible") or "").strip():
            # La variante écrite pour un acheteur (« S+M+L » -> « petit, moyen et grand ») : valable pour CETTE variante
            analyse["taille_lisible"] = res["taille_lisible"].strip()[:150]
            analyse["taille_lisible_pour"] = (variante_de(fiche, demande_du_produit(p)) or {}).get("nom", "")
        ancienne = json.loads(p["analyse"] or "{}")
        if ancienne.get("fond_compte_manuel"):      # choix fait à la main : on le garde si l'article est refait
            analyse["fond_compte"], analyse["fond_compte_manuel"] = bool(ancienne.get("fond_compte")), True
        else:
            # Objet : dans le fond du compte s'il a sa place dans une pièce de vie ; sinon (toilettes, cuisine,
            # extérieur…) l'IA crée elle-même un lieu logique.
            analyse["fond_compte"] = bool(res.get("fond_compte")) if isinstance(res.get("fond_compte"), bool) \
                else style_de(analyse) != "autre"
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
            if a.get("remplace_vinted_id") or (a.get("prix_manuel") and a["prix"]):
                champs.pop("prix")          # modification ou copie d'une modification : son prix reste, la règle ne l'écrase pas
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
    analyse_p = json.loads(p["analyse"] or "{}")
    famille = analyse_p.get("famille") or "vetement"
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
    lisible = analyse_p.get("taille_lisible") or ""
    if (lisible and lettre and famille not in ("vetement", "chaussures") and not defaut
            and (_norm(analyse_p.get("taille_lisible_pour") or "") == _norm(taille) or not plusieurs)):
        info = lisible      # même taille, écrite naturellement (jamais l'étiquette brute de la boutique)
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
    analyse["titre_annonce"] = a["titre_base"] or ""        # le titre dit souvent à quoi sert l'article (« fauteuil pour chat »)
    face, dos = construire_prompts(analyse, fiche, c, (a.get("variation") or 0) * 7 + annonce_id)
    choisies = bool(fiche.get("photos_choisies"))
    v = version_vendue(fiche, demande_du_produit(p))
    if v:
        ligne = (f"\n\nVARIANTE VENDUE : {v['texte']}. Montre EXACTEMENT cette variante-là (sa forme, sa taille, "
                 "son nombre de niveaux / de pièces, sa couleur, son motif), aucune autre version du produit, jamais plusieurs "
                 "modèles côte à côte.")
        if v.get("image") and not choisies:
            ligne += (" La photo de l'article jointe est celle de CETTE variante : reproduis-la fidèlement ; ignore les flèches, "
                      "cotes, chiffres et textes éventuellement dessinés dessus (ils ne font pas partie de l'objet).")
        face, dos = face + ligne, dos + ligne
    if choisies:
        ligne = ("\n\nPHOTOS DE RÉFÉRENCE : les photos de l'article jointes ont été choisies une par une par le vendeur, parce "
                 "qu'elles montrent le VRAI article reçu. Reproduis l'article exactement comme sur ces photos-là, sans l'embellir "
                 "et sans rien y ajouter ; ignore les flèches, cotes, chiffres et textes éventuellement dessinés dessus. Si "
                 "l'une d'elles montre une autre couleur ou une autre taille que la variante vendue, elle ne sert que pour les "
                 "détails communs.")
        from . import avis
        if avis.urls(fiche) & set(fiche["photos_choisies"]):
            ligne += (" Certaines ont été prises chez eux par des clients : elles servent uniquement à voir l'article réel. Ne reprends "
                      "ni leur décor, ni leur lumière, ni leur cadrage, ni les personnes ou les animaux eux-mêmes, ni l'emballage.")
        face, dos = face + ligne, dos + ligne
    db.maj("annonces", annonce_id, prompt_face=face + "\n\n" + CONTROLE_FINAL, prompt_dos=dos + "\n\n" + CONTROLE_FINAL)


NB_IMAGES_ARTICLE = 4   # photos produit Shein jointes dans Gemini (après la scène)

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
    if fiche.get("photos_choisies"):
        return list(fiche["photos_choisies"])       # choix d'Ethan : exactement celles-là, sans tri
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
    choisies = fiche.get("photos_choisies") or []
    for u in choisies[:6] or images_candidates(fiche, demande)[:n]:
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
    if fiche.get("photos_triees") or fiche.get("photos_choisies"):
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
    if not v or fiche.get("photos_choisies"):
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
    # Temu : les photos de chaque couleur sont souvent absentes de la galerie principale
    achetee = variante_vendue(fiche, demande_du_produit(p)) or {}
    de_la_couleur = (achetee.get("images") or []) if boutique(fiche.get("lien") or "") == "temu" else []
    for u in [x for x in dict.fromkeys(de_la_couleur + images_candidates(fiche)) if x != v.get("image")][:10]:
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
        if url not in {x["url"] for x in photos_du_site(fiche)} and url not in (fiche.get("photos_choisies") or []):
            raise ValueError("Image inconnue.")
        choisies = fiche.get("photos_choisies") or []
        if choisies == [url]:
            raise ValueError("C'est la seule photo choisie : choisis-en une autre avant de la retirer.")
        if url in choisies:
            fiche["photos_choisies"] = [u for u in choisies if u != url]
        exclues.add(url)
    fiche["images_exclues"] = sorted(exclues)
    db.maj("produits", produit_id, donnees=fiche)
    for a in db.q("SELECT id FROM annonces WHERE produit_id = ? AND titre_base != ''", (produit_id,)):
        refaire_prompts(a["id"])


SCENE_DEFAUT = "une femme dans un décor"


# Les photos 1 et 3 (faites par l'API ou à la main), selon le type de produit ; la photo 2 est le zoom de la photo 1.
# Les cases « face » et « dos » de la base gardent les photos 1 et 3 pour tous les types.
VUES = {
    "porte": {"face": "Photo 1 : portée, de face", "dos": "Photo 3 : de dos"},
    "accessoire": {"face": "Photo 1 : porté, de face", "dos": "Photo 3 : autre angle"},
    "objet": {"face": "Photo 1 : posé chez soi, de face", "dos": "Photo 3 : autre angle"},
    "autre": {"face": "Photo 1 : porté, de face", "dos": "Photo 3 : autre angle"},
    "bijou": {"face": "Photo 1 : porté, de face", "dos": "Photo 3 : autre angle"},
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
    "animaux": "dans un salon lumineux, au sol près d'un canapé",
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
        if analyse.get("famille") == "sac":
            return "objet"        # sac : posé sur un meuble et pris de près (demande d'Ethan du 21/12), sans mannequin
        return "accessoire" if analyse.get("famille") == "chaussures" else "porte"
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
    if style == "bijou" and not c.get("scene_fichier") and c.get("bijou_fichier"):
        # anciens comptes : la mannequin « bijoux » en gros plan, tant que le mannequin dans le fond n'existe pas
        return dict(base, scene_fichier=c["bijou_fichier"],
                    scene_description=c.get("bijou_description") or "une femme en gros plan, sans bijou")
    return c


# ------------------------------------------------------------------ Les 3 photos d'une annonce
# Photo 1 (API) : la photo accrocheuse, de face. Photo 2 (sans API) : un zoom recadré au centre de la photo 1.
# Photo 3 (API) : un autre angle (vêtement : la personne se retourne ; objet : le téléphone se déplace). Les cases « face » et « dos » de la base
# gardent les photos 1 et 3 ; le zoom est un fichier fabriqué à partir de la photo 1 (voir photo_zoom).
#
# La scène du compte n'est pas un fond à recopier : c'est la MAISON de la personne qui vend. Chaque photo est prise
# ailleurs dans cette maison, comme si elle s'y déplaçait avec son téléphone (la lampe posée sur le meuble télé qu'on
# voit au loin, photographiée de près). C'est toujours la même personne, mais d'une annonce à l'autre elle n'a ni la
# même coiffure ni les mêmes vêtements autour de l'article, comme une vraie personne qui vend ses affaires un autre jour.

# Angles de vue des objets : un par annonce, pour que 2 comptes n'aient jamais la même photo du même produit
ANGLES_OBJET = [
    "vu de trois quarts, légèrement en plongée, comme quand on se penche au-dessus du meuble",
    "vu de face, à hauteur du produit",
    "vu de trois quarts depuis l'autre côté, téléphone tenu à hauteur de poitrine",
    "vu légèrement de haut, avec un peu plus du meuble autour",
]

# Le « look du jour » de la personne du compte : tiré d'après le numéro de l'annonce, chaque élément de son côté,
# pour que deux annonces n'aient presque jamais la même combinaison.
COIFFURES = [
    "cheveux lâchés, naturels, légèrement décoiffés",
    "queue de cheval basse un peu lâche, quelques mèches qui s'échappent",
    "chignon flou vite fait, attaché avec une pince",
    "cheveux lâchés coiffés derrière les oreilles",
    "demi-queue (la moitié du dessus attachée)",
    "tresse simple ramenée sur une épaule",
    "queue de cheval haute",
    "cheveux attachés avec un chouchou, quelques mèches devant",
    "cheveux lâchés avec une raie sur le côté",
]
BAS_DU_JOUR = [   # si l'article est un haut
    "un jean droit bleu clair", "un jean large délavé", "un pantalon large beige", "un jean noir droit",
    "un pantalon de tailleur gris clair", "un jean bleu brut", "une jupe droite noire simple", "un pantalon cargo kaki",
]
HAUT_DU_JOUR = [  # si l'article est un bas
    "un t-shirt blanc uni rentré", "un débardeur noir uni", "un pull fin crème", "un t-shirt gris chiné",
    "un top côtelé beige", "une chemise blanche ouverte sur un débardeur", "un sweat gris clair uni", "un body noir uni",
]
TENUE_ACCESSOIRE = [  # pour un sac, des chaussures, un bijou : la tenue autour reste simple
    "un jean clair et un t-shirt blanc uni", "un pantalon large beige et un pull fin crème", "un jean noir et un débardeur noir",
    "une robe simple unie noire", "un jean bleu brut et un sweat gris clair", "un pantalon noir et une chemise blanche",
    "un jean large délavé et un top côtelé beige",
]
PETITS_DETAILS = [
    "ongles naturels courts", "vernis nude", "vernis rouge foncé", "ongles naturels avec une petite bague fine",
    "vernis blanc laiteux", "ongles courts sans vernis et une montre simple", "vernis rose pâle",
]


def _tirage(liste: list, graine: int, quoi: str) -> str:
    return random.Random(f"{graine or 0}-{quoi}").choice(liste)


def look_du_jour(graine: int, style: str = "porte") -> str:
    """La tenue et la coiffure de la personne pour CETTE annonce (le reste de la personne ne change jamais)."""
    coiffure = _tirage(COIFFURES, graine, "coiffure")
    details = _tirage(PETITS_DETAILS, graine, "details")
    if style == "porte":
        tenue = (f"si l'article est un haut, elle le porte avec {_tirage(BAS_DU_JOUR, graine, 'bas')} ; si c'est un bas, "
                 f"avec {_tirage(HAUT_DU_JOUR, graine, 'haut')} ; si c'est une robe, une combinaison ou un ensemble, rien "
                 "d'autre par-dessus")
    else:
        tenue = "elle porte " + _tirage(TENUE_ACCESSOIRE, graine, "tenue")
    return ("LOOK DU JOUR (propre à cette annonce, comme si elle vendait ses affaires un autre jour) : coiffure : " + coiffure +
            " ; tenue : " + tenue + " ; mains : " + details + ". Les vêtements autour de l'article restent simples, unis et "
            "sans logo, pour qu'on ne croie jamais qu'ils sont vendus avec. Ce qui ne change JAMAIS : c'est la même personne "
            "que sur la scène du compte (même peau, même morphologie, même silhouette, même couleur et même longueur de "
            "cheveux).")


def maison(vu: str = "", quoi: str = "scene", deplacement: bool = True) -> str:
    """La photo du logement du compte. Équilibre trouvé avec Ethan (21/12) : on se DÉPLACE dans la pièce et on s'approche
    d'un meuble qui EXISTE sur la photo ; on ne recopie pas son point de vue, mais on n'invente aucun meuble."""
    image = (f"UNE photo jointe est la photo du MANNEQUIN du compte chez elle (on y voit {vu})" if quoi == "scene" else
             f"UNE photo jointe est le FOND du compte : son logement, sans personne" + (f" (on y voit {vu})" if vu else ""))
    if not deplacement:   # personne photographiée : même décor, mais photographiée de près (retour d'Ethan du 2026-12-29)
        return (image + ". C'est LE LOGEMENT, et il ne change JAMAIS. Cette photo montre OÙ on est, PAS à quelle distance se "
                "placer : la photo à créer est prise BEAUCOUP PLUS PRÈS, on n'y voit qu'un petit bout de cette pièce. TOUT "
                "ce qui est visible doit déjà exister sur cette photo, à la même place, avec la même forme, la même couleur "
                "et le même motif. N'invente aucun meuble ni aucun objet, n'en déplace aucun, ne change aucune couleur.")
    return (image + ". C'est LE LOGEMENT de la personne qui vend. La photo à créer est prise DANS ce logement, comme si "
            "elle s'était levée, avait traversé la pièce et s'était approchée d'UN de SES meubles pour prendre la photo de "
            "près : la caméra n'est PAS au même endroit que sur cette photo, elle est tout près du meuble choisi. Ce meuble "
            "EXISTE sur cette photo : même forme, même matière, même couleur. Ce qu'on devine derrière (mur, rideau, plante, "
            "bout de canapé) vient aussi de ce logement, avec les mêmes couleurs. N'invente AUCUN meuble (pas de table "
            "ajoutée au milieu de la pièce), ne fais traverser aucun meuble par un autre, garde des proportions réelles.")


# Poses de la photo 1 d'un vêtement (photo prise par une amie, au même endroit que la photo du mannequin)
POSES_FACE = [
    "le poids du corps sur une jambe, la hanche légèrement déportée, une main posée sur la hanche",
    "de trois quarts, un genou un peu fléchi vers l'intérieur, une main qui effleure le bas de l'article",
    "bien de face, les épaules relâchées, une main glissée dans une poche (sinon le bras détendu le long du corps)",
    "un pied légèrement devant l'autre, une main qui remet une mèche derrière l'oreille sans cacher l'article",
    "légèrement penchée sur le côté, une main qui tient doucement le bas de l'article pour montrer le tombé",
]
POSES_DOS = [
    "de dos, le poids sur une jambe, une main sur la nuque, le coude écarté pour ne rien cacher (visage non visible)",
    "de dos, les bras détendus le long du corps, la tête légèrement tournée sur le côté (visage non visible)",
    "de trois quarts dos, une main qui ramène les cheveux sur le devant de l'épaule pour dégager le dos de l'article",
    "de dos, une main dans la poche arrière ou posée sur la hanche, les épaules relâchées (visage non visible)",
]
NATUREL = ("POSE NATURELLE ET VENDEUSE : posture détendue et spontanée, légèrement asymétrique, comme une vraie fille "
           "qui prend ses vêtements en photo chez elle pour les vendre. Interdit : pose de mannequin figée, symétrie parfaite, "
           "bras raides collés au corps, épaules crispées, mains de face « en éventail », rendu lisse de photo générée par "
           "IA. Mains et doigts anatomiquement corrects (cinq doigts, posés de façon naturelle). Les plis et le tombé du "
           "tissu suivent la pose de façon réaliste. La pose ne doit jamais déformer l'article ni en cacher une partie.")
# Zoom sur l'article porté : la photo du mannequin montre la femme en pied et toute la pièce. Recopier son cadrage donnait un
# article tout petit, « collé » dans le décor (retour d'Ethan du 2026-12-29) : on garde le lieu, jamais la distance.
ZONES_VETEMENT = [   # (mots du type d'article, ce qu'on voit) : le premier qui correspond gagne
    (r"guêtres?|jambières?|chaussettes?|mi-bas", "ses JAMBES seulement, des pieds jusqu'au-dessus des genoux"),
    (r"chaussures?|baskets?|bottes?|bottines?|sandales?|mules?|escarpins?|ballerines?|mocassins?|chaussons?|claquettes?|tongs?|sabots?",
     "ses PIEDS et le bas de ses jambes seulement (jusqu'au mollet, ou jusqu'au genou pour des bottes)"),
    (r"gants?|mitaines?|moufles?", "ses MAINS et ses poignets seulement"),
    (r"bonnets?|chapeaux?|casquettes?|bobs?|bérets?|serre-tête|bandeaux?|cagoules?",
     "sa TÊTE jusqu'aux épaules seulement, visage détourné ou de profil, yeux non visibles"),
    (r"foulards?|écharpes?|châles?|étoles?|snoods?", "son COU et son BUSTE seulement, du menton à la taille"),
    (r"ceintures?", "sa TAILLE seulement, du bas de la poitrine au haut des cuisses"),
    (r"robes?|combinaisons?|ensembles?|pyjamas?|tailleurs?|manteaux?|trenchs?|peignoirs?|kimonos?|salopettes?|maillots?|nuisettes?|chemises? de nuit",
     "l'article du haut jusqu'en bas, et rien de plus : du menton jusqu'à l'endroit où il s'arrête"),
    (r"pantalons?|jeans?|leggings?|joggings?|collants?|cargos?", "le BAS du corps seulement, de la taille aux chevilles"),
    (r"jupes?|shorts?|bermudas?|culottes?", "la zone de la TAILLE jusqu'au bas de l'article seulement"),
    (r"hauts?|tops?|t-shirts?|tee-shirts?|pulls?|gilets?|cardigans?|chemisiers?|chemises?|blouses?|débardeurs?|sweats?|"
     r"vestes?|blazers?|blousons?|doudounes?|bodys?|corsets?|bustiers?|brassières?|soutiens?-gorge|caracos?",
     "son BUSTE seulement, du menton jusqu'au bas de l'article (hanches)"),
]


def zone_vetement(analyse: dict) -> str:
    """La partie du corps que montre la photo, d'après le type d'article (« Guêtres en laine » -> les jambes)."""
    texte = str((analyse or {}).get("type_article") or "").lower().replace("’", "'")
    for mots, zone in ZONES_VETEMENT:
        if re.search(rf"(?<![\w-])(?:{mots})(?!\w)", texte):
            return zone
    return ("seulement la partie du corps où se porte l'article (le buste pour un haut, de la taille aux chevilles pour un "
            "pantalon, les jambes pour des guêtres, les pieds pour des chaussures)")


def cadrage_serre(analyse: dict, qui: str = "la personne") -> str:
    return ("CADRAGE SERRÉ SUR L'ARTICLE (obligatoire, il passe avant la pose, le style et le décor) : la photo est prise au "
            f"smartphone, de tout près de {qui}. On voit " + zone_vetement(analyse) + ". "
            "L'ARTICLE REMPLIT 70 à 80 % de l'image (en hauteur ou en largeur, selon sa forme), il est AU CENTRE, net, ENTIER, "
            "avec juste une petite marge autour. Le décor s'aperçoit à peine : un petit bout de la pièce sur les bords, un peu "
            f"flou, jamais la pièce entière. Interdit : {qui} en pied dans la pièce (sauf article qui va du haut du corps jusqu'aux "
            "pieds), un article petit ou loin, du vide autour. Ce qui sort de ce cadre ne se voit pas, même si la pose ou la "
            "tenue en parle : ne recule jamais pour le montrer. C'est la CAMÉRA qui est plus proche, avec la perspective et la "
            "lumière d'une vraie photo prise de près : l'article garde sa taille réelle sur le corps, il n'est ni agrandi ni collé. "
            "Photo verticale 3:4, directe, jamais dans un miroir : n'ajoute AUCUN miroir. On ne voit jamais ses yeux.")


# Relu à la fin de la photo 1 : sans ce rappel, l'IA revient à la distance de la photo du logement
RAPPEL_CADRAGE = ("RAPPEL DU CADRAGE : si on voit toute la pièce, ou si l'article remplit moins des deux tiers de l'image, la photo est "
                  "ratée : rapproche la caméra, sans rien changer à l'article.")
CENTRE = "Le produit est AU CENTRE EXACT de l'image (un zoom recadré au centre de cette photo servira de 2e photo)."


def construire_prompts(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Les 2 prompts des photos par l'API (photo 1 = « face », photo 3 = « dos » ; la photo 2 est le zoom de la 1).
    Vêtement : de face (cadrage serré sur l'article) / de dos, porté par la femme de la scène. Chaussures, sac, bijou : portés par la même
    femme / autre angle. Autre porteur (homme, enfant, bébé, animal) : porté par lui. Objet : posé sur un meuble du
    logement du compte / autre angle. « graine » (le numéro de l'annonce) fait varier la pose et le look du jour."""
    style = style_de(analyse)
    c = compte_photos(analyse, compte)
    if style in ("objet", "autre"):
        qui = analyse.get("porteur") if style == "autre" else utilisateur_de(analyse, fiche)
        analyse = dict(analyse, pelage=pelage(qui or "", compte))
    if style == "autre":
        return _prompts_autre(analyse, fiche, c, graine)
    if style == "objet":
        return _prompts_objet(analyse, fiche, c, graine)
    if style == "bijou":
        return _prompts_bijou(analyse, fiche, c, graine)
    if style == "accessoire":
        return _prompts_accessoire(analyse, fiche, c, graine)
    return _prompts_vetement(analyse, fiche, c, graine)


def _pose(liste: list, graine: int) -> str:
    return liste[(graine or 0) % len(liste)]


# Style « Pinterest / aesthetic » qui donne envie, mais qui reste une photo de particulière crédible sur Vinted
# (pas une pub de catalogue : sinon l'acheteur se méfie).
AESTHETIC = ("STYLE : une photo simple de particulière, avec de la personnalité : lumière naturelle (lumière de "
             "fenêtre), les couleurs et le style propres au logement du compte (jamais tout gris-beige fade), quelques "
             "détails de vie (plante, livre, linge froissé, tasse) qui restent discrets, du grain et de petites "
             "imperfections de vraie photo, pas un rendu lisse d'IA. MAIS on est sur Vinted : ça reste une vraie "
             "photo de particulière qui a du goût, prise chez elle au smartphone, pas une publicité ni un shooting de "
             "catalogue : pas de décor trop parfait ou trop luxueux, pas de filtre exagéré, pas de flou artificiel excessif. "
             "La lumière et les ombres de la pièce tombent normalement sur l'article, mais sa couleur propre reste celle du site. "
             "Si le logement du compte est fourni, garde son style tel quel : le style joue seulement sur la lumière, le "
             "cadrage et la composition.")

RENDU = ("Rendu : vraie photo prise à l'iPhone, lumière naturelle douce, légère imperfection naturelle, pas de rendu studio ni "
         "retouché, pas d'image de synthèse, sans texte, logo ni filigrane ajoutés.\n" + AESTHETIC)

RENDU_OBJET = ("Rendu : vraie photo prise à l'iPhone par une particulière, lumière de la pièce telle quelle (la même que "
               "la photo du logement s'il y en a une ; lampe allumée seulement si la mise en situation le demande), un peu "
               "de grain, légère imperfection naturelle, pas de rendu studio ni retouché, pas "
               "d'image de synthèse, sans texte, logo ni filigrane ajoutés.\n" + AESTHETIC)

FIDELITE = ("PRODUIT ABSOLUMENT IDENTIQUE AU SITE (règle n°1, plus importante que tout le reste) : l'acheteur doit recevoir "
            "exactement l'objet de la photo. Avant de créer l'image, observe attentivement TOUTES les photos produit jointes, puis "
            "reproduis le produit comme une copie conforme : même forme et même design, mêmes proportions (rapport largeur / "
            "hauteur / profondeur), même couleur exacte (même nuance), mêmes matières et finitions, mêmes motifs et inscriptions. "
            "Compte les éléments sur les photos et garde exactement le même nombre : niveaux, étagères, tiroirs, compartiments, "
            "pieds, montants, boutons, anses, ampoules… Ne réinterprète pas, ne simplifie pas, n'« améliore » pas, ne change pas "
            "le style, n'invente aucun élément et n'en retire aucun. Si la description écrite ci-dessus ne correspond pas aux "
            "photos, ce sont TOUJOURS les photos qui ont raison. TAILLE RÉELLE : le produit garde son échelle réelle par rapport "
            "aux meubles, aux mains et aux objets autour (une petite lampe reste petite sur le meuble). Seuls le lieu, la lumière "
            "et l'angle de vue changent ; les objets du décor ne sont jamais posés dans ou sur le produit au point de cacher sa "
            "structure. Le produit est entièrement visible, jamais coupé ni caché.")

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
PAS_SHEIN = ("LES PHOTOS DU SITE NE SERVENT QU'À COPIER LE PRODUIT : ne recopie jamais leur mise en scène. Ignore leur "
             "décor, leur fond, leur éclairage de studio et les objets posés sur, dans ou autour du produit (tasse, livres, "
             "pinceaux, fleurs, bougies, mannequin…) : ne les reproduis pas tels quels. La photo se passe chez la personne, "
             "avec SES affaires à elle.\n"
             "PRODUIT EN ACTION, quel qu'il soit : l'acheteur doit se projeter. Montre-le à l'endroit où on s'en sert "
             "VRAIMENT et en train de servir (lampe allumée, support qui tient le téléphone, organiseur d'évier à côté de "
             "l'évier avec une éponge et du liquide vaisselle dedans…), jamais dans une pièce où il n'a rien à faire. "
             "Si le produit sert à contenir, ranger, porter ou présenter autre chose (pot, organiseur, "
             "support, vase, étagère, boîte, plateau, porte-bijoux…), ne le laisse jamais vide : remplis-le de façon "
             "logique pour montrer à quoi il sert, mais avec des choses DIFFÉRENTES de celles du site (autres modèles, "
             "autres couleurs, autre quantité, autre disposition), banales et crédibles, comme ce que la personne a "
             "vraiment chez elle. Ce contenu ne cache jamais la forme du produit.")
LUMIERE_NATURELLE = ("LUMIÈRE : s'il y a une photo du logement jointe, reprends EXACTEMENT sa lumière (même intensité, même "
                     "direction, même couleur, même ambiance un peu sombre) : le produit reçoit la même lumière que le reste "
                     "de la pièce, il n'est PAS éclairé à part. Pas de lumière qui le met en valeur, pas de contour lumineux, "
                     "pas de reflets brillants ajoutés, pas de couleurs saturées, pas de netteté parfaite partout : c'est une "
                     "photo de téléphone normale, pas une photo de produit professionnelle. Sinon, celle d'un vrai "
                     "appartement, ni trop lumineuse ni surexposée : lumière de fenêtre de côté, "
                     "ombres douces mais présentes, coins de la pièce un peu plus sombres, blancs pas éclatants, couleurs "
                     "naturelles et un peu ternes comme sur une vraie photo de téléphone. Pas d'éclairage de studio, pas de "
                     "halo, pas de lumière parfaite partout.")
# L'article vit dans la pièce : la lumière agit sur lui, jamais sur ce qu'il est (retour d'Ethan du 2026-12-29).
INTEGRE = ("L'ARTICLE EST VRAIMENT DANS LA PIÈCE, ce n'est pas un montage : il ne doit jamais avoir l'air détouré sur le site puis "
           "collé sur un fond. Il reçoit la lumière de l'endroit où il se trouve : côté éclairé et côté dans l'ombre selon la "
           "fenêtre ou la lampe, ombres portées par ce qui l'entoure, ombre de contact là où il touche le meuble, le sol ou la "
           "peau, légers reflets de la pièce sur les matières brillantes. Dans une pièce sombre, il est sombre lui aussi, jamais "
           "plus lumineux que le reste. Même grain, même netteté, même perspective et même balance des couleurs que toute la "
           "photo, sans contour net ni liseré. La lumière change seulement la façon dont on PERÇOIT l'article, jamais ce qu'il "
           "EST : sa forme, sa taille, son motif, sa matière, ses détails et sa couleur propre restent les mêmes (un rouge à "
           "l'ombre reste ce rouge-là, simplement moins éclairé, jamais un bordeaux ni un orange).")

# Rappel mis tout à la fin des prompts : c'est la consigne que l'IA lit en dernier (demande d'Ethan du 2026-12-29).
CONTROLE_FINAL = ("CONTRÔLE FINAL, AVANT DE RENDRE L'IMAGE : compare l'article de ton image avec les photos de l'article jointes, "
                  "point par point : 1) silhouette, coupe et proportions ; 2) longueur et taille réelles ; 3) couleur propre et nuance, à lumière égale (les ombres de "
                  "la pièce sont normales) ; "
                  "4) motif, son échelle et sa position ; 5) matière, épaisseur, brillance et transparence ; 6) nombre et place de "
                  "chaque détail (boutons, coutures, poches, pieds, niveaux, anses, pierres…) ; 7) rien en plus, rien en moins. Au "
                  "moindre écart, corrige l'ARTICLE, jamais l'inverse. Si une consigne de pose, de style, de décor ou de lumière "
                  "oblige à changer l'article lui-même, abandonne cette consigne : l'article passe toujours avant la beauté de la photo. "
                  "Ses défauts et sa simplicité restent visibles : ne le rends ni plus luxueux, ni plus épais, ni plus ample, ni "
                  "mieux fini qu'il ne l'est. Enfin, vérifie qu'il est éclairé comme le reste de la pièce : il doit sembler photographié "
                  "sur place, jamais collé.")
FIDELITE = FIDELITE + "\n" + RIEN_INVENTE + "\n" + PAS_SHEIN + "\n" + LUMIERE_NATURELLE + "\n" + INTEGRE + \
    "\nN'ajoute AUCUN miroir et aucun reflet : la photo est prise directement, jamais à travers un miroir."

PHOTO3 = ("C'est la 3e photo de l'annonce : une RETOUCHE de la 1re photo (jointe en dernier). Garde EXACTEMENT la 1re "
          "photo : même cadrage, même point de vue, même meuble, mêmes objets autour au même endroit (même tasse, même "
          "plante, mêmes motifs, mêmes couleurs), même lumière, et s'il y a une personne, la même personne avec la même "
          "coiffure et la même tenue. N'invente rien, ne change rien d'autre. SEUL CHANGEMENT : le produit montré sous un "
          "AUTRE ANGLE, décrit ci-dessous. Ce n'est PAS un gros plan (un zoom de la 1re photo existe déjà).\n"
          "C'EST LE MÊME OBJET, quelques secondes plus tard : celui ou celle qui le porte s'est tourné sur place, et l'article a "
          "tourné avec son corps. Pars de l'article tel qu'il est sur la 1re photo, ne le redessine pas de zéro : même taille dans "
          "la pièce, même éclairage, mêmes ombres (qui suivent son nouvel angle).\n"
          "Les photos de l'article servent à VÉRIFIER et à connaître le côté qu'on découvre : si la 1re photo s'est trompée sur un "
          "détail (couleur, motif, forme, nombre d'éléments), corrige seulement ce détail d'après elles. Si aucune photo de "
          "l'article ne montre le côté demandé ci-dessous, ne l'invente pas : montre le produit de trois quarts, tourné juste "
          "assez pour changer de vue, en restant sur les côtés que les photos montrent.")


# Photo 3 d'un article posé, accroché ou montré de près : c'est la personne qui se déplace, jamais l'article qui pivote seul
# dans un décor figé (retour d'Ethan du 2026-12-30 : rideau de four tourné vers la gauche, four resté de face).
PHOTO3_VUE = (
    "C'est la 3e photo de l'annonce : une NOUVELLE PHOTO prise quelques secondes après la 1re photo de l'annonce (jointe), au même endroit, "
    "par la même personne, qui a fait un ou deux pas. CHANGEMENT DE POINT DE VUE : c'est le TÉLÉPHONE qui a bougé. L'article et tout "
    "ce qui l'entoure n'ont pas bougé d'un centimètre.\n"
    "{deplacement}\n"
    "LA PIÈCE EST CELLE DE LA 1re PHOTO DE L'ANNONCE, ET AUCUNE AUTRE : même sol, mêmes murs, mêmes meubles, mêmes plantes, mêmes "
    "objets. Les autres photos jointes montrent l'article chez quelqu'un d'autre ou en boutique : ne reprends ni leur pièce, ni leur "
    "sol, ni leurs meubles, ni leur cadrage, même si leur point de vue ressemble à celui demandé.\n"
    "UNE SEULE PERSPECTIVE POUR TOUTE L'IMAGE : le meuble, l'appareil, le mur, le sol et l'article sont vus depuis cette "
    "nouvelle position, tous ensemble et du même angle. Si l'article paraît de biais, son support l'est exactement autant : "
    "leurs bords, leurs poignées et leurs lignes fuient dans la même direction. Les objets proches et ceux du fond se décalent "
    "les uns par rapport aux autres, certains sortent du cadre, et on voit un peu le côté du meuble ou de l'article qu'on ne voyait pas.\n"
    "INTERDIT : reprendre le décor de la 1re photo tel quel et n'y faire pivoter, pencher, glisser ou déformer que l'article. Si on "
    "superpose les deux photos, le décor ne doit PAS coïncider.\n"
    "L'ARTICLE TIENT COMME EN VRAI : ce qui est accroché, noué, suspendu, fixé ou posé le reste exactement de la même façon, aux "
    "mêmes points d'attache ; un tissu pend à la verticale. Rien ne flotte, rien n'est de travers.\n"
    "C'EST LE MÊME ENDROIT ET LE MÊME OBJET : mêmes meubles, mêmes objets autour (même tasse, même plante, mêmes motifs, mêmes "
    "couleurs), même lumière qui vient du même côté de la pièce ; s'il y a une personne, la même, avec la même coiffure et la même "
    "tenue. N'ajoute aucun nouvel objet. Ce n'est PAS un gros plan (un zoom de la 1re photo existe déjà).\n"
    "Les photos de l'article servent à VÉRIFIER : si la 1re photo s'est trompée sur un détail (couleur, motif, forme, nombre "
    "d'éléments), corrige seulement ce détail d'après elles. N'invente jamais un côté qu'aucune photo de l'article ne montre : "
    "déplace-toi un peu moins, en restant sur les côtés connus.")

# Le déplacement du téléphone, tiré d'après le numéro de l'annonce (2 comptes n'ont pas toujours la même 3e photo)
DEPLACEMENTS = [
    "OÙ EST LE TÉLÉPHONE : décalé nettement vers la GAUCHE de l'article, à la même hauteur ; on le regarde de biais, à environ 35 ou 40 degrés.",
    "OÙ EST LE TÉLÉPHONE : décalé nettement vers la DROITE de l'article, à la même hauteur ; on le regarde de biais, à environ 35 ou 40 degrés.",
    "OÙ EST LE TÉLÉPHONE : décalé vers la GAUCHE et tenu plus haut ; on regarde l'article de biais (environ 30 degrés) et un peu en plongée.",
    "OÙ EST LE TÉLÉPHONE : décalé vers la DROITE et tenu plus haut ; on regarde l'article de biais (environ 30 degrés) et un peu en plongée.",
]


def photo3_vue(graine: int) -> str:
    return PHOTO3_VUE.format(deplacement=_pose(DEPLACEMENTS, graine) +
                             " Si la 1re photo est déjà prise de ce côté, passe de l'autre.")


def ce_que_montre(angle: str) -> str:
    """L'idée de l'IA pour la photo 3 : les anciennes analyses disent encore « l'objet tourné », on l'obtient en se déplaçant."""
    return ("CE QU'ON VOIT MIEUX SUR CETTE PHOTO : " + angle + ". Si cette phrase parle de tourner, retourner ou déplacer l'article, "
            "ne le fais pas : montre ce côté autant que le nouveau point de vue le permet, sans toucher à l'article.")


# Images de la photo 3 : seulement le produit et la photo 1 (le fond n'est plus joint, voir creer_photos_auto)
ENTETE3 = ["Les images jointes : les photos du PRODUIT (seulement pour le reproduire fidèlement) et, en DERNIER, la 1re "
           "photo de l'annonce, qui est la base à retoucher. S'il y a un tableau des tailles ou une image avec du texte, "
           "ignore-la."]
# Même chose quand la photo 3 est une nouvelle prise de vue (point de vue changé, ou bijou reposé sur un meuble)
ENTETE3_VUE = ["Les images jointes : la 1re photo de l'annonce (celle qui vient d'être créée), qui donne la PIÈCE, les objets autour et la "
               "lumière à garder ; s'il y en a d'autres, ce sont des photos du PRODUIT, seulement pour le reproduire fidèlement. S'il y a un "
               "tableau des tailles ou une image avec du texte, ignore-la."]


def _nom_produit(analyse, fiche):
    # Pas la couleur du site : pour les objets elle est souvent fausse (« Multicolore » pour une étagère blanche)
    return f"{analyse.get('type_article') or 'produit'}"


def _logement(compte: dict):
    """-> (texte qui décrit la photo du logement, 'scene' ou 'decor') ou ("", "") si le compte n'en a pas."""
    if compte.get("scene_fichier"):
        return compte.get("scene_description") or SCENE_DEFAUT, "scene"
    if compte.get("fond_fichier"):
        return compte.get("fond_description") or "", "decor"
    return "", ""


# ------------------------------------------------------------------ L'article en train de servir
# Demande d'Ethan du 2026-12-30 (canapé pour chat photographié vide) : le logiciel comprend à quoi sert l'article et le montre
# en train de servir. L'IA qui lit la fiche remplit « usage » et « utilisateur » ; rien de plus à payer.
PELAGES = {
    "chat": ["un chat européen tigré gris et brun, un peu de blanc sous le menton", "un chat noir ordinaire, poil court",
             "un chat roux tigré, poil court", "un chat noir et blanc, taches irrégulières", "un chat gris uni, poil court",
             "une chatte écaille de tortue, poil mi-long"],
    "chien": ["un chien croisé beige à poil court", "un chien croisé noir et feu", "un chien croisé blanc à taches marron",
              "un chien croisé brun à poil un peu ébouriffé"],
}


def animal_de(texte: str) -> str:
    """« chat », « chien » ou "" : le premier des deux cité dans le texte."""
    m = re.search(r"\b(?:(chat(?:te|on)?s?)|chien(?:ne)?s?|chiots?)\b", texte or "", re.I)
    return "" if not m else "chat" if m.group(1) else "chien"


def pelage(texte: str, compte: dict) -> str:
    """L'animal de la maison : toujours le même pour un compte (comme sa femme et son salon), différent d'un compte à l'autre."""
    espece = animal_de(texte)
    return _tirage(PELAGES[espece], (compte or {}).get("id") or 0, espece) if espece else ""


def utilisateur_de(analyse: dict, fiche: dict) -> str:
    """Qui se sert de l'article sur la photo. Les analyses d'avant la 4.53 ne le disent pas : on le déduit pour les animaux."""
    if analyse.get("utilisateur") is not None:
        return analyse["utilisateur"].strip().rstrip(".")
    noms = " ; ".join(str(x or "") for x in (analyse.get("titre_annonce"), analyse.get("type_article"), fiche.get("titre")))
    pour = re.search(r"\bpour (?:petits? |grands? )?(?:chat|chien|chiot)", noms, re.I)
    if analyse.get("famille") != "animaux" and not pour:
        return ""
    espece = animal_de(noms[pour.start():] if pour else noms)
    return f"un {espece}, qui se sert de l'article comme dans la vraie vie" if espece else \
        "l'animal à qui l'article est destiné, qui s'en sert comme dans la vraie vie"


ANIMAL_NATUREL = ("L'ANIMAL EST VRAI, PAS IA : un animal de compagnie banal, pris sur le vif au téléphone, détendu, qui ne pose pas et ne regarde "
                  "pas forcément l'objectif (yeux mi-clos ou tête posée s'il dort). Pelage normal avec ses irrégularités, ni lustré ni "
                  "trop parfait, pas de regard de dessin animé, pas de sourire, pas d'accessoire ni de vêtement. Anatomie exacte : "
                  "quatre pattes, une queue, deux oreilles, moustaches fines. Il est à sa vraie taille par rapport à l'article. Il PÈSE "
                  "sur l'article : le tissu s'enfonce sous lui, avec une ombre de contact ; il n'est jamais posé comme un autocollant.")
MAINS_NATURELLES = ("On ne voit que ce qui sert au geste (mains, avant-bras, pieds ou jambes), jamais un visage. Mains ordinaires, cinq doigts, prise "
                    "réaliste, ongles courts et simples, même lumière que la pièce.")


def _consigne_naturel(analyse: dict, qui: str) -> str:
    mains = bool(re.search(r"\b(?:mains?|pieds?|jambes?|bras|doigts?)\b", qui, re.I))
    animal = bool(animal_de(qui)) or "animal" in qui or (analyse.get("famille") == "animaux" and not mains)
    return "\n".join(([ANIMAL_NATUREL] if animal else []) + ([MAINS_NATURELLES] if mains or not animal else []))


def en_service(analyse: dict, fiche: dict) -> str:
    """Photo 1 d'un objet : à quoi il sert, et qui s'en sert sous nos yeux."""
    usage = (analyse.get("usage") or "").strip() or analyse.get("titre_annonce") or analyse.get("type_article") or fiche.get("titre") or ""
    texte = ("À QUOI SERT L'ARTICLE : " + usage.rstrip(".") + ". Quelqu'un qui fait défiler Vinted doit le comprendre au premier "
             "coup d'œil, sans lire le titre, et avoir envie de l'avoir chez lui : montre-le EN TRAIN DE SERVIR, dans un vrai moment "
             "de la vie de tous les jours.")
    qui = utilisateur_de(analyse, fiche)
    if not qui:
        return texte
    robe = analyse.get("pelage") or ""
    return texte + ("\nQUI S'EN SERT SUR LA PHOTO (OBLIGATOIRE, l'article montré vide est une photo ratée) : " + qui + "." +
                    (f" C'est l'animal de la maison : {robe}. Ce n'est PAS celui des photos du site ou des clients : elles "
                     "montrent seulement comment il s'installe." if robe else "") +
                    "\nL'ARTICLE RESTE LA VEDETTE : celui qui s'en sert est un peu décalé d'un côté et ne couvre pas plus d'un tiers de "
                    "l'article ; on voit nettement sa forme entière, ses bords et sa matière. Il ne cache que l'endroit qu'il touche : "
                    "c'est la seule exception à la règle « jamais caché ».\n" + _consigne_naturel(analyse, qui))


def encore_en_service(analyse: dict, fiche: dict) -> str:
    """Photo 3 : le même animal ou les mêmes mains que sur la 1re photo, jamais un deuxième."""
    qui = utilisateur_de(analyse, fiche)
    if not qui:
        return ""
    return ("TOUJOURS EN TRAIN DE SERVIR : sur la 1re photo, on voit " + qui + ". C'est LE MÊME ici (même pelage ou même peau, même "
            "taille), au même endroit sur l'article et dans la même posture, vu lui aussi depuis le nouveau point de vue. Un seul, "
            "jamais deux. S'il n'est pas sur la 1re photo, n'en ajoute pas. Il ne cache que l'endroit qu'il touche. " +
            _consigne_naturel(analyse, qui))


def _prompts_objet(analyse: dict, fiche: dict, compte: dict = None, graine: int = 0):
    """compte rempli = l'objet est posé sur un meuble du logement du compte et photographié de près ;
    compte vide = mise en situation propre à l'objet."""
    compte = compte or {}
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    situation = (analyse.get("mise_en_situation") or "").strip() or \
        SITUATIONS_DEFAUT.get(analyse.get("famille"), "posé sur un meuble en bois clair, dans une pièce lumineuse, avec un ou deux objets discrets autour") + "."
    angle = (analyse.get("second_angle") or "").strip() or \
        "le produit vu de trois quarts, avec son épaisseur et un de ses côtés"
    service3 = encore_en_service(analyse, fiche)
    vu, quoi = _logement(compte)
    if quoi:
        entete = [
            "Les images jointes peuvent être dans n'importe quel ordre :",
            "- " + maison(vu, quoi) + (" La personne qui figure sur la scène n'apparaît pas sur cette photo (sauf ses mains ou ses "
                                       "jambes, seulement si elles sont demandées plus bas)." if quoi == "scene" else ""),
            f"- TOUTES LES AUTRES photos montrent le PRODUIT à vendre ({nom}).",
            "- S'il y a un tableau des tailles, un schéma de dimensions ou une image avec du texte, ignore-la.",
            f"Le produit : {produit}",
        ]
        place = ("OÙ EST LE PRODUIT : la personne a posé le produit là où elle s'en sert vraiment, sur le meuble le plus logique pour ce "
                 "produit (table basse, meuble télé, bureau, commode, étagère, table de chevet, rebord de fenêtre…) PARMI "
                 "CEUX QU'ON VOIT SUR LA PHOTO DU FOND. Un produit qui se pose au sol (petite table, meuble, panier, lampe "
                 "sur pied) est posé au sol CONTRE un meuble ou un mur existant (à côté du canapé, près de la fenêtre), "
                 "jamais seul au milieu de la pièce. Sur le meuble ou autour du produit, seulement un ou deux objets de "
                 "la vie de cette personne. MISE EN SITUATION : garde ce qui montre à quoi sert l'article, et adapte seulement "
                 "le meuble, le décor et la lumière à ce logement : " + situation)
        cadrage_face = ("Cadrage : photo verticale 3:4 prise au smartphone, DE PRÈS (50 cm à 1,5 m selon la taille du "
                        "produit), face au produit, légèrement au-dessus : le PRODUIT EST AU CENTRE et REMPLIT 50 à 70 % de "
                        "l'image, c'est lui qu'on voit en premier. Le meuble se voit autour, et la pièce derrière seulement "
                        "en arrière-plan, un peu flou comme sur un téléphone normal (pas de flou artistique de studio). On ne voit pas "
                        "toute la pièce.")
    else:
        entete = [
            f"Les images jointes sont les photos produit de l'article à mettre en valeur ({nom}). Elles peuvent être dans "
            "n'importe quel ordre. S'il y a un tableau des tailles, un schéma de dimensions ou une image avec du texte, ignore-la.",
            f"Le produit : {produit}",
        ]
        place = "MISE EN SITUATION, comme chez une particulière qui vient de poser l'objet pour le vendre : " + situation
        cadrage_face = ("Cadrage : photo verticale 3:4 prise au smartphone, à environ 50 cm à 1 m, produit "
                        + _pose(ANGLES_OBJET, graine) + ".")
    face = "\n".join([
        "Crée UNE photo réaliste pour une annonce Vinted : le produit de face, photo toute simple prise au téléphone "
        "chez une particulière, pas une photo professionnelle.",
        *entete,
        en_service(analyse, fiche),
        place,
        "Le produit est la star de la photo : net, il remplit 50 à 70 % de l'image, éclairé comme le reste de la pièce. " + CENTRE +
        " Les objets autour restent discrets : ils donnent l'échelle et l'envie, sans cacher le produit ni lui voler la "
        "vedette. S'il éclaire ou affiche quelque chose (lampe, guirlande, veilleuse, écran), montre-le allumé.",
        cadrage_face,
        FIDELITE,
        RENDU_OBJET,
    ])
    dos = "\n".join([
        "Crée UNE 3e photo réaliste pour la même annonce Vinted.",
        *ENTETE3_VUE,
        f"Le produit : {produit}",
        photo3_vue(graine),
        ce_que_montre(angle),
        *([service3] if service3 else []),
        "Cadrage : photo verticale 3:4 au smartphone, à peu près à la même distance que la 1re ; le produit entier est visible et "
        "net, vers le centre.",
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
    compte rempli = dans le logement du compte (sans la femme) ; vide = mise en situation propre."""
    compte = compte or {}
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    porteur = (analyse.get("porteur") or "").strip() or "la personne à qui l'article est destiné"
    situation = (analyse.get("mise_en_situation") or "").strip()
    angle = (analyse.get("second_angle") or "").strip() or "l'article vu de dos ou de côté"
    vu, quoi = _logement(compte)
    if quoi:
        entete = [
            "Les images jointes peuvent être dans n'importe quel ordre :",
            "- " + maison(vu, quoi) + (" La femme qui figure sur la scène n'apparaît pas sur cette photo." if quoi == "scene" else ""),
            f"- TOUTES LES AUTRES photos montrent le PRODUIT ({nom}).",
            "- S'il y a un tableau des tailles, un schéma ou une image avec du texte, ignore-la.",
        ]
        decor = ("LIEU : un coin de ce logement qui convient à la scène." +
                 (" Idée de mise en situation, à adapter à ce logement sans le changer : " + situation if situation else ""))
    else:
        entete = [
            f"Les images jointes sont les photos produit de l'article ({nom}), dans n'importe quel ordre. S'il y a un "
            "tableau des tailles, un schéma ou une image avec du texte, ignore-la.",
        ]
        decor = "MISE EN SITUATION : " + (situation or "un intérieur simple, lumineux et cohérent avec l'article, légèrement flou.")
    attitude = _pose(ATTITUDES_AUTRE, graine)
    if analyse.get("pelage"):
        porteur += f" (l'animal de la maison : {analyse['pelage']})"
    vetement = analyse.get("type") == "vetement" or analyse.get("famille") in ("vetement", "chaussures")
    face = "\n".join([
        f"Crée UNE photo réaliste pour une annonce Vinted : {porteur} porte (ou utilise) le produit, qui est la star de la photo, vu de face.",
        *entete,
        f"Le produit : {produit}",
        decor,
        f"QUI LE PORTE : {porteur}, {attitude}. Attitude naturelle et vivante, jamais figée ni raide, pas de pose de "
        "mannequin ; pour une personne, mains et doigts anatomiquement corrects ; pour un animal, posture réaliste et "
        "détendue. Le produit est porté à la bonne taille, il tombe de façon réaliste et n'est jamais caché.",
        *([ANIMAL_NATUREL] if analyse.get("pelage") else []),
        "Le produit est net et éclairé comme le reste de la pièce. " + CENTRE +
        ("" if vetement else " Il occupe une grande partie de l'image. Photo verticale 3:4 prise au smartphone."),
        *([cadrage_serre(analyse, "la personne qui le porte")] if vetement else []),
        FIDELITE,
        RENDU,
        *([RAPPEL_CADRAGE] if vetement else []),
    ])
    dos = "\n".join([
        "Crée UNE 3e photo réaliste pour la même annonce Vinted.",
        *(ENTETE3 if vetement else ENTETE3_VUE),
        f"Le produit : {produit}",
        # Vêtement : le porteur se tourne. Objet utilisé par quelqu'un (panier du chat, jouet) : c'est le téléphone qui bouge.
        *([PHOTO3 + f" Même porteur : {porteur}, qui s'est simplement retourné ou tourné sur place.",
           "CE QUE MONTRE CETTE PHOTO : " + angle + "."] if vetement else
          [photo3_vue(graine) + f" Toujours avec {porteur}.", ce_que_montre(angle)]),
        "Photo verticale 3:4 au smartphone ; le produit entier est visible et net.",
        FIDELITE,
        RENDU,
    ])
    return face, dos


def _personne(compte: dict, nom: str, defaut_decor: str) -> tuple:
    """-> (lignes d'en-tête qui désignent les images, consigne sur la personne et le lieu)."""
    vu, quoi = _logement(compte)
    if quoi == "scene":
        pieces = [
            "- " + maison(vu, "scene", False) + " C'est aussi elle qui donne LA PERSONNE : la femme qu'on y voit.",
            f"- TOUTES LES AUTRES photos montrent l'ARTICLE à vendre ({nom}).",
        ]
        personne = ("LA PERSONNE : exactement la même femme que sur la scène (même peau, même morphologie, même silhouette, même "
                    "couleur et même longueur de cheveux). Sa tenue et sa pose de la scène ne comptent pas : elle porte "
                    "l'article et le look du jour décrits plus bas.")
        return pieces, personne
    pieces = []
    if compte.get("fond_fichier"):
        pieces.append("- " + maison(compte.get("fond_description") or "", "decor", False))
    if compte.get("modele_fichier"):
        pieces.append(f"- la photo d'une femme seule ({compte.get('modele_description') or 'tenue neutre'}) = LA PERSONNE "
                      "(garde sa peau, sa silhouette, la couleur et la longueur de ses cheveux)")
    pieces.append(f"- toutes les autres photos = l'ARTICLE à vendre ({nom})")
    personne = []
    if not compte.get("fond_fichier"):
        personne.append("Logement : " + (compte.get("fond_description") or defaut_decor) + ".")
    if not compte.get("modele_fichier"):
        personne.append("La personne : " + (compte.get("modele_description") or "une femme européenne d'une vingtaine "
                        "d'années, naturelle, cheveux châtains") + ".")
    return pieces, " ".join(personne)


def _prompts_accessoire(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    famille = analyse.get("famille")
    bijou = style_de(analyse) == "bijou"
    porte = (analyse.get("mise_en_situation") or "").strip() or {
        "chaussures": "Elle porte les chaussures et prend ses pieds en photo d'en haut, debout sur le sol de son logement "
                      "(sans miroir).",
        "sac": "Le sac posé sur un meuble du logement, pris de près.",
    }.get(famille, "Elle porte l'accessoire de façon naturelle ; cadrage serré sur l'accessoire.")
    angle = (analyse.get("second_angle") or "").strip() or {
        "chaussures": "les chaussures vues de côté, avec le profil et le talon",
        "sac": "le sac vu de trois quarts, avec son côté et son épaisseur",
    }.get(famille, "l'accessoire porté, vu de trois quarts")
    pieces, personne = _personne(compte, nom, "une chambre simple et lumineuse")
    entete = ["Les images jointes peuvent être dans n'importe quel ordre :", *pieces,
              "- S'il y a un tableau des tailles ou une image avec du texte, ignore-la."]
    look = look_du_jour(graine, "accessoire")
    face = "\n".join([
        "Crée UNE photo réaliste pour une annonce Vinted : une femme qui porte le produit chez elle ; le produit est la star "
        "de la photo, vu de face.",
        *entete, personne, look,
        "COMMENT ELLE LE PORTE : " + porte,
        "Son attitude : geste naturel et vivant, comme saisi sur le vif (une main qui ajuste l'anse ou le bracelet, le poids "
        "sur une jambe), jamais figée ni raide ; mains et doigts anatomiquement corrects ; pas de rendu lisse d'image générée "
        "par IA.",
        ("Le visage est coupé ou hors champ (on peut voir la coiffure) ; " if bijou else
         "Le visage n'est jamais visible (caché par le téléphone, coupé ou hors champ) ; ") +
        "le produit est net et éclairé comme le reste de la pièce. " + CENTRE,
        cadrage_serre(analyse, "la femme"),
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
        RAPPEL_CADRAGE,
    ])
    dos = "\n".join([
        "Crée UNE 3e photo réaliste pour la même annonce Vinted.",
        *ENTETE3_VUE,
        photo3_vue(graine),
        ce_que_montre(angle),
        "Photo verticale 3:4 au smartphone, à peu près à la même distance que la 1re ; le produit entier est visible et net, dans le "
        "même logement.",
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
    ])
    return face, dos


ZONES_BIJOU = {
    "bracelet": "son POIGNET et le dos de sa main",
    "montre": "son POIGNET et le dos de sa main",
    "bague": "sa MAIN, doigts détendus",
    "collier": "son COU et le haut de sa poitrine, du menton à la clavicule (on ne voit ni les yeux ni le nez)",
    "pendentif": "son COU et le haut de sa poitrine, du menton à la clavicule (on ne voit ni les yeux ni le nez)",
    "boucle": "son OREILLE et le côté de son cou, cheveux ramenés derrière l'oreille (on ne voit pas les yeux)",
    "chaîne de cheville": "sa CHEVILLE et son pied nu",
}


def zone_bijou(analyse: dict) -> str:
    for k in ("type_article", "description_visuelle"):   # le type d'article d'abord, la description ensuite
        texte = str(analyse.get(k) or "").lower()
        for mot, zone in ZONES_BIJOU.items():
            if mot in texte:
                return zone
    return "la partie du corps où se porte le bijou (poignet, main, cou ou oreille)"


def _prompts_bijou(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Bijou : photo 1 = porté, cadré SEULEMENT sur le poignet, le cou, l'oreille ou la main du mannequin, le logement un
    peu visible derrière ; photo 3 = posé sur un meuble du logement (table basse, commode…), comme on le pose pour le vendre."""
    produit = analyse.get("description_visuelle") or fiche.get("titre", "")
    nom = _nom_produit(analyse, fiche)
    zone = zone_bijou(analyse)
    pieces, personne = _personne(compte, nom, "une chambre simple et lumineuse")
    entete = ["Les images jointes peuvent être dans n'importe quel ordre :", *pieces,
              "- S'il y a un tableau des tailles ou une image avec du texte, ignore-la."]
    look = look_du_jour(graine, "accessoire")
    face = "\n".join([
        "Crée UNE photo réaliste pour une annonce Vinted : le bijou PORTÉ, en gros plan, chez elle.",
        *entete, personne, look,
        "CADRAGE : on ne voit PAS la femme en entier, seulement " + zone + ", avec un peu de son logement flou derrière "
        "(un bout de canapé, de meuble ou de fenêtre). Le bijou est net, éclairé comme le reste de la pièce, AU CENTRE EXACT de l'image et occupe "
        "une bonne partie de la photo, à sa taille réelle par rapport à la peau et aux doigts. Photo verticale 3:4 prise au "
        "smartphone, comme une vraie personne qui prend son bijou en photo : geste naturel (main posée sur la cuisse, sur "
        "un accoudoir, doigts qui touchent le collier), mains et doigts anatomiquement corrects, peau naturelle avec son "
        "grain, pas de rendu lisse d'IA.",
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
    ])
    dos = "\n".join([
        "Crée UNE 3e photo réaliste pour la même annonce Vinted : le bijou POSÉ chez elle.",
        *ENTETE3_VUE,
        "Garde le même logement, la même lumière et les mêmes couleurs que la 1re photo ; n'invente aucun objet.",
        "CE QUE MONTRE CETTE PHOTO : le bijou retiré et posé à plat sur un meuble de son logement (table basse, commode, "
        "table de chevet, rebord de fenêtre), éventuellement sur une petite coupelle ou un tissu simple, vu de près "
        "(30 à 50 cm), légèrement en plongée. Personne sur la photo. Le meuble et un peu de la pièce se devinent autour, "
        "flous. Le bijou entier est visible et net, sous un autre angle que sur la photo 1 (on voit le fermoir s'il y en a).",
        f"Le produit : {produit}",
        FIDELITE,
        RENDU,
    ])
    return face, dos


def _prompts_vetement(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Photo 1 : de face, dans le décor du mannequin mais cadrée de près sur l'article (sans miroir). Photo 3 : de dos, retouche de la photo 1. Gemini mélange l'ordre des images :
    on désigne chaque image par ce qu'on y voit, jamais par son numéro."""
    article = analyse.get("description_visuelle") or fiche.get("titre", "")
    couleur = fiche.get("couleur")
    nom_article = f"{analyse.get('type_article') or 'article'}" + (f" {couleur}" if couleur else "")
    pieces, personne = _personne(compte, nom_article,
                                 "une chambre simple et lumineuse, murs blancs, parquet clair, une plante")
    look = look_du_jour(graine, "porte")

    def prompt(vue):
        if vue == "face":
            titre = "Crée UNE photo réaliste pour une annonce Vinted : une femme qui porte l'article chez elle, vue de face."
            pose = cadrage_serre(analyse, "la femme") + "\nPose : " + _pose(POSES_FACE, graine) + ".\n" + CENTRE + "\n" + NATUREL
        else:
            titre = "Crée UNE 3e photo réaliste pour la même annonce Vinted : la même femme, vue de DOS."
            pose = (PHOTO3 + "\nSEUL CHANGEMENT : elle s'est retournée SUR PLACE et montre son DOS à l'objectif : même "
                    "endroit, même décor derrière elle, même cadrage, PAS de miroir et pas d'image inversée. Pose : "
                    + _pose(POSES_DOS, graine) + ". Cheveux ramenés devant "
                    "l'épaule s'ils cachent le dos de l'article. Sers-toi de la photo de dos de l'article. S'il n'y en a "
                    "AUCUNE parmi les images jointes, n'invente pas le dos : elle reste au même endroit mais se tient de trois "
                    "quarts ou de profil, pour montrer seulement ce qu'on connaît de l'article.\n" + NATUREL)
        if vue == "face":
            images = ["Les images jointes peuvent être dans n'importe quel ordre :", *pieces,
                      "- S'il y a un tableau des tailles ou une image avec du texte, ignore-la.", personne, look]
        else:
            images = list(ENTETE3)
        return "\n".join([
            titre,
            *images,
            pose,
            f"L'article : {article}" + (f" Couleur : {couleur}." if couleur else ""),
            "ARTICLE ABSOLUMENT IDENTIQUE AU SITE (règle n°1, plus importante que tout le reste) : observe attentivement TOUTES "
            "les photos produit jointes et reproduis l'article comme une copie conforme : même couleur exacte (même nuance), "
            "même coupe, même longueur, même motif (taille, couleurs et disposition des motifs), même matière et même "
            "transparence, mêmes détails en même nombre (boutons, coutures, volants, col, manches, poches, ceinture, "
            "lacets). Ne réinterprète pas, n'« améliore » pas, n'invente rien et ne retire rien. Si la description écrite ne "
            "correspond pas aux photos, ce sont TOUJOURS les photos qui ont raison. L'article doit être entièrement visible, "
            "ni caché par les cheveux, ni par le téléphone, ni par un sac ou une veste.",
            RIEN_INVENTE,
            INTEGRE,
            "Rendu : vraie photo prise à l'iPhone, lumière naturelle douce, légère imperfection naturelle, pas de rendu studio ni "
            "retouché, sans texte, sans logo, sans filigrane ajoutés.",
            AESTHETIC,
            *([RAPPEL_CADRAGE] if vue == "face" else []),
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
    if a["statut"] == "programmee":          # photo changée pendant l'attente (chauffage) : elle quitte la file et se revérifie
        db.maj("annonces", annonce_id, statut="a_photographier")
    # nouvelle photo = à revérifier (contrôle IA puis employée)
    db.maj("annonces", annonce_id, **{f"photo_{vue}": nom, "photos_en_ligne": [], "verif": ""})
    if vue == "face":
        photo_zoom(nom)                                  # photo 2 : zoom de la photo 1, sans API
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
    if db.reglage("publier_auto") == "1" and not attend_verification(a) and not a.get("remplace_vinted_id"):
        lancer(publier_plusieurs, [annonce_id], False)


def verification_active() -> bool:
    return db.reglage("verification") != "0"


def attend_verification(a: dict) -> bool:
    if a.get("remplace_vinted_id"):
        return False                # modification d'une annonce en ligne : elle attend le clic « Remplacer sur Vinted »
    return verification_active() and (a.get("verif") or "") != "ok"


ATTENTE_VERIF = "En attente de vérification (onglet « Vérification »)"


_verrou_photos = threading.Lock()   # une photo Gemini à la fois (évite les refus « trop de demandes »)
PHOTOS_EN_COURS = set()             # annonces dont les photos automatiques sont en train d'être créées

SUITE_DOS = ("\nLA DERNIÈRE IMAGE JOINTE est la 1re photo de cette annonce : c'est la base à RETOUCHER. Tout y reste "
             "identique (décor, objets, lumière, personne, coiffure, tenue, cadrage) ; seul le produit change d'angle comme "
             "demandé ci-dessus. Les autres images jointes servent à vérifier que le produit reste fidèle.")
SUITE_VUE = ("\nL'IMAGE 1 est la 1re photo de cette annonce : la nouvelle photo est prise DANS CETTE PIÈCE-LÀ. Ce n'est PAS une image à "
             "retoucher. Refais toute l'image depuis le nouveau point de vue demandé ci-dessus : le décor et "
             "l'article changent d'angle ENSEMBLE. Avant de rendre l'image, compare avec l'IMAGE 1 : un acheteur doit reconnaître au premier "
             "coup d'œil la même pièce (sol, murs, meubles, plantes, objets). Si le décor vient d'une autre image, recommence.")


def est_retouche(prompt_dos: str) -> bool:
    """Photo 3 d'un article porté : la personne se tourne, le décor ne bouge pas (retouche de la 1re). Sinon : nouvelle prise de vue."""
    return "une RETOUCHE de la 1re photo" in prompt_dos


def _nos(liste: list) -> str:
    return (f"IMAGE {liste[0]}" if len(liste) == 1 else f"IMAGES {liste[0]} à {liste[-1]}")


def prompt_api(prompt: str, roles: list, consigne: str = "") -> str:
    """Prompt envoyé à l'API : là, l'ordre des images est sûr, donc chaque image est désignée par son numéro et son rôle
    (conseil d'OpenAI et de Google). roles = "logement", "article" ou "photo1", dans l'ordre d'envoi. Le contrôle final
    est toujours la dernière chose lue, même pour une annonce préparée avant cette version."""
    prompt = prompt.replace(CONTROLE_FINAL, "").rstrip()
    prompt = prompt.replace("Les images jointes peuvent être dans n'importe quel ordre :", "Les images jointes :") \
        .replace(" Elles peuvent être dans n'importe quel ordre.", "").replace(", dans n'importe quel ordre.", ".")
    par_role = {}
    for i, role in enumerate(roles, 1):
        par_role.setdefault(role, []).append(i)
    lignes = ["RÔLE DE CHAQUE IMAGE, dans l'ordre d'envoi :"]
    if par_role.get("logement"):
        lignes.append(f"- {_nos(par_role['logement'])} : le logement et / ou la personne du compte. Rien ici ne décrit l'article à vendre : "
                      "un vêtement ou un objet visible dessus n'est PAS l'article.")
    if par_role.get("article"):
        lignes.append(f"- {_nos(par_role['article'])} : L'ARTICLE À VENDRE, à suivre pour sa forme, sa couleur, son motif, sa "
                      "matière et ses détails, jamais pour son éclairage ni son fond.")
    if par_role.get("photo1"):
        lignes.append(f"- {_nos(par_role['photo1'])} : la 1re photo de l'annonce, " + (
            "BASE À RETOUCHER : même scène, même lumière, et le même article, simplement tourné avec la personne qui le porte."
            if est_retouche(prompt) else
            "LA PIÈCE où se passe la photo : même sol, mêmes murs, mêmes meubles, mêmes objets, même lumière. Seul le point de vue change."))
    return prompt + consigne + "\n\n" + "\n".join(lignes) + "\n\n" + CONTROLE_FINAL


def moteur_photos():
    """-> (module, modèle) du moteur choisi dans Réglages : Gemini (Google) ou ChatGPT (OpenAI)."""
    from . import chatgpt, gemini
    if db.reglage("photos_moteur") == "openai":
        return chatgpt, db.reglage("openai_modele") or chatgpt.MODELE_DEFAUT
    return gemini, db.reglage("gemini_modele") or gemini.MODELE_DEFAUT


def photos_auto_actives() -> bool:
    """Depuis la 4.11, les photos passent toujours par l'API dès qu'une clé (Gemini ou OpenAI) est réglée.
    Sans clé, l'annonce attend dans « Photos » (prompt à copier, en secours)."""
    mod, _ = moteur_photos()
    return bool(mod.cle())


ESSAIS_PHOTOS = {}                  # annonce -> nombre d'échecs des photos API (on réessaie 3 fois en tout)
MAX_ESSAIS_PHOTOS = 3


def programmer_photos(annonce_id: int):
    """Met l'annonce dans la file des photos API. La demande est notée dans la base : si le serveur redémarre
    (mise à jour, Railway qui relance), les photos sont relancées toutes seules (relancer_photos_en_attente)."""
    if annonce_id in PHOTOS_EN_COURS:
        return
    PHOTOS_EN_COURS.add(annonce_id)      # affiché tout de suite « photos en cours » dans le site
    db.maj("annonces", annonce_id, photos_attente=1, photos_main=0)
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
            # Photo 3 = à partir de la photo 1 : on n'envoie plus le fond (sinon l'IA recompose un autre décor)
            roles = ["article" if "article" in nom else "logement" for nom, _ in fichiers]
            produit = [(o, gemini.type_image(o)) for nom, o in fichiers if "article" in nom] or images
            roles3 = (["article"] * len(produit) if "article" in roles else roles) + ["photo1"]
            nouvelle_vue = not est_retouche(a["prompt_dos"])
            if nouvelle_vue:
                # Nouvelle prise de vue : la photo 1 passe en tête, et les photos d'avis ne partent plus. Elles montrent l'article dans
                # le salon d'un client, déjà vu de biais : l'IA les recopiait avec leur décor (tapis du 30/12). La photo 1, faite à partir
                # d'elles, montre déjà le vrai article.
                produit = [(o, gemini.type_image(o)) for nom, o in fichiers if "article" in nom and "avis" not in nom]
                roles3 = ["photo1"] + ["article"] * len(produit)
            consigne = ""
            if a.get("consigne_photos"):
                consigne = ("\nCORRECTION DEMANDÉE (une 1re version a été refusée à la vérification) : " + a["consigne_photos"] +
                            " Corrige ce point en priorité, tout en respectant toutes les autres consignes.")
            cout = 0.0
            if a["photo_face"] and (IMAGES / a["photo_face"]).is_file():
                face = (IMAGES / a["photo_face"]).read_bytes()
            else:
                face = moteur.generer_image(prompt_api(a["prompt_face"], roles, consigne), images, modele)
                cout += moteur.prix(modele)
                enregistrer_photo(annonce_id, "face", face, _ext(face))
            if not a["photo_dos"]:
                photo1 = [(face, gemini.type_image(face))]
                dos = moteur.generer_image(prompt_api(a["prompt_dos"], roles3, consigne + (SUITE_VUE if nouvelle_vue else SUITE_DOS)),
                                           photo1 + produit if nouvelle_vue else produit + photo1, modele)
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


# ---------------------------------------------------------------- Photo 2 : le zoom (sans API, gratuit)

ZOOM_DEFAUT = 2.0      # 2 = on garde le centre de la photo 1 sur ½ de la largeur et ½ de la hauteur (¼ de la photo)


def facteur_zoom() -> float:
    """Réglage « zoom_photo » : 1 = pas de zoom (2 photos seulement), 1,5 à 4 = plus ou moins serré."""
    try:
        f = float(str(db.reglage("zoom_photo") or ZOOM_DEFAUT).replace(",", "."))
    except ValueError:
        f = ZOOM_DEFAUT
    return 1.0 if f <= 1 else min(f, 4.0)


def zoomer(octets: bytes, facteur: float) -> bytes:
    """Recadre le centre de la photo (facteur 2 = ½ largeur × ½ hauteur) et le remet à la taille de la photo d'origine.
    -> octets JPEG. Le produit est demandé au centre exact de la photo 1, donc le centre le montre de plus près."""
    import io
    from PIL import Image
    with Image.open(io.BytesIO(octets)) as im:
        im = im.convert("RGB")
        l, h = im.size
        cl, ch = l / facteur, h / facteur
        x, y = (l - cl) / 2, (h - ch) / 2
        boite = (round(x), round(y), round(x + cl), round(y + ch))
        zoom = im.resize((l, h), Image.LANCZOS, box=boite)
        sortie = io.BytesIO()
        zoom.save(sortie, "JPEG", quality=92)
        return sortie.getvalue()


def photo_zoom(nom_face: str, creer: bool = True) -> str:
    """Nom du fichier de la photo 2 (zoom de la photo 1), fabriqué au premier besoin (si creer) ; "" si pas de zoom
    (réglage à 1, photo 1 absente, ou outil d'image pas encore installé)."""
    f = facteur_zoom()
    if not nom_face or f <= 1 or not (IMAGES / nom_face).is_file():
        return ""
    nom = f"{nom_face.rsplit('.', 1)[0]}-zoom{f:g}.jpg"
    if (IMAGES / nom).is_file():
        return nom
    if not creer:
        return ""
    try:
        (IMAGES / nom).write_bytes(zoomer((IMAGES / nom_face).read_bytes(), f))
    except Exception as e:  # noqa : sans zoom, l'annonce part avec 2 photos au lieu de 3
        log_erreur("zoom de la photo", e)
        return ""
    return nom


def photos_faites(a: dict) -> dict:
    """Toutes les photos de l'annonce, même retirées, dans l'ordre normal : face, zoom (de la face), dos (autre angle)."""
    toutes = {"face": a["photo_face"], "zoom": photo_zoom(a["photo_face"]), "dos": a["photo_dos"]}
    return {k: n for k, n in toutes.items() if n}


def choix_photos(a: dict) -> list:
    """Les photos gardées, dans l'ordre choisi dans « Vérification ». Le choix ne vaut que pour les photos sur lesquelles
    il a été fait : dès qu'une photo est refaite, on revient aux 3 photos dans l'ordre normal."""
    faites = photos_faites(a)
    choix = json.loads(a.get("photos_choix") or "{}")
    if choix and choix["pour"] == [a["photo_face"], a["photo_dos"]]:
        return [k for k in choix["ordre"] if k in faites] or list(faites)
    return list(faites)


def noms_photos(a: dict) -> list:
    """Les photos qui partent sur Vinted, dans l'ordre."""
    faites = photos_faites(a)
    return [faites[k] for k in choix_photos(a)]


def garder_photos(annonce_id: int, ordre: list):
    """Retire des photos ou change leur ordre. Aucun fichier n'est effacé : une photo retirée peut être remise."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not a:
        raise ValueError("Annonce introuvable.")
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà envoyée : impossible de changer ses photos.")
    faites = photos_faites(a)
    if not isinstance(ordre, list) or any(k not in faites for k in ordre) or len(set(ordre)) != len(ordre):
        raise ValueError("Ces photos ont changé : actualise la page.")
    if not ordre:
        raise ValueError("Il faut garder au moins une photo.")
    choix = "" if ordre == list(faites) else {"pour": [a["photo_face"], a["photo_dos"]], "ordre": ordre}
    db.maj("annonces", annonce_id, photos_choix=choix, photos_en_ligne=[])     # à renvoyer dans le nouvel ordre


def refaire_photos(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà envoyée.")
    db.maj("annonces", annonce_id, photo_face="", photo_dos="", photos_en_ligne=[], statut="a_photographier", verif="")
    if a["titre_base"]:
        refaire_prompts(annonce_id)      # toujours les consignes du moment, même pour une annonce préparée avant une mise à jour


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


def choisir_variante(produit_id: int, nom: str, photos_voulues=None) -> list:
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
    if photos_voulues is not None:
        poser_photos(fiche, photos_voulues)
    elif avant != nom:
        fiche.pop("photos_choisies", None)       # choisies pour l'autre variante : elles ne montrent plus le bon article
    if avant != nom or photos_voulues is not None:
        fiche.pop("verdict_avis", None)          # la comparaison ne vaut que pour la variante et les photos du choix automatique
    db.maj("produits", produit_id, donnees=fiche, taille_demandee=nom[:MAX_VARIANTE], prix_achat_manuel=0, variante_auto_faite="", choix_auto="")
    if avant and avant != nom:
        # Autre variante = autre article (taille, nombre de niveaux, modèle) : texte, prix ET photos se refont entièrement
        db.ex("UPDATE annonces SET statut = 'variante', photo_face = '', photo_dos = '', photos_en_ligne = '[]', maj = ? "
              "WHERE produit_id = ? AND statut IN ('a_photographier', 'prete', 'programmee', 'echec')", (time.time(), produit_id))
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
    for a in db.q("SELECT * FROM annonces WHERE produit_id = ? AND statut IN ('a_photographier', 'prete', 'programmee', 'echec', 'annulee')",
                  (produit_id,)):
        champs = {"erreur": "" if a["erreur"].startswith(("Choisis la variante", "Photos auto")) else a["erreur"],
                  # rédigée à l'instant (elle attendait ce choix) : son prix vient d'être posé
                  "prix": a["prix"] if a["remplace_vinted_id"] or a["id"] in [x["id"] for x in en_attente] else prix_vente(prix_achat_produit(p), regl)}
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


def valider_choix(produit_id: int, nom: str = "", photos_voulues=None):
    """Variante ET photos choisies ensemble : ce qui attendait ce choix se rédige, puis ses photos se font."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if p["statut"] != "lu":
        raise ValueError("La fiche produit n'a pas encore été lue.")
    actuelle = (variante_de(fiche, demande_du_produit(p)) or {}).get("nom", "")
    if len(fiche.get("variantes") or []) > 1:
        if not nom and not actuelle:
            raise ValueError("Choisis d'abord la variante.")
        if nom and nom != actuelle:
            choisir_variante(produit_id, nom, photos_voulues or [])
            return
    choisir_photos(produit_id, photos_voulues or [])
    if db.q1("SELECT 1 FROM annonces WHERE produit_id = ? AND statut = 'variante'", (produit_id,)):
        db.ex("UPDATE annonces SET statut = 'generation', erreur = '', maj = ? WHERE produit_id = ? AND statut = 'variante'",
              (time.time(), produit_id))
        lancer(generer, produit_id)


def choisir_couleur(produit_id: int, lien: str):
    """Autre couleur (Shein : une page par couleur) : on relit la page de cette couleur pour avoir SES photos et SON prix."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    if lien not in {c["lien"] for c in fiche.get("couleurs_dispo") or []}:
        raise ValueError("Couleur inconnue.")
    db.maj("produits", produit_id, lien=lien, goods_id=goods_id_de(lien), statut="lecture", erreur="", taille_demandee="",
           prix_achat_manuel=0)
    db.ex("UPDATE annonces SET statut = 'lecture', erreur = '', photo_face = '', photo_dos = '', photos_en_ligne = '[]', maj = ? "
          "WHERE produit_id = ? AND statut IN ('variante', 'a_photographier', 'prete', 'programmee', 'echec', 'annulee')", (time.time(), produit_id))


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
                  "AND statut IN ('a_photographier', 'prete', 'programmee', 'echec', 'annulee')", (produit_id,)):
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


STATUTS_PRIX_MODIFIABLE = ('a_photographier', 'prete', 'programmee', 'echec', 'annulee', 'bloquee')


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
    if a.get("remplace_vinted_id"):
        raise ValueError("C'est la modification d'une annonce en ligne : elle reste sur le même compte.")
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


def attend_suppression(a: dict) -> bool:
    """Modification en ligne dont l'ancienne annonce reste à supprimer : l'effacer d'ici laisserait un doublon sur Vinted."""
    return a["statut"] == "publiee" and a.get("modif_etat") == "validee"


def supprimer_produit(produit_id: int) -> dict:
    """Supprime un produit et toutes ses annonces de la liste (rien n'est supprimé sur Vinted).
    Les annonces en file Scalency sont d'abord retirées de la file."""
    gardes = 0
    for a in db.q("SELECT * FROM annonces WHERE produit_id = ?", (produit_id,)):
        if a["statut"] == "envoi" or attend_suppression(a):
            gardes += 1
            continue
        if a["statut"] == "en_file" and a["job_id"]:
            try:
                scalency.annuler(a["job_id"])
                chauffage.rendre_place(a["job_id"])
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
    premiere = not db.q1("SELECT id FROM comptes LIMIT 1")
    for c in liste:
        statut, detail = etat_compte(c)
        db.ex("INSERT INTO comptes(id, login, relie, statut, statut_detail, statut_maj) VALUES (?, ?, ?, ?, ?, ?) "
              "ON CONFLICT(id) DO UPDATE SET login = excluded.login, relie = excluded.relie, statut = excluded.statut, "
              "statut_detail = excluded.statut_detail, statut_maj = excluded.statut_maj",
              (c["id"], c.get("login") or c["id"], 1 if c.get("linked") else 0, statut, detail, now))
    chauffage.chauffer_nouveaux(premiere)       # tout nouveau compte commence en chauffage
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
                  "AND a.statut IN ('en_file', 'variante', 'a_photographier', 'prete', 'programmee', 'echec', 'annulee')"):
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
                      "SUM(CASE WHEN a.statut = 'programmee' THEN 1 ELSE 0 END) AS attente, "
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
                    "en_file": compte_st("en_file"), "programmee": compte_st("programmee")},
        "activite": activite, "comptes": par_compte,
    }


def doublon(a: dict, p: dict, cache: dict):
    """Vrai si cet article est déjà en ligne ou en file sur ce compte."""
    sku = sku_de(p)
    remplacee = a.get("remplace_vinted_id") or ""       # modification : l'annonce qu'elle remplace n'est pas un doublon
    autres = db.q("SELECT a.id FROM annonces a JOIN produits p ON p.id = a.produit_id WHERE a.compte_id = ? AND a.id NOT IN (?, ?) "
                  "AND (? = '' OR a.vinted_id != ?) "
                  "AND a.statut IN ('envoi', 'en_file', 'publiee') AND (p.sku = ? OR (p.goods_id != '' AND p.goods_id = ?))",
                  (a["compte_id"], a["id"], a.get("remplace_annonce_id") or 0, remplacee, remplacee, p["sku"] or "-", p["goods_id"] or "-"))
    if autres:
        return f"déjà envoyé sur ce compte (annonce n°{autres[0]['id']})"
    cle = a["compte_id"]
    if cle not in cache:
        skus = []                    # (n° Vinted, SKU)
        cache["parties", cle] = scalency.supprimees(cle)
        for it in scalency.annonces_du_compte(cle):
            if it.get("sku") and str(it.get("id")) not in cache["parties", cle]:
                skus.append((str(it.get("id")), it["sku"]))
        for j in scalency.demandes_actives(cle):
            s = (j.get("refs") or {}).get("sku")
            if s and j.get("type") != "delete":      # une suppression en attente porte le SKU de l'annonce qui s'en va
                skus.append(("", s))
        cache[cle] = skus
    if any(s == sku and not (remplacee and i == remplacee) for i, s in cache[cle]):
        return "déjà en ligne ou en file sur ce compte (vérifié dans Scalency)"
    if remplacee:
        from . import modifier
        return modifier.deja_masquee(a, sku, cache.get(("parties", cle), ()))
    return ""


def urls_photos(a: dict) -> list:
    deja = json.loads(a["photos_en_ligne"] or "[]")
    noms = noms_photos(a)
    if len(deja) == len(noms):
        return deja
    urls = []
    for i, nom in enumerate(noms, 1):
        contenu, ext = photos.alleger((IMAGES / nom).read_bytes(), nom.rsplit(".", 1)[-1])
        urls.append(photos.envoyer(contenu, ext, f"annonce{a['id']}-{i}"))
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


def espacement() -> float:
    try:
        return max(0, float(db.reglage("espacement_min") or 0))
    except ValueError:
        return 20


def pas_prete(a: dict) -> bool:
    """Vrai (et la raison est écrite sur l'annonce) s'il manque quelque chose avant de pouvoir partir."""
    pb = verifier(a)
    if pb:
        db.maj("annonces", a["id"], statut="echec" if a["statut"] not in ("a_photographier", "bloquee") else a["statut"],
               erreur="À compléter : " + ", ".join(pb))
        return True
    if attend_verification(a):
        if a["statut"] == "programmee":
            db.maj("annonces", a["id"], statut="prete", erreur=ATTENTE_VERIF)
        elif a["erreur"] != ATTENTE_VERIF:
            db.maj("annonces", a["id"], erreur=ATTENTE_VERIF)
        return True
    return False


A_VERIFIER = ("verify", "maybe")     # Vinted a bloqué l'envoi (captcha) : Scalency ne sait pas si l'annonce est passée, et n'y touche plus


def _heure(iso) -> float:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


def demande_bloquee(j: dict) -> bool:
    """Demande arrêtée « à vérifier » : elle ne repartira jamais toute seule. (Le même statut passe aussi brièvement
    pendant un envoi normal : sans heure de fin, on attend 6 heures avant de la dire bloquée.)"""
    return j.get("status") in A_VERIFIER and bool(j.get("done_at") or time.time() - _heure(j.get("updated_at")) > 6 * 3600)


def dressing_relu(items: list, depuis: float) -> bool:
    """Scalency a-t-il relu ce compte après « depuis » ? On le voit à une annonce mise à jour après cette heure, mais pas
    à une annonce tout juste publiée (elle est ajoutée sans que le reste du dressing soit relu)."""
    for x in items:
        lue = _heure(x.get("updated_at"))
        publiee = time.time() - float(x["age_days"]) * 86400 if x.get("age_days") is not None else lue
        if lue > depuis and lue - publiee > 3600:
            return True
    return False


def reprendre_demande(a: dict, cache: dict, forcer=False) -> str:
    """Avant de renvoyer une annonce dont l'envoi précédent a raté : est-elle passée quand même ? (Une annonce passée malgré
    le captcha est lue sans SKU par Scalency : on la reconnaît à son titre.) Puis l'ancienne demande est annulée.
    -> "" : on peut renvoyer ; « ok » : rien à renvoyer ; « refus » : à regarder sur Vinted (raison écrite sur l'annonce)."""
    i, j = a["id"], {}
    if a["job_statut"] in A_VERIFIER and a["job_id"]:
        j = next((x for x in scalency.lire_demandes([a["job_id"]]) if x.get("id") == a["job_id"]), {})
        st = j.get("status", "")
        if st == "done" or (st in EN_COURS and not demande_bloquee(j)):      # relancée entre-temps depuis Scalency
            db.maj("annonces", i, statut="en_file", job_statut=st, job_info=j.get("reason") or "En file", programmee_le=0)
            return "ok"
    if not forcer:
        cle = ("dressing", a["compte_id"])
        if cle not in cache:
            cache[cle] = scalency.dressing(a["compte_id"])
        titre = _norm(a["titre"])
        for x in cache[cle]:
            if str(x.get("id")) == a.get("remplace_vinted_id") or x.get("replaced_by"):
                continue            # l'annonce à remplacer a souvent le même titre : ce n'est pas la nouvelle
            if _norm(x.get("title")) == titre and \
                    not db.q1("SELECT id FROM annonces WHERE vinted_id = ? AND id != ?", (str(x.get("id")), i)):
                db.maj("annonces", i, statut="publiee", vinted_id=str(x.get("id")), job_statut="done", programmee_le=0,
                       job_info="Déjà sur Vinted (même titre sur ce compte) : rien n'a été renvoyé.")
                return "ok"
        if demande_bloquee(j) and not dressing_relu(cache[cle], _heure(j.get("done_at") or j.get("updated_at"))):
            db.maj("annonces", i, statut="echec", programmee_le=0, erreur=PAS_RELU)
            return "refus"
    if demande_bloquee(j):
        try:
            scalency.annuler(a["job_id"])
        except scalency.ErreurScalency as e:
            if e.http not in (400, 404, 409):     # 409 : déjà close chez Scalency, elle ne repartira pas
                raise
        chauffage.rendre_place(a["job_id"])
    return ""


PAS_RELU = ("À vérifier sur Vinted : Scalency n'a pas relu ce compte depuis l'envoi bloqué, l'annonce est peut-être déjà en ligne. "
            "Regarde sur Vinted ; si elle n'y est pas, ouvre la fiche et clique « Elle n'est pas sur Vinted : la renvoyer ».")


def envoyer_annonce(a: dict, cache: dict, ignorer_doublon=False, attente=False) -> str:
    """Envoie une annonce dans la file de Scalency (avec _verrou_pub déjà pris) : « ok », « refus » ou « panne »
    (Scalency injoignable). attente : elle vient de l'attente du mode chauffage et y retourne en cas de panne."""
    i = a["id"]
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    a = reparer_taille(a)
    if pas_prete(a):
        return "refus"
    incertain = a["envoi_incertain"]
    db.maj("annonces", i, statut="envoi", erreur="")
    envoi = None
    try:
        if incertain:
            # Envoi précédent coupé en route : si Scalency l'avait reçu, on reprend sa demande au lieu d'en créer une 2e
            job = chauffage.demande_deja_partie(a, sku_de(p))
            if job:
                chauffage.confirmer_envoi(chauffage.noter_envoi(a, attente), job.get("id"))
                db.maj("annonces", i, statut="en_file", job_id=job.get("id"), job_statut=job.get("status", "queued"),
                       job_info=job.get("reason") or job.get("status_label") or "En file", envoi_incertain=0, programmee_le=0)
                return "ok"
        if a.get("remplace_vinted_id"):
            from . import modifier
            raison = modifier.avant_envoi(a)
            if raison:
                db.maj("annonces", i, statut="echec", erreur=raison, programmee_le=0, envoi_incertain=0, modif_etat="preparation")
                return "refus"
        if a["job_statut"] in A_VERIFIER + ("failed",):
            r = reprendre_demande(a, cache, ignorer_doublon)
            if r:
                return r
        if not ignorer_doublon:
            d = doublon(a, p, cache)
            if d:
                db.maj("annonces", i, statut="echec", erreur="Doublon bloqué : " + d, programmee_le=0, envoi_incertain=0)
                return "refus"
        urls = urls_photos(a)
        corps = corps_scalency(a, p, urls)
        compte = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],)) or {}
        now = time.time()
        depart = max(now, compte.get("prochain_creneau") or 0)
        delai = int(round((depart - now) / 60))
        if delai > 0:
            corps["delay_minutes"] = delai
        db.maj("annonces", i, envoi_incertain=1)
        envoi = chauffage.noter_envoi(a, attente)
        # Depuis l'attente : un seul essai. Une réponse perdue se vérifie au prochain passage, jamais de 2e envoi à l'aveugle.
        r = scalency.publier(corps, essais=1 if attente else 4)
        job = r.get("job") or {}
        chauffage.confirmer_envoi(envoi, job.get("id"))
        db.maj("annonces", i, statut="en_file", job_id=job.get("id"), job_statut=job.get("status", "queued"),
               job_info=job.get("reason") or job.get("status_label") or "En file", envoi_incertain=0, programmee_le=0)
        if compte:
            db.ex("UPDATE comptes SET prochain_creneau = ? WHERE id = ?", (depart + espacement() * 60, a["compte_id"]))
        cache.setdefault(a["compte_id"], []).append(("", corps["sku"]))
        return "ok"
    except (scalency.ErreurScalency, photos.ErreurPhotos) as e:
        if envoi:
            chauffage.oublier_envoi(envoi)
        panne = isinstance(e, scalency.ErreurScalency) and (e.code == "reseau" or e.http == 429 or e.http >= 500)
        if panne and attente:
            # Elle garde sa place et repart au prochain passage ; « forcer » ne vaut que pour le 1er essai
            db.maj("annonces", i, statut="programmee", forcer=0, erreur=f"Scalency ne répond pas, nouvel essai automatique : {e}")
            return "panne"
        db.maj("annonces", i, statut="echec", erreur=str(e), programmee_le=0, **({} if panne else {"envoi_incertain": 0}))
        return "panne" if panne else "refus"
    except Exception as e:  # noqa
        log_erreur("publication", e)
        db.maj("annonces", i, statut="echec", erreur=f"Erreur inattendue : {e}", programmee_le=0)
        return "refus"


def publier_plusieurs(ids: list, ignorer_doublon=False):
    """Publie une liste d'annonces, étalées dans le temps par compte. Sur un compte en chauffage, elles sont d'abord
    mises en attente (tout de suite dans la base : rien ne se perd si le site redémarre), puis partent selon la limite du jour."""
    bilan = {"ok": 0, "refus": 0, "attente": 0}
    directes, chauffes = [], set()
    for i in ids:
        a = db.q1("SELECT * FROM annonces WHERE id = ?", (i,))
        if not a or a["statut"] not in ("prete", "echec", "a_photographier", "annulee", "bloquee"):
            continue
        if a["remplace_vinted_id"] and a["modif_etat"] != "validee":
            continue                    # modification : seul le bouton « Remplacer sur Vinted » la fait partir
        if not chauffage.actif(db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],))):
            directes.append(i)
            continue
        a = reparer_taille(a)
        if pas_prete(a):
            bilan["refus"] += 1
        elif chauffage.mettre_en_attente(a, ignorer_doublon):
            bilan["attente"] += 1
            chauffes.add(a["compte_id"])
    with _verrou_pub:
        cache = {}
        for i in directes:
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (i,))
            if not a or a["statut"] not in ("prete", "echec", "a_photographier", "annulee", "bloquee"):
                continue
            if chauffage.actif(db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],))):
                # Chauffage activé pendant que cette liste partait
                bilan["attente"] += chauffage.mettre_en_attente(a, ignorer_doublon)
                chauffes.add(a["compte_id"])
                continue
            bilan["ok" if envoyer_annonce(a, cache, ignorer_doublon) == "ok" else "refus"] += 1
        for c in chauffes:
            chauffage.vider(c, a_la_main=True)
    return bilan


def annuler(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["remplace_vinted_id"]:
        db.maj("annonces", annonce_id, modif_etat="preparation")
    if a["statut"] == "programmee":          # encore chez nous (chauffage) : rien à annuler dans Scalency
        db.maj("annonces", annonce_id, statut="prete", programmee_le=0, erreur="")
        return
    if a["job_id"] and a["statut"] == "en_file":
        scalency.annuler(a["job_id"])
        chauffage.rendre_place(a["job_id"])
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


def relire_fiche(produit_id: int):
    """La fiche du produit est à relire par l'extension (lecture ratée, page changée…)."""
    p = db.q1("SELECT lien FROM produits WHERE id = ?", (produit_id,))
    if p and re.search(r"/risk/|bgn_verification", p["lien"] or ""):
        raise ValueError("Cet article a été ajouté avec le lien de la page « vérification », pas celui de l'article : "
                         "supprime-le et recolle le vrai lien de l'article.")
    db.maj("produits", produit_id, statut="lecture", erreur="")
    db.ex("UPDATE annonces SET statut = 'lecture', erreur = '' WHERE produit_id = ? AND statut IN ('echec', 'lecture')", (produit_id,))


def etape_relance(a: dict) -> str:
    """Pour une annonce en échec, l'étape d'où elle peut repartir : « lecture », « redaction », « photos »,
    « verification » ou « publication ». « doublon » et « completer » ne se relancent pas : il faut une décision humaine."""
    p = db.q1("SELECT statut FROM produits WHERE id = ?", (a["produit_id"],))
    if not p or p["statut"] != "lu":
        return "lecture"
    if not a["titre_base"]:
        return "redaction"
    if (a["erreur"] or "").startswith("Doublon"):
        return "doublon"
    pb = verifier(a)
    if pb == ["photos manquantes"]:
        return "photos"
    if pb:
        return "completer"
    return "verification" if attend_verification(a) else "publication"


def annonces_en_echec(compte: str = "", produits=None, annonce_id: int = 0) -> list:
    """Annonces en échec (jamais celles des comptes bannis), avec l'étape d'où chacune repart (« relance »)."""
    sql, args = f"SELECT * FROM annonces WHERE statut = 'echec' AND {SQL_ANNONCE_VISIBLE}", []
    if compte:
        sql, args = sql + " AND compte_id = ?", args + [compte]
    if annonce_id:
        sql, args = sql + " AND id = ?", args + [annonce_id]
    res = [a for a in db.q(sql + " ORDER BY id", args) if not produits or a["produit_id"] in produits]
    return [dict(a, relance=etape_relance(a)) for a in res]


def relancer_echecs(annonces: list) -> dict:
    """Relance chaque annonce là où elle s'est arrêtée -> {"faits": {étape: nombre}, "erreurs": [messages]}."""
    par_etape, faits, erreurs = {}, {}, []
    for a in annonces:
        par_etape.setdefault(a["relance"], []).append(a)

    for pid in dict.fromkeys(a["produit_id"] for a in par_etape.get("lecture", [])):
        try:
            relire_fiche(pid)
            faits["lecture"] = faits.get("lecture", 0) + sum(1 for a in par_etape["lecture"] if a["produit_id"] == pid)
        except ValueError as e:
            erreurs.append(str(e))

    redaction = par_etape.get("redaction", [])
    if redaction:
        try:
            ia.tester()                 # clé refusée ou crédit épuisé : on le dit tout de suite, au lieu de tout remettre en échec
        except ia.ErreurIA as e:
            erreurs.append(f"{len(redaction)} annonce(s) à rédiger pas relancée(s) : {e}")
        else:
            for a in redaction:
                db.maj("annonces", a["id"], statut="generation", erreur="")
            for pid in dict.fromkeys(a["produit_id"] for a in redaction):
                lancer(generer, pid)
            faits["redaction"] = len(redaction)

    for a in par_etape.get("photos", []):
        db.maj("annonces", a["id"], statut="a_photographier", erreur="")
        if photos_auto_actives():
            ESSAIS_PHOTOS.pop(a["id"], None)
            programmer_photos(a["id"])
    for a in par_etape.get("verification", []):
        db.maj("annonces", a["id"], statut="prete", erreur=ATTENTE_VERIF)
    if par_etape.get("publication"):
        lancer(publier_plusieurs, [a["id"] for a in par_etape["publication"]])
    for e in ("photos", "verification", "publication"):
        if par_etape.get(e):
            faits[e] = len(par_etape[e])
    return {"faits": faits, "erreurs": erreurs}


BLOQUEE = ("Bloquée par l'anti-robot de Vinted (captcha) : Scalency ne la renverra pas tout seul. Clique « Relancer » : "
           "le site vérifie qu'elle n'est pas déjà en ligne, puis refait une demande neuve.")


def suivre_une_fois():
    # (« à vérifier » : suivie aussi en échec, au cas où elle est relancée depuis Scalency)
    en_file = db.q("SELECT id, job_id FROM annonces WHERE job_id IS NOT NULL AND (statut = 'en_file' "
                   "OR (statut = 'echec' AND job_statut IN ('verify', 'maybe')))")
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
            a = db.q1("SELECT statut, job_id, job_statut FROM annonces WHERE id = ?", (aid,))
            if not a or a["job_id"] != j["id"] or a["statut"] not in ("en_file", "echec"):
                continue                # relancée ou retirée pendant la lecture
            if demande_bloquee(j):
                if a["statut"] == "en_file":
                    db.maj("annonces", aid, statut="echec", job_statut=st, job_info=info, erreur=BLOQUEE)
            elif st == "done":
                chauffage.noter_publication(j["id"])
                db.maj("annonces", aid, statut="publiee", job_statut=st, job_info=j.get("status_label") or "Publiée",
                       vinted_id=str(j.get("new_item_id") or j.get("item_id") or ""))
            elif st == "failed":
                db.maj("annonces", aid, statut="echec", job_statut=st, job_info=info, erreur="Scalency : " + str(info))
            elif st in ("cancelled", "skipped", "draft_orphaned"):
                chauffage.rendre_place(j["id"])
                db.maj("annonces", aid, statut="annulee", job_statut=st, job_info=info)
            elif a["statut"] == "echec":        # relancée depuis Scalency
                db.maj("annonces", aid, statut="en_file", job_statut=st, job_info=info, erreur="")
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
            from . import modifier
            modifier.finir()               # annonces modifiées : la nouvelle est en ligne, l'ancienne s'en va
        except scalency.ErreurScalency:
            pass
        except Exception as e:  # noqa
            log_erreur("suivi", e)
        try:
            from . import dispo
            dispo.suivre_prix()            # changements de prix demandés dans « Stock »
        except scalency.ErreurScalency:
            pass
        except Exception as e:  # noqa
            log_erreur("changements de prix", e)
        try:
            with _verrou_pub:
                chauffage.vider()          # comptes en chauffage : les annonces du jour
        except Exception as e:  # noqa
            log_erreur("chauffage", e)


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


VERSION_PROMPTS = "4.53.0"    # à changer quand les consignes des photos changent : les annonces sans photo sont mises à jour


def prompts_3_photos() -> int:
    """Version 4.8 (3 photos, scène = logement) : les annonces qui n'ont encore aucune photo reçoivent les nouveaux
    prompts, une seule fois. Les annonces déjà photographiées gardent les leurs."""
    if db.reglage("prompts_3_photos") == VERSION_PROMPTS:
        return 0
    n = 0
    for a in db.q("SELECT id FROM annonces WHERE statut IN ('a_photographier', 'echec') AND photo_face = '' "
                  "AND photo_dos = '' AND prompt_face != ''"):
        try:
            refaire_prompts(a["id"])
            n += 1
        except Exception as e:  # noqa
            log_erreur(f"nouveaux prompts annonce {a['id']}", e)
    db.set_reglage("prompts_3_photos", VERSION_PROMPTS)
    return n


def reprendre_au_demarrage():
    """Si le site a été fermé pendant une rédaction, on la relance."""
    lancer(reparer_tailles_en_attente)
    for p in db.q("SELECT DISTINCT produit_id FROM annonces WHERE statut = 'generation'"):
        lancer(generer, p["produit_id"])
    if db.reglage("prompts_fonds_logement") != "1":
        # Version 4.8 : les fonds se créent avec la logique « logement » ; les anciens prompts (jamais utilisés pour une
        # image déjà déposée) sont réécrits au prochain clic.
        db.ex("UPDATE comptes SET prompt_scene = '', prompt_objet = '', prompt_bijou = ''")
        db.set_reglage("prompts_fonds_logement", "1")
    try:
        prompts_3_photos()                      # une seule fois : annonces pas encore photographiées -> nouveaux prompts
    except Exception as e:  # noqa
        log_erreur("nouveaux prompts", e)
    lancer(relancer_photos_en_attente)          # photos API coupées par le redémarrage : elles reprennent
    lancer(nettoyer_brouillons)
    # Coupée en plein envoi depuis l'attente (chauffage) : elle y retourne, et on demandera d'abord à Scalency s'il l'a reçue
    db.ex("UPDATE annonces SET statut = 'programmee', forcer = 0 WHERE statut = 'envoi' AND programmee_le > 0")
    db.ex("UPDATE annonces SET statut = 'echec', erreur = 'Envoi interrompu (site fermé) : relance la publication.' WHERE statut = 'envoi'")
