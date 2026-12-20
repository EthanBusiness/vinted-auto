"""Onglet « Ma journée » : la liste de tâches du jour de l'employée, et ce qu'elle a fait (vu par Ethan).

Ses 3 missions, dans l'ordre :
  1. Vérifier les annonces dont les photos sont faites : photos Shein et photos créées côte à côte.
     « C'est bon » -> l'annonce peut partir (elle part toute seule si la publication auto est activée) ;
     « Refaire les photos » -> nouvelles photos avec la correction demandée ; « Signaler » -> Ethan regarde.
     Tant que la vérification est active (Réglages), une annonce non vérifiée ne part pas sur Vinted.
  2. Remettre les best-sellers sur les comptes où ils ne sont pas encore (onglet Best-sellers).
  3. Sourcing : ajouter des articles, avec un objectif du jour.
"""
import json
import time

from . import atelier, config, db, ventes

# Fiche complète d'une annonce, telle que le site l'affiche : donnée par serveur.py au démarrage
# (serveur.py importe ce module ; l'inverse créerait une boucle d'imports).
json_annonce = None

EQUIPE = ("equipe", "employee")    # rôles de l'employée dans le journal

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


def debut_jour() -> float:
    return atelier._debut_jour(time.time())


def _sql_a_verifier():
    return ("FROM annonces WHERE statut IN ('prete', 'echec') AND photo_face != '' AND photo_dos != '' "
            "AND COALESCE(verif, '') = ''")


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
              "erreur", "attributs_libelles", "color_ids")
    r = {k: d.get(k) for k in garder}
    r["variante_auto"] = (p.get("variante_auto_faite") or "") if p else ""
    r["mesures"] = mesures
    r["photos_auto_en_cours"] = a["id"] in atelier.PHOTOS_EN_COURS
    return r


def remises(limite: int = 12) -> dict:
    """Best-sellers (30 derniers jours) qui ne sont pas encore sur tous les comptes."""
    if not config.get("SCALENCY_API_KEY"):
        return {"pret": False, "sans_cle": True, "lignes": []}
    res = ventes.classement(30)
    if not res.get("pret") or res.get("age", 0) > ventes.FRAICHEUR:
        ventes.lancer_rafraichir()
    if not res.get("pret"):
        return {"pret": False, "lignes": [], "en_cours": ventes.ETAT["en_cours"], "erreur": ventes.ETAT["erreur"]}
    lignes = [l for l in res["lignes"] if l["ventes"] >= 1 and l["libres"]]
    return {"pret": True, "total": len(lignes), "lignes": [
        {k: l[k] for k in ("cle", "titre", "photo", "ventes", "ca", "prix_moyen", "marge", "vendu_sur", "en_ligne_sur",
                           "en_cours_sur", "libres", "produit_id")} for l in lignes[:limite]]}


def fait_aujourdhui(debut: float, qui=EQUIPE) -> dict:
    """Ce que l'employée (ou toute l'équipe) a fait depuis minuit."""
    marques = ",".join("?" * len(qui))
    par_quoi = {r["quoi"]: r["n"] for r in db.q(
        f"SELECT quoi, COUNT(*) AS n FROM journal WHERE quand >= ? AND qui IN ({marques}) GROUP BY quoi", (debut, *qui))}
    ajoutes = db.q1(f"SELECT COUNT(*) AS n FROM produits WHERE cree >= ? AND brouillon = 0 AND ajoute_par IN ({marques})",
                    (debut, *qui))["n"]
    return {
        "verifiees": par_quoi.get("verif_ok", 0),
        "refaites": par_quoi.get("verif_photos", 0),
        "signalees": par_quoi.get("verif_signalee", 0),
        "remises": par_quoi.get("remise", 0),
        "ajoutes": ajoutes,
        "actions": sum(par_quoi.values()),
    }


def journal_employee(debut: float, limite: int = 60) -> list:
    lignes = db.q("SELECT j.*, a.titre, c.login FROM journal j LEFT JOIN annonces a ON a.id = j.annonce_id "
                  "LEFT JOIN comptes c ON c.id = a.compte_id "
                  f"WHERE j.quand >= ? AND j.qui IN ({','.join('?' * len(EQUIPE))}) ORDER BY j.quand DESC LIMIT ?",
                  (debut, *EQUIPE, limite))
    return [{"quand": l["quand"], "quoi": l["quoi"], "detail": l["detail"], "annonce_id": l["annonce_id"],
             "produit_id": l["produit_id"], "titre": l["titre"] or "", "compte": l["login"] or ""} for l in lignes]


def journee(role: str) -> dict:
    debut = debut_jour()
    actif = atelier.verification_active()
    a_verif = db.q("SELECT * " + _sql_a_verifier() + " ORDER BY id LIMIT 8") if actif else []
    signalees = db.q("SELECT * FROM annonces WHERE verif = 'signalee' AND statut IN ('prete', 'echec', 'a_photographier') "
                     "ORDER BY verif_le DESC LIMIT 30")
    en_cours = db.q1("SELECT COUNT(*) AS n FROM annonces WHERE statut = 'a_photographier'")["n"]
    try:
        objectif = max(0, int(float(db.reglage("objectif_sourcing") or 20)))
    except ValueError:
        objectif = 20
    r = {
        "role": role, "verification_active": actif,
        "a_verifier": [carte_verif(a) for a in a_verif], "nb_a_verifier": nb_a_verifier(),
        "photos_en_preparation": en_cours,
        "preparation": atelier.etat_preparation(),
        "signalees": [carte_verif(a) for a in signalees],
        "remises": remises(),
        "objectif_sourcing": objectif,
        "fait": fait_aujourdhui(debut),
        "raisons_photos": [x[:3] for x in RAISONS_PHOTOS], "raisons_signal": RAISONS_SIGNAL,
    }
    if role == "admin":
        r["journal"] = journal_employee(debut)
        r["fait_tous"] = fait_aujourdhui(debut, ("admin", "equipe", "employee"))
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
    if decision == "signaler":
        r = next((x for x in RAISONS_SIGNAL if x[0] == raison), None)
        texte = (r[1] if r else "") + (" : " + note if note else "")
        if not texte.strip():
            raise ValueError("Dis ce qui ne va pas.")
        db.maj("annonces", annonce_id, verif="signalee", verif_note=texte[:300], verif_le=time.time(), verif_par=qui)
        db.noter("verif_signalee", texte, annonce_id=annonce_id, produit_id=a["produit_id"])
        return "Signalée ✔ Ethan va regarder."
    raise ValueError("Décision inconnue.")


# ---------------------------------------------------------------- routes du site

def r_journee(h):
    h.json(journee(h.role()))


def r_decider(h, id_):
    d = h.corps_json()
    msg = decider(int(id_), str(d.get("decision") or ""), str(d.get("raison") or ""), str(d.get("note") or ""))
    h.json({"ok": True, "message": msg})


def r_objectif(h):
    d = h.corps_json()
    try:
        n = max(0, min(500, int(d.get("objectif"))))
    except (TypeError, ValueError):
        raise ValueError("Mets un nombre.")
    db.set_reglage("objectif_sourcing", str(n))
    h.json({"ok": True})


ROUTES = [
    ("GET", r"/api/journee", r_journee, ("admin", "equipe")),
    ("POST", r"/api/verif/(\d+)", r_decider, ("admin", "equipe")),
    ("POST", r"/api/journee/objectif", r_objectif, ("admin",)),
]
