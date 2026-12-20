"""Onglet « Vérification » : contrôle IA (une seule fois, rien n'est refait tout seul), puis décisions de l'employée.
Faux Claude (aucune requête vers le vrai service).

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

from vinted_auto import atelier, config, controle, db, equipe, paquet, serveur  # noqa: E402,F401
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


# Les photos Shein sont « téléchargées » sans réseau ; les tâches de fond tournent tout de suite (test déterministe)
paquet._image_shein = lambda u: png((200, 180, 160))
atelier.lancer = lambda fn, *a: fn(*a)
PHOTOS_API = []
atelier.programmer_photos = lambda i: PHOTOS_API.append(i)

IMAGES.mkdir(parents=True, exist_ok=True)
db.init()
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'lea', 1, 1, 'ok')")


def annonce(titre, texte):
    fiche = {"titre": titre, "lien": "https://fr.shein.com/x-p-1.html", "images": ["https://img.example/1.jpg"],
             "description": "Matière : polyuréthane", "variantes": [{"nom": "Noir", "prix": 4.2}], "variante_choisie": "Noir"}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, type_produit, cree, maj) VALUES (?, 'lu', ?, 'objet', 0, 0)",
                (fiche["lien"], json.dumps(fiche)))
    corps = texte + "\n#sac #mode"
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, titre_base, corps, description, prix, catalog_id, "
                "size_id, taille_requise, prompt_face, prompt_dos, cree, maj) VALUES (?, 'c1', 'a_photographier', ?, ?, ?, ?, 14.9, 1, 1, 0, "
                "'PF', 'PD', 0, 0)", (pid, titre, titre, corps, corps + "\n\nTaille : unique"))
    for vue in ("face", "dos"):
        atelier.enregistrer_photo(aid, vue, png((180, 160, 140)), "png")
    return aid


def lire(aid):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def main():
    db._local.qui = ("equipe", 0)
    a1 = annonce("Sac bandoulière", "Joli sac en cuir.")
    x = lire(a1)
    c = json.loads(x["controle"])
    assert x["controle_etat"] == "fait" and c["ok"] is False and "polyuréthane" in c["texte"], (x["controle_etat"], c)
    assert c["texte_propose"] == "Joli sac en similicuir." and x["photo_face"] and not PHOTOS_API, c
    assert "cuir." in x["description"], "le texte ne doit pas être changé tout seul"
    assert a1 in equipe.file_verification()["ids"]
    ok("Contrôle IA une seule fois : défaut de texte signalé, rien n'est changé ni refait tout seul")

    cout = db.q1("SELECT SUM(usd) AS s, COUNT(*) AS n FROM couts WHERE quoi LIKE 'contrôle%'")
    assert cout["n"] == 1 and cout["s"] > 0, cout
    ok(f"Coût du contrôle compté dans le coût IA du jour ({cout['s'] * 0.92:.4f} €)")

    equipe.decider(a1, "texte")
    x = lire(a1)
    assert "Joli sac en similicuir." in x["description"] and "Taille : unique" in x["description"] and "#sac" in x["description"], x["description"]
    ok("« Appliquer le texte corrigé » : seul le texte rédigé change (taille et hashtags gardés)")

    a2 = annonce("Lampe champignon", "Jolie lampe.")
    c = json.loads(lire(a2)["controle"])
    assert c["photos"] and lire(a2)["photo_face"] and not PHOTOS_API, c
    equipe.decider(a2, "photos", "ia")
    x = lire(a2)
    assert x["consigne_photos"].startswith("la lampe paraît") and "IA" in x["verif_note"] and x["statut"] == "a_photographier", dict(x)
    ok("Défaut photo signalé ; « Refaire par l'IA » avec « le défaut trouvé par l'IA » le met dans les prompts")

    a3 = annonce("Lampe bureau", "Lampe de bureau.")
    equipe.decider(a3, "moi", "ia")
    x = lire(a3)
    assert x["photos_main"] == 1 and x["statut"] == "a_photographier" and not x["photo_face"], dict(x)
    assert any(r["id"] == a3 for r in equipe.file_verification()["a_la_main"])
    for vue in ("face", "dos"):
        atelier.enregistrer_photo(a3, vue, png((90, 90, 90)), "png")
    x = lire(a3)
    assert x["statut"] == "prete" and x["controle_etat"] == "fait" and not PHOTOS_API and a3 in equipe.file_verification()["ids"]
    ok("« Refaire moi-même » : elle dépose ses photos, l'IA les contrôle, l'annonce revient à vérifier")

    db.maj("annonces", a3, controle_etat="attente")
    assert a3 not in equipe.file_verification()["ids"]
    db.maj("annonces", a3, controle_etat="fait")
    ok("Pendant le contrôle de l'IA, l'annonce n'est pas encore montrée à l'employée")

    carte = equipe.carte_verif(lire(a1))
    assert carte["variante"] == "Noir" and len(carte["photos"]) >= 2 and carte["shein"]["description"], carte
    ok("La carte montre la variante vendue, les photos dans l'ordre de Vinted et la fiche Shein")

    config.enregistrer_env({"ANTHROPIC_API_KEY": ""})
    os.environ.pop("ANTHROPIC_API_KEY", None)
    a4 = annonce("Pull", "Pull doux.")
    x = lire(a4)
    assert x["controle_etat"] == "" and a4 in equipe.file_verification()["ids"], dict(x)
    ok("Sans clé Claude : pas de contrôle, l'annonce arrive directement à vérifier")
    print("\nTout est bon ✔")


if __name__ == "__main__":
    main()
