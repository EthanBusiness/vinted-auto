"""Onglet « Articles » : ajouter un article sur d'autres comptes, depuis une annonce de Vinted Auto ou une annonce en ligne.

Une annonce est créée par compte coché, dans le circuit normal (texte et photos propres au compte, vérification, publication).
Elle part de la variante, des photos choisies et du prix de l'annonce cliquée, ou de sa dernière modification. Annonce jamais
faite avec Vinted Auto : sa fiche Shein est relue, puis Ethan choisit la variante et les photos. Rien n'est publié ici.
"""
import json
import threading
import time

from . import atelier, compta, db, modifier, ventes

_verrou = threading.Lock()


def _annonce(i):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (i,)) if i else None


def _cible(quoi: str, i: str, lien: str = "") -> dict:
    """L'article cliqué. quoi : « annonces » (n° dans Vinted Auto) ou « en-ligne » (n° Vinted).
    « annonce » et « produit » : ce dont on repart, ou None si la fiche est à relire depuis « lien »."""
    if quoi == "annonces":
        l, a = None, _annonce(int(i))
        if not a:
            raise ValueError("Annonce introuvable.")
    else:
        l = modifier.trouver(i)
        a = db.q1("SELECT * FROM annonces WHERE remplace_vinted_id = ? AND titre_base != '' ORDER BY id DESC", (l["id"],)) or _annonce(l["annonce_id"])
    compte = (l or a)["compte_id"]
    while a:                # modifiée depuis, avec le choix de la variante et des photos déjà fait : on suit la modification
        m = db.q1("SELECT * FROM annonces WHERE remplace_annonce_id = ? AND id > ? AND titre_base != '' ORDER BY id DESC", (a["id"], a["id"]))
        if not m:
            break
        a = m
    # Le prix affiché sur Vinted, ou celui de la modification en préparation. fixe : il est repris tel quel ; sinon la règle le recalcule
    en_prep = a and a["modif_etat"] == "preparation"
    prix = l["prix"] if l and not en_prep else a["prix"]
    fixe = bool(l or a["prix_manuel"] or a["remplace_vinted_id"] or a["statut"] in ("envoi", "en_file", "publiee"))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],)) if a else None
    skus = {compta._sn(s) for s in (atelier.sku_de(p) if p else "", l["sku"] if l else "") if s}
    connu = (p["lien"] if p else "") or (l["lien"] if l else "")
    variante = atelier.demande_du_produit(p) if p else l["variante"] if l else ""
    if not p or p["statut"] != "lu" and (l or a["remplace_vinted_id"]):
        a = p = None        # fiche inconnue ou jamais lue : on en relit une, à part
    lien = connu if p else atelier.lien_propre((lien or connu).strip())
    if lien and not p and not (atelier.boutique(lien) and atelier.goods_id_de(lien)):
        raise ValueError("Colle le lien de l'article sur Shein ou Temu (il contient un numéro d'article).")
    gids = {g for g in (p["goods_id"] if p else "", atelier.goods_id_de(connu), atelier.goods_id_de(lien)) if g}
    # Variante et photos pas encore choisies : les nouvelles annonces attendront ce choix aussi
    a_choisir = not a or (not a["titre_base"] if a["remplace_vinted_id"] else a["statut"] == "variante")
    return {"annonce": a, "produit": p, "lien": lien, "variante": variante, "prix": prix or 0, "fixe": fixe, "a_choisir": a_choisir,
            "compte_id": compte, "skus": skus, "gids": gids}


def _deja(c: dict) -> dict:
    """{compte: raison} : comptes qui ont déjà cet article. Reconnu par son SKU ou son numéro Shein, jamais par son titre."""
    res = {}

    def pareil(sku, gid):
        return compta._sn(sku) in c["skus"] or gid in c["gids"]
    for x in db.q("SELECT a.compte_id, a.statut, p.id, p.lien, p.goods_id, p.sku FROM annonces a JOIN produits p ON p.id = a.produit_id "
                  "WHERE p.brouillon = 0 AND a.statut NOT IN ('annulee', 'bloquee')"):
        if pareil(atelier.sku_de(x), x["goods_id"] or atelier.goods_id_de(x["lien"])):
            etat = "en_ligne" if x["statut"] == "publiee" else "echec" if x["statut"] == "echec" else "en_cours"
            if res.get(x["compte_id"]) in (None, "echec"):
                res[x["compte_id"]] = etat
    for l in modifier.liste()["lignes"]:         # toutes les annonces des dressings, même faites sans Vinted Auto ou masquées
        if pareil(l["sku"] or "-", atelier.goods_id_de(l["lien"]) if l["lien"] else "-"):
            res[l["compte_id"]] = l["etat"]
    res.setdefault(c["compte_id"], "en_ligne")
    return res


def comptes(quoi: str, i: str) -> dict:
    """Ce que montre le panneau : comptes déjà pris (les autres sont proposés) et ce dont les nouvelles annonces repartent."""
    c = _cible(quoi, i)
    fiche = json.loads(c["produit"]["donnees"] or "{}") if c["produit"] else {}
    return {"deja": _deja(c), "prix": round(c["prix"], 2), "besoin_lien": not c["lien"], "a_choisir": c["a_choisir"],
            "variante": "" if c["a_choisir"] else c["variante"], "photos": [] if c["a_choisir"] else fiche.get("photos_choisies") or []}


def ajouter(quoi: str, i: str, choisis: list, lien: str = "") -> dict:
    if not choisis:
        raise ValueError("Coche au moins un compte.")
    with _verrou:                  # double clic : le 2e voit les annonces du 1er
        c = _cible(quoi, i, lien)
        if not c["lien"]:
            raise ValueError("Colle d'abord le lien Shein ou Temu de cet article.")
        deja = _deja(c)
        libres = [x for x in atelier.comptes_publiables(list(dict.fromkeys(choisis))) if x not in deja]
        if not libres:
            raise ValueError("Cet article est déjà sur ces comptes.")
        a, p, a_choisir = c["annonce"], c["produit"], c["a_choisir"]
        if p and not a["remplace_vinted_id"]:
            if db.q1("SELECT 1 FROM annonces WHERE produit_id = ? AND statut = 'generation'", (p["id"],)):
                raise ValueError("Le texte de cet article est en train d'être rédigé : réessaie dans une minute.")
            pid = p["id"]
        elif p:                    # modification : fiche à part, pour que la suite de la modification ne touche pas les autres comptes
            pid = ventes._copie_de_modification(p["id"])
            if a_choisir:
                db.maj("produits", pid, ajoute_par="ajout")
        else:
            now = time.time()
            pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, ajoute_par, pc, cree, maj) VALUES (?, ?, ?, 'lecture', 'ajout', ?, ?, ?)",
                        (c["lien"], atelier.goods_id_de(c["lien"]), c["variante"][:atelier.MAX_VARIANTE], db.pc_actuel(), now, now))
        r = ventes.annonces_en_plus(pid, libres, c["prix"] if c["fixe"] else 0, a_choisir)
    n = len(r["ids"])
    suite = {"lecture": "la fiche se lit, puis choisis la variante et les photos." if a_choisir else "la fiche se lit, puis le texte et les photos se font.",
             "variante": "choisis la variante et les photos.", "generation": "le texte et les photos se font, puis elles arrivent dans Vérification."}[r["statut"]]
    if r["statut"] == "generation" and not atelier.photos_auto_actives():
        suite = "le texte se fait, puis il faudra les photos."
    message = f"{n} annonce{'s' if n > 1 else ''} en préparation : {suite}"
    db.noter("ajout_comptes", f"{n} compte(s)", annonce_id=r["ids"][0], produit_id=pid)
    return {"ok": True, "annonce_id": r["ids"][0], "produit_id": pid, "nombre": n, "produits": r["produits"], "message": message}


def r_comptes(h, quoi, i):
    h.json(modifier._refus(comptes, quoi, i))


def r_ajouter(h, quoi, i):
    d = h.corps_json()
    ids = d.get("comptes")
    h.json(modifier._refus(ajouter, quoi, i, [str(x) for x in ids] if isinstance(ids, list) else [], str(d.get("lien") or "")))


ROUTES = [
    ("GET", r"/api/(annonces|en-ligne)/(\d+)/comptes", r_comptes, modifier.ADMIN),
    ("POST", r"/api/(annonces|en-ligne)/(\d+)/comptes", r_ajouter, modifier.ADMIN),
]
