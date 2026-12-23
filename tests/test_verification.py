"""Onglet « Vérification » : les annonces arrivent directement chez l'employée (plus de contrôle IA, retiré le
2026-12-23), avec les fonds du compte côté Vinted, et ses décisions (Valider, Refaire par l'IA, Refaire moi-même).
Faux Claude : on vérifie qu'aucun appel n'est fait.

Lancement : python tests/test_verification.py   (avec le Python où « anthropic » est installé)
"""
import io
import json
import os
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

import faux_services  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux_services.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
PORT = serveur.server_address[1]

os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-verif-"),
    "ANTHROPIC_API_KEY": "sk-ant-test", "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from PIL import Image  # noqa: E402

from vinted_auto import atelier, db, equipe, serveur as _serveur  # noqa: E402,F401
from vinted_auto.config import IMAGES  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def png(couleur):
    o = io.BytesIO()
    Image.new("RGB", (60, 80), couleur).save(o, "PNG")
    return o.getvalue()


atelier.lancer = lambda fn, *a: fn(*a)      # tâches de fond tout de suite (test déterministe)
PHOTOS_API = []
atelier.programmer_photos = lambda i: PHOTOS_API.append(i)

IMAGES.mkdir(parents=True, exist_ok=True)
db.init()
(IMAGES / "scene-c1.png").write_bytes(png((230, 220, 200)))
(IMAGES / "objet-c1.png").write_bytes(png((210, 200, 190)))
db.ex("INSERT INTO comptes(id, login, relie, actif, statut, scene_fichier, objet_fichier) "
      "VALUES ('c1', 'lea', 1, 1, 'ok', 'scene-c1.png', 'objet-c1.png')")
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c2', 'sans_fond', 1, 1, 'ok')")


def annonce(titre, compte="c1", type_produit="objet"):
    fiche = {"titre": titre, "lien": "https://fr.shein.com/x-p-1.html", "images": ["https://img.example/1.jpg"],
             "variantes": [{"nom": "Noir", "prix": 4.2}], "variante_choisie": "Noir"}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, type_produit, type_manuel, cree, maj) VALUES (?, 'lu', ?, ?, 1, 0, 0)",
                (fiche["lien"], json.dumps(fiche), type_produit))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, titre_base, corps, description, prix, catalog_id, "
                "size_id, taille_requise, prompt_face, prompt_dos, cree, maj) VALUES (?, ?, 'a_photographier', ?, ?, 'Joli.', "
                "'Joli.', 14.9, 1, 1, 0, 'PF', 'PD', 0, 0)", (pid, compte, titre, titre))
    for vue in ("face", "dos"):
        atelier.enregistrer_photo(aid, vue, png((180, 160, 140)), "png")
    return aid


def lire(aid):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def main():
    db._local.qui = ("equipe", 0)
    a1 = annonce("Sac bandoulière")
    assert lire(a1)["statut"] == "prete" and a1 in equipe.file_verification()["ids"]
    assert not [x for x in faux_services.JOURNAL["anthropic"]] and not db.q1("SELECT COUNT(*) AS n FROM couts")["n"]
    ok("Photos faites → l'annonce arrive tout de suite à vérifier, sans aucun appel à l'IA (0 €)")

    # Une annonce restée « en attente de contrôle » avant la mise à jour n'est pas coincée
    a0 = annonce("Ancienne annonce")
    db.maj("annonces", a0, controle_etat="attente")
    assert a0 in equipe.file_verification()["ids"]
    db.init()
    assert lire(a0)["controle_etat"] == ""
    ok("Les annonces qui attendaient l'ancien contrôle IA sont à vérifier normalement (et libérées au démarrage)")

    carte = equipe.carte_verif(lire(a1))
    noms = [f["fichier"] for f in carte["fonds"]]
    assert noms == ["objet-c1.png", "scene-c1.png"] and carte["fonds"][0]["utilise"] and not carte["fonds"][1]["utilise"], carte["fonds"]
    assert "controle" not in carte
    ok("Côté Vinted : les fonds du compte, celui de cette annonce (objets) en premier et marqué")

    a2 = annonce("Robe", type_produit="vetement")
    assert [f["fichier"] for f in equipe.carte_verif(lire(a2))["fonds"]][0] == "scene-c1.png"
    a3 = annonce("Pull", compte="c2")
    assert equipe.carte_verif(lire(a3))["fonds"] == []
    ok("Vêtement → le logement avec la mannequin en premier ; compte sans fond → rien (c'est voulu)")

    equipe.decider(a2, "photos", "taille")
    assert lire(a2)["statut"] == "a_photographier" and "échelle" in lire(a2)["verif_note"]
    equipe.decider(a3, "moi")
    x = lire(a3)
    assert x["photos_main"] == 1 and x["statut"] == "a_photographier"
    for vue in ("face", "dos"):
        atelier.enregistrer_photo(a3, vue, png((90, 90, 90)), "png")
    assert lire(a3)["statut"] == "prete" and a3 in equipe.file_verification()["ids"]
    ok("« Refaire par l'IA » et « Refaire moi-même » marchent ; ses photos déposées, l'annonce revient à vérifier")

    for d, r in (("texte", ""), ("photos", "ia")):
        try:
            equipe.decider(a1, d, r)
            raise AssertionError(f"{d}/{r} aurait dû être refusé")
        except ValueError:
            pass
    equipe.decider(a1, "ok")
    assert lire(a1)["verif"] == "ok" and a1 not in equipe.file_verification()["ids"]
    assert not faux_services.JOURNAL["anthropic"]
    ok("Plus de « texte corrigé par l'IA » ; « Valider » marche ; toujours aucun appel à l'IA")
    print("\nTout est bon ✔")


if __name__ == "__main__":
    main()
