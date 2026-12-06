"""Photos automatiques avec l'API Gemini (Nano Banana) : les mêmes prompts et les mêmes images que dans Gemini
à la main, mais envoyés directement par le logiciel. Aucune dépendance : uniquement la bibliothèque standard."""
import base64
import json
import os
import urllib.error
import urllib.request

from . import config

API = os.environ.get("VINTED_AUTO_GEMINI_URL", "https://generativelanguage.googleapis.com/v1beta")

# Modèles proposés dans les Réglages (prix Google par photo en 2K, à titre indicatif)
MODELES = {
    "gemini-3-pro-image": "Nano Banana Pro : meilleure fidélité au produit (≈ 0,13 $ la photo)",
    "gemini-nano-banana-2.1": "Nano Banana 2.1 : bonne qualité, moins cher (≈ 0,05 $ la photo)",
}
MODELE_DEFAUT = "gemini-3-pro-image"
# Coût estimé d'une photo en dollars (photo créée + images jointes), pour le compteur de dépenses du site
PRIX = {"gemini-3-pro-image": 0.14, "gemini-nano-banana-2.1": 0.06}


def prix(modele: str) -> float:
    return PRIX.get(modele, 0.14)


class ErreurGemini(Exception):
    pass


def cle() -> str:
    return config.get("GEMINI_API_KEY")


def type_image(octets: bytes) -> str:
    if octets[:4] == b"\x89PNG":
        return "image/png"
    if octets[8:12] == b"WEBP":
        return "image/webp"
    if octets[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def _post(url: str, corps: dict, extra_headers=None) -> dict:
    entetes = {"Content-Type": "application/json", "x-goog-api-key": cle()}
    entetes.update(extra_headers or {})
    req = urllib.request.Request(url, data=json.dumps(corps).encode(), headers=entetes, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:  # noqa
            detail = ""
        if e.code in (401, 403):
            raise ErreurGemini("Clé Gemini refusée : vérifie-la dans Réglages (et que la facturation est activée sur Google AI Studio).")
        if e.code == 429:
            raise ErreurGemini("Gemini : trop de demandes ou crédit épuisé. Réessaie plus tard.")
        raise ErreurGemini(f"Gemini a répondu {e.code} {detail[:200]}".strip()) from None
    except urllib.error.URLError as e:
        raise ErreurGemini(f"Impossible de joindre Gemini ({e.reason}).") from None


def tester(modele: str = "") -> str:
    """Vérifie la clé et le modèle sans créer de photo (gratuit)."""
    if not cle():
        raise ErreurGemini("Pas de clé Gemini : colle-la puis enregistre.")
    modele = modele or MODELE_DEFAUT
    req = urllib.request.Request(f"{API}/models/{modele}", headers={"x-goog-api-key": cle()})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            info = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            raise ErreurGemini("Clé Gemini refusée : vérifie-la (elle commence en général par « AIza »).") from None
        if e.code == 404:
            raise ErreurGemini(f"La clé marche, mais le modèle « {modele} » est introuvable : choisis-en un autre dans Réglages.") from None
        raise ErreurGemini(f"Gemini a répondu {e.code}.") from None
    except urllib.error.URLError as e:
        raise ErreurGemini(f"Impossible de joindre Gemini ({e.reason}).") from None
    return info.get("displayName") or modele


def _image_interactions(rep: dict):
    for etape in reversed(rep.get("steps") or []):
        for bloc in reversed(etape.get("content") or []):
            if bloc.get("type") == "image" and bloc.get("data"):
                return base64.b64decode(bloc["data"])
    for bloc in reversed(rep.get("outputs") or rep.get("output") or []):
        if isinstance(bloc, dict) and bloc.get("type") == "image" and bloc.get("data"):
            return base64.b64decode(bloc["data"])
    return None


def _image_generate_content(rep: dict):
    for cand in rep.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            d = part.get("inlineData") or part.get("inline_data")
            if d and d.get("data"):
                return base64.b64decode(d["data"])
    return None


def generer_image(prompt: str, images: list, modele: str = "", ratio: str = "3:4", taille: str = "2K") -> bytes:
    """prompt + images [(octets, type)] -> octets de la photo créée. Essaie l'API « interactions » (la plus récente),
    puis l'ancienne « generateContent » si elle n'est pas disponible pour ce modèle."""
    if not cle():
        raise ErreurGemini("Pas de clé Gemini : ajoute-la dans Réglages.")
    modele = modele or MODELE_DEFAUT
    corps = {
        "model": modele,
        "input": [{"type": "text", "text": prompt}] +
                 [{"type": "image", "mime_type": t, "data": base64.b64encode(o).decode()} for o, t in images],
        "response_format": {"type": "image", "aspect_ratio": ratio, "image_size": taille},
    }
    try:
        rep = _post(f"{API}/interactions", corps)
        img = _image_interactions(rep)
        if img:
            return img
        raison = "aucune image renvoyée"
    except ErreurGemini as e:
        if "refusée" in str(e) or "trop de demandes" in str(e):
            raise
        raison = str(e)
    # Repli : ancienne API generateContent
    corps2 = {
        "contents": [{"role": "user", "parts": [{"text": prompt}] +
                      [{"inline_data": {"mime_type": t, "data": base64.b64encode(o).decode()}} for o, t in images]}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                             "imageConfig": {"aspectRatio": ratio, "imageSize": taille}},
    }
    try:
        rep = _post(f"{API}/models/{modele}:generateContent", corps2)
    except ErreurGemini as e:
        raise ErreurGemini(f"{e} (premier essai : {raison})") from None
    img = _image_generate_content(rep)
    if not img:
        raise ErreurGemini("Gemini n'a pas renvoyé de photo (contenu refusé ou prompt bloqué). Fais la photo à la main.")
    return img
