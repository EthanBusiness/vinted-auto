"""Ce que l'agent a le droit de faire. Ces règles sont dans le code : Claude ne peut pas les contourner.

- interdit  : payer, acheter, toucher à un mot de passe, créer un compte. Jamais, même si Ethan le demande.
- confirmer : tout ce qui change quelque chose sur Vinted (publier, envoyer, supprimer…). Ethan clique « Oui » d'abord.
- libre     : naviguer, ouvrir un menu, chercher, remplir un champ avant l'envoi.
En lecture seule, tout ce qui n'est pas clairement de la lecture est refusé.
"""
import re
import unicodedata
from urllib.parse import urlparse

LIBRE, CONFIRMER, INTERDIT = "libre", "confirmer", "interdit"


def simple(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower().replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


BOUTON_INTERDIT = re.compile(
    r"\b(payer|acheter|commander|virement|transferer|mot de passe|s'inscrire|supprimer mon compte|"
    r"(creer|ouvrir) (un |mon )?compte)\b")
BOUTON_SENSIBLE = re.compile(
    r"\b(publi|ajouter|supprim|envoy|repond|accept|refus|confirm|valid|enregistr|sauvegard|modifi|offre|propos|"
    r"boost|vitrine|bordereau|etiquette|expedi|vacances|annul|retir|masqu|reserv|vendu|suivre|abonn|favori|aime|"
    r"bloqu|signal|rembours|evalu|deconnect|se deconnecter|continuer|terminer|oui|ok)")
BOUTON_LECTURE = re.compile(
    r"^(voir|afficher|plus|moins|suivant|precedent|fermer|retour|filtr|tri|menu|rechercher|\d+$)")
ADRESSE_INTERDITE = re.compile(r"/(checkout|signup|register|inscription|payments?/new|payouts?/new)\b", re.I)
ADRESSE_SENSIBLE = re.compile(r"(logout|sign_?out|delete|destroy)", re.I)


def adresse_permise(url: str, depart: str) -> bool:
    """Seulement le site Vinted d'Ethan (jamais un lien envoyé par un acheteur), hors paiement et inscription."""
    try:
        u, d = urlparse(url), urlparse(depart)
        meme = (u.scheme, u.hostname, u.port) == (d.scheme, d.hostname, d.port)
    except ValueError:
        return False
    return meme and not ADRESSE_INTERDITE.search(u.path)


def _vrai_lien(el: dict) -> bool:
    return el["genre"] == "lien" and el.get("href", "").startswith("http")


def clic(el: dict, depart: str, lecture_seule: bool, sensible: bool = False) -> str:
    """el : élément tel que lu dans la page (voir navigateur.LIRE)."""
    if el["genre"] == "fichier":
        return INTERDIT                      # les photos passent par ajouter_photos
    texte = simple(el["texte"])
    if _vrai_lien(el):
        if not adresse_permise(el["href"], depart):
            return INTERDIT
        if sensible or ADRESSE_SENSIBLE.search(el["href"]):
            return INTERDIT if lecture_seule else CONFIRMER
        return LIBRE
    if BOUTON_INTERDIT.search(texte):
        return INTERDIT
    if el["genre"] == "champ":
        return LIBRE
    if el.get("recherche") and not BOUTON_SENSIBLE.search(texte):
        return LIBRE
    if lecture_seule:
        lecture = el.get("menu") or (BOUTON_LECTURE.search(texte) and not el.get("envoi"))
        return LIBRE if lecture and not sensible and not BOUTON_SENSIBLE.search(texte) else INTERDIT
    if (sensible or not texte or el.get("envoi") or el["genre"] == "interrupteur"
            or BOUTON_SENSIBLE.search(texte)):
        return CONFIRMER
    return LIBRE


def ecriture(el: dict, lecture_seule: bool) -> str:
    """Remplir un champ ou une liste n'envoie rien, mais certains champs restent à Ethan."""
    if el["genre"] not in ("champ", "liste") or el.get("secret"):
        return INTERDIT
    if lecture_seule and not el.get("recherche"):
        return INTERDIT
    return LIBRE


def entree(el: dict, lecture_seule: bool) -> str:
    """Touche Entrée : lance une recherche, mais peut aussi envoyer un message."""
    if el.get("recherche"):
        return LIBRE
    return INTERDIT if lecture_seule or el.get("secret") else CONFIRMER
