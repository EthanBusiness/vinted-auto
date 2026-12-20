"""Listes Vinted et règles simples (couleurs, matières, tailles, prix)."""
import math
import re
import unicodedata

# Couleurs officielles de Vinted (nom -> color_id)
COULEURS = {
    "Noir": 1, "Marron": 2, "Gris": 3, "Beige": 4, "Rose": 5, "Violet": 6, "Rouge": 7,
    "Jaune": 8, "Bleu": 9, "Vert": 10, "Orange": 11, "Blanc": 12, "Argenté": 13, "Doré": 14,
    "Multicolore": 15, "Kaki": 16, "Turquoise": 17, "Crème": 20, "Abricot": 21, "Corail": 22,
    "Bordeaux": 23, "Lila": 25, "Bleu clair": 26, "Marine": 27, "Vert foncé": 28,
    "Moutarde": 29, "Menthe": 30,
}

# Matières les plus courantes (noms exacts de Vinted)
MATIERES = [
    "Coton", "Polyester", "Élasthanne", "Viscose", "Nylon", "Lin", "Laine", "Acrylique",
    "Soie", "Satin", "Denim", "Dentelle", "Velours", "Velours côtelé", "Mousseline", "Maille",
    "Cuir synthétique", "Cuir", "Daim", "Polaire", "Sequin", "Tulle", "Cachemire", "Fausse fourrure",
    # objets (déco, cuisine, électronique, jouets…) : gardées seulement si la catégorie Vinted les propose
    "Bois", "Bambou", "Rotin", "Métal", "Acier inoxydable", "Aluminium", "Verre", "Céramique", "Porcelaine",
    "Plastique", "Silicone", "Caoutchouc", "Papier", "Carton", "Pierre", "Marbre", "Résine", "Tissu", "Jute",
]

ETATS = {6: "Neuf avec étiquette", 1: "Neuf sans étiquette", 2: "Très bon état", 3: "Bon état", 4: "Satisfaisant"}
COLIS = {1: "Petit", 2: "Moyen", 3: "Grand"}

# Tailles « Curve » de Shein -> taille habituelle
CURVE = {"0XL": "XL", "1XL": "XXL", "2XL": "XXXL", "3XL": "4XL", "4XL": "5XL", "5XL": "6XL", "6XL": "7XL"}
UNIQUE = {"TAILLE UNIQUE", "ONE-SIZE", "ONE SIZE", "ONESIZE", "TU", "UNIQUE"}


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower().strip()


def taille_lettre(t: str) -> str:
    """'36 (S)' -> 'S' ; '0XL' -> 'XL' ; 'm' -> 'M'."""
    t = (t or "").strip()
    m = re.search(r"\(([^)]+)\)", t)
    if m:
        t = m.group(1)
    if t.upper() in UNIQUE:
        return "Taille unique"
    t = t.upper().replace(" ", "")
    return CURVE.get(t, t)


def _nombres(t: str) -> list:
    """« 30*50cm » -> [30.0, 50.0] ; « 14,1 mm » -> [14.1]."""
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", t or "")]


def _est_unique(t: str) -> bool:
    u = sans_accents(t).upper()
    return u in UNIQUE or "UNIQUE" in u or "ONE SIZE" in u or "ONESIZE" in u or "FREE SIZE" in u


def _toutes_tailles(details_catalogue: dict) -> list:
    return [s for g in (details_catalogue or {}).get("size_groups") or [] for s in g.get("sizes") or []]


def _premiere(sizes, *mots):
    """Première option dont le titre est (ou contient) un des mots : « Taille unique », « Ajustable », « Autre »."""
    for mot in mots:
        for s in sizes:
            t = sans_accents(s.get("title", ""))
            if t == mot or (mot == "taille unique" and _est_unique(s.get("title", ""))):
                return s["id"], s["title"]
    return None


def _par_nombres(taille: str, sizes: list, mesures: str = ""):
    """Correspondances par les chiffres, pour les catégories dont les tailles ne sont pas des lettres."""
    brut = re.sub(r"(?i)\b\d+\s*(pc|pcs|pi[eè]ces?|paires?|pairs?|set|lot)\b", " ", taille or "")
    n = _nombres(brut)
    titres = [(s, sans_accents(s.get("title", ""))) for s in sizes]
    # 1) dimensions « 30*50 » / « 30x50cm » -> « 30 x 50 cm » (dans un sens ou dans l'autre)
    if len(n) >= 2 and re.search(r"\d\s*[*xX×]\s*\d", brut):
        for s, t in titres:
            m = _nombres(t)
            if len(m) >= 2 and sorted(m[:2]) == sorted(n[:2]) and "x" in t:
                return s["id"], s["title"]
    # 2) bagues en mm : taille US (« Size 11 »), tour de doigt (mm) ou diamètre (mm) -> diamètre le plus proche
    en_mm = [(s, _nombres(t)[0]) for s, t in titres if "mm" in t and _nombres(t)]
    if en_mm and n:
        v = n[0]
        diam = 11.63 + 0.8128 * v if v <= 13.5 else (v / 3.1416 if v >= 40 else v)
        s, _ = min(en_mm, key=lambda x: abs(x[1] - diam))
        return s["id"], s["title"]
    # 3) tranches « Jusqu'à 149 cm », « 150 cm - 199 cm », « 300 cm et plus » : la plus grande dimension (longueur)
    tranches = []
    for s, t in titres:
        m = _nombres(t)
        if not m or "cm" not in t:
            continue
        if t.startswith("jusqu"):
            tranches.append((s, 0, m[0]))
        elif "plus" in t:
            tranches.append((s, m[0], 1e9))
        elif len(m) == 2 and "x" not in t:
            tranches.append((s, m[0], m[1] + 0.999))
    if tranches:
        valeurs = n or _nombres(mesures)
        if valeurs:
            v = max(valeurs)
            for s, lo, hi in tranches:
                if lo <= v <= hi:
                    return s["id"], s["title"]
    # 4) pointure / taille chiffrée seule (« EUR36-37 », « 38 », « CN46-47 ») : le premier nombre, en taille entière
    if n and not re.search(r"\d\s*[*xX×]\s*\d", brut):
        v = n[0]
        if re.search(r"(?i)\bCN", brut) and v >= 30:
            v -= 1          # pointures chinoises : environ 1 pointure au-dessus de la pointure européenne
        for s, t in titres:
            if re.fullmatch(r"(eu |fr )?\d+([.,]5)?", t) and _nombres(t)[0] == v:
                return s["id"], s["title"]
    return None


def choisir_taille(taille: str, details_catalogue: dict, mesures: str = ""):
    """Trouve le size_id Vinted pour une taille Shein. Renvoie (size_id, libellé) ou (None, '').
    Ne renvoie jamais autre chose qu'une option du formulaire Vinted de la catégorie."""
    if not taille:
        return None, ""
    groupes = (details_catalogue or {}).get("size_groups") or []
    sizes = _toutes_tailles(details_catalogue)
    lettre = taille_lettre(taille)
    brut = taille.strip()
    # 0) « Taille unique » / « One size fits all » : Taille unique, sinon Ajustable (bagues), sinon Autre
    if _est_unique(brut) or lettre == "Taille unique":
        r = _premiere(sizes, "taille unique", "ajustable", "autre")
        if r:
            return r
    # 0 bis) bague ouverte / réglable : « Ajustable » si la catégorie le propose
    if re.search(r"(?i)\b(open|ouverte?|r[ée]glable|adjustable|ajustable|resizable)\b", brut):
        r = _premiere(sizes, "ajustable")
        if r:
            return r
    # 1) groupe « S / 36 / 8 » (le plus courant chez Vinted)
    for g in groupes:
        for s in g.get("sizes", []):
            parts = [p.strip().upper() for p in s.get("title", "").split("/")]
            if len(parts) > 1 and parts[0] == lettre.upper():
                return s["id"], s["title"]
    # 2) titre identique dans n'importe quel groupe
    for cible in (lettre, brut):
        for g in groupes:
            for s in g.get("sizes", []):
                if sans_accents(s.get("title", "")) == sans_accents(cible):
                    return s["id"], s["title"]
    # 3) taille numérique : « FR 38 » / « EU 38 »
    num = re.sub(r"\D", "", brut.split("(")[0])
    if num:
        for prefixe in ("FR ", "EU "):
            for g in groupes:
                for s in g.get("sizes", []):
                    if s.get("title", "").upper() == prefixe + num:
                        return s["id"], s["title"]
    # 4) dimensions, bagues, tranches de longueur, pointures en fourchette
    r = _par_nombres(brut, sizes, mesures)
    if r:
        return r
    return None, ""


def taille_par_defaut(details_catalogue: dict, famille: str = "", mesures: str = ""):
    """Taille Vinted à mettre quand la « taille » Shein n'en est pas une (ex. « Noir » pour un bonnet).
    Toujours une option du formulaire Vinted, sinon Vinted bloque l'annonce. Renvoie (size_id, libellé) ou (None, '')."""
    sizes = _toutes_tailles(details_catalogue)
    if not sizes:
        return None, ""
    # 1) « Taille unique », sinon « Ajustable » (bagues)
    r = _premiere(sizes, "taille unique", "ajustable")
    if r:
        return r
    # 2) une seule taille possible : c'est elle
    if len(sizes) == 1:
        return sizes[0]["id"], sizes[0]["title"]
    if famille in ("vetement", "chaussures"):
        return None, ""
    # 3) objets : d'après les dimensions de la fiche (longueur d'un rideau…), sinon « Autre »
    r = _par_nombres("", sizes, mesures) if mesures else None
    if r:
        return r
    r = _premiere(sizes, "autre")
    if r:
        return r
    # 4) accessoire porté sans taille réelle : la taille moyenne (M)
    if famille == "bijou_accessoire":
        for s in sizes:
            if s.get("title", "").split("/")[0].strip().upper() == "M":
                return s["id"], s["title"]
    return None, ""


def couleurs_ids(noms) -> list:
    ids = []
    index = {sans_accents(k): v for k, v in COULEURS.items()}
    for n in noms or []:
        i = index.get(sans_accents(n))
        if i and i not in ids:
            ids.append(i)
    return ids[:2]


def matieres_ids(noms, details_catalogue: dict) -> list:
    options = []
    for a in (details_catalogue or {}).get("attributes") or []:
        if a.get("code") == "material":
            options = a.get("options") or []
    index = {sans_accents(o["title"]): o["id"] for o in options}
    ids = []
    for n in noms or []:
        i = index.get(sans_accents(n))
        if i and i not in ids:
            ids.append(i)
    return ids[:3]


def arrondi_psy(prix: float, mini: float = 0, marge: float = 2) -> float:
    """Prix « psychologique » en ,90 : 39,90 plutôt que 40,90.
    On cherche d'abord un prix en 9,90 (19,90 / 29,90 / 39,90…) à 2 € près, puis en 4,90 (14,90 / 24,90…),
    sinon le ,90 le plus proche. Jamais en dessous du prix minimum."""
    def ok(v):
        return v >= mini - 1e-9 and abs(v - prix) <= marge + 1e-9
    for fin in (9.9, 4.9):
        cands = [d * 10 + fin for d in range(int((prix - marge) // 10) - 1, int((prix + marge) // 10) + 2)]
        cands = [v for v in cands if v > 0 and ok(v)]
        if cands:
            return round(min(cands, key=lambda v: (abs(v - prix), v)), 2)
    bas = math.floor(prix) - 0.1 if prix - math.floor(prix) < 0.9 else math.floor(prix) + 0.9
    cands = [v for v in (bas, bas + 1) if v >= mini - 1e-9] or [math.ceil(mini - 0.9) + 0.9]
    return round(min(cands, key=lambda v: (abs(v - prix), v)), 2)


def _nombre(reglages: dict, cle: str, defaut: float) -> float:
    try:
        return float(str(reglages.get(cle, defaut)).replace(",", "."))
    except ValueError:
        return defaut


def detail_prix(prix_achat: float, reglages: dict) -> dict:
    """Règle d'Ethan (décembre 2026) : toucher au moins « achat × objectif » (x3) APRÈS la négociation de Scalency.

    Scalency peut faire baisser le prix de deux façons (réglages lus sur ses comptes le 20/12/2026) :
    - une offre d'acheteur acceptée jusqu'à « prix_remise_max » % (20 %) -> il reste prix × 0,80 ;
    - l'offre envoyée à ceux qui likent : « prix_offre_likes » € de moins (5 €), jamais sous
      « prix_offre_likes_plancher » € (10 €).
    Le prix affiché est le plus petit prix qui garde l'objectif dans ces deux cas, arrondi au ,90 au-dessus."""
    coef = _nombre(reglages, "prix_coef", 3)
    remise = min(max(_nombre(reglages, "prix_remise_max", 20), 0), 90) / 100
    likes = max(_nombre(reglages, "prix_offre_likes", 5), 0)
    plancher = max(_nombre(reglages, "prix_offre_likes_plancher", 10), 0)
    mini = _nombre(reglages, "prix_min", 6)
    objectif = round(prix_achat * coef, 2) if prix_achat else 0
    besoin = objectif / (1 - remise) if objectif else 0
    # Offre aux likes : prix - 5 €, mais jamais sous le plancher. Si le plancher couvre déjà l'objectif, rien à ajouter.
    if likes and objectif > plancher:
        besoin = max(besoin, objectif + likes)
    besoin = max(besoin, mini)
    prix = arrondi_psy(besoin, besoin)
    pire_likes = max(prix - likes, plancher) if likes and prix > plancher else prix
    pire = round(min(prix * (1 - remise), pire_likes), 2)
    return {"objectif": objectif, "prix": prix, "pire": pire, "remise_pct": round(remise * 100, 2), "likes": likes}


def prix_vente(prix_shein: float, reglages: dict) -> float:
    return detail_prix(prix_shein, reglages)["prix"]


def lire_prix(texte) -> float:
    """'10,05€' -> 10.05"""
    if isinstance(texte, (int, float)):
        return float(texte)
    m = re.search(r"(\d+(?:[.,]\d{1,2})?)", str(texte or "").replace(" ", "").replace(" ", ""))
    return float(m.group(1).replace(",", ".")) if m else 0.0
