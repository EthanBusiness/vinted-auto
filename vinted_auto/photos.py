"""Hébergement des photos sur Supabase Storage (liens https publics pour Vinted)."""
import io
import json
import secrets
import urllib.error
import urllib.request

from . import config

BUCKET = "vinted-photos"
TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


COTE_MAX = 2048     # plus grand côté de la photo envoyée, en pixels
QUALITE = 90


class ErreurPhotos(Exception):
    pass


def alleger(contenu: bytes, extension: str) -> tuple:
    """Copie JPEG plus légère pour la mise en ligne -> (octets, extension). L'original du site n'est jamais modifié.
    Si l'image est illisible ou déjà plus légère, elle part telle quelle."""
    try:
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(contenu)) as im:
            im = ImageOps.exif_transpose(im)
            options = {"exif": im.getexif()}
            if im.info.get("icc_profile") and im.mode in ("RGB", "RGBA"):
                options["icc_profile"] = im.info["icc_profile"]
            if im.mode in ("RGBA", "LA", "P"):          # fond transparent -> blanc
                im = im.convert("RGBA")
                fond = Image.new("RGB", im.size, "white")
                fond.paste(im, mask=im.getchannel("A"))
                im = fond
            im = im.convert("RGB")
            im.thumbnail((COTE_MAX, COTE_MAX), Image.LANCZOS)
            sortie = io.BytesIO()
            im.save(sortie, "JPEG", quality=QUALITE, optimize=True, **options)
        if sortie.tell() < len(contenu):
            return sortie.getvalue(), "jpg"
    except Exception:  # noqa : une photo lourde vaut mieux qu'une annonce bloquée
        pass
    return contenu, extension


def _base():
    url = config.get("SUPABASE_URL").strip().rstrip("/")
    cle = config.get("SUPABASE_KEY").strip()
    if not url or not cle:
        raise ErreurPhotos("Supabase n'est pas encore réglé (page Réglages).")
    if not url.startswith("http"):
        url = "https://" + url
    return url, cle


def _req(methode, chemin, data=None, type_contenu="application/json", extra=None):
    url, cle = _base()
    h = {"apikey": cle, "Authorization": f"Bearer {cle}", "Content-Type": type_contenu}
    h.update(extra or {})
    req = urllib.request.Request(url + chemin, data=data, method=methode, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        raise ErreurPhotos(f"Impossible de joindre Supabase ({e}). Vérifie l'adresse Supabase.")


def preparer():
    """Crée le dossier public des photos s'il n'existe pas."""
    code, texte = _req("GET", f"/storage/v1/bucket/{BUCKET}")
    if code == 200:
        if '"public":false' in texte.replace(" ", ""):
            _req("PUT", f"/storage/v1/bucket/{BUCKET}", json.dumps({"id": BUCKET, "name": BUCKET, "public": True}).encode())
        return True
    if code in (401, 403):
        raise ErreurPhotos("Supabase refuse la clé : colle la clé « secret » (ou « service_role »), pas la clé « publishable/anon ».")
    code, texte = _req("POST", "/storage/v1/bucket", json.dumps({"id": BUCKET, "name": BUCKET, "public": True}).encode())
    if code in (200, 201) or "already exists" in texte.lower():
        return True
    raise ErreurPhotos(f"Supabase n'a pas pu créer le dossier photos ({code}) : {texte[:200]}")


def envoyer(contenu: bytes, extension: str, prefixe: str) -> str:
    ext = extension.lower().lstrip(".")
    if ext not in TYPES:
        ext = "jpg"
    nom = f"{prefixe}-{secrets.token_hex(6)}.{ext}"
    code, texte = _req("POST", f"/storage/v1/object/{BUCKET}/{nom}", contenu, TYPES[ext], {"x-upsert": "true"})
    if code == 404 or "bucket not found" in texte.lower():
        preparer()
        code, texte = _req("POST", f"/storage/v1/object/{BUCKET}/{nom}", contenu, TYPES[ext], {"x-upsert": "true"})
    if code == 402:
        raise ErreurPhotos("Supabase bloque l'envoi des photos : la limite de l'offre est dépassée. "
                           "Réglages › Photos en ligne pour libérer de la place, ou passe à l'offre Pro de Supabase.")
    if code not in (200, 201):
        raise ErreurPhotos(f"Envoi de la photo refusé par Supabase ({code}) : {texte[:200]}")
    url, _ = _base()
    return f"{url}/storage/v1/object/public/{BUCKET}/{nom}"


def lister() -> list:
    """Tous les fichiers en ligne : [{nom, taille (octets), cree}]."""
    sortie, page = [], 1000
    while True:
        code, texte = _req("POST", f"/storage/v1/object/list/{BUCKET}", json.dumps({
            "prefix": "", "limit": page, "offset": len(sortie), "sortBy": {"column": "name", "order": "asc"}}).encode())
        if code != 200:
            raise ErreurPhotos(f"Supabase ne donne pas la liste des photos ({code}) : {texte[:200]}")
        lot = json.loads(texte)
        sortie += [{"nom": f["name"], "taille": int((f.get("metadata") or {}).get("size") or 0), "cree": f.get("created_at") or ""}
                   for f in lot]
        if len(lot) < page:
            return sortie


def supprimer(noms: list):
    for i in range(0, len(noms), 500):
        code, texte = _req("DELETE", f"/storage/v1/object/{BUCKET}", json.dumps({"prefixes": noms[i:i + 500]}).encode())
        if code != 200:
            raise ErreurPhotos(f"Supabase refuse de supprimer les photos ({code}) : {texte[:200]}")
