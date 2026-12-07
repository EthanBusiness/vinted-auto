"""Photos automatiques avec l'API d'OpenAI (le moteur d'images de ChatGPT, « GPT Image »).
Même rôle que gemini.py : mêmes prompts, mêmes images jointes. Aucune dépendance : bibliothèque standard."""
import base64
import json
import os
import urllib.error
import urllib.request

from . import config

API = os.environ.get("VINTED_AUTO_OPENAI_URL", "https://api.openai.com/v1")

MODELES = {
    "gpt-image-2": "GPT Image 2 : très fidèle aux photos du produit",
    "gpt-image-2.6-sunburst": "GPT Image 2.6 Sunburst : le plus récent, précis en retouche",
}
MODELE_DEFAUT = "gpt-image-2"
# Qualité choisie dans Réglages. Prix OpenAI d'une photo portrait (1024x1536) avec GPT Image 2 :
# basse 0,005 $, moyenne 0,041 $, haute 0,165 $ ; + quelques centimes pour les photos du produit envoyées.
QUALITES = ("low", "medium", "high")
QUALITE_DEFAUT = "medium"
# Coût estimé d'une photo en dollars (photo créée + images jointes), pour le compteur de dépenses du site
PRIX = {"low": 0.03, "medium": 0.07, "high": 0.20}


class ErreurChatGPT(Exception):
    pass


def cle() -> str:
    return config.get("OPENAI_API_KEY")


def qualite() -> str:
    from . import db
    q = db.reglage("openai_qualite")
    return q if q in QUALITES else QUALITE_DEFAUT


def prix(modele: str = "") -> float:
    return PRIX[qualite()]


def _requete(url: str, corps=None, timeout=300) -> dict:
    entetes = {"Authorization": f"Bearer {cle()}"}
    data = None
    if corps is not None:
        entetes["Content-Type"] = "application/json"
        data = json.dumps(corps).encode()
    req = urllib.request.Request(url, data=data, headers=entetes, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:  # noqa
            detail = ""
        if e.code == 401:
            raise ErreurChatGPT("Clé OpenAI refusée : vérifie-la dans Réglages (elle commence par « sk- »).") from None
        if e.code == 429:
            raise ErreurChatGPT("OpenAI : trop de demandes ou plus de crédit. Ajoute du crédit sur platform.openai.com › Billing.") from None
        if e.code == 403 and "verif" in detail.lower():
            raise ErreurChatGPT("OpenAI demande de vérifier ton organisation pour créer des images : platform.openai.com › "
                                "Settings › Organization › Verify.") from None
        if e.code == 404:
            raise ErreurChatGPT("La clé marche, mais ce modèle d'image est introuvable : choisis-en un autre dans Réglages.") from None
        raise ErreurChatGPT(f"OpenAI a répondu {e.code} {detail[:200]}".strip()) from None
    except urllib.error.URLError as e:
        raise ErreurChatGPT(f"Impossible de joindre OpenAI ({e.reason}).") from None


def tester(modele: str = "") -> str:
    """Vérifie la clé et le modèle sans créer de photo (gratuit)."""
    if not cle():
        raise ErreurChatGPT("Pas de clé OpenAI : colle-la puis enregistre.")
    modele = modele or MODELE_DEFAUT
    info = _requete(f"{API}/models/{modele}", timeout=30)
    return info.get("id") or modele


def generer_image(prompt: str, images: list, modele: str = "") -> bytes:
    """prompt + images [(octets, type)] -> octets de la photo créée (portrait, haute qualité)."""
    if not cle():
        raise ErreurChatGPT("Pas de clé OpenAI : ajoute-la dans Réglages.")
    corps = {
        "model": modele or MODELE_DEFAUT,
        "prompt": prompt[:32000],
        "images": [{"image_url": f"data:{t};base64,{base64.b64encode(o).decode()}"} for o, t in images[:16]],
        "size": "1024x1536",
        "quality": qualite(),
        "output_format": "jpeg",
        "n": 1,
    }
    rep = _requete(f"{API}/images/edits", corps)
    for d in rep.get("data") or []:
        if d.get("b64_json"):
            return base64.b64decode(d["b64_json"])
    raise ErreurChatGPT("OpenAI n'a pas renvoyé de photo (contenu refusé). Fais la photo à la main.")
