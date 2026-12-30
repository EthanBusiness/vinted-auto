"""Onglet « Articles », vue « Sur Vinted » : toutes les annonces des comptes actifs, et leur modification.

Scalency ne sait changer que le prix d'une annonce en ligne (PATCH /items). Changer ses photos, son titre ou sa description
= publier une nouvelle annonce corrigée sur le même compte, puis supprimer l'ancienne. Elle n'est supprimée qu'une fois la
nouvelle vraiment en ligne : si Vinted bloque la publication, l'ancienne reste. Rien ne part sans le clic d'Ethan.

Étapes (annonces.modif_etat) : preparation -> validee (clic « Remplacer ») -> suppression (nouvelle en ligne, suppression
de l'ancienne demandée) -> faite, ou gardee (ancienne laissée en place : vendue entre-temps, ou suppression sans effet).
"""
import json
import os
import threading
import time

from . import atelier, compta, config, db, panier, scalency

CLE = "sur_vinted"
FRAIS = 3600                 # la liste est relue toutes les heures
FRAIS_ANCIENNES = 24 * 3600  # les annonces remplacées (pour retrouver les SKU) : une fois par jour, c'est long
PAUSE = float(os.environ.get("VINTED_AUTO_PAUSE_LECTURE", "1.2"))      # Scalency : 60 lectures par minute pour tout le logiciel
PATIENCE = 24 * 3600
ETAT = {"en_cours": False, "progression": "", "erreur": "", "essai": 0.0}
_verrou = threading.Lock()
_verrou_cache = threading.RLock()
_verrou_fin = threading.Lock()


# ---------------------------------------------------------------- lecture des annonces dans Scalency

def _comptes() -> list:
    """Comptes utilisés en ce moment : jamais un compte banni, plus relié, ou dont l'agent est éteint."""
    return [c for c in db.q("SELECT * FROM comptes ORDER BY login") if not atelier.compte_mort(c) and c.get("statut") != "eteint"]


def _cache() -> dict:
    c = db.q1("SELECT valeur FROM cache WHERE cle = ?", (CLE,))
    return json.loads(c["valeur"]) if c else {}


def _lire(compte_id: str, statut: str) -> list:
    params, res = {"account_id": compte_id, "status": statut, "limit": 100}, []
    for _ in range(60):
        r = scalency.appel("GET", "/items", params=params)
        res += [x for x in r.get("data", []) if x.get("status") == statut and x.get("account_id", compte_id) == compte_id]
        time.sleep(PAUSE)
        if not r.get("has_more") or not r.get("next_cursor"):
            break
        params["cursor"] = r["next_cursor"]
    return res


def _ligne(x: dict) -> dict:
    return {"id": str(x.get("id") or ""), "titre": x.get("title") or "", "prix": float(x.get("price") or 0),
            "vues": x.get("views") or 0, "favoris": x.get("favourites") or 0,
            "publiee_le": time.time() - float(x["age_days"]) * 86400 if x.get("age_days") is not None else 0,
            "etat": "en_ligne" if x.get("status") == "active" else "masquee",
            "sku": x.get("sku") or "", "lien": x.get("supplier_link") or "",
            "photos": (x.get("photos") or [x.get("photo_url")])[:6] if x.get("photo_url") or x.get("photos") else []}


def _encore_la(x: dict) -> bool:
    """Une annonce « inactive » ni vendue ni remplacée est toujours dans le dressing : masquée (mode vacances, ou par Vinted)."""
    return x.get("status") in ("active", "inactive") and not x.get("sold") and not x.get("replaced_by")


def _remonter(lignes: list, anciennes: dict):
    """Une annonce republiée par Scalency change de numéro et perd souvent son SKU : on le reprend sur celles d'avant."""
    avant = {}
    for i, x in anciennes.items():
        avant.setdefault(x["par"], []).append(i)
    for l in lignes:
        l["avant"], a_voir = l.get("avant") or [], [l["id"]]
        while a_voir and len(l["avant"]) < 40:
            for i in avant.get(a_voir.pop(0), []):
                if i not in l["avant"] and i != l["id"]:
                    l["avant"].append(i)
                    a_voir.append(i)
        for i in l["avant"]:
            l["sku"] = l["sku"] or anciennes[i]["sku"]
            l["lien"] = l["lien"] or anciennes[i]["lien"]


def rafraichir(maxi: float = 0):
    """Relit les comptes dont la lecture a plus de `maxi` secondes. Un compte illisible garde sa dernière liste."""
    if not _verrou.acquire(blocking=False):
        return
    try:
        ETAT.update(en_cours=True, erreur="", essai=time.time())
        comptes = _comptes()
        remplacees = {}
        for n, c in enumerate(comptes, 1):          # d'abord les annonces, pour les montrer vite…
            if time.time() - (_cache().get(c["id"]) or {}).get("quand", 0) < maxi:
                continue
            ETAT["progression"] = f"{c['login']} ({n} sur {len(comptes)})"
            try:
                lus = _lire(c["id"], "active") + _lire(c["id"], "inactive")
            except scalency.ErreurScalency as e:
                ETAT["erreur"] = f"{c['login']} : {e}"
                continue
            remplacees[c["id"]] = [x for x in lus if x.get("replaced_by")]
            _enregistrer(c["id"], lignes=[_ligne(x) for x in lus if _encore_la(x)], quand=time.time())
        for c in comptes:                           # … puis celles d'avant, pour retrouver les SKU perdus
            if c["id"] not in remplacees or time.time() - _cache()[c["id"]].get("anciennes_le", 0) < FRAIS_ANCIENNES:
                continue
            ETAT["progression"] = f"SKU de {c['login']}"
            try:
                vues = remplacees[c["id"]] + [x for x in _lire(c["id"], "deleted") if x.get("replaced_by")]
            except scalency.ErreurScalency as e:
                ETAT["erreur"] = f"{c['login']} : {e}"
                continue
            _enregistrer(c["id"], anciennes_le=time.time(), anciennes={
                str(x["id"]): {"par": str(x["replaced_by"]), "sku": x.get("sku") or "", "lien": x.get("supplier_link") or ""} for x in vues})
    finally:
        ETAT.update(en_cours=False, progression="")
        _verrou.release()


def _enregistrer(compte_id: str, **champs):
    with _verrou_cache:
        tout = _cache()
        d = {"lignes": [], "anciennes": {}, "anciennes_le": 0, "quand": 0, **(tout.get(compte_id) or {}), **champs}
        _remonter(d["lignes"], d["anciennes"])
        tout[compte_id] = d
        db.cache_set(CLE, tout)


def lancer_rafraichir():
    if not ETAT["en_cours"]:
        atelier.lancer(rafraichir)


def _corriger_cache(compte_id: str, vinted_id: str, change=None):
    """Met la liste à jour sans relire Scalency : `change` modifie la ligne, ou renvoie None pour l'enlever."""
    with _verrou_cache:
        tout = _cache()
        lignes = (tout.get(compte_id) or {}).get("lignes") or []
        neuves = [change(l) if l["id"] == vinted_id and change else None if l["id"] == vinted_id else l for l in lignes]
        if compte_id in tout:
            tout[compte_id]["lignes"] = [l for l in neuves if l]
            db.cache_set(CLE, tout)


# ---------------------------------------------------------------- la liste montrée dans l'onglet

def _reconnaitre(lignes: list):
    """Complète chaque ligne avec la fiche Shein (lien, variante) et l'annonce de Vinted Auto qui lui correspondent."""
    catalogue, chez_temu = panier.Catalogue(compta.unites_achetees()), panier.Catalogue([], "temu")
    locales = {str(a["vinted_id"]): a for a in db.q("SELECT id, vinted_id, compte_id FROM annonces WHERE vinted_id != ''")}
    for l in lignes:
        locale = next((locales[i] for i in [l["id"]] + l["avant"] if i in locales and locales[i]["compte_id"] == l["compte_id"]), None)
        l["annonce_id"] = locale["id"] if locale else 0
        l["variante"] = ""
        for c in (catalogue, chez_temu):
            if locale and l["id"] not in c.par_vinted:
                c.par_vinted[l["id"]] = c.par_vinted[str(locale["vinted_id"])]
        ici = {"lien": l["lien"], "sku": l["sku"], "vinted_id": l["id"], "compte": l["compte"]}
        temu = atelier.boutique(l["lien"]) == "temu" or l["sku"].upper().startswith("TEMU-")
        art = {"gid": ""} if temu else catalogue.article(ici, {})
        if not art["gid"] and atelier.boutique(l["lien"]) != "shein" and not l["sku"].upper().startswith("SHEIN-"):
            art, temu = chez_temu.article(ici, {}), True
        l["variante"] = art.get("variante") or ""
        if art["gid"] and not l["lien"]:
            l["lien"] = atelier.lien_temu(art["gid"]) if temu else f"https://fr.shein.com/x-p-{art['gid']}.html"
        if locale and not l["sku"]:
            p = db.q1("SELECT p.* FROM produits p JOIN annonces a ON a.produit_id = p.id WHERE a.id = ?", (locale["id"],))
            l["sku"] = atelier.sku_de(p) if p else ""


def liste() -> dict:
    tout, lignes, quand = _cache(), [], []
    comptes = _comptes()
    for c in comptes:
        d = tout.get(c["id"])
        if not d:
            continue
        quand.append(d["quand"])
        lignes += [dict(l, compte_id=c["id"], compte=c["login"] or c["id"]) for l in d["lignes"]]
    _reconnaitre(lignes)
    modifs = {a["remplace_vinted_id"]: a for a in db.q(
        "SELECT id, statut, remplace_vinted_id, modif_etat FROM annonces WHERE remplace_vinted_id != ''")}
    for l in lignes:
        m = modifs.get(l["id"])
        l["modif"] = {"id": m["id"], "etat": m["modif_etat"], "statut": m["statut"]} if m else None
        l["photo"] = (l.pop("photos") or [""])[0]
        l["anciens_numeros"] = l.pop("avant")
    return {"lignes": lignes, "comptes": [{"id": c["id"], "login": c["login"], "lu": c["id"] in tout, "statut": c["statut"]} for c in comptes],
            "quand": min(quand) if quand else 0, "manquants": len(comptes) - len(quand), **ETAT}


def trouver(vinted_id: str) -> dict:
    """La ligne d'une annonce (même par un ancien numéro), relue dans Scalency si elle n'est pas dans la liste."""
    comptes = {c["id"]: c for c in _comptes()}
    for cid, d in _cache().items():
        for l in d["lignes"]:
            if cid in comptes and vinted_id in [l["id"]] + l["avant"]:
                l = dict(l, compte_id=cid, compte=comptes[cid]["login"])
                _reconnaitre([l])
                return l
    x = actuelle(vinted_id)
    c = comptes.get((x or {}).get("account_id"))
    if not x or x.get("status") == "deleted" and not x.get("sold"):
        l = copie(vinted_id)             # supprimée de Vinted, mais gardée dans « À vérifier » : on peut la refaire
        if l and l["compte_id"] in comptes:
            l = dict(l, etat="supprimee", compte=comptes[l["compte_id"]]["login"])
            _reconnaitre([l])
            return l
    if not x or not c or not _encore_la(x):
        raise ValueError("Cette annonce n'est plus sur Vinted, ou son compte n'est pas actif.")
    l = dict(_ligne(x), avant=[vinted_id] if vinted_id != str(x["id"]) else [], compte_id=c["id"], compte=c["login"])
    _reconnaitre([l])
    return l


def copie(vinted_id: str) -> dict:
    """La fiche gardée par averifier.sauvegarder, ou {}."""
    for r in db.q("SELECT copie FROM a_verifier WHERE vinted_id = ? AND copie != ''", (vinted_id,)):
        l = json.loads(r["copie"])
        if l["id"] == vinted_id:
            return l
    return {}


def actuelle(vinted_id: str):
    """L'annonce telle que Scalency la connaît, en suivant ses republications. None s'il ne la connaît plus."""
    for _ in range(20):
        try:
            x = scalency.annonce(vinted_id)
        except scalency.ErreurScalency as e:
            if e.http == 404:
                return None
            raise
        if not x.get("replaced_by"):
            return x
        vinted_id = str(x["replaced_by"])
    return x


# ---------------------------------------------------------------- préparer la modification

COPIES = ("titre", "description", "titre_base", "corps", "catalog_id", "catalogue", "taille", "size_id", "status_id", "color_ids",
          "material_ids", "package_size_id", "photo_face", "photo_dos", "photos_choix", "attributs", "taille_requise", "variation")


def preparer(vinted_id: str, lien: str = "") -> dict:
    """Ouvre (ou reprend) la modification d'une annonce -> {annonce_id, produits à lire} ou {besoin_lien}."""
    l = trouver(vinted_id)
    deja = db.q1("SELECT id, modif_etat FROM annonces WHERE remplace_vinted_id = ? ORDER BY id DESC", (l["id"],))
    if deja:
        return {"annonce_id": deja["id"], "produits": []}
    now = time.time()
    commun = {"remplace_vinted_id": l["id"], "modif_etat": "preparation", "modif_le": now, "prix": l["prix"], "prix_manuel": 1,
              "modif_ancienne": {k: l[k] for k in ("titre", "prix", "photos", "vues", "favoris", "sku", "etat")}}
    source = db.q1("SELECT * FROM annonces WHERE id = ?", (l["annonce_id"],)) if l["annonce_id"] else None
    p = db.q1("SELECT * FROM produits WHERE id = ?", (source["produit_id"],)) if source else None
    if p and not lien and p["statut"] == "lu" and source["titre_base"]:
        # Faite avec Vinted Auto : on repart de sa fiche, de son texte et de ses photos
        pid = db.ex("INSERT INTO produits(lien, goods_id, sku, statut, taille_demandee, donnees, analyse, type_produit, type_manuel, "
                    "prix_achat_manuel, ajoute_par, cree, maj) VALUES (?, ?, ?, 'lu', ?, ?, ?, ?, ?, ?, 'modification', ?, ?)",
                    (p["lien"], p["goods_id"], p["sku"], p["taille_demandee"], p["donnees"], p["analyse"], p["type_produit"],
                     p["type_manuel"], p["prix_achat_manuel"], now, now))
        photos = {k: source[k] if source[k] and (atelier.IMAGES / source[k]).is_file() else "" for k in ("photo_face", "photo_dos")}
        aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, ?, ?, ?, ?)",
                    (pid, l["compte_id"], "prete" if all(photos.values()) else "a_photographier", now, now))
        db.maj("annonces", aid, **{**{k: source[k] for k in COPIES}, **photos})
        db.maj("annonces", aid, **commun, remplace_annonce_id=source["id"])
        atelier.refaire_prompts(aid)
        return {"annonce_id": aid, "produits": []}
    lien = atelier.lien_propre((lien or l["lien"]).strip())
    if not lien:
        return {"besoin_lien": True, "ligne": l}
    if not atelier.boutique(lien) or not atelier.goods_id_de(lien):
        raise ValueError("Colle le lien de l'article sur Shein ou Temu (il contient un numéro d'article).")
    pid = db.ex("INSERT INTO produits(lien, goods_id, taille_demandee, statut, ajoute_par, pc, cree, maj) "
                "VALUES (?, ?, ?, 'lecture', 'modification', ?, ?, ?)",
                (lien, atelier.goods_id_de(lien), l["variante"][:atelier.MAX_VARIANTE], db.pc_actuel(), now, now))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, ?, 'lecture', ?, ?)",
                (pid, l["compte_id"], now, now))
    db.maj("annonces", aid, **commun, remplace_annonce_id=source["id"] if source else 0)
    return {"annonce_id": aid, "produits": [{"id": pid, "lien": lien}]}


def changer_prix(vinted_id: str, prix: float) -> str:
    """Le prix, lui, se change sur l'annonce en ligne : elle garde ses vues et ses favoris."""
    if not 1 <= prix <= 5000:
        raise ValueError("Le prix doit être entre 1 et 5000 €.")
    l = trouver(vinted_id)
    if l["etat"] == "supprimee":
        raise ValueError("Cette annonce n'est plus sur Vinted : change son prix dans « Modifier », il partira avec la nouvelle.")
    scalency.changer_prix(l["id"], prix, l["compte_id"])
    prix = round(prix, 2)
    _corriger_cache(l["compte_id"], l["id"], lambda x: dict(x, prix=prix))
    if l["annonce_id"]:
        db.maj("annonces", l["annonce_id"], prix=prix)
    db.ex("UPDATE annonces SET prix = ? WHERE remplace_vinted_id = ? AND modif_etat = 'preparation'", (prix, l["id"]))
    return f"Nouveau prix {prix:.2f} € envoyé à Vinted (sans republier) : Scalency le change dans quelques minutes.".replace(".", ",", 1)


# ---------------------------------------------------------------- remplacer sur Vinted

VENDUE = "L'ancienne annonce a été vendue entre-temps : rien n'a été publié ni supprimé."


def avant_envoi(a: dict) -> str:
    """Juste avant de publier la nouvelle : l'ancienne est relue. -> raison de ne pas publier, ou ''."""
    x = actuelle(a["remplace_vinted_id"])
    if x and x.get("sold"):
        return VENDUE
    if x and str(x["id"]) != a["remplace_vinted_id"]:        # republiée par Scalency pendant la préparation
        db.maj("annonces", a["id"], remplace_vinted_id=str(x["id"]))
        a["remplace_vinted_id"] = str(x["id"])
    return ""


def remplacer(annonce_id: int) -> str:
    """Le clic d'Ethan « Remplacer sur Vinted » : la nouvelle annonce part, l'ancienne sera supprimée ensuite."""
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not a["remplace_vinted_id"]:
        raise ValueError("Cette annonce n'est pas une modification.")
    if a["statut"] not in ("prete", "echec", "annulee"):
        raise ValueError("Il faut d'abord terminer la modification (variante, texte et photos).")
    pb = atelier.verifier(atelier.reparer_taille(a))
    if pb:
        raise ValueError("À compléter : " + ", ".join(pb))
    raison = avant_envoi(a)
    if raison:
        db.maj("annonces", annonce_id, modif_info=raison)
        raise ValueError(raison)
    db.maj("annonces", annonce_id, modif_etat="validee", modif_info="", modif_le=time.time())
    db.noter("modif_lancee", a["titre"], annonce_id=annonce_id, produit_id=a["produit_id"])
    atelier.lancer(atelier.publier_plusieurs, [annonce_id])
    return "La nouvelle annonce part à Scalency. L'ancienne sera supprimée seulement quand la nouvelle sera en ligne."


def finir():
    """Nouvelle annonce en ligne -> suppression de l'ancienne, puis contrôle qu'elle a bien disparu. Appelé à chaque suivi."""
    if not _verrou_fin.acquire(blocking=False):
        return
    try:
        for a in db.q("SELECT * FROM annonces WHERE statut = 'publiee' AND remplace_vinted_id != '' "
                      "AND modif_etat IN ('validee', 'suppression')"):
            try:
                _finir(a)
            except scalency.ErreurScalency as e:
                db.maj("annonces", a["id"], modif_info=f"Scalency n'a pas pu supprimer l'ancienne annonce ({e}). Nouvel essai automatique.")
    finally:
        _verrou_fin.release()


def _finir(a: dict):
    i, vieille, neuve = a["id"], a["remplace_vinted_id"], str(a["vinted_id"] or "")
    if a["modif_info"] and time.time() - a["maj"] < 600:
        return                       # déjà regardée il y a moins de 10 minutes
    if a["modif_etat"] == "suppression":
        x = actuelle(vieille)
        if not x or x.get("status") == "deleted":
            db.maj("annonces", i, modif_etat="faite", modif_info="L'ancienne annonce est supprimée de Vinted.")
        elif x.get("sold"):
            db.maj("annonces", i, modif_etat="gardee", modif_info="L'ancienne annonce a été vendue avant sa suppression.")
        elif time.time() - a["modif_le"] > PATIENCE:
            db.maj("annonces", i, modif_etat="gardee", modif_info="L'ancienne annonce est toujours sur Vinted après 24 heures : "
                   "supprime-la à la main pour ne pas laisser de doublon.")
        else:
            db.maj("annonces", i, modif_info="Suppression de l'ancienne annonce en cours chez Scalency.")
        return
    if not neuve or neuve == vieille:
        return                       # numéro de la nouvelle pas encore connu : on ne supprime jamais à l'aveugle
    try:
        n = scalency.annonce(neuve)
    except scalency.ErreurScalency as e:
        if e.http != 404:
            raise
        n = None
    if not n or n.get("status") == "deleted" and not n.get("replaced_by"):
        db.maj("annonces", i, modif_info="Nouvelle annonce publiée, pas encore vue par Scalency : l'ancienne attend.")
        return
    if n.get("status") == "inactive" and not n.get("sold") and not n.get("replaced_by"):
        # Mode vacances ou annonce cachée par Vinted : tant que la nouvelle n'est pas visible, l'ancienne reste
        db.maj("annonces", i, modif_info="Nouvelle annonce publiée mais masquée sur Vinted (mode vacances ?) : l'ancienne est gardée "
               "tant que la nouvelle n'est pas visible.")
        return
    x = actuelle(vieille)
    if x and str(x["id"]) == neuve:
        return
    if x and x.get("sold"):
        db.maj("annonces", i, modif_etat="gardee", modif_info="L'ancienne annonce a été vendue pendant le remplacement : elle est gardée.")
        return
    # Scalency laisse un moment « inactive » une annonce déjà supprimée : il répond alors « already_deleted »
    if x and x.get("status") != "deleted" and scalency.supprimer_item(str(x["id"])).get("status") != "already_deleted":
        db.noter("modif_faite", a["titre"], annonce_id=i, produit_id=a["produit_id"])
        db.maj("annonces", i, modif_etat="suppression", modif_le=time.time(), remplace_vinted_id=str(x["id"]),
               modif_info="Nouvelle annonce en ligne. Suppression de l'ancienne demandée à Scalency.")
    else:
        db.maj("annonces", i, modif_etat="faite", modif_info="Nouvelle annonce en ligne. L'ancienne n'était plus sur Vinted.")
    if a["remplace_annonce_id"]:
        db.ex("UPDATE annonces SET statut = 'annulee', job_statut = 'deleted', job_info = ?, maj = ? WHERE id = ? AND statut = 'publiee'",
              (f"Remplacée par l'annonce modifiée n°{i}.", time.time(), a["remplace_annonce_id"]))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],))
    _corriger_cache(a["compte_id"], vieille, lambda l: dict(
        l, id=neuve, titre=a["titre"], prix=a["prix"], vues=0, favoris=0, publiee_le=time.time(), sku=atelier.sku_de(p), lien=p["lien"],
        photos=(n.get("photos") or [n.get("photo_url")] if n.get("photo_url") or n.get("photos") else l["photos"]), avant=[vieille] + l["avant"]))


def deja_masquee(a: dict, sku: str, parties=()) -> str:
    """Le même article (SKU) dans une AUTRE annonce de ce compte, même masquée par le mode vacances. parties : numéros déjà supprimés."""
    for l in (_cache().get(a["compte_id"]) or {}).get("lignes") or []:
        if l["id"] not in parties and compta._sn(l["sku"]) == compta._sn(sku) and l["id"] != a["remplace_vinted_id"] and a["remplace_vinted_id"] not in l["avant"]:
            return f"une autre annonce de ce compte a le même SKU (« {l['titre'][:60]} »)"
    return ""


# ---------------------------------------------------------------- routes

def relire_si_vieux():
    tout = _cache()
    lus = [tout[c["id"]]["quand"] if c["id"] in tout else 0 for c in _comptes()]
    if time.time() - min(lus, default=0) > FRAIS and time.time() - ETAT["essai"] > 300:
        atelier.lancer(rafraichir, FRAIS)


def r_liste(h):
    if not config.get("SCALENCY_API_KEY"):
        return h.json({"sans_cle": True, "lignes": [], "comptes": []})
    relire_si_vieux()
    h.json(liste())


def r_actualiser(h):
    lancer_rafraichir()
    h.json({"ok": True})


def _refus(fn, *args):
    try:
        return fn(*args)
    except scalency.ErreurScalency as e:
        raise ValueError(f"Scalency a répondu : {e}")


def r_preparer(h, vid):
    h.json(_refus(preparer, vid, str(h.corps_json().get("lien") or "")))


def r_prix(h, vid):
    try:
        prix = float(str(h.corps_json().get("prix") or 0).replace(",", "."))
    except ValueError:
        raise ValueError("Prix invalide.")
    h.json({"ok": True, "message": _refus(changer_prix, vid, prix)})


def r_remplacer(h, id_):
    if not db.q1("SELECT id FROM annonces WHERE id = ?", (int(id_),)):
        raise ValueError("Annonce introuvable.")
    h.json({"ok": True, "message": _refus(remplacer, int(id_))})


ADMIN = ("admin", "equipe")
ROUTES = [
    ("GET", r"/api/en-ligne", r_liste, ADMIN),
    ("POST", r"/api/en-ligne/actualiser", r_actualiser, ADMIN),
    ("POST", r"/api/en-ligne/(\d+)/modifier", r_preparer, ADMIN),
    ("POST", r"/api/en-ligne/(\d+)/prix", r_prix, ADMIN),
    ("POST", r"/api/annonces/(\d+)/remplacer", r_remplacer, ADMIN),
]
