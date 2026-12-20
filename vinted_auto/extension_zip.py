"""Extension Chrome à télécharger depuis le site (PC de l'employée, ou tout PC qui ouvre le site en ligne).

Le ZIP contient site.json avec l'adresse du site : l'extension sait où envoyer les fiches dès son installation.
Le code de l'extension est déjà public sur GitHub, ce ZIP ne contient rien de secret.
"""
import io
import json
import re
import zipfile
from pathlib import Path


def site_valide(site: str) -> str:
    site = (site or "").strip().rstrip("/")
    if not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d{1,5})?", site):
        raise ValueError("Adresse du site illisible.")
    return site


def creer(source: Path, site: str) -> bytes:
    site = site_valide(site)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(source.rglob("*")):
            if f.is_file() and f.name != "site.json":
                z.write(f, f.relative_to(source).as_posix())
        z.writestr("site.json", json.dumps({"site": site}))
    return tampon.getvalue()
