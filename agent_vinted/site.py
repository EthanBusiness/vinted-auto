"""La liaison avec le site Vinted Auto : ce PC demande lui-même s'il y a un ordre. Rien n'est ouvert sur le PC vers internet."""
import json
import urllib.error
import urllib.request
from urllib.parse import urlparse

from . import VERSION


class ErreurSite(Exception):
    def __init__(self, message, http=0):
        super().__init__(message)
        self.http = http


def adresse_sure(site: str) -> bool:
    """https obligatoire, sauf pour le site lancé sur ce PC."""
    u = urlparse(site)
    return bool(u.hostname) and (u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")))


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):      # le jeton ne doit jamais suivre une redirection vers un autre site
        return None


_ouvreur = urllib.request.build_opener(_SansRedirection)


def appeler(site: str, chemin: str, corps: dict, jeton: str = "", delai: int = 20) -> dict:
    if not adresse_sure(site):
        raise ErreurSite("L'adresse du site n'est pas sûre (https attendu).")
    r = urllib.request.Request(site + "/api/agent/pc/" + chemin, json.dumps(corps).encode(), {
        "Content-Type": "application/json", "X-Vinted-Auto": "1", "User-Agent": "AgentVinted/" + VERSION,
        **({"Authorization": "Bearer " + jeton} if jeton else {})})
    try:
        with _ouvreur.open(r, timeout=delai) as rep:
            return json.loads(rep.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read()).get("erreur") or ""
        except (ValueError, AttributeError):
            message = ""
        raise ErreurSite(message or f"Le site a répondu {e.code}.", e.code)
    except (OSError, ValueError):
        raise ErreurSite("Le site ne répond pas : vérifie ta connexion internet.")


def relier(cle: str) -> tuple:
    """« https://monsite#code » -> (site, jeton)"""
    site, _, code = cle.strip().partition("#")
    if not code or not adresse_sure(site):
        raise ErreurSite("Cette clé n'est pas valable : copie-la en entier depuis l'onglet « Test agent ».")
    return site.rstrip("/"), appeler(site.rstrip("/"), "lier", {"cle": code})["jeton"]
