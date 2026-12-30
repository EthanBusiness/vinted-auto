"""Recherche de produits et choix automatique (variante, photos d'avis comparées à l'annonce) : règles côté site.

Lancement : python tests/test_recherche.py   (le parcours complet avec la vraie extension est dans test_recherche.js)
"""
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE)]
os.environ.update({"VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-rech-"), "ANTHROPIC_API_KEY": "", "NO_PROXY": "*"})

from PIL import Image  # noqa: E402

from vinted_auto import atelier, avis, choix, db, ia, paquet, postes, recherche as R  # noqa: E402

lances, rediges = [], []
atelier.lancer = lambda fn, *a: (lances.append(fn.__name__), fn(*a))
# La vraie base garde la table de l'ancienne « Recherche produits » (v4.32.0), d'une autre forme
db.cx().execute("CREATE TABLE recherches (id INTEGER PRIMARY KEY AUTOINCREMENT, cree REAL, maj REAL, donnees TEXT)")
db.init()
db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES ('c1', 'un', 1, 1, 'ok'), ('c2', 'deux', 1, 1, 'ok')")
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


def image(u):
    if "casse" in u:
        raise RuntimeError("introuvable")
    t = io.BytesIO()
    Image.new("RGB", (900, 1200), "red").save(t, "JPEG")
    return t.getvalue() + u.encode()


paquet._image_shein = image
appels = {"tri": 0, "comparer": []}


def faux_tri(ref, images, titre, texte, autres):
    appels["tri"] += 1
    return {i: (b"flou" not in x[0], "floue" if b"flou" in x[0] else "") for i, x in enumerate(images)}


def faux_comparer(annonce, avis_, titre, texte, autres):
    appels["comparer"].append((len(annonce), len(avis_), texte))
    if "panne" in titre:
        raise ia.ErreurIA("Claude est indisponible")
    faux = "trompeur" in titre
    return {"fidele": not faux, "raison": "écart" if faux else "pareil", "annonce": [0, 1] if faux else [1, 0], "avis": [i for i in (1, 0) if i < len(avis_)]}


vraie_generer = atelier.generer


def faux_generer(pid, ids=None):         # la rédaction elle-même est testée ailleurs
    if choix.pret(pid):
        rediges.append(pid)
        db.ex("UPDATE annonces SET statut = 'a_photographier' WHERE produit_id = ? AND statut = 'generation'", (pid,))


ia.trier_photos_avis, ia.comparer_photos, atelier.generer = faux_tri, faux_comparer, faux_generer
ia.mots_de_recherche = lambda d, prix: ["griffoir chat"]
ia.trier_resultats = lambda d, l: {i for i, t, p in l if "hors sujet" not in t}
S = lambda i: f"https://fr.shein.com/x-p-{i}.html"
T = lambda i: f"https://www.temu.com/fr/x-g-{i}.html"
IMG = {"shein": "https://img.ltwebstatic.com/", "temu": "https://img.kwcdn.com/"}
P = lambda nom, achat="", b="shein", cote=900: {"url": IMG[b] + nom + ".jpg", "achat": achat, "cote": cote}
art = lambda i, b="shein", **k: dict({"goods_id": str(i), "lien": (S if b == "shein" else T)(i), "titre": f"Griffoir {i}", "image": IMG[b] + "v.jpg", "prix": "8.50", "note": "4.8",
                                      "nb_avis": 900, "ventes": None if b == "shein" else 5000}, **k)
V = lambda nom, prix=8.5, stock=5: {"nom": nom, "prix": prix, "stock": stock, "image": IMG["shein"] + f"var-{nom}.jpg", "images": []}
fiche = lambda i, b="shein", **k: dict({"titre": f"Griffoir {i}", "goods_id": str(i), "lien": (S if b == "shein" else T)(i), "prix": "8.50", "images": [IMG[b] + "g1.jpg", IMG[b] + "g2.jpg"], "variantes": []}, **k)
nom = lambda u: u.rsplit("/", 1)[1][:-4]

# ---- critères
c = R.criteres()
assert c["note_min"] == 4.5 and c["ventes_min"] == 1000 and c["boutiques"] == ["shein", "temu"]
refuse(R.criteres, {"note_min": "abc"}, mot="chiffres")
refuse(R.criteres, {"note_min": "nan"}, mot="limites")
refuse(R.criteres, {"boutiques": []}, mot="Coche")
refuse(R.criteres, {"prix_min": 20, "prix_max": 5}, mot="minimum")
ok("Critères : valeurs par défaut, valeurs absurdes refusées")

# ---- recherche
rid = R.lancer("pour chat", {"prix_min": 6, "prix_max": "15", "nombre": 3})
assert [p["lien"] for p in R._r(rid)["pages"]] == ["https://fr.shein.com/pdsearch/griffoir%20chat/", "https://www.temu.com/fr/search_result.html?search_key=griffoir%20chat&filter_items=1%3A1"]
refuse(R.lancer, "autre", {}, mot="déjà en cours")
assert R.criteres()["prix_max"] == 15
assert R.a_lire("3.15.0") is None
j = R.a_lire("3.16.0")
assert j["type"] == "page" and j["chemin"].endswith("/page/0") and R.a_lire("3.16.0") is None
ok("Deux pages préparées, une seule donnée à la fois, à une extension 3.16 ; pas deux recherches en même temps")
R.recevoir_page(rid, 0, {"verification": True})
assert R._r(rid)["attend_ethan"] == 1 and "humain" in R._r(rid)["message"]
R.recevoir_page(rid, 0, {"puzzle": True})
assert R._r(rid)["etat"] == "pause" and R.a_lire("3.16.0") is None
R.reprendre(rid)
assert R._r(rid)["etat"] == "recherche" and R.a_lire("3.16.0")["chemin"].endswith("/page/0")
ok("Puzzle sans réponse : tout s'arrête, et repart de la même page quand Ethan reprend")

db.ex("INSERT INTO produits(lien, goods_id, statut, donnees, brouillon) VALUES (?, '1009', 'lu', '{}', 0)", (S(1009),))
R.recevoir_page(rid, 0, {"articles": [art(1001), art(1002, note="4.5"), art(1003, nb_avis=20), art(1004, prix="3"), art(1005, prix="40"), art(1006, titre="Tapis hors sujet"), art(1009),
                                      art(1001), art(1007, nb_avis=1001), art(1008, lien="https://pirate.net/x-p-1008.html"), art(1010, titre=""), "rien", art(1011, prix="nan")]})
assert [t["goods_id"] for t in db.q("SELECT goods_id FROM trouvailles ORDER BY id")] == ["1001", "1006", "1007"]
ok("Écartés : note de 4,5 pile, peu d'avis, hors budget, déjà dans les articles, doublon, lien d'un autre site")
R.a_lire("3.16.0")
R.recevoir_page(rid, 1, {"articles": [art(600001, "temu"), art(600002, "temu", ventes=300), art(600003, "temu", ventes=None), art(600004, "temu", ventes=90000), art(600005, "temu", ventes=2000), art(600006, "temu", ventes=1500)]})
ordre = [t["goods_id"] for t in db.q("SELECT goods_id FROM trouvailles WHERE etat = 'a_lire' ORDER BY rang")]
assert ordre == ["1007", "600004", "1001", "600001", "600005", "600006"] and R._r(rid)["etat"] == "lecture", ordre
ok("Temu sans assez de ventes écarté ; les plus vendus d'abord, une boutique sur deux ; hors sujet retiré par l'IA")


def lire(reponse):
    j = R.a_lire("3.16.0")
    assert j and j["type"] == "fiche" and j["noms"] == [], j
    tid = int(j["id"].split("-")[2])
    t = db.q1("SELECT * FROM trouvailles WHERE id = ?", (tid,))
    R.recevoir_article(tid, reponse(t))
    return db.q1("SELECT * FROM trouvailles WHERE id = ?", (tid,))


# A : 1 bonne photo ; B : 3 bonnes ; C : la plus photographiée mais hors budget ; D : épuisée
vs = [V("A"), V("B", 12), V("C", 30), V("D", 9, 0)]
t = lire(lambda t: {"fiche": fiche(1007, variantes=vs), "photos": [P("a1", "Taille: A"), P("a2flou", "Taille: A"), *[P(f"b{i}", "Taille: B") for i in range(3)],
                                                                   *[P(f"c{i}", "Taille: C") for i in range(5)], *[P(f"d{i}", "Taille: D") for i in range(5)]]})
assert t["etat"] == "gardee" and t["variante"] == "B" and t["prix"] == 12 and [nom(p["url"]) for p in json.loads(t["photos"]) if p.get("bonne") and p["pour"] == "B"] == ["b0", "b1", "b2"], t
ok("Variante conseillée : en stock, dans le budget, la mieux montrée par les clients")
t = lire(lambda t: {"fiche": fiche(600004, "temu"), "photos": [P("un", b="temu"), P("deuxflou", b="temu"), P("mini", b="temu", cote=100)]})
assert t["etat"] == "ecartee" and "1 photo de client utilisable" in t["raison"], t["raison"]
assert lire(lambda t: {"fiche": fiche(1001), "photos": []})["raison"] == "aucune photo de client"
assert "stock" in lire(lambda t: {"fiche": fiche(600001, "temu", variantes=[V("X", stock=0), V("Y", stock=0)]), "photos": []})["raison"]
ok("Sans assez de bonnes photos de clients, ou épuisé : écarté, avec la raison")
R.a_lire("3.16.0")
db.ex("UPDATE recherches_boutiques SET tache_le = ?", (time.time() - 400,))
assert R.a_lire("3.16.0") and db.q1("SELECT raison FROM trouvailles WHERE goods_id = '600005'")["raison"] == "Chrome n'a pas répondu"
tid = db.q1("SELECT id FROM trouvailles WHERE etat = 'lecture'")["id"]
R.recevoir_article(tid, {"erreur": "page vide"})
assert R._r(rid)["etat"] == "finie" and R.a_lire("3.16.0") is None
ok("Chrome fermé en route : l'article est passé, la recherche va au bout")

# ---- Ethan choisit
g = db.q1("SELECT id FROM trouvailles WHERE etat = 'gardee'")["id"]
refuse(R.choisir, [{"id": g}], [], mot="compte")
avant = appels["tri"]
r = R.choisir([{"id": g, "variante": "B"}], ["c1", "c2"])
pid = r["produits"][0]
p = db.q1("SELECT * FROM produits WHERE id = ?", (pid,))
f = json.loads(p["donnees"])
assert r["annonces"] == 2 and rediges == [pid] and p["choix_auto"] == "fait" and p["taille_demandee"] == "B" and f["variante_choisie"] == "B"
assert [nom(u) for u in f["photos_choisies"]] == ["b1", "b0", "g1", "var-B"] and f["verdict_avis"]["fidele"] is True, f["photos_choisies"]
assert appels["tri"] == avant and appels["comparer"][-1][:2] == (3, 3) and len(appels["comparer"]) == 1
ok("Article choisi : avis déjà lus réutilisés, une seule comparaison pour deux comptes, mélange avis + annonce")
assert choix.pour_verification(f, f["photos_choisies"])["references"][0] == {"url": IMG["shein"] + "b1.jpg", "avis": True} and not choix.pour_verification(f, f["photos_choisies"])["references"][2]["avis"]
l = avis.pour_fiche(f)["lectures"]
assert set(l) == {"B"} and len(l["B"]["memes"]) == 3 and atelier.photos_valides(f, f["photos_choisies"]) == f["photos_choisies"]
ok("Vérification : chaque photo de référence avec son origine ; la fiche montre les avis de la variante")
refuse(R.choisir, [{"id": g}], ["c1"], mot="déjà lancés")
rid2 = R.lancer("encore", {"boutiques": ["shein"], "prix_max": 0, "prix_min": 0})
R.a_lire("3.16.0")
R.recevoir_page(rid2, 0, {"articles": [art(1007)]})
assert R._r(rid2)["etat"] == "finie" and "Aucun article" in R._r(rid2)["message"]
ok("Un article déjà choisi n'est jamais reproposé, ni lancé deux fois")
atelier.choisir_variante(pid, "A")
f = json.loads(db.q1("SELECT donnees FROM produits WHERE id = ?", (pid,))["donnees"])
assert "photos_choisies" not in f and "verdict_avis" not in f
ok("Ethan change la variante : le verdict et les photos de l'ancienne disparaissent")


# ---- lien collé
def coller(gid, b="shein", variante="", photos=(), auto=True, **k):
    pid = atelier.preparer_liens((S if b == "shein" else T)(gid))[0]["id"]
    atelier.recevoir_fiche(pid, fiche(gid, b, **k))
    atelier.lancer_liens([{"id": pid, "variante": variante, "photos": list(photos)}], ["c1"], auto=auto)
    return pid


etat = lambda pid: db.q1("SELECT statut, erreur FROM annonces WHERE produit_id = ?", (pid,))
prod = lambda pid: (lambda p: (p, json.loads(p["donnees"])))(db.q1("SELECT * FROM produits WHERE id = ?", (pid,)))
pid = coller(2001, titre="Fauteuil trompeur", variantes=[V("Noir"), V("Blanc")], note="4.2", nb_avis=12)
assert etat(pid)["statut"] == "lecture" and prod(pid)[0]["choix_auto"] == "avis"
a = choix.alertes(prod(pid)[1])
assert len(a) == 2 and "4,2" in a[0] and "12 avis" in a[1], a
db.set_reglage("pc_auto", json.dumps({"pc": "mini"}))
postes.passage("mini")
assert avis.a_lire("3.16.0", "portable") == []
j = avis.a_lire("3.16.0", "mini")[0]
assert j["noms"] == []
avis.recevoir(j["avis"], {"verification": True})
assert "humain" in etat(pid)["erreur"]
avis.recevoir(j["avis"], {"photos": [P("n1", "Taille: Noir"), P("n2", "Taille: Noir"), P("n3", "Taille: Noir"), P("w1", "Taille: Blanc")]})
p, f = prod(pid)
assert etat(pid)["statut"] == "a_photographier" and f["variante_choisie"] == "Noir" and p["variante_auto_faite"] == "Noir"
assert [nom(u) for u in f["photos_choisies"]] == ["n2", "n1"] and f["verdict_avis"]["fidele"] is False
ok("Lien collé hors critères : on prévient sans bloquer ; avis lus par le mini PC ; annonce trompeuse = photos de clients seulement")
pid = coller(2002, variante="Blanc", variantes=[V("Noir"), V("Blanc")])
avis.recevoir(avis.a_lire("3.16.0", "mini")[0]["avis"], {"photos": [P("m1", "Taille: Noir"), P("m2", "Taille: Noir"), P("v1", "Taille: Ivoire")]})
p, f = prod(pid)
assert f["variante_choisie"] == "Blanc" and p["variante_auto_faite"] == "" and [nom(u) for u in f["photos_choisies"]][0] == "v1", f["photos_choisies"]
ok("Variante choisie par Ethan respectée ; un avis sous un ancien nom de variante est montré à l'IA")
pid = coller(2003)
avis.recevoir(avis.a_lire("3.16.0", "mini")[0]["avis"], {"photos": []})
f = prod(pid)[1]
assert etat(pid)["statut"] == "a_photographier" and "photos_choisies" not in f and f["verdict_avis"]["fidele"] is None
ok("Aucune photo d'avis : l'annonce se fait quand même, et la vérification le dira")
pid = coller(2004)
avis.recevoir(avis.a_lire("3.16.0", "mini")[0]["avis"], {"erreur": "vérification pas résolue"})
assert etat(pid)["statut"] == "variante" and "vérification pas résolue" in etat(pid)["erreur"] and pid not in rediges
choix.demarrer(pid)
assert etat(pid)["statut"] == "lecture"
db.ex("UPDATE avis_shein SET etat = 'lecture', quand = 5 WHERE goods_id = '2004'")
avis.a_lire("3.16.0", "mini")
assert etat(pid)["statut"] == "variante"
ok("Avis illisibles ou Chrome muet : on attend Ethan, jamais au hasard ; il peut relancer")
pid = coller(2005, titre="panne")
avis.recevoir(avis.a_lire("3.16.0", "mini")[0]["avis"], {"photos": [P("q1"), P("q2")]})
assert etat(pid)["statut"] == "variante" and "indisponible" in etat(pid)["erreur"] and pid not in rediges
ok("IA en panne : pas de rédaction à l'aveugle")
pid = coller(2006, photos=[IMG["shein"] + "g2.jpg"])
assert prod(pid)[0]["choix_auto"] == "" and prod(pid)[1]["photos_choisies"] == [IMG["shein"] + "g2.jpg"] and pid in rediges
pid = atelier.preparer_liens(S(2007))[0]["id"]
atelier.recevoir_fiche(pid, fiche(2007, variantes=[V("A"), V("B")]))
refuse(atelier.lancer_liens, [{"id": pid}], ["c1"], mot="variante")
ok("Photos choisies par Ethan, ou choix automatique décoché : comme avant")
pid = atelier.preparer_liens(T(700001))[0]["id"]
atelier.lancer_liens([{"id": pid}], ["c1"], auto=True)
atelier.recevoir_fiche(pid, fiche(700001, "temu", ventes=12, nb_avis=3, note=4.9))
assert etat(pid)["statut"] == "lecture" and len(choix.alertes(prod(pid)[1])) == 2 and avis.a_lire("3.16.0", "mini")
ok("Lien Temu lancé avant la fin de la lecture : la suite s'enchaîne toute seule")

# ---- coût
class U:  # noqa
    input_tokens, output_tokens, cache_read_input_tokens, cache_creation_input_tokens = 1_000_000, 100_000, 0, 0


assert abs(ia._cout(U, ia.MODELE_PRECIS) - 6) < 1e-9 and abs(ia._cout(U) - 0.15) < 1e-9
ok("Coût compté au prix du modèle utilisé")
print("\nTout est bon.")
