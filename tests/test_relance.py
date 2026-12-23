"""« Relancer les échecs » : chaque annonce en échec repart de l'étape où elle s'est arrêtée, jamais les doublons ni les
annonces incomplètes, et rien ne bouge tant que Claude refuse la clé.

Lancement : python tests/test_relance.py   (avec le Python où « anthropic » est installé)
"""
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
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-relance-"),
    "ANTHROPIC_API_KEY": "sk-ant-refusee", "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": f"http://127.0.0.1:{PORT}/api/pub/public_api/v1",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, db, serveur as _serveur  # noqa: E402,F401

LANCES = []


def lancer(fn, *args):
    LANCES.append((fn.__name__, args))
    if fn is atelier.generer:
        fn(*args)


atelier.lancer = lancer
db.init()
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'lea', 1, 1, 'ok')")
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('banni', 'banni', 1, 1, 'bloque')")


def annonce(erreur, redigee=True, photos=True, lu=True, compte="c1", **champs):
    fiche = {"titre": "Miroir", "lien": "https://fr.shein.com/x-p-1.html", "images": [],
             "variantes": [{"nom": "Noir", "prix": 4.2}], "variante_choisie": "Noir"}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, cree, maj) VALUES (?, ?, ?, 0, 0)",
                (fiche["lien"], "lu" if lu else "erreur", json.dumps(fiche)))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, erreur, taille_requise, cree, maj) "
                "VALUES (?, ?, 'echec', ?, 0, 0, 0)", (pid, compte, erreur))
    if redigee:
        champs = dict(dict(titre="Miroir doré", titre_base="Miroir doré", corps="Joli.", description="Joli miroir.",
                           prix=14.9, catalog_id=1934), **champs)
    if photos:
        champs.update(photo_face="f.png", photo_dos="d.png")
    if champs:
        db.maj("annonces", aid, **champs)
    return aid


def lire(aid):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def main():
    refus = "Rédaction : Claude refuse la clé Anthropic : vérifie-la dans Réglages."
    texte = [annonce(refus, redigee=False, photos=False) for _ in range(3)]
    lecture = annonce("Lecture de la fiche : délai", redigee=False, photos=False, lu=False)
    photo = annonce("À compléter : photos manquantes", photos=False)
    verif = annonce("Scalency : refus")
    publi = annonce("Scalency : refus", verif="ok")
    doublon = annonce("Doublon bloqué : déjà en ligne", verif="ok")
    incomplete = annonce("À compléter : catégorie à choisir", catalog_id=None)
    banni = annonce(refus, redigee=False, photos=False, compte="banni")

    etapes = {a["id"]: a["relance"] for a in atelier.annonces_en_echec()}
    attendu = {**{i: "redaction" for i in texte}, lecture: "lecture", photo: "photos", verif: "verification",
               publi: "publication", doublon: "doublon", incomplete: "completer"}
    assert etapes == attendu, etapes
    assert banni not in etapes
    print("  ✔ 1. Chaque échec est rangé à la bonne étape ; compte banni jamais relancé")

    r = atelier.relancer_echecs([a for a in atelier.annonces_en_echec() if a["relance"] == "redaction"])
    assert not r["faits"] and "refuse la clé" in r["erreurs"][0], r
    assert all(lire(i)["statut"] == "echec" and lire(i)["erreur"] == refus for i in texte) and not LANCES
    print("  ✔ 2. Clé toujours refusée : on le dit tout de suite et rien n'est touché")

    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test"
    r = atelier.relancer_echecs(atelier.annonces_en_echec())
    assert r["faits"] == {"lecture": 1, "redaction": 3, "photos": 1, "verification": 1, "publication": 1}, r
    assert not r["erreurs"]
    for i in texte:
        assert lire(i)["statut"] == "a_photographier" and lire(i)["titre_base"] and not lire(i)["erreur"], lire(i)
    assert lire(lecture)["statut"] == "lecture"
    assert lire(photo)["statut"] == "a_photographier"
    assert lire(verif)["statut"] == "prete" and lire(verif)["erreur"] == atelier.ATTENTE_VERIF
    assert [x for x in LANCES if x[0] == "publier_plusieurs"] == [("publier_plusieurs", ([publi],))]
    print("  ✔ 3. Bonne clé : textes rédigés, fiche à relire, photos, vérification ; seule l'annonce vérifiée repart sur Vinted")

    assert lire(doublon)["statut"] == "echec" and lire(incomplete)["statut"] == "echec"
    print("  ✔ 4. Doublon et annonce incomplète : laissés en échec, à corriger à la main")
    print("\nTout est bon ✔")


if __name__ == "__main__":
    main()
