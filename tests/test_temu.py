"""Temu côté site : adresses, noms longs, liens courts, variante et doublons des annonces en ligne.

Lancement : python tests/test_temu.py   (le parcours complet, avec l'extension, est dans test_temu.js)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
os.environ.update({"VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-temu-"), "ANTHROPIC_API_KEY": "", "NO_PROXY": "*"})

from vinted_auto import atelier, db, modifier  # noqa: E402

atelier.lancer = lambda *a: None
db.init()
n = 0


def ok(msg):
    global n
    n += 1
    print(f"  ✔ {n}. {msg}")


GID = "601099512345678"
FR = f"https://www.temu.com/fr/x-g-{GID}.html"
for lien in (f"https://www.temu.com/us-fr/x-g-{GID}.html?a=b", f"https://www.temu.com/x-g-{GID}.html", f"https://temu.com/fr/x-g-{GID}.html#z"):
    assert atelier.lien_propre(lien) == FR, atelier.lien_propre(lien)
assert atelier.lien_propre(FR + "?sku_id=5&x=1") == FR + "?sku_id=5"
assert atelier.goods_id_de(atelier.lien_propre(f"https://www.temu.com/goods.html?z=1&goods_id={GID}")) == GID
ok("Lien d'un autre pays, sans pays ou partagé : la fiche française, le numéro et la variante gardés")

V = lambda nom, **k: dict({"nom": nom, "prix": "8 €", "stock": 3, "id": nom[-1]}, **k)
f = {"lien": FR, "goods_id": GID, "sku": GID, "titre": "Veste", "images": ["https://img.kwcdn.com/a.jpg"], "tailles": [{"taille": "M"}, {"taille": "L"}]}
long = "Multicolore, 8 modes d'éclairage, télécommande comprise / Lot de "
assert [v["nom"] for v in atelier.nettoyer_fiche(dict(f, variantes=[V(long + "2"), V(long + "3")]))["variantes"]] == [long + "2", long + "3"]
assert len(atelier.nettoyer_fiche(dict(f, variantes=[V(f"C{i} / M") for i in range(90)]))["variantes"]) == 90
ok("Noms longs et nombreuses variantes : aucune n'est perdue")

pid = db.ex("INSERT INTO produits(lien, goods_id, statut, cree, maj) VALUES ('https://share.temu.com/abc', '', 'lecture', 0, 0)")
atelier.recevoir_fiche(pid, dict(f, variantes=[V("Kaki / M"), V("Kaki / L")]))
p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
assert (p["lien"], p["goods_id"], atelier.sku_de(p)) == (FR, GID, "TEMU-" + GID)
ok("Lien court de l'appli : remplacé par celui de la fiche, donc les doublons sont reconnus")
fiche = json.loads(p["donnees"])
assert atelier.taille_de_variante(fiche, "Kaki / M") == "M"
ok("« Kaki / M » : la taille de l'annonce est M")

fiche["variante_choisie"] = "Kaki / M"
db.maj("produits", pid, donnees=fiche)
ligne = lambda **k: dict({"id": "9", "avant": [], "compte_id": "c", "compte": "ines", "lien": "", "sku": "", "titre": "Veste"}, **k)
ls = [ligne(sku="TEMU-" + GID), ligne(lien=FR), ligne(sku="SHEIN-" + GID), ligne()]
modifier._reconnaitre(ls)
assert [l["variante"] for l in ls] == ["Kaki / M", "Kaki / M", "", ""] and atelier.goods_id_de(ls[0]["lien"]) == GID and not ls[3]["lien"], ls
ok("Annonce en ligne : lien et variante Temu retrouvés par SKU ou par lien, jamais par le titre")
print("\nTout est bon.")
