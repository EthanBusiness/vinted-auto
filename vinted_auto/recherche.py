"""Onglet « Recherche produits » : Ethan dit ce qu'il veut aujourd'hui, le logiciel lui présente une sélection (demande du 30/12/2026).

1. L'IA transforme sa demande en quelques recherches ; l'extension 3.16 ouvre les pages de résultats Shein et Temu, comme lui à la main.
2. Ici on garde ce qui a beaucoup d'avis, beaucoup de ventes et une bonne note, dans son budget. Shein n'affiche pas ses ventes : seul
   le nombre d'avis y sert de preuve.
3. L'extension ouvre ensuite chaque fiche et ses avis. Sans assez de photos de clients utilisables, l'article est écarté.
4. Ethan choisit ; seuls ceux-là deviennent des annonces (choix.py prépare variante et photos, tout finit dans « Vérification »).

Une page à la fois, avec des pauses, dans le Chrome du PC des tâches automatiques. Puzzle : tout s'arrête et Ethan le résout."""
import json
import re
import threading
import time
from urllib.parse import quote

from . import atelier, avis, choix, db, ia, postes

EXTENSION = [3, 16]
VU = {"quand": 0.0}
SANS_NOUVELLES = 6 * 60          # une page se lit en 2 minutes au plus ; sans réponse, on la redonne
AVEC_PUZZLE = 25 * 60            # l'extension attend Ethan 20 minutes
FICHES_PAR_ARTICLE = 3           # on ouvre au plus 3 fiches par article voulu
EN_COURS = ("preparation", "recherche", "tri", "lecture")
_verrou = threading.RLock()

DEFAUT = {"boutiques": ["shein", "temu"], "prix_min": 0, "prix_max": 0, "note_min": 4.5, "ventes_min": 1000,
          "avis_shein": 100, "avis_temu": 50, "nombre": 20, "photos_min": 2}
LIMITES = {"prix_min": (0, 1000), "prix_max": (0, 1000), "note_min": (0, 5), "ventes_min": (0, 10 ** 6), "avis_shein": (0, 1000),
           "avis_temu": (0, 10 ** 6), "nombre": (1, 60), "photos_min": (1, 10)}


def criteres(d: dict = None) -> dict:
    """Critères complets et valides : ceux donnés, sinon les derniers utilisés, sinon ceux par défaut."""
    d = json.loads(db.reglage("recherche_criteres") or "{}") if d is None else d
    c = dict(DEFAUT)
    for k, (mini, maxi) in LIMITES.items():
        try:
            v = float(str(d.get(k, c[k])).replace(",", ".") or 0)
        except ValueError:
            raise ValueError("Écris les critères en chiffres.")
        if not mini <= v <= maxi:           # refuse aussi « nan »
            raise ValueError(f"Critère hors limites : {v:g} (entre {mini} et {maxi}).")
        c[k] = v if k in ("prix_min", "prix_max", "note_min") else int(v)
    b = [x for x in d.get("boutiques", c["boutiques"]) if x in avis.NOMS]
    if not b:
        raise ValueError("Coche Shein, Temu, ou les deux.")
    if c["prix_max"] and c["prix_max"] < c["prix_min"]:
        raise ValueError("Le prix maximum est plus petit que le minimum.")
    return dict(c, boutiques=b)


def _texte_prix(c: dict) -> str:
    f = lambda x: f"{x:g} €"
    if c["prix_min"] and c["prix_max"]:
        return f"entre {f(c['prix_min'])} et {f(c['prix_max'])}"
    return f"plus de {f(c['prix_min'])}" if c["prix_min"] else f"moins de {f(c['prix_max'])}" if c["prix_max"] else "peu importe"


def _r(rid: int) -> dict:
    r = db.q1("SELECT * FROM recherches_boutiques WHERE id = ?", (rid,))
    if not r:
        raise ValueError("Recherche introuvable.")
    return dict(r, criteres=json.loads(r["criteres"]), pages=json.loads(r["pages"]))


def _maj(rid: int, **champs):
    champs["maj"] = time.time()
    for k, v in champs.items():
        if isinstance(v, (list, dict)):
            champs[k] = json.dumps(v, ensure_ascii=False)
    db.ex(f"UPDATE recherches_boutiques SET {', '.join(k + ' = ?' for k in champs)} WHERE id = ?", (*champs.values(), rid))


def _maj_t(tid: int, **champs):
    champs["maj"] = time.time()
    db.ex(f"UPDATE trouvailles SET {', '.join(k + ' = ?' for k in champs)} WHERE id = ?", (*champs.values(), tid))


# ---------------------------------------------------------------- Lancer, arrêter

def lancer(demande: str, crit: dict, ici: bool = False) -> int:
    c = criteres(crit)
    with _verrou:
        if db.q1(f"SELECT 1 FROM recherches_boutiques WHERE etat IN ({','.join('?' * len(EN_COURS))}, 'pause')", EN_COURS):
            raise ValueError("Une recherche est déjà en cours : attends la fin, ou arrête-la.")
        db.set_reglage("recherche_criteres", json.dumps(c))
        now = time.time()
        rid = db.ex("INSERT INTO recherches_boutiques(demande, criteres, pc, cree, maj) VALUES (?, ?, ?, ?, ?)",
                    (demande.strip()[:500], json.dumps(c), db.pc_actuel() if ici else "", now, now))
    atelier.lancer(preparer, rid)
    return rid


def adresse(b: str, mots: str) -> str:
    # Shein : rien de plus que les mots. Une adresse avec tri et prix déclenche tout de suite sa vérification (vu le 30/12/2026).
    # Temu : filter_items=1:1 = « Meilleures ventes » (vérifié le 30/12/2026).
    return f"https://fr.shein.com/pdsearch/{quote(mots, safe='')}/" if b == "shein" else \
        f"https://www.temu.com/fr/search_result.html?search_key={quote(mots, safe='')}&filter_items=1%3A1"


def preparer(rid: int):
    r = _r(rid)
    try:
        mots = ia.mots_de_recherche(r["demande"], _texte_prix(r["criteres"]))
        if not mots:
            raise ia.ErreurIA("L'IA n'a trouvé aucun mot de recherche : précise ta demande.")
    except Exception as e:  # noqa
        if not isinstance(e, ia.ErreurIA):
            atelier.log_erreur(f"recherche {rid}", e)
        return _maj(rid, etat="erreur", message=str(e)[:300])
    pages = [{"boutique": b, "mots": m, "lien": adresse(b, m), "etat": ""} for m in mots for b in r["criteres"]["boutiques"]]
    with _verrou:
        if _r(rid)["etat"] == "preparation":
            _maj(rid, pages=pages, etat="recherche")


def arreter(rid: int):
    with _verrou:
        if _r(rid)["etat"] not in EN_COURS + ("pause",):
            return
        db.ex("UPDATE trouvailles SET etat = 'candidat' WHERE recherche_id = ? AND etat IN ('a_lire', 'lecture')", (rid,))
        _maj(rid, etat="arretee", message="", tache="", attend_ethan=0)


def reprendre(rid: int):
    with _verrou:
        r = _r(rid)
        if r["etat"] == "pause":
            fiches = db.q1("SELECT 1 FROM trouvailles WHERE recherche_id = ? AND etat IN ('a_lire', 'lecture')", (rid,))
            _maj(rid, etat="lecture" if fiches else "recherche", message="", tache="", attend_ethan=0)


# ---------------------------------------------------------------- Ce que l'extension doit ouvrir

def a_lire(version: str, pc: str = ""):
    """La prochaine page à ouvrir, une seule à la fois pour toute la recherche. None s'il n'y a rien."""
    if [int(x) for x in re.findall(r"\d+", version)[:2]] < EXTENSION:
        return None
    VU["quand"] = time.time()
    with _verrou:
        r = db.q1("SELECT * FROM recherches_boutiques WHERE etat IN ('recherche', 'lecture') ORDER BY id")
        if not r or not postes.fiche_pour(r["pc"] or "", pc):
            return None
        if r["tache"] and time.time() - r["tache_le"] < (AVEC_PUZZLE if r["attend_ethan"] else SANS_NOUVELLES):
            return None
        rid, pages = r["id"], json.loads(r["pages"])
        quoi, _, num = r["tache"].partition("-")
        if quoi == "page":          # Chrome fermé en route ou page bloquée : on la passe, sinon elle reviendrait sans fin
            pages[int(num)].update(etat="erreur", erreur="Chrome n'a pas répondu")
            _maj(rid, pages=pages, tache="")
            if all(p["etat"] for p in pages):
                _maj(rid, etat="tri")
                atelier.lancer(trier, rid)
                return None
        elif quoi == "fiche":
            _maj_t(int(num), etat="ecartee", raison="Chrome n'a pas répondu")
            _maj(rid, tache="")
            _finir(rid)
        if r["etat"] == "recherche":
            i = next((i for i, p in enumerate(pages) if not p["etat"]), None)
            if i is None:
                return None
            p = pages[i]
            _maj(rid, tache=f"page-{i}", tache_le=time.time(), attend_ethan=0)
            return {"id": f"rech-{rid}-page-{i}", "type": "page", "lien": p["lien"], "chemin": f"/api/recherche/{rid}/page/{i}"}
        t = db.q1("SELECT * FROM trouvailles WHERE recherche_id = ? AND etat IN ('lecture', 'a_lire') ORDER BY rang", (rid,))
        if not t:
            return None
        _maj_t(t["id"], etat="lecture")
        _maj(rid, tache=f"fiche-{t['id']}", tache_le=time.time(), attend_ethan=0)
        return {"id": f"rech-fiche-{t['id']}", "type": "fiche", "lien": t["lien"], "noms": [], "chemin": f"/api/recherche/article/{t['id']}/lu"}


def _attente(rid: int, b: str, d: dict) -> bool:
    """Puzzle affiché, résolu, ou laissé sans réponse. Vrai = rien d'autre à faire de ce message."""
    if d.get("verification"):
        _maj(rid, attend_ethan=1, tache_le=time.time(), message=avis.VERIFICATION[b])
    elif d.get("reprise"):
        _maj(rid, attend_ethan=0, tache_le=time.time(), message="")
    elif d.get("puzzle"):       # Ethan n'était pas là : on arrête d'ouvrir des pages, on ne force jamais
        _maj(rid, etat="pause", tache="", attend_ethan=0,
             message=f"{avis.NOMS[b]} demande une vérification et personne n'était devant. Quand tu es devant le PC qui cherche, clique « Reprendre ».")
    else:
        return False
    return True


def recevoir_page(rid: int, i: int, d: dict):
    """Résultats d'une page : {articles: [{goods_id, lien, titre, image, prix, note, nb_avis, ventes}]} ou {erreur} ou un puzzle."""
    with _verrou:
        r = _r(rid)
        if r["etat"] != "recherche" or not 0 <= i < len(r["pages"]) or r["pages"][i]["etat"]:
            return
        p, c = r["pages"][i], r["criteres"]
        if _attente(rid, p["boutique"], d):
            return
        lus = d.get("articles") if isinstance(d.get("articles"), list) else []
        bons = sum(_candidat(r, p["boutique"], x, n) for n, x in enumerate(lus[:60]) if isinstance(x, dict))
        p.update(etat="erreur" if d.get("erreur") else "lue", vus=len(lus), bons=bons, erreur=str(d.get("erreur") or "")[:200])
        finie = all(x["etat"] for x in r["pages"])
        _maj(rid, pages=r["pages"], tache="", attend_ethan=0, message="", etat="tri" if finie else "recherche")
    if finie:
        atelier.lancer(trier, rid)


def _nombre(v) -> int:
    try:
        return max(0, int(float(v or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def _candidat(r: dict, b: str, x: dict, n: int) -> bool:
    """Garde l'article s'il respecte les critères. Vrai s'il est nouveau et retenu."""
    c, lien = r["criteres"], str(x.get("lien") or "")[:600]
    gid, titre = atelier.goods_id_de(lien), str(x.get("titre") or "").strip()[:300]
    prix, note, nb = atelier.lire_prix(x.get("prix")), atelier.lire_prix(x.get("note")), _nombre(x.get("nb_avis"))
    ventes = _nombre(x["ventes"]) if x.get("ventes") is not None else None
    if atelier.boutique(lien) != b or not gid or not titre or not prix:
        return False
    if note <= c["note_min"] or nb < c["avis_" + b] or (b == "temu" and (ventes or 0) < c["ventes_min"]):
        return False
    if prix < c["prix_min"] or (c["prix_max"] and prix > c["prix_max"]):
        return False
    # Déjà choisi, déjà refusé, ou déjà dans tes articles : pas la peine de le remontrer
    if db.q1("SELECT 1 FROM trouvailles WHERE goods_id = ? AND boutique = ? AND (recherche_id = ? OR etat IN ('choisie', 'refusee'))", (gid, b, r["id"])) or \
            any(atelier.boutique(p["lien"]) == b for p in db.q("SELECT lien FROM produits WHERE goods_id = ? AND brouillon = 0", (gid,))):
        return False
    image = str(x.get("image") or "")[:400]
    now = time.time()
    db.ex("INSERT INTO trouvailles(recherche_id, boutique, goods_id, lien, titre, image, prix, note, nb_avis, ventes, rang, cree, maj) "
          "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
          (r["id"], b, gid, atelier.lien_propre(lien), titre, image if avis._photo_boutique(image, b) else "", prix, note, nb, ventes, n, now, now))
    return True


def trier(rid: int):
    """L'IA écarte ce qui n'a rien à voir avec la demande, puis on range : les plus vendus d'abord, une boutique sur deux."""
    r = _r(rid)
    l = db.q("SELECT * FROM trouvailles WHERE recherche_id = ? AND etat = 'candidat' ORDER BY id", (rid,))
    if not l:
        rates = [p for p in r["pages"] if p["etat"] == "erreur"]
        return _maj(rid, etat="erreur" if len(rates) == len(r["pages"]) else "finie", message=(
            f"Aucune page n'a pu être lue : {rates[0]['erreur']}" if rates and len(rates) == len(r["pages"]) else
            "Aucun article ne respecte tes critères : baisse le nombre de ventes ou d'avis, ou élargis le budget."))
    message = ""
    try:
        gardes = ia.trier_resultats(r["demande"], [(i, t["titre"], t["prix"]) for i, t in enumerate(l)])
        if not gardes:
            message = "L'IA n'a trouvé aucun résultat proche de ta demande : essaie d'autres mots."
    except Exception as e:  # noqa : sans ce tri, Ethan voit simplement des articles moins bien ciblés
        if not isinstance(e, ia.ErreurIA):
            atelier.log_erreur(f"tri de la recherche {rid}", e)
        gardes = set(range(len(l)))
    par_boutique = {}
    for i, t in enumerate(l):
        if i in gardes:
            par_boutique.setdefault(t["boutique"], []).append(t)
        else:
            _maj_t(t["id"], etat="ecartee", raison="ne correspond pas à ta demande, ou déjà présent dans la liste")
    ordre = []
    for b in par_boutique.values():
        b.sort(key=lambda t: (-(t["ventes"] or 0), -t["nb_avis"], t["rang"]))
        ordre += [(k, t["boutique"], t["id"]) for k, t in enumerate(b)]
    ordre.sort()
    with _verrou:
        if _r(rid)["etat"] != "tri":
            return              # arrêtée entre-temps
        for k, (_, _, tid) in enumerate(ordre[:r["criteres"]["nombre"] * FICHES_PAR_ARTICLE]):
            _maj_t(tid, etat="a_lire", rang=k)
        _maj(rid, etat="lecture" if ordre else "finie", message=message)


def recevoir_article(tid: int, d: dict):
    """La fiche et les photos d'avis d'un article : {fiche, photos} ou {erreur} ou un puzzle."""
    with _verrou:
        t = db.q1("SELECT * FROM trouvailles WHERE id = ?", (tid,))
        if not t or t["etat"] != "lecture":
            return
        rid = t["recherche_id"]
        if _attente(rid, t["boutique"], d):
            return
        _maj(rid, attend_ethan=0, message="", tache="")
        raison = str(d.get("erreur") or "")[:200]
        if not raison:
            try:
                fiche = atelier.nettoyer_fiche(d.get("fiche"))
                raison = _hors_criteres(_r(rid)["criteres"], fiche)
            except ValueError as e:
                raison = str(e)
        if raison:
            _maj_t(tid, etat="ecartee", raison=raison)
        else:
            photos = avis.propres(d.get("photos"), t["boutique"])
            _maj_t(tid, etat="tri", fiche=json.dumps(fiche, ensure_ascii=False), photos=json.dumps(photos, ensure_ascii=False), titre=fiche["titre"])
    if raison:
        _finir(rid)
    else:
        atelier.lancer(regarder, tid)


def _hors_criteres(c: dict, fiche: dict) -> str:
    vs = fiche["variantes"]
    if vs and all(v["stock"] == 0 for v in vs):
        return "plus en stock"
    prix = [v["prix"] for v in vs if v["prix"] and v["stock"] != 0] or [fiche["prix"]]
    if c["prix_max"] and min(prix) > c["prix_max"] or max(prix) < c["prix_min"]:
        return "hors budget sur sa fiche"
    return ""


def regarder(tid: int):
    """Les photos des clients sont-elles assez bonnes pour s'appuyer dessus ? Et sur quelle variante ?"""
    t = db.q1("SELECT * FROM trouvailles WHERE id = ?", (tid,))
    r = _r(t["recherche_id"])
    c, fiche, photos = r["criteres"], json.loads(t["fiche"]), json.loads(t["photos"])
    champs = {}
    try:
        if len(photos) >= c["photos_min"]:
            variante, bonnes = choix.meilleure_variante(fiche, photos, prix=(c["prix_min"], c["prix_max"]))
            v = next((x for x in fiche["variantes"] if x["nom"] == variante), None)
            champs = {"variante": variante, "prix": (v or {}).get("prix") or fiche["prix"] or t["prix"]}
        else:
            bonnes = []
        if len(bonnes) >= c["photos_min"]:
            champs["etat"] = "gardee"
        else:
            champs.update(etat="ecartee", raison=f"{len(bonnes)} photo{'s' if len(bonnes) > 1 else ''} de client utilisable{'s' if len(bonnes) > 1 else ''} seulement"
                          if photos else "aucune photo de client")
    except Exception as e:  # noqa
        if not isinstance(e, ia.ErreurIA):
            atelier.log_erreur(f"photos d'avis de la trouvaille {tid}", e)
        champs = {"etat": "ecartee", "raison": f"photos d'avis pas vérifiées : {e}"[:300]}
        if isinstance(e, ia.ErreurIA):          # clé refusée, plus de crédit… : inutile d'ouvrir 40 autres fiches
            with _verrou:
                if _r(r["id"])["etat"] == "lecture":
                    _maj(r["id"], etat="pause", message=f"{e} Ensuite, clique « Reprendre ».")
            champs["etat"] = "a_lire"
    _maj_t(tid, photos=json.dumps(photos, ensure_ascii=False), **champs)
    _finir(r["id"])


def _finir(rid: int):
    """Assez d'articles, ou plus rien à ouvrir : la recherche est finie."""
    with _verrou:
        r = _r(rid)
        if r["etat"] != "lecture":
            return
        n = {x["etat"]: x["n"] for x in db.q("SELECT etat, COUNT(*) AS n FROM trouvailles WHERE recherche_id = ? GROUP BY etat", (rid,))}
        assez = sum(n.get(e, 0) for e in ("gardee", "choisie", "refusee")) >= r["criteres"]["nombre"]
        if assez:
            db.ex("UPDATE trouvailles SET etat = 'candidat' WHERE recherche_id = ? AND etat IN ('a_lire', 'lecture')", (rid,))
        elif any(n.get(e) for e in ("a_lire", "lecture", "tri")):
            return
        _maj(rid, etat="finie", tache="", attend_ethan=0, message="")


def reprendre_au_demarrage():
    for r in db.q("SELECT id, etat FROM recherches_boutiques WHERE etat IN ('preparation', 'tri')"):
        atelier.lancer(preparer if r["etat"] == "preparation" else trier, r["id"])
    for t in db.q("SELECT id FROM trouvailles WHERE etat = 'tri'"):
        atelier.lancer(regarder, t["id"])


# ---------------------------------------------------------------- Ethan choisit

def choisir(articles: list, comptes: list, type_produit: str = "") -> dict:
    """articles = [{id, variante}]. Chacun devient un produit ; variante et photos se préparent d'après les avis déjà lus."""
    if not articles:
        raise ValueError("Choisis au moins un article.")
    if not comptes:
        raise ValueError(atelier.AUCUN_COMPTE)
    comptes = atelier.comptes_publiables(comptes)
    faits = []
    with _verrou:                    # double clic : le 2e passage ne trouve plus rien à lancer
        for x in articles:
            t = db.q1("SELECT * FROM trouvailles WHERE id = ? AND etat = 'gardee'", (_nombre(x.get("id")),))
            if not t:
                continue
            fiche, now = json.loads(t["fiche"]), time.time()
            voulue = str(x.get("variante") or t["variante"])
            fiche["variante_choisie"] = voulue if voulue in {v["nom"] for v in fiche["variantes"]} else ""
            pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, donnees, brouillon, cree, maj) VALUES (?, ?, ?, 'lu', ?, 1, ?, ?)",
                        (t["lien"], fiche["goods_id"] or t["goods_id"], fiche["sku"], json.dumps(fiche, ensure_ascii=False), now, now))
            atelier.retenir_categorie(fiche["goods_id"], fiche["cat_id"], fiche["categorie"])
            choix.ranger_avis(fiche["goods_id"] or t["goods_id"], t["lien"], pid, json.loads(t["photos"]))
            _maj_t(t["id"], etat="choisie", produit_id=pid)
            atelier.activer_brouillon(pid, comptes, fiche["variante_choisie"], type_produit, auto=True)
            faits.append(pid)
    if not faits:
        raise ValueError("Ces articles sont déjà lancés.")
    return {"produits": faits, "annonces": len(faits) * len(comptes)}


# ---------------------------------------------------------------- Page

def _resume(r: dict) -> dict:
    n = {x["etat"]: x["n"] for x in db.q("SELECT etat, COUNT(*) AS n FROM trouvailles WHERE recherche_id = ? GROUP BY etat", (r["id"],))}
    message = r["message"]
    if r["etat"] in ("recherche", "lecture") and not r["attend_ethan"] and not r["tache"] and time.time() - max(r["maj"], postes.DEMARRAGE) > 120:
        message = "Aucun Chrome ouvert n'a l'extension 3.16 : installe-la (page Extension), la recherche partira toute seule." \
            if time.time() - VU["quand"] > 120 else "Ça attend le PC qui doit chercher : ouvre Chrome dessus."
    return {"id": r["id"], "demande": r["demande"], "criteres": json.loads(r["criteres"]), "etat": r["etat"], "message": message,
            "attend_ethan": bool(r["attend_ethan"]), "cree": r["cree"], "pages": json.loads(r["pages"]), "nombres": n}


def r_liste(h):
    l = [_resume(r) for r in db.q("SELECT * FROM recherches_boutiques ORDER BY id DESC LIMIT 15")]
    h.json({"criteres": criteres(), "coef": float(db.reglage("prix_coef") or 3), "recherches": l})


def r_une(h, rid):
    r = db.q1("SELECT * FROM recherches_boutiques WHERE id = ?", (int(rid),))
    if not r:
        raise ValueError("Recherche introuvable.")
    articles, ecartes = [], []
    for t in db.q("SELECT * FROM trouvailles WHERE recherche_id = ? AND etat IN ('gardee', 'choisie', 'refusee', 'ecartee') ORDER BY rang, id", (r["id"],)):
        d = {k: t[k] for k in ("id", "boutique", "lien", "titre", "image", "prix", "note", "nb_avis", "ventes", "etat", "raison", "variante", "produit_id")}
        if t["etat"] == "ecartee":
            ecartes.append(d)
            continue
        fiche = json.loads(t["fiche"] or "{}")
        d["image"] = d["image"] or (fiche.get("images") or [""])[0]
        d["photos"] = [p["url"] for p in json.loads(t["photos"]) if p.get("bonne") and p.get("pour") == avis.cle(fiche, t["variante"])][:8]
        d["variantes"] = [{k: v.get(k) for k in ("nom", "prix", "stock")} for v in fiche.get("variantes") or []]
        articles.append(d)
    h.json(dict(_resume(r), articles=articles, ecartes=ecartes))


def r_lancer(h):
    d = h.corps_json()
    h.json({"id": lancer(str(d.get("demande") or ""), d.get("criteres") if isinstance(d.get("criteres"), dict) else {}, bool(d.get("ici")))})


def r_action(h, rid, quoi):
    (arreter if quoi == "arreter" else reprendre)(int(rid))
    h.json({"ok": True})


def r_refuser(h, tid):
    oui = bool(h.corps_json().get("oui", True))
    db.ex("UPDATE trouvailles SET etat = ? WHERE id = ? AND etat = ?", ("refusee", int(tid), "gardee") if oui else ("gardee", int(tid), "refusee"))
    h.json({"ok": True})


def r_choisir(h):
    d = h.corps_json()
    l = [x for x in d.get("articles") or [] if isinstance(x, dict)]
    h.json(choisir(l, [str(x) for x in d.get("comptes") or []], str(d.get("type") or "")))


def _corps(h) -> dict:
    d = json.loads(h.corps(4 * 1024 * 1024).decode("utf-8") or "{}")
    return d if isinstance(d, dict) else {}


def r_page(h, rid, i):
    recevoir_page(int(rid), int(i), _corps(h))
    h.json({"ok": True})


def r_article(h, tid):
    recevoir_article(int(tid), _corps(h))
    h.json({"ok": True})


ADMIN = ("admin", "equipe")
ROUTES = [
    ("GET", r"/api/recherche", r_liste, ADMIN),
    ("POST", r"/api/recherche", r_lancer, ADMIN),
    ("GET", r"/api/recherche/(\d+)", r_une, ADMIN),
    ("POST", r"/api/recherche/(\d+)/(arreter|reprendre)", r_action, ADMIN),
    ("POST", r"/api/recherche/choisir", r_choisir, ADMIN),
    ("POST", r"/api/recherche/article/(\d+)/refuser", r_refuser, ADMIN),
    ("POST", r"/api/recherche/(\d+)/page/(\d+)", r_page, ADMIN),
    ("POST", r"/api/recherche/article/(\d+)/lu", r_article, ADMIN),
]
