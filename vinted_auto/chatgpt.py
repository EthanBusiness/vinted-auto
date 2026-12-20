"""Photos automatiques avec l'API d'OpenAI (le moteur d'images de ChatGPT, « GPT Image »).
Même rôle que gemini.py : mêmes prompts, mêmes images jointes. Aucune dépendance : bibliothèque standard."""
import base64
import json
import os
import threading
import urllib.error
import urllib.request

from . import config

API = os.environ.get("VINTED_AUTO_OPENAI_URL", "https://api.openai.com/v1")

# Décembre 2026 : gpt-image-2 est « Deprecated » ; OpenAI conseille GPT-Image-2.6 (Sunburst ou Flare).
MODELES = {
    "gpt-image-2.6-sunburst": "GPT Image 2.6 Sunburst : le plus récent, conseillé pour la retouche précise (recommandé)",
    "gpt-image-2.6-flare": "GPT Image 2.6 Flare : le plus récent, plus rapide",
    "gpt-image-2.5-sunburst": "GPT Image 2.5 Sunburst : version précédente",
}
MODELE_DEFAUT = "gpt-image-2.6-sunburst"
QUALITES = ("low", "medium", "high")
QUALITE_DEFAUT = "medium"
# OpenAI ne publie pas de prix « par photo » pour ces modèles, seulement un prix par jeton :
# image créée 30 $ / million, images envoyées 8 $ / million, texte envoyé 5 $ / million.
# Le vrai coût de chaque photo est calculé avec les jetons renvoyés par OpenAI (« usage »).
TARIF = {"sortie": 30e-6, "image_entree": 8e-6, "texte_entree": 5e-6}
# Estimation seulement si OpenAI ne renvoie pas l'usage
PRIX = {"low": 0.03, "medium": 0.07, "high": 0.20}
_local = threading.local()


def cout_reel(usage: dict):
    """Coût en dollars d'une photo d'après les jetons renvoyés par OpenAI, ou None si inconnu."""
    if not isinstance(usage, dict) or not usage.get("output_tokens"):
        return None
    entree = usage.get("input_tokens") or 0
    det = usage.get("input_tokens_details") or {}
    img_in = det.get("image_tokens", entree)
    txt_in = det.get("text_tokens", max(entree - img_in, 0))
    return round(usage["output_tokens"] * TARIF["sortie"] + img_in * TARIF["image_entree"] + txt_in * TARIF["texte_entree"], 5)


class ErreurChatGPT(Exception):
    pass


def cle() -> str:
    return config.get("OPENAI_API_KEY")


def modele_valide(modele: str = "") -> str:
    """Les anciens choix (gpt-image-2, abandonné par OpenAI) passent au modèle conseillé."""
    return modele if modele in MODELES else MODELE_DEFAUT


def _noter_cout(modele: str, qual: str, usd: float):
    """Garde le vrai prix de la dernière photo pour chaque modèle et qualité (affiché dans Réglages)."""
    from . import db
    try:
        d = json.loads(db.reglage("openai_couts") or "{}")
    except ValueError:
        d = {}
    d[f"{modele}|{qual}"] = usd
    db.set_reglage("openai_couts", json.dumps(d))


def couts_mesures() -> dict:
    from . import db
    try:
        return json.loads(db.reglage("openai_couts") or "{}")
    except ValueError:
        return {}


def qualite() -> str:
    from . import db
    q = db.reglage("openai_qualite")
    return q if q in QUALITES else QUALITE_DEFAUT


def prix(modele: str = "") -> float:
    """Coût de la dernière photo créée dans ce fil (réel si OpenAI l'a donné), sinon une estimation."""
    reel = getattr(_local, "cout", None)
    return reel if reel is not None else PRIX[qualite()]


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
    modele = modele_valide(modele)
    info = _requete(f"{API}/models/{modele}", timeout=30)
    return info.get("id") or modele


def generer_image(prompt: str, images: list, modele: str = "", taille: str = "1024x1536") -> bytes:
    """prompt + images [(octets, type)] -> octets de la photo créée (portrait, haute qualité)."""
    if not cle():
        raise ErreurChatGPT("Pas de clé OpenAI : ajoute-la dans Réglages.")
    _local.cout = None
    corps = {
        "model": modele_valide(modele),
        "prompt": prompt[:32000],
        "images": [{"image_url": f"data:{t};base64,{base64.b64encode(o).decode()}"} for o, t in images[:16]],
        "size": taille,
        "quality": qualite(),
        "output_format": "jpeg",
        "n": 1,
    }
    rep = _requete(f"{API}/images/edits", corps)
    for d in rep.get("data") or []:
        if d.get("b64_json"):
            _local.cout = cout_reel(rep.get("usage"))
            if _local.cout is not None:
                _noter_cout(corps["model"], corps["quality"], _local.cout)
            return base64.b64decode(d["b64_json"])
    raise ErreurChatGPT("OpenAI n'a pas renvoyé de photo (contenu refusé). Fais la photo à la main.")


def creer_image(prompt: str, modele: str = "", taille: str = "1024x1536") -> bytes:
    """Image créée à partir du texte seul (fonds et mannequins de référence des comptes)."""
    if not cle():
        raise ErreurChatGPT("Pas de clé OpenAI : ajoute-la dans Réglages.")
    _local.cout = None
    corps = {"model": modele_valide(modele), "prompt": prompt[:32000], "size": taille, "quality": "high",
             "output_format": "jpeg", "n": 1}
    rep = _requete(f"{API}/images/generations", corps)
    for d in rep.get("data") or []:
        if d.get("b64_json"):
            _local.cout = cout_reel(rep.get("usage"))
            return base64.b64decode(d["b64_json"])
    raise ErreurChatGPT("OpenAI n'a pas renvoyé d'image (contenu refusé). Essaie avec une autre idée ou fais-la dans Gemini.")
