"""Photos des avis Shein et Temu : ce que les clients ont vraiment reçu, à côté des photos de la boutique (parfois faites par IA).

Sur clic d'Ethan seulement : l'extension (3.11, et 3.14 pour Temu) ouvre les avis de l'article dans son Chrome et relève les photos avec la
variante achetée par chaque client. Ici on garde celles de la variante choisie, l'IA écarte celles qui ne montrent pas bien
l'article, puis Ethan choisit. Ces photos servent de référence à l'IA et ne sont JAMAIS publiées : elles sont à des clients.
Ni le nom ni le commentaire des clients ne sont lus par le site."""
import json
import re
import threading
import time
from urllib.parse import urlsplit

from . import atelier, db, ia, postes

MAX_MEMES = 16               # photos de la bonne variante, regardées par l'IA
MAX_AUTRES = 16              # autres variantes (ou ancien nom de la même) : montrées à part, sans tri
COTE_MIN = 300               # en dessous, on ne voit pas assez l'article
VU = {"shein": 0.0, "temu": 0.0}     # dernier passage d'une extension qui sait lire les avis
SANS_NOUVELLES = 25 * 60     # la vérification Shein ou Temu peut attendre 20 minutes
# Taille de vêtement ou de chaussure : S et M sont le même article sur la photo
RE_TAILLE = re.compile(r"(?:\d{0,2}X{0,5}[SL]|M|EUR?\s?\d{2}(?:[.,]5)?|\d{2}(?:[.,]5)?|(?:taille )?unique|one[- ]size)(?:\s*\([^)]*\))?", re.I)
NOMS = {"shein": "Shein", "temu": "Temu"}
EXTENSION = {"shein": [3, 11], "temu": [3, 14]}          # première extension qui sait lire les avis de chaque boutique
RE_CORPS = re.compile(r"poitrine|buste|hanche|tour de taille|manche|[ée]paule|entrejambe|cuisse|pied|semelle", re.I)
TOUTES = "*"                 # toutes les photos d'avis d'un coup, pour le choix automatique (choix.py)
_verrou = threading.Lock()


def _boutique(fiche: dict, lien: str = "") -> str:
    return atelier.boutique(fiche.get("lien") or lien)


def _sans_taille(nom: str) -> str:
    """« Noir / M » -> « Noir » : chez Temu la couleur et la taille sont dans la même variante, et M ou L se voient pareil."""
    return " / ".join(x for x in nom.split(" / ") if not RE_TAILLE.fullmatch(x.strip()))


def cle(fiche: dict, nom: str) -> str:
    """Variante pour laquelle les avis doivent correspondre ; '' = tous les avis (pas de variante, ou simple taille)."""
    vs = fiche.get("variantes") or []
    if len(vs) < 2:
        return ""
    v = next((x for x in vs if x["nom"] == nom), None)
    if not v:
        return ""
    images = {x.get("image") for x in vs if x.get("image")}
    if all(RE_TAILLE.fullmatch(x["nom"].strip()) and not x.get("mesures") for x in vs) and len(images) < 2:
        return ""
    # Un panier S ou L ne se ressemble pas ; un vêtement si (ses mesures sont celles du corps)
    if _boutique(fiche) == "temu" and all(not x.get("mesures") or RE_CORPS.search(x["mesures"]) for x in vs):
        return _sans_taille(nom)
    return nom


def _memes_variantes(fiche: dict, c: str) -> list:
    """Les variantes de la fiche que désigne cette clé (chez Temu, une couleur dans toutes ses tailles)."""
    return [v for v in fiche.get("variantes") or [] if c and cle(fiche, v["nom"]) == c]


def pour_fiche(fiche: dict) -> dict:
    """Ce que la page montre : {"cles": {variante: clé}, "lectures": {clé: {etat, message, depuis, memes, autres}}}."""
    if not fiche.get("goods_id") or _boutique(fiche) not in NOMS:
        return {}
    b = _boutique(fiche)
    lectures = {}
    for a in db.q("SELECT * FROM avis_shein WHERE goods_id = ? AND variante != ?", (fiche["goods_id"], TOUTES)):
        photos = json.loads(a["photos"] or "[]")
        etat, message = a["etat"], a["message"]
        age = time.time() - a["quand"]
        if etat in ("lecture", "verification") and age > SANS_NOUVELLES:
            etat, message = "erreur", "Chrome n'a pas répondu : relance la recherche."
        elif etat == "attente" and age > 90 and a["pc"] and not postes.present(a["pc"]):
            message = "Ça attend le PC où tu l'as demandé : ouvre Chrome dessus. Sinon, relance la recherche depuis ce PC."
        elif etat == "attente" and age > 90 and time.time() - VU[b] > 120:
            message = f"Aucun Chrome ouvert n'a l'extension {'.'.join(map(str, EXTENSION[b]))} : installe-la, la recherche partira toute seule."
        lectures[a["variante"]] = {"etat": etat, "message": message,
                                   "memes": [p for p in photos if p["meme"]], "autres": [p for p in photos if not p["meme"]]}
    return {"boutique": NOMS[b], "extension": EXTENSION[b], "cles": {v["nom"]: cle(fiche, v["nom"]) for v in fiche.get("variantes") or []}, "lectures": lectures}


def urls(fiche: dict) -> set:
    if not fiche.get("goods_id"):
        return set()
    return {p["url"] for a in db.q("SELECT photos FROM avis_shein WHERE goods_id = ?", (fiche["goods_id"],))
            for p in json.loads(a["photos"] or "[]")}


def demander(produit_id: int, variante: str = "") -> dict:
    p = db.q1("SELECT * FROM produits WHERE id = ?", (produit_id,))
    if not p or p["statut"] != "lu":
        raise ValueError("La fiche produit n'a pas encore été lue.")
    fiche = json.loads(p["donnees"] or "{}")
    if not fiche.get("goods_id") or _boutique(fiche, p["lien"]) not in NOMS:
        raise ValueError("Les photos d'avis ne se lisent que sur Shein et Temu.")
    if len(fiche.get("variantes") or []) > 1 and variante not in {v["nom"] for v in fiche["variantes"]}:
        raise ValueError("Choisis d'abord la variante : on prend les avis de ceux qui ont acheté la même.")
    c = cle(fiche, variante)
    actuelle = (pour_fiche(fiche)["lectures"].get(c) or {}).get("etat")
    if actuelle not in ("lecture", "verification", "tri"):
        # Les photos déjà trouvées restent : une nouvelle recherche ratée ne les fait pas perdre
        db.ex("INSERT INTO avis_shein(goods_id, variante, lien, produit_id, etat, quand, pc) VALUES (?, ?, ?, ?, 'attente', ?, ?) "
              "ON CONFLICT(goods_id, variante) DO UPDATE SET lien = excluded.lien, produit_id = excluded.produit_id, "
              "etat = 'attente', message = '', quand = excluded.quand, pc = excluded.pc",
              (fiche["goods_id"], c, fiche.get("lien") or p["lien"], produit_id, time.time(), db.pc_actuel()))
    return pour_fiche(fiche)


def a_lire(version: str, pc: str = "") -> list:
    """Prochaine recherche que cette extension sait faire (une à la fois : les boutiques bloquent quand on va trop vite)."""
    n = [int(x) for x in re.findall(r"\d+", version)[:2]]
    lisibles = [b for b in NOMS if n >= EXTENSION[b]]
    if not lisibles:
        return []
    for b in lisibles:
        VU[b] = time.time()
    # Choix automatique : Chrome fermé en pleine lecture, personne n'est devant pour relancer
    for x in db.q("SELECT * FROM avis_shein WHERE variante = ? AND etat IN ('lecture', 'verification') AND quand < ?", (TOUTES, time.time() - SANS_NOUVELLES)):
        recevoir(x["id"], {"erreur": "Chrome n'a pas répondu."})
    with _verrou:
        a = next((x for x in db.q("SELECT * FROM avis_shein WHERE etat = 'attente' ORDER BY quand")
                  if atelier.boutique(x["lien"]) in lisibles and postes.avis_pour(x["pc"] or "", pc)), None)
        if not a:
            return []
        _etat(a["id"], "lecture")
    return [{"id": f"avis-{a['id']}", "avis": a["id"], "lien": a["lien"], "noms": a["variante"].split(" / ") if a["variante"] not in ("", TOUTES) else []}]


def _etat(i: int, etat: str, message: str = "", photos=None):
    db.ex("UPDATE avis_shein SET etat = ?, message = ?, quand = ?" + (", photos = ?" if photos is not None else "") + " WHERE id = ?",
          (etat, message, time.time()) + ((json.dumps(photos, ensure_ascii=False),) if photos is not None else ()) + (i,))


def _valeurs(achat: str, b: str = "shein") -> set:
    """« Couleur: Multicolore, Taille: 4 pièces - Or » -> {"multicolore", "4 pièces - or"} ; Temu : « Kaki / Taille de l'étiquette : M »"""
    if b == "temu":
        return {atelier._norm(re.sub(r"^[^:]*[ée]tiquette\s*:\s*", "", x.strip())) for x in achat.split(" / ")}
    return {atelier._norm(x.split(":", 1)[1]) for x in re.split(r",\s+(?=[^:,]{2,30}:)", achat) if ":" in x}


def voulus(fiche: dict, c: str) -> set:
    """Ce que doit dire « acheté par le client » pour cette clé de variante."""
    v = {atelier._norm(x) for x in c.split(" / ") if x}
    if len(fiche.get("couleurs_dispo") or []) > 1 and fiche.get("couleur"):
        v.add(atelier._norm(fiche["couleur"]))         # Shein mélange les avis de toutes les couleurs
    return v


def propres(liste, b: str) -> list:
    """Photos envoyées par l'extension : seulement des images de la boutique, sans doublon -> [{url, achat, cote}]."""
    res, vues = [], set()
    for x in (liste if isinstance(liste, list) else [])[:80]:
        u = str(x.get("url") or "")[:400] if isinstance(x, dict) else ""
        if _photo_boutique(u, b) and u not in vues:
            vues.add(u)
            res.append({"url": u, "achat": str(x.get("achat") or "")[:200], "cote": int(x.get("cote") or 0)})
    return res


def _photo_boutique(u: str, b: str) -> bool:
    x = urlsplit(u)
    return x.scheme == "https" and bool(re.search(r"(^|\.)(kwcdn|temu)\.com$" if b == "temu" else r"(^|\.)(shein|ltwebstatic)\.com$", x.hostname or ""))


VERIFICATION = {"temu": "Temu demande une vérification (puzzle ou connexion) : fais-la dans l'onglet Temu ouvert, la suite reprend toute seule.",
                "shein": "Shein demande de confirmer que tu es humain : fais-le dans l'onglet Shein ouvert, la suite reprend toute seule."}


def recevoir(i: int, d: dict):
    """Ce que l'extension renvoie : {verification} | {reprise} | {erreur} | {photos: [{url, achat, cote}]}."""
    a = db.q1("SELECT * FROM avis_shein WHERE id = ?", (i,))
    if not a or a["etat"] not in ("lecture", "verification"):
        return
    b = atelier.boutique(a["lien"])
    if a["variante"] == TOUTES:
        from . import choix
        if d.get("verification"):
            etat, message, photos = "verification", VERIFICATION[b], None
        elif d.get("reprise"):
            etat, message, photos = "lecture", "Je lis les avis des clients pour voir le vrai article.", None
        elif d.get("erreur"):
            etat, message, photos = "erreur", str(d["erreur"])[:200], None
        else:
            etat, message, photos = "fini", "", propres(d.get("photos"), b)
        _etat(i, etat, message, photos)
        return choix.nouvelles(a, etat, message)
    if d.get("verification"):
        return _etat(i, "verification", VERIFICATION[b])
    if d.get("reprise"):
        return _etat(i, "lecture")
    if d.get("erreur"):
        return _etat(i, "erreur", str(d["erreur"])[:300])
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],)) or {}
    fiche = json.loads(p.get("donnees") or "{}")
    veut = voulus(fiche, a["variante"])
    memes, autres = [], []
    for x in propres(d.get("photos"), b):
        meme = veut <= _valeurs(x["achat"], b)
        petite = 0 < x["cote"] < COTE_MIN
        (memes if meme else autres).append({"url": x["url"], "achat": x["achat"], "meme": meme, "bonne": False if petite else None,
                                            "raison": "photo trop petite" if petite else ""})
    photos = memes[:MAX_MEMES] + autres[:MAX_AUTRES]
    if not memes:
        return _etat(i, "fini", "Aucun client n'a mis de photo pour cette variante." if veut else "Aucune photo dans les avis.", photos)
    _etat(i, "tri", "", photos)
    atelier.lancer(trier, i, fiche)


def charger(u: str) -> tuple:
    from . import paquet
    o = paquet._image_shein(u)
    if len(o) >= 4 * 1024 * 1024:
        raise RuntimeError("photo trop lourde")
    return o, "image/png" if o[:4] == b"\x89PNG" else "image/webp" if o[8:12] == b"WEBP" else "image/jpeg"


def reference_de(fiche: dict, c: str, image: bool = True) -> tuple:
    """Pour dire à l'IA quelle version est vendue : (photo de la boutique ou None, texte de la version, autres versions)."""
    vs = _memes_variantes(fiche, c)
    v = next((x for x in vs if x.get("image")), vs[0] if vs else None)
    reference = None
    try:
        u = (v or {}).get("image") or (fiche.get("images") or [""])[0]
        reference = charger(u) if u and image else None
    except RuntimeError:
        pass
    if v and len(vs) > 1:
        v = dict(v, nom=c, prix=0)          # la couleur seule, pas « Noir / M à 8 € »
    texte = ", ".join(x for x in (atelier.texte_variante(fiche, v) if v else "", fiche.get("couleur") or "") if x)
    autres = list(dict.fromkeys(cle(fiche, x["nom"]) for x in fiche.get("variantes") or [] if x not in vs))[:15] if v else []
    return reference, texte, autres


def trier(i: int, fiche: dict):
    """L'IA regarde les photos de la bonne variante. Sans IA, elles restent proposées, marquées « pas vérifiée »."""
    a = db.q1("SELECT * FROM avis_shein WHERE id = ?", (i,))
    photos, message = json.loads(a["photos"]), ""
    try:
        a_voir, images = [], []
        for p in photos:
            if p["meme"] and p["bonne"] is None:
                try:
                    images.append(charger(p["url"]))
                    a_voir.append(p)
                except RuntimeError:
                    p.update(bonne=False, raison="photo impossible à ouvrir")
        if images:
            reference, texte, autres = reference_de(fiche, a["variante"])
            avis = ia.trier_photos_avis(reference, images, fiche.get("titre") or "", texte, autres)
            for n, p in enumerate(a_voir):
                if n in avis:
                    p.update(bonne=avis[n][0], raison="" if avis[n][0] else avis[n][1] or "article mal visible")
    except Exception as e:  # noqa
        atelier.log_erreur(f"tri des photos d'avis {i}", e)
        message = "Le tri par l'IA n'a pas marché : regarde bien chaque photo." + (f" ({e})" if isinstance(e, ia.ErreurIA) else "")
    _etat(i, "fini", message, photos)


def r_avis(h, pid):
    p = db.q1("SELECT donnees FROM produits WHERE id = ?", (int(pid),)) or {}
    h.json({"avis": pour_fiche(json.loads(p.get("donnees") or "{}"))})


def r_demander(h, pid):
    h.json({"avis": demander(int(pid), str(h.corps_json().get("variante") or ""))})


def r_recevoir(h, i):
    recevoir(int(i), json.loads(h.corps(1024 * 1024).decode("utf-8") or "{}"))
    h.json({"ok": True})


ADMIN = ("admin", "equipe")
ROUTES = [
    ("GET", r"/api/produits/(\d+)/avis", r_avis, ADMIN),
    ("POST", r"/api/produits/(\d+)/avis", r_demander, ADMIN),
    ("POST", r"/api/shein/avis/(\d+)", r_recevoir, ADMIN),
]
