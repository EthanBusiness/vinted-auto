"""Ménage des photos en ligne (Supabase) : le dossier « vinted-photos » ne doit pas grossir sans fin.

Une copie en ligne ne sert qu'à Scalency, qui en garde sa propre copie dès la mise en file (vérifié le 2026-12-23 dans
GET /api/listings/photo-variants : « originals » avec un object_id chez eux) : ses remises en ligne n'en dépendent plus.
Une fois l'annonce publiée, Vinted a aussi ses photos,
et l'original reste toujours dans les données du site (IMAGES) : si l'annonce doit repartir, il est renvoyé tout seul.
Rien n'est supprimé tant qu'Ethan n'a pas cliqué (bouton) ou coché le ménage automatique (Réglages)."""
import json
import re
import threading
import time
from datetime import datetime

from . import atelier, config, db, photos

GARDE = 3 * 86400          # on garde encore 3 jours après la publication (et tout fichier de moins de 3 jours)
# « face » / « dos » : noms d'avant la version à 3 photos
NOM = re.compile(r"^annonce(\d+)-(?:\d+|face|dos)-[0-9a-f]{12}\.\w+$")
_verrou = threading.Lock()


def _date(texte) -> float:
    try:
        return datetime.fromisoformat(str(texte).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _finies(avant: float) -> list:
    """Annonces en ligne sur Vinted (ou retirées de Vinted) depuis plus de 3 jours, dont l'original est bien sur le site."""
    lignes = db.q("SELECT id, photo_face, photo_dos, photos_en_ligne FROM annonces WHERE photos_en_ligne NOT IN ('', '[]') AND ("
                  "(statut = 'publiee' AND publiee_le > 0 AND publiee_le < ?) OR "
                  "(statut = 'annulee' AND job_statut = 'deleted' AND maj < ?))", (avant, avant))
    return [a for a in lignes if all(a[c] and (atelier.IMAGES / a[c]).is_file() for c in ("photo_face", "photo_dos"))]


def _noms(photos_en_ligne: str) -> set:
    return {u.rsplit("/", 1)[-1] for u in json.loads(photos_en_ligne or "[]")}


def _inutiles(fichiers: list, finies: list, avant: float) -> list:
    """Fichiers qu'aucune annonce n'utilise plus. Un fichier inconnu du site (autre nom, annonce d'une autre base) est gardé."""
    ids = {a["id"] for a in finies}
    utiles = set()
    for a in db.q("SELECT id, photos_en_ligne FROM annonces WHERE photos_en_ligne NOT IN ('', '[]')"):
        if a["id"] not in ids:
            utiles |= _noms(a["photos_en_ligne"])
    dernier = (db.q1("SELECT seq FROM sqlite_sequence WHERE name = 'annonces'") or {"seq": 0})["seq"]
    sortie = []
    for f in fichiers:
        m = NOM.match(f["nom"])
        if m and int(m.group(1)) <= dernier and f["nom"] not in utiles and 0 < _date(f["cree"]) < avant:
            sortie.append(f)
    return sortie


def etat() -> dict:
    """Place prise en ligne et place qui peut être libérée (ne supprime rien)."""
    avant = time.time() - GARDE
    fichiers = photos.lister()
    inutiles = _inutiles(fichiers, _finies(avant), avant)
    return {"fichiers": len(fichiers), "octets": sum(f["taille"] for f in fichiers),
            "inutiles": len(inutiles), "octets_inutiles": sum(f["taille"] for f in inutiles),
            "auto": db.reglage("menage_photos") == "1"}


def nettoyer() -> dict:
    """Supprime les copies en ligne qui ne servent plus -> {fichiers, octets} libérés."""
    with _verrou:
        avant = time.time() - GARDE
        fichiers = photos.lister()
        # D'abord les annonces oublient leurs liens, ensuite les fichiers partent : jamais de lien vers une photo supprimée.
        # Si la suppression échoue en route, les fichiers restants sont repris au prochain ménage.
        for a in _finies(avant):
            db.ex("UPDATE annonces SET photos_en_ligne = '[]' WHERE id = ? AND photos_en_ligne = ? AND statut IN ('publiee', 'annulee')",
                  (a["id"], a["photos_en_ligne"]))
        inutiles = _inutiles(fichiers, [], avant)
        photos.supprimer([f["nom"] for f in inutiles])
        db.set_reglage("menage_dernier", int(time.time()))
        return {"fichiers": len(inutiles), "octets": sum(f["taille"] for f in inutiles)}


def boucle(stop: threading.Event, intervalle=3600):
    """Ménage automatique une fois par jour, seulement si Ethan l'a activé."""
    while not stop.wait(intervalle):
        try:
            if db.reglage("menage_photos") == "1" and config.get("SUPABASE_KEY") \
                    and time.time() - float(db.reglage("menage_dernier") or 0) >= 86400:
                nettoyer()
        except Exception as e:  # noqa
            atelier.log_erreur("ménage des photos", e)
