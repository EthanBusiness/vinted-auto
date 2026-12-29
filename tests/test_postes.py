"""Portable + mini PC : qui prend quelle tâche. Lancement : python tests/test_postes.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vinted_auto import atelier, avis, db, postes  # noqa: E402

db.init()
n = 0


def ok(m):
    global n
    n += 1
    print(f"  ✔ {n}. {m}")


def vu(pc, il_y_a):
    postes.VUS[pc] = time.time() - il_y_a


def fiche(pc):
    return db.ex("INSERT INTO produits(lien, statut, pc, cree, maj) VALUES ('https://fr.shein.com/a-p-1.html', 'lecture', ?, 1, 1)", (pc,))


assert postes.auto("") and postes.auto("portable") and postes.fiche_pour("", "") and postes.avis_pour("", "portable")
assert postes.propre("AB-c'1;") == "abc1" and postes.propre(None) == ""
ok("Aucun PC choisi : comme avant, le premier Chrome prend le travail")

try:
    postes.choisir("", True)
    raise SystemExit("PC sans extension 3.13 accepté")
except ValueError:
    pass
postes.passage("mini")
postes.passage("portable")
postes.choisir("mini", True)
assert postes.auto("mini") and not postes.auto("portable") and not postes.auto("")
assert postes.etat("mini")["ici"] and postes.etat("portable")["choisi"] and not postes.etat("portable")["ici"]
ok("Mini PC choisi et allumé : lui seul fait les tâches automatiques")

vu("mini", 700)
assert postes.auto("portable") and postes.auto("mini")
vu("mini", 300)
assert not postes.auto("portable")
ok("Mini PC muet depuis 10 minutes : le portable prend le relais")

vu("mini", 0)
a, b = fiche("portable"), fiche("")
assert [p["id"] for p in atelier.produits_a_lire("mini")] == [b] and atelier.lecture_ailleurs("mini") and not atelier.lecture_ailleurs("portable")
assert [p["id"] for p in atelier.produits_a_lire("portable")] == [a] and atelier.produits_a_lire("mini") == []
ok("Une fiche va au PC qui l'a lancée, une seule fois ; sans PC connu, au mini PC")

c = fiche("portable")
vu("portable", 200)
assert [p["id"] for p in atelier.produits_a_lire("mini")] == [c] and not atelier.lecture_ailleurs("mini")
ok("Portable éteint : le mini PC finit la fiche")

db._local.pc = "portable"
db.maj("produits", a, statut="erreur")
db.maj("produits", a, statut="lecture")
db.maj("produits", b, statut="lu")
assert db.q1("SELECT pc FROM produits WHERE id = ?", (a,))["pc"] == "portable" and db.q1("SELECT pc FROM produits WHERE id = ?", (b,))["pc"] == ""
db._local.pc = None

db.ex("INSERT INTO avis_shein(goods_id, lien, etat, quand, pc) VALUES ('9', 'https://fr.shein.com/a-p-9.html', 'attente', ?, 'portable')", (time.time() - 200,))
assert avis.a_lire("3.13.0", "mini") == [] and avis.a_lire("3.12.0", "") == []
f = {"goods_id": "9", "lien": "https://fr.shein.com/a-p-9.html"}
assert "ouvre Chrome dessus" in next(iter(avis.pour_fiche(f)["lectures"].values()))["message"]
assert len(avis.a_lire("3.13.0", "portable")) == 1
ok("Photos d'avis : toujours sur le PC qui les a demandées, et la page dit qu'elles l'attendent")

postes.VUS.clear()
postes.DEMARRAGE = time.time()
assert not postes.auto("portable") and not postes.fiche_pour("portable", "mini")
ok("Site redémarré : chacun garde son rôle le temps de repasser")

postes.choisir("portable", False)
assert postes.etat("mini")["ici"]
postes.choisir("mini", False)
assert postes.auto("portable") and not postes.etat("mini")["choisi"]
ok("Le choix s'annule, seulement depuis le PC choisi")
print("\nTout est bon.")
