"""Photos en ligne (Supabase) : copies allégées, et ménage qui ne supprime que ce qui ne sert plus.

Lancement : python tests/test_menage.py   (avec le Python où « anthropic » et « pillow » sont installés)
"""
import io
import json
import os
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{serveur.server_address[1]}"
os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-menage-"),
    "SUPABASE_URL": BASE, "SUPABASE_KEY": "sb_secret_test",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from PIL import Image  # noqa: E402
from vinted_auto import atelier, db, menage, photos  # noqa: E402

db.init()
VIEUX = time.time() - 10 * 86400
FICHIERS = faux_services.FICHIERS


def image(taille=(1792, 2400), mode="RGB", format_="PNG"):
    sortie = io.BytesIO()
    petit = Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3))
    petit.resize(taille).convert(mode).save(sortie, format_)
    return sortie.getvalue()


def annonce(statut, publiee_le=0.0, originaux=True, **champs):
    pid = db.ex("INSERT INTO produits(lien, statut, cree, maj) VALUES ('x', 'lu', 0, 0)")
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, publiee_le, cree, maj) VALUES (?, 'c1', ?, ?, 0, 0)",
                (pid, statut, publiee_le))
    for vue in ("face", "dos"):
        if originaux:
            (atelier.IMAGES / f"a{aid}-{vue}.png").write_bytes(PHOTO)
        champs[f"photo_{vue}"] = f"a{aid}-{vue}.png"
    db.maj("annonces", aid, **champs)
    a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
    if originaux:
        atelier.urls_photos(a)
    else:
        db.maj("annonces", aid, photos_en_ligne=[photos.envoyer(b"x", "jpg", f"annonce{aid}-1")])
    return aid


def lire(aid):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def en_ligne(aid):
    return sorted(n for n in FICHIERS if n.startswith(f"vinted-photos/annonce{aid}-"))


PHOTO = image()


def main():
    leger, ext = photos.alleger(PHOTO, "png")
    with Image.open(io.BytesIO(leger)) as im:
        assert ext == "jpg" and im.format == "JPEG" and max(im.size) == 2048 and len(leger) < len(PHOTO) / 2, (im.size, len(leger))
    assert photos.alleger(b"pas une image", "png") == (b"pas une image", "png")
    with Image.open(io.BytesIO(photos.alleger(image(mode="RGBA"), "png")[0])) as im:
        assert im.mode == "RGB"
    print(f"  ✔ 1. Copie en ligne allégée ({len(PHOTO) // 1000} -> {len(leger) // 1000} Ko), image illisible envoyée telle quelle")

    publiee = annonce("publiee", VIEUX)
    recente = annonce("publiee", time.time() - 86400)
    sans_original = annonce("publiee", VIEUX, originaux=False)
    gardees = [recente, sans_original] + [annonce(s) for s in ("prete", "programmee", "en_file", "echec", "annulee", "bloquee")]
    assert (atelier.IMAGES / f"a{publiee}-face.png").read_bytes() == PHOTO
    refaite = annonce("prete")
    anciennes = en_ligne(refaite)
    db.maj("annonces", refaite, photos_en_ligne=[])
    atelier.urls_photos(lire(refaite))                    # photos refaites : les premières ne servent plus
    supprimee = annonce("prete")
    db.ex("DELETE FROM annonces WHERE id = ?", (supprimee,))
    for vue in ("face", "dos"):                            # anciens noms (version à 2 photos)
        FICHIERS[f"vinted-photos/annonce{supprimee}-{vue}-0123456789ab.jpg"] = b"x"
    FICHIERS["vinted-photos/logo.png"] = b"x"
    FICHIERS["vinted-photos/annonce99999-1-0123456789ab.jpg"] = b"x"      # annonce d'une autre base
    faux_services.DATES.update({n: "2020-01-01T10:00:00.000Z" for n in FICHIERS})
    neuf = "vinted-photos/annonce1-1-ffffffffffff.jpg"                     # envoi en cours : lien pas encore noté
    FICHIERS[neuf] = b"x"
    faux_services.DATES[neuf] = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())

    attendu = set(en_ligne(publiee)) - {neuf} | set(anciennes) | set(en_ligne(supprimee))
    avant = dict(FICHIERS)
    e = menage.etat()
    assert e["inutiles"] == len(attendu) == 11 and e["fichiers"] == len(avant) and not e["auto"], e
    assert e["octets_inutiles"] == sum(len(avant[n]) for n in attendu)
    assert FICHIERS == avant and json.loads(lire(publiee)["photos_en_ligne"])
    print("  ✔ 2. Regarder la place prise ne supprime rien")

    r = menage.nettoyer()
    assert set(avant) - set(FICHIERS) == attendu and r["fichiers"] == 11, r
    for i in gardees + [refaite]:
        for u in json.loads(lire(i)["photos_en_ligne"]):
            assert u.split("/public/")[1] in FICHIERS, (i, u)
    assert menage.nettoyer()["fichiers"] == 0
    print("  ✔ 3. Ménage : publiées depuis plus de 3 jours, photos refaites et annonces supprimées ; tout le reste est gardé")

    assert lire(publiee)["photos_en_ligne"] == "[]"
    urls = atelier.urls_photos(lire(publiee))
    assert len(urls) == 3 and all(u.split("/public/")[1] in FICHIERS for u in urls)
    print("  ✔ 4. Une annonce nettoyée qui repart retrouve ses 3 photos (renvoyées depuis les originaux)")

    lister, photos.lister = photos.lister, lambda: (_ for _ in ()).throw(AssertionError("ménage sans accord"))
    stop = threading.Event()
    threading.Thread(target=menage.boucle, args=(stop, 0.05), daemon=True).start()
    time.sleep(0.4)
    assert "ménage" not in (Path(os.environ["VINTED_AUTO_DONNEES"]) / "erreurs.log").read_text() \
        if (Path(os.environ["VINTED_AUTO_DONNEES"]) / "erreurs.log").exists() else True
    photos.lister = lister
    db.set_reglage("menage_dernier", 0)
    db.set_reglage("menage_photos", "1")
    time.sleep(0.6)
    stop.set()
    assert float(db.reglage("menage_dernier")) > 0
    print("  ✔ 5. Ménage automatique : jamais tant qu'Ethan ne l'a pas activé, puis une fois par jour")
    print("\nTout est bon ✔")


if __name__ == "__main__":
    main()
