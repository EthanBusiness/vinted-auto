"""Articles : ajouter un article sur d'autres comptes (multicompte.py).

Lancement : python tests/test_multicompte.py   (avec le Python où « anthropic » est installé)
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE), str(RACINE / "tests")]

import faux_services as faux  # noqa: E402

serveur = ThreadingHTTPServer(("127.0.0.1", 0), faux.H)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{serveur.server_address[1]}"
os.environ.update({
    "VINTED_AUTO_DONNEES": tempfile.mkdtemp(prefix="va-multi-"), "VINTED_AUTO_PAUSE_LECTURE": "0",
    "ANTHROPIC_API_KEY": "sk-ant-test", "ANTHROPIC_BASE_URL": B, "VINTED_AUTO_IMAGES_SHEIN": B + "/images",
    "SCALENCY_API_KEY": "scal_live_test", "SCALENCY_BASE_URL": B + "/api/pub/public_api/v1",
    "SUPABASE_URL": B, "SUPABASE_KEY": "sb_secret_test", "GEMINI_API_KEY": "", "OPENAI_API_KEY": "",
    "HTTP_PROXY": "", "HTTPS_PROXY": "", "http_proxy": "", "https_proxy": "", "NO_PROXY": "*",
})

from vinted_auto import atelier, db, equipe, modifier, multicompte, ventes  # noqa: E402

atelier.lancer = lambda fn, *a: fn(*a)          # tout se fait tout de suite
atelier.IMAGES.mkdir(parents=True, exist_ok=True)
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
        return str(e)
    raise AssertionError("aurait dû être refusé")


def lire(i):
    return db.q1("SELECT * FROM annonces WHERE id = ?", (i,))


def item(i, compte, titre, statut="inactive", **plus):
    return dict({"id": i, "account_id": compte, "title": titre, "price": 20.0, "views": 3, "favourites": None, "age_days": 5.0, "status": statut,
                 "sold": False, "sku": None, "supplier_link": None, "photo_url": f"https://images1.vinted.net/{i}.jpeg", "replaced_by": None}, **plus)


for c, statut in (("vt-1", "ok"), ("vt-2", "ok"), ("vt-3", "ok"), ("vt-4", "ok"), ("vt-5", "ok"), ("vt-7", "pause"), ("vt-9", "bloque")):
    db.ex("INSERT INTO comptes(id, login, relie, actif, statut) VALUES (?, ?, 1, 1, ?)", (c, "compte_" + c[-1], statut))
SKU, LIEN = "sz2310071691901000", "https://fr.shein.com/Robe-p-24616628.html"
faux.ITEMS_EXISTANTS.clear()
faux.ITEMS_EXISTANTS.update({
    "vt-1": [item("100", "vt-1", "Robe fuchsia", "active", sku="SHEIN-" + SKU, supplier_link=LIEN), item("104", "vt-1", "Lampe sans lien", "active")],
    "vt-2": [item("200", "vt-2", "Un tout autre titre", sku=SKU)],            # même SKU, masquée
    "vt-3": [item("300", "vt-3", "Robe fuchsia", "active", sku="SHEIN-autre")],   # même titre, autre article
    "vt-9": [item("900", "vt-9", "Banni", "active", sku="SHEIN-" + SKU)]})
modifier.rafraichir()

# ---- annonce en ligne jamais faite avec Vinted Auto
d = multicompte.comptes("en-ligne", "100")
assert d["deja"] == {"vt-1": "en_ligne", "vt-2": "masquee"} and d["a_choisir"] and not d["besoin_lien"] and d["prix"] == 20.0, d
ok("Doublon reconnu par le SKU, même masqué, jamais par le titre")
refuse(multicompte.ajouter, "en-ligne", "100", [], mot="Coche")
refuse(multicompte.ajouter, "en-ligne", "100", ["vt-9"], mot="ne peuvent pas publier")
refuse(multicompte.ajouter, "en-ligne", "100", ["vt-7"], mot="ne peuvent pas publier")
refuse(multicompte.ajouter, "en-ligne", "100", ["vt-1", "vt-2"], mot="déjà")
refuse(multicompte.comptes, "en-ligne", "900", mot="pas actif")
assert not db.q("SELECT 1 FROM annonces")
ok("Compte banni, en pause ou qui a déjà l'article : refusé, rien n'est créé")
r = multicompte.ajouter("en-ligne", "100", ["vt-3", "vt-9", "vt-4", "vt-3", "vt-2"])
nouvelles = db.q("SELECT * FROM annonces ORDER BY id")
assert [a["compte_id"] for a in nouvelles] == ["vt-3", "vt-4"] and {a["statut"] for a in nouvelles} == {"lecture"}
assert r["nombre"] == 2 and r["produits"] == [{"id": r["produit_id"], "lien": LIEN}] and not nouvelles[0]["remplace_vinted_id"]
refuse(multicompte.ajouter, "en-ligne", "100", ["vt-3", "vt-4"], mot="déjà")
ok("Une annonce par compte libre, la fiche Shein est à relire ; un 2e clic ne crée pas de doublon")
U = [f"https://img.ltwebstatic.com/{k}.jpg" for k in range(8)]
fiche = {"titre": "Robe", "lien": LIEN, "goods_id": "24616628", "sku": SKU, "prix": "3.20", "images": U, "tailles": [{"taille": "S", "mesures": {}}, {"taille": "M", "mesures": {}}],
         "variantes": [{"nom": "S", "prix": "3.20", "image": U[0]}, {"nom": "M", "prix": "12.40", "image": U[1]}]}
pid = r["produit_id"]
atelier.recevoir_fiche(pid, dict(fiche, variantes=[]))
assert {a["statut"] for a in db.q("SELECT statut FROM annonces")} == {"variante"}
db.maj("produits", pid, statut="lecture")
atelier.recevoir_fiche(pid, fiche)
atelier.valider_choix(pid, "M", [U[5], U[7]])
deux = db.q("SELECT * FROM annonces ORDER BY id")
assert [(a["statut"], a["prix"]) for a in deux] == [("a_photographier", 20.0)] * 2, [(a["statut"], a["prix"], a["erreur"]) for a in deux]
assert deux[0]["titre"] != deux[1]["titre"] and all("choisies une par une" in a["prompt_face"] for a in deux)
assert all(atelier.attend_verification(a) for a in deux) and not faux.JOURNAL["scalency_post"]
ok("Variante et photos choisies une fois pour tous, prix de Vinted gardé, textes différents, à vérifier avant Vinted")

# ---- lien inconnu
assert multicompte.comptes("en-ligne", "104")["besoin_lien"]
refuse(multicompte.ajouter, "en-ligne", "104", ["vt-3"], mot="lien Shein")
refuse(multicompte.ajouter, "en-ligne", "104", ["vt-3"], "https://exemple.fr/x", mot="Shein")
refuse(multicompte.ajouter, "en-ligne", "104", ["vt-3"], LIEN, mot="déjà")       # le lien collé montre que l'article y est déjà
assert multicompte.ajouter("en-ligne", "104", ["vt-3"], "https://fr.shein.com/Lampe-p-55512345.html")["nombre"] == 1
ok("Lien inconnu : demandé, vérifié, et les doublons sont cherchés avec lui")

# ---- annonce de Vinted Auto, déjà rédigée
a = deux[0]
d = multicompte.comptes("annonces", str(a["id"]))
assert d["deja"] == {"vt-1": "en_ligne", "vt-2": "masquee", "vt-3": "en_cours", "vt-4": "en_cours"}, d["deja"]
assert d["variante"] == "M" and d["photos"] == [U[5], U[7]] and not d["a_choisir"]
r = multicompte.ajouter("annonces", str(a["id"]), ["vt-5"])
b = lire(r["annonce_id"])
assert r["produit_id"] == pid and b["compte_id"] == "vt-5" and b["statut"] == "a_photographier" and b["prix"] == 20.0 and b["titre"]
assert not b["photo_face"] and "choisies une par une" in b["prompt_face"]
ok("Annonce de Vinted Auto : même produit, même variante, mêmes photos de référence, même prix")
db.ex("DELETE FROM annonces WHERE id = ?", (b["id"],))
db.maj("annonces", a["id"], statut="generation")
refuse(multicompte.ajouter, "annonces", str(a["id"]), ["vt-5"], mot="réessaie")
db.maj("annonces", a["id"], statut="echec")
assert multicompte.comptes("annonces", str(a["id"]))["deja"]["vt-3"] == "echec"
ok("Rédaction en cours : on attend ; annonce en échec : à relancer, pas à refaire")

# ---- l'annonce a été modifiée depuis : la copie suit la modification, sur une fiche à part
db.maj("annonces", a["id"], statut="publiee", vinted_id="300x")
db.maj("annonces", a["id"], vinted_id="301")
faux.ITEMS_EXISTANTS["vt-3"].append(item("301", "vt-3", "La robe", "active", sku="SHEIN-" + SKU, supplier_link=LIEN))
modifier.rafraichir()
m = modifier.preparer("301")["annonce_id"]
mp = lire(m)["produit_id"]
atelier.choisir_photos(mp, [U[2]])
db.maj("annonces", m, prix=33.0)
for quoi, i in (("en-ligne", "301"), ("annonces", str(a["id"])), ("annonces", str(m))):
    d = multicompte.comptes(quoi, i)
    assert d["photos"] == [U[2]] and d["prix"] == 33.0 and d["deja"]["vt-3"], (quoi, d)
r = multicompte.ajouter("annonces", str(a["id"]), ["vt-5"])
b = lire(r["annonce_id"])
assert r["produit_id"] not in (pid, mp) and b["prix"] == 33.0 and not b["remplace_vinted_id"] and lire(m)["modif_etat"] == "preparation"
atelier.choisir_photos(mp, [U[3]])
assert json.loads(db.q1("SELECT donnees FROM produits WHERE id = ?", (r["produit_id"],))["donnees"])["photos_choisies"] == [U[2]]
ok("Article modifié : photos choisies et prix de la modification repris ; l'annonce d'origine ne bouge pas")
assert not faux.JOURNAL["scalency_post"] and "supprimees" not in faux.JOURNAL and not faux.JOURNAL.get("prix")
ok("Rien n'a été publié, supprimé ni changé sur Vinted")

print("\n  TOUT EST OK\n")
