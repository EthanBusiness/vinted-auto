"""Tailles Vinted : la taille envoyée doit TOUJOURS être une option du formulaire Vinted de la catégorie.
Cas réels du 2026-12-19 (bonnets « Noir », bagues, coussins « 30*50 », rideaux, chaussons « EUR36-37 »).

Lancement : python tests/test_tailles.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vinted_auto.vinted import choisir_taille, taille_par_defaut  # noqa: E402


def cat(*titres):
    return {"size_groups": [{"id": 1, "sizes": [{"id": 100 + i, "title": t} for i, t in enumerate(titres)]}]}


CHAPEAUX = cat("XS", "S", "M", "L", "XL", "XXL", "Taille unique", *[str(n) for n in range(52, 66)])
GANTS = cat(*[str(n) for n in range(5, 13)], "Taille unique", "XS", "S", "M", "L", "XL")
BAGUES = cat("14,1 mm", "14,9 mm", "15,7 mm", "16,5 mm", "17,3 mm", "18,1 mm", "18,9 mm", "19,8 mm", "20,6 mm",
             "21,4 mm", "22,2 mm", "22,6 mm", "Ajustable")
COUSSINS = cat("30 x 50 cm", "35 x 50 cm", "40 x 40 cm", "40 x 60 cm", "45 x 45 cm", "50 x 50 cm", "60 x 60 cm",
               "65 x 65 cm", "Autre")
VOILAGES = cat("Jusqu'à 149 cm", "150 cm - 199 cm", "200 cm - 249 cm", "250 cm - 299 cm", "300 cm et plus")
CHAUSSONS = cat(*[str(n) for n in range(34, 47)], "Taille unique", "Autre")
ROBES = cat("XS / 34 / 6", "S / 36 / 8", "M / 38 / 10", "L / 40 / 12", "XL / 42 / 14")


def titre(r):
    return r[1] if r and r[0] else None


def taille(t, details, famille="bijou_accessoire", mesures=""):
    r = choisir_taille(t, details, mesures)
    if not r[0]:
        r = taille_par_defaut(details, famille, mesures)
    return titre(r)


CAS = [
    ("Noir", CHAPEAUX, "bijou_accessoire", "", "Taille unique"),
    ("noir", CHAPEAUX, "bijou_accessoire", "", "Taille unique"),
    ("Iron Mark - Blanc", CHAPEAUX, "bijou_accessoire", "", "Taille unique"),
    ("Noir 1 pièces", CHAPEAUX, "bijou_accessoire", "", "Taille unique"),
    ("", GANTS, "bijou_accessoire", "", "Taille unique"),
    ("Taille Unique", BAGUES, "bijou_accessoire", "", "Ajustable"),
    ("Size 11 Open Ring", BAGUES, "bijou_accessoire", "", "Ajustable"),
    ("Size 11", BAGUES, "bijou_accessoire", "", "20,6 mm"),
    ("Size 7", BAGUES, "bijou_accessoire", "", "17,3 mm"),
    ("30*50", COUSSINS, "maison_deco", "", "30 x 50 cm"),
    ("45*45", COUSSINS, "maison_deco", "", "45 x 45 cm"),
    ("50x50cm", COUSSINS, "maison_deco", "", "50 x 50 cm"),
    ("Bleu", COUSSINS, "maison_deco", "", "Autre"),
    ("Taille Unique", VOILAGES, "maison_deco", "Largeur : 140 cm, Longueur : 245 cm", "200 cm - 249 cm"),
    ("140*260cm", VOILAGES, "maison_deco", "", "250 cm - 299 cm"),
    ("Taille Unique", VOILAGES, "maison_deco", "", None),          # rien de sûr : à choisir, jamais au hasard
    ("EUR36-37", CHAUSSONS, "chaussures", "", "36"),
    ("CN46-47", CHAUSSONS, "chaussures", "", "45"),
    ("38", CHAUSSONS, "chaussures", "", "38"),
    ("M", ROBES, "vetement", "", "M / 38 / 10"),
    ("36 (S)", ROBES, "vetement", "", "S / 36 / 8"),
]

ko = 0
for t, d, fam, mes, attendu in CAS:
    obtenu = taille(t, d, fam, mes)
    ok = obtenu == attendu
    ko += not ok
    print(("  ✔ " if ok else "  ✘ ") + f"{t!r:24} -> {obtenu!r}" + ("" if ok else f" (attendu {attendu!r})"))
# Vêtement avec de vraies tailles : jamais de taille inventée
assert taille_par_defaut(ROBES, "vetement") == (None, "")
print("\n  TOUT EST OK" if not ko else f"\n  {ko} ÉCHEC(S)")
sys.exit(1 if ko else 0)
