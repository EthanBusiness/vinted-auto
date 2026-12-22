"""Description : la variante d'un objet est écrite naturellement (« S+M+L » -> « petit, moyen et grand »),
seulement pour la variante pour laquelle l'IA l'a écrite. Aucune requête réseau.

Lancement : python tests/test_taille_lisible.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp(prefix="va-taille-")

from vinted_auto import atelier, db  # noqa: E402


def annonce(variante, lisible, pour, famille="objet"):
    fiche = {"titre": "Bougeoirs", "lien": "https://fr.shein.com/x-p-1.html",
             "variantes": [{"nom": "S+M+L", "prix": 4.2}, {"nom": "S", "prix": 2.1}], "taille_choisie": variante}
    analyse = {"famille": famille, "taille_lisible": lisible, "taille_lisible_pour": pour}
    pid = db.ex("INSERT INTO produits(lien, statut, donnees, analyse, type_produit, cree, maj) "
                "VALUES (?, 'lu', ?, ?, 'objet', 0, 0)", (fiche["lien"], json.dumps(fiche), json.dumps(analyse)))
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, titre, titre_base, corps, description, prix, "
                "cree, maj) VALUES (?, 'c1', 'a_photographier', 'Bougeoirs', 'Bougeoirs', ?, '', 14.9, 0, 0)",
                (pid, "Trois jolis bougeoirs.\n#deco #bougie"))
    atelier.appliquer_taille(aid, variante, {})
    return db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))


def main():
    db.init()
    a = annonce("S+M+L", "Contenu : 3 bougeoirs, un petit, un moyen et un grand", "S+M+L")
    assert "un petit, un moyen et un grand" in a["description"] and "S+M+L" not in a["description"], a["description"]
    assert a["taille"] == "S+M+L"                          # la taille envoyée à Vinted ne change pas
    assert a["description"].rstrip().endswith("#deco #bougie")
    b = annonce("S", "Contenu : 3 bougeoirs, un petit, un moyen et un grand", "S+M+L")
    assert "3 bougeoirs" not in b["description"]          # autre variante : on n'utilise pas la phrase d'une autre
    print("Tout est bon ✔")


if __name__ == "__main__":
    main()
