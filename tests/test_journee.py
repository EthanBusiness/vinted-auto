"""Onglet « Ma journée » : vérification des annonces par l'employée, signalements, sourcing, ce qu'Ethan voit.

Lancement : python tests/test_journee.py   (aucune requête vers Scalency, Shein ou l'IA)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))

from test_en_ligne import Client, demarrer, port_libre  # noqa: E402

etape = 0
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


def preparer(dossier: Path):
    """Base de départ : une ancienne annonce (d'avant la vérification) + 2 nouvelles annonces prêtes avec leurs photos."""
    code = f"""
import json, os, time
os.environ["VINTED_AUTO_DONNEES"] = {str(dossier)!r}
from vinted_auto import db
from vinted_auto.config import IMAGES
IMAGES.mkdir(parents=True, exist_ok=True)
# Ancienne base (sans les colonnes de vérification)
db.cx().executescript(db.SCHEMA)
db.cx().execute("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (1, 'c1', 'prete', 0, 0)")
db.cx().commit()
db.init()
assert db.q1("SELECT verif FROM annonces WHERE id = 1")["verif"] == "ok", "ancienne annonce bloquée"
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'compte_lea', 1, 1, 'ok')")
fiche = {{"titre": "Sac bandoulière", "lien": "https://fr.shein.com/sac-p-123.html", "images": ["https://img.example/sac1.jpg", "https://img.example/sac2.jpg"]}}
for n in (1, 2):
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, type_produit, cree, maj) VALUES (?, 'lu', ?, 'objet', ?, ?)",
                (fiche["lien"], json.dumps(fiche), time.time(), time.time()))
    for vue in ("face", "dos"):
        (IMAGES / f"a{{n}}-{{vue}}.png").write_bytes({PNG!r})
    db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, description, prix, catalog_id, size_id, taille_requise, "
          "photo_face, photo_dos, prompt_face, prompt_dos, prix_manuel, cree, maj) VALUES (?, 'c1', 'prete', ?, 'Joli sac en bon état', 14.9, 1, 1, 0, ?, ?, 'p', 'p', 1, ?, ?)",
          (pid, f"Sac bandoulière {{n}}", f"a{{n}}-face.png", f"a{{n}}-dos.png", time.time(), time.time()))
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=str(RACINE), capture_output=True, text=True,
                       env=dict(os.environ, PYTHONUTF8="1"))
    if r.returncode:
        raise SystemExit("Préparation ratée :\n" + r.stderr)


def main():
    dossier = Path(tempfile.mkdtemp(prefix="va-journee-"))
    preparer(dossier)
    ok("Mise à jour : les annonces d'avant la vérification ne sont pas bloquées")
    port = port_libre()
    p = demarrer(dossier, port, {"VINTED_AUTO_EN_LIGNE": "1", "ADMIN_PASSWORD": "patron-123", "EMPLOYEE_PASSWORD": "employee-123"})
    try:
        base = f"http://127.0.0.1:{port}"
        ethan, emp = Client(base), Client(base)
        assert ethan.json("POST", "/api/connexion", {"mot_de_passe": "patron-123"})[0] == 200
        assert emp.json("POST", "/api/connexion", {"mot_de_passe": "employee-123"})[0] == 200

        _, e = emp.json("GET", "/api/etat")
        assert e["role"] == "equipe" and e["compteurs"]["a_verifier"] == 2, e["compteurs"]
        code, j = emp.json("GET", "/api/journee")
        assert code == 200 and j["nb_a_verifier"] == 2, j
        a1, a2 = [emp.json("GET", f"/api/verification/{i}")[1] for i in emp.json("GET", "/api/verification")[1]["ids"]]
        assert a1["photo_face"] and a1["images_article"] and a1["prix"] == 14.9, a1
        assert "journal" not in j and j["niches"].get("sans_cle"), "l'employée ne voit pas le journal d'Ethan"
        ok("L'employée a 2 annonces à vérifier, avec photos du site et photos créées côte à côte")

        code, r = ethan.json("POST", "/api/publier", {"ids": [a1["id"]]})
        assert code == 403 or code == 400, (code, r)
        assert "vérifiée" in r["erreur"], r
        ok("Une annonce non vérifiée ne part pas sur Vinted : " + r["erreur"])

        code, r = emp.json("POST", f"/api/verif/{a1['id']}", {"decision": "photos", "raison": "taille", "note": "le sac est trop grand"})
        assert code == 200, r
        _, a = ethan.json("GET", f"/api/annonces/{a1['id']}")
        assert a["statut"] == "a_photographier" and not a["photo_face"] and "échelle" in a["verif_note"], a
        ok("« Refaire les photos » : photos effacées, correction gardée pour les prochaines photos (" + a["verif_note"] + ")")

        code, r = emp.json("POST", f"/api/verif/{a2['id']}", {"decision": "signaler", "raison": "texte_faux", "note": "ce n'est pas du cuir"})
        assert code == 200, r
        _, j = emp.json("GET", "/api/journee")
        assert j["nb_a_verifier"] == 0 and j["nb_signalees"] == 1 and j["fait"]["controles"] == 2, j
        assert j["fait"]["refaites"] == 1 and j["fait"]["signalees"] == 1, j["fait"]
        ok("« Signaler à Ethan » : l'annonce sort de sa liste et attend Ethan")

        code, j = ethan.json("GET", "/api/journee")
        assert code == 200 and len(j["journal"]) >= 2 and j["signalees"][0]["verif_note"].endswith("cuir"), j
        quoi = [x["quoi"] for x in j["journal"]]
        assert "verif_photos" in quoi and "verif_signalee" in quoi, quoi
        ok("Ethan voit ce qu'elle a fait aujourd'hui (" + ", ".join(quoi) + ") et ce qu'elle lui a signalé")

        code, r = ethan.json("POST", f"/api/verif/{a2['id']}", {"decision": "ok"})
        assert code == 200, r
        _, a = ethan.json("GET", f"/api/annonces/{a2['id']}")
        assert a["verif"] == "ok" and a["statut"] == "prete" and not a["attend_verif"], a
        ok("Ethan corrige puis clique « C'est bon » : " + r["message"])

        code, _ = emp.json("POST", f"/api/verif/{a2['id']}", {"decision": "photos"})
        assert code == 400
        ok("Une correction sans raison est refusée")

        fixe = {"comptes": [{"id": "c1", "nouveaux": 1, "proches": 1}], "verif": "", "note": "Bonjour", "tache": "Ranger le stock"}
        assert emp.json("POST", "/api/journee/objectifs", fixe)[0] == 403
        assert ethan.json("POST", "/api/journee/objectifs", dict(fixe, comptes=[{"id": "c1", "nouveaux": "abc", "proches": 1}]))[0] == 400
        assert ethan.json("POST", "/api/journee/objectifs", fixe)[0] == 200
        _, j = emp.json("GET", "/api/journee")
        o = j["objectifs"]
        assert (o["nouveaux"], o["proches"], o["verif"], o["note"], o["tache"]) == (1, 1, 2, "Bonjour", "Ranger le stock"), o
        assert not j["terminee"]
        ok("Seul Ethan fixe les objectifs, la note et la tâche ; à vérifier = le total (1 nouveau + 1 proche)")

        for n, niche in ((998, ""), (999, "g123")):
            _, r = emp.json("POST", "/api/preparer", {"liens": f"https://fr.shein.com/robe-p-{n}.html"})
            code, r = emp.json("POST", "/api/lancer", {"liens": [{"id": r["liens"][0]["id"]}], "comptes": ["c1"], "niche": niche})
            assert code == 200, r
        _, r = emp.json("POST", "/api/shein/brouillon", {"titre": "Sac", "lien": "https://fr.shein.com/sac-p-777.html",
                                                         "images": ["https://img.example/s.jpg"], "prix": 5})
        assert emp.json("POST", f"/api/brouillons/{r['id']}/valider", {"comptes": []})[0] == 400
        code, v = emp.json("POST", f"/api/brouillons/{r['id']}/valider", {"comptes": ["c1"]})
        assert code == 200, v
        _, l = ethan.json("GET", "/api/annonces")
        assert len([x for x in l["annonces"] if x["produit_id"] == r["id"]]) == 1, l
        ok("Aucun compte coché : refusé, le logiciel ne choisit jamais le compte")
        jour = emp.json("GET", "/api/comptes")[1]["comptes"][0]["jour"]
        assert (jour["nouveaux"], jour["fait_nouveaux"], jour["fait_proches"]) == (1, 2, 1), jour
        _, j = emp.json("GET", "/api/journee")
        assert (j["fait"]["nouveaux"], j["objectifs"]["comptes"][0]["fait_nouveaux"], j["fait"]["proches"]) == (1, 2, 1) and not j["terminee"], j["fait"]
        ok("Annonces comptées par compte et par genre (2 nouvelles pour un objectif de 1, et 1 proche d'un best-seller)")

        assert emp.json("POST", "/api/journee/tache", {"faite": True, "texte": "ancienne"})[0] == 400
        assert emp.json("POST", "/api/journee/tache", {"faite": True, "texte": "Ranger le stock"})[0] == 200
        assert emp.json("GET", "/api/journee")[1]["terminee"]
        for _ in range(3):
            emp.json("POST", "/api/journee/tache", {"faite": True, "texte": "Ranger le stock"})
        time.sleep(1)
        _, j = ethan.json("GET", "/api/journee")
        assert [x["quoi"] for x in j["journal"]].count("journee_finie") == 1 and j["objectifs"]["tache_faite_le"], j["journal"]
        ok("Tout est rempli : journée terminée, notée une seule fois")
        assert ethan.json("POST", "/api/journee/objectifs", dict(fixe, tache="Autre chose"))[0] == 200
        assert not emp.json("GET", "/api/journee")[1]["terminee"]
        ok("Nouvelle tâche spéciale : à cocher de nouveau")

        assert emp.json("POST", "/api/journee/mot", {"texte": "Il manque des cartons"})[0] == 200
        assert emp.json("GET", "/api/journee/mots")[0] == 403 and emp.json("GET", "/api/journee")[1]["mot"] == "Il manque des cartons"
        m = ethan.json("GET", "/api/journee/mots")[1]["mots"][0]
        emp.json("POST", "/api/journee/mot", {"texte": "Il manque des cartons et du scotch"})
        ethan.json("POST", "/api/journee/mot-vu", m)
        m = ethan.json("GET", "/api/journee/mots")[1]["mots"][0]
        assert m["texte"].endswith("scotch"), "un mot corrigé après lecture doit rester affiché"
        ethan.json("POST", "/api/journee/mot-vu", m)
        assert ethan.json("GET", "/api/journee")[1]["mots"] == []
        ok("Le mot de l'employée arrive chez Ethan, puis disparaît quand il clique « Vu »")

        code, r = ethan.json("POST", "/api/reglages", {"reglages": {"verification": "0"}})
        assert code == 200, r
        _, e = emp.json("GET", "/api/etat")
        assert e["compteurs"]["a_verifier"] == 0
        ok("Vérification coupée dans Réglages : plus rien n'attend")
    finally:
        p.terminate()
    photos_auto_avec_correction()
    objectif_par_compte()
    print("\nTout est bon ✔")


def photos_auto_avec_correction():
    """Photos refaites par l'API : la correction de l'employée est ajoutée aux 2 prompts, et l'annonce revient
    à vérifier au lieu de partir toute seule (même avec la publication automatique)."""
    code = """
import os, tempfile
os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp()
from vinted_auto import db, atelier, paquet
from vinted_auto.config import IMAGES
IMAGES.mkdir(parents=True, exist_ok=True)
db.init()
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'x', 1, 1, 'ok')")
pid = db.ex("INSERT INTO produits(lien, statut, donnees, cree, maj) VALUES ('l', 'lu', '{}', 0, 0)")
aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, prompt_face, prompt_dos, consigne_photos, cree, maj) "
            "VALUES (?, 'c1', 'a_photographier', 'PF', 'PD', 'TROP GRAND', 0, 0)", (pid,))
vus, publiees = [], []
class Faux:
    generer_image = staticmethod(lambda p, imgs, m: vus.append(p) or b"\\x89PNG" + b"0" * 20)
    prix = staticmethod(lambda m: 0.1)
atelier.moteur_photos = lambda: (Faux, "m")
paquet.contenu = lambda *a, **k: (None, [])
atelier.publier_plusieurs = lambda ids, f=False: publiees.append(ids)
atelier.lancer = lambda fn, *a: fn(*a)
db.set_reglage("publier_auto", "1")
atelier.creer_photos_auto(aid)
a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
assert len(vus) == 2 and all("TROP GRAND" in p for p in vus), vus
assert a["statut"] == "prete" and a["verif"] == "" and not publiees, (a["statut"], publiees)
"""
    import subprocess
    r = subprocess.run([sys.executable, "-c", code], cwd=str(RACINE), capture_output=True, text=True,
                       env=dict(os.environ, PYTHONUTF8="1"))
    assert r.returncode == 0, r.stderr
    ok("Photos refaites par l'API avec la correction, puis retour en vérification (pas de publication toute seule)")


def objectif_par_compte():
    """Deux nombres par compte ; un compte en chauffage est limité ; on sait où il manque quel genre d'article."""
    code = """
import os, tempfile, time
os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp()
from vinted_auto import db, atelier, equipe
db.init()
now = time.time()
for i in ("a", "b", "c", "d"):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", (i, i, "pause" if i == "d" else "ok"))
db.ex("UPDATE comptes SET chauffage = 1, chauffage_debut = ?, chauffage_par_jour = 5 WHERE id = 'c'", (now,))
nombres = lambda: [(c["nouveaux"], c["proches"]) for c in equipe.objectifs()["comptes"]]
assert nombres() == [(9, 0), (9, 0), (0, 5)], "rien de fixé : anciens totaux répartis, compte neuf = proches : %s" % nombres()
def fixer(i, n, p):
    db.ex("UPDATE comptes SET objectif_nouveaux = ?, objectif_proches = ? WHERE id = ?", (n, p, i))
fixer("a", 2, 1); fixer("b", 1, 0); fixer("c", 4, 3)
o = equipe.objectifs()
assert nombres() == [(2, 1), (1, 0), (2, 3)] and (o["nouveaux"], o["proches"], o["verif"]) == (5, 4, 9), o
db.ex("UPDATE comptes SET chauffage = 0 WHERE id = 'c'")
assert nombres()[2] == (4, 3), "chauffage fini : tout ce qu'Ethan a fixé"
fixer("c", 0, 2)
db._local.qui = ("equipe", 0)
def ajouter(compte, niche=""):
    p = db.ex("INSERT INTO produits(lien, statut, ajoute_par, niche_de, cree, maj) VALUES ('l', 'lu', 'equipe', ?, ?, ?)", (niche, now, now))
    db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, ?, 'prete', ?, ?)", (p, compte, now, now))
for c in ("a", "a", "a", "a"):
    ajouter(c)
ajouter("a", "g1")
f = equipe.fait_aujourdhui(equipe.debut_jour())
assert (f["nouveaux"], f["proches"]) == (2, 1), "4 nouveaux sur « a » ne compensent pas « b » qui est vide : %s" % f
assert equipe.besoins(False) == {"a": 1, "b": 0, "c": 2} and equipe.besoins(True) == {"a": 1, "b": 2, "c": 0}
db.ex("UPDATE produits SET ajoute_par = 'admin'")
assert equipe.fait_aujourdhui(equipe.debut_jour())["nouveaux"] == 2, "les ajouts d'Ethan avancent aussi l'objectif du compte"
db.ex("UPDATE produits SET cree = 0")
assert equipe.fait_aujourdhui(equipe.debut_jour())["nouveaux"] == 0
"""
    r = subprocess.run([sys.executable, "-c", code], cwd=str(RACINE), capture_output=True, text=True,
                       env=dict(os.environ, PYTHONUTF8="1"))
    assert r.returncode == 0, r.stderr
    ok("Objectifs par compte : nouveaux et proches séparés, chauffage plafonné, ajouts d'Ethan comptés")


if __name__ == "__main__":
    main()
