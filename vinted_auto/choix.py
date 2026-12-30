"""Choix automatique de la variante et des photos de référence, d'après les photos des avis (demande d'Ethan, 30/12/2026).

Même travail pour un lien collé et pour un article choisi dans « Recherche produits » :
1. toutes les photos d'avis de l'article sont lues d'un coup (avis_shein, variante « * ») ;
2. variante : celle choisie par Ethan, sinon celle, en stock, dont les clients montrent le mieux l'article ;
3. les photos d'avis sont comparées à celles de l'annonce. Fidèles : un mélange des deux. Pas fidèles : les avis seulement.
Le résultat va dans fiche["photos_choisies"], comme si Ethan avait cliqué lui-même, avec le verdict montré dans « Vérification ».
Sans photo d'avis utilisable : on continue comme avant et la vérification le dit. Lecture impossible : on attend Ethan, jamais au hasard."""
import io
import json
import threading
import time

from . import atelier, avis, db, ia

TOUTES = avis.TOUTES
VARIANTES_ESSAYEES = 3       # variantes dont on fait regarder les photos (les plus photographiées d'abord)
PHOTOS_PAR_VARIANTE = 10
ASSEZ = 4                    # bonnes photos : pas besoin de regarder une autre variante
FRAICHEUR = 7 * 86400        # avis déjà lus il y a moins longtemps : on ne rouvre pas Shein ou Temu
_verrou = threading.Lock()


def _cles(fiche: dict) -> list:
    """Variantes en stock regroupées par aspect : [(clé, [noms])]. Sans variante : [('', [])]."""
    vs = fiche.get("variantes") or []
    if not vs:
        return [("", [])]
    groupes = {}
    for v in [x for x in vs if x.get("stock") != 0] or vs:
        groupes.setdefault(avis.cle(fiche, v["nom"]), []).append(v["nom"])
    return list(groupes.items())


def _taille(fiche: dict, noms: list) -> str:
    """Dans un même aspect, la taille la plus courante."""
    return atelier.choix_variante_auto(dict(fiche, variantes=[v for v in fiche.get("variantes") or [] if v["nom"] in noms])) if noms else ""


def _bonnes(photos: list, cle: str) -> list:
    return [p for p in photos if p.get("bonne") and p.get("pour") == cle]


def meilleure_variante(fiche: dict, photos: list, imposee: str = "", prix=(0, 0)) -> tuple:
    """-> (variante, [bonnes photos d'avis]). L'avis de l'IA est noté dans chaque photo : on ne la paie pas deux fois.
    imposee : la variante voulue par Ethan. prix = (min, max) d'achat voulu, 0 = sans limite."""
    b = avis._boutique(fiche)
    prix_de = {v["nom"]: v.get("prix") or 0 for v in fiche.get("variantes") or []}
    dans_budget = lambda n: not prix_de[n] or ((not prix[0] or prix_de[n] >= prix[0]) and (not prix[1] or prix_de[n] <= prix[1]))
    groupes = _cles(fiche)
    if imposee in prix_de:
        groupes = [(avis.cle(fiche, imposee), [imposee])]
    else:
        permis = [(c, [n for n in noms if dans_budget(n)]) for c, noms in groupes if noms]
        groupes = [x for x in permis if x[1]] or groupes
    lots = []
    for c, noms in groupes:
        veut = avis.voulus(fiche, c)
        lots.append((c, noms, [p for p in photos if veut <= avis._valeurs(p["achat"], b)]))
    lots.sort(key=lambda x: -len(x[2]))
    meilleur = None
    for c, noms, siennes in lots[:VARIANTES_ESSAYEES]:
        if not siennes:
            continue
        juger(fiche, siennes[:PHOTOS_PAR_VARIANTE], c)
        bonnes = _bonnes(siennes, c)
        if meilleur is None or len(bonnes) > len(meilleur[2]):
            meilleur = (c, noms, bonnes)
        if len(bonnes) >= ASSEZ:
            break
    if not meilleur or not meilleur[2]:
        # La boutique renomme parfois ses variantes : on montre à l'IA les avis sans variante reconnue, elle dit s'ils sont de celle-ci
        noms = [n for _, l in groupes for n in l]
        nom = imposee if imposee in prix_de else _taille(fiche, noms)
        c = avis.cle(fiche, nom)
        connues = [avis.voulus(fiche, x) for x, _ in _cles(fiche)]
        ailleurs = {atelier._norm(x["nom"]) for x in fiche.get("couleurs_dispo") or []} - {atelier._norm(fiche.get("couleur") or "")}
        sans_nom = [p for p in photos if not any(v and v <= avis._valeurs(p["achat"], b) for v in connues)
                    and not ailleurs & avis._valeurs(p["achat"], b)]
        juger(fiche, sans_nom[:PHOTOS_PAR_VARIANTE], c)
        return nom, _bonnes(sans_nom, c)
    c, noms, bonnes = meilleur
    return (imposee if imposee in noms else _taille(fiche, noms)), bonnes


def juger(fiche: dict, photos: list, cle: str):
    """L'IA dit, pour chaque photo d'avis pas encore vue pour cette variante, si on y voit bien l'article."""
    a_voir, images = [], []
    for p in photos:
        if p.get("bonne") is not None and p.get("pour") == cle:
            continue
        p.update(bonne=False, pour=cle, raison="photo trop petite")
        if 0 < p.get("cote", 0) < avis.COTE_MIN:
            continue
        try:
            images.append(avis.charger(p["url"]))
            a_voir.append(p)
        except RuntimeError:
            p["raison"] = "photo impossible à ouvrir"
    if not images:
        return
    for p in a_voir:
        p.update(bonne=None, raison="")          # si l'IA est en panne, elles restent « pas vues »
    reference, texte, autres = avis.reference_de(fiche, cle)
    for n, r in ia.trier_photos_avis(reference, images, fiche.get("titre") or "", texte, autres).items():
        a_voir[n].update(bonne=r[0], raison="" if r[0] else r[1] or "article mal visible")
    for p in a_voir:
        if p["bonne"] is None:
            p.update(bonne=False, raison="pas vérifiée")


def _reduite(octets: bytes) -> tuple:
    """1000 px suffisent pour voir les détails, et la comparaison coûte trois fois moins cher."""
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(octets))).convert("RGB")
        im.thumbnail((1000, 1000))
        s = io.BytesIO()
        im.save(s, "JPEG", quality=88)
        return s.getvalue(), "image/jpeg"
    except Exception as e:  # noqa : fichier abîmé ou format inconnu
        raise RuntimeError(f"photo illisible ({e})")


def _ouvrir(urls: list) -> tuple:
    from . import paquet
    bonnes, images = [], []
    for u in urls:
        try:
            images.append(_reduite(paquet._image_shein(u)))
            bonnes.append(u)
        except RuntimeError:
            continue
    return bonnes, images


def photos_annonce(fiche: dict, variante: str) -> list:
    """Les photos de l'annonce qui peuvent montrer cette variante : les siennes d'abord, puis les photos générales."""
    v = next((x for x in fiche.get("variantes") or [] if x["nom"] == variante), {})
    siennes = [v.get("image")] + (v.get("images") or [])
    d_autres = {u for x in fiche.get("variantes") or [] if x is not v for u in [x.get("image")] + (x.get("images") or [])} - set(siennes)
    return [u for u in dict.fromkeys(siennes + atelier.images_candidates(fiche, variante)) if u and u not in d_autres][:8]


def references(fiche: dict, variante: str, bonnes: list) -> tuple:
    """-> (photos de référence, verdict {fidele, raison})."""
    u_avis, i_avis = _ouvrir([p["url"] for p in bonnes[:8]])
    if not u_avis:
        return [], {"fidele": None, "raison": "Aucune photo d'avis utilisable : je n'ai pas pu vérifier que les photos de l'annonce montrent le vrai article."}
    u_annonce, i_annonce = _ouvrir(photos_annonce(fiche, variante))
    if not u_annonce:
        return u_avis[:6], {"fidele": None, "raison": "Photos de l'annonce impossibles à ouvrir : je n'ai pris que celles des clients."}
    c = avis.cle(fiche, variante)
    _, texte, autres = avis.reference_de(fiche, c, image=False)
    r = ia.comparer_photos(i_annonce, i_avis, fiche.get("titre") or "", texte, autres)
    avis_choisis = [u_avis[i] for i in r["avis"]] or u_avis[:3 if r["fidele"] else 6]
    if not r["fidele"]:
        return avis_choisis[:6], {"fidele": False, "raison": r["raison"]}
    choisies = [u_annonce[i] for i in r["annonce"]] or u_annonce[:1]
    # Les clients d'abord : c'est l'article réel
    return (avis_choisis[:max(3, 6 - len(choisies))] + choisies)[:6], {"fidele": True, "raison": r["raison"]}


# ---------------------------------------------------------------- Étapes d'un article

def _annonces(pid: int, statut: str, message: str = "", depuis=("lecture", "variante", "generation", "echec")):
    db.ex(f"UPDATE annonces SET statut = ?, erreur = ?, maj = ? WHERE produit_id = ? AND statut IN ({','.join('?' * len(depuis))})",
          (statut, message, time.time(), pid, *depuis))


def a_la_main(pid: int, message: str):
    """Le logiciel ne peut pas choisir : Ethan le fait, comme avant."""
    db.maj("produits", pid, choix_auto="")
    _annonces(pid, "variante", message[:300], ("lecture", "generation"))


def demarrer(pid: int):
    """Fiche lue : on demande les photos d'avis, puis la rédaction suit toute seule."""
    p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
    fiche = json.loads(p["donnees"] or "{}")
    if not fiche.get("goods_id") or avis._boutique(fiche, p["lien"]) not in avis.NOMS:
        return a_la_main(pid, "Les photos d'avis ne se lisent pas sur ce lien : choisis la variante et les photos.")
    a = db.q1("SELECT * FROM avis_shein WHERE goods_id = ? AND variante = ?", (fiche["goods_id"], TOUTES))
    if a and a["etat"] == "fini" and time.time() - a["quand"] < FRAICHEUR:
        db.maj("produits", pid, choix_auto="pret")
        _annonces(pid, "generation", "", ("lecture", "variante"))
        return atelier.lancer(atelier.generer, pid)
    db.maj("produits", pid, choix_auto="avis")
    _annonces(pid, "lecture", "Je vais lire les avis des clients pour voir le vrai article.", ("lecture", "variante", "generation"))
    if not a or a["etat"] not in ("attente", "lecture", "verification"):
        # Sans PC précis : c'est le mini PC qui ouvre les avis, le portable n'est pas dérangé
        db.ex("INSERT INTO avis_shein(goods_id, variante, lien, produit_id, etat, quand, pc) VALUES (?, ?, ?, ?, 'attente', ?, '') "
              "ON CONFLICT(goods_id, variante) DO UPDATE SET lien = excluded.lien, produit_id = excluded.produit_id, etat = 'attente', "
              "message = '', quand = excluded.quand, pc = ''", (fiche["goods_id"], TOUTES, fiche.get("lien") or p["lien"], pid, time.time()))


def ranger_avis(goods_id: str, lien: str, pid: int, photos: list):
    """Avis lus pendant la recherche de produits : gardés comme s'ils venaient d'être demandés."""
    db.ex("INSERT INTO avis_shein(goods_id, variante, lien, produit_id, etat, quand, photos) VALUES (?, ?, ?, ?, 'fini', ?, ?) "
          "ON CONFLICT(goods_id, variante) DO UPDATE SET etat = 'fini', message = '', quand = excluded.quand, photos = excluded.photos",
          (goods_id, TOUTES, lien, pid, time.time(), json.dumps(photos, ensure_ascii=False)))


def nouvelles(a: dict, etat: str, message: str = ""):
    """La lecture des avis avance (avis.recevoir) : les articles qui les attendent suivent."""
    for p in db.q("SELECT id FROM produits WHERE goods_id = ? AND choix_auto = 'avis' AND brouillon = 0", (a["goods_id"],)):
        if etat == "fini":
            db.maj("produits", p["id"], choix_auto="pret")
            _annonces(p["id"], "generation", "", ("lecture",))
            atelier.lancer(atelier.generer, p["id"])
        elif etat == "erreur":
            a_la_main(p["id"], f"Avis pas lus ({message}) Clique « Choisir tout seul d'après les avis », ou choisis toi-même la variante et les photos.")
        else:
            _annonces(p["id"], "lecture", message, ("lecture",))


def pret(pid: int) -> bool:
    """Appelé avant chaque rédaction : fait le choix s'il reste à faire. Faux = la rédaction doit attendre."""
    with _verrou:
        p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
        if not p or p["choix_auto"] not in ("avis", "pret"):
            return True
        if p["choix_auto"] == "avis":
            demarrer(pid)
            return False
        fiche = json.loads(p["donnees"] or "{}")
        a = db.q1("SELECT * FROM avis_shein WHERE goods_id = ? AND variante = ?", (fiche.get("goods_id"), TOUTES)) or {}
        photos = json.loads(a.get("photos") or "[]")
        voulue = (atelier.variante_de(fiche, atelier.demande_du_produit(p)) or {}).get("nom", "")
        try:
            variante, bonnes = meilleure_variante(fiche, photos, voulue)
            choisies, verdict = references(fiche, variante, bonnes)
        except Exception as e:  # noqa
            if not isinstance(e, ia.ErreurIA):
                atelier.log_erreur(f"choix automatique {pid}", e)
            a_la_main(pid, f"Le choix automatique n'a pas marché ({e}). Clique « Choisir tout seul d'après les avis », ou choisis toi-même.")
            return False
        finally:
            if a:
                db.ex("UPDATE avis_shein SET photos = ? WHERE id = ?", (json.dumps(photos, ensure_ascii=False), a["id"]))
        # Relue ou choisie à la main pendant ce temps : le choix d'Ethan passe avant
        p2 = db.q1("SELECT choix_auto, donnees FROM produits WHERE id = ?", (pid,))
        if not p2 or p2["choix_auto"] != "pret":
            return bool(p2)
        if variante:
            fiche["variante_choisie"] = variante
        fiche["verdict_avis"] = dict(verdict, bonnes=len(bonnes), lues=len(photos))
        if choisies:
            fiche["photos_choisies"] = choisies
            _montrer(fiche, variante, photos, pid)
        else:
            fiche.pop("photos_choisies", None)
        champs = {"donnees": fiche, "choix_auto": "fait"}
        if variante:
            champs["taille_demandee"] = variante[:atelier.MAX_VARIANTE]
            if not voulue and len(fiche.get("variantes") or []) > 1:
                champs["variante_auto_faite"] = variante
        db.maj("produits", pid, **champs)
        return True


def _montrer(fiche: dict, variante: str, photos: list, pid: int):
    """Les avis de cette variante, avec l'avis de l'IA, au même endroit que lorsqu'Ethan les cherche lui-même."""
    c, b = avis.cle(fiche, variante), avis._boutique(fiche)
    veut = avis.voulus(fiche, c)
    meme = lambda p: p.get("pour") == c or veut <= avis._valeurs(p["achat"], b)
    l = [{"url": p["url"], "achat": p["achat"], "meme": meme(p), "bonne": p.get("bonne") if p.get("pour") == c else None,
          "raison": p.get("raison", "") if p.get("pour") == c else ""} for p in photos]
    l.sort(key=lambda p: not p["meme"])
    db.ex("INSERT INTO avis_shein(goods_id, variante, lien, produit_id, etat, quand, photos) VALUES (?, ?, ?, ?, 'fini', ?, ?) "
          "ON CONFLICT(goods_id, variante) DO UPDATE SET etat = 'fini', message = '', quand = excluded.quand, photos = excluded.photos",
          (fiche["goods_id"], c, fiche.get("lien") or "", pid, time.time(), json.dumps(l, ensure_ascii=False)))


def alertes(fiche: dict) -> list:
    """Ce qui ne respecte pas les critères d'Ethan : on prévient, on ne bloque pas (il veut peut-être absolument cet article)."""
    from . import recherche
    c, b, r = recherche.criteres(), avis._boutique(fiche), []
    n = lambda x: f"{x:,}".replace(",", " ")
    if fiche.get("note") and fiche["note"] <= c["note_min"]:
        r.append(f"Note de {fiche['note']:g} sur 5".replace(".", ",") + f" (tu veux plus de {c['note_min']:g})".replace(".", ","))
    mini = c["avis_" + b] if b in avis.NOMS else 0
    if fiche.get("nb_avis") is not None and fiche["nb_avis"] < mini:
        r.append(f"{n(fiche['nb_avis'])} avis seulement (tu en veux {n(mini)})")
    if b == "temu" and fiche.get("ventes") is not None and fiche["ventes"] < c["ventes_min"]:
        r.append(f"{n(fiche['ventes'])} ventes seulement (tu en veux {n(c['ventes_min'])})")
    return r


def pour_verification(fiche: dict, images: list) -> dict:
    """Vérification : les photos de référence, avec leur origine, et ce que la comparaison a donné."""
    de_clients = avis.urls(fiche)
    return {"references": [{"url": u, "avis": u in de_clients} for u in images], "verdict": fiche.get("verdict_avis"), "alertes": alertes(fiche)}


def r_reessayer(h, pid):
    p = db.q1("SELECT * FROM produits WHERE id = ?", (int(pid),))
    if not p or p["statut"] != "lu":
        raise ValueError("La fiche produit n'a pas encore été lue.")
    if not db.q1("SELECT 1 FROM annonces WHERE produit_id = ? AND statut = 'variante'", (p["id"],)):
        raise ValueError("Cette annonce n'attend plus de choix.")
    demarrer(p["id"])
    h.json({"ok": True})


ROUTES = [("POST", r"/api/produits/(\d+)/choix-auto", r_reessayer, ("admin", "equipe"))]
