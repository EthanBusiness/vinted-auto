"""Contrôle de conformité par l'IA, AVANT que l'annonce arrive chez l'employée (onglet « Vérification »).

Dès que les photos d'une annonce sont là, Claude compare l'annonce Vinted (photos créées + texte) avec la fiche Shein :
  - le produit : même forme, même couleur et même motif, mêmes détails, taille cohérente (mesures, corps, meubles) ;
  - la scène : photo réaliste dans le logement du compte, sans défaut visible (mains, visage, texte déformé, logo ajouté) ;
  - le texte : rien de faux ni d'inventé par rapport à la fiche (matière, mesures, taille, couleur, fonctions).

UN SEUL contrôle par série de photos, et rien n'est refait tout seul (décision d'Ethan : les photos coûtent cher).
L'annonce arrive chez l'employée avec l'avis de l'IA et le défaut trouvé ; c'est elle qui choisit « Refaire par l'IA »
(la correction proposée est ajoutée aux prompts), « Refaire moi-même », ou « Appliquer le texte corrigé ».
Coût : Claude Haiku, environ 0,001 € par annonce, compté dans le coût IA du jour.
Sans clé Claude, rien n'est contrôlé : l'annonce arrive directement chez l'employée.
"""
import json
import threading
import time

from . import atelier, config, db, ia
from .config import IMAGES

_verrou = threading.Lock()   # un contrôle à la fois (évite « trop de demandes » chez Claude)
EN_COURS = set()

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["photos_conformes", "texte_conforme", "probleme_photos", "probleme_texte", "avis",
                 "titre_corrige", "texte_corrige"],
    "properties": {
        "photos_conformes": {"type": "boolean"},
        "texte_conforme": {"type": "boolean"},
        "probleme_photos": {"type": "string"},
        "probleme_texte": {"type": "string"},
        "avis": {"type": "string"},
        "titre_corrige": {"type": "string"},
        "texte_corrige": {"type": "string"},
    },
}

CONSIGNE = """CONTROLE_ANNONCE. Tu contrôles une annonce Vinted AVANT sa publication, pour éviter toute erreur et tout litige.
L'article vendu est celui de la fiche boutique (Shein ou Temu) : ses photos sont jointes en premier (« Photo boutique »).
Les photos de l'annonce ont été créées par une IA à partir de ces photos (« Photo annonce »). Compare avec rigueur :

1. PRODUIT (photos) : sur les photos de l'annonce, est-ce EXACTEMENT le même article que sur la boutique ? Même forme,
   même couleur (même nuance), même motif, mêmes détails en même nombre (boutons, poches, niveaux, pièces, lanières…),
   rien d'ajouté ni de retiré. La TAILLE / ÉCHELLE est-elle réaliste par rapport au corps ou aux meubles autour, d'après
   les mesures données ? (ex. un sac de 20 cm ne doit pas paraître grand comme un cabas).
2. SCÈNE (photos) : photo réaliste, dans un intérieur crédible et cohérent ; aucun défaut visible (main ou doigts
   déformés, visage bizarre, objet fondu, texte déformé, logo ou filigrane ajouté) ; l'article est bien visible.
3. TEXTE : le titre et la description ne disent rien de faux ou d'inventé par rapport à la fiche boutique (matière,
   mesures, taille, couleur, fonctions, contenu du lot). Les tailles et mesures ajoutées par le logiciel font foi.

Règles de jugement : une petite différence de lumière ou d'angle n'est PAS un problème. Ne signale que ce qu'un acheteur
pourrait reprocher en recevant l'article. Dans le doute sur un vrai défaut, signale-le.

Réponds :
- photos_conformes / texte_conforme : true ou false ;
- probleme_photos : si les photos ne vont pas, la correction à demander au générateur d'images, en une phrase précise
  (ex. « le sac est 2 fois trop grand par rapport à la femme : il doit faire 20 cm de large ») ; sinon "" ;
- probleme_texte : ce qui est faux dans le texte, en une phrase ; sinon "" ;
- titre_corrige / texte_corrige : SEULEMENT si le texte n'est pas conforme : le « titre de base » et le « texte rédigé »
  ci-dessous, corrigés (même style, même longueur, mêmes hashtags, seule l'erreur est retirée ou corrigée) ; sinon "" ;
- avis : une ligne courte en français pour l'employée qui va vérifier (ex. « Tout est conforme. » ou « Attention : la
  couleur paraît un peu plus claire que sur la boutique. »)."""


def actif() -> bool:
    return atelier.verification_active() and bool(config.get("ANTHROPIC_API_KEY"))


def _type(o: bytes) -> str:
    return "image/png" if o[:4] == b"\x89PNG" else "image/webp" if o[8:12] == b"WEBP" else "image/jpeg"


def _texte_redige(corps: str) -> str:
    """Le texte rédigé par l'IA, sans la ligne de hashtags (qui reste à la fin)."""
    return "\n".join(l for l in (corps or "").splitlines()
                     if not (l.split() and all(m.startswith("#") for m in l.split()))).strip()


def programmer(annonce_id: int):
    """Annonce aux photos finies : contrôle en arrière-plan (noté dans la base : repris si le site redémarre)."""
    if annonce_id in EN_COURS:
        return
    EN_COURS.add(annonce_id)
    db.maj("annonces", annonce_id, controle_etat="attente")
    atelier.lancer(controler, annonce_id)


def reprendre() -> int:
    n = 0
    for a in db.q("SELECT id FROM annonces WHERE controle_etat IN ('attente', 'en_cours') "
                  "AND statut IN ('prete', 'echec')"):
        if actif():
            programmer(a["id"])
            n += 1
        else:
            db.maj("annonces", a["id"], controle_etat="")
    return n


def demander_a_claude(a: dict, p: dict) -> dict:
    import base64
    from . import paquet
    fiche = json.loads(p.get("donnees") or "{}")
    demande = atelier.demande_du_produit(p)
    contenu = []
    for i, u in enumerate(atelier.images_article(fiche, demande)[:3]):
        try:
            o = paquet._image_shein(u)
        except RuntimeError:
            continue
        contenu += [{"type": "text", "text": f"Photo boutique {i + 1} :"},
                    {"type": "image", "source": {"type": "base64", "media_type": _type(o), "data": base64.b64encode(o).decode()}}]
    if not contenu:
        raise RuntimeError("photos de la boutique illisibles")
    for i, nom in enumerate((a["photo_face"], a["photo_dos"])):
        o = (IMAGES / nom).read_bytes()
        contenu += [{"type": "text", "text": f"Photo annonce {i + 1} :"},
                    {"type": "image", "source": {"type": "base64", "media_type": _type(o), "data": base64.b64encode(o).decode()}}]
    v = atelier.variante_de(fiche, demande)
    infos = {
        "fiche_boutique": {
            "nom": fiche.get("titre"), "couleur": fiche.get("couleur"), "categorie": fiche.get("categorie"),
            "caracteristiques": (fiche.get("attributs") or [])[:30],
            "description": (fiche.get("description") or "")[:1500],
            "variante_vendue": (v or {}).get("nom") or "",
            "mesures_variante": atelier.mesures_variante(fiche, v) if v else "",
        },
        "annonce_vinted": {
            "titre_publie": a["titre"], "description_publiee": a["description"], "taille": a["taille"],
            "categorie_vinted": a["catalogue"], "titre_de_base": a["titre_base"], "texte_redige": _texte_redige(a["corps"]),
        },
    }
    contenu.append({"type": "text", "text": CONSIGNE + "\n\n" + json.dumps(infos, ensure_ascii=False)})
    texte, _ = ia._appel(f"contrôle de l'annonce {a['id']}", max_tokens=2500,
                         output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
                         messages=[{"role": "user", "content": contenu}])
    try:
        return json.loads(texte)
    except ValueError:
        raise ia.ErreurIA("Réponse illisible pour le contrôle de l'annonce.")


def corriger_texte(a: dict, titre_base: str, texte: str) -> bool:
    """Remplace le texte rédigé (et le titre de base) par la version corrigée, sans toucher à la taille, aux mesures
    ni aux hashtags ajoutés par le logiciel."""
    ancien = _texte_redige(a["corps"])
    champs = {}
    texte = (texte or "").strip()
    if texte and ancien and ancien in (a["description"] or "") and texte != ancien:
        champs.update(corps=a["corps"].replace(ancien, texte), description=a["description"].replace(ancien, texte)[:2000])
    titre_base = (titre_base or "").strip()[:90]
    if titre_base and a["titre_base"] and a["titre_base"] in (a["titre"] or "") and titre_base != a["titre_base"]:
        champs.update(titre_base=titre_base, titre=a["titre"].replace(a["titre_base"], titre_base)[:100])
    if champs:
        db.maj("annonces", a["id"], **champs)
    return bool(champs)


def controler(annonce_id: int):
    EN_COURS.add(annonce_id)
    try:
        with _verrou:
            a = db.q1("SELECT * FROM annonces WHERE id = ?", (annonce_id,))
            if not a or a["statut"] not in ("prete", "echec") or not (a["photo_face"] and a["photo_dos"]):
                if a:
                    db.maj("annonces", annonce_id, controle_etat="")
                return
            if not actif():
                db.maj("annonces", annonce_id, controle_etat="")
                return
            db.maj("annonces", annonce_id, controle_etat="en_cours")
            p = db.q1("SELECT * FROM produits WHERE id = ?", (a["produit_id"],)) or {}
            try:
                r = demander_a_claude(a, p)
            except (ia.ErreurIA, RuntimeError, OSError) as e:
                # Le contrôle n'a pas pu se faire : l'employée vérifie quand même, rien n'est bloqué
                db.maj("annonces", annonce_id, controle_etat="fait",
                       controle={"ok": None, "avis": f"Contrôle automatique impossible ({e}). Vérifie bien.", "quand": time.time()})
                return
            info = {"ok": bool(r["photos_conformes"] and r["texte_conforme"]), "avis": (r.get("avis") or "").strip()[:300],
                    "photos": (r.get("probleme_photos") or "").strip()[:400] if not r["photos_conformes"] else "",
                    "texte": (r.get("probleme_texte") or "").strip()[:400] if not r["texte_conforme"] else "",
                    "quand": time.time()}
            # Rien n'est refait ni changé tout seul (décision d'Ethan : coût) : l'employée choisit.
            # Le texte corrigé proposé par l'IA est gardé : elle peut l'appliquer d'un clic.
            if not r["texte_conforme"]:
                info["titre_propose"] = (r.get("titre_corrige") or "").strip()[:90]
                info["texte_propose"] = (r.get("texte_corrige") or "").strip()[:2000]
            db.maj("annonces", annonce_id, controle_etat="fait", controle=info)
            db.noter("controle_ok" if info["ok"] else "controle_alerte", info["avis"], annonce_id=annonce_id,
                     produit_id=a["produit_id"])
    except Exception as e:  # noqa : jamais bloquant
        atelier.log_erreur(f"contrôle de l'annonce {annonce_id}", e)
        db.maj("annonces", annonce_id, controle_etat="fait",
               controle={"ok": None, "avis": "Contrôle automatique impossible. Vérifie bien.", "quand": time.time()})
    finally:
        EN_COURS.discard(annonce_id)
