"""Photos générées : l'IA sait quelle image est l'article, la photo 3 repart de la photo 1 (même objet tourné),
n'invente pas un dos jamais vu, et finit toujours par comparer l'article aux photos. Lancer : python tests/test_fidelite.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vinted_auto import atelier, db, paquet  # noqa: E402
from vinted_auto.config import IMAGES  # noqa: E402

IMAGES.mkdir(parents=True, exist_ok=True)
db.init()
scene = {"scene_fichier": "s.jpg", "scene_description": "une femme dans son salon"}
CAS = {"vetement": "femme_du_compte", "chaussures": "femme_du_compte", "sac": "femme_du_compte",
       "bijou_accessoire": "femme_du_compte", "deco": "objet_seul", "autre": "autre_personne"}
for famille, presentation in CAS.items():
    for compte in (scene, {}):
        analyse = {"famille": famille, "presentation": presentation, "type_article": "Article", "fond_compte": True,
                   "description_visuelle": "un article", "porteur": "un homme"}
        for vue, prompt in zip(("face", "dos"), atelier.construire_prompts(analyse, {"titre": "x"}, compte, 3)):
            roles = (["logement"] if vue == "face" else []) + ["article"] * 3 + ([] if vue == "face" else ["photo1"])
            final = atelier.prompt_api(prompt + "\n\n" + atelier.CONTROLE_FINAL, roles, "\nCORRECTION : couleur")
            assert "n'importe quel ordre" not in final, (famille, vue)
            assert final.count(atelier.CONTROLE_FINAL) == 1 and final.endswith(atelier.CONTROLE_FINAL)
            assert ("IMAGES 2 à 4 : L'ARTICLE" if vue == "face" else "IMAGES 1 à 3 : L'ARTICLE") in final
            assert "CORRECTION : couleur" in final and "RIEN D'INVENTÉ" in final
            assert "ce n'est pas un montage" in final and "ne ternit pas" not in final
            assert len(final) < 32000, len(final)          # limite d'OpenAI : la fin serait coupée
            if vue == "dos":
                assert "IMAGE 4 : la 1re photo" in final
                if famille != "bijou_accessoire":
                    assert ("C'EST LE MÊME OBJET" in final or "LE MÊME OBJET : mêmes meubles" in final) and "servent à VÉRIFIER" in final
                assert "déduis le dos" not in final
print("  ✔ 1. Chaque image a son numéro et son rôle, contrôle final en dernier, pour tous les types d'articles")

# Vraie chaîne : la photo 3 reçoit les photos de l'article puis la photo 1, avec les bons numéros
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'x', 1, 1, 'ok')")
U = ["https://img.ltwebstatic.com/a.jpg", "https://img.ltwebstatic.com/b.jpg"]
pid = db.ex("INSERT INTO produits(lien, statut, donnees, analyse, cree, maj) VALUES ('l', 'lu', ?, ?, 0, 0)",
            (json.dumps({"titre": "Robe", "images": U, "photos_choisies": U}),
             json.dumps({"famille": "vetement", "presentation": "femme_du_compte", "description_visuelle": "robe"})))
aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (?, 'c1', 'a_photographier', 0, 0)", (pid,))
atelier.refaire_prompts(aid)
a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
assert a["prompt_face"].endswith(atelier.CONTROLE_FINAL) and a["prompt_dos"].endswith(atelier.CONTROLE_FINAL)
JPG = b"\xff\xd8" + b"0" * 600
paquet._image_shein = lambda u: JPG + u[-5:].encode()
(IMAGES / "s.jpg").write_bytes(JPG + b"scene")
db.ex("UPDATE comptes SET scene_fichier = 's.jpg'")
vus = []


class Faux:
    generer_image = staticmethod(lambda p, imgs, m: vus.append((p, imgs)) or b"\x89PNG" + b"0" * 20)
    prix = staticmethod(lambda m: 0.1)


atelier.moteur_photos = lambda: (Faux, "m")
atelier.lancer = lambda fn, *x: None
atelier.creer_photos_auto(aid)
(p1, i1), (p3, i3) = vus
assert [o[-5:] for o, _ in i1] == [b"scene", b"a.jpg", b"b.jpg"] and "IMAGE 1 : le logement" in p1 and "IMAGES 2 à 3 : L'ARTICLE" in p1
assert len(i3) == 3 and i3[2][0].startswith(b"\x89PNG") and "IMAGES 1 à 2 : L'ARTICLE" in p3 and "IMAGE 3 : la 1re photo" in p3
print("  ✔ 2. Les numéros correspondent aux images vraiment envoyées (photo 1 et photo 3)")
print("  TOUT EST OK")
