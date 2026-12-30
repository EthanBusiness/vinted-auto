"""Onglet « Ma journée » : les objectifs du jour de l'employée, fixés par Ethan dans son onglet « Équipe ».

Ses missions, dans l'ordre :
  1. Trouver de nouveaux articles : tant par compte et par jour.
  2. Trouver des articles de la même catégorie que les best-sellers (pas le même article : Ethan se ferait concurrence) :
     tant par compte et par jour aussi. Un compte en chauffage reste limité par sa propre règle.
  3. Vérifier les annonces dont les photos sont faites : photos Shein et photos créées côte à côte.
     « C'est bon » -> l'annonce peut partir (elle part toute seule si la publication auto est activée) ;
     « Refaire les photos » -> nouvelles photos avec la correction demandée ; « Signaler » -> Ethan regarde.
     Tant que la vérification est active (Réglages), une annonce non vérifiée ne part pas sur Vinted.
Plus une note et une tâche spéciale, si Ethan en écrit une.
"""
import json
import math
import threading
import time

from . import atelier, chauffage, choix, db, ventes

# Fiche complète d'une annonce, telle que le site l'affiche : donnée par serveur.py au démarrage
# (serveur.py importe ce module ; l'inverse créerait une boucle d'imports).
json_annonce = None

EQUIPE = ("equipe", "employee")    # rôles de l'employée dans le journal
TOUS = ("admin",) + EQUIPE

# Raisons proposées quand les photos sont à refaire : [code, libellé FR, libellé EN, consigne ajoutée aux prompts]
RAISONS_PHOTOS = [
    ["taille", "Article trop grand ou trop petit (échelle)", "Item too big or too small (scale)",
     "la taille de l'article n'est pas réaliste. Respecte l'échelle réelle de l'article d'après ses mesures et les photos "
     "du site (par rapport au corps ou aux objets autour)."],
    ["different", "Ce n'est pas le même article", "Not the same item",
     "l'article ne ressemble pas assez à celui du site. Reproduis-le à l'identique : forme, détails, nombre d'éléments."],
    ["couleur", "Couleur ou motif différent", "Different colour or pattern",
     "la couleur ou le motif ne correspond pas au site. Reprends exactement la même nuance et le même motif."],
    ["defaut", "Photo ratée (mains, visage, déformation…)", "Bad photo (hands, face, distortion…)",
     "la photo avait un défaut visible (mains, visage, objet déformé ou flou). Fais une photo nette et naturelle, sans "
     "défaut."],
    ["texte", "Texte, logo ou élément en trop sur la photo", "Extra text, logo or element on the photo",
     "un texte, un logo ou un élément qui n'existe pas sur l'article était ajouté. N'ajoute rien qui n'est pas sur le "
     "site."],
    ["cadrage", "Article mal cadré ou caché", "Item badly framed or hidden",
     "l'article était mal cadré ou en partie caché. Montre-le en entier, bien visible."],
]
RAISONS_SIGNAL = [
    ["texte_faux", "Le titre ou la description dit quelque chose de faux", "The title or description says something wrong"],
    ["taille_fausse", "Taille ou mesures fausses", "Wrong size or measurements"],
    ["prix", "Prix bizarre", "Odd price"],
    ["categorie", "Mauvaise catégorie", "Wrong category"],
    ["autre", "Autre", "Other"],
]

PRETES = ("prete", "echec")
_verrou_fin = threading.Lock()


def debut_jour() -> float:
    return atelier._debut_jour(time.time())


def _sql_a_verifier():
    return ("FROM annonces WHERE statut IN ('prete', 'echec') AND photo_face != '' AND photo_dos != '' "
            "AND COALESCE(verif, '') = '' AND remplace_vinted_id = ''")


def nb_a_verifier() -> int:
    if not atelier.verification_active():
        return 0
    return db.q1("SELECT COUNT(*) AS n " + _sql_a_verifier())["n"]


def carte_verif(a: dict) -> dict:
    """Tout ce qu'il faut pour comparer : photos du site, photos créées, et ce qui sera écrit sur Vinted."""
    d = json_annonce(a, detail=True)
    p = db.q1("SELECT donnees, taille_demandee, variante_auto_faite FROM produits WHERE id = ?", (a["produit_id"],)) or {}
    fiche = json.loads(p.get("donnees") or "{}")
    v = atelier.variante_de(fiche, atelier.demande_du_produit(p)) if p else None
    mesures = atelier.mesures_variante(fiche, v) if v else ""
    garder = ("id", "produit_id", "statut", "titre", "description", "prix", "taille", "compte", "type", "photo_face",
              "photo_zoom", "photo_dos", "images_article", "lien", "catalogue", "prix_achat", "variante", "verif", "verif_note",
              "erreur", "attributs_libelles", "color_ids", "catalog_id", "taille_requise")
    r = {k: d.get(k) for k in garder}
    r["variante_auto"] = (p.get("variante_auto_faite") or "") if p else ""
    r["mesures"] = mesures
    r.update(choix.pour_verification(fiche, r["images_article"] or []))
    # Pour changer la taille d'un clic : les tailles de la fiche, et celles qui sont aussi la variante achetée
    r["tailles"] = [t["taille"] for t in fiche.get("tailles") or [] if t.get("taille")]
    noms_variantes = {x.get("nom") for x in fiche.get("variantes") or []}
    r["tailles_variantes"] = [t for t in r["tailles"] if t in noms_variantes]
    r["photos_auto_en_cours"] = a["id"] in atelier.PHOTOS_EN_COURS
    # Pour l'onglet « Vérification » : les photos dans l'ordre de Vinted, les fonds du compte, et la fiche boutique
    faites, gardees = atelier.photos_faites(a), atelier.choix_photos(a)
    r["photos"] = [{"cle": k, "fichier": faites[k]} for k in gardees]
    r["photos_retirees"] = [{"cle": k, "fichier": n} for k, n in faites.items() if k not in gardees]
    r["fonds"] = fonds_du_compte(a)
    r["photos_main"] = bool(a.get("photos_main"))
    from .vinted import COULEURS
    noms = {v: k for k, v in COULEURS.items()}
    r["couleurs"] = [str(noms.get(c, c)) for c in json.loads(a.get("color_ids") or "[]")]
    r["shein"] = {"titre": fiche.get("titre") or "", "couleur": fiche.get("couleur") or "",
                  "description": (fiche.get("description") or "")[:2500],
                  "attributs": (fiche.get("attributs") or [])[:30], "prix": fiche.get("prix_texte") or ""}
    return r


FONDS = [  # (colonne de l'image, libellé FR, libellé EN, type d'annonce qui l'utilise)
    ("scene_fichier", "Logement avec la mannequin (vêtements)", "Home with the model (clothing)", "vetement"),
    ("objet_fichier", "Décor des objets", "Items setting", "objet"),
    ("bijou_fichier", "Mannequin des bijoux", "Jewellery model", "bijou"),
]


def fonds_du_compte(a: dict) -> list:
    """Les fonds choisis pour le compte de l'annonce (pour voir si les photos ont bien été prises dedans).
    Celui qui sert à ce type d'annonce est marqué « utilise » et affiché en premier. Un compte sans fond : liste vide."""
    c = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],)) or {}
    p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],)) or {}
    typ = atelier.type_du_produit(p) if p else "vetement"
    res = [{"fichier": c.get(col), "fr": fr, "en": en, "utilise": t == typ}
           for col, fr, en, t in FONDS if c.get(col)]
    return sorted(res, key=lambda f: not f["utilise"])


def fait_aujourdhui(debut: float, qui=EQUIPE) -> dict:
    """Ce que l'employée (ou toute l'équipe) a fait depuis minuit."""
    marques = ",".join("?" * len(qui))
    par_quoi = {r["quoi"]: r["n"] for r in db.q(
        f"SELECT quoi, COUNT(*) AS n FROM journal WHERE quand >= ? AND qui IN ({marques}) GROUP BY quoi", (debut, *qui))}
    comptes = objectifs_comptes(debut)
    # Une annonce compte une fois, même si elle revient avec de nouvelles photos
    controles = db.q1("SELECT COUNT(DISTINCT annonce_id) AS n FROM journal WHERE quand >= ? AND quoi IN "
                      f"('verif_ok', 'verif_photos', 'verif_signalee', 'verif_main') AND qui IN ({marques})", (debut, *qui))["n"]
    return {
        "verifiees": par_quoi.get("verif_ok", 0),
        "refaites": par_quoi.get("verif_photos", 0),
        "signalees": par_quoi.get("verif_signalee", 0),
        "a_la_main": par_quoi.get("verif_main", 0),
        # Ce qui dépasse sur un compte ne compense pas ce qui manque sur un autre
        "nouveaux": sum(min(c["fait_nouveaux"], c["nouveaux"]) for c in comptes),
        "proches": sum(min(c["fait_proches"], c["proches"]) for c in comptes),
        "controles": controles,
        "actions": sum(par_quoi.values()),
    }


def _nombre(cle: str, defaut: int) -> int:
    try:
        return max(0, int(float(db.reglage(cle))))
    except ValueError:
        return defaut


def par_defaut(nb_comptes: int) -> int:
    """Annonces par jour d'un compte dont Ethan n'a pas encore fixé les objectifs."""
    if db.reglage("objectif_par_compte"):
        return _nombre("objectif_par_compte", 0)
    # Les anciens objectifs (des totaux) répartis sur les comptes
    return math.ceil((_nombre("objectif_sourcing", 20) + _nombre("objectif_niche", 5)) / nb_comptes) if nb_comptes else 0


def voulu(c: dict, defaut: int) -> tuple:
    """(nouveaux articles, articles proches des best-sellers) voulus par jour sur ce compte.
    Tant qu'Ethan n'a rien fixé : un compte neuf (en chauffage) reçoit des articles proches, les autres des nouveaux."""
    if c["objectif_nouveaux"] is not None and c["objectif_proches"] is not None:
        return c["objectif_nouveaux"], c["objectif_proches"]
    return (0, min(defaut, chauffage.par_jour(c))) if chauffage.actif(c) else (defaut, 0)


def objectifs_comptes(debut: float) -> list:
    """Pour chaque compte qui peut publier : ce qu'Ethan veut (voulu_*), l'objectif du jour et ce qui est déjà ajouté, par
    l'employée ou par Ethan (l'objectif est celui du compte).
    Compte en chauffage : jamais plus que ce qu'il a le droit de publier par jour (le surplus ne ferait qu'attendre),
    en gardant d'abord les articles proches des best-sellers."""
    comptes = [c for c in db.q("SELECT * FROM comptes ORDER BY login") if atelier.compte_publiable(c)]
    defaut = par_defaut(len(comptes))
    faits = {r["compte_id"]: r for r in db.q(
        "SELECT a.compte_id, SUM(p.niche_de = '') AS nouveaux, SUM(p.niche_de != '') AS proches FROM annonces a "
        "JOIN produits p ON p.id = a.produit_id WHERE a.cree >= ? AND p.cree >= ? AND p.brouillon = 0 "
        f"AND p.ajoute_par IN ({','.join('?' * len(TOUS))}) GROUP BY a.compte_id", (debut, debut, *TOUS))}
    res = []
    for c in comptes:
        maxi = chauffage.par_jour(c) if chauffage.actif(c) else None
        v_nouveaux, v_proches = voulu(c, defaut)
        proches = v_proches if maxi is None else min(v_proches, maxi)
        nouveaux = v_nouveaux if maxi is None else min(v_nouveaux, maxi - proches)
        f = faits.get(c["id"]) or {}
        res.append({"id": c["id"], "login": c["login"], "max": maxi, "voulu_nouveaux": v_nouveaux, "voulu_proches": v_proches,
                    "nouveaux": nouveaux, "proches": proches,
                    "fait_nouveaux": f.get("nouveaux") or 0, "fait_proches": f.get("proches") or 0})
    return res


def besoins(proche: bool) -> dict:
    """{compte: 0 = il lui manque ce genre d'article aujourd'hui, 1 = son objectif est rempli, 2 = Ethan n'en veut pas dessus}."""
    genre = "proches" if proche else "nouveaux"
    return {c["id"]: 2 if not c[genre] else 0 if c["fait_" + genre] < c[genre] else 1 for c in objectifs_comptes(debut_jour())}


def objectifs() -> dict:
    """Ce qu'Ethan a fixé. Une tâche spéciale cochée hier ou avant est terminée : elle n'est plus montrée."""
    comptes = objectifs_comptes(debut_jour())
    nouveaux, proches = sum(c["nouveaux"] for c in comptes), sum(c["proches"] for c in comptes)
    tache, faite = db.reglage("tache_speciale"), float(db.reglage("tache_faite_le") or 0)
    if faite and faite < debut_jour():
        tache, faite = "", 0
    return {"comptes": comptes, "nouveaux": nouveaux, "proches": proches, "verif": _nombre("objectif_verif", nouveaux + proches),
            "verif_auto": not db.reglage("objectif_verif"), "note": db.reglage("note_employee"),
            "tache": tache, "tache_faite_le": faite}


def journal_employee(debut: float, limite: int = 60) -> list:
    lignes = db.q("SELECT j.*, a.titre, c.login FROM journal j LEFT JOIN annonces a ON a.id = j.annonce_id "
                  "LEFT JOIN comptes c ON c.id = a.compte_id "
                  f"WHERE j.quand >= ? AND j.qui IN ({','.join('?' * len(EQUIPE))}) ORDER BY j.quand DESC LIMIT ?",
                  (debut, *EQUIPE, limite))
    return [{"quand": l["quand"], "quoi": l["quoi"], "detail": l["detail"], "annonce_id": l["annonce_id"],
             "produit_id": l["produit_id"], "titre": l["titre"] or "", "compte": l["login"] or ""} for l in lignes]


def terminee(obj: dict, fait: dict) -> bool:
    """La journée est finie quand chaque objectif fixé est rempli (un objectif à 0 ne compte pas)."""
    a_faire = [(obj["nouveaux"], fait["nouveaux"]), (obj["proches"], fait["proches"])]
    if atelier.verification_active():
        a_faire.append((obj["verif"], fait["controles"]))
    if obj["tache"]:
        a_faire.append((1, 1 if obj["tache_faite_le"] else 0))
    a_faire = [(but, n) for but, n in a_faire if but]
    return bool(a_faire) and all(n >= but for but, n in a_faire)


def verifier_fin_de_journee(role: str):
    """Après chaque action de l'employée : la première fois que tout est rempli, on le note dans le journal."""
    if not terminee(objectifs(), fait_aujourdhui(debut_jour())):
        return
    with _verrou_fin:
        if not db.q1("SELECT 1 FROM journal WHERE quoi = 'journee_finie' AND quand >= ?", (debut_jour(),)):
            db.noter("journee_finie", qui=(role, 0))


def mots_non_lus() -> list:
    return db.q("SELECT jour, texte, quand FROM mots WHERE vu = 0 ORDER BY jour DESC")


def journee(role: str) -> dict:
    debut = debut_jour()
    signalees = db.q("SELECT * FROM annonces WHERE verif = 'signalee' AND statut IN ('prete', 'echec', 'a_photographier') "
                     "ORDER BY verif_le DESC LIMIT 30")
    r = {
        "role": role, "verification_active": atelier.verification_active(), "nb_a_verifier": nb_a_verifier(),
        "photos_en_preparation": db.q1("SELECT COUNT(*) AS n FROM annonces WHERE statut = 'a_photographier'")["n"],
        "nb_signalees": len(signalees), "objectifs": objectifs(), "fait": fait_aujourdhui(debut),
    }
    r["terminee"] = terminee(r["objectifs"], r["fait"])
    if role == "admin":
        r.update(mots=mots_non_lus(), signalees=[carte_verif(a) for a in signalees], journal=journal_employee(debut),
                 raisons_photos=[x[:3] for x in RAISONS_PHOTOS], raisons_signal=RAISONS_SIGNAL)
    else:
        mot = db.q1("SELECT texte FROM mots WHERE jour = ?", (time.strftime("%Y-%m-%d"),))
        r.update(mot=mot["texte"] if mot else "", preparation=atelier.etat_preparation(), niches=ventes.idees_niche(debut))
    return r


def decider(annonce_id: int, decision: str, raison: str = "", note: str = "") -> str:
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
    if not a:
        raise ValueError("Annonce introuvable.")
    if a["statut"] in ("envoi", "en_file", "publiee"):
        raise ValueError("Cette annonce est déjà partie sur Vinted.")
    note = (note or "").strip()[:300]
    qui = db.qui_actuel()[0]
    if decision == "ok":
        if not (a["photo_face"] and a["photo_dos"]):
            raise ValueError("Les photos ne sont pas encore faites.")
        champs = {"verif": "ok", "verif_note": "", "verif_le": time.time(), "verif_par": qui, "consigne_photos": ""}
        if a["erreur"] == atelier.ATTENTE_VERIF:
            champs["erreur"] = ""
        if a["statut"] == "echec" and a["erreur"] == atelier.ATTENTE_VERIF:
            champs["statut"] = "prete"
        db.maj("annonces", annonce_id, **champs)
        db.noter("verif_ok", "", annonce_id=annonce_id, produit_id=a["produit_id"])
        if db.reglage("publier_auto") == "1":
            atelier.lancer(atelier.publier_plusieurs, [annonce_id], False)
            c = db.q1("SELECT * FROM comptes WHERE id = ?", (a["compte_id"],))
            if chauffage.actif(c):
                return f"Validée ✔ Compte en chauffage : elle partira à son tour ({chauffage.par_jour(c)} par jour)."
            return "Validée ✔ Elle part sur Vinted."
        return "Validée ✔ Elle est prête à publier."
    if decision == "photos":
        r = next((x for x in RAISONS_PHOTOS if x[0] == raison), None)
        if not r and not note:
            raise ValueError("Dis ce qui ne va pas sur la photo.")
        consigne = ((r[3] if r else "") + (" Précision : " + note if note else "")).strip()
        atelier.refaire_photos(annonce_id)
        db.maj("annonces", annonce_id, consigne_photos=consigne[:600], verif_note=(r[1] if r else "") + (f" ({note})" if note else ""),
               verif_le=time.time(), verif_par=qui, erreur="")
        db.noter("verif_photos", r[1] if r else note, annonce_id=annonce_id, produit_id=a["produit_id"])
        if atelier.photos_auto_actives():
            atelier.ESSAIS_PHOTOS.pop(annonce_id, None)
            atelier.programmer_photos(annonce_id)
            return "Nouvelles photos en cours, avec ta correction. L'annonce reviendra ici pour être vérifiée."
        return "Photos à refaire : l'annonce est retournée dans « Photos »."
    if decision == "moi":
        # « Refaire moi-même » : l'employée fait les photos dans Gemini ou ChatGPT avec les prompts et les images donnés,
        # puis les dépose ; l'annonce repasse par le contrôle IA (sans être refaite toute seule) puis par la vérification.
        r = next((x for x in RAISONS_PHOTOS if x[0] == raison), None)
        atelier.refaire_photos(annonce_id)
        atelier.ESSAIS_PHOTOS.pop(annonce_id, None)
        db.maj("annonces", annonce_id, photos_main=1, photos_attente=0, verif_le=time.time(), verif_par=qui, erreur="",
               verif_note="Refaite à la main" + (f" : {r[1]}" if r else "") + (f" ({note})" if note else ""),
               consigne_photos=((r[3] if r else "") + (" Précision : " + note if note else "")).strip()[:600])
        db.noter("verif_main", (r[1] if r else "") + (f" ({note})" if note else ""), annonce_id=annonce_id, produit_id=a["produit_id"])
        return "À toi : fais les photos avec les prompts et les images ci-dessous, puis dépose-les."
    if decision == "signaler":
        r = next((x for x in RAISONS_SIGNAL if x[0] == raison), None)
        texte = (r[1] if r else "") + (" : " + note if note else "")
        if not texte.strip():
            raise ValueError("Dis ce qui ne va pas.")
        if a["statut"] == "programmee":      # signalée pendant l'attente (chauffage) : elle ne doit pas partir
            db.maj("annonces", annonce_id, statut="prete", programmee_le=0)
        db.maj("annonces", annonce_id, verif="signalee", verif_note=texte[:300], verif_le=time.time(), verif_par=qui)
        db.noter("verif_signalee", texte, annonce_id=annonce_id, produit_id=a["produit_id"])
        return "Signalée ✔ Ethan va regarder."
    raise ValueError("Décision inconnue.")


# ---------------------------------------------------------------- routes du site

def file_verification() -> dict:
    """Les annonces à vérifier, les plus anciennes d'abord (l'onglet les affiche une par une)."""
    actif = atelier.verification_active()
    ids = [x["id"] for x in db.q("SELECT id " + _sql_a_verifier() + " ORDER BY maj, id LIMIT 300")] if actif else []
    a_la_main = db.q("SELECT id, titre FROM annonces WHERE photos_main = 1 AND statut = 'a_photographier' "
                     "AND (photo_face = '' OR photo_dos = '') ORDER BY maj DESC LIMIT 20")
    return {"verification_active": actif, "ids": ids, "total": len(ids),
            "photos_en_preparation": db.q1("SELECT COUNT(*) AS n FROM annonces WHERE statut = 'a_photographier'")["n"],
            "a_la_main": a_la_main, "fait": fait_aujourdhui(debut_jour(), (db.qui_actuel()[0],)),
            "raisons_photos": [x[:3] for x in RAISONS_PHOTOS], "raisons_signal": RAISONS_SIGNAL}


def r_verification(h):
    h.json(file_verification())


def r_verification_carte(h, id_):
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (int(id_),))
    if not a:
        raise ValueError("Annonce introuvable.")
    h.json(carte_verif(a))


def r_journee(h):
    h.json(journee(h.role()))


def r_decider(h, id_):
    d = h.corps_json()
    msg = decider(int(id_), str(d.get("decision") or ""), str(d.get("raison") or ""), str(d.get("note") or ""))
    h.json({"ok": True, "message": msg})


def r_choix_photos(h, id_):
    atelier.garder_photos(int(id_), h.corps_json().get("ordre"))
    r_verification_carte(h, id_)


def r_objectifs(h):
    """Ethan fixe les objectifs, la note et la tâche spéciale (l'employée ne peut que les lire)."""
    def nombre(brut) -> int:
        try:
            return max(0, min(500, int(str(brut).strip() or 0)))
        except ValueError:
            raise ValueError("Mets un nombre d'annonces.")

    d = h.corps_json()
    actuels = {c["id"]: c for c in objectifs_comptes(debut_jour())}
    par_compte = []
    for c in d.get("comptes") or []:
        a, n, p = actuels.get(str(c.get("id"))), nombre(c.get("nouveaux")), nombre(c.get("proches"))
        # Un compte qu'Ethan n'a pas touché garde sa valeur par défaut (elle change toute seule à la fin du chauffage)
        if a and (n, p) != (a["voulu_nouveaux"], a["voulu_proches"]):
            par_compte.append((n, p, a["id"]))
    verif = str(d.get("verif") if d.get("verif") is not None else "").strip()
    valeurs = {"objectif_verif": str(nombre(verif)) if verif else ""}       # vide = le total à ajouter
    valeurs["note_employee"] = str(d.get("note") or "").strip()[:2000]
    tache = str(d.get("tache") or "").strip()[:500]
    if tache != objectifs()["tache"]:
        valeurs.update(tache_speciale=tache, tache_faite_le="0")     # nouvelle tâche : à refaire
    for cle, v in valeurs.items():
        db.set_reglage(cle, v)
    for ligne in par_compte:
        db.ex("UPDATE comptes SET objectif_nouveaux = ?, objectif_proches = ? WHERE id = ?", ligne)
    h.json({"ok": True, "objectifs": objectifs()})


def r_tache(h):
    """L'employée coche (ou décoche) la tâche spéciale. texte = celle qu'elle a sous les yeux."""
    d, tache = h.corps_json(), objectifs()["tache"]
    if not tache or str(d.get("texte") or "") != tache:
        raise ValueError("Ethan vient de changer cette tâche : relis-la.")
    faite = bool(d.get("faite"))
    db.set_reglage("tache_faite_le", str(time.time()) if faite else "0")
    if faite:
        db.noter("tache_faite", tache)
    h.json({"ok": True})


def r_mot(h):
    """Le mot de l'employée pour Ethan. Un par jour : elle peut le corriger, il redevient alors « non lu »."""
    texte, jour = str(h.corps_json().get("texte") or "").strip()[:2000], time.strftime("%Y-%m-%d")
    if texte:
        db.ex("INSERT INTO mots(jour, texte, quand) VALUES (?, ?, ?) ON CONFLICT(jour) DO UPDATE SET texte = excluded.texte, "
              "quand = excluded.quand, vu = 0", (jour, texte, time.time()))
    else:
        db.ex("DELETE FROM mots WHERE jour = ?", (jour,))
    h.json({"ok": True})


def r_mots(h):
    h.json({"mots": mots_non_lus()})


def r_mot_vu(h):
    """quand = la version qu'Ethan a lue : si elle l'a corrigée entre-temps, le mot reste affiché."""
    d = h.corps_json()
    db.ex("UPDATE mots SET vu = 1 WHERE jour = ? AND quand = ?", (str(d.get("jour") or ""), float(d.get("quand") or 0)))
    h.json({"ok": True})


def r_niches(h):
    h.json(ventes.idees_niche(debut_jour(), 50))


ROUTES = [
    ("GET", r"/api/journee", r_journee, ("admin", "equipe")),
    ("GET", r"/api/verification", r_verification, ("admin", "equipe")),
    ("GET", r"/api/verification/(\d+)", r_verification_carte, ("admin", "equipe")),
    ("POST", r"/api/verif/(\d+)", r_decider, ("admin", "equipe")),
    ("POST", r"/api/verif/(\d+)/photos", r_choix_photos, ("admin", "equipe")),
    ("POST", r"/api/journee/objectifs", r_objectifs, ("admin",)),
    ("POST", r"/api/journee/tache", r_tache, ("admin", "equipe")),
    ("POST", r"/api/journee/mot", r_mot, ("equipe",)),
    ("GET", r"/api/journee/mots", r_mots, ("admin",)),
    ("POST", r"/api/journee/mot-vu", r_mot_vu, ("admin",)),
    ("GET", r"/api/niches", r_niches, ("admin", "equipe")),
]
