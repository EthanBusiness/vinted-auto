"""Prix de vente : Ethan doit toucher au moins 3 × le prix d'achat APRÈS la négociation de Scalency.
Réglages Scalency lus le 2026-12-20 (7 comptes actifs) : offres acceptées jusqu'à -20 %,
offre aux likes -5 € (jamais sous 10 €).

Lancement : python tests/test_prix.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vinted_auto.vinted import detail_prix, prix_vente  # noqa: E402


def pire_cas(prix, remise_pct=20, likes=5, plancher=10):
    """Ce qu'Ethan touche au pire : offre acceptée à la remise max, ou offre aux likes."""
    offre_likes = max(prix - likes, plancher) if likes and prix > plancher else prix
    return min(prix * (1 - remise_pct / 100), offre_likes)


def test_exemples():
    assert prix_vente(10, {}) == 37.9, prix_vente(10, {})      # 30 / 0,80 = 37,50 -> 37,90
    assert prix_vente(5, {}) == 20.9, prix_vente(5, {})        # 15 + 5 € (offre aux likes) = 20 -> 20,90
    assert prix_vente(3, {}) == 11.9, prix_vente(3, {})        # 9 / 0,80 = 11,25 ; le plancher de 10 € couvre les likes
    assert prix_vente(0, {}) == 6.9                             # pas de prix d'achat : prix minimum


def test_toujours_x3_apres_negociation():
    for centimes in range(1, 20001):
        achat = centimes / 100
        prix = prix_vente(achat, {})
        assert round(prix * 100) % 100 == 90, (achat, prix)
        assert pire_cas(prix) + 1e-9 >= round(achat * 3, 2), (achat, prix, pire_cas(prix))


def test_reglages_modifiables():
    r = {"prix_coef": "3", "prix_remise_max": "10", "prix_offre_likes": "0", "prix_offre_likes_plancher": "0", "prix_min": "6"}
    for centimes in range(100, 10001, 7):
        achat = centimes / 100
        prix = prix_vente(achat, r)
        assert pire_cas(prix, 10, 0, 0) + 1e-9 >= round(achat * 3, 2), (achat, prix)
    assert prix_vente(10, r) == 34.9                           # 30 / 0,90 = 33,33 -> 34,90 (préférence 4,90 / 9,90)
    d = detail_prix(10, {"prix_coef": "2,5"})
    assert d["objectif"] == 25 and d["pire"] >= 25, d


if __name__ == "__main__":
    for nom, f in list(globals().items()):
        if nom.startswith("test_"):
            f()
            print("ok", nom)
