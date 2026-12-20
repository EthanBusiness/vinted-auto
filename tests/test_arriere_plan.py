"""Ajout en masse qui tourne en arrière-plan : comptes choisis tout seuls, variante choisie toute seule,
photos API reprises après un redémarrage, voyant du lecteur Shein.

Lancement : python tests/test_arriere_plan.py   (aucune requête vers Scalency, Shein ou l'IA)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
os.environ["VINTED_AUTO_DONNEES"] = tempfile.mkdtemp(prefix="va-arriere-plan-")

from vinted_auto import atelier, db  # noqa: E402

etape = 0


def ok(msg):
    global etape
    etape += 1
    print(f"  ✔ {etape}. {msg}")


LANCES = []
atelier.lancer = lambda fn, *args: LANCES.append((fn.__name__, args))    # rien ne part vraiment (ni IA, ni photos)


def fiche(variantes, gid="123"):
    return {"titre": "Robe", "lien": f"https://fr.shein.com/robe-p-{gid}.html", "goods_id": gid,
            "images": ["https://img.example/1.jpg"], "prix": "9,99", "variantes": variantes}


def main():
    db.init()
    # --- variante choisie toute seule
    v = lambda nom, prix=9.99, stock=5: {"nom": nom, "prix": prix, "stock": stock}
    assert atelier.choix_variante_auto({"variantes": [v("S"), v("M"), v("L")]}) == "M"
    assert atelier.choix_variante_auto({"variantes": [v("S"), v("M", stock=0), v("L")]}) == "S"
    assert atelier.choix_variante_auto({"variantes": [v("Noir M"), v("Noir L"), v("Blanc M")]}) == "Noir M"
    assert atelier.choix_variante_auto({"variantes": [v("1 niveau", 8), v("3 niveaux", 20)]}) == "1 niveau"
    assert atelier.choix_variante_auto({"variantes": [v("A", stock=0), v("B")]}) == "B"
    ok("Variante choisie toute seule : taille M si possible, sinon la 1re en stock")

    # --- comptes choisis tout seuls, répartis sur les moins chargés
    for i, statut in enumerate(["ok", "ok", "ok", "ok", "bloque", "pause"]):
        db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", (f"c{i}", f"compte{i}", statut))
    # c0 a déjà beaucoup d'annonces en cours
    for _ in range(5):
        db.ex("INSERT INTO annonces(produit_id, compte_id, statut, cree, maj) VALUES (0, 'c0', 'prete', ?, ?)", (time.time(), time.time()))
    liens = "\n".join(f"https://fr.shein.com/robe-p-{n}.html" for n in (101, 102, 103))
    ids = atelier.importer(liens, [], nb_comptes=2, variante_auto=True)
    assert len(ids) == 3 and all(p["comptes"] == 2 for p in ids), ids
    par_compte = {}
    for a in db.q("SELECT compte_id FROM annonces WHERE produit_id IN (?, ?, ?)", tuple(p["id"] for p in ids)):
        par_compte[a["compte_id"]] = par_compte.get(a["compte_id"], 0) + 1
    assert set(par_compte) <= {"c0", "c1", "c2", "c3"}, par_compte     # jamais un compte bloqué ou en pause
    assert par_compte.get("c0", 0) == 0, par_compte                     # le plus chargé passe en dernier
    assert sorted(par_compte.values()) == [2, 2, 2], par_compte          # 6 annonces réparties sur c1, c2, c3
    ok(f"3 liens × 2 comptes : répartis sur les moins chargés {par_compte}, comptes bloqués / en pause exclus")

    ignores = []
    ids2 = atelier.importer("https://fr.shein.com/robe-p-101.html M\nhttps://fr.shein.com/robe-p-104.html", [],
                            nb_comptes=4, ignores=ignores)
    deja = {a["compte_id"] for a in db.q("SELECT compte_id FROM annonces WHERE produit_id = ?", (ids[0]["id"],))}
    nouveaux = {a["compte_id"] for a in db.q("SELECT compte_id FROM annonces WHERE produit_id = ?", (ids2[0]["id"],))}
    assert not (deja & nouveaux) and len(nouveaux) == 2, (deja, nouveaux)
    assert db.q1("SELECT taille_demandee FROM produits WHERE id = ?", (ids2[0]["id"],))["taille_demandee"] == "M"
    ok("Un produit déjà présent ne revient jamais sur le même compte (il ne restait que 2 comptes libres)")

    atelier.importer("https://fr.shein.com/robe-p-105.html", [], nb_comptes=4, ignores=ignores)
    atelier.importer("https://fr.shein.com/robe-p-105.html\nhttps://fr.shein.com/robe-p-107.html", [], nb_comptes=1,
                     ignores=ignores)
    assert ignores == ["https://fr.shein.com/robe-p-105.html"], ignores
    try:
        atelier.importer("https://fr.shein.com/robe-p-105.html", [], nb_comptes=1)
        raise AssertionError("aurait dû refuser")
    except ValueError as e:
        assert "déjà sur tous les comptes" in str(e)
    ok("Lien déjà sur tous les comptes : ignoré, avec un message clair")

    # --- fiche reçue : la variante ne bloque plus
    pid = ids[0]["id"]
    LANCES.clear()
    atelier.recevoir_fiche(pid, fiche([v("S"), v("M"), v("L")], "101"))
    p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
    assert json.loads(p["donnees"])["variante_choisie"] == "M" and p["variante_auto_faite"] == "M", p["variante_auto_faite"]
    assert {a["statut"] for a in db.q("SELECT statut FROM annonces WHERE produit_id = ?", (pid,))} == {"generation"}
    assert LANCES and LANCES[0][0] == "generer"
    LANCES.clear()
    atelier.recevoir_fiche(pid, fiche([v("S"), v("M"), v("L")], "101"))      # 2e Chrome qui relit la même fiche
    assert not LANCES, LANCES
    # sans la case : l'article attend le choix, comme avant
    ids3 = atelier.importer("https://fr.shein.com/robe-p-106.html", ["c1"])
    atelier.recevoir_fiche(ids3[0]["id"], fiche([v("S"), v("M")], "106"))
    assert {a["statut"] for a in db.q("SELECT statut FROM annonces WHERE produit_id = ?", (ids3[0]["id"],))} == {"variante"}
    ok("Fiche lue : avec la case, taille M prise toute seule et rédaction lancée ; sans la case, attente du choix")

    # --- photos API : reprises après un redémarrage, 3 essais en cas d'échec
    atelier.photos_auto_actives = lambda: True
    aid = db.ex("INSERT INTO annonces(produit_id, compte_id, statut, prompt_face, prompt_dos, cree, maj) "
                "VALUES (?, 'c1', 'a_photographier', 'p', 'p', ?, ?)", (pid, time.time(), time.time()))
    LANCES.clear()
    atelier.programmer_photos(aid)
    assert db.q1("SELECT photos_attente FROM annonces WHERE id = ?", (aid,))["photos_attente"] == 1
    atelier.PHOTOS_EN_COURS.clear()           # = le serveur redémarre en plein travail
    LANCES.clear()
    assert atelier.relancer_photos_en_attente() == 1 and LANCES == [("creer_photos_auto", (aid,))], LANCES
    assert atelier.relancer_photos_en_attente() == 0      # déjà relancée : pas en double
    ok("Photos API coupées par un redémarrage : relancées toutes seules, une seule fois")

    class Panne:
        @staticmethod
        def generer_image(*a, **k):
            raise RuntimeError("Trop de demandes.")

        @staticmethod
        def prix(m):
            return 0.04

    import vinted_auto.paquet as paquet
    paquet.contenu = lambda *a, **k: ("", [])
    atelier.moteur_photos = lambda: (Panne, "faux")
    for essai in (1, 2, 3):
        atelier.creer_photos_auto(aid)
        a = db.q1("SELECT * FROM annonces WHERE id = ?", (aid,))
        if essai < 3:
            assert a["photos_attente"] == 1 and "Nouvel essai" in a["erreur"], a["erreur"]
        else:
            assert a["photos_attente"] == 0 and "à la main" in a["erreur"], a["erreur"]
    ok("Échec passager des photos : 2 nouveaux essais tout seuls, puis message « fais-les à la main »")

    # --- Nouvelle annonce : lien collé + Entrée -> lu -> variante choisie par l'employée -> Lancer
    prep = atelier.preparer_liens("https://fr.shein.com/robe-p-201.html")
    bid = prep[0]["id"]
    assert db.q1("SELECT brouillon, statut FROM produits WHERE id = ?", (bid,)) == {"brouillon": 1, "statut": "lecture"}
    LANCES.clear()
    f201 = fiche([v("S", 9.0), v("M", 12.4), v("L", 12.4)], "201")
    f201["couleurs_dispo"] = [{"nom": "Noir", "lien": "https://fr.shein.com/robe-p-201.html"},
                              {"nom": "Rouge", "lien": "https://fr.shein.com/robe-p-202.html"}]
    atelier.recevoir_fiche(bid, f201)
    e = atelier.etat_liens([bid])[0]
    assert e["statut"] == "lu" and [x["nom"] for x in e["variantes"]] == ["S", "M", "L"] and not e["lance"], e
    assert not LANCES and not db.q("SELECT id FROM annonces WHERE produit_id = ?", (bid,)), "rien ne doit démarrer avant Lancer"
    ok("Lien collé + Entrée : fiche lue, variantes proposées, rien de rédigé tant qu'on n'a pas lancé")

    try:
        atelier.lancer_liens([{"id": bid}], [], nb_comptes=2)
        raise AssertionError("aurait dû demander la variante")
    except ValueError as err:
        assert "Choisis la variante" in str(err) and "Robe" in str(err), err
    assert not db.q("SELECT id FROM annonces WHERE produit_id = ?", (bid,))
    r = atelier.lancer_liens([{"id": bid, "variante": "M"}], [], nb_comptes=2)
    p = db.q1("SELECT * FROM produits WHERE id = ?", (bid,))
    assert r["annonces"] == 2 and p["brouillon"] == 0 and p["taille_demandee"] == "M", (r, dict(p))
    assert json.loads(p["donnees"])["variante_choisie"] == "M" and atelier.prix_achat_produit(p) == 12.4
    assert {a["statut"] for a in db.q("SELECT statut FROM annonces WHERE produit_id = ?", (bid,))} == {"generation"}
    assert LANCES and LANCES[-1][0] == "generer"
    assert atelier.etat_liens([bid])[0]["lance"]
    ok("Lancer sans variante : refusé ; avec la variante M : prix 12,40 € et annonces rédigées sur M, jamais au hasard")

    # Autre couleur (une page Shein par couleur) : la page de cette couleur est relue
    b2 = atelier.preparer_liens("https://fr.shein.com/robe-p-201.html")[0]["id"]
    atelier.recevoir_fiche(b2, f201)
    atelier.changer_couleur_lien(b2, "https://fr.shein.com/robe-p-202.html")
    p2 = db.q1("SELECT * FROM produits WHERE id = ?", (b2,))
    assert p2["statut"] == "lecture" and p2["lien"].endswith("p-202.html") and p2["donnees"] in ("{}", "", None), dict(p2)
    # Pas encore lu au moment de Lancer : les annonces attendent la lecture, puis le choix (pas de choix au hasard)
    atelier.lancer_liens([{"id": b2}], ["c1"])
    assert {a["statut"] for a in db.q("SELECT statut FROM annonces WHERE produit_id = ?", (b2,))} == {"lecture"}
    atelier.recevoir_fiche(b2, fiche([v("S"), v("M")], "202"))
    assert {a["statut"] for a in db.q("SELECT statut FROM annonces WHERE produit_id = ?", (b2,))} == {"variante"}
    b3 = atelier.preparer_liens("https://fr.shein.com/robe-p-203.html")[0]["id"]
    atelier.supprimer_lien(b3)
    assert not db.q1("SELECT id FROM produits WHERE id = ?", (b3,))
    ok("Autre couleur = la page de cette couleur est relue ; lancé avant la lecture = variante à choisir ensuite ; ✕ efface")

    # --- voyant du lecteur Shein
    e = atelier.etat_preparation()
    assert not e["lecteur_actif"] and e["a_lire"] >= 3, e
    assert len(atelier.produits_a_lire()) == 5          # 5 par 5 : pas de lecture en double entre 2 Chrome
    e = atelier.etat_preparation()
    assert e["lecteur_actif"] and e["lecteur_vu_il_y_a"] < 5, e
    db.ex("UPDATE produits SET statut = 'erreur', erreur = 'Shein demande une vérification : résous-la' WHERE id = ?",
          (ids2[1]["id"],))
    assert atelier.etat_preparation()["bloques_shein"] == 1
    ok(f"Voyant : lecteur actif dès qu'une extension passe ; {e['a_lire']} lien(s) à lire ; puzzle Shein signalé")
    print("\nTout est bon.")


if __name__ == "__main__":
    main()
