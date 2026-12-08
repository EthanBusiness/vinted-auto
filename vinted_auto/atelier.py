"""Le circuit complet : lien Shein ou Temu -> fiche -> annonce + prompts -> photos -> publication Scalency."""
import json
import re
import threading
import time
import traceback

from . import db, ia, photos, scalency
from .config import IMAGES
from .vinted import (choisir_taille, couleurs_ids, lire_prix, matieres_ids, prix_vente, taille_lettre)

# Étapes d'une annonce (affichées dans le site)
ETAPES = {
    "lecture": "Lecture de la fiche…",
    "generation": "Rédaction…",
    "a_photographier": "À photographier",
    "prete": "Prête à publier",
    "envoi": "Envoi…",
    "en_file": "En file Scalency",
    "publiee": "Publiée",
    "echec": "Échec",
    "annulee": "Annulée",
}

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


def lien_propre(lien: str) -> str:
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


def importer(texte, comptes: list, tailles=None):
    """texte = « lien [taille] » par ligne ; tailles = liste optionnelle (une par lien, choisie dans le site)."""
    lignes = analyser_lignes(texte)
    if not lignes:
        raise ValueError("Aucun lien trouvé. Colle un lien Shein ou Temu par ligne.")
    if not comptes:
        raise ValueError("Coche au moins un compte Vinted.")
    if not all(boutique(l) for l, _ in lignes):
        raise ValueError("Seuls les liens Shein et Temu sont acceptés (un par ligne).")
    tailles = list(tailles or [])
    ids = []
    now = time.time()
    for i, (lien, taille) in enumerate(lignes):
        if i < len(tailles) and str(tailles[i] or "").strip():
            taille = str(tailles[i]).strip()[:20]
        pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, cree, maj) VALUES (?, ?, ?, 'lecture', ?, ?)",
                    (lien_propre(lien), goods_id_de(lien), taille, now, now))
        for c in comptes:
            db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, ?, 'lecture', ?, ?)",
                  (pid, c, now, now))
        ids.append({"id": pid, "lien": lien})
    return ids


def produits_a_lire():
    return db.q("SELECT id, lien FROM produits WHERE statut = 'lecture' ORDER BY id")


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
            variantes.append({"nom": nom, "prix": lire_prix(v.get("prix")),
                              "stock": int(stock) if stock.isdigit() else None, "id": s(v.get("id"), 40)})
    fiche["variantes"] = variantes
    choisie = s(d.get("variante_choisie"), 60).strip()
    fiche["variante_choisie"] = choisie if choisie in vus else ""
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


def variante_a_choisir(fiche: dict, demande: str = "") -> str:
    """Message si le produit a plusieurs prix selon la variante et qu'on ne sait pas laquelle tu as prise."""
    vs = fiche.get("variantes") or []
    prix = sorted({v["prix"] for v in vs if v.get("prix")})
    if len(prix) < 2 or variante_de(fiche, demande):
        return ""
    f = lambda x: f"{x:.2f}".replace(".", ",")
    return (f"Choisis la variante achetée (taille / couleur) : ce produit a plusieurs prix, de {f(prix[0])} à {f(prix[-1])} €. "
            "Le lien ne dit pas laquelle tu avais sélectionnée.")


def demande_du_produit(p: dict) -> str:
    fiche = json.loads(p.get("donnees") or "{}")
    return p.get("taille_demandee") or fiche.get("taille_choisie") or ""


def recevoir_fiche(produit_id: int, donnees: dict):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if not p:
        raise ValueError("Article introuvable.")
    if donnees.get("erreur"):
        db.maj("produits", produit_id, statut="erreur", erreur=str(donnees["erreur"])[:300])
        db.ex("UPDATE annonces SET statut = 'echec', erreur = ?, maj = ? WHERE produit_id = ? AND statut = 'lecture'",
              ("Lecture de la fiche : " + str(donnees["erreur"])[:250], time.time(), produit_id))
        return
    fiche = nettoyer_fiche(donnees)
    db.maj("produits", produit_id, statut="lu", erreur="", donnees=fiche,
           goods_id=fiche["goods_id"] or p["goods_id"], sku=fiche["sku"])
    db.ex("UPDATE annonces SET statut = 'generation', erreur = '', maj = ? WHERE produit_id = ? AND statut IN ('lecture', 'echec')",
          (time.time(), produit_id))
    lancer(generer, produit_id)


def creer_brouillon(donnees: dict) -> int:
    """Fiche envoyée par le bouton de l'extension : on choisira les comptes ensuite."""
    fiche = nettoyer_fiche(donnees)
    now = time.time()
    return db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, brouillon, taille_demandee, cree, maj) "
                 "VALUES (?, ?, ?, 'lu', ?, 1, ?, ?, ?)",
                 (fiche["lien"], fiche["goods_id"], fiche["sku"], json.dumps(fiche, ensure_ascii=False),
                  fiche.get("taille_choisie", ""), now, now))


def valider_brouillon(produit_id: int, comptes: list, taille: str = ""):
    if not comptes:
        raise ValueError("Coche au moins un compte Vinted.")
    now = time.time()
    db.maj("produits", produit_id, brouillon=0, taille_demandee=taille or "")
    for c in comptes:
        db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, ?, 'generation', ?, ?)",
              (produit_id, c, now, now))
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
            try:
                cats = scalency.chemins_categories(univers)
            except scalency.ErreurScalency:
                cats = []
            vendue = variante_de(fiche, demande_du_produit(p))
            fiche_ia = dict(fiche, variante_vendue=vendue["nom"]) if vendue and len(fiche.get("variantes") or []) > 1 else fiche
            res, usd = ia.analyser(fiche_ia, len(annonces), cats, famille, photos_pour_ia(fiche))
        except (ia.ErreurIA, Exception) as e:
            if not isinstance(e, ia.ErreurIA):
                log_erreur("analyse", e)
            for a in annonces:
                db.maj("annonces", a["id"], statut="echec", erreur=f"Rédaction : {e}")
            return
        try:
            trier_photos(produit_id)
            p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
            fiche = json.loads(p["donnees"] or "{}")
        except Exception as e:  # noqa : le tri est un plus, jamais bloquant
            if not isinstance(e, ia.ErreurIA):
                log_erreur("tri des photos", e)
        analyse = {k: res.get(k) for k in ("description_visuelle", "type_article", "couleurs", "matieres", "categorie_id",
                                            "mise_en_situation", "second_angle", "presentation", "porteur")}
        analyse["famille"] = famille
        ancienne = json.loads(p["analyse"] or "{}")
        if ancienne.get("fond_compte_manuel"):      # choix fait à la main : on le garde si l'article est refait
            analyse["fond_compte"], analyse["fond_compte_manuel"] = bool(ancienne.get("fond_compte")), True
        else:
            analyse["fond_compte"] = bool(res.get("fond_compte")) if isinstance(res.get("fond_compte"), bool) \
                else style_de(analyse) not in ("objet", "autre")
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
        for n, a in enumerate(annonces):
            t = textes[n % len(textes)] if textes else {"titre": res.get("type_article", "Article"), "description": ""}
            champs = dict(
                titre_base=t["titre"].strip()[:90], corps=t["description"].strip(),
                prix=prix_vente(prix_achat(fiche, demande), regl),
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
                PHOTOS_EN_COURS.add(a["id"])      # affiché tout de suite « photos en cours » dans le site
                lancer(creer_photos_auto, a["id"])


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
    size_id, libelle = choisir_taille(taille, details or {}) if taille else (None, "")
    lettre = taille_lettre(taille) if taille else ""
    if details:
        requise = bool(details.get("size_groups"))
    else:
        requise = famille in ("vetement", "chaussures")
    titre = a["titre_base"]
    if famille == "vetement":
        if lettre:
            titre = f"{titre} taille {lettre}" if lettre != "Taille unique" else f"{titre} taille unique"
        nom_taille, nom_mesures = "Taille", f"Mesures de la taille {lettre}"
    elif famille == "chaussures":
        if lettre and lettre != "Taille unique":
            titre = f"{titre} pointure {lettre}"
        nom_taille, nom_mesures = "Pointure", "Mesures"
    else:   # objet, sac, bijou : la taille Shein est souvent un modèle ou des dimensions, pas une taille de vêtement
        nom_taille, nom_mesures = "Taille / modèle", "Dimensions"
        if lettre and not size_id:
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
    if lettre:
        info = f"{nom_taille} : {lettre}" if nom_taille else ""
        m = mesures_texte(fiche, taille)
        if m:
            info += f"\n\n{nom_mesures} :\n{m}"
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
    face, dos = construire_prompts(analyse, fiche, c, annonce_id)
    v = variante_de(fiche, demande_du_produit(p))
    if v and len(fiche.get("variantes") or []) > 1:
        ligne = (f"\n\nVARIANTE VENDUE : « {v['nom']} ». Si les photos du site montrent plusieurs couleurs, tailles ou modèles, "
                 "montre EXACTEMENT cette variante-là (sa couleur, sa taille, son nombre de pièces), aucune autre.")
        face, dos = face + ligne, dos + ligne
    db.maj("annonces", annonce_id, prompt_face=face, prompt_dos=dos)


NB_IMAGES_ARTICLE = 4   # photos produit Shein jointes dans Gemini (après la scène)

CADRAGE = ("CADRAGE SERRÉ, pour que l'article saute aux yeux : photo verticale 3:4 prise au smartphone à hauteur de poitrine, "
           "à environ un mètre. Le visage est coupé juste sous le menton (on ne voit ni les yeux ni le nez). L'article remplit "
           "presque toute l'image, en hauteur comme en largeur : pour un haut, cadre du menton jusqu'aux hanches ; pour une robe, "
           "une jupe ou un ensemble, du menton jusqu'un peu sous l'ourlet ; pour un pantalon ou une robe longue, du menton jusqu'aux "
           "chevilles. Le décor n'apparaît qu'autour de la silhouette, légèrement flou.")


def images_candidates(fiche: dict) -> list:
    imgs = fiche.get("images") or []
    nb = fiche.get("nb_photos_couleur")
    if isinstance(nb, int) and nb >= 2:
        imgs = imgs[:nb]          # seulement les photos de la couleur (le tableau des tailles est souvent après)
    return [u for u in imgs if not re.search(r"size|chart|taille|guide", u, re.I)]


def images_article(fiche: dict) -> list:
    """Photos de l'article à joindre dans Gemini : sans le tableau des tailles (tri par l'IA) ni celles retirées à la main."""
    exclues = set(fiche.get("images_exclues") or [])
    return [u for u in images_candidates(fiche) if u not in exclues][:NB_IMAGES_ARTICLE]


def photos_pour_ia(fiche: dict, n: int = 3) -> list:
    """Les premières photos du produit [(octets, type)] pour que Claude décrive ce qu'il voit. Jamais bloquant."""
    from . import paquet
    res = []
    for u in images_candidates(fiche)[:n]:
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


def retirer_image(produit_id: int, url: str, remettre=False):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if not p:
        raise ValueError("Article introuvable.")
    fiche = json.loads(p["donnees"] or "{}")
    exclues = set(fiche.get("images_exclues") or [])
    if remettre:
        exclues.discard(url)
    else:
        if url not in (fiche.get("images") or []):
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
    if style_de(analyse) in ("porte", "accessoire"):
        return True
    return bool(analyse.get("fond_compte"))


def construire_prompts(analyse: dict, fiche: dict, compte: dict, graine: int = 0):
    """Deux prompts Gemini. Vêtement : face / dos portés par la femme de la scène (comme avant).
    Chaussures, sac, bijou : portés par la même femme + gros plan. Autre porteur (homme, enfant, bébé, animal) :
    porté par lui. Objet : mise en situation + détail. Décor du compte si utilise_fond_compte().
    « graine » fait varier la pose d'une annonce à l'autre."""
    style = style_de(analyse)
    if style == "autre":
        return _prompts_autre(analyse, fiche, compte if utilise_fond_compte(analyse) else {}, graine)
    if style == "objet":
        return _prompts_objet(analyse, fiche, compte if utilise_fond_compte(analyse) else {})
    if style == "accessoire":
        return _prompts_accessoire(analyse, fiche, compte, graine)
    return _prompts_vetement(analyse, fiche, compte, graine)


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


def _prompts_objet(analyse: dict, fiche: dict, compte: dict = None):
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
                        "moitié de l'image et le décor du compte se voit bien autour de lui, net ou à peine flou.")
    else:
        entete = [
            f"Les images jointes sont les photos produit de l'article à mettre en valeur ({nom}). Elles peuvent être dans "
            "n'importe quel ordre. S'il y a un tableau des tailles, un schéma de dimensions ou une image avec du texte, ignore-la.",
            f"Le produit : {produit}",
        ]
        place = "MISE EN SITUATION : " + situation
        cadrage_face = "Cadrage : photo verticale 3:4 prise au smartphone, légèrement en plongée ou à hauteur du produit, à environ 50 cm à 1 m."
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
    db.maj("annonces", annonce_id, **{f"photo_{vue}": nom, "photos_en_ligne": []})
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["photo_face"] and a["photo_dos"] and a["statut"] == "a_photographier":
        valider_photos(annonce_id)   # les 2 photos sont là : rien d'autre à faire pour l'employée


def valider_photos(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not (a["photo_face"] and a["photo_dos"]):
        raise ValueError("Il faut les 2 photos.")
    if a["statut"] in ("a_photographier", "echec", "prete"):
        db.maj("annonces", annonce_id, statut="prete", erreur="")
    if db.reglage("publier_auto") == "1":
        lancer(publier_plusieurs, [annonce_id], False)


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


def creer_photos_auto(annonce_id: int):
    """Crée les photos manquantes de l'annonce avec l'API Gemini (mêmes prompts et mêmes images qu'à la main).
    Les 2 photos là -> l'annonce passe « prête » (et part toute seule si « Publier automatiquement » est coché).
    En cas de souci, rien n'est perdu : les photos peuvent toujours être faites à la main dans Gemini."""
    from . import chatgpt, gemini, paquet
    PHOTOS_EN_COURS.add(annonce_id)
    moteur, modele = moteur_photos()
    nom_moteur = "ChatGPT" if moteur is chatgpt else "Gemini"
    try:
        with _verrou_photos:
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
            if not a or a["statut"] not in ("a_photographier", "echec", "prete") or not a["prompt_face"]:
                return
            if a["photo_face"] and a["photo_dos"]:
                return
            _, fichiers = paquet.contenu(annonce_id, "tout")
            images = [(o, gemini.type_image(o)) for _, o in fichiers]
            cout = 0.0
            if a["photo_face"] and (IMAGES / a["photo_face"]).is_file():
                face = (IMAGES / a["photo_face"]).read_bytes()
            else:
                face = moteur.generer_image(a["prompt_face"], images, modele)
                cout += moteur.prix(modele)
                enregistrer_photo(annonce_id, "face", face, _ext(face))
            if not a["photo_dos"]:
                dos = moteur.generer_image(a["prompt_dos"] + SUITE_DOS, images + [(face, gemini.type_image(face))], modele)
                cout += moteur.prix(modele)
                enregistrer_photo(annonce_id, "dos", dos, _ext(dos))
            db.ajouter_cout(cout, f"photos {nom_moteur} annonce {annonce_id}")
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
            champs = {"cout": round((a["cout"] or 0) + cout, 6)}
            if (a["erreur"] or "").startswith("Photos auto"):
                champs["erreur"] = ""
            db.maj("annonces", annonce_id, **champs)
    except Exception as e:  # noqa : jamais bloquant, on retombe sur les photos à la main
        if not isinstance(e, (gemini.ErreurGemini, chatgpt.ErreurChatGPT, RuntimeError, ValueError)):
            log_erreur(f"photos auto {annonce_id}", e)
        db.maj("annonces", annonce_id, erreur=f"Photos auto ({nom_moteur}) : {e} Tu peux les faire à la main."[:400])
    finally:
        PHOTOS_EN_COURS.discard(annonce_id)


def _ext(octets: bytes) -> str:
    return "png" if octets[:4] == b"\x89PNG" else "webp" if octets[8:12] == b"WEBP" else "jpg"


def refaire_photos(annonce_id: int):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà envoyée.")
    db.maj("annonces", annonce_id, photo_face="", photo_dos="", photos_en_ligne=[], statut="a_photographier")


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
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    if p and variante_a_choisir(json.loads(p["donnees"] or "{}"), demande_du_produit(p)):
        pb.append("variante achetée à choisir (le prix dépend de la taille / couleur)")
    return pb


def choisir_variante(produit_id: int, nom: str) -> list:
    """Tu indiques la variante achetée : prix, taille, texte et consignes photo de toutes les annonces pas encore envoyées."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    fiche = json.loads(p["donnees"] or "{}")
    noms = {v["nom"]: v for v in fiche.get("variantes") or []}
    if nom not in noms:
        raise ValueError("Variante inconnue : relis la fiche produit.")
    fiche["variante_choisie"] = nom
    db.maj("produits", produit_id, donnees=fiche, taille_demandee=nom[:60])
    regl = db.reglages()
    taille = taille_de_variante(fiche, nom)
    faites = []
    for a in db.q("SELECT * FROM annonces WHERE produit_id = ? AND statut NOT IN ('envoi', 'en_file', 'publiee', 'lecture', 'generation')",
                  (produit_id,)):
        champs = {"erreur": "" if a["erreur"].startswith("Choisis la variante") else a["erreur"]}
        if noms[nom].get("prix"):
            champs["prix"] = prix_vente(noms[nom]["prix"], regl)
        db.maj("annonces", a["id"], **champs)
        if a["titre_base"]:
            if any(_norm(t.get("taille")) == _norm(taille) for t in fiche.get("tailles") or []):
                appliquer_taille(a["id"], taille)
            refaire_prompts(a["id"])
        a = db.q1("SELECT * FROM annonces WHERE id = ?", (a["id"],))
        if a["statut"] == "echec" and not verifier(a):
            db.maj("annonces", a["id"], statut="prete", erreur="")
        if a["statut"] == "a_photographier" and not (a["photo_face"] or a["photo_dos"]) and photos_auto_actives() \
                and a["id"] not in PHOTOS_EN_COURS:
            PHOTOS_EN_COURS.add(a["id"])
            lancer(creer_photos_auto, a["id"])
        faites.append(a["id"])
    return faites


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
            if not a or a["statut"] not in ("prete", "echec", "a_photographier", "annulee"):
                continue
            p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
            pb = verifier(a)
            if pb:
                db.maj("annonces", i, statut="echec" if a["statut"] != "a_photographier" else a["statut"],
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
    while not stop.wait(intervalle):
        try:
            suivre_une_fois()
        except scalency.ErreurScalency:
            pass
        except Exception as e:  # noqa
            log_erreur("suivi", e)


def reprendre_au_demarrage():
    """Si le site a été fermé pendant une rédaction, on la relance."""
    for p in db.q("SELECT DISTINCT produit_id FROM annonces WHERE statut = 'generation'"):
        lancer(generer, p["produit_id"])
    db.ex("UPDATE annonces SET statut = 'echec', erreur = 'Envoi interrompu (site fermé) : relance la publication.' WHERE statut = 'envoi'")
