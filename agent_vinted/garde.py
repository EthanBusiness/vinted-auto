"""Ce que l'agent n'a jamais le droit de faire, quelle que soit l'action demandée."""
import re
import unicodedata
from urllib.parse import urlparse


def simple(s: str) -> str:
    """Minuscules, sans accents, espaces simples : pour comparer les textes de Vinted."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower().replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


BOUTON_INTERDIT = re.compile(
    r"\b(payer|acheter|commander|virement|transferer|annuler|supprimer|rembours\w*|mot de passe|s'inscrire|activer|"
    r"(creer|ouvrir) (un |mon )?(compte|porte-monnaie))\b|€")
ADRESSE_INTERDITE = re.compile(r"/(checkout|signup|register|inscription|payments?/new|payouts?/new|logout)\b", re.I)


def adresse_permise(url: str, depart: str) -> bool:
    """Seulement le site Vinted, hors paiement et inscription."""
    try:
        u, d = urlparse(url), urlparse(depart)
        meme = (u.scheme, u.hostname, u.port) == (d.scheme, d.hostname, d.port)
    except ValueError:
        return False
    return meme and not ADRESSE_INTERDITE.search(u.path)


def clic_permis(el: dict, depart: str) -> bool:
    if el["genre"] == "lien":
        return adresse_permise(el["href"], depart) and not BOUTON_INTERDIT.search(simple(el["texte"]))
    return el["genre"] in ("bouton", "case") and not BOUTON_INTERDIT.search(simple(el["texte"]))
