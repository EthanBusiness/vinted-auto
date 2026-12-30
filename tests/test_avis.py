"""Photos des avis Shein : règles de tri côté site (variante, couleur, tailles, extension trop ancienne, IA en panne).

Lancement : python tests/test_avis.py   (avec le Python où « anthropic » est installé ; le parcours complet est dans test_avis.js)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE)]
os.environ.update({"VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-avis-"), "ANTHROPIC_API_KEY": "", "NO_PROXY": "*"})

from vinted_auto import atelier, avis, db, ia, paquet  # noqa: E402

atelier.lancer = lambda fn, *a: fn(*a)
db.init()
n = 0


def ok(msg):
    global n
    n += 1
    print(f"  ✔ {n}. {msg}")


def refuse(fn, *args, mot=""):
    try:
        fn(*args)
    except ValueError as e:
        assert mot in str(e), e
        return
    raise AssertionError("aurait dû être refusé")


def produit(gid, variantes, lien="https://fr.shein.com/x-p-{}.html", **plus):
    lien = lien.format(gid)
    f = dict({"titre": "Article", "goods_id": gid, "lien": lien, "images": ["https://img.ltwebstatic.com/1.jpg"], "variantes": variantes}, **plus)
    pid = db.ex("INSERT INTO produits(lien, goods_id, statut, donnees, cree, maj) VALUES (?, ?, 'lu', ?, 0, 0)", (lien, gid, json.dumps(f)))
    return pid, f


V = lambda nom, image="", mesures="": {"nom": nom, "prix": 3, "image": image, "images": [], "mesures": mesures}
P = lambda nom, achat, cote=900: {"url": f"https://img.shein.com/{nom}.webp", "achat": achat, "cote": cote}
paquet._image_shein = lambda u: b"\xff\xd8\xff\xe0" + u.encode() + b"0" * 900
vus = []


def faux_tri(reference, images, *a):
    vus.append((reference, images, a))
    return {i: (b"flou" not in x[0], "floue" if b"flou" in x[0] else "") for i, x in enumerate(images)}


ia.trier_photos_avis = faux_tri
noms = lambda l: [p["url"].rsplit("/", 1)[1][:-5] for p in l]

# ---- la même variante
pid, f = produit("1", [V("A", "https://i/a.jpg"), V("B", "https://i/b.jpg")])
refuse(avis.demander, pid, "", mot="variante")
avis.demander(pid, "A")
assert avis.a_lire("3.10.0") == [] and avis.a_lire("") == []
job = avis.a_lire("3.11.0")
assert len(job) == 1 and job[0]["noms"] == ["A"] and avis.a_lire("3.11.0") == []
ok("Variante obligatoire ; seule une extension 3.11 reçoit la recherche, et une seule fois")
avis.recevoir(job[0]["avis"], {"photos": [P("a", "Couleur: Doré, Taille: A"), P("b", "Couleur: Doré, Taille: B"), P("aflou", "Taille: A"),
                                          P("mini", "Taille: A", 120), P("sans", ""), {"url": "http://169.254.169.254/x.jpg", "achat": "Taille: A"},
                                          {"url": "https://shein.com.pirate.net/x.jpg", "achat": "Taille: A"}, "rien"]})
l = avis.pour_fiche(f)["lectures"]["A"]
assert l["etat"] == "fini" and noms(l["memes"]) == ["a", "aflou", "mini"] and noms(l["autres"]) == ["b", "sans"], l
assert [p["bonne"] for p in l["memes"]] == [True, False, False] and len(vus[-1][1]) == 2
ok("Même variante retenue, le reste à part ; floue et trop petite écartées ; adresses hors Shein refusées")
assert atelier.photos_valides(f, ["https://img.shein.com/a.webp", "https://img.shein.com/z.webp"]) == ["https://img.shein.com/a.webp"]
ok("Une photo d'avis trouvée peut être choisie, une inconnue non")
avis.demander(pid, "A")
avis.recevoir(avis.a_lire("3.11.0")[0]["avis"], {"erreur": "Shein ne répond pas"})
l = avis.pour_fiche(f)["lectures"]["A"]
assert l["etat"] == "erreur" and noms(l["memes"]) == ["a", "aflou", "mini"]
ok("Une nouvelle recherche ratée ne fait pas perdre les photos déjà trouvées")

# ---- couleur, tailles, sans variante
couleurs = [{"nom": "Noir", "lien": "https://x", "goods_id": "2"}, {"nom": "Rouge", "lien": "https://y", "goods_id": "3"}]
pid, f = produit("2", [V("S"), V("M"), V("XL")], couleur="Noir", couleurs_dispo=couleurs)
avis.demander(pid, "M")
job = avis.a_lire("3.11.0")[0]
assert job["noms"] == []
avis.recevoir(job["avis"], {"photos": [P("n1", "Couleur: Noir, Taille: S"), P("n2", "Couleur: Noir, Taille: M"), P("r", "Couleur: Rouge, Taille: M")]})
l = avis.pour_fiche(f)
assert l["cles"] == {"S": "", "M": "", "XL": ""} and noms(l["lectures"][""]["memes"]) == ["n1", "n2"] and noms(l["lectures"][""]["autres"]) == ["r"]
ok("Vêtement : toutes les tailles de la même couleur, jamais une autre couleur")
assert avis.cle({"variantes": [V("S", mesures="Longueur : 20 cm"), V("L", mesures="Longueur : 40 cm")]}, "S") == "S"
assert avis.cle({"variantes": [V("1 pièce"), V("2 pièces")]}, "1 pièce") == "1 pièce"
ok("S / L d'un objet (dimensions différentes) et nombre de pièces : la variante exacte")
pid, f = produit("4", [])
avis.demander(pid, "")
avis.recevoir(avis.a_lire("3.12.0")[0]["avis"], {"photos": [P("x", "Couleur: Or")]})
assert noms(avis.pour_fiche(f)["lectures"][""]["memes"]) == ["x"]
ok("Pas de variante : tous les avis")

# ---- pannes
ia.trier_photos_avis = lambda *a: (_ for _ in ()).throw(ia.ErreurIA("plus de crédit"))
pid, f = produit("5", [])
avis.demander(pid, "")
i = avis.a_lire("3.11.0")[0]["avis"]
avis.recevoir(i, {"verification": True})
assert avis.pour_fiche(f)["lectures"][""]["etat"] == "verification"
avis.recevoir(i, {"reprise": True})
avis.recevoir(i, {"photos": [P("x", "")]})
l = avis.pour_fiche(f)["lectures"][""]
assert l["etat"] == "fini" and "plus de crédit" in l["message"] and l["memes"][0]["bonne"] is None
ok("IA en panne : photos proposées quand même, marquées « pas vérifiée »")
pid, f = produit("6", [])
avis.demander(pid, "")
avis.recevoir(avis.a_lire("3.11.0")[0]["avis"], {"photos": []})
assert "Aucune photo" in avis.pour_fiche(f)["lectures"][""]["message"]
pid, f = produit("7", [], lien="https://www.temu.com/x-g-{}.html")
avis.demander(pid, "")
assert avis.a_lire("3.13.0") == [] and "3.14" not in str(avis.a_lire("3.14.0")) and avis.pour_fiche(f)["boutique"] == "Temu"
ok("Aucun avis avec photo : c'est dit ; Temu : seulement avec l'extension 3.14")

# ---- Temu : couleur et taille dans la même variante
ia.trier_photos_avis = faux_tri
T = lambda nom, achat: dict(P(nom, achat), url=f"https://img.kwcdn.com/{nom}.webp")
pid, f = produit("601099512345678", [V("Noir / M", "https://i/n.jpg"), V("Noir / L", "https://i/n.jpg"), V("Rouge / M", "https://i/r.jpg")], lien="https://www.temu.com/fr/x-g-{}.html")
avis.demander(pid, "Noir / M")
assert avis.a_lire("3.13.0") == []
job = avis.a_lire("3.14.0")[0]
assert job["noms"] == ["Noir"] and avis.pour_fiche(f)["cles"] == {"Noir / M": "Noir", "Noir / L": "Noir", "Rouge / M": "Rouge"}
avis.recevoir(job["avis"], {"photos": [T("n1", "Couleur: Noir, Taille: L"), T("n2", "Couleur: Noir, Taille: M"), T("r", "Couleur: Rouge, Taille: M"),
                                       P("shein", "Couleur: Noir"), {"url": "https://kwcdn.com.pirate.net/x.jpg", "achat": "Couleur: Noir"}]})
l = avis.pour_fiche(f)["lectures"]["Noir"]
assert noms(l["memes"]) == ["n1", "n2"] and noms(l["autres"]) == ["r"], l
assert "« Noir »" in vus[-1][2][1] and "€" not in vus[-1][2][1] and vus[-1][2][2] == ["Rouge"], vus[-1][2]
ok("Temu : toutes les tailles de la même couleur, jamais une autre ; adresses hors Temu refusées")
print("\nTout est bon.")
